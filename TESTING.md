# Affiliate Auto Studio – hasil pengujian MVP

Tanggal: 19 Desember 2026.
Lingkungan uji: Linux, Python 3.12, Node.js 24, FFmpeg 7.1.6, FastAPI 0.141.1,
faster-whisper 1.2.1, model Whisper tiny CPU INT8 (diunduh saat setup pengujian).
React/TypeScript/Vite production build dan browser Chromium headless melalui Playwright.

## Hasil integrasi engine/API (PASS)

```text
PREPARED: needs_review 5.7 Review subtitle sebelum render
WHISPER: 2 cues; 10 words
RENDER 1 rendered Video final selesai
OUTPUT: 2026-12-19_14-12-53_Parfum_PAS 5.700000
RENDER 2 rendered Video final selesai
OUTPUT: 2026-12-19_14-12-56_Parfum_PAS 5.700000
Ran 2 tests in 16.091s
OK
```

Dua test unittest mencakup unit case interval dan satu integration test dengan
banyak assertion:

- FFmpeg membaca input sintetis, remove silence, unmirror, grade, portrait
  preprocessing dan audio normalization; durasi berkurang lebih dari 0.6 detik.
- SHA-256 video original upload sama persis dengan input.
- Model lokal tiny benar-benar berjalan dan menghasilkan cue dengan word timestamps.
- SRT impor, approval revision, approval invalidation setelah edit, stale revision
  rejection, overlapping subtitle rejection, dan original.srt tidak berubah.
- Dua render menghasilkan dua folder berbeda. Render pertama Dynamic UGC + word
  mode + musik sintesis pada gain 10%; render kedua Cinematic Editorial + phrase
  mode tanpa musik.
- ffprobe pada kedua output mengonfirmasi 1080 × 1920, 30 FPS, H.264 dan AAC.
- creative_direction.json dan reviewed.srt dibuat; preview HTTP byte-range
  diterima; history dan download SRT tersedia.
- POST lintas Origin ditolak.

Sampel media merupakan test pattern berwarna dan ucapan sintetis dengan flite.
Model dipaksa Bahasa Indonesia, tetapi pengucapan flite tidak alami atau
mewakili penutur Indonesia. Hasil ini membuktikan pipeline dan timestamp berjalan,
bukan klaim tingkat akurasi transkripsi atau hasil editing video Shopee nyata.

## Hasil frontend (PASS)

- TypeScript type check + Vite production build sukses.
- Chromium membuka halaman (tanpa error runtime JavaScript).
- Uji UI otomatis melalui Playwright: pilih video, isi nama/permasalahan, pilih PAS,
  mulai processing nyata, tunggu cue Whisper, edit satu cue, simpan, approve,
  render final, history muncul. Tidak ada page error.
- Screenshot halaman input, review dan hasil history ada di docs/.
- Satu frame dari output render pertama diperiksa untuk memastikan caption
  dan overlay motion benar-benar ter-burn pada video (docs/render-frame.png).

## Belum diuji

- Windows asli, setup.bat, start.bat, Explorer open folder, GPU encoder, video
  dari perangkat pengguna, akurasi bahasa Indonesia natural, input HDR/codec
  khusus, benchmark CPU/RAM laptop aktual, operasi jangka panjang.
- Model base/small belum diuji dalam sesi pengembangan ini. Tiny diuji.
- Remotion/Ollama/MediaPipe belum menjadi dependency MVP.

## Jalankan ulang

Gunakan `run-tests.bat` atau perintah `python -m tests.test_pipeline` dari
virtual environment yang sudah di-setup. Untuk jalur ASR sungguhan, unduh tiny
terlebih dahulu. Test tidak memerlukan API berbayar atau internet jika model
sudah tersedia.
