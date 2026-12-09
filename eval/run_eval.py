"""Mesure la qualité de la recherche sur le jeu de référence.

Usage : python -m eval.run_eval [--k 5] [--details]

hit@k : part des questions dont un article attendu apparaît dans les k premiers.
MRR   : moyenne de 1/rang du premier article attendu (0 s'il est absent).
        1.0 = toujours premier ; 0.5 = en moyenne deuxième.
"""

import argparse
import json
import time
from pathlib import Path

from rag.retrieve import MODES, search

GOLDEN = Path(__file__).parent / "golden.jsonl"


def articles_classes(question: str, mode: str, pool: int) -> list[str]:
    """Articles dans l'ordre, sans doublon (plusieurs parties d'un même article = 1 rang)."""
    vus = []
    for r in search(question, mode=mode, k=pool):
        if r["article"] not in vus:
            vus.append(r["article"])
    return vus


def evaluer(golden: list[dict], mode: str, k: int) -> dict:
    hits, rr, echecs = 0, 0.0, []
    debut = time.perf_counter()

    for item in golden:
        classes = articles_classes(item["question"], mode, pool=k * 3)
        rangs = [classes.index(a) + 1 for a in item["articles"] if a in classes]
        premier = min(rangs) if rangs else None

        if premier and premier <= k:
            hits += 1
            rr += 1 / premier
        else:
            echecs.append((item["question"], item["articles"], classes[:k]))

    n = len(golden)
    return {
        "mode": mode,
        "hit": hits / n,
        "mrr": rr / n,
        "ms": (time.perf_counter() - debut) * 1000 / n,
        "echecs": echecs,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--k", type=int, default=5)
    p.add_argument("--details", action="store_true", help="affiche les questions ratées")
    a = p.parse_args()

    golden = [json.loads(l) for l in GOLDEN.read_text(encoding="utf-8").splitlines() if l.strip()]
    print(f"{len(golden)} questions, k={a.k}\n")
    print(f"{'mode':<8} {'hit@' + str(a.k):>7} {'MRR':>6} {'ms/q':>7}")

    resultats = [evaluer(golden, m, a.k) for m in MODES]
    for r in resultats:
        print(f"{r['mode']:<8} {r['hit']:>7.0%} {r['mrr']:>6.3f} {r['ms']:>7.0f}")

    if a.details:
        for r in resultats:
            print(f"\n--- Ratées en mode {r['mode']} ---")
            for q, attendus, obtenus in r["echecs"]:
                print(f"- {q}\n  attendu {attendus}, obtenu {obtenus}")
