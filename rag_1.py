import re
from pathlib import Path
from bs4 import BeautifulSoup

JUNK = "div.HistoricalNote, div.HistoryLink, span.Hidden, span.tooltipInfo, a.linkOtherLang"
INACTIF = re.compile(r"^\(?(Abrogé|Remplacé|Omis|Modifié)\)?\.?$", re.I)


def normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def parse_loi(html_path: Path, loi: str) -> list[dict]:
    soup = BeautifulSoup(html_path.read_text(encoding="utf-8"), "lxml")
    articles = []
    section_courante = ""

    for el in soup.select("div.Heading, div.section"):
        classes = el.get("class", [])

        if "Heading" in classes:
            titre = normalize(el.get_text(" ", strip=True))
            if titre.upper().startswith("SECTION"):
                section_courante = titre
            continue

        label = el.select_one("span.Label-Section")
        numero = label.get_text(strip=True).rstrip(".") if label else None

        for junk in el.select(JUNK):
            junk.decompose()

        texte = normalize(el.get_text(" ", strip=True))
        texte = re.sub(rf"^{re.escape(numero)}\s*\.\s*", "", texte) if numero else texte

        if not numero or INACTIF.match(texte) or len(texte) < 40:
            continue

        articles.append({
            "loi": loi,
            "article": numero,
            "section": section_courante,
            "contenu": texte,
        })

    return articles


if __name__ == "__main__":
    arts = parse_loi(Path("data/raw/p39-1.html"), "P-39.1")
    print(f"{len(arts)} articles retenus")
    for a in arts[:2]:
        print(f"\n[art. {a['article']}] {a['section']}")
        print(a["contenu"][:200])