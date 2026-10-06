import os
from dotenv import load_dotenv
import psycopg

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")

SCHEMA = """
CREATE TABLE IF NOT EXISTS chunks (
    id          bigserial PRIMARY KEY,
    source      text NOT NULL,
    page        int,
    content     text NOT NULL,
    created_at  timestamptz NOT NULL DEFAULT now()
)
"""


def setup() -> None:
    with psycopg.connect(DATABASE_URL) as conn:
        with conn.cursor() as cur:
            cur.execute(SCHEMA)


def insert_chunks(rows: list[tuple[str, int, str]]) -> None:
    with psycopg.connect(DATABASE_URL) as conn:
        with conn.cursor() as cur:
            cur.executemany(
                "INSERT INTO chunks (source, page, content) VALUES (%s, %s, %s)",
                rows,
            )


def count_chunks() -> int:
    with psycopg.connect(DATABASE_URL) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT count(*) FROM chunks")
            return cur.fetchone()[0]


if __name__ == "__main__":
    setup()
    insert_chunks([
        ("Norm1.pdf", 5, "sigle determine credits de facon unique."),
        ("Norm1.pdf", 6, "X est le determinant, Y le determine."),
    ])
    print(f"{count_chunks()} chunks en base")