from pathlib import Path

import pytest

from ingest.parse import FRONTIERE, TAILLE_MAX, decouper, normalize, parse_loi

MINI = Path(__file__).parent / "fixtures" / "loi_mini.html"
REEL = Path("data/raw/p39-1.html")


@pytest.fixture(scope="module")
def chunks() -> list[dict]:
    return parse_loi(MINI, "P-39.1")


def par_article(chunks: list[dict], article: str) -> list[dict]:
    return [c for c in chunks if c["article"] == article]


# --- normalize ---------------------------------------------------------------


def test_normalize_ramene_les_blancs_a_une_espace() -> None:
    assert normalize("  un\n\tdeux   trois   ") == "un deux trois"


# --- decouper ----------------------------------------------------------------


def test_texte_court_reste_entier() -> None:
    assert decouper("Court.", taille_max=100) == ["Court."]


def test_texte_a_la_limite_exacte_rendu_tel_quel() -> None:
    texte = "Aaaa.  " + "B" * 93  # 100 caractères, avec deux espaces conservées
    assert decouper(texte, taille_max=100) == [texte]


def test_deux_morceaux_qui_tiennent_pile_dans_la_limite_sont_regroupes() -> None:
    # 10 + 1 espace + 10 = 21 caractères : exactement la limite, donc un seul chunk.
    texte = "Aaaaaaaaa. Bbbbbbbbb. Ccccccccc"
    assert decouper(texte, taille_max=21) == ["Aaaaaaaaa. Bbbbbbbbb.", "Ccccccccc"]


def test_texte_long_coupe_sans_perte() -> None:
    phrases = [f"Phrase numéro {i} qui parle de renseignements personnels." for i in range(40)]
    texte = " ".join(phrases)
    parties = decouper(texte, taille_max=300)

    assert len(parties) > 1
    assert all(len(p) <= 300 for p in parties)
    assert " ".join(parties) == texte  # aucun mot perdu ni dupliqué


def test_coupe_les_enumerations_au_point_virgule() -> None:
    texte = "Elle peut communiquer: " + " ".join(f"{i}° à l’organisme numéro {i};" for i in range(1, 30))
    parties = decouper(texte, taille_max=200)

    assert len(parties) > 1
    assert all(len(p) <= 200 for p in parties)
    assert all(p[0].isdigit() or p.startswith("Elle") for p in parties)


def test_ne_coupe_pas_une_reference_comme_chapitre_a_2_1() -> None:
    assert FRONTIERE.split("la loi (chapitre A-2.1) prévoit") == ["la loi (chapitre A-2.1) prévoit"]


def test_ne_coupe_pas_devant_une_minuscule() -> None:
    assert FRONTIERE.split("voir l’art. suivant pour la suite") == ["voir l’art. suivant pour la suite"]


def test_coupe_devant_une_majuscule_ou_un_alinea() -> None:
    assert FRONTIERE.split("Fin. Début; 2° suite") == ["Fin.", "Début;", "2° suite"]


def test_morceau_sans_frontiere_n_est_pas_coupe_au_milieu() -> None:
    texte = "x" * 50 + " " + "y" * 50
    assert decouper(texte, taille_max=60) == [texte]


# --- parse_loi ---------------------------------------------------------------


def test_articles_retenus(chunks: list[dict]) -> None:
    assert sorted({c["article"] for c in chunks}) == ["1", "10", "3.5", "4.1"]


def test_articles_abroges_remplaces_et_trop_courts_ecartes(chunks: list[dict]) -> None:
    articles = {c["article"] for c in chunks}
    assert "24" not in articles  # (Remplacé).
    assert "25" not in articles  # (Abrogé).
    assert "26" not in articles  # moins de 40 caractères


def test_numero_et_notes_historiques_retires_du_texte(chunks: list[dict]) -> None:
    (art1,) = par_article(chunks, "1")
    assert art1["contenu"].startswith("La présente loi")
    assert "1993" not in art1["contenu"]
    assert "c. 17" not in art1["contenu"]

    (art10,) = par_article(chunks, "10")
    assert "2006" not in art10["contenu"]  # note de modification collée au texte


def test_section_courante_suivie_et_nettoyee(chunks: list[dict]) -> None:
    assert par_article(chunks, "1")[0]["section"] == "SECTION I APPLICATION ET INTERPRÉTATION"
    assert par_article(chunks, "3.5")[0]["section"] == "SECTION I.1 RESPONSABILITÉS RELATIVES À LA PROTECTION"
    # Un titre « § 1 » ne change pas la section.
    assert par_article(chunks, "10")[0]["section"].startswith("SECTION I.1")
    assert par_article(chunks, "4.1")[0]["section"] == "SECTION II COLLECTE DE RENSEIGNEMENTS PERSONNELS"


def test_article_long_decoupe_en_parties_numerotees(chunks: list[dict]) -> None:
    parties = par_article(chunks, "3.5")
    assert len(parties) >= 2
    assert [p["partie"] for p in parties] == list(range(1, len(parties) + 1))
    assert all(p["nb_parties"] == len(parties) for p in parties)
    assert all(len(p["contenu"]) <= TAILLE_MAX for p in parties)
    assert "chapitre A-2.1" in " ".join(p["contenu"] for p in parties)


def test_article_court_en_une_seule_partie(chunks: list[dict]) -> None:
    (art,) = par_article(chunks, "4.1")
    assert (art["partie"], art["nb_parties"], art["loi"]) == (1, 1, "P-39.1")


@pytest.mark.skipif(not REEL.exists(), reason="texte de loi non téléchargé (data/raw/p39-1.html)")
def test_non_regression_sur_le_vrai_texte() -> None:
    chunks = parse_loi(REEL, "P-39.1")
    assert len({c["article"] for c in chunks}) == 167
    assert len(chunks) == 205
    assert max(len(c["contenu"]) for c in chunks) <= 1000


def test_seuil_de_40_caracteres(tmp_path: Path) -> None:
    def article(numero: str, texte: str) -> str:
        return f'<div class="section"><span class="Label-Section"> {numero}<span>.</span> </span> {texte}</div>'

    html = "<html><body>" + article("1", "x" * 39) + article("2", "y" * 40) + "</body></html>"
    source = tmp_path / "loi.html"
    source.write_text(html, encoding="utf-8")
    chunks = parse_loi(source, "TEST")
    assert [c["article"] for c in chunks] == ["2"]  # 40 caractères : gardé ; 39 : écarté
