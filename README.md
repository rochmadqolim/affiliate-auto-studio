# Affiliate Auto Studio — v0.1.0 (MVP)

Studio editing video affiliate lokal, satu video untuk setiap project.
Backend FastAPI + SQLite, React/TypeScript, FFmpeg, Faster Whisper CPU INT8, dan
motion graphics rule-based dengan libass. Tidak menggunakan API AI berbayar, CapCut,
Ollama, ataupun server eksternal untuk editing.

**Status:** mesin dan UI telah diuji end-to-end di Linux dengan video sintetis.
Windows adalah target instalasi, tetapi skrip .bat dan perilaku Windows (Explorer,
PATH, font, dll.) belum dijalankan pada laptop Windows sungguhan. Lihat
[TESTING.md](TESTING.md).

## 1. Instalasi di Windows

Ekstrak ZIP sehingga folder hasilnya berada di:

```text
D:\AffiliateAutoStudio\
  frontend\
  backend\
  engine\
  motion-templates\
  models\
  music\
  projects\
  output\
  tests\
  setup.bat
  download-model.bat
  start.bat
  run-tests.bat
  requirements.txt
  README.md
```

### Prasyarat

- Python **3.12** (direkomendasikan; setup menerima 3.10–3.12).
  Gunakan Python 3.12 meskipun Python 3.14 juga terpasang karena ketersediaan
  wheel CTranslate2/PyAV berbeda antarrilis Python.
- Node.js 22 atau 24 LTS, beserta npm (kamu dapat menggunakan NVM yang sudah ada).
- FFmpeg full build dengan ffprobe, libass, libx264 dan filter loudnorm,
  silencedetect, zoompan. Instal dengan winget apabila belum tersedia.
- Ruang kosong yang cukup untuk original, prepared preview, model, temporary
  clips, dan setiap hasil render. Penyimpanan bisa jauh lebih besar dari input.

PowerShell, jika belum terpasang:

```powershell
winget install -e --id Python.Python.3.12
winget install -e --id Gyan.FFmpeg
# Jika Node.js belum tersedia:
winget install -e --id OpenJS.NodeJS.LTS
```

Tutup dan buka lagi PowerShell agar PATH diperbarui.

```powershell
py -3.12 --version
node --version
npm --version
ffmpeg -version
ffprobe -version
```

### Setup satu kali (internet diperlukan)

```powershell
cd D:\AffiliateAutoStudio
.\setup.bat
```

Setup akan memeriksa prasyarat, membuat virtual environment .venv, menginstal
dependency Python, menjalankan npm ci, membangun frontend dan menawarkan download
model **base**. File model tidak disertakan dalam ZIP. Pilih Y untuk mengunduh
model base; pilih N apabila ingin memasang model sendiri kemudian.

Alternatif CPU/RAM terbatas:

```powershell
.\download-model.bat tiny
# Model alternatif, lebih berat:
.\download-model.bat base
.\download-model.bat small
```

Tiny paling ringan tetapi biasanya lebih banyak koreksi. Base merupakan default,
small lebih berat. Kecepatan dan kualitas Bahasa Indonesia tergantung CPU, audio,
aksen, dan model. Download dilakukan satu kali per model dari Hugging Face.
Setelah paket Python, npm dan model tersedia, tidak diperlukan internet untuk
proses editing, transkripsi, UI atau render. Tidak memerlukan akun atau token AI.

### Menjalankan

```powershell
.\start.bat
```

Browser akan membuka **http://127.0.0.1:8765**. Bila tidak otomatis terbuka, salin
alamat itu ke browser. Proses server ada di jendela terminal; tekan Ctrl+C untuk
menghentikannya. Menutup browser saja tidak menghentikan server. Jangan tutup
server saat preprocessing, transkripsi, atau rendering berlangsung.

Server hanya bind ke localhost. Ini aplikasi lokal satu pengguna, bukan server
produksi publik. Jangan expose port ini ke internet atau LAN.

## 2. Alur penggunaan

