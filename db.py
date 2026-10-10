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

INSERT = """
INSERT INTO chunks (loi, article, section, partie, nb_parties, contenu)
VALUES (%(loi)s, %(article)s, %(section)s, %(partie)s, %(nb_parties)s, %(contenu)s)
ON CONFLICT (loi, article, partie)
DO UPDATE SET contenu = EXCLUDED.contenu,
              section = EXCLUDED.section,
              nb_parties = EXCLUDED.nb_parties
"""


def setup() -> None:
    with psycopg.connect(DATABASE_URL) as conn:
        with conn.cursor() as cur:
            cur.execute(SCHEMA)


def insert_chunks(chunks: list[dict]) -> None:
    with psycopg.connect(DATABASE_URL) as conn:
        with conn.cursor() as cur:
            cur.executemany(INSERT, chunks)


def count_chunks(loi: str | None = None) -> int:
    with psycopg.connect(DATABASE_URL) as conn:
        with conn.cursor() as cur:
            if loi:
                cur.execute("SELECT count(*) FROM chunks WHERE loi = %s", (loi,))
            else:
                cur.execute("SELECT count(*) FROM chunks")
            return cur.fetchone()[0]
