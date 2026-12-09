"""Reclassement des candidats avec un cross-encoder local.

L'embedding encode la question et le passage SÉPARÉMENT, puis compare deux vecteurs :
rapide, mais grossier. Le cross-encoder lit la question et le passage ENSEMBLE et
donne un score de pertinence : beaucoup plus précis, mais trop lent pour 200 chunks.
D'où le schéma classique : la recherche hybride ramène ~30 candidats, le
cross-encoder les reclasse, on garde les meilleurs.

Le score sert aussi de garde-fou : si même le meilleur candidat a un score bas,
la question ne relève probablement pas de la loi -> on refuse de répondre.
"""

import os
from functools import lru_cache
from typing import Any

from fastembed.rerank.cross_encoder import TextCrossEncoder

from rag.embeddings import texte_passage

# Multilingue (FR/EN), ~1 Go. Licence CC BY-NC : OK pour un portfolio, pas pour un usage
# commercial. Alternative sous licence libre : RERANK_MODEL=BAAI/bge-reranker-base
MODEL = os.getenv("RERANK_MODEL", "jinaai/jina-reranker-v2-base-multilingual")


@lru_cache(maxsize=1)
def _model() -> TextCrossEncoder:
    try:
        return TextCrossEncoder(model_name=MODEL)
    except ValueError as e:
        dispo = [m["model"] for m in TextCrossEncoder.list_supported_models()]
        raise ValueError(f"Modèle de reranking inconnu : {MODEL}. Disponibles : {dispo}") from e


def reranker(question: str, candidats: list[dict[str, Any]], k: int) -> list[dict[str, Any]]:
    if not candidats:
        return []
    textes = [texte_passage(c) for c in candidats]
    scores = list(_model().rerank(question, textes))
    # strict=True : un score manquant ferait silencieusement glisser tous les suivants.
    for c, s in zip(candidats, scores, strict=True):
        c["rerank_score"] = float(s)
    return sorted(candidats, key=lambda c: c["rerank_score"], reverse=True)[:k]
