"""Charge les lois parsées dans Postgres.  Usage : python -m ingest.load"""

from pathlib import Path

from ingest.parse import parse_loi
from rag.db import count_chunks, insert_chunks, setup

SOURCES = [
    ("data/raw/p39-1.html", "P-39.1"),
]


def main() -> None:
    setup()
    for fichier, loi in SOURCES:
        path = Path(fichier)
        if not path.exists():
            print(f"absent, ignoré : {fichier}")
            continue
        chunks = parse_loi(path, loi)
        insert_chunks(chunks)
        print(f"{loi} : {len(chunks)} chunks insérés")
    print(f"total en base : {count_chunks()}")


if __name__ == "__main__":
    main()
