"""Charge les lois parsées dans Postgres.  Usage : python -m ingest.load"""

from pathlib import Path

from ingest.parse import parse_loi
from rag.db import count_chunks, setup, synchroniser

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
        bilan = synchroniser(loi, parse_loi(path, loi))
        print(
            f"{loi} : {bilan['apres']} chunks à jour (avant : {bilan['avant']}), "
            f"{bilan['desactives']} désactivés car absents de la nouvelle version"
        )
    print(f"total actif en base : {count_chunks()}")


if __name__ == "__main__":
    main()
