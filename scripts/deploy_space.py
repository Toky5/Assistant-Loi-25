"""Publie l'application sur un Space Hugging Face « Gradio » (gratuit), sans Docker.

Pourquoi Gradio : le SDK Docker est payant, le SDK Gradio ne l'est pas, et un Space Gradio
se contente de lancer `python app.py`. Ce fichier démarre ici notre API FastAPI.

Ce que le script fait :
  1. assemble un dossier propre : rag/, app/ (avec l'interface déjà construite), requirements.txt,
     app.py et un README avec l'en-tête que Hugging Face exige ;
  2. l'envoie sur le Space (jeton dans la variable HF_TOKEN, droit « write »).

Utilisation (après « npm run build --prefix frontend ») :
  python scripts/deploy_space.py --dry-run                      # assemble seulement, sans rien envoyer
  python scripts/deploy_space.py <utilisateur>/<nom-du-space>   # assemble et envoie

Le Space doit déjà exister (SDK Gradio, modèle « Blank », matériel CPU basic). Les secrets
(GROQ_API_KEY, DATABASE_URL, REFUS_SEUIL) se règlent dans Settings > Variables and secrets.
"""

import argparse
import os
import shutil
import sys
import tempfile
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
INTERFACE = RACINE / "app" / "static" / "dist" / "app.js"

# Le code utilise la syntaxe de Python 3.12 : sans cette ligne, le Space prendrait une version plus ancienne.
ENTETE_README = """---
title: Assistant Loi 25
emoji: ⚖️
colorFrom: blue
colorTo: gray
sdk: gradio
sdk_version: "{gradio}"
python_version: "3.12"
app_file: app.py
pinned: false
short_description: Assistant de questions-réponses sur la Loi 25 (Québec)
---

Assistant de questions-réponses sur la Loi sur la protection des renseignements personnels dans le
secteur privé du Québec. Il cite les articles de loi. Ceci n'est pas un avis juridique.
Code source et tests : dépôt GitHub du projet.
"""

# Hugging Face lance « python app.py » et attend un serveur sur le port 7860.
APP_PY = '''"""Point d'entrée du Space : lance l'API FastAPI du projet sur le port attendu par Hugging Face."""

import os

import uvicorn

# Un seul proxy (celui de Hugging Face) devant l'application : voir app/securite.py.
os.environ.setdefault("TRUSTED_PROXIES", "1")

from app.main import app  # noqa: E402  (après la variable d'environnement, volontairement)

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=7860, access_log=False, server_header=False)
'''

IGNORER = shutil.ignore_patterns("__pycache__", "*.pyc")


def assembler(destination: Path, gradio: str) -> None:
    if not INTERFACE.is_file():
        sys.exit("Interface absente : lancez d'abord « npm run build --prefix frontend ».")
    for dossier in ("rag", "app"):
        shutil.copytree(RACINE / dossier, destination / dossier, ignore=IGNORER)
    shutil.copy(RACINE / "requirements.txt", destination / "requirements.txt")
    (destination / "app.py").write_text(APP_PY, encoding="utf-8")
    (destination / "README.md").write_text(ENTETE_README.format(gradio=gradio), encoding="utf-8")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("space", nargs="?", help="<utilisateur>/<nom-du-space>")
    p.add_argument("--dry-run", action="store_true", help="assemble le dossier et l'affiche, sans rien envoyer")
    p.add_argument(
        "--gradio", default="5.49.1", help="version de Gradio déclarée dans l'en-tête (voir la page du Space)"
    )
    args = p.parse_args()
    if not args.dry_run and not args.space:
        p.error("indiquez le Space, ou --dry-run")

    with tempfile.TemporaryDirectory() as tmp:
        dossier = Path(tmp) / "space"
        dossier.mkdir()
        assembler(dossier, args.gradio)
        fichiers = sorted(str(f.relative_to(dossier)) for f in dossier.rglob("*") if f.is_file())
        print(f"{len(fichiers)} fichiers assemblés :")
        for f in fichiers:
            print("  ", f)
        if args.dry_run:
            return
        token = os.getenv("HF_TOKEN")
        if not token:
            sys.exit("Variable HF_TOKEN absente (jeton « write » : huggingface.co/settings/tokens).")
        from huggingface_hub import HfApi

        HfApi(token=token).upload_folder(
            folder_path=str(dossier),
            repo_id=args.space,
            repo_type="space",
            commit_message="Déploiement de l'assistant",
            delete_patterns="*",  # le Space reflète exactement ce dossier
        )
        print(f"Envoyé. Suivez la construction sur https://huggingface.co/spaces/{args.space}")


if __name__ == "__main__":
    main()
