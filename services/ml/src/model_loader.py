"""Pemuatan model Sentence-BERT (ONNX Runtime) dan inferensi cosine similarity.

Alur inferensi:

1. Teks CV di-tokenisasi dengan WordPiece ``all-MiniLM-L6-v2`` (maks. 256 token).
2. Model Transformer MiniLM-L6 dijalankan lewat ONNX Runtime menghasilkan
   ``last_hidden_state``; mean pooling memperhitungkan attention mask lalu
   vektor dinormalisasi L2 (384 dimensi).
3. Cosine similarity terhadap prototipe 24 kelas (prototipe centroid dari
   notebook ``Latih_SBERT.ipynb``) diubah menjadi pseudo-probabilitas dengan
   ``softmax(cos / tau)`` agar kontrak keluaran layanan tetap sama.
"""
from __future__ import annotations

import json
import re
import threading
from dataclasses import dataclass, field

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

from . import config

_TOKEN_RE = re.compile(r"[a-z0-9+#.']+")


def _softmax(similarities: np.ndarray, temperature: float) -> np.ndarray:
    scaled = similarities / temperature
    scaled = scaled - scaled.max()
    exponential = np.exp(scaled)
    return exponential / exponential.sum()


@dataclass
class ModelBundle:
    session: object
    tokenizer: object
    classes: list[str]
    prototypes: np.ndarray
    temperature: float
    variant: str = "centroid"
    role_prototypes: np.ndarray = field(
        default_factory=lambda: np.zeros((0, 0), dtype=np.float32)
    )
    role_names: list[str] = field(default_factory=list)
    role_families: list[str] = field(default_factory=list)
    role_labels: list[str] = field(default_factory=list)
    meta: dict = field(default_factory=dict)
    metrics: dict = field(default_factory=dict)
    best_parameters: dict = field(default_factory=dict)

    # -- inference ---------------------------------------------------------
    def embed(self, text: str) -> np.ndarray:
        """Vektor 384-d ternormalisasi L2 untuk satu teks CV."""
        encoding = self.tokenizer.encode(text or "")
        ids = np.asarray([encoding.ids], dtype=np.int64)
        mask = np.asarray([encoding.attention_mask], dtype=np.int64)
        hidden = self.session.run(
            ["last_hidden_state"],
            {
                "input_ids": ids,
                "attention_mask": mask,
                "token_type_ids": np.zeros_like(ids),
            },
        )[0]
        weights = mask[..., None].astype(np.float32)
        pooled = (hidden * weights).sum(axis=1) / np.clip(weights.sum(axis=1), 1e-9, None)
        norm = np.linalg.norm(pooled, axis=1, keepdims=True)
        return (pooled / np.clip(norm, 1e-12, None)).astype(np.float32)[0]

    def predict_proba_from_embedding(self, embedding: np.ndarray) -> np.ndarray:
        similarities = self.prototypes @ embedding
        return _softmax(similarities, self.temperature).astype(float)

    def predict_proba(self, text: str) -> np.ndarray:
        return self.predict_proba_from_embedding(self.embed(text))

    def ranked_from_proba(self, proba: np.ndarray) -> list[dict]:
        order = np.argsort(proba)[::-1]
        return [
            {"category": self.classes[i], "probability": float(proba[i])}
            for i in order
        ]

    def ranked(self, text: str) -> list[dict]:
        return self.ranked_from_proba(self.predict_proba(text))

    def role_similarities(self, embedding: np.ndarray) -> dict[str, float]:
        """Cosine similarity CV terhadap setiap prototipe jabatan konkret."""
        if not self.role_names or self.role_prototypes.size == 0:
            return {}
        similarities = self.role_prototypes @ embedding
        return {
            name: float(value)
            for name, value in zip(self.role_names, similarities)
        }

    # -- diagnostik --------------------------------------------------------
    def in_vocab_ratio(self, text: str) -> float:
        """Proporsi kata yang utuh berada di vocabulary WordPiece MiniLM.

        Kata dihitung dikenal bila ter-tokenisasi menjadi satu piece (tidak
        dipecah menjadi subword dan bukan ``[UNK]``). Ukuran ini diskriminatif:
        CV Inggris umumnya 0,74–0,94, sedangkan teks acak mendekati 0.
        """
        tokens = _TOKEN_RE.findall(text.lower())
        if not tokens:
            return 0.0
        unknown_id = self.tokenizer.token_to_id("[UNK]")
        encodings = self.tokenizer.encode_batch(tokens, add_special_tokens=False)
        known = sum(
            1 for encoding in encodings
            if len(encoding.ids) == 1 and encoding.ids[0] != unknown_id
        )
        return known / len(tokens)

    def info(self) -> dict:
        return {
            "model_version": config.MODEL_VERSION,
            "algorithm": self.meta.get(
                "algorithm", "Sentence-BERT (all-MiniLM-L6-v2) + Cosine Similarity"
            ),
            "architecture": self.meta.get("architecture"),
            "backbone": self.meta.get("backbone"),
            "revision": self.meta.get("revision"),
            "embedding_dim": self.meta.get("embedding_dim"),
            "parameters": self.meta.get("parameters"),
            "max_seq_length": self.meta.get("max_seq_length"),
            "runtime": self.meta.get("runtime", "ONNX Runtime"),
            "similarity": self.meta.get("similarity", "cosine"),
            "selected_variant": self.variant,
            "temperature": float(self.temperature),
            "temperatures": self.meta.get("temperatures"),
            "role_prototypes": int(self.role_prototypes.shape[0]),
            "classes": self.classes,
            "n_classes": len(self.classes),
            "metrics": self.metrics,
            "metrics_by_variant": self.meta.get("metrics_by_variant"),
            "best_parameters": self.best_parameters,
        }


