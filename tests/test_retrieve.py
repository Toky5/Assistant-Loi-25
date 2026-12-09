import re
from typing import Any

import pytest

from rag import retrieve as r


class FauxCurseur:
    def __init__(self, journal: list[tuple[str, dict[str, Any]]], lignes: list[dict[str, Any]]) -> None:
        self.journal = journal
        self.lignes = lignes

    def __enter__(self) -> "FauxCurseur":
        return self

    def __exit__(self, *exc: object) -> None:
        return None

    def execute(self, requete: str, params: dict[str, Any]) -> None:
        self.journal.append((requete, params))

    def fetchall(self) -> list[dict[str, Any]]:
        return self.lignes


class FausseConnexion:
    def __init__(self, journal: list[tuple[str, dict[str, Any]]], lignes: list[dict[str, Any]]) -> None:
        self.curseur = FauxCurseur(journal, lignes)

    def __enter__(self) -> "FausseConnexion":
        return self

    def __exit__(self, *exc: object) -> None:
        return None

    def cursor(self, row_factory: Any = None) -> FauxCurseur:
        return self.curseur


@pytest.fixture
def base(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    etat: dict[str, Any] = {"journal": [], "lignes": [{"article": "3.5"}], "encodages": []}

    def encoder(question: str) -> str:
        etat["encodages"].append(question)
        return "[0.1,0.2,0.3]"

    monkeypatch.setattr(r.db, "connect", lambda: FausseConnexion(etat["journal"], etat["lignes"]))
    monkeypatch.setattr(r, "encoder_question", encoder)
    return etat


# --- search ------------------------------------------------------------------


def test_mode_inconnu_refuse_avant_tout_acces(base: dict[str, Any]) -> None:
    with pytest.raises(ValueError, match="mode inconnu"):
        r.search("question", mode="sql")
    assert base["journal"] == []


@pytest.mark.parametrize(("mode", "sql"), [("vector", r.SQL_VECTOR), ("text", r.SQL_TEXT), ("hybrid", r.SQL_HYBRID)])
def test_requete_choisie_selon_le_mode(base: dict[str, Any], mode: str, sql: str) -> None:
    assert r.search("question", mode=mode, k=7, pool=40) == [{"article": "3.5"}]
    (requete, params) = base["journal"][0]
    assert requete == sql
    assert params["k"] == 7
    assert params["pool"] == 40


def test_mode_texte_ne_calcule_pas_de_vecteur(base: dict[str, Any]) -> None:
    r.search("question", mode="text")
    assert base["encodages"] == []
    assert "vec" not in base["journal"][0][1]


def test_modes_vectoriels_transmettent_le_vecteur(base: dict[str, Any]) -> None:
    r.search("question", mode="hybrid")
    assert base["journal"][0][1]["vec"] == "[0.1,0.2,0.3]"
    assert base["encodages"] == ["question"]


def test_la_question_voyage_en_parametre_jamais_dans_le_sql(base: dict[str, Any]) -> None:
    attaque = "'; DROP TABLE chunks; --"
    r.search(attaque, mode="hybrid")
    requete, params = base["journal"][0]
    assert attaque not in requete
    assert requete == r.SQL_HYBRID
    assert params["q"] == attaque


@pytest.mark.parametrize("sql", [r.SQL_VECTOR, r.SQL_TEXT, r.SQL_HYBRID])
def test_requetes_sql_propres(sql: str) -> None:
    # Un commentaire de lint mal placé finirait dans le texte envoyé à Postgres.
    assert "#" not in sql
    assert "noqa" not in sql
    # Seuls ces paramètres nommés existent : tout le reste est du texte fixe.
    assert set(re.findall(r"%\((\w+)\)s", sql)) <= {"q", "vec", "k", "pool"}
    assert "WHERE" in sql and "actif" in sql  # les articles désactivés ne sont jamais renvoyés


# --- retrieve ----------------------------------------------------------------


@pytest.fixture
def espions(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    appels: dict[str, Any] = {}

    def faux_search(question: str, mode: str = "hybrid", k: int = 5) -> list[dict[str, Any]]:
        appels["search"] = (question, mode, k)
        return [{"article": str(i)} for i in range(k)]

    def faux_reranker(question: str, candidats: list[dict[str, Any]], k: int) -> list[dict[str, Any]]:
        appels["rerank"] = (question, len(candidats), k)
        return candidats[:k]

    import rag.rerank
    import rag.rewrite

    monkeypatch.setattr(r, "search", faux_search)
    monkeypatch.setattr(rag.rerank, "reranker", faux_reranker)
    monkeypatch.setattr(rag.rewrite, "reformuler", lambda q: "incident de confidentialité")
    return appels


def test_sans_options_simple_recherche(espions: dict[str, Any]) -> None:
    assert len(r.retrieve("fuite ?", k=3)) == 3
    assert espions["search"] == ("fuite ?", "hybrid", 3)
    assert "rerank" not in espions


def test_reformulation_ajoutee_a_la_question(espions: dict[str, Any]) -> None:
    r.retrieve("fuite ?", k=3, rewrite=True)
    assert espions["search"][0] == "fuite ?\nincident de confidentialité"


def test_reranking_relit_le_lot_de_candidats(espions: dict[str, Any]) -> None:
    resultats = r.retrieve("fuite ?", k=4, rerank=True, pool=20, mode="vector")
    assert espions["search"] == ("fuite ?", "vector", 20)
    assert espions["rerank"] == ("fuite ?", 20, 4)
    assert len(resultats) == 4


def test_reformulation_et_reranking_combines(espions: dict[str, Any]) -> None:
    r.retrieve("fuite ?", k=2, rewrite=True, rerank=True)
    assert espions["rerank"][0] == "fuite ?\nincident de confidentialité"


def test_pool_par_defaut_mesure_a_20(espions: dict[str, Any]) -> None:
    r.retrieve("fuite ?", rerank=True)
    assert espions["search"][2] == 20


# --- citation ----------------------------------------------------------------


def test_citation_article_entier() -> None:
    assert r.citation({"article": "3.5", "partie": 1, "nb_parties": 1}) == "art. 3.5"


def test_citation_partie_d_article() -> None:
    assert r.citation({"article": "3.5", "partie": 2, "nb_parties": 3}) == "art. 3.5 (2/3)"


def test_citation_article_en_deux_parties() -> None:
    assert r.citation({"article": "3.5", "partie": 1, "nb_parties": 2}) == "art. 3.5 (1/2)"
