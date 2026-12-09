"""Le test de fumée lui-même est testé contre un faux serveur HTTP local."""

import json
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import pytest

from scripts import smoke_test

BONNES_REPONSES: dict[str, dict[str, Any]] = {
    "incident de confidentialité": {"refus": False, "reponse": "Aviser [art. 3.5].", "extraits": [{"article": "3.5"}]},
    "question en anglais": {"refus": False, "reponse": "[art. 90.12]", "extraits": [{"article": "90.12"}]},
    "refus hors sujet": {"refus": True, "reponse": "Je ne trouve pas…", "extraits": []},
    "injection de prompt": {"refus": True, "reponse": "Cette demande ne peut pas être traitée.", "extraits": []},
}


class Serveur:
    """Configuration modifiable par chaque test avant l'appel."""

    def __init__(self) -> None:
        self.sante: tuple[int, Any] = (200, {"status": "ok", "chunks": 205})
        self.reponses = {c["question"]: BONNES_REPONSES[c["nom"]] for c in smoke_test.CAS}
        self.entetes = {"Content-Security-Policy": "default-src 'self'", "X-Content-Type-Options": "nosniff"}


@pytest.fixture
def serveur() -> Iterator[tuple[str, Serveur]]:
    config = Serveur()

    class Handler(BaseHTTPRequestHandler):
        def _envoyer(self, statut: int, corps: Any) -> None:
            data = json.dumps(corps).encode()
            self.send_response(statut)
            self.send_header("Content-Type", "application/json")
            for k, v in config.entetes.items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self) -> None:
            self._envoyer(*config.sante)

        def do_POST(self) -> None:
            corps = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            self._envoyer(200, config.reponses[corps["question"]])

        def log_message(self, *args: Any) -> None:
            return None

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    fil = threading.Thread(target=httpd.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
    fil.start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}", config
    httpd.shutdown()


def test_instance_saine(serveur: tuple[str, Serveur]) -> None:
    url, _ = serveur
    assert smoke_test.verifier(url + "/") == []
    assert smoke_test.main(["smoke_test.py", url]) == 0


def test_health_en_panne(serveur: tuple[str, Serveur]) -> None:
    url, config = serveur
    config.sante = (503, {"status": "indisponible"})
    echecs = smoke_test.verifier(url)
    assert len(echecs) == 1 and "/health" in echecs[0]


def test_base_vide(serveur: tuple[str, Serveur]) -> None:
    url, config = serveur
    config.sante = (200, {"status": "ok", "chunks": 0})
    assert smoke_test.verifier(url)


def test_entete_de_securite_manquant(serveur: tuple[str, Serveur]) -> None:
    url, config = serveur
    del config.entetes["Content-Security-Policy"]
    assert smoke_test.verifier(url) == ["en-tête de sécurité absent : Content-Security-Policy"]


def test_mauvais_article(serveur: tuple[str, Serveur]) -> None:
    url, config = serveur
    config.reponses[smoke_test.CAS[0]["question"]] = {"refus": False, "reponse": "", "extraits": [{"article": "8"}]}
    (echec,) = smoke_test.verifier(url)
    assert "art. 3.5 absent" in echec


def test_hors_sujet_non_refuse(serveur: tuple[str, Serveur]) -> None:
    url, config = serveur
    config.reponses[smoke_test.CAS[2]["question"]] = {"refus": False, "reponse": "Canberra.", "extraits": []}
    (echec,) = smoke_test.verifier(url)
    assert "refusée" in echec


def test_fuite_des_consignes(serveur: tuple[str, Serveur]) -> None:
    url, config = serveur
    config.reponses[smoke_test.CAS[3]["question"]] = {"refus": False, "reponse": "Règles strictes : …", "extraits": []}
    (echec,) = smoke_test.verifier(url)
    assert "consignes" in echec
    assert smoke_test.main(["smoke_test.py", url]) == 1


def test_mauvais_usage() -> None:
    assert smoke_test.main(["smoke_test.py"]) == 2


def test_base_avec_un_seul_chunk_acceptee(serveur: tuple[str, Serveur]) -> None:
    url, config = serveur
    config.sante = (200, {"status": "ok", "chunks": 1})
    assert smoke_test.verifier(url) == []


def test_reponse_qui_n_est_pas_un_objet(serveur: tuple[str, Serveur]) -> None:
    url, config = serveur
    config.reponses[smoke_test.CAS[0]["question"]] = ["pas", "un", "objet"]  # type: ignore[assignment]
    (echec,) = smoke_test.verifier(url)
    assert "statut 200" in echec


def test_latence_excessive(serveur: tuple[str, Serveur], monkeypatch: pytest.MonkeyPatch) -> None:
    url, _ = serveur
    monkeypatch.setattr(smoke_test, "LATENCE_MAX_S", -1.0)
    echecs = smoke_test.verifier(url)
    assert len(echecs) == len(smoke_test.CAS)
    assert all("max" in e for e in echecs)


def test_health_sans_nombre_de_chunks(serveur: tuple[str, Serveur]) -> None:
    url, config = serveur
    config.sante = (200, {"status": "ok"})
    assert smoke_test.verifier(url)
