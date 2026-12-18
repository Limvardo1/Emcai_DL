"""Deploy layanan ML ResumeAI ke Modal (serverless, tanpa kartu).

Jalankan dari root repo:

    modal deploy deploy/modal/ml_app.py

Backbone ``all-MiniLM-L6-v2`` (ONNX + tokenizer, ±90 MB) diunduh dari Hugging
Face Hub pada revisi pinned saat image dibangun, jadi tidak disimpan di git.
Prototipe kelas/role serta metadata dibaca dari ``services/ml/model/`` lokal
saat deploy. Hasil deploy berupa URL publik:

    https://<workspace>--resumeai-ml-api.<region>.modal.run
"""
from __future__ import annotations

from pathlib import Path

import modal

MODEL_REVISION = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
HF_BASE = (
    "https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/resolve/"
    f"{MODEL_REVISION}"
)

SBERT_FILES = {
    "onnx/model.onnx": "model.onnx",
    "tokenizer.json": "tokenizer.json",
    "config.json": "config.json",
    "tokenizer_config.json": "tokenizer_config.json",
    "special_tokens_map.json": "special_tokens_map.json",
}

DOWNLOAD_SBERT = (
    "python -c \"import urllib.request as u; from pathlib import Path; "
    f"base = '{HF_BASE}'; "
    f"files = {SBERT_FILES!r}; "
    "out = Path('/root/model/sbert'); out.mkdir(parents=True, exist_ok=True); "
    "[ (out / local).write_bytes("
    "u.urlopen(u.Request(base + '/' + remote, "
    "headers={'User-Agent': 'resumeai-build'}), timeout=300).read() ) "
    "for remote, local in files.items() ]\""
)

CHECK_SBERT = (
    "python -c \"import os;"
    " s = os.path.getsize('/root/model/sbert/model.onnx');"
    " assert s > 80_000_000, f'model.onnx terpotong: {s} byte';"
    " t = os.path.getsize('/root/model/sbert/tokenizer.json');"
    " assert t > 100_000, f'tokenizer.json terpotong: {t} byte'\""
)


def _build_image() -> modal.Image:
    """Image lengkap hanya dibangun di mesin lokal saat `modal deploy`."""
    ml_dir = Path(__file__).resolve().parents[2] / "services" / "ml"
    return (
        modal.Image.debian_slim(python_version="3.11")
        .pip_install_from_requirements(str(ml_dir / "requirements.txt"))
        .run_commands("mkdir -p /root/model", DOWNLOAD_SBERT, CHECK_SBERT)
        .add_local_file(
            str(ml_dir / "model" / "sbert_prototypes.npz"),
            remote_path="/root/model/sbert_prototypes.npz",
        )
        .add_local_file(
            str(ml_dir / "model" / "sbert_meta.json"),
            remote_path="/root/model/sbert_meta.json",
        )
        .add_local_dir(
            str(ml_dir / "src"),
            remote_path="/root/src",
            ignore=["__pycache__", "**/__pycache__", "*.pyc", "*.pyo"],
        )
    )


# Modul ini juga di-import di dalam container; jangan sentuh path lokal di sana.
image = _build_image() if modal.is_local() else modal.Image.debian_slim(python_version="3.11")

app = modal.App("resumeai-ml")


@app.function(
    image=image,
    cpu=1.0,
    memory=2048,
    timeout=300,
    # Container dibiarkan hidup 5 menit setelah request terakhir supaya
    # demo tidak terus-terusan cold start (backbone ONNX 90 MB dimuat ulang).
    scaledown_window=300,
)
@modal.concurrent(max_inputs=8)
@modal.asgi_app()
def api():
    import sys

    sys.path.insert(0, "/root")
    from src.main import app as fastapi_app

    return fastapi_app
