"""Configuration commune des tests.

Les tests unitaires ne touchent ni base de données, ni modèle, ni réseau : tout ce qui
sort du processus est remplacé par des doublures (monkeypatch). Les variables ci-dessous
sont donc imposées AVANT tout import du projet : load_dotenv() ne remplace jamais une
variable déjà définie, si bien que ton vrai .env (vraie base, vraie clé) est ignoré.
"""

import os

os.environ["DATABASE_URL"] = "postgresql://tests:tests@127.0.0.1:1/base_factice"
os.environ["GROQ_API_KEY"] = "cle-de-test"
os.environ["REFUS_SEUIL"] = ""
os.environ["REWRITE"] = "0"
os.environ["REWRITE_CACHE"] = "0"
os.environ["RERANK"] = "1"
os.environ["TRUSTED_PROXIES"] = "0"
os.environ["LIMITE_PAR_MINUTE"] = "10"
os.environ["BUDGET_PAR_HEURE"] = "300"
