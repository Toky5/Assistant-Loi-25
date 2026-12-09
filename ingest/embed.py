"""Calcule les vecteurs manquants.  Usage : python -m ingest.embed"""

import time

from rag import db
from rag import embeddings


def main() -> None:
    print(f"Modèle : {embeddings.MODEL}")
    dim = embeddings.dimension()  # 1er appel : télécharge le modèle (une seule fois)
    print(f"Dimension : {dim}")

    db.setup()
    db.setup_vectors(dim)

    chunks = db.chunks_a_encoder(embeddings.MODEL)
    if not chunks:
        print("Rien à encoder : tout est à jour.")
        return

    print(f"{len(chunks)} chunks à encoder...")
    debut = time.perf_counter()
    vecteurs = embeddings.encoder_passages([embeddings.texte_passage(c) for c in chunks])
    db.save_embeddings([(c["id"], v) for c, v in zip(chunks, vecteurs)], embeddings.MODEL)
    print(f"Terminé en {time.perf_counter() - debut:.1f} s")


if __name__ == "__main__":
    main()
