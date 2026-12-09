"""Trois façons de retrouver les chunks pertinents.

vector  : sens de la question (embeddings + pgvector, distance cosinus)
text    : mots exacts (plein texte Postgres, racinisation française)
hybrid  : fusion des deux classements par Reciprocal Rank Fusion (RRF)

Usage : python -m rag.retrieve "Que faire en cas de fuite de données ?" [--mode hybrid] [-k 5]
"""

import argparse

from psycopg.rows import dict_row

import db
from rag.embeddings import encoder_question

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
"""

SQL_TEXT = f"""
SELECT {CHAMPS}, ts_rank_cd(c.tsv, query) AS score
FROM chunks c, {TSQUERY} AS query
WHERE c.actif AND c.tsv @@ query
ORDER BY score DESC
LIMIT %(k)s
"""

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
"""

MODES = ("vector", "text", "hybrid")


def search(question: str, mode: str = "hybrid", k: int = 5, pool: int = 50) -> list[dict]:
    if mode not in MODES:
        raise ValueError(f"mode inconnu : {mode} (choix : {', '.join(MODES)})")

    params = {"q": question, "k": k, "pool": pool}
    if mode != "text":
        params["vec"] = encoder_question(question)

    sql = {"vector": SQL_VECTOR, "text": SQL_TEXT, "hybrid": SQL_HYBRID}[mode]
    with db.connect() as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(sql, params)
            return cur.fetchall()


def citation(r: dict) -> str:
    c = f"art. {r['article']}"
    if r["nb_parties"] > 1:
        c += f" ({r['partie']}/{r['nb_parties']})"
    return c


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("question")
    p.add_argument("--mode", default="hybrid", choices=MODES)
    p.add_argument("-k", type=int, default=5)
    a = p.parse_args()

    for i, r in enumerate(search(a.question, a.mode, a.k), start=1):
        print(f"{i}. [{r['loi']} {citation(r)}]  score={r['score']:.4f}")
        print(f"   {r['contenu'][:200]}...\n")
