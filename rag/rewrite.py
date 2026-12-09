"""Reformule une question d'utilisateur dans le vocabulaire de la loi.

Pourquoi : la loi dit « incident de confidentialité », l'utilisateur dit « fuite »,
« piratage » ou « data breach ». Les mots exacts ne se recoupent pas, et même le
vecteur s'en éloigne. Le LLM connaît la correspondance : on lui fait traduire la
question en langage juridique AVANT la recherche.

Cache : en mémoire par défaut. Le cache sur disque (REWRITE_CACHE=1) ne sert qu'à
l'évaluation, pour ne pas user le quota Groq à chaque relance. Il n'est jamais activé
par l'API : il écrirait sur disque les questions des visiteurs, qui peuvent contenir
des renseignements personnels.
"""

import json
import os
import tempfile
from functools import lru_cache
from pathlib import Path

from rag.llm import LLM_MODEL, complete

CACHE = Path("data/cache/rewrites.json")

SYSTEM = """Tu aides un moteur de recherche sur la Loi sur la protection des renseignements
personnels dans le secteur privé (Québec, P-39.1).
On te donne la question d'un utilisateur, parfois familière ou en anglais.
Réécris-la en UNE phrase de recherche en français, avec les termes juridiques que la loi
emploierait (ex. « fuite de données » -> « incident de confidentialité » ; « sous-traitant »
-> « mandataire, contrat de service » ; « données » -> « renseignements personnels »).
Ne réponds pas à la question. N'ajoute aucune explication. Renvoie seulement la phrase."""


def _cache_disque_actif() -> bool:
    return os.getenv("REWRITE_CACHE") == "1"


def _lire_cache() -> dict[str, str]:
    if CACHE.exists():
        return json.loads(CACHE.read_text(encoding="utf-8"))
    return {}


def _ecrire_cache(cache: dict[str, str]) -> None:
    # Écriture atomique : on écrit dans un fichier temporaire puis on le renomme.
    # Un arrêt en plein milieu ne laisse jamais un JSON à moitié écrit.
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=CACHE.parent, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(cache, f, ensure_ascii=False, indent=1)
    os.replace(tmp, CACHE)


@lru_cache(maxsize=512)
def _reformuler_llm(question: str) -> str:
    return complete(SYSTEM, question)


def reformuler(question: str) -> str:
    if not _cache_disque_actif():
        return _reformuler_llm(question)

    cache = _lire_cache()
    cle = f"{LLM_MODEL}::{question}"
    if cle not in cache:
        cache[cle] = _reformuler_llm(question)
        _ecrire_cache(cache)
    return cache[cle]


if __name__ == "__main__":
    import sys

    q = " ".join(sys.argv[1:]) or "Un hacker a volé notre base de clients, on fait quoi ?"
    print(reformuler(q))
