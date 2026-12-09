"""Accès Postgres pour le corpus juridique."""

import os

import psycopg
from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")
if not DATABASE_URL:
    raise ValueError("DATABASE_URL absente — vérifie ton .env")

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

# Chaque étape est idempotente : on peut relancer migrate() autant de fois qu'on veut.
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

# Si le texte change, embed_model repasse à NULL : ingest.embed ré-encodera ce chunk.
INSERT = """
INSERT INTO chunks (loi, article, section, partie, nb_parties, contenu)
VALUES (%(loi)s, %(article)s, %(section)s, %(partie)s, %(nb_parties)s, %(contenu)s)
ON CONFLICT (loi, article, partie)
DO UPDATE SET contenu = EXCLUDED.contenu,
              section = EXCLUDED.section,
              nb_parties = EXCLUDED.nb_parties,
              embed_model = CASE
                  WHEN chunks.contenu = EXCLUDED.contenu
                   AND chunks.section IS NOT DISTINCT FROM EXCLUDED.section
                  THEN chunks.embed_model
              END
"""


def connect() -> psycopg.Connection:
    return psycopg.connect(DATABASE_URL)


def setup() -> None:
    with connect() as conn:
        conn.execute(SCHEMA)
        for sql in MIGRATIONS:
            conn.execute(sql)


def setup_vectors(dim: int) -> None:
    """Crée la colonne embedding à la bonne dimension (ou la recrée si elle a changé)."""
    with connect() as conn:
        row = conn.execute(
            """SELECT format_type(atttypid, atttypmod)
               FROM pg_attribute
               WHERE attrelid = 'chunks'::regclass AND attname = 'embedding'
                 AND NOT attisdropped"""
        ).fetchone()

        attendu = f"vector({dim})"
        if row and row[0] != attendu:
            print(f"Colonne {row[0]} -> {attendu} : les vecteurs existants sont effacés.")
            conn.execute("DROP INDEX IF EXISTS chunks_embedding_hnsw")
            conn.execute("ALTER TABLE chunks DROP COLUMN embedding")
            conn.execute("UPDATE chunks SET embed_model = NULL")
            row = None

        if not row:
            conn.execute(f"ALTER TABLE chunks ADD COLUMN embedding {attendu}")

        conn.execute(
            """CREATE INDEX IF NOT EXISTS chunks_embedding_hnsw
               ON chunks USING hnsw (embedding vector_cosine_ops)"""
        )


def insert_chunks(chunks: list[dict]) -> None:
    with connect() as conn:
        with conn.cursor() as cur:
            cur.executemany(INSERT, chunks)


def count_chunks(loi: str | None = None) -> int:
    with connect() as conn:
        if loi:
            row = conn.execute("SELECT count(*) FROM chunks WHERE loi = %s", (loi,)).fetchone()
        else:
            row = conn.execute("SELECT count(*) FROM chunks").fetchone()
        return row[0]


def chunks_a_encoder(model: str) -> list[dict]:
    """Chunks sans vecteur, ou encodés avec un autre modèle."""
    with connect() as conn:
        with conn.cursor(row_factory=psycopg.rows.dict_row) as cur:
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
    with connect() as conn:
        with conn.cursor() as cur:
            cur.executemany(
                "UPDATE chunks SET embedding = %s::vector, embed_model = %s WHERE id = %s",
                [(vec, model, id_) for id_, vec in rows],
            )
