"""API et page de chat.

Lancement local : uvicorn app.main:app --reload   puis http://localhost:8000
L'interface React doit avoir été construite : npm run build --prefix frontend
Documentation interactive de l'API : http://localhost:8000/docs

Réglages (.env) :
  TRUSTED_PROXIES=0      nombre de proxies devant l'application (1 une fois hébergée)
  LIMITE_PAR_MINUTE=10   questions par minute et par adresse IP
  BUDGET_PAR_HEURE=300   questions par heure, tous visiteurs confondus (protège le quota Groq)
"""

import logging
import mimetypes
import os
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from time import perf_counter
from typing import Any

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

from app.securite import LimiteDebit, LimiteTailleCorps, ResultatEnCache, ip_client, nettoyer_question
from rag import answer, db

log = logging.getLogger("loi25")
STATIC = Path(__file__).parent / "static"
# Fichiers produits par « npm run build » dans frontend/ (non versionnés).
INTERFACE = STATIC / "dist" / "app.js"

# Sous Windows, Python lit les types de fichiers dans le registre, où .js vaut parfois
# « text/plain » : avec nosniff, le navigateur refuserait alors d'exécuter l'interface.
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("text/css", ".css")

PROXIES = int(os.getenv("TRUSTED_PROXIES", "0"))
par_ip = LimiteDebit(limite=int(os.getenv("LIMITE_PAR_MINUTE", "10")), fenetre_s=60)
# Une limite par IP se contourne en changeant d'adresse : ce budget global borne le
# nombre total d'appels au LLM, quel que soit le nombre de visiteurs.
budget = LimiteDebit(limite=int(os.getenv("BUDGET_PAR_HEURE", "300")), fenetre_s=3600)

# Tout vient de notre propre domaine : aucun script injecté ne peut s'exécuter, ni
# envoyer de données ailleurs. frame-ancestors autorise l'affichage dans Hugging Face Spaces.
CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
    "connect-src 'self'; base-uri 'none'; form-action 'self'; object-src 'none'; "
    "frame-ancestors 'self' https://huggingface.co"
)
SANS_CSP = ("/docs", "/redoc", "/openapi.json")  # pages de documentation de FastAPI (scripts externes)
ENTETES = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=()",
    "Strict-Transport-Security": "max-age=31536000",  # ignoré en HTTP local, actif une fois hébergé en HTTPS
    "Cross-Origin-Opener-Policy": "same-origin",
}
# Une question de 500 caractères tient en 2 à 3 Ko de JSON : 8 Ko laissent de la marge.
CORPS_MAX_OCTETS = 8192


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    if not INTERFACE.is_file():
        log.warning("interface absente (%s) : lancez « npm run build --prefix frontend »", INTERFACE)
    # Sans préchauffage, la première question paierait le chargement des modèles (~10 s).
    # Une base momentanément injoignable (Neon en veille) ne doit pas empêcher le démarrage.
    try:
        answer.prechauffer()
    except Exception:
        log.exception("préchauffage incomplet : la première question sera plus lente")
    yield


app = FastAPI(title="Assistant Loi 25", version="1.2", lifespan=lifespan)
app.add_middleware(LimiteTailleCorps, max_octets=CORPS_MAX_OCTETS)
app.mount("/static", StaticFiles(directory=STATIC), name="static")


# Déclaré après LimiteTailleCorps, donc placé autour : même un refus 413 reçoit ces en-têtes.
@app.middleware("http")
async def entetes_securite(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
    reponse = await call_next(request)
    reponse.headers.update(ENTETES)
    if not request.url.path.startswith(SANS_CSP):
        reponse.headers["Content-Security-Policy"] = CSP
    return reponse


class Question(BaseModel):
    question: str = Field(min_length=3, max_length=500)

    @field_validator("question")
    @classmethod
    def _nettoyer(cls, valeur: str) -> str:
        valeur = nettoyer_question(valeur)
        if len(valeur) < 3:
            raise ValueError("question trop courte")
        return valeur


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(STATIC / "index.html")


def _etat_base() -> tuple[int, dict[str, Any]]:
    try:
        return 200, {"status": "ok", "chunks": db.count_chunks()}
    except Exception:
        log.exception("base injoignable")
        return 503, {"status": "indisponible"}


# Une requête en base toutes les 30 s au plus, quel que soit le nombre de visites :
# un robot qui martèle /health ne garde pas la base éveillée (quota gratuit de Neon).
etat_base = ResultatEnCache(_etat_base, duree_s=30)


@app.get("/health")
def health() -> JSONResponse:
    statut, contenu = etat_base()
    return JSONResponse(contenu, status_code=statut)


# Fonction synchrone : FastAPI l'exécute dans un thread, donc le calcul du reranker
# ne bloque pas les autres requêtes.
@app.post("/ask")
def ask(q: Question, request: Request, response: Response) -> dict[str, Any]:
    ip = ip_client(
        request.headers.get("x-forwarded-for"),
        request.client.host if request.client else None,
        PROXIES,
    )
    if not par_ip.autoriser(ip):
        raise HTTPException(429, "Trop de questions d'affilée : réessayez dans une minute.")
    if not budget.autoriser("global"):
        raise HTTPException(503, "Le service a atteint sa limite d'utilisation. Réessayez plus tard.")

    debut = perf_counter()
    try:
        out = answer.repondre(q.question)
    except Exception as e:
        # On journalise l'erreur, jamais la question : elle peut contenir des renseignements personnels.
        log.exception("échec de /ask")
        raise HTTPException(503, "Le service est momentanément indisponible. Réessayez dans un instant.") from e

    if out.get("fuite_prompt"):
        log.warning("jeton canari détecté dans une réponse : réponse bloquée")

    # La réponse peut reprendre des éléments de la question : aucun cache ne doit la garder.
    response.headers["Cache-Control"] = "no-store"
    out["duree_ms"] = round((perf_counter() - debut) * 1000)
    out.pop("meilleur_score", None)
    return out
