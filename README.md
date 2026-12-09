# Assistant Loi 25

Assistant de questions-réponses sur la **Loi sur la protection des renseignements personnels dans le secteur privé** du Québec (P-39.1, « Loi 25 »). Il répond en citant les articles exacts, refuse les questions hors sujet et sa qualité est mesurée sur un jeu de référence.

> Ceci n'est pas un avis juridique.

## Fonctionnement

```
question ─► [reformulation] ─► recherche hybride ─► reranking ─► réponse citée (LLM)
                                   vecteurs + plein texte   cross-encoder    + vérification des citations
                                   fusion RRF               + seuil de refus
```

- **Ingestion** : le HTML officiel de LegisQuébec est découpé article par article (chunking structurel). Les articles abrogés sont écartés et les articles longs sont coupés à des frontières de phrase. Le chargement est idempotent.
- **Stockage** : Postgres + pgvector (index HNSW) et recherche plein texte française (`tsvector`, index GIN).
- **Recherche** : fusion des classements vectoriel et plein texte (Reciprocal Rank Fusion), puis reclassement par un cross-encoder multilingue local.
- **Génération** : Groq (`openai/gpt-oss-20b`). Chaque article cité est vérifié contre les extraits fournis.

## Structure

```
ingest/   parse.py (HTML -> chunks), load.py (-> Postgres), embed.py (-> vecteurs)
rag/      db.py, embeddings.py, retrieve.py, rewrite.py, rerank.py, llm.py, answer.py
eval/     golden.jsonl (68 questions de référence), run_eval.py
data/raw/ texte de loi téléchargé (non versionné)
```

## Installation (Windows / PowerShell)

```powershell
docker run -d --name pgvector -e POSTGRES_PASSWORD=<mot de passe> -e POSTGRES_DB=rag `
  -p 5432:5432 -v pgdata:/var/lib/postgresql pgvector/pgvector:pg18

python -m venv venv
.\venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env      # puis remplir GROQ_API_KEY et DATABASE_URL

curl.exe -L -A "Mozilla/5.0" -o data\raw\p39-1.html "https://www.legisquebec.gouv.qc.ca/fr/document/lc/P-39.1"
```

## Utilisation

```powershell
python -m ingest.load                    # parse et charge les articles
python -m ingest.embed                   # calcule les vecteurs manquants
python -m rag.retrieve "Un hacker a volé nos données" --rewrite --rerank
python -m rag.answer "Que doit faire une entreprise après une fuite de données ?"
python -m eval.run_eval --details        # compare les configurations
```

## Évaluation

Le jeu de référence contient 68 questions : 20 formulées comme la loi, 30 en langage courant, 8 en anglais et 10 hors sujet. Chaque article attendu a été vérifié dans le texte de loi.

- **hit@5** : part des questions dont un article attendu figure dans les 5 premiers résultats.
- **MRR** : moyenne de 1/rang du premier article attendu.
- **Refus** : part des questions correctement traitées (répondre si dans le sujet, refuser sinon).

Résultats sur les 58 questions dans le sujet (k = 5, CPU portable) :

| configuration | hit@5 | MRR | loi | courant | anglais | refus | latence |
|---|---|---|---|---|---|---|---|
| vectoriel | 67 % | 0,554 | 85 % | 50 % | 88 % | — | 43 ms |
| plein texte | 40 % | 0,245 | 65 % | 27 % | 25 % | — | 20 ms |
| hybride | 62 % | 0,457 | 95 % | 43 % | 50 % | — | 37 ms |
| hybride + reformulation | 67 % | 0,457 | 85 % | 50 % | 88 % | — | 2,8 s |
| hybride + reranking | 84 % | 0,684 | 100 % | 70 % | 100 % | 93 % | 6,4 s |
| hybride + reformulation + reranking | 86 % | 0,730 | 100 % | 73 % | 100 % | 97 % | 7,4 s |

Ce que ces chiffres ont appris :

- **Un jeu de référence trop proche du texte de loi surestime la qualité.** Sur les 20 premières questions, rédigées avec le vocabulaire de la loi, l'hybride atteignait 95 %. Avec des questions en langage courant et en anglais, il tombe à 62 %.
- **La recherche plein texte nuit à l'hybride hors du vocabulaire juridique.** Sur les questions en anglais, elle fait passer la fusion de 88 % (vectoriel seul) à 50 %.
- **Le reranking est le gain décisif** : +22 points de hit@5, et ses scores servent aussi au refus des questions hors sujet.
- **La reformulation n'apporte presque rien une fois le reranking en place** (+2 points, soit une question), pour un appel LLM et environ 1 s de plus. Elle est désactivée par défaut.
- **Le rappel des candidats plafonne à 93 %** (rappel@10 : 74 %, @20 : 88 %, @30 : 91 %, @50 : 93 %). C'est le classement, pas la recherche, qui limite la précision : changer de modèle d'embedding ne réglerait que 4 questions.
- **Nombre de candidats relus par le reranker** : 15 → 81 % (3,3 s), 20 → 86 % (4,8 s), 30 → 84 % (6,4 s). Retenu : 20. L'écart entre 20 et 30 (une question) reste dans le bruit, et 20 coûte 25 % de latence en moins.

## Limites connues

- Une seule loi pour l'instant (P-39.1). LPRPDE et RGPD sont prévus.
- Le seuil de refus est calibré sur les mêmes questions hors sujet qu'il évalue : son score est optimiste.
- Le reranker par défaut (`jina-reranker-v2-base-multilingual`) est sous licence non commerciale.
