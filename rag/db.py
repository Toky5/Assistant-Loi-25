"""Accès Postgres pour le corpus juridique.

Règle de sécurité : aucune valeur venant de l'extérieur n'est jamais collée dans le texte
d'une requête. Les valeurs passent par des paramètres (%s, %(nom)s) ; les identifiants
(noms de rôle, de base) passent par psycopg.sql.Identifier. tests/test_sql_statique.py
vérifie automatiquement cette règle.
"""

import os
from typing import Any

import psycopg
from dotenv import load_dotenv
from psycopg import sql
from psycopg.rows import dict_row

load_dotenv()

_url = os.getenv("DATABASE_URL")
if not _url:
    raise ValueError("DATABASE_URL absente — vérifie ton .env")
DATABASE_URL: str = _url

# pgvector refuse un index HNSW au-delà de 2 000 dimensions.
DIM_MAX = 2000

SCHEMA = """
CREATE TABLE IF NOT EXISTS chunks (
    id          bigserial PRIMARY KEY,
    loi         text    NOT NULL,
    article     text    NOT NULL,
    section     text,
    partie      int     NOT NULL DEFAULT 1,
    nb_parties  int     NOT NULL DEFAULT 1,
    contenu     text    NOT NULL,
    actif       boolean NOT NULL DEFAULT true,
    created_at  timestamptz NOT NULL DEFAULT now(),
    UNIQUE (loi, article, partie)
)
"""

# Chaque étape est idempotente : on peut relancer setup() autant de fois qu'on veut.
# (Quand le schéma bougera plus souvent, on passera à Alembic.)
MIGRATIONS = [
    "CREATE EXTENSION IF NOT EXISTS vector",
    # Recherche plein texte, calculée par Postgres à chaque écriture
    """ALTER TABLE chunks ADD COLUMN IF NOT EXISTS tsv tsvector
       GENERATED ALWAYS AS (
           to_tsvector('french', coalesce(section, '') || ' ' || contenu)
       ) STORED""",
    "CREATE INDEX IF NOT EXISTS chunks_tsv_gin ON chunks USING gin (tsv)",
    # Nom du modèle qui a produit le vecteur : si on change de modèle, on ré-encode
    "ALTER TABLE chunks ADD COLUMN IF NOT EXISTS embed_model text",
]

# Un article présent dans la version parsée est (re)mis actif. Si son texte a changé,
# embed_model repasse à NULL : le vecteur est périmé (voir VECTEURS_PERIMES).
UPSERT = """
INSERT INTO chunks (loi, article, section, partie, nb_parties, contenu)
VALUES (%(loi)s, %(article)s, %(section)s, %(partie)s, %(nb_parties)s, %(contenu)s)
ON CONFLICT (loi, article, partie)
DO UPDATE SET contenu = EXCLUDED.contenu,
              section = EXCLUDED.section,
              nb_parties = EXCLUDED.nb_parties,
              actif = true,
              embed_model = CASE
                  WHEN chunks.contenu = EXCLUDED.contenu
                   AND chunks.section IS NOT DISTINCT FROM EXCLUDED.section
                  THEN chunks.embed_model
              END
"""

# Un article ou une partie absents de la nouvelle version (abrogés, fusionnés) sont
# désactivés : sinon l'assistant continuerait de citer un article qui n'existe plus.
DESACTIVER_ABSENTS = """
UPDATE chunks SET actif = false
WHERE loi = %(loi)s AND actif AND NOT ((article || ':' || partie) = ANY(%(cles)s))
"""

# Un vecteur calculé sur l'ancien texte ne doit plus être servi par la recherche.
VECTEURS_PERIMES = "UPDATE chunks SET embedding = NULL WHERE embed_model IS NULL AND embedding IS NOT NULL"

A_COLONNE_EMBEDDING = """
SELECT format_type(atttypid, atttypmod)
FROM pg_attribute
WHERE attrelid = 'chunks'::regclass AND attname = 'embedding' AND NOT attisdropped
"""


def connect() -> psycopg.Connection:
    # connect_timeout : une base injoignable échoue en 10 s au lieu de bloquer.
    return psycopg.connect(DATABASE_URL, connect_timeout=10)


def setup() -> None:
    with connect() as conn:
        conn.execute(SCHEMA)
        for requete in MIGRATIONS:
            conn.execute(requete)


def _type_embedding(conn: psycopg.Connection) -> str | None:
    row = conn.execute(A_COLONNE_EMBEDDING).fetchone()
    return row[0] if row else None


def setup_vectors(dim: int) -> None:
    """Crée la colonne embedding à la bonne dimension (ou la recrée si elle a changé)."""
    # Le DDL ne peut pas recevoir de paramètres : la dimension est donc validée
    # strictement (un entier dans les bornes) avant d'être écrite dans la requête.
    if isinstance(dim, bool) or not isinstance(dim, int) or not 1 <= dim <= DIM_MAX:
        raise ValueError(f"dimension invalide : {dim!r} (entier de 1 à {DIM_MAX} attendu)")
    attendu = f"vector({dim})"

    with connect() as conn:
        actuel = _type_embedding(conn)
        if actuel and actuel != attendu:
            print(f"Colonne {actuel} -> {attendu} : les vecteurs existants sont effacés.")
            conn.execute("DROP INDEX IF EXISTS chunks_embedding_hnsw")
            conn.execute("ALTER TABLE chunks DROP COLUMN embedding")
            conn.execute("UPDATE chunks SET embed_model = NULL")
            actuel = None

        if not actuel:
            # dim est validé plus haut (entier de 1 à DIM_MAX) : on peut l'écrire tel quel.
            requete = sql.SQL("ALTER TABLE chunks ADD COLUMN embedding vector({})").format(sql.SQL(str(dim)))
            conn.execute(requete)

        conn.execute(
            """CREATE INDEX IF NOT EXISTS chunks_embedding_hnsw
               ON chunks USING hnsw (embedding vector_cosine_ops)"""
        )


