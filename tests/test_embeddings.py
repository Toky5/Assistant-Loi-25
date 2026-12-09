from typing import Any

import pytest

from rag import embeddings as e


class FauxModele:
    def __init__(self) -> None:
        self.textes: list[str] = []
        self.batch_size: int | None = None

    def embed(self, textes: list[str], batch_size: int = 256) -> list[list[float]]:
        self.textes.extend(textes)
        self.batch_size = batch_size
        return [[0.5, -0.25, 1.0] for _ in textes]


@pytest.fixture
def modele(monkeypatch: pytest.MonkeyPatch) -> FauxModele:
    m = FauxModele()
    monkeypatch.setattr(e, "_model", lambda: m)
    return m


def test_format_pgvector() -> None:
    assert e.to_pg([0.1, -0.25, 3]) == "[0.100000,-0.250000,3.000000]"


def test_passage_porte_loi_article_et_section() -> None:
    chunk: dict[str, Any] = {"loi": "P-39.1", "article": "3.5", "section": "SECTION I.1", "contenu": "Texte."}
    assert e.texte_passage(chunk) == "P-39.1, article 3.5 — SECTION I.1\nTexte."


def test_passage_sans_section() -> None:
    chunk: dict[str, Any] = {"loi": "P-39.1", "article": "2", "section": "", "contenu": "Texte."}
    assert e.texte_passage(chunk) == "P-39.1, article 2\nTexte."


def test_question_sans_prefixe_hors_e5(modele: FauxModele, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(e, "_E5", False)
    assert e.encoder_question("fuite ?") == "[0.500000,-0.250000,1.000000]"
    assert modele.textes == ["fuite ?"]


def test_prefixes_e5(modele: FauxModele, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(e, "_E5", True)
    e.encoder_question("fuite ?")
    e.encoder_passages(["texte A", "texte B"])
    assert modele.textes == ["query: fuite ?", "passage: texte A", "passage: texte B"]


def test_passages_encodes_par_lots(modele: FauxModele, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(e, "_E5", False)
    vecteurs = e.encoder_passages(["a", "b", "c"], batch_size=2)
    assert len(vecteurs) == 3
    assert modele.batch_size == 2


def test_dimension(modele: FauxModele) -> None:
    assert e.dimension() == 3


def test_modele_charge_avec_le_nom_configure(monkeypatch: pytest.MonkeyPatch) -> None:
    class Capture:
        def __init__(self, model_name: str) -> None:
            self.model_name = model_name

    monkeypatch.setattr(e, "TextEmbedding", Capture)
    e._model.cache_clear()
    try:
        assert e._model().model_name == e.MODEL
    finally:
        e._model.cache_clear()
