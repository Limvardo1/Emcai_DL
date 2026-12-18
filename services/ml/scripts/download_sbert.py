"""Unduh backbone SBERT ONNX + tokenizer ke ``services/ml/model/sbert/``.

Model yang dipakai layanan adalah ``sentence-transformers/all-MiniLM-L6-v2``
pada revisi yang sama dengan notebook ``latih_model/Latih_SBERT.ipynb``.
Berkas bobot besar (``model.onnx`` ~90 MB) tidak disimpan di git.

Jalankan dari folder ``services/ml``::

    .venv\\Scripts\\python.exe -m scripts.download_sbert
"""
from __future__ import annotations

import shutil
import urllib.request
from pathlib import Path

HF_REPO = "sentence-transformers/all-MiniLM-L6-v2"
HF_REVISION = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
BASE_URL = f"https://huggingface.co/{HF_REPO}/resolve/{HF_REVISION}"

FILES = {
    "onnx/model.onnx": "model.onnx",
    "tokenizer.json": "tokenizer.json",
    "config.json": "config.json",
    "tokenizer_config.json": "tokenizer_config.json",
    "special_tokens_map.json": "special_tokens_map.json",
}

TARGET_DIR = Path(__file__).resolve().parent.parent / "model" / "sbert"
MIN_ONNX_BYTES = 80_000_000


def _download(url: str, destination: Path) -> None:
    request = urllib.request.Request(url, headers={"User-Agent": "resumeai-ml"})
    temporary = destination.with_suffix(destination.suffix + ".part")
    with urllib.request.urlopen(request, timeout=300) as response, open(temporary, "wb") as handle:
        shutil.copyfileobj(response, handle)
    temporary.replace(destination)


def main() -> None:
    TARGET_DIR.mkdir(parents=True, exist_ok=True)
    for remote_path, local_name in FILES.items():
        destination = TARGET_DIR / local_name
        if destination.exists() and destination.stat().st_size > 0:
            print(f"ada    : {destination.name} ({destination.stat().st_size:,} byte)")
            continue
        print(f"unduh  : {remote_path} ...")
        _download(f"{BASE_URL}/{remote_path}", destination)
        print(f"  -> {destination.name} ({destination.stat().st_size:,} byte)")

    onnx_size = (TARGET_DIR / "model.onnx").stat().st_size
    assert onnx_size > MIN_ONNX_BYTES, f"model.onnx terpotong: {onnx_size:,} byte"
    assert (TARGET_DIR / "tokenizer.json").stat().st_size > 100_000, "tokenizer.json tidak valid"
    print("SBERT siap di", TARGET_DIR)


if __name__ == "__main__":
    main()
