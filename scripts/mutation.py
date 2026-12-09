"""Tests de mutation : les tests remarquent-ils un bug introduit exprès ?

Le script copie le projet dans un dossier temporaire, y introduit UN petit bug à la
fois (un < devient <=, un and devient or, un True devient False, un nombre change…),
puis relance les tests concernés :
  - au moins un test échoue : le mutant est « tué », les tests ont vu le bug ;
  - tous les tests passent : le mutant « survit », aucun test ne vérifie ce point.

Score = mutants tués / mutants créés. Une couverture de 100 % ne prouve pas que les
tests vérifient quelque chose ; ce score, si.

Usage :
  python scripts/mutation.py                    # tous les modules ciblés
  python scripts/mutation.py rag/answer.py      # un seul module
  python scripts/mutation.py --seuil 80         # code de sortie 1 sous 80 %

Ne sont pas mutés, car ce sont des réglages ou de l'affichage, pas de la logique :
les constantes de module (TAILLE_MAX = 900…), les valeurs par défaut des paramètres,
les décorateurs, les appels à print() et le bloc `if __name__ == "__main__":`.

Le projet d'origine n'est jamais modifié. mutmut est l'outil de référence en Python,
mais il ne fonctionne pas sous Windows : ce script, volontairement simple et sans
dépendance, tourne partout.
"""

import argparse
import ast
import os
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from dataclasses import dataclass
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent

# Module à muter -> tests qui le vérifient.
CIBLES: dict[str, list[str]] = {
    "ingest/parse.py": ["tests/test_parse.py"],
    "rag/answer.py": ["tests/test_answer.py"],
    "rag/retrieve.py": ["tests/test_retrieve.py"],
    "rag/rerank.py": ["tests/test_rerank.py"],
    "rag/embeddings.py": ["tests/test_embeddings.py"],
    "rag/rewrite.py": ["tests/test_rewrite.py"],
    "rag/llm.py": ["tests/test_llm.py"],
    "app/main.py": ["tests/test_api.py"],  # nécessite fastapi et httpx installés
    "app/securite.py": ["tests/test_securite.py"],
    "eval/run_eval.py": ["tests/test_eval.py"],
    "scripts/smoke_test.py": ["tests/test_smoke.py"],
}

IGNORER = shutil.ignore_patterns(
    "venv",
    ".venv",
    ".git",
    ".env",
    "models",
    "data",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    "node_modules",
)

COMPARAISONS: dict[type[ast.cmpop], type[ast.cmpop]] = {
    ast.Lt: ast.LtE,
    ast.LtE: ast.Lt,
    ast.Gt: ast.GtE,
    ast.GtE: ast.Gt,
    ast.Eq: ast.NotEq,
    ast.NotEq: ast.Eq,
    ast.In: ast.NotIn,
    ast.NotIn: ast.In,
    ast.Is: ast.IsNot,
    ast.IsNot: ast.Is,
}
OPERATIONS: dict[type[ast.operator], type[ast.operator]] = {
    ast.Add: ast.Sub,
    ast.Sub: ast.Add,
    ast.Mult: ast.Div,
    ast.Div: ast.Mult,
}


@dataclass
class Mutant:
    fichier: str
    numero: int
    ligne: int
    description: str


