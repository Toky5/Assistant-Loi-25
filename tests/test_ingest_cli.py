"""Les commandes d'ingestion enchaînent les bonnes étapes (base et modèles simulés)."""

from pathlib import Path
from typing import Any

import pytest

from ingest import embed, load


def test_load_synchronise_chaque_loi(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    source = tmp_path / "loi.html"
    source.write_text("<html></html>", encoding="utf-8")
    appels: list[Any] = []

    monkeypatch.setattr(load, "SOURCES", [(str(source), "P-39.1"), (str(tmp_path / "absent.html"), "X")])
    monkeypatch.setattr(load, "setup", lambda: appels.append("setup"))
    monkeypatch.setattr(load, "parse_loi", lambda path, loi: [{"loi": loi, "article": "1"}])

    def synchroniser(loi: str, chunks: list[dict[str, Any]]) -> dict[str, int]:
        appels.append((loi, chunks))
        return {"avant": 0, "apres": 1, "desactives": 0}

    monkeypatch.setattr(load, "synchroniser", synchroniser)
    monkeypatch.setattr(load, "count_chunks", lambda: 1)

    load.main()

    assert appels == ["setup", ("P-39.1", [{"loi": "P-39.1", "article": "1"}])]
    sortie = capsys.readouterr().out
    assert "absent, ignoré" in sortie
    assert "total actif en base : 1" in sortie


@pytest.fixture
def faux_embed(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    etat: dict[str, Any] = {"a_encoder": [{"id": 7, "loi": "P-39.1", "article": "3.5", "section": "", "contenu": "x"}]}
    monkeypatch.setattr(embed.embeddings, "dimension", lambda: 384)
    monkeypatch.setattr(embed.embeddings, "encoder_passages", lambda textes: ["[1]" for _ in textes])
    monkeypatch.setattr(embed.db, "setup", lambda: etat.setdefault("setup", True))
    monkeypatch.setattr(embed.db, "setup_vectors", lambda dim: etat.setdefault("dim", dim))
    monkeypatch.setattr(embed.db, "chunks_a_encoder", lambda model: etat["a_encoder"])
    monkeypatch.setattr(embed.db, "save_embeddings", lambda rows, model: etat.setdefault("sauves", (rows, model)))
    return etat


def test_embed_encode_les_chunks_manquants(faux_embed: dict[str, Any]) -> None:
    embed.main()
    assert faux_embed["dim"] == 384
    assert faux_embed["sauves"] == ([(7, "[1]")], embed.embeddings.MODEL)


def test_embed_rien_a_faire(faux_embed: dict[str, Any], capsys: pytest.CaptureFixture[str]) -> None:
    faux_embed["a_encoder"] = []
    embed.main()
    assert "sauves" not in faux_embed
    assert "Rien à encoder" in capsys.readouterr().out
