from typing import Any

import pytest

from rag import rerank


class FauxCrossEncoder:
    def __init__(self, scores: list[float]) -> None:
        self.scores = scores
        self.recu: tuple[str, list[str]] | None = None

    def rerank(self, question: str, textes: list[str]) -> list[float]:
        self.recu = (question, textes)
        return self.scores


def cands(*articles: str) -> list[dict[str, Any]]:
    return [{"loi": "P-39.1", "article": a, "section": "", "contenu": f"texte {a}"} for a in articles]


def test_aucun_candidat_aucun_modele_charge(monkeypatch: pytest.MonkeyPatch) -> None:
    def interdit() -> None:
        raise AssertionError("le modèle ne doit pas être chargé")

    monkeypatch.setattr(rerank, "_model", interdit)
    assert rerank.reranker("question", [], k=5) == []


def test_tri_par_score_decroissant_et_coupe_a_k(monkeypatch: pytest.MonkeyPatch) -> None:
    modele = FauxCrossEncoder([0.1, 2.5, -1.0, 1.2])
    monkeypatch.setattr(rerank, "_model", lambda: modele)

    resultats = rerank.reranker("fuite ?", cands("1", "3.5", "9", "17"), k=2)

    assert [x["article"] for x in resultats] == ["3.5", "17"]
    assert [x["rerank_score"] for x in resultats] == [2.5, 1.2]
    assert all(isinstance(x["rerank_score"], float) for x in resultats)


def test_le_modele_lit_question_et_passages_avec_contexte(monkeypatch: pytest.MonkeyPatch) -> None:
    modele = FauxCrossEncoder([1.0])
    monkeypatch.setattr(rerank, "_model", lambda: modele)
    rerank.reranker("fuite ?", cands("3.5"), k=1)
    assert modele.recu == ("fuite ?", ["P-39.1, article 3.5\ntexte 3.5"])


def test_nombre_de_scores_incoherent_detecte(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(rerank, "_model", lambda: FauxCrossEncoder([1.0]))
    with pytest.raises(ValueError):
        rerank.reranker("q", cands("1", "2"), k=2)


def test_modele_inconnu_liste_les_modeles_disponibles(monkeypatch: pytest.MonkeyPatch) -> None:
    class Refuse:
        def __init__(self, model_name: str) -> None:
            raise ValueError("inconnu")

        @staticmethod
        def list_supported_models() -> list[dict[str, str]]:
            return [{"model": "org/modele-a"}, {"model": "org/modele-b"}]

    monkeypatch.setattr(rerank, "TextCrossEncoder", Refuse)
    rerank._model.cache_clear()
    try:
        with pytest.raises(ValueError, match="org/modele-a"):
            rerank._model()
    finally:
        rerank._model.cache_clear()