class Mutateur(ast.NodeTransformer):
    """Parcourt le code dans un ordre fixe et numérote chaque mutation possible.

    Avec cible=None, il ne fait que lister les mutations ; avec cible=n, il applique la
    n-ième et seulement elle.
    """

    def __init__(self, cible: int | None = None) -> None:
        self.cible = cible
        self.compteur = 0
        self.sites: list[tuple[int, str]] = []

    def _site(self, noeud: ast.AST, description: str) -> bool:
        numero = self.compteur
        self.compteur += 1
        if self.cible is None:
            self.sites.append((getattr(noeud, "lineno", 0), description))
            return False
        return numero == self.cible

    def visit_If(self, noeud: ast.If) -> ast.AST:
        test = noeud.test
        if (
            isinstance(test, ast.Compare)
            and isinstance(test.left, ast.Name)
            and test.left.id == "__name__"
            and isinstance(test.comparators[0], ast.Constant)
            and test.comparators[0].value == "__main__"
        ):
            return noeud
        return self.generic_visit(noeud)

    def visit_Module(self, noeud: ast.Module) -> ast.AST:
        # Constantes de module : des réglages, pas de la logique.
        noeud.body = [n if isinstance(n, (ast.Assign, ast.AnnAssign)) else self.visit(n) for n in noeud.body]
        return noeud

    def visit_FunctionDef(self, noeud: ast.FunctionDef) -> ast.AST:
        # Ni les décorateurs ni les valeurs par défaut des paramètres : seulement le corps.
        noeud.body = [self.visit(n) for n in noeud.body]
        return noeud

    def visit_Call(self, noeud: ast.Call) -> ast.AST:
        if isinstance(noeud.func, ast.Name) and noeud.func.id == "print":
            return noeud  # affichage
        return self.generic_visit(noeud)

    def visit_Compare(self, noeud: ast.Compare) -> ast.AST:
        self.generic_visit(noeud)
        for i, op in enumerate(noeud.ops):
            remplacement = COMPARAISONS.get(type(op))
            if remplacement and self._site(noeud, f"{type(op).__name__} -> {remplacement.__name__}"):
                noeud.ops[i] = remplacement()
        return noeud

    def visit_BoolOp(self, noeud: ast.BoolOp) -> ast.AST:
        self.generic_visit(noeud)
        autre = ast.Or() if isinstance(noeud.op, ast.And) else ast.And()
        if self._site(noeud, f"{type(noeud.op).__name__} -> {type(autre).__name__}"):
            noeud.op = autre
        return noeud

    def visit_UnaryOp(self, noeud: ast.UnaryOp) -> ast.AST:
        self.generic_visit(noeud)
        if isinstance(noeud.op, ast.Not) and self._site(noeud, "suppression de not"):
            return noeud.operand
        return noeud

    def visit_BinOp(self, noeud: ast.BinOp) -> ast.AST:
        self.generic_visit(noeud)
        remplacement = OPERATIONS.get(type(noeud.op))
        if remplacement and self._site(noeud, f"{type(noeud.op).__name__} -> {remplacement.__name__}"):
            noeud.op = remplacement()
        return noeud

    def visit_Constant(self, noeud: ast.Constant) -> ast.AST:
        valeur = noeud.value
        if isinstance(valeur, bool):
            if self._site(noeud, f"{valeur} -> {not valeur}"):
                return ast.copy_location(ast.Constant(not valeur), noeud)
        elif isinstance(valeur, int) and self._site(noeud, f"{valeur} -> {valeur + 1}"):
            return ast.copy_location(ast.Constant(valeur + 1), noeud)
        return noeud

    def visit_Return(self, noeud: ast.Return) -> ast.AST:
        self.generic_visit(noeud)
        renvoie_deja_none = isinstance(noeud.value, ast.Constant) and noeud.value.value is None
        if noeud.value is not None and not renvoie_deja_none and self._site(noeud, "return X -> return None"):
            noeud.value = ast.Constant(None)
        return noeud


def lister(fichier: str) -> list[Mutant]:
    m = Mutateur()
    m.visit(ast.parse((RACINE / fichier).read_text(encoding="utf-8")))
    return [Mutant(fichier, i, ligne, desc) for i, (ligne, desc) in enumerate(m.sites)]


def muter(source: str, numero: int) -> str:
    arbre = Mutateur(numero).visit(ast.parse(source))
    return ast.unparse(ast.fix_missing_locations(arbre))


