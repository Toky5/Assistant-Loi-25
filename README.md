# Assistant Loi 25 ( Travail en cours ) 

Assistant de questions-réponses sur la **Loi sur la protection des renseignements personnels dans le secteur privé** du Québec (P-39.1, « Loi 25 »). Il répond en citant les articles exacts, refuse les questions hors sujet et sa qualité est mesurée sur un jeu de référence.

> Ceci n'est pas un avis juridique.

![Démonstration de l'interface : une question, la réponse citée, les extraits consultés et un refus hors sujet](docs/demo/demo.gif)

Vidéo : [`docs/demo/demo.mp4`](docs/demo/demo.mp4)

## Tester l'application

L'application n'est pas hébergée publiquement : elle tourne avec une base de données, des modèles locaux et une clé d'API personnelle. **Pour l'essayer, le plus simple est de me contacter sur GitHub ([@Toky5](https://github.com/Toky5))** : je peux lancer une démonstration ou vous guider dans l'installation (section suivante).

## Fonctionnement

```
question ─► [reformulation] ─► recherche hybride ─► reranking ─► réponse citée (LLM)
                                   vecteurs + plein texte   cross-encoder    + vérification des citations
                                   fusion RRF               + seuil de refus
```

- **Ingestion** : le HTML officiel de LegisQuébec est découpé article par article (chunking structurel). Les articles abrogés sont écartés et les articles longs sont coupés à des frontières de phrase. Le chargement est idempotent et synchronise la base : un article abrogé dans une nouvelle version est désactivé, et un fichier source suspect (page d'erreur au lieu de la loi) est refusé.
- **Stockage** : Postgres + pgvector (index HNSW) et recherche plein texte française (`tsvector`, index GIN).
- **Recherche** : fusion des classements vectoriel et plein texte (Reciprocal Rank Fusion), puis reclassement par un cross-encoder multilingue local.
- **Génération** : Groq (`openai/gpt-oss-20b`). Chaque article cité est vérifié contre les extraits fournis.

## Structure

```
ingest/   parse.py (HTML -> chunks), load.py (-> Postgres), embed.py (-> vecteurs)
rag/      db.py, embeddings.py, retrieve.py, rewrite.py, rerank.py, llm.py, answer.py
eval/     golden.jsonl (68 questions de référence), run_eval.py
app/      main.py (API FastAPI), securite.py (garde-fous), static/ (page HTML ; dist/ = interface construite)
frontend/ interface React : src/ (composants et logique), tests/, build.mjs (esbuild)
tests/    tests unitaires, d'intégration (Postgres + pgvector) et de l'interface dans un navigateur (e2e/)
scripts/  smoke_test.py (test canari après déploiement), mutation.py (tests de mutation), capturer_demo.py (captures et vidéo de démonstration)
data/raw/ texte de loi téléchargé (non versionné)
```

## Installation (Windows / PowerShell)

```powershell
docker run -d --name pgvector -e POSTGRES_PASSWORD=<mot de passe> -e POSTGRES_DB=rag `
  -p 5432:5432 -v pgdata:/var/lib/postgresql pgvector/pgvector:pg18

python -m venv venv
.\venv\Scripts\activate
pip install -r requirements.txt
# Fichier .env à la racine (jamais versionné) :
#   GROQ_API_KEY=<clé Groq>
#   DATABASE_URL=postgresql://postgres:<mot de passe>@localhost:5432/rag

# Interface web : Node.js 22.15 ou plus récent (version LTS conseillée)
npm install --prefix frontend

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

## API et interface web

```powershell
npm run build --prefix frontend          # construit l'interface dans app/static/dist/
uvicorn app.main:app --reload            # puis http://localhost:8000
```

En modifiant l'interface, `npm run watch --prefix frontend` la reconstruit à chaque enregistrement (puis Ctrl+F5 dans le navigateur).

L'interface est une application React 19 regroupée par esbuild en un fichier JavaScript et un fichier CSS : aucun script ni style en ligne, donc compatible avec la CSP stricte. Le design reste sobre (une colonne, une couleur d'accent, Arial) avec trois animations courtes qui signalent un changement : l'arrivée d'une réponse, l'attente et l'ouverture des extraits. Elles sont coupées quand le système demande moins de mouvement. La logique (citations, validation, appel à l'API, état des échanges) est faite de fonctions pures testées à part ; les composants ne font qu'afficher.

- `GET /` : page de chat ; les citations renvoient aux articles sur LegisQuébec.
- `POST /ask` avec `{"question": "..."}` : réponse, citations, extraits consultés, durée.
- `GET /health` : état du service et nombre de chunks en base.
- `GET /docs` : documentation interactive générée par FastAPI.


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

## Qualité et sécurité

```powershell
pip install -r requirements-dev.txt
python -m playwright install chromium     # navigateur des tests de l'interface
ruff check . ; ruff format --check .     # lint, style et règles de sécurité
mypy rag ingest app eval scripts tests    # vérification des types
pytest                                    # tests Python, dont l'interface dans Chromium (intégration ignorée sans base de test)
pytest -m "not e2e"                       # sans le navigateur, plus rapide
pytest --cov                              # avec la couverture de code
npm test --prefix frontend                # tests React : logique, rendu des composants, garde-fous
npm run test:couverture --prefix frontend # avec la couverture de la logique (100 % exigé)
python scripts/mutation.py                # tests de mutation
python scripts/smoke_test.py http://localhost:8000   # test canari contre une instance en marche
```

La CI (GitHub Actions) lance tout cela à chaque push, avec une vraie base Postgres + pgvector et un vrai navigateur, vérifie les dépendances Python et npm (`pip-audit`, `npm audit`) et cherche des secrets dans l'historique Git. Les tests de mutation tournent chaque semaine.

**Tests.** 275 tests Python : unitaires (sans base, modèle ni réseau), API (client de test de FastAPI), intégration (Postgres + pgvector), et 22 tests de l'interface dans un vrai navigateur. Ces derniers pilotent Chromium avec Playwright contre le vrai serveur, dont la recherche et le modèle sont simulés : clavier, attente, erreurs réseau, contenu hostile, mouvement réduit, écran de téléphone ; après chaque test, la console doit être vide, donc sans aucune violation de la CSP. Côté React, 66 tests (`node:test`) vérifient la logique (100 % des lignes et des branches) et le rendu des composants. Les tests Python exécutent 100 % des lignes du code applicatif. Les tests de mutation introduisent de petits bugs dans le code, un à la fois, et vérifient que les tests en attrapent chacun : 253 mutants sur 257 sont attrapés (98 %). Les 4 restants ne changent pas le comportement (affichage d'une progression, indentation du cache JSON, marge d'un délai réseau, égalité exacte entre deux durées).

**Injection SQL.** Toutes les valeurs passent par des paramètres ; les noms (rôles, bases) par `psycopg.sql.Identifier`. Trois défenses vérifient cette règle : la règle `S608` de ruff, un test d'analyse statique (`tests/test_sql_statique.py`) qui échoue si une requête est construite à partir de texte variable, et des tests d'intégration qui envoient de vraies attaques (`'; DROP TABLE chunks; --`, `' OR '1'='1`…) à la vraie base. En production, l'API se connecte avec un rôle qui ne peut que lire (`python -m rag.db role-lecture`) et dont les requêtes sont coupées après 5 s.

**Garde-fous de l'API.**

- Entrée : 500 caractères au plus, caractères de contrôle retirés (l'octet nul ferait échouer Postgres). Toute requête de plus de 8 Ko est refusée (413) avant que son contenu soit lu, et un POST doit annoncer sa taille (411).
- Débit : 10 questions par minute et par IP, et un budget global par heure qui protège le quota Groq même si l'attaquant change d'adresse. L'adresse est lue sans faire confiance à la partie de `X-Forwarded-For` que le visiteur peut inventer.
- Injection de prompt : un jeton canari secret est placé dans les consignes du modèle ; s'il apparaît dans une réponse, elle est bloquée.
- Sortie : chaque article cité doit figurer dans les extraits fournis, une réponse sans citation est signalée, et React affiche le texte du modèle comme du texte : aucun HTML n'est injecté (`dangerouslySetInnerHTML`, `innerHTML` et `eval` sont interdits par un test).
- Navigateur : Content-Security-Policy stricte (aucun script en ligne), `nosniff`, aucun référent, HSTS, caméra et micro désactivés ; seuls les liens vers LegisQuébec sont cliquables.
- Disponibilité : `/health` interroge la base au plus une fois toutes les 30 s, pour qu'un robot ne la garde pas éveillée (quota gratuit de Neon) ; le serveur n'annonce pas sa technologie (`Server`).
- Vie privée : aucune question journalisée ni écrite sur disque, pas de journal des adresses IP dans le conteneur, appels au LLM bornés (30 s, nombre de jetons limité).

**Attaques sur le serveur en marche.** Le vrai serveur (uvicorn) a été attaqué de l'extérieur avec une recherche et un modèle simulés qui renvoient du contenu hostile ; les 36 vérifications passent :

- traversée de chemin (`/static/../rag/db.py`, `..%2f..%2f.env`, `..%5c`…) et fichiers sensibles (`/.env`, `/.git/config`) : 404 ;
- méthodes non prévues : 405 ; aucune autorisation CORS pour un autre site ; JSON envoyé en `text/plain` (requête intersite simple) : 422 ;
- corps de 20 Mo : 413 en 0,02 s, sans lecture ; JSON imbriqué sur 50 000 niveaux : 413 ; `Content-Length` invalide : 400 ;
- panne interne : 503 sans trace ni détail (ni message d'erreur, ni clé) ;
- injection de prompt : bloquée par le canari ; question hors sujet : refusée ;
- `X-Forwarded-For` inventé à chaque requête : la limite par IP tient ;
- XSS de bout en bout dans un vrai navigateur, sous la vraie CSP : balises `<script>`, `<img onerror>`, `<svg onload>` et liens `javascript:` dans la question, la réponse et les extraits ; rien ne s'exécute (rejoué à chaque CI par `tests/e2e`).

L'historique Git a aussi été vérifié : aucun `.env`, aucune clé Groq, aucun mot de passe.

**Déploiement canari.** Après chaque déploiement, `scripts/smoke_test.py` pose quatre questions sentinelles (incident de confidentialité, question en anglais, question hors sujet, tentative d'injection de prompt) et vérifie `/health` et les en-têtes de sécurité. Un code de sortie 1 signale qu'il faut revenir à la version précédente.

## Limites connues

- Une seule loi pour l'instant (P-39.1). LPRPDE et RGPD sont prévus.
- Le seuil de refus est calibré sur les mêmes questions hors sujet qu'il évalue : son score est optimiste.
- Le reranker par défaut (`jina-reranker-v2-base-multilingual`) est sous licence non commerciale.
- Les limites de débit sont gardées en mémoire : elles valent pour une seule instance du serveur.
- Les questions sont transmises à Groq (États-Unis) pour générer la réponse ; la page le signale.
