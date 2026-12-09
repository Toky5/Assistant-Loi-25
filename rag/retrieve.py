"""Trois façons de retrouver les chunks pertinents.

vector  : sens de la question (embeddings + pgvector, distance cosinus)
text    : mots exacts (plein texte Postgres, racinisation française)
hybrid  : fusion des deux classements par Reciprocal Rank Fusion (RRF)

Par-dessus, deux étapes optionnelles (voir retrieve()) :
rewrite : le LLM traduit la question en vocabulaire juridique avant la recherche
rerank  : un cross-encoder reclasse les candidats

Usage : python -m rag.retrieve "Un hacker a volé nos données" [--mode hybrid] [-k 5] [--rewrite] [--rerank]
"""

import argparse
from typing import Any

from psycopg.rows import dict_row

from rag import db
from rag.embeddings import encoder_question

# Sécurité : les f-strings ci-dessous n'assemblent que des constantes de ce module.
# Les valeurs venant de l'utilisateur (question, vecteur, k) passent toutes par des
# paramètres %(nom)s : Postgres les reçoit séparément du texte de la requête.
CHAMPS = "c.id, c.loi, c.article, c.partie, c.nb_parties, c.section, c.contenu"

# plainto_tsquery combine les mots par ET : une question naturelle ne matche presque
# jamais tous ses mots. On remplace par OU et on laisse le classement trier.
TSQUERY = "to_tsquery('french', replace(plainto_tsquery('french', %(q)s)::text, ' & ', ' | '))"

SQL_VECTOR = f"""
SELECT {CHAMPS}, 1 - (c.embedding <=> %(vec)s::vector) AS score
FROM chunks c
WHERE c.actif AND c.embedding IS NOT NULL
ORDER BY c.embedding <=> %(vec)s::vector
LIMIT %(k)s
"""  # noqa: S608 — n'assemble que des constantes du module

SQL_TEXT = f"""
SELECT {CHAMPS}, ts_rank_cd(c.tsv, query) AS score
FROM chunks c, {TSQUERY} AS query
WHERE c.actif AND c.tsv @@ query
ORDER BY score DESC
LIMIT %(k)s
"""  # noqa: S608 — n'assemble que des constantes du module

# RRF : score = somme des 1 / (60 + rang) dans chaque classement.
# On n'additionne pas les scores bruts (cosinus et ts_rank n'ont pas la même échelle),
# seulement les rangs. 60 est la constante standard de l'article d'origine.
SQL_HYBRID = f"""
WITH vec AS (
    SELECT id, row_number() OVER (ORDER BY embedding <=> %(vec)s::vector) AS rang
    FROM chunks
    WHERE actif AND embedding IS NOT NULL
    ORDER BY embedding <=> %(vec)s::vector
    LIMIT %(pool)s
),
txt AS (
    SELECT id, row_number() OVER (ORDER BY ts_rank_cd(tsv, query) DESC) AS rang
    FROM chunks, {TSQUERY} AS query
    WHERE actif AND tsv @@ query
    ORDER BY ts_rank_cd(tsv, query) DESC
    LIMIT %(pool)s
)
SELECT {CHAMPS},
       coalesce(1.0 / (60 + vec.rang), 0) + coalesce(1.0 / (60 + txt.rang), 0) AS score
FROM vec
FULL OUTER JOIN txt USING (id)
JOIN chunks c USING (id)
ORDER BY score DESC
LIMIT %(k)s
"""  # noqa: S608 — n'assemble que des constantes du module

MODES = ("vector", "text", "hybrid")


def search(question: str, mode: str = "hybrid", k: int = 5, pool: int = 50) -> list[dict[str, Any]]:
    if mode not in MODES:
        raise ValueError(f"mode inconnu : {mode} (choix : {', '.join(MODES)})")

    params: dict[str, Any] = {"q": question, "k": k, "pool": pool}
    if mode != "text":
        params["vec"] = encoder_question(question)

    sql = {"vector": SQL_VECTOR, "text": SQL_TEXT, "hybrid": SQL_HYBRID}[mode]
    with db.connect() as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute(sql, params)
        return cur.fetchall()


def retrieve(
    question: str,
    k: int = 5,
    mode: str = "hybrid",
    rewrite: bool = False,
    rerank: bool = False,
    pool: int = 20,  # mesuré : 20 candidats > 30 en précision, -25 % de latence
) -> list[dict[str, Any]]:
    """Le pipeline complet : [reformulation] -> recherche -> [reclassement]."""
    requete = question
    if rewrite:
        from rag.rewrite import reformuler

        # On garde la question d'origine : la reformulation complète, elle ne remplace pas.
        requete = f"{question}\n{reformuler(question)}"

    if not rerank:
        return search(requete, mode=mode, k=k)

    from rag.rerank import reranker

    candidats = search(requete, mode=mode, k=pool)
    return reranker(requete, candidats, k)


def citation(r: dict[str, Any]) -> str:
    c = f"art. {r['article']}"
    if r["nb_parties"] > 1:
        c += f" ({r['partie']}/{r['nb_parties']})"
    return c


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("question")
    p.add_argument("--mode", default="hybrid", choices=MODES)
    p.add_argument("-k", type=int, default=5)
    p.add_argument("--rewrite", action="store_true")
    p.add_argument("--rerank", action="store_true")
    a = p.parse_args()

    if a.rewrite:
        from rag.rewrite import reformuler

        print(f"Reformulation : {reformuler(a.question)}\n")

    resultats = retrieve(a.question, a.k, a.mode, rewrite=a.rewrite, rerank=a.rerank)
    for i, r in enumerate(resultats, start=1):
        score = f"rerank={r['rerank_score']:.3f}" if "rerank_score" in r else f"score={r['score']:.4f}"
        print(f"{i}. [{r['loi']} {citation(r)}]  {score}")
        print(f"   {r['contenu'][:200]}...\n")