_LOCK = threading.Lock()
_BUNDLE: ModelBundle | None = None


def _load_tokenizer() -> Tokenizer:
    tokenizer = Tokenizer.from_file(str(config.SBERT_TOKENIZER_PATH))
    tokenizer.no_truncation()
    tokenizer.no_padding()
    tokenizer.enable_truncation(max_length=config.SBERT_MAX_LENGTH)
    return tokenizer


def load_model() -> ModelBundle:
    global _BUNDLE
    if _BUNDLE is not None:
        return _BUNDLE
    with _LOCK:
        if _BUNDLE is not None:
            return _BUNDLE
        meta = json.loads(config.SBERT_META_PATH.read_text(encoding="utf-8"))
        with np.load(config.SBERT_PROTOTYPES_PATH, allow_pickle=False) as arrays:
            classes = [str(c) for c in arrays["classes"]]
            variant = str(meta.get("selected_variant") or "centroid")
            if variant == "zero_shot":
                prototypes = np.array(arrays["zero_shot"], dtype=np.float32)
                fallback_tau = float(arrays["tau_zero_shot"])
            else:
                variant = "centroid"
                prototypes = np.array(arrays["centroid"], dtype=np.float32)
                fallback_tau = float(arrays["tau_centroid"])
            role_prototypes = np.array(arrays["role_prototypes"], dtype=np.float32)
            role_names = [str(name) for name in arrays["role_names"]]
            role_families = [str(name) for name in arrays["role_families"]]
            role_labels = [str(name) for name in arrays["role_labels"]]

        if prototypes.shape[0] != len(classes):
            raise ValueError("Jumlah prototipe tidak sama dengan jumlah kelas.")
        prototypes = np.ascontiguousarray(prototypes, dtype=np.float32)
        prototypes /= np.clip(np.linalg.norm(prototypes, axis=1, keepdims=True), 1e-12, None)

        session = ort.InferenceSession(
            str(config.SBERT_ONNX_PATH), providers=["CPUExecutionProvider"]
        )
        temperature = float(meta.get("temperature") or fallback_tau)
        _BUNDLE = ModelBundle(
            session=session,
            tokenizer=_load_tokenizer(),
            classes=classes,
            prototypes=prototypes,
            temperature=temperature,
            variant=variant,
            role_prototypes=np.ascontiguousarray(role_prototypes, dtype=np.float32),
            role_names=role_names,
            role_families=role_families,
            role_labels=role_labels,
            meta=meta,
            metrics=dict(meta.get("metrics") or {}),
            best_parameters=dict(meta.get("best_parameters") or {}),
        )
    return _BUNDLE
