"""Mesure la qualité de la recherche sur le jeu de référence.

Usage :
  python -m eval.run_eval                 # toutes les configurations
  python -m eval.run_eval --sans-llm      # sans reformulation (pas d'appel à Groq)
  python -m eval.run_eval --details       # affiche les questions ratées
  python -m eval.run_eval --rappel        # diagnostic : le bon article est-il parmi les candidats ?
  python -m eval.run_eval --configs hybrid+rerank --pool 15   # moins de candidats = plus rapide

hit@k : part des questions dont un article attendu apparaît dans les k premiers.
MRR   : moyenne de 1/rang du premier article attendu (0 s'il est absent).
        1.0 = toujours premier ; 0.5 = en moyenne deuxième.
Refus : pour les configurations avec reranking, part des questions bien classées
        (répondre si dans le sujet, refuser si hors sujet) au seuil recommandé.
"""

import argparse
import json
import os
import time
from pathlib import Path
from typing import Any

from rag.retrieve import retrieve

# L'évaluation relance les mêmes questions : on garde leurs reformulations sur disque
# pour ne pas rappeler Groq à chaque fois (jamais activé par l'API).
os.environ.setdefault("REWRITE_CACHE", "1")

GOLDEN = Path(__file__).parent / "golden.jsonl"

# nom -> (mode, rewrite, rerank)
CONFIGS = {
    "vector": ("vector", False, False),
    "text": ("text", False, False),
    "hybrid": ("hybrid", False, False),
    "hybrid+rerank": ("hybrid", False, True),
    "hybrid+rewrite": ("hybrid", True, False),
    "hybrid+rewrite+rerank": ("hybrid", True, True),
}


def articles_classes(resultats: list[dict[str, Any]]) -> list[str]:
    """Articles dans l'ordre, sans doublon (plusieurs parties d'un même article = 1 rang)."""
    vus: list[str] = []
    for r in resultats:
        if r["article"] not in vus:
            vus.append(r["article"])
    return vus


def meilleur_seuil(scores_dans: list[float], scores_hors: list[float]) -> tuple[float, float]:
    """Seuil qui classe le mieux : répondre si score >= seuil, refuser sinon."""
    meilleur = (0.0, 0.0)
    for s in sorted(set(scores_dans + scores_hors)):
        bons = sum(x >= s for x in scores_dans) + sum(x < s for x in scores_hors)
        exactitude = bons / (len(scores_dans) + len(scores_hors))
        if exactitude > meilleur[1]:
            meilleur = (s, exactitude)
    return meilleur


def rappel(classements: list[list[str]], attendus: list[list[str]], n: int) -> float:
    """Part des questions dont un article attendu figure parmi les n premiers."""
    if not attendus:
        return 0.0
    ok = sum(any(a in c[:n] for a in att) for c, att in zip(classements, attendus, strict=True))
    return ok / len(attendus)


def rappel_candidats(golden: list[dict[str, Any]], tailles: tuple[int, ...] = (10, 20, 30, 50)) -> None:
    """Part des questions dont un article attendu figure parmi les N premiers candidats.
    Le reranker ne peut que réordonner : si le bon article n'est pas dans le lot,
    aucun reranker ne le retrouvera. Ce chiffre dit où investir."""
    dans = [g for g in golden if g["articles"]]
    print(f"Rappel des candidats (hybrid, sans reranking), {len(dans)} questions :")
    classements = [articles_classes(retrieve(g["question"], k=max(tailles) * 2)) for g in dans]
    attendus = [g["articles"] for g in dans]
    for n in tailles:
        print(f"  rappel@{n:<3} {rappel(classements, attendus, n):.0%}")