def lancer_tests(dossier: Path, tests: list[str]) -> bool:
    """True si les tests passent (le mutant survit)."""
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
    commande = [sys.executable, "-m", "pytest", "-x", "-q", "-p", "no:cacheprovider", "-m", "not integration", *tests]
    try:
        r = subprocess.run(commande, cwd=dossier, env=env, capture_output=True, timeout=120, check=False)  # noqa: S603
    except subprocess.TimeoutExpired:
        return False  # boucle infinie : le bug est bien visible
    return r.returncode == 0


def main() -> int:
    p = argparse.ArgumentParser(description="Tests de mutation")
    p.add_argument("fichiers", nargs="*", help="modules à muter (par défaut : tous les modules ciblés)")
    p.add_argument("--seuil", type=float, default=0.0, help="score minimal en %% (code de sortie 1 en dessous)")
    p.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    a = p.parse_args()

    fichiers = a.fichiers or list(CIBLES)
    inconnus = [f for f in fichiers if f not in CIBLES]
    if inconnus:
        print(f"Modules sans tests associés dans CIBLES : {inconnus}")
        return 2

    with tempfile.TemporaryDirectory(prefix="mutation-") as tmp:
        copies = [Path(tmp) / f"copie{i}" for i in range(a.jobs)]
        for c in copies:
            shutil.copytree(RACINE, c, ignore=IGNORER)

        tests_concernes = sorted({t for f in fichiers for t in CIBLES[f]})
        if not lancer_tests(copies[0], tests_concernes):
            print("Les tests échouent déjà sans mutation : corrige-les d'abord.")
            return 2

        mutants = [m for f in fichiers for m in lister(f)]
        print(f"{len(mutants)} mutants dans {len(fichiers)} modules, {a.jobs} en parallèle…")

        libres: queue.Queue[Path] = queue.Queue()
        for c in copies:
            libres.put(c)
        survivants: list[Mutant] = []
        verrou = threading.Lock()
        faits = 0
        debut = time.perf_counter()

        def evaluer(m: Mutant) -> None:
            nonlocal faits
            copie = libres.get()
            chemin = copie / m.fichier
            original = chemin.read_text(encoding="utf-8")
            try:
                chemin.write_text(muter(original, m.numero), encoding="utf-8")
                survit = lancer_tests(copie, CIBLES[m.fichier])
            finally:
                chemin.write_text(original, encoding="utf-8")
                libres.put(copie)
            with verrou:
                faits += 1
                if survit:
                    survivants.append(m)
                print(f"\r  {faits}/{len(mutants)}", end="", flush=True)

        fils = []
        travail: queue.Queue[Mutant] = queue.Queue()
        for m in mutants:
            travail.put(m)

        def ouvrier() -> None:
            while True:
                try:
                    m = travail.get_nowait()
                except queue.Empty:
                    return
                evaluer(m)

        for _ in range(a.jobs):
            f = threading.Thread(target=ouvrier)
            f.start()
            fils.append(f)
        for f in fils:
            f.join()

    duree = time.perf_counter() - debut
    print(f"\r{' ' * 30}\r", end="")
    print(f"{'module':<26}{'mutants':>9}{'tués':>7}{'score':>8}")
    total_tues = 0
    for f in fichiers:
        du_module = [m for m in mutants if m.fichier == f]
        tues = len(du_module) - sum(1 for m in survivants if m.fichier == f)
        total_tues += tues
        score = tues / len(du_module) if du_module else 1.0
        print(f"{f:<26}{len(du_module):>9}{tues:>7}{score:>8.0%}")
    score_global = total_tues / len(mutants) if mutants else 1.0
    print(f"{'TOTAL':<26}{len(mutants):>9}{total_tues:>7}{score_global:>8.0%}   ({duree:.0f} s)")

    if survivants:
        print("\nMutants survivants (comportements qu'aucun test ne vérifie) :")
        for m in sorted(survivants, key=lambda m: (m.fichier, m.ligne)):
            print(f"  {m.fichier}:{m.ligne}  {m.description}")

    return 1 if score_global * 100 < a.seuil else 0


if __name__ == "__main__":
    sys.exit(main())
