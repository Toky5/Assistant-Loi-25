# --- Étape 1 : construire l'interface React -----------------------------------------
# Node ne sert qu'à produire app.js et app.css : il ne reste pas dans l'image finale.
FROM node:24-slim AS interface
WORKDIR /frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
# Écrit dans ../app/static/dist, soit /app/static/dist.
RUN npm run build

# --- Étape 2 : l'API Python ---------------------------------------------------------
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    FASTEMBED_CACHE_PATH=/app/models \
    PORT=7860 \
    TRUSTED_PROXIES=1

# Utilisateur non-root (exigé par Hugging Face Spaces, et bonne pratique partout).
RUN useradd -m -u 1000 app
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY rag/ rag/
# Les modèles sont téléchargés à la construction de l'image, pas au démarrage :
# le conteneur démarre vite et ne dépend pas de Hugging Face en production.
RUN python -c "from rag.embeddings import _model as e; from rag.rerank import _model as r; e(); r()" \
    && chown -R app:app /app

COPY app/ app/
COPY --from=interface /app/static/dist/ app/static/dist/

USER app
EXPOSE 7860
# --no-access-log : pas de journal des adresses IP des visiteurs (renseignements personnels).
# --no-server-header : ne pas annoncer « uvicorn » à chaque réponse.
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT} --no-access-log --no-server-header"]