def evaluer(golden: list[dict[str, Any]], nom: str, k: int, pool: int = 20) -> dict[str, Any]:
    mode, rewrite, rerank = CONFIGS[nom]
    par_type: dict[str, list[int]] = {}
    rr = 0.0
    echecs: list[tuple[str, list[str], list[str]]] = []
    scores_dans: list[float] = []
    scores_hors: list[float] = []
    debut = time.perf_counter()

    for i, item in enumerate(golden, start=1):
        print(f"\r  {nom} : {i}/{len(golden)}", end="", flush=True)
        resultats = retrieve(item["question"], k=k * 3, mode=mode, rewrite=rewrite, rerank=rerank, pool=pool)
        top = resultats[0].get("rerank_score") if resultats else None

        if not item["articles"]:  # hors sujet : seule la décision de refus compte
            if top is not None:
                scores_hors.append(top)
            continue

        if top is not None:
            scores_dans.append(top)
        classes = articles_classes(resultats)
        rangs = [classes.index(a) + 1 for a in item["articles"] if a in classes]
        premier = min(rangs) if rangs else None
        touche = premier is not None and premier <= k

        par_type.setdefault(item["type"], []).append(int(touche))
        if touche and premier:
            rr += 1 / premier
        else:
            echecs.append((item["question"], item["articles"], classes[:k]))

    n = sum(len(v) for v in par_type.values())
    if n == 0:
        raise ValueError("le jeu de référence ne contient aucune question dans le sujet")
    out: dict[str, Any] = {
        "nom": nom,
        "hit": sum(sum(v) for v in par_type.values()) / n,
        "mrr": rr / n,
        "par_type": {t: sum(v) / len(v) for t, v in par_type.items()},
        "ms": (time.perf_counter() - debut) * 1000 / len(golden),
        "echecs": echecs,
        "refus": None,
    }
    if scores_dans and scores_hors:
        out["refus"] = meilleur_seuil(scores_dans, scores_hors)
    return out


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--k", type=int, default=5)
    p.add_argument("--details", action="store_true", help="affiche les questions ratées")
    p.add_argument("--sans-llm", action="store_true", help="ignore les configurations avec reformulation")
    p.add_argument("--configs", nargs="*", choices=list(CONFIGS), help="configurations à évaluer")
    p.add_argument("--pool", type=int, default=20, help="candidats relus par le reranker")
    p.add_argument("--rappel", action="store_true", help="mesure seulement le rappel des candidats")
    a = p.parse_args()

    golden = [json.loads(ligne) for ligne in GOLDEN.read_text(encoding="utf-8").splitlines() if ligne.strip()]
    if a.rappel:
        rappel_candidats(golden)
        raise SystemExit
    noms = a.configs or [n for n, (_, rw, _) in CONFIGS.items() if not (a.sans_llm and rw)]
    types = sorted({g["type"] for g in golden if g["articles"]})

    n_dans = sum(1 for g in golden if g["articles"])
    print(f"{len(golden)} questions ({n_dans} dans le sujet, {len(golden) - n_dans} hors sujet), k={a.k}\n")

    entete = f"{'configuration':<24}{'hit@' + str(a.k):>7}{'MRR':>7}" + "".join(f"{t:>10}" for t in types)
    print(entete + f"{'refus':>8}{'seuil':>8}{'ms/q':>7}")
    print("-" * (len(entete) + 23))

    resultats = []
    for nom in noms:
        r = evaluer(golden, nom, a.k, a.pool)
        print("\r" + " " * 40 + "\r", end="")
        resultats.append(r)
        ligne = f"{nom:<24}{r['hit']:>7.0%}{r['mrr']:>7.3f}"
        ligne += "".join(f"{r['par_type'].get(t, 0):>10.0%}" for t in types)
        if r["refus"]:
            ligne += f"{r['refus'][1]:>8.0%}{r['refus'][0]:>8.2f}"
        else:
            ligne += f"{'—':>8}{'—':>8}"
        print(ligne + f"{r['ms']:>7.0f}", flush=True)

    print("\nLa 1re configuration paie le chargement du modèle : sa latence est surestimée.")
    avec_seuil = [r for r in resultats if r["refus"]]
    if avec_seuil:
        r = avec_seuil[-1]
        print(f"Seuil recommandé pour {r['nom']} : REFUS_SEUIL={r['refus'][0]:.2f} (à mettre dans .env)")

    if a.details:
        for r in resultats:
            print(f"\n--- Ratées : {r['nom']} ---")
            for q, attendus, obtenus in r["echecs"]:
                print(f"- {q}\n  attendu {attendus}, obtenu {obtenus}")
