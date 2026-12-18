# ResumeAI — AI Resume Analyzer & Career Recommendation

Aplikasi web yang menganalisis CV berbahasa Inggris, memberi skor kualitas 0–100, menunjukkan
kekurangan, dan merekomendasikan bidang pekerjaan yang paling sesuai. Seluruh analisis berjalan
lokal memakai **Sentence-BERT pretrained** (`sentence-transformers/all-MiniLM-L6-v2`, embedding
384 dimensi) dan **cosine similarity** terhadap prototipe kelas, tanpa LLM atau API AI pihak
ketiga.

Proyek mata kuliah Deep Learning — Kelompok Emcai. Laporan lengkap: [`Laporan.docx`](Laporan.docx).
Perbandingan rinci MLP vs Sentence-BERT: [`Laporan/Perbandingan_MLP_vs_SBERT.docx`](Laporan/Perbandingan_MLP_vs_SBERT.docx).

---

## Struktur

Aplikasi terdiri dari tiga layanan yang berjalan terpisah:

```
Next.js 15 (port 3000)  ->  Express.js API (port 4000)  ->  FastAPI ML service (port 8001)
      antarmuka              auth, upload, riwayat          Sentence-BERT (ONNX) + cosine
                                     |
                                 Supabase (opsional)
```

```
ResumeAI/
|-- apps/
|   |-- web/                  Next.js App Router + Tailwind CSS
|   `-- api/                  Express.js: auth, upload, penyimpanan, proxy ke ML service
|-- services/ml/              FastAPI + model
|   |-- model/                sbert_prototypes.npz + sbert_meta.json (backbone diunduh terpisah)
|   |-- src/                  analyzer, model_loader (ONNX), validate, scoring, skills, taxonomy, feedback
|   `-- scripts/              download_sbert.py, smoke_test.py, make_samples.py
|-- latih_model/              notebook SBERT + artefak evaluasi + model card
|   |-- Latih_SBERT.ipynb     notebook eksekusi penuh (17 sel kode)
|   |-- artifacts_sbert/      metrik, CSV, dan tujuh gambar hasil evaluasi
|   `-- model/                sbert_prototypes.npz, sbert_meta.json, MODEL_CARD_SBERT.md
|-- deploy/modal/             ml_app.py (ML) dan api_app.py (API)
|-- supabase/schema.sql       tabel, RLS, dan storage policy
`-- samples/                  contoh CV (DOCX) untuk demo
```

## Menjalankan (mode demo)

Prasyarat: Node.js 20+ dan Python 3.11. Runtime ML tidak memerlukan PyTorch/scikit-learn;
hanya `onnxruntime`, `tokenizers`, dan NumPy.

```powershell
# 1. Dependency ML service
cd services/ml
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m scripts.download_sbert   # unduh backbone ONNX + tokenizer (~90 MB)
cd ../..

# 2. Dependency web & API
npm --prefix apps/api install
npm --prefix apps/web install

# 3. Tiga terminal
npm run dev:ml     # FastAPI       :8001
npm run dev:api    # Express API   :4000
npm run dev:web    # Next.js       :3000
```

Buka <http://localhost:3000>. Tanpa konfigurasi Supabase, aplikasi otomatis berjalan di mode demo:
login dilewati dan data disimpan di `apps/api/data/`.

Uji cepat tanpa browser:

```powershell
npm run smoke:ml
curl.exe -s http://localhost:4000/api/health
```

Untuk mode produksi dengan Supabase, salin `.env.example` menjadi `.env` pada `apps/api` dan
`.env.local` pada `apps/web`, lalu jalankan `supabase/schema.sql` di SQL Editor Supabase.

## Model

