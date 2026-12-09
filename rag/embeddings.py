"""Encodage texte -> vecteur, en local et gratuit (fastembed, ONNX, CPU)."""

import os
from collections.abc import Iterable
from functools import lru_cache
from typing import Any

from fastembed import TextEmbedding

# Léger (≈220 Mo), multilingue, 384 dimensions. Pour plus de qualité :
# EMBED_MODEL=intfloat/multilingual-e5-large (1024 dim, ≈2,2 Go).
MODEL = os.getenv("EMBED_MODEL", "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2")

# Les modèles E5 ont été entraînés avec ces préfixes : sans eux, la qualité chute.
_E5 = "e5" in MODEL.lower()


@lru_cache(maxsize=1)
def _model() -> TextEmbedding:
    return TextEmbedding(model_name=MODEL)


def to_pg(vec: Iterable[float]) -> str:
    """Vecteur au format texte de pgvector : '[0.100000,-0.200000]'."""
    return "[" + ",".join(f"{x:.6f}" for x in vec) + "]"


def texte_passage(chunk: dict[str, Any]) -> str:
    """Le texte encodé porte son contexte : loi, article, section.
    Une partie 2/3 d'un article ne contient souvent pas le sujet de l'article ;
    la section le lui rend."""
    entete = f"{chunk['loi']}, article {chunk['article']}"
    if chunk.get("section"):
        entete += f" — {chunk['section']}"
    return f"{entete}\n{chunk['contenu']}"


def encoder_passages(textes: list[str], batch_size: int = 32) -> list[str]:
    if _E5:
        textes = [f"passage: {t}" for t in textes]
    return [to_pg(v) for v in _model().embed(textes, batch_size=batch_size)]


def encoder_question(question: str) -> str:
    if _E5:
        question = f"query: {question}"
    return to_pg(next(iter(_model().embed([question]))))


def dimension() -> int:
    return len(next(iter(_model().embed(["test"]))))
