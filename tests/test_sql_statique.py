"""Garde anti-injection SQL, vérifiée par analyse statique du code source.

Règle : aucune requête n'est construite en collant du texte variable.
  1. execute()/executemany() ne reçoivent jamais une f-string, une concaténation,
     un formatage « % » ni un « .format() » de chaîne ;
  2. une f-string qui contient du SQL n'assemble que des constantes du module.
Les valeurs passent par des paramètres, les noms par psycopg.sql.Identifier.

Le test vérifie aussi que le détecteur détecte bien : un garde-fou qui ne voit rien
ne protège de rien.
"""

import ast
import re
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parent.parent
DOSSIERS = ("rag", "ingest", "app", "eval", "scripts")
MOTS_SQL = re.compile(r"\b(SELECT|INSERT|UPDATE|DELETE|ALTER|CREATE|DROP|GRANT|TRUNCATE)\b")


def _constantes_module(arbre: ast.Module) -> set[str]:
    """Noms de module affectés à une chaîne fixe (ou à une f-string de chaînes fixes)."""
    constantes: set[str] = set()
    change = True
    while change:
        change = False
        for noeud in arbre.body:
            if not (isinstance(noeud, ast.Assign) and len(noeud.targets) == 1):
                continue
            cible = noeud.targets[0]
            if not isinstance(cible, ast.Name) or cible.id in constantes:
                continue
            valeur = noeud.value
            fixe = isinstance(valeur, ast.Constant) and isinstance(valeur.value, str)
            if isinstance(valeur, ast.JoinedStr):
                fixe = all(
                    isinstance(p, ast.Constant)
                    or (
                        isinstance(p, ast.FormattedValue) and isinstance(p.value, ast.Name) and p.value.id in constantes
                    )
                    for p in valeur.values
                )
            if fixe:
                constantes.add(cible.id)
                change = True
    return constantes


def _texte_fixe(f: ast.JoinedStr) -> str:
    return "".join(p.value for p in f.values if isinstance(p, ast.Constant) and isinstance(p.value, str))


def _sql_dynamique(arg: ast.expr) -> bool:
    if isinstance(arg, ast.JoinedStr):
        return True
    if isinstance(arg, ast.BinOp) and isinstance(arg.op, (ast.Add, ast.Mod)):
        return True
    # "...".format(...) ; mais sql.SQL("...").format(...) est la bonne méthode
    return (
        isinstance(arg, ast.Call)
        and isinstance(arg.func, ast.Attribute)
        and arg.func.attr == "format"
        and isinstance(arg.func.value, ast.Constant)
    )


def violations(source: str, nom: str = "<code>") -> list[str]:
    arbre = ast.parse(source)
    constantes = _constantes_module(arbre)
    trouvees: list[str] = []
    for noeud in ast.walk(arbre):
        if (
            isinstance(noeud, ast.Call)
            and isinstance(noeud.func, ast.Attribute)
            and noeud.func.attr in {"execute", "executemany"}
            and noeud.args
            and _sql_dynamique(noeud.args[0])
        ):
            trouvees.append(f"{nom}:{noeud.lineno} requête construite dynamiquement dans {noeud.func.attr}()")
        if isinstance(noeud, ast.JoinedStr) and MOTS_SQL.search(_texte_fixe(noeud)):
            for partie in noeud.values:
                if isinstance(partie, ast.FormattedValue) and not (
                    isinstance(partie.value, ast.Name) and partie.value.id in constantes
                ):
                    trouvees.append(f"{nom}:{noeud.lineno} f-string SQL contenant une valeur variable")
    return trouvees


def fichiers_du_projet() -> list[Path]:
    return sorted(p for d in DOSSIERS for p in (RACINE / d).rglob("*.py"))


def test_le_projet_respecte_la_regle() -> None:
    fichiers = fichiers_du_projet()
    assert len(fichiers) >= 10  # le scan voit bien le projet
    problemes = [v for f in fichiers for v in violations(f.read_text(encoding="utf-8"), str(f.relative_to(RACINE)))]
    assert problemes == []


@pytest.mark.parametrize(
    "code",
    [
        "cur.execute(f\"SELECT * FROM chunks WHERE loi = '{loi}'\")",
        'cur.execute("SELECT * FROM chunks WHERE loi = \'" + loi + "\'")',
        "cur.execute(\"SELECT * FROM chunks WHERE loi = '%s'\" % loi)",
        "cur.execute(\"SELECT * FROM chunks WHERE loi = '{}'\".format(loi))",
        'cur.executemany(f"INSERT INTO chunks VALUES ({x})", lignes)',
        'REQ = f"SELECT * FROM chunks WHERE article = {article}"',
        'def f(t):\n    return f"DELETE FROM {t}"',
    ],
)
def test_le_detecteur_attrape_les_injections(code: str) -> None:
    assert violations(code), f"non détecté : {code}"


@pytest.mark.parametrize(
    "code",
    [
        'cur.execute("SELECT * FROM chunks WHERE loi = %s", (loi,))',
        'cur.execute(REQUETE, {"loi": loi})',
        'cur.execute(sql.SQL("GRANT SELECT ON chunks TO {}").format(sql.Identifier(nom)))',
        'CHAMPS = "id, loi"\nREQ = f"SELECT {CHAMPS} FROM chunks"\ncur.execute(REQ)',
        'print(f"{n} chunks insérés")',
    ],
)
def test_le_detecteur_laisse_passer_le_code_sur(code: str) -> None:
    assert violations(code) == []