Dataset: [Resume Dataset](https://www.kaggle.com/datasets/snehaanbhawal/resume-dataset)
(2.484 baris, 24 kelas profesi). Setelah pembersihan tersisa 2.481 CV. Split memakai manifest yang
sama dengan baseline MLP v2: train 1.487 CV, validasi 497 CV, test 497 CV, dengan pengelompokan
near-duplicate agar CV yang hampir identik tidak tersebar antar-split.

Arsitektur layanan:

```
Teks CV (maks. 256 token WordPiece)
  -> MiniLM-L6-v2 (22.713.216 parameter, embedding 384-d, mean pooling + L2)
  -> cosine similarity ke 24 prototipe centroid
  -> softmax(cosine / tau), tau = 0,035
```

Backbone dibekukan (tanpa fine-tuning). Prototipe centroid adalah rata-rata embedding CV
train + validasi per kelas yang dinormalisasi L2. Untuk memilih varian dan suhu `tau`, notebook
memakai centroid dari train saja dan data validasi; test set dievaluasi satu kali. Tiga
rekomendasi profesi memakai 62 prototipe role (cosine CV ↔ deskripsi jabatan, bobot 0,65) yang
digabung dengan kecocokan skill (bobot 0,35).

Hasil pada test set yang sama (497 CV):

| Metrik | MLP v2 (baseline) | SBERT zero-shot | SBERT centroid (dipakai) |
|---|---:|---:|---:|
| Accuracy (top-1) | 66,80% | 52,31% | **68,21%** |
| Top-3 accuracy | **87,73%** | 72,64% | 84,51% |
| Precision macro | 63,09% | 57,66% | **65,04%** |
| Recall macro | 61,99% | 48,71% | **64,18%** |
| F1 macro | 0,6154 | 0,4824 | **0,6327** |
| F1 weighted | 0,6586 | 0,5114 | **0,6738** |
| ECE 10-bin (lebih kecil lebih baik) | **0,0586** | 0,0513 | 0,0625 |
| Latensi CPU per CV (batch 1) | **2,76 ms** | 45,86 ms (ONNX) | 45,86 ms (ONNX) |
| Ukuran model | 59,44 MB (.pkl) | 90,41 MB (.onnx) | 90,41 MB (.onnx) |

Model layanan: `sbert-minilm-l6-v2-cosine` dijalankan dengan ONNX Runtime (paritas dengan
Sentence-Transformers: cosine minimum 0,9999999, kesepakatan top-1 32/32). Rincian lengkap ada di
[`latih_model/Latih_SBERT.ipynb`](latih_model/Latih_SBERT.ipynb),
[`latih_model/artifacts_sbert/final_metrics.json`](latih_model/artifacts_sbert/final_metrics.json),
dan [`latih_model/model/MODEL_CARD_SBERT.md`](latih_model/model/MODEL_CARD_SBERT.md).

Berkas yang disimpan di repo hanya prototipe dan metadata (kecil). Backbone ONNX dan tokenizer
diunduh dari Hugging Face Hub pada revisi pinned lewat `scripts/download_sbert.py`; folder
`services/ml/model/sbert/` diabaikan git. Notebook riset memerlukan `torch`, `sentence-transformers`,
dan `onnxruntime` (lihat sel pertama notebook untuk versinya).

## Batasan

- Hanya menerima CV berbahasa Inggris. CV berbahasa Indonesia ditolak oleh gate validasi (penanda
  bahasa Indonesia > 5% dan rasio kata yang dikenali utuh oleh tokenizer MiniLM < 0,35).
- Akurasi top-1 68,21% pada 24 kelas. Top-3 accuracy (84,51%) lebih rendah daripada MLP v2
  (87,73%) dan ECE sedikit lebih tinggi; antarmuka tetap menampilkan beberapa kandidat dan
  menandai prediksi dengan keyakinan rendah.
- Input dipotong pada 256 token pertama sehingga bagian CV yang sangat panjang tidak terbaca model.
- `softmax(cosine / tau)` adalah pseudo-probabilitas dari cosine similarity, bukan peluang
  statistik penuh; angka kecocokan dibaca sebagai skor kemiripan relatif.
- Skor 0–100 adalah rubrik lima komponen, dan tiga rekomendasi profesi adalah gabungan cosine
  prototipe role (65%) dengan kecocokan skill (35%), bukan keluaran langsung jaringan saraf.
- Seluruh umpan balik dihasilkan dari aturan dan templat, bukan model generatif.

## Perintah

| Perintah | Fungsi |
|---|---|
| `npm run dev:ml` | jalankan ML service di port 8001 |
| `npm run dev:api` | jalankan Express API di port 4000 |
| `npm run dev:web` | jalankan Next.js di port 3000 |
| `npm run smoke:ml` | uji analisis empat CV contoh lewat terminal |
| `npm run samples` | buat ulang berkas DOCX contoh |
| `npm run build:web` | build produksi frontend |
