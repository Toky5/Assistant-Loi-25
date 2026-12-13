"""Capture l'interface en marche et assemble un diaporama de démonstration.

Il prend des captures de l'écran de l'application (rien autour) et, si ffmpeg est installé,
en fait un GIF (pour le README), un MP4 et un WebM (pour un site portfolio).

Usage (le serveur doit tourner, avec la vraie base) :
    python scripts/capturer_demo.py --url http://127.0.0.1:8000 --sortie docs/demo

Les réponses sont celles de VOTRE serveur : pour une démo fidèle, lancez-le avec la vraie
base et la vraie clé, pas avec le serveur factice des tests.
"""

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

LARGEUR, HAUTEUR = 900, 1010
ZOOM = 0.8  # réduit la page pour qu'une réponse avec ses extraits tienne dans la capture

QUESTION_INCIDENT = "Un hacker a volé notre base de clients, on fait quoi ?"
QUESTION_AMENDE = "Quelle est l’amende maximale ?"
QUESTION_HORS_SUJET = "Quelle est la capitale de l’Australie ?"

# (fichier, secondes à l'écran). L'ordre est celui du diaporama.
DIAPOSITIVES = [
    ("1-accueil", 3.0),
    ("2-question", 2.5),
    ("3-attente", 1.5),
    ("4-incident", 5.5),
    ("5-amende", 5.5),
    ("6-hors-sujet", 3.5),
]
FONDU = 0.5


def champ(page: Page):
    return page.get_by_label("Votre question")


def ouvrir(page: Page, url: str) -> None:
    page.goto(url)
    champ(page).wait_for()
    page.evaluate(f"document.documentElement.style.zoom = {ZOOM}")


def montrer_reponses(page: Page) -> None:
    """Si une réponse très longue dépasse l'écran, affiche le bas de la page."""
    page.evaluate("window.scrollTo(0, document.documentElement.scrollHeight)")
    page.wait_for_timeout(200)


def envoyer_et_attendre(page: Page, question: str) -> None:
    champ(page).fill(question)
    champ(page).press("Enter")
    page.locator(".reponse[aria-busy=false]").first.wait_for(timeout=60_000)
    page.wait_for_timeout(500)  # fin de l'animation d'apparition


def capturer(url: str, sortie: Path) -> None:
    sortie.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        navigateur = pw.chromium.launch()
        contexte = navigateur.new_context(viewport={"width": LARGEUR, "height": HAUTEUR}, device_scale_factor=1)
        page = contexte.new_page()

        ouvrir(page, url)
        page.screenshot(path=sortie / "1-accueil.png")

        champ(page).fill(QUESTION_INCIDENT)
        page.screenshot(path=sortie / "2-question.png")

        champ(page).press("Enter")
        page.wait_for_timeout(350)
        page.screenshot(path=sortie / "3-attente.png")
        page.locator(".reponse[aria-busy=false]").first.wait_for(timeout=60_000)
        page.wait_for_timeout(500)
        montrer_reponses(page)
        page.screenshot(path=sortie / "4-incident.png")

        # Chaque scène repart d'une page neuve : une seule question à l'écran.
        ouvrir(page, url)
        envoyer_et_attendre(page, QUESTION_AMENDE)
        bouton = page.get_by_role("button", name="Voir les extraits consultés")
        if bouton.count():
            bouton.first.click()
            page.wait_for_timeout(500)
        montrer_reponses(page)
        page.screenshot(path=sortie / "5-amende.png")

        ouvrir(page, url)
        envoyer_et_attendre(page, QUESTION_HORS_SUJET)
        montrer_reponses(page)
        page.screenshot(path=sortie / "6-hors-sujet.png")

        navigateur.close()


def assembler(sortie: Path) -> None:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        print("ffmpeg absent : captures PNG seulement (installez ffmpeg pour le GIF et la vidéo).")
        return

    entrees: list[str] = []
    for nom, duree in DIAPOSITIVES:
        entrees += ["-loop", "1", "-t", str(duree + FONDU), "-i", str(sortie / f"{nom}.png")]

    # Fondu enchaîné entre chaque diapositive.
    filtres, courant, decalage = [], "[0:v]", 0.0
    for i in range(1, len(DIAPOSITIVES)):
        decalage += DIAPOSITIVES[i - 1][1]
        etiquette = f"[v{i}]"
        filtres.append(f"{courant}[{i}:v]xfade=transition=fade:duration={FONDU}:offset={decalage}{etiquette}")
        courant = etiquette
    base = ["-filter_complex", ";".join(filtres)]
    carte = ["-map", courant]

    def lancer(args: list[str]) -> None:
        subprocess.run([ffmpeg, "-y", "-loglevel", "error", *entrees, *args], check=True)  # noqa: S603

    # MP4 : lisible partout, léger. Dimensions paires obligatoires.
    lancer(
        [
            *base,
            *carte,
            "-r",
            "30",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "24",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            "-an",
            str(sortie / "demo.mp4"),
        ]
    )
    lancer(
        [*base, *carte, "-r", "30", "-c:v", "libvpx-vp9", "-crf", "36", "-b:v", "0", "-an", str(sortie / "demo.webm")]
    )
    # GIF : palette calculée sur la vidéo, 10 images/s, 800 px de large.
    palette = sortie / "palette.png"
    video = str(sortie / "demo.mp4")
    subprocess.run(  # noqa: S603
        [
            ffmpeg,
            "-y",
            "-loglevel",
            "error",
            "-i",
            video,
            "-vf",
            "fps=10,scale=800:-1:flags=lanczos,palettegen=max_colors=96",
            str(palette),
        ],
        check=True,
    )
    subprocess.run(  # noqa: S603
        [
            ffmpeg,
            "-y",
            "-loglevel",
            "error",
            "-i",
            video,
            "-i",
            str(palette),
            "-lavfi",
            "fps=10,scale=800:-1:flags=lanczos[x];[x][1:v]paletteuse=dither=bayer:bayer_scale=4",
            str(sortie / "demo.gif"),
        ],
        check=True,
    )
    palette.unlink()


def main() -> int:
    analyseur = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    analyseur.add_argument("--url", default="http://127.0.0.1:8000")
    analyseur.add_argument("--sortie", type=Path, default=Path("docs/demo"))
    args = analyseur.parse_args()
    capturer(args.url, args.sortie)
    assembler(args.sortie)
    print(f"Fichiers écrits dans {args.sortie}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