def synchroniser(loi: str, chunks: list[dict[str, Any]], perte_max: float = 0.5) -> dict[str, int]:
    """Aligne la base sur la version parsée d'une loi, en une seule transaction.

    Garde-fou : si la nouvelle version contient beaucoup moins de chunks que la base
    (plus de `perte_max`), on refuse. C'est le signe d'un mauvais fichier source, par
    exemple une page d'erreur 403 enregistrée à la place de la loi : sans cette
    vérification, on désactiverait tout le corpus.
    """
    if not chunks:
        raise ValueError(f"{loi} : aucun article parsé — le fichier source est-il bien la loi ?")
    if any(c["loi"] != loi for c in chunks):
        raise ValueError(f"tous les chunks doivent appartenir à la loi {loi}")

    cles = [f"{c['article']}:{c['partie']}" for c in chunks]
    with connect() as conn, conn.cursor() as cur:
        row = cur.execute("SELECT count(*) FROM chunks WHERE loi = %s AND actif", (loi,)).fetchone()
        avant = row[0] if row else 0
        if avant and len(chunks) < avant * (1 - perte_max):
            raise ValueError(
                f"{loi} : {len(chunks)} chunks parsés contre {avant} en base. "
                "Refus de synchroniser : vérifie le fichier source."
            )
        cur.executemany(UPSERT, chunks)
        cur.execute(DESACTIVER_ABSENTS, {"loi": loi, "cles": cles})
        desactives = cur.rowcount
        if _type_embedding(conn):
            cur.execute(VECTEURS_PERIMES)
    return {"avant": avant, "apres": len(chunks), "desactives": desactives}


def count_chunks(loi: str | None = None) -> int:
    """Nombre de chunks actifs (ceux que la recherche peut renvoyer)."""
    with connect() as conn:
        if loi:
            row = conn.execute("SELECT count(*) FROM chunks WHERE actif AND loi = %s", (loi,)).fetchone()
        else:
            row = conn.execute("SELECT count(*) FROM chunks WHERE actif").fetchone()
    return row[0] if row else 0


def chunks_a_encoder(model: str) -> list[dict[str, Any]]:
    """Chunks sans vecteur, ou encodés avec un autre modèle."""
    with connect() as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """SELECT id, loi, article, section, contenu
                   FROM chunks
                   WHERE embedding IS NULL OR embed_model IS DISTINCT FROM %s
                   ORDER BY id""",
            (model,),
        )
        return cur.fetchall()


def save_embeddings(rows: list[tuple[int, str]], model: str) -> None:
    """rows : liste de (id, vecteur au format texte '[0.1,0.2,...]')."""
    with connect() as conn, conn.cursor() as cur:
        cur.executemany(
            "UPDATE chunks SET embedding = %s::vector, embed_model = %s WHERE id = %s",
            [(vec, model, id_) for id_, vec in rows],
        )


def creer_role_lecture(nom: str, mot_de_passe: str) -> None:
    """Crée (ou met à jour) un rôle qui ne peut que LIRE la table chunks.

    L'API publique se connecte avec ce rôle. Même si une injection SQL passait un jour,
    elle ne pourrait ni modifier ni supprimer quoi que ce soit. Le délai maximal par
    requête empêche aussi une requête lente de bloquer le service.

    Les noms (rôle, base) ne peuvent pas être des paramètres SQL : ils passent par
    sql.Identifier, qui les échappe correctement ; le mot de passe par sql.Literal.
    """
    role = sql.Identifier(nom)
    with connect() as conn:
        base = conn.execute("SELECT current_database()").fetchone()
        existe = conn.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (nom,)).fetchone()
        modele = "ALTER ROLE {} LOGIN PASSWORD {}" if existe else "CREATE ROLE {} LOGIN PASSWORD {}"
        conn.execute(sql.SQL(modele).format(role, sql.Literal(mot_de_passe)))
        if base:
            conn.execute(sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(sql.Identifier(base[0]), role))
        conn.execute(sql.SQL("GRANT USAGE ON SCHEMA public TO {}").format(role))
        conn.execute(sql.SQL("GRANT SELECT ON chunks TO {}").format(role))
        conn.execute(sql.SQL("ALTER ROLE {} SET statement_timeout = '5s'").format(role))


if __name__ == "__main__":
    import argparse
    import getpass

    p = argparse.ArgumentParser(description="Administration de la base")
    p.add_argument("commande", choices=["role-lecture"])
    p.add_argument("--nom", default="rag_lecteur")
    a = p.parse_args()

    creer_role_lecture(a.nom, getpass.getpass(f"Mot de passe pour {a.nom} : "))
    print(f"Rôle {a.nom} prêt : il ne peut que lire la table chunks.")
