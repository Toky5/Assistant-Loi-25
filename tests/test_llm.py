from types import SimpleNamespace
from typing import Any

import pytest

from rag import llm


class FauxOpenAI:
    dernier: "FauxOpenAI | None" = None

    def __init__(self, **kwargs: Any) -> None:
        self.kwargs = kwargs
        self.requetes: list[dict[str, Any]] = []
        self.contenu: str | None = "  Réponse du modèle [art. 3.5].  \n"
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))
        FauxOpenAI.dernier = self

    def _create(self, **kwargs: Any) -> Any:
        self.requetes.append(kwargs)
        message = SimpleNamespace(content=self.contenu)
        return SimpleNamespace(choices=[SimpleNamespace(message=message)])


@pytest.fixture
def faux(monkeypatch: pytest.MonkeyPatch) -> Any:
    monkeypatch.setattr(llm, "OpenAI", FauxOpenAI)
    llm.client.cache_clear()
    yield
    llm.client.cache_clear()


def test_cle_absente(faux: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    with pytest.raises(ValueError, match="GROQ_API_KEY"):
        llm.client()


def test_client_configure_pour_groq_avec_delai_et_reessais(faux: Any) -> None:
    llm.client()
    assert FauxOpenAI.dernier is not None
    assert FauxOpenAI.dernier.kwargs == {
        "api_key": "cle-de-test",
        "base_url": "https://api.groq.com/openai/v1",
        "timeout": llm.TIMEOUT_S,
        "max_retries": llm.MAX_RETRIES,
    }
    assert llm.TIMEOUT_S <= 60  # jamais l'attente de 10 minutes par défaut du SDK


def test_client_cree_une_seule_fois(faux: Any) -> None:
    assert llm.client() is llm.client()


def test_complete(faux: Any) -> None:
    assert llm.complete("consignes", "question") == "Réponse du modèle [art. 3.5]."
    assert FauxOpenAI.dernier is not None
    (requete,) = FauxOpenAI.dernier.requetes
    assert requete == {
        "model": llm.LLM_MODEL,
        "temperature": 0,
        "max_tokens": llm.MAX_TOKENS,
        "messages": [
            {"role": "system", "content": "consignes"},
            {"role": "user", "content": "question"},
        ],
    }


def test_contenu_absent_donne_une_chaine_vide(faux: Any) -> None:
    llm.client()
    assert FauxOpenAI.dernier is not None
    FauxOpenAI.dernier.contenu = None
    assert llm.complete("consignes", "question") == ""
