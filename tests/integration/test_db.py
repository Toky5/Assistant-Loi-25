"""Tests d'intégration contre une vraie base Postgres + pgvector.

Ils tournent dans la CI (service Docker) ou en local si TEST_DATABASE_URL est définie :
  docker exec pgvector createdb -U postgres rag_test
  $env:TEST_DATABASE_URL = "postgresql://postgres:<mot de passe>@localhost:5432/rag_test"
  pytest -m integration

ATTENTION : ces tests suppriment et recréent la table chunks. Ne pointe JAMAIS
TEST_DATABASE_URL vers ta vraie base (le test refuse si c'est la même que dans .env).
"""

import os
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

pytestmark = pytest.mark.integration

psycopg = pytest.importorskip("psycopg")
from dotenv import dotenv_values  # noqa: E402
from psycopg import sql  # noqa: E402
from psycopg.conninfo import make_conninfo  # noqa: E402

from rag import db, retrieve  # noqa: E402

TEST_URL = os.getenv("TEST_DATABASE_URL")
ROLE_TEST = "rag_lecteur_test"


def _executer_admin(requete: str) -> None:
    assert TEST_URL
    with psycopg.connect(TEST_URL, autocommit=True) as conn:
        conn.execute(requete)


def _supprimer_role_test() -> None:
    assert TEST_URL
    with psycopg.connect(TEST_URL, autocommit=True) as conn:
        if conn.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (ROLE_TEST,)).fetchone():
            role = sql.Identifier(ROLE_TEST)
            conn.execute(sql.SQL("DROP OWNED BY {}").format(role))
            conn.execute(sql.SQL("DROP ROLE {}").format(role))


@pytest.fixture
def base(monkeypatch: pytest.MonkeyPatch) -> Iterator[Any]:
    if not TEST_URL:
        pytest.skip("TEST_DATABASE_URL absente : tests d'intégration ignorés")
    vraie = dotenv_values(Path(__file__).resolve().parents[2] / ".env").get("DATABASE_URL")
    if vraie and vraie == TEST_URL:
        pytest.fail("TEST_DATABASE_URL pointe vers la base de .env : refus de l'effacer")

    monkeypatch.setattr(db, "DATABASE_URL", TEST_URL)
    _executer_admin("DROP TABLE IF EXISTS chunks")
    db.setup()
    db.setup_vectors(3)
    yield db
    _supprimer_role_test()
    _executer_admin("DROP TABLE IF EXISTS chunks")


def chunk(article: str, contenu: str, partie: int = 1, nb: int = 1, loi: str = "P-39.1") -> dict[str, Any]:
    return {
        "loi": loi,
        "article": article,
        "section": "SECTION TEST",
        "partie": partie,
        "nb_parties": nb,
        "contenu": contenu,
    }


VERSION_1 = [
    chunk("3.5", "Une entreprise doit aviser la Commission en cas d'incident de confidentialité.", 1, 2),
    chunk("3.5", "Elle doit aussi aviser les personnes concernées par l'incident.", 2, 2),
    chunk("12", "Un renseignement personnel ne peut être utilisé qu'aux fins de sa collecte."),
    chunk("23", "Lorsque les fins sont accomplies, l'entreprise doit détruire ou anonymiser le renseignement."),
]


def lignes() -> dict[str, tuple[bool, str | None]]:
    assert TEST_URL
    with psycopg.connect(TEST_URL) as conn:
        rows = conn.execute("SELECT article || ':' || partie, actif, embed_model FROM chunks").fetchall()
    return {r[0]: (r[1], r[2]) for r in rows}


# --- synchronisation ---------------------------------------------------------


def test_synchronisation_idempotente(base: Any) -> None:
    base.synchroniser("P-39.1", VERSION_1)
    bilan = base.synchroniser("P-39.1", VERSION_1)
    assert bilan == {"avant": 4, "apres": 4, "desactives": 0}
    assert base.count_chunks() == 4


def test_article_abroge_desactive(base: Any) -> None:
    base.synchroniser("P-39.1", VERSION_1)
    sans_12 = [c for c in VERSION_1 if c["article"] != "12"]
    assert base.synchroniser("P-39.1", sans_12)["desactives"] == 1

    assert lignes()["12:1"][0] is False
    assert base.count_chunks() == 3
    assert "12" not in [r["article"] for r in retrieve.search("renseignement utilisé fins collecte", mode="text", k=10)]


def test_partie_disparue_desactivee(base: Any) -> None:
    base.synchroniser("P-39.1", VERSION_1)
    fusion = [chunk("3.5", "Version fusionnée en une seule partie de l’article 3.5 sur l’incident."), *VERSION_1[2:]]
    base.synchroniser("P-39.1", fusion)
    etat = lignes()
    assert etat["3.5:1"][0] is True
    assert etat["3.5:2"][0] is False


def test_article_reapparu_reactive(base: Any) -> None:
    base.synchroniser("P-39.1", VERSION_1)
    base.synchroniser("P-39.1", VERSION_1[:3])
    base.synchroniser("P-39.1", VERSION_1)
    assert lignes()["23:1"][0] is True


def test_garde_fou_fichier_source_suspect(base: Any) -> None:
    base.synchroniser("P-39.1", VERSION_1)
    with pytest.raises(ValueError, match="Refus de synchroniser"):
        base.synchroniser("P-39.1", VERSION_1[:1])  # 1 chunk au lieu de 4 : page d'erreur ?
    assert base.count_chunks() == 4  # transaction annulée : rien n'a changé


def test_aucun_chunk_refuse(base: Any) -> None:
    with pytest.raises(ValueError, match="aucun article"):
        base.synchroniser("P-39.1", [])


