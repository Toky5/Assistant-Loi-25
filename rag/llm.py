"""Client LLM partagé (Groq, compatible OpenAI)."""

import os
from functools import lru_cache

from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

LLM_MODEL = os.getenv("LLM_MODEL", "openai/gpt-oss-20b")

# Sans délai, le SDK attend jusqu'à 10 minutes par tentative : une requête bloquée
# immobiliserait un thread du serveur. 30 s couvre largement une réponse normale.
TIMEOUT_S = float(os.getenv("LLM_TIMEOUT_S", "30"))
# Le SDK réessaie seul (avec attente croissante) sur 429 et erreurs réseau.
MAX_RETRIES = int(os.getenv("LLM_MAX_RETRIES", "3"))
# Borne la longueur, donc la durée et le coût, d'une réponse. gpt-oss est un modèle
# « qui raisonne » : ses jetons de réflexion comptent dans cette limite, d'où la marge.
MAX_TOKENS = int(os.getenv("LLM_MAX_TOKENS", "2048"))


@lru_cache(maxsize=1)
def client() -> OpenAI:
    cle = os.getenv("GROQ_API_KEY")
    if not cle:
        raise ValueError("GROQ_API_KEY absente — vérifie ton .env")
    return OpenAI(
        api_key=cle,
        base_url="https://api.groq.com/openai/v1",
        timeout=TIMEOUT_S,
        max_retries=MAX_RETRIES,
    )


def complete(system: str, user: str) -> str:
    reponse = client().chat.completions.create(
        model=LLM_MODEL,
        temperature=0,
        max_tokens=MAX_TOKENS,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    )
    return (reponse.choices[0].message.content or "").strip()
