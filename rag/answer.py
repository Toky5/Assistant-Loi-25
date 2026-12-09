"""Réponse générée à partir des articles retrouvés, avec citations vérifiées.

Usage : python -m rag.answer "Que doit faire une entreprise après une fuite de données ?"
"""

import os
import re
import sys

from dotenv import load_dotenv
from openai import OpenAI

from rag.retrieve import citation, search

load_dotenv()

LLM_MODEL = os.getenv("LLM_MODEL", "openai/gpt-oss-20b")

SYSTEM = """Tu es un assistant spécialisé en droit québécois de la protection des renseignements personnels.
Règles strictes :
- Réponds UNIQUEMENT à partir des extraits fournis. N'utilise aucune connaissance extérieure.
- Après chaque affirmation, cite sa source au format [art. X] (ex. [art. 3.5]).
- Si les extraits ne permettent pas de répondre, dis-le clairement : « Les extraits fournis ne permettent pas de répondre. »
- Réponds en français, de façon concise.
- Ceci n'est pas un avis juridique."""

CITE = re.compile(r"\[art\.\s*([\d.]+?)\.?\s*(?:\(\d+/\d+\))?\]")


def _client() -> OpenAI:
    cle = os.getenv("GROQ_API_KEY")
    if not cle:
        raise ValueError("GROQ_API_KEY absente — vérifie ton .env")
    return OpenAI(api_key=cle, base_url="https://api.groq.com/openai/v1")


def _contexte(resultats: list[dict]) -> str:
    blocs = []
    for r in resultats:
        entete = f"[{citation(r)}]"
        if r.get("section"):
            entete += f" {r['section']}"
        blocs.append(f"{entete}\n{r['contenu']}")
    return "\n\n---\n\n".join(blocs)


def repondre(question: str, k: int = 6, mode: str = "hybrid") -> dict:
    resultats = search(question, mode=mode, k=k)
    if not resultats:
        return {"reponse": "Aucun article pertinent trouvé.", "sources": [], "citations_invalides": []}

    reponse = _client().chat.completions.create(
        model=LLM_MODEL,
        temperature=0,
        messages=[
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": f"Extraits de la loi :\n\n{_contexte(resultats)}\n\nQuestion : {question}"},
        ],
    ).choices[0].message.content

    # Garde-fou : chaque article cité doit faire partie des extraits fournis.
    fournis = {r["article"] for r in resultats}
    cites = set(CITE.findall(reponse))
    return {
        "reponse": reponse,
        "sources": [f"{r['loi']} {citation(r)}" for r in resultats],
        "citations_invalides": sorted(cites - fournis),
    }


if __name__ == "__main__":
    question = " ".join(sys.argv[1:]) or "Que doit faire une entreprise après une fuite de données ?"
    out = repondre(question)
    print(out["reponse"])
    print("\nExtraits consultés :", ", ".join(out["sources"]))
    if out["citations_invalides"]:
        print("ATTENTION — articles cités absents des extraits :", ", ".join(out["citations_invalides"]))
