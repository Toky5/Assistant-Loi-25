from typing import Any

import pytest

from eval import run_eval as ev


def test_articles_classes_sans_doublon_dans_l_ordre() -> None:
    resultats = [{"article": a} for a in ["3.5", "3.7", "3.5", "17", "3.7"]]
    assert ev.articles_classes(resultats) == ["3.5", "3.7", "17"]


def test_seuil_parfait_quand_les_scores_se_separent() -> None:
    seuil, exactitude = ev.meilleur_seuil([2.0, 3.0, 5.0], [-4.0, 0.5])
    assert exactitude == 1.0
    assert seuil == 2.0  # « répondre si score >= seuil » : le plus petit score dans le sujet


def test_seuil_inclusif() -> None:
    # Un score exactement au seuil doit être compté comme « répondre ».
    assert ev.meilleur_seuil([1.0], [0.0]) == (1.0, 1.0)


def test_seuil_avec_chevauchement_prend_le_plus_bas_a_egalite() -> None:
    # 1.0 et 3.0 donnent tous deux 80 % : on garde le plus bas, qui refuse moins.
    assert ev.meilleur_seuil([1.0, 3.0, 4.0], [2.0, 0.0]) == (1.0, 0.8)


def test_seuil_sans_scores() -> None:
    assert ev.meilleur_seuil([], []) == (0.0, 0.0)


def test_rappel() -> None:
    classements = [["3.5", "17", "8"], ["2", "9"], ["4.1"]]
    attendus = [["17"], ["8"], ["4.1", "9"]]
    assert ev.rappel(classements, attendus, 1) == pytest.approx(1 / 3)
    assert ev.rappel(classements, attendus, 2) == pytest.approx(2 / 3)
    assert ev.rappel([], [], 5) == 0.0


def test_rappel_refuse_des_listes_de_tailles_differentes() -> None:
    with pytest.raises(ValueError):
        ev.rappel([["1"]], [["1"], ["2"]], 1)


GOLDEN: list[dict[str, Any]] = [
    {"question": "q1", "articles": ["3.5"], "type": "loi"},  # trouvé au rang 1
    {"question": "q2", "articles": ["17", "18"], "type": "courant"},  # trouvé au rang 2
    {"question": "q3", "articles": ["23"], "type": "courant"},  # absent
    {"question": "q5", "articles": ["9"], "type": "anglais"},  # exactement au rang 5 : compté
    {"question": "q4", "articles": [], "type": "hors_sujet"},
]

CLASSEMENTS = {
    "q1": (["3.5", "8"], 3.0),
    "q2": (["9", "17", "17", "18"], 2.0),
    "q3": (["1", "2", "3", "4", "5", "23"], 1.5),  # au rang 6 : hors des 5 premiers
    "q4": (["2"], -5.0),
    "q5": (["1", "2", "3", "4", "9", "9"], 2.5),
}


@pytest.fixture
def faux_retrieve(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    appels: list[dict[str, Any]] = []

    def retrieve(question: str, **kwargs: Any) -> list[dict[str, Any]]:
        appels.append({"question": question, **kwargs})
        articles, score = CLASSEMENTS[question]
        return [{"article": a, "rerank_score": score} for a in articles]

    monkeypatch.setattr(ev, "retrieve", retrieve)
    return appels


def test_evaluer_calcule_hit_mrr_et_detail(faux_retrieve: list[dict[str, Any]]) -> None:
    out = ev.evaluer(GOLDEN, "hybrid+rerank", k=5, pool=15)

    assert out["hit"] == pytest.approx(3 / 4)
    assert out["mrr"] == pytest.approx((1 + 1 / 2 + 0 + 1 / 5) / 4)
    assert out["par_type"] == {"loi": 1.0, "courant": 0.5, "anglais": 1.0}
    assert out["echecs"] == [("q3", ["23"], ["1", "2", "3", "4", "5"])]
    assert out["refus"] == (1.5, 1.0)  # q4 (-5) refusé, les autres (>= 1.5) acceptés
    assert faux_retrieve[0] == {
        "question": "q1",
        "k": 15,
        "mode": "hybrid",
        "rewrite": False,
        "rerank": True,
        "pool": 15,
    }


def test_evaluer_sans_scores_de_reranking(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ev, "retrieve", lambda q, **kw: [{"article": "3.5"}])
    out = ev.evaluer(GOLDEN[:1], "hybrid", k=5)
    assert out["refus"] is None
    assert out["hit"] == 1.0


def test_evaluer_sans_question_hors_sujet_pas_de_seuil(faux_retrieve: list[dict[str, Any]]) -> None:
    out = ev.evaluer(GOLDEN[:3], "hybrid+rerank", k=5)
    assert out["refus"] is None  # un seuil n'a de sens qu'avec des questions à refuser


def test_evaluer_latence_par_question(faux_retrieve: list[dict[str, Any]], monkeypatch: pytest.MonkeyPatch) -> None:
    instants = iter([10.0, 14.0])
    monkeypatch.setattr(ev.time, "perf_counter", lambda: next(instants))
    out = ev.evaluer(GOLDEN, "hybrid", k=5)
    assert out["ms"] == pytest.approx(4000 / len(GOLDEN))


def test_rappel_candidats_demande_assez_de_resultats(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    demandes: list[int] = []

    def retrieve(question: str, k: int) -> list[dict[str, Any]]:
        demandes.append(k)
        return [{"article": str(i)} for i in range(k)]

    monkeypatch.setattr(ev, "retrieve", retrieve)
    ev.rappel_candidats([{"question": "q", "articles": ["15"], "type": "loi"}], tailles=(10, 20))
    assert demandes == [40]  # deux fois la plus grande taille : les doublons d'articles sont retirés
    sortie = capsys.readouterr().out
    assert "rappel@10  0%" in sortie
    assert "rappel@20  100%" in sortie


def test_evaluer_refuse_un_jeu_sans_question_dans_le_sujet(faux_retrieve: list[dict[str, Any]]) -> None:
    with pytest.raises(ValueError):
        ev.evaluer([g for g in GOLDEN if not g["articles"]], "hybrid", k=5)


def test_jeu_de_reference_bien_forme() -> None:
    import json

    lignes = [json.loads(x) for x in ev.GOLDEN.read_text(encoding="utf-8").splitlines() if x.strip()]
    assert len(lignes) >= 60
    assert all(set(x) == {"question", "articles", "type"} for x in lignes)
    assert {x["type"] for x in lignes} == {"loi", "courant", "anglais", "hors_sujet"}
    assert all((x["type"] == "hors_sujet") == (x["articles"] == []) for x in lignes)
    assert len({x["question"] for x in lignes}) == len(lignes)  # aucune question en double
