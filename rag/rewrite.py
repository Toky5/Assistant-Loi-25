"""Reformule une question d'utilisateur dans le vocabulaire de la loi.

Pourquoi : la loi dit « incident de confidentialité », l'utilisateur dit « fuite »,
« piratage » ou « data breach ». Les mots exacts ne se recoupent pas, et même le
vecteur s'en éloigne. Le LLM connaît la correspondance : on lui fait traduire la
question en langage juridique AVANT la recherche.

Les reformulations sont mises en cache sur disque : même question = même résultat,
et on n'use pas le quota Groq à chaque évaluation.
"""

import json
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


def _lire_cache() -> dict:
    if CACHE.exists():
        return json.loads(CACHE.read_text(encoding="utf-8"))
    return {}


def reformuler(question: str) -> str:
    cache = _lire_cache()
    cle = f"{LLM_MODEL}::{question}"
    if cle not in cache:
        cache[cle] = complete(SYSTEM, question)
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding="utf-8")
    return cache[cle]


if __name__ == "__main__":
    import sys

    q = " ".join(sys.argv[1:]) or "Un hacker a volé notre base de clients, on fait quoi ?"
    print(reformuler(q))
