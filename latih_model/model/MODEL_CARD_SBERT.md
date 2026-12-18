# Model Card — ResumeAI SBERT (all-MiniLM-L6-v2) + Cosine Similarity

## Ringkasan

- **Backbone**: `sentence-transformers/all-MiniLM-L6-v2` (revisi `1110a243fdf4706b3f48f1d95db1a4f5529b4d41`), Transformer MiniLM-L6, embedding 384-d
- **Jumlah parameter**: 22,713,216 (PyTorch safetensors 90.87 MB; ONNX 90.41 MB)
- **Representasi**: mean pooling + normalisasi L2, panjang maksimum 256 token
- **Klasifikasi**: cosine similarity terhadap 24 prototipe kelas → softmax(cos / τ)
- **Varian terpilih untuk deploy**: **SBERT centroid** (τ = 0.035)
- **Runtime layanan**: ONNX Runtime (parity dengan Sentence-Transformers: cosine minimum 0.9999999)
- **Jumlah kelas**: 24

## Prototipe

- **Zero-shot** (24 prototipe): deskripsi pekerjaan berbahasa Inggris yang ditulis manual, tanpa label train. τ = 0.07 (dipilih di validasi).
- **Centroid** (24 prototipe): rata-rata embedding CV train+validasi per kelas, dinormalisasi L2. Untuk tuning validasi dipakai centroid dari train saja. τ = 0.035.
- **Role** (62 prototipe): deskripsi jabatan dari `FAMILY_ROLES` + `ROLE_SKILLS`, dipakai untuk 3 rekomendasi profesi (cosine similarity).

## Data dan split

- Dataset: `kaggle:snehaanbhawal/resume-dataset`, 2481 CV setelah pembersihan, 24 kelas.
- Split sama persis dengan MLP v2 (`latih_model/artifacts/split_manifest.csv`):
  train 1487 / validasi 497 / test 497.

## Hasil pada test set (497 CV, sealed)

| Metrik | MLP v2 (TF-IDF + MLP) | SBERT zero-shot | SBERT centroid |
|---|---:|---:|---:|
| Accuracy (top-1) | 0.6680 | 0.5231 | 0.6821 |
| Top-3 accuracy | 0.8773 | 0.7264 | 0.8451 |
| Precision macro | 0.6309 | 0.5766 | 0.6504 |
| Recall macro | 0.6199 | 0.4871 | 0.6418 |
| F1 macro | 0.6154 | 0.4824 | 0.6327 |
| F1 weighted | 0.6586 | 0.5114 | 0.6738 |
| ECE 10-bin | 0.0586 | 0.0513 | 0.0625 |
| Latensi per CV (CPU) | 2.76 ms | 45.86 ms (ONNX) | 45.86 ms (ONNX) |
| Jumlah parameter | 2,566,424 | 22,713,216 | 22,713,216 |

## Keterbatasan

- Model dilatih/diuji pada CV berbahasa Inggris; CV berbahasa Indonesia ditolak gate validasi.
- Token di atas 256 dipotong dari kanan; bagian CV yang sangat panjang tidak terbaca model.
- Skor cosine bukan probabilitas; softmax(cos / τ) hanya untuk tampilan dan komponen keyakinan rubrik.
- Varian centroid memakai label train+validasi untuk membentuk prototipe (tanpa training gradient).
- Zero-shot dari deskripsi tulisan manual lebih rendah akurasinya daripada centroid.
- Kelas minoritas (`BPO`, `AUTOMOBILE`, `AGRICULTURE`) tetap paling sulit diprediksi.

## Cara memakai di layanan

1. Unduh berkas ONNX + tokenizer `all-MiniLM-L6-v2` (revisi `1110a243fdf4706b3f48f1d95db1a4f5529b4d41`) ke `services/ml/model/sbert/`
   (`model.onnx` dan `tokenizer.json`); lihat `services/ml/scripts/download_sbert.py`.
2. Prototipe & metadata sudah disalin otomatis oleh notebook ke `services/ml/model/`.
3. `MODEL_VERSION` di `services/ml/src/config.py` adalah `sbert-minilm-l6-v2-cosine`.
