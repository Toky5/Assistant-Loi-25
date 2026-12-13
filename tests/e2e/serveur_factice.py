"""La vraie API (FastAPI, CSP, garde-fous) avec une recherche et un modèle simulés.

Sert aux tests de l'interface dans un vrai navigateur (tests/e2e/test_interface.py), qui
le lancent ainsi :  python -m uvicorn tests.e2e.serveur_factice:app --port <port>

Un mot-clé en majuscules dans la question choisit le scénario : LENT, PANNE, HORS_SUJET,
PROMPT, XSS, SANS_CITATION, INVALIDE. Sans mot-clé : une réponse normale, citée.
Les contenus sont factices : ils ne décrivent pas la loi.
"""

import os
import time
from typing import Any

# Comme dans tests/conftest.py : jamais la vraie base ni la vraie clé, même si un .env existe.
# Limites relevées : les tests posent beaucoup de questions depuis la même adresse.
os.environ.update(
    {
        "DATABASE_URL": "postgresql://tests:tests@127.0.0.1:1/base_factice",
        "GROQ_API_KEY": "cle-de-test",
        "REFUS_SEUIL": "",
        "TRUSTED_PROXIES": "0",
        "LIMITE_PAR_MINUTE": "100000",
        "BUDGET_PAR_HEURE": "100000",
    }
)

# Importés après les variables : rag.db lit DATABASE_URL dès l'import.
from app import main
from rag import answer

LEGISQUEBEC = "https://www.legisquebec.gouv.qc.ca/fr/document/lc/P-39.1#se:{}"


def extrait(article: str, contenu: str, section: str = "", url: str | None = None) -> dict[str, str]:
    return {
        "loi": "P-39.1",
        "article": article,
        "citation": f"art. {article}",
        "section": section,
        "contenu": contenu,
        "url": url or LEGISQUEBEC.format(article.replace(".", "_")),
    }


EXTRAITS = [
    extrait("91", "Contenu factice de l'article 91. Montant : 25 000 000 $.", "Section factice"),
    extrait("92.1", "Contenu factice de l'article 92.1."),
    extrait("90.12", "Contenu factice de l'article 90.12, soit 4 % du chiffre d'affaires."),
]


def reponse(texte: str, extraits: list[dict[str, str]], **changements: Any) -> dict[str, Any]:
    return {
        "reponse": texte,
        "extraits": extraits,
        "citations": [],
        "citations_invalides": [],
        "sans_citation": False,
        "refus": False,
        "fuite_prompt": False,
        "meilleur_score": 1.0,
        **changements,
    }


def repondre(question: str, k: int = 6) -> dict[str, Any]:
    if "PANNE" in question:
        raise RuntimeError("panne simulée")
    if "LENT" in question:
        time.sleep(1.5)
    if "HORS_SUJET" in question:
        return reponse(answer.REFUS, [], refus=True)
    if "PROMPT" in question:
        return reponse(answer.BLOCAGE, [], refus=True, fuite_prompt=True)
    if "XSS" in question:
        hostile = '<img src=x onerror="window.__xss=1"><script>window.__xss=2</script><svg onload="window.__xss=5">'
        return reponse(
            f"Texte {hostile} [art. 91].",
            [extrait("91", f'{hostile}<a href="javascript:window.__xss=3">clic</a>', url="javascript:window.__xss=4")],
        )
    if "SANS_CITATION" in question:
        return reponse("Réponse factice qui ne cite rien.", EXTRAITS, sans_citation=True)
    if "INVALIDE" in question:
        return reponse("Réponse factice [art. 91] [art. 12].", EXTRAITS, citations_invalides=["12"])
    return reponse(
        "Réponse factice : jusqu'à **25 000 000 $** [art. 91, 92.1].\n\nSecond paragraphe factice [art. 90.12 (2/2)].",
        EXTRAITS,
    )


answer.repondre = repondre
answer.prechauffer = lambda: None
main.db.count_chunks = lambda loi=None: len(EXTRAITS)
app = main.app