1. Pilih **Project baru**, drag & drop file MP4/MOV/MKV/WEBM atau pilih file.
2. Isi nama produk dan permasalahan, pilih framework **AIDA**, **PAS**, atau **BAB**.
3. Tentukan style **Cinematic Editorial**, **Dynamic UGC**, atau **Minimalist**.
4. Atur unmirror (default ON), remove silence, normalization dan warm grade.
   Matikan unmirror untuk video yang sudah menghadap benar.
5. Pilih model Whisper di Pengaturan lanjutan. Jika model belum tersedia,
   siapkan model tersebut terlebih dahulu dengan download-model.bat.
6. Klik **Mulai processing**. Studio menyimpan original, memotong silence, mengubah
   framing portrait, memberi colour treatment, normalisasi, lalu transkripsi
   Bahasa Indonesia dengan timestamps pada video hasil cut (bukan timeline awal).
7. Review subtitle sambil memainkan prepared video. Tombol play setiap cue
   melakukan seek ke timestamp. Edit teks, start/end (detik), split, merge,
   find/replace, tambah/hapus cue, atau impor SRT. SRT impor harus sesuai timeline
   **prepared video**. Subtitle awal tetap tersimpan dalam original.srt.
8. Klik **Simpan subtitle** setelah koreksi, kemudian **Approve**. Perubahan teks
   dan timestamp yang disimpan menaikkan revision dan membatalkan approval
   sebelumnya. Unsaved changes juga menonaktifkan tombol Render pada UI.
9. Klik **Render final**. Creative direction membaca teks reviewed yang disetujui,
   memilih cue/keyword, membuat motion ASS, melakukan contextual zoom dan
   mencampur musik jika aktif, lalu menghasilkan MP4.
10. Preview hasil melalui ikon play pada Render history; download final.mp4
    atau klik ikon folder untuk membuka lokasi output di Windows.
11. Buka project dari history untuk mengedit ulang subtitle atau render settings.
    Simpan konfigurasi; untuk perubahan subtitle, approve versi terbaru lagi.
    Render ulang selalu membuat folder output baru.

### Background music

Simpan file audio yang kamu miliki hak penggunaannya ke `music\`.
Format: MP3, WAV, AAC, M4A, OGG, FLAC. Klik Refresh status di sidebar jika baru
menambahkan file. Pilih track pada daftar. Default tanpa musik; setelah dipilih,
volume awal 10% (linear gain, bukan target LUFS). Musik diulang bila lebih pendek,
dipotong mengikuti video, dan tidak menggantikan narasi. Tidak ada musik atau
font yang dibundel dalam ZIP.

## 3. Hasil dan penyimpanan

```text
projects\<project-id>\
    original.mp4              (atau ekstensi upload yang sesuai)
    prepared.mp4
    cut_map.json
    original.srt              (backup pertama; tidak ditimpa ketika review)
    original_words.json       (word timestamp dari transkripsi awal bila ada)
    reviewed.srt
    reviewed.json
output\YYYY-MM-DD_HH-mm-ss_NamaProduk_Framework\
    final.mp4
    reviewed.srt
    creative_direction.json
    render_settings.json
    motion.ass
    ffmpeg.log
studio.sqlite3
```

Contoh: `output\2026-12-19_13-45-20_Parfum_PAS\final.mp4`.
Nama produk disanitasi untuk nama folder. Jika nama folder yang sama sudah ada
pada detik tersebut, engine memilih detik nama berikutnya yang tersedia.
Output gagal dapat meninggalkan folder yang berisi log tetapi tidak dicatat
sebagai render sukses. Original tidak pernah dihapus atau diubah oleh pipeline.

Output final: **9:16, 1080 × 1920, 30 FPS, MP4 H.264 (libx264), AAC stereo
48 kHz**. Preview adalah video preprocessing; overlay subtitle di browser untuk
review tidak merupakan preview motion final yang identik.

## 4. Arsitektur

```text
Browser (React + TypeScript) :8765
          |
        FastAPI ---- SQLite (status, revision, settings, output history)
          |
   Single CPU editing worker
          |
  FFmpeg: detect silence, trim, hflip, portrait crop, grade, normalize
          |
  Faster Whisper: CPU INT8, Indonesian + word timestamps
          |
  Review --> Validate --> Approve revision (mandatory)
          |
  Rule-based direction --> Motion ASS + contextual zoom
          |
  FFmpeg final burn-in + optional music --> output/final.mp4
