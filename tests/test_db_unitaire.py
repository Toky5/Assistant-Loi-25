"""Vérifications de rag/db.py qui ont lieu avant toute connexion à la base."""

import importlib

import dotenv
import pytest

from rag import db


def test_sans_database_url_le_module_refuse_de_demarrer(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DATABASE_URL")
    monkeypatch.setattr(dotenv, "load_dotenv", lambda *a, **k: False)  # ignorer le .env local
    try:
        with pytest.raises(ValueError, match="DATABASE_URL absente"):
            importlib.reload(db)
    finally:
        monkeypatch.undo()
        importlib.reload(db)


def test_synchroniser_refuse_une_liste_vide_sans_se_connecter() -> None:
    with pytest.raises(ValueError, match="aucun article"):
        db.synchroniser("P-39.1", [])


def test_synchroniser_refuse_un_melange_de_lois_sans_se_connecter() -> None:
    chunks = [{"loi": "P-39.1", "article": "1", "partie": 1}, {"loi": "LPRPDE", "article": "2", "partie": 1}]
    with pytest.raises(ValueError, match="appartenir à la loi"):
        db.synchroniser("P-39.1", chunks)


@pytest.mark.parametrize("dim", [0, 2001, 3.0, "3", True])
def test_dimension_invalide_refusee_sans_se_connecter(dim: object) -> None:
    with pytest.raises(ValueError, match="dimension invalide"):
        db.setup_vectors(dim)  # type: ignore[arg-type]
