# PaperLens backend as a container (used for the public demo on Hugging Face Spaces; works on any Docker host).
# Build context: this backend/ folder. Secrets (OPENROUTER_API_KEY) come from the host's environment, never the image.
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1

# Hugging Face Spaces runs containers as uid 1000.
RUN useradd -m -u 1000 user
WORKDIR /home/user/app

COPY --chown=user requirements.lock.txt .
RUN pip install -r requirements.lock.txt

COPY --chown=user app ./app
# Optional sample papers, indexed at startup (see app/public.py). The folder may be empty.
COPY --chown=user demo_papers ./demo_papers

USER user
ENV PORT=7860 \
    DATA_DIR=/home/user/app/data \
    PUBLIC_DEMO=1 \
    DEMO_PAPERS_DIR=/home/user/app/demo_papers \
    CORS_ORIGINS=https://chenhongshan333.github.io
EXPOSE 7860
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT} --proxy-headers --forwarded-allow-ips='*'"]
