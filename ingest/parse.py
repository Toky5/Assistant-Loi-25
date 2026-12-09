"""Parse un texte de loi LegisQuébec en chunks prêts pour l'indexation."""

import re
from pathlib import Path

from bs4 import BeautifulSoup

JUNK = "div.HistoricalNote, div.HistoryLink, span.Hidden, span.tooltipInfo, a.linkOtherLang"
INACTIF = re.compile(r"^\(?(Abrogé|Remplacé|Omis|Modifié)\)?\.?\s*$", re.I)
TAILLE_MAX = 900

# Coupe après un point ou un point-virgule, mais seulement devant le début
# d'une nouvelle unité : un alinéa numéroté (1°) ou une majuscule.
FRONTIERE = re.compile(r"(?<=[.;])\s+(?=\d+\s*°|[A-ZÀ-ÜÉÈ])")


def normalize(texte: str) -> str:
    return re.sub(r"\s+", " ", texte).strip()


def decouper(texte: str, taille_max: int = TAILLE_MAX) -> list[str]:
    if len(texte) <= taille_max:
        return [texte]

    parties, courant = [], ""

    for morceau in FRONTIERE.split(texte):
        if courant and len(courant) + len(morceau) + 1 > taille_max:
            parties.append(courant.strip())
            courant = morceau
        else:
            courant = f"{courant} {morceau}" if courant else morceau

    if courant.strip():
        parties.append(courant.strip())

    return parties


def parse_loi(html_path: Path, loi: str) -> list[dict]:
    soup = BeautifulSoup(html_path.read_text(encoding="utf-8"), "lxml")
    chunks = []
    section = ""

    for el in soup.select("div.Heading, div.section"):
        if "Heading" in (el.get("class") or []):
            titre = normalize(el.get_text(" "))  # normalize() retire déjà les blancs
            if titre.upper().startswith("SECTION"):
                section = re.sub(r"\s*\d{4},\s*c\..*$", "", titre).strip()
            continue

        label = el.select_one("span.Label-Section")
        if not label:
            continue
        numero = label.get_text(strip=True).rstrip(".")

        for junk in el.select(JUNK):
            junk.decompose()

        texte = normalize(el.get_text(" "))
        texte = re.sub(rf"^{re.escape(numero)}\s*\.\s*", "", texte)
        texte = re.sub(r"\s*\d{4},\s*c\.\s*[\w\-]+\s*,?\s*a\.\s*[\d\.]+\s*;?", "", texte).strip()

        actif = not INACTIF.match(texte)
        if not actif or len(texte) < 40:
            continue

        parties = decouper(texte)
        for i, partie in enumerate(parties, start=1):
            chunks.append(
                {
                    "loi": loi,
                    "article": numero,
                    "section": section,
                    "partie": i,
                    "nb_parties": len(parties),
                    "contenu": partie,
                }
            )

    return chunks


if __name__ == "__main__":
    import statistics
    import sys

    path = Path(sys.argv[1] if len(sys.argv) > 1 else "data/raw/p39-1.html")
    chunks = parse_loi(path, "P-39.1")

    articles = {c["article"] for c in chunks}
    longueurs = [len(c["contenu"]) for c in chunks]
    decoupes = {c["article"] for c in chunks if c["nb_parties"] > 1}

    print(f"{len(articles)} articles actifs -> {len(chunks)} chunks")
    print(f"longueur: min={min(longueurs)} mediane={int(statistics.median(longueurs))} max={max(longueurs)}")
    print(f"articles decoupes en plusieurs parties: {len(decoupes)}")
    print()

    for c in chunks[:2]:
        print(f"[art. {c['article']} | partie {c['partie']}/{c['nb_parties']}] {c['section']}")
        print(f"  {c['contenu'][:160]}...")
        print()
