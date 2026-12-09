"""Garde-fous de l'API, écrits sans dépendre de FastAPI pour être testés isolément."""

import json
import re
import threading
import time
from collections import deque
from collections.abc import Awaitable, Callable
from typing import Any

# Caractères de contrôle, sauf tabulation et retours à la ligne. L'octet nul en fait
# partie : Postgres le refuse dans un texte, il ferait échouer la requête.
CONTROLE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
ESPACES = re.compile(r"\s+")


def nettoyer_question(texte: str) -> str:
    """Retire les caractères de contrôle et ramène tous les blancs à une seule espace."""
    return ESPACES.sub(" ", CONTROLE.sub(" ", texte)).strip()


def ip_client(x_forwarded_for: str | None, ip_directe: str | None, proxies_de_confiance: int) -> str:
    """Adresse du visiteur, sans faire confiance à ce qu'il peut inventer.

    Chaque proxy AJOUTE à droite de X-Forwarded-For l'adresse qu'il voit. Ce qui est à
    gauche vient du client et peut être faux : un attaquant qui change cette valeur à
    chaque requête contournerait la limite par IP. On ne lit donc que l'entrée ajoutée
    par nos propres proxies, comptée depuis la droite.
    """
    if proxies_de_confiance > 0 and x_forwarded_for:
        adresses = [a.strip() for a in x_forwarded_for.split(",") if a.strip()]
        if len(adresses) >= proxies_de_confiance:
            return adresses[-proxies_de_confiance]
    return ip_directe or "inconnue"


class LimiteDebit:
    """Au plus `limite` appels par clé sur une fenêtre glissante de `fenetre_s` secondes.

    - Sûre en multithread : FastAPI exécute les routes synchrones dans plusieurs threads.
    - Mémoire bornée : au-delà de `max_cles` clés suivies, les clés inactives sont
      purgées ; si la table reste pleine, on refuse plutôt que de grossir sans fin.
    """

    def __init__(
        self,
        limite: int,
        fenetre_s: float,
        max_cles: int = 10_000,
        horloge: Callable[[], float] = time.monotonic,
    ) -> None:
        if limite < 1 or fenetre_s <= 0 or max_cles < 1:
            raise ValueError("limite, fenetre_s et max_cles doivent être positifs")
        self.limite = limite
        self.fenetre_s = fenetre_s
        self.max_cles = max_cles
        self._horloge = horloge
        self._appels: dict[str, deque[float]] = {}
        self._verrou = threading.Lock()

    def autoriser(self, cle: str) -> bool:
        with self._verrou:
            maintenant = self._horloge()
            appels = self._appels.get(cle)
            if appels is None:
                if len(self._appels) >= self.max_cles:
                    self._purger(maintenant)
                    if len(self._appels) >= self.max_cles:
                        return False
                appels = self._appels[cle] = deque()
            while appels and maintenant - appels[0] >= self.fenetre_s:
                appels.popleft()
            if len(appels) >= self.limite:
                return False
            appels.append(maintenant)
            return True

    def cles_suivies(self) -> int:
        with self._verrou:
            return len(self._appels)

    def _purger(self, maintenant: float) -> None:
        inactives = [c for c, a in self._appels.items() if not a or maintenant - a[-1] >= self.fenetre_s]
        for cle in inactives:
            del self._appels[cle]


class ResultatEnCache[T]:
    """Garde le résultat d'une fonction coûteuse pendant `duree_s` secondes.

    Sert à /health : sans cache, chaque visite (ou chaque robot) interroge la base et
    l'empêche de se mettre en veille, ce qui épuise le quota gratuit de l'hébergeur.
    Le verrou garantit un seul calcul à la fois, même sous une rafale de requêtes.
    """

    def __init__(
        self, fonction: Callable[[], T], duree_s: float, horloge: Callable[[], float] = time.monotonic
    ) -> None:
        self._fonction = fonction
        self._duree_s = duree_s
        self._horloge = horloge
        self._valeur: T | None = None
        self._instant = 0.0
        self._verrou = threading.Lock()

    def __call__(self) -> T:
        with self._verrou:
            maintenant = self._horloge()
            if self._valeur is None or maintenant - self._instant >= self._duree_s:
                self._valeur = self._fonction()
                self._instant = maintenant
            return self._valeur


Envoi = Callable[[dict[str, Any]], Awaitable[None]]


class LimiteTailleCorps:
    """Middleware ASGI : refuse les requêtes trop lourdes AVANT d'en lire le corps.

    Sans lui, le serveur lit en mémoire un corps de n'importe quelle taille, que la
    validation refuse seulement ensuite : quelques requêtes de 100 Mo suffiraient à
    l'épuiser. Un POST doit annoncer sa longueur (Content-Length), que le serveur
    HTTP garantit ensuite exacte ; toute requête qui annonce plus de `max_octets` est
    refusée.
    """

    def __init__(self, app: Callable[..., Awaitable[None]], max_octets: int) -> None:
        self.app = app
        self.max_octets = max_octets

    async def __call__(self, scope: dict[str, Any], receive: Callable[[], Awaitable[Any]], send: Envoi) -> None:
        if scope["type"] == "http":
            longueur = dict(scope.get("headers") or []).get(b"content-length")
            if longueur is None and scope["method"] == "POST":
                await _erreur(send, 411, "Longueur de la requête (Content-Length) obligatoire.")
                return
            if longueur is not None and not longueur.isdigit():
                await _erreur(send, 400, "Content-Length invalide.")
                return
            if longueur is not None and int(longueur) > self.max_octets:
                await _erreur(send, 413, f"Requête trop volumineuse (maximum {self.max_octets} octets).")
                return
        await self.app(scope, receive, send)


async def _erreur(send: Envoi, statut: int, detail: str) -> None:
    corps = json.dumps({"detail": detail}, ensure_ascii=False).encode()
    await send(
        {
            "type": "http.response.start",
            "status": statut,
            "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(corps)).encode())],
        }
    )
    await send({"type": "http.response.body", "body": corps})
