import asyncio
import json
import threading
from typing import Any

import pytest

from app.securite import LimiteDebit, LimiteTailleCorps, ResultatEnCache, ip_client, nettoyer_question

# --- nettoyer_question -------------------------------------------------------


@pytest.mark.parametrize(
    ("brut", "propre"),
    [
        ("fuite\x00 de données", "fuite de données"),  # octet nul : refusé par Postgres
        ("a\x07b\x1bc\x7fd", "a b c d"),
        ("  plusieurs\n\nlignes\tet   espaces  ", "plusieurs lignes et espaces"),
        ("Qu’est-ce qu’un « incident » ? 🙂", "Qu’est-ce qu’un « incident » ? 🙂"),
        ("\x00\x00\x00", ""),
    ],
)
def test_nettoyer_question(brut: str, propre: str) -> None:
    assert nettoyer_question(brut) == propre


# --- ip_client ---------------------------------------------------------------


def test_sans_proxy_on_ignore_x_forwarded_for() -> None:
    assert ip_client("6.6.6.6", "10.0.0.1", proxies_de_confiance=0) == "10.0.0.1"


def test_un_proxy_on_lit_l_entree_la_plus_a_droite() -> None:
    # Le visiteur a inventé « 6.6.6.6 » ; notre proxy a ajouté sa vraie adresse à droite.
    assert ip_client("6.6.6.6, 203.0.113.7", "10.0.0.1", proxies_de_confiance=1) == "203.0.113.7"


def test_deux_proxies() -> None:
    entete = "6.6.6.6, 203.0.113.7, 10.1.1.1"
    assert ip_client(entete, "10.0.0.1", proxies_de_confiance=2) == "203.0.113.7"


def test_entete_plus_court_que_prevu_retombe_sur_l_adresse_directe() -> None:
    assert ip_client("203.0.113.7", "10.0.0.1", proxies_de_confiance=2) == "10.0.0.1"


def test_entrees_vides_ignorees() -> None:
    assert ip_client(" , 203.0.113.7 , ", "10.0.0.1", proxies_de_confiance=1) == "203.0.113.7"


def test_aucune_adresse_connue() -> None:
    assert ip_client(None, None, proxies_de_confiance=1) == "inconnue"


# --- LimiteDebit -------------------------------------------------------------


class Horloge:
    def __init__(self) -> None:
        self.t = 1000.0

    def __call__(self) -> float:
        return self.t


def test_autorise_jusqu_a_la_limite_puis_refuse() -> None:
    limite = LimiteDebit(limite=3, fenetre_s=60, horloge=Horloge())
    assert [limite.autoriser("ip") for _ in range(4)] == [True, True, True, False]


def test_cles_independantes() -> None:
    limite = LimiteDebit(limite=1, fenetre_s=60, horloge=Horloge())
    assert limite.autoriser("a") is True
    assert limite.autoriser("b") is True
    assert limite.autoriser("a") is False


def test_fenetre_glissante() -> None:
    h = Horloge()
    limite = LimiteDebit(limite=2, fenetre_s=60, horloge=h)
    assert limite.autoriser("ip") and limite.autoriser("ip")
    h.t += 59
    assert limite.autoriser("ip") is False
    h.t += 1  # exactement 60 s après les premiers appels : ils sortent de la fenêtre
    assert limite.autoriser("ip") is True


def test_un_refus_ne_consomme_pas_de_place() -> None:
    h = Horloge()
    limite = LimiteDebit(limite=1, fenetre_s=10, horloge=h)
    assert limite.autoriser("ip") is True
    for _ in range(5):
        h.t += 1
        assert limite.autoriser("ip") is False
    h.t += 5  # 10 s après le seul appel accepté
    assert limite.autoriser("ip") is True


def test_memoire_bornee_purge_les_cles_inactives() -> None:
    h = Horloge()
    limite = LimiteDebit(limite=1, fenetre_s=60, max_cles=3, horloge=h)
    for ip in ("a", "b", "c"):
        assert limite.autoriser(ip)
    h.t += 60
    assert limite.autoriser("d") is True
    assert limite.cles_suivies() == 1


def test_memoire_pleine_de_cles_actives_refuse_les_nouvelles() -> None:
    limite = LimiteDebit(limite=1, fenetre_s=60, max_cles=2, horloge=Horloge())
    assert limite.autoriser("a") and limite.autoriser("b")
    assert limite.autoriser("c") is False  # une IP inventée par requête ne fait pas grossir la mémoire
    assert limite.cles_suivies() == 2


@pytest.mark.parametrize(("limite", "fenetre", "max_cles"), [(0, 60, 10), (1, 0, 10), (1, 60, 0)])
def test_parametres_invalides(limite: int, fenetre: float, max_cles: int) -> None:
    with pytest.raises(ValueError):
        LimiteDebit(limite=limite, fenetre_s=fenetre, max_cles=max_cles)