```

- `backend/main.py`: API, penyimpanan, single-worker queue, revision approval.
- `engine/video.py`: ffprobe, segment processing, FFmpeg progress.
- `engine/subtitles.py`: model lokal, word timestamps, SRT dan validasi.
- `engine/creative.py`: heuristik narasi, keyword, role framework, motion + rendering.
- `frontend/src/`: UI project setup, preview, review, approval, history.
- `motion-templates/`: kontrak scene dan rencana untuk Remotion.
- `models/`: tempat file model; dibuat ketika download.
- `tests/test_pipeline.py`: pengujian integrasi dengan media nyata.

### Creative direction MVP

Engine mencari konteks dengan kamus/pola kata dan istilah dari nama produk serta
permasalahan. Framework memengaruhi prioritas role: AIDA menyusun
interest/desire/action, PAS problem/agitate/solution, BAB before/after/bridge.
Urutan mengikuti narasi aktual — engine tidak menulis ulang atau mengurutkan
ulang ucapan. Hook awal menggunakan nama produk; CTA hanya mendeteksi CTA dari
narasi atau memberi overlay editorial netral "Cek detail produk" bila tidak ada.
Tidak membuat klaim produk yang tidak diberikan pengguna.

Style menentukan warna aksen, font, ukuran, animasi dan kekuatan zoom. Motion
menggunakan libass (fade, slide, pop/scale dengan easing sederhana); word mode
menyorot kata aktif di dalam frasa. Cue yang teks/timestamp-nya tidak berubah
memakai word timestamps Whisper. Cue yang diedit, split/merge atau diimpor
memakai estimasi timing kata secara merata, **bukan forced alignment**.
Tidak semua narasi memiliki setiap role. Kualitas creative direction belum
setara editor manusia atau model AI semantik.

## 5. Development & pengujian

```powershell
cd D:\AffiliateAutoStudio
.venv\Scripts\python.exe -m backend.launch

# Atau jalankan frontend dev server terpisah, backend tetap port 8765:
cd frontend
npm run dev
# buka http://127.0.0.1:5173
# Build ulang setelah perubahan frontend:
npm run build
```

Untuk backend dev tanpa launcher:

```powershell
.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8765
```

API docs tersedia di `http://127.0.0.1:8765/docs`.

Pengujian yang bisa diulang (dengan model tiny guna menguji Whisper sungguhan):

```powershell
.\download-model.bat tiny
.\run-tests.bat
# Atau:
.venv\Scripts\python.exe -m tests.test_pipeline
```

Test menggunakan temporary directory, tidak mengubah project sehari-hari.
Test memerlukan FFmpeg dan ffprobe. Ia membangkitkan video sintetis dengan
silence di ujung. Jika build FFmpeg tidak memiliki flite, suara tes berupa
sine wave, bukan ucapan alami. Tanpa model tiny, jalur impor SRT tetap diuji
tetapi ASR sungguhan dilewati. Lihat [TESTING.md](TESTING.md) untuk hasil uji.
Opsional: set environment `AAS_TEST_ARTIFACT_DIR` agar test menyalin dua hasil
render untuk diperiksa.

## 6. Troubleshooting

