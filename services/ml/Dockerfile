# ResumeAI ML service — FastAPI + Sentence-BERT (ONNX Runtime) + cosine similarity
# Port mengikuti env PORT (Render) atau default 7860 (Hugging Face Space).
FROM python:3.11-slim

RUN useradd -m -u 1000 user

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# Backbone ONNX + tokenizer (revisi pinned, ±90 MB) tidak disimpan di git;
# diunduh saat build ke model/sbert/.
COPY scripts/download_sbert.py ./scripts/download_sbert.py
RUN python scripts/download_sbert.py

# Prototipe kelas/role + metadata (dihasilkan latih_model/Latih_SBERT.ipynb).
COPY model/sbert_prototypes.npz model/sbert_meta.json ./model/

COPY --chown=user:user src ./src

USER user

EXPOSE 7860

CMD ["sh", "-c", "uvicorn src.main:app --host 0.0.0.0 --port ${PORT:-7860}"]
