"""Client LLM partagé (Groq, compatible OpenAI)."""

import os
from functools import lru_cache

from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

LLM_MODEL = os.getenv("LLM_MODEL", "openai/gpt-oss-20b")


@lru_cache(maxsize=1)
def client() -> OpenAI:
    cle = os.getenv("GROQ_API_KEY")
    if not cle:
        raise ValueError("GROQ_API_KEY absente — vérifie ton .env")
    # max_retries : le SDK réessaie tout seul (avec attente) si Groq répond 429.
    return OpenAI(api_key=cle, base_url="https://api.groq.com/openai/v1", max_retries=6)


def complete(system: str, user: str) -> str:
    reponse = client().chat.completions.create(
        model=LLM_MODEL,
        temperature=0,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    )
    return (reponse.choices[0].message.content or "").strip()