| Masalah | Solusi |
|---|---|
| python/py/node tidak dikenal | Instal versi yang sesuai, buka PowerShell baru; gunakan Python 3.12. |
| FFmpeg not found | Gyan.FFmpeg full build; pastikan ffmpeg dan ffprobe berada di PATH. |
| No such filter: ass | Instal FFmpeg full build dengan libass. |
| Gagal memuat model | Jalankan download-model.bat dengan ukuran yang dipilih sewaktu online. Coba lagi setelah download. |
| CUDA/NVIDIA tidak ada | Tidak diperlukan; Whisper CPU INT8 dan libx264. |
| DLL error saat import CTranslate2 | Pasang Microsoft Visual C++ Redistributable x64 dan Python x64 yang didukung. |
| Port already in use | Periksa tab http://127.0.0.1:8765 atau hentikan terminal server lama (Ctrl+C). |
| Subtitle overlap/di luar durasi | Perbaiki start/end; jumlah detik harus positif, urut, tidak tumpang tindih. |
| Audio terlalu banyak silence terpotong | Ulangi sebagai project baru; naikkan minimum silence atau turunkan threshold (lebih negatif). |
| Video tanpa transkripsi | Review audio, pilih model lebih besar, atau impor SRT yang sinkron dengan prepared.mp4. |
| Render gagal | Lihat pesan UI dan ffmpeg.log pada folder output. Ubah konfigurasi bila perlu dan render ulang. |

Environment opsional (PowerShell):
```powershell
$env:AAS_FFMPEG_THREADS="2"
$env:FFMPEG_PATH="C:\ffmpeg\bin\ffmpeg.exe"
$env:FFPROBE_PATH="C:\ffmpeg\bin\ffprobe.exe"
.\start.bat
```
Pada PC 8 GB RAM, mulai dari tiny dan jumlah thread 2–4. Jangan menjalankan
banyak aplikasi berat bersamaan. Tidak ada janji durasi render pada spesifikasi
tertentu. Default FFmpeg 4 thread, satu job sekaligus; Whisper maksimum 6 CPU
thread dan model dimuat per proses transkripsi. Model hanya dimuat saat
dibutuhkan. Video panjang tetap memerlukan lebih banyak RAM dan disk.

## 7. Batasan & roadmap

**Sudah diimplementasikan:** preprocessing nyata, subtitle review, mandatory
approval, rule-based contextual motion, word highlight/phrase, music mixing,
render final, history, re-edit subtitle/render settings dan re-render unik.

**Belum diimplementasikan atau belum divalidasi:**

- Remotion (MVP sengaja menggunakan FFmpeg/libass agar ringan dan tidak menambah
  Chromium/headless rendering sebagai dependency runtime).
- Ollama / LLM semantic reasoning dan MediaPipe face tracking.
- Hardware acceleration, auto face framing, automatic scene/B-roll detection,
  motion graph visual timeline editor, serta forced word re-alignment.
- Grade warm adalah preset, bukan koreksi exposure/white balance adaptif.
  Silence removal memakai threshold amplitudo; suara latar dapat mengganggu.
  Crop portrait menggunakan center crop (bukan face tracking). HDR/10-bit,
  rotasi telepon tertentu, variable frame rate dan format codec langka belum
  diuji exhaustively.
- Tidak ada tombol cancel/pause job; jika server mati di tengah job status akan
  ditandai error saat restart. Preview yang sudah selesai dapat digunakan untuk
  retry transkripsi. Preprocessing yang gagal bisa menyisakan temporary clips.
- Pengaturan preprocessing tidak diubah pada proyek setelah prepare; buat
  project baru jika ingin mengganti potongan, unmirror, grade atau model.
- UI menggunakan browser lokal dan sistem font; output font akan berbeda ketika
  Arial/Georgia tidak tersedia. Tidak menyertakan font.
- Skrip Windows, Explorer open-folder dan performa laptop Windows/Celeron belum
  diuji langsung. Uji pertama di Windows sebaiknya menggunakan satu video
  affiliate pendek 10–30 detik.

**Phase selanjutnya:** validasi Windows nyata, improve subtitle alignment,
profil CPU/RAM dan fallback hardware encoder, lalu upgrade Remotion berdasarkan
scene JSON yang sudah disimpan dan AI lokal opsional. Prioritas tetap rendering
andal sebelum menambah efek kompleks.
