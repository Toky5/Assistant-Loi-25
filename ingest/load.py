"""Charge les lois parsées dans Postgres."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from db import count_chunks, insert_chunks, setup  # noqa: E402
from ingest.parse import parse_loi  # noqa: E402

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
