import json
from collections.abc import Iterator
from pathlib import Path

import pytest

from rag import rewrite


@pytest.fixture
def llm(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[list[str]]:
    appels: list[str] = []

    def faux_complete(system: str, question: str) -> str:
        appels.append(question)
        return f"reformulation de {question}"

    monkeypatch.setattr(rewrite, "complete", faux_complete)
    monkeypatch.setattr(rewrite, "CACHE", tmp_path / "data" / "cache" / "rewrites.json")
    rewrite._reformuler_llm.cache_clear()
    yield appels
    rewrite._reformuler_llm.cache_clear()


def test_par_defaut_aucune_question_ecrite_sur_disque(llm: list[str], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("REWRITE_CACHE", "0")
    assert rewrite.reformuler("fuite ?") == "reformulation de fuite ?"
    assert not rewrite.CACHE.exists()  # les questions des visiteurs ne sont jamais stockées


def test_cache_memoire_evite_un_second_appel(llm: list[str], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("REWRITE_CACHE", "0")
    rewrite.reformuler("fuite ?")
    rewrite.reformuler("fuite ?")
    assert llm == ["fuite ?"]


def test_cache_disque_pour_l_evaluation(llm: list[str], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("REWRITE_CACHE", "1")
    rewrite.reformuler("fuite ?")

    contenu = json.loads(rewrite.CACHE.read_text(encoding="utf-8"))
    assert contenu == {f"{rewrite.LLM_MODEL}::fuite ?": "reformulation de fuite ?"}
    assert list(rewrite.CACHE.parent.glob("*.tmp")) == []  # écriture atomique : aucun reste

    rewrite._reformuler_llm.cache_clear()
    assert rewrite.reformuler("fuite ?") == "reformulation de fuite ?"
    assert llm == ["fuite ?"]  # relu depuis le disque, pas de nouvel appel


def test_cache_disque_lisible(llm: list[str], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("REWRITE_CACHE", "1")
    rewrite.reformuler("Qu’est-ce qu’un incident ?")
    assert "Qu’est-ce qu’un incident ?" in rewrite.CACHE.read_text(encoding="utf-8")  # accents en clair


def test_cache_disque_conserve_les_entrees_existantes(llm: list[str], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("REWRITE_CACHE", "1")
    rewrite.reformuler("question A")
    rewrite.reformuler("question B")
    contenu = json.loads(rewrite.CACHE.read_text(encoding="utf-8"))
    assert len(contenu) == 2