def test_sure_en_multithread() -> None:
    limite = LimiteDebit(limite=500, fenetre_s=60, horloge=Horloge())
    acceptes: list[bool] = []
    verrou = threading.Lock()

    def visiteur() -> None:
        for _ in range(100):
            ok = limite.autoriser("meme-ip")
            with verrou:
                acceptes.append(ok)

    fils = [threading.Thread(target=visiteur) for _ in range(20)]
    for f in fils:
        f.start()
    for f in fils:
        f.join()

    assert len(acceptes) == 2000
    assert sum(acceptes) == 500  # jamais un appel de plus que la limite


def test_plus_petits_parametres_valides() -> None:
    limite = LimiteDebit(limite=1, fenetre_s=0.5, max_cles=1, horloge=Horloge())
    assert limite.autoriser("a") is True


# --- ResultatEnCache ---------------------------------------------------------


def test_cache_calcule_une_fois_pendant_la_duree() -> None:
    h = Horloge()
    appels: list[int] = []

    def calcul() -> int:
        appels.append(1)
        return len(appels)

    cache = ResultatEnCache(calcul, duree_s=30, horloge=h)
    assert [cache(), cache(), cache()] == [1, 1, 1]
    h.t += 29
    assert cache() == 1
    h.t += 1  # 30 s : le résultat est périmé
    assert cache() == 2
    assert len(appels) == 2


def test_cache_garde_aussi_un_echec() -> None:
    # Une base en panne ne doit pas être réinterrogée à chaque visite de /health.
    appels: list[int] = []

    def etat() -> tuple[int, str]:
        appels.append(1)
        return 503, "indisponible"

    cache = ResultatEnCache(etat, duree_s=30, horloge=Horloge())
    assert cache() == cache() == (503, "indisponible")
    assert len(appels) == 1


def test_cache_un_seul_calcul_sous_une_rafale() -> None:
    appels: list[int] = []
    depart = threading.Event()

    def lent() -> str:
        appels.append(1)
        depart.wait(0.05)
        return "ok"

    cache = ResultatEnCache(lent, duree_s=30)
    fils = [threading.Thread(target=cache) for _ in range(20)]
    for f in fils:
        f.start()
    for f in fils:
        f.join()
    assert len(appels) == 1


# --- LimiteTailleCorps -------------------------------------------------------


def appeler(scope: dict[str, Any], max_octets: int = 100) -> tuple[bool, list[dict[str, Any]]]:
    """Fait passer une requête ASGI dans le middleware ; renvoie (application appelée, messages envoyés)."""
    appelee: list[bool] = []
    envoyes: list[dict[str, Any]] = []

    async def application(scope: Any, receive: Any, send: Any) -> None:
        appelee.append(True)

    async def receive() -> dict[str, Any]:
        return {"type": "http.request", "body": b""}

    async def send(message: dict[str, Any]) -> None:
        envoyes.append(message)

    asyncio.run(LimiteTailleCorps(application, max_octets=max_octets)(scope, receive, send))
    return bool(appelee), envoyes


def requete(methode: str, entetes: dict[bytes, bytes]) -> dict[str, Any]:
    return {"type": "http", "method": methode, "headers": list(entetes.items())}


def statut(envoyes: list[dict[str, Any]]) -> int:
    return int(envoyes[0]["status"])


def test_requete_sans_corps_toujours_acceptee() -> None:
    assert appeler(requete("GET", {}))[0] is True


def test_autres_types_de_connexion_ignores() -> None:
    assert appeler({"type": "lifespan"})[0] is True


def test_corps_dans_la_limite_accepte() -> None:
    assert appeler(requete("POST", {b"content-length": b"100"}))[0] is True


@pytest.mark.parametrize(
    ("entetes", "code"),
    [
        ({b"content-length": b"101"}, 413),
        ({b"content-length": b"20000000"}, 413),
        ({b"transfer-encoding": b"chunked"}, 411),
        ({b"content-length": b"abc"}, 400),
        ({b"content-length": b"-5"}, 400),
    ],
)
def test_corps_refuse_sans_etre_lu(entetes: dict[bytes, bytes], code: int) -> None:
    appelee, envoyes = appeler(requete("POST", entetes))
    assert appelee is False  # l'application n'a jamais commencé à lire le corps
    assert statut(envoyes) == code
    assert "detail" in json.loads(envoyes[1]["body"])
    assert "ê".encode() in envoyes[1]["body"] or code == 400  # message lisible, accents en clair


@pytest.mark.parametrize("methode", ["PUT", "PATCH", "GET"])
def test_toute_methode_annoncant_un_gros_corps_refusee(methode: str) -> None:
    assert statut(appeler(requete(methode, {b"content-length": b"101"}))[1]) == 413


def test_seul_post_doit_annoncer_sa_longueur() -> None:
    # Un PUT sans corps passe : c'est le routeur qui répondra 405 (méthode non permise).
    assert appeler(requete("PUT", {}))[0] is True