def test_les_autres_lois_ne_sont_pas_touchees(base: Any) -> None:
    base.synchroniser("P-39.1", VERSION_1)
    base.synchroniser("LPRPDE", [chunk("5", "Texte fédéral de test suffisamment long pour être indexé.", loi="LPRPDE")])
    assert base.count_chunks("P-39.1") == 4
    assert base.count_chunks("LPRPDE") == 1


def test_texte_modifie_invalide_le_vecteur(base: Any) -> None:
    base.synchroniser("P-39.1", VERSION_1)
    a_encoder = base.chunks_a_encoder("modele-test")
    base.save_embeddings([(c["id"], "[1,0,0]") for c in a_encoder], "modele-test")
    assert base.chunks_a_encoder("modele-test") == []

    modifiee = [dict(c) for c in VERSION_1]
    modifiee[2]["contenu"] = "Nouveau texte de l'article 12 après une modification législative."
    base.synchroniser("P-39.1", modifiee)

    (perime,) = base.chunks_a_encoder("modele-test")
    assert perime["article"] == "12"
    with psycopg.connect(TEST_URL) as conn:
        row = conn.execute("SELECT embedding FROM chunks WHERE article = '12'").fetchone()
    assert row is not None and row[0] is None  # l'ancien vecteur n'est plus servi


def test_changement_de_modele_reencode_tout(base: Any) -> None:
    base.synchroniser("P-39.1", VERSION_1)
    base.save_embeddings([(c["id"], "[1,0,0]") for c in base.chunks_a_encoder("modele-a")], "modele-a")
    assert len(base.chunks_a_encoder("modele-b")) == 4


@pytest.mark.parametrize("dim", [0, -1, 2001, 3.0, "3", True])
def test_dimension_invalide_refusee(base: Any, dim: Any) -> None:
    with pytest.raises(ValueError):
        base.setup_vectors(dim)


def test_changement_de_dimension_recree_la_colonne(base: Any) -> None:
    base.synchroniser("P-39.1", VERSION_1)
    base.save_embeddings([(c["id"], "[1,0,0]") for c in base.chunks_a_encoder("m")], "m")
    base.setup_vectors(4)
    assert len(base.chunks_a_encoder("m")) == 4  # tous à ré-encoder


# --- recherche et injection SQL ------------------------------------------------

INJECTIONS = [
    "'; DROP TABLE chunks; --",
    "' OR '1'='1",
    "\\'; DELETE FROM chunks; --",
    "%(k)s %s %(vec)s",
    "$$; DROP TABLE chunks; $$",
    "') UNION SELECT NULL, NULL, NULL --",
    "& | ! <-> :* ( )",  # opérateurs de recherche plein texte
    "incident' ; SELECT pg_sleep(10); --",
]


@pytest.fixture
def corpus(base: Any, monkeypatch: pytest.MonkeyPatch) -> Any:
    base.synchroniser("P-39.1", VERSION_1)
    vecteurs = {"3.5": "[1,0,0]", "12": "[0,1,0]", "23": "[0,0,1]"}
    for c in base.chunks_a_encoder("m"):
        base.save_embeddings([(c["id"], vecteurs[c["article"]])], "m")
    monkeypatch.setattr(retrieve, "encoder_question", lambda q: "[0.9,0.1,0]")
    return base


def test_recherche_texte(corpus: Any) -> None:
    resultats = retrieve.search("détruire anonymiser", mode="text", k=3)
    assert resultats[0]["article"] == "23"


def test_recherche_vectorielle(corpus: Any) -> None:
    assert retrieve.search("peu importe", mode="vector", k=1)[0]["article"] == "3.5"


def test_recherche_hybride(corpus: Any) -> None:
    articles = [r["article"] for r in retrieve.search("incident confidentialité", mode="hybrid", k=5)]
    assert articles[0] == "3.5"


@pytest.mark.parametrize("attaque", INJECTIONS)
@pytest.mark.parametrize("mode", ["text", "vector", "hybrid"])
def test_injections_sql_neutralisees(corpus: Any, attaque: str, mode: str) -> None:
    resultats = retrieve.search(attaque, mode=mode, k=5)
    assert isinstance(resultats, list)
    assert corpus.count_chunks() == 4  # la table existe toujours, intacte


def test_octet_nul_refuse_par_postgres(corpus: Any) -> None:
    # C'est pour cela que l'API nettoie les questions (app.securite.nettoyer_question).
    with pytest.raises(psycopg.Error):
        retrieve.search("fuite\x00", mode="text")


# --- rôle en lecture seule ---------------------------------------------------------


def test_role_lecture_seule(corpus: Any) -> None:
    corpus.creer_role_lecture(ROLE_TEST, "mot-de-passe-de-test")
    corpus.creer_role_lecture(ROLE_TEST, "mot-de-passe-de-test")  # idempotent
    assert TEST_URL
    url_lecteur = make_conninfo(TEST_URL, user=ROLE_TEST, password="mot-de-passe-de-test")

    with psycopg.connect(url_lecteur) as conn:
        row = conn.execute("SELECT count(*) FROM chunks").fetchone()
        assert row is not None and row[0] == 4
        delai = conn.execute("SHOW statement_timeout").fetchone()
        assert delai is not None and delai[0] == "5s"

    for ecriture in [
        "DELETE FROM chunks",
        "UPDATE chunks SET actif = false",
        "INSERT INTO chunks (loi, article, contenu) VALUES ('x', 'x', 'x')",
        "DROP TABLE chunks",
        "TRUNCATE chunks",
    ]:
        with psycopg.connect(url_lecteur) as conn, pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute(ecriture)

    assert corpus.count_chunks() == 4
