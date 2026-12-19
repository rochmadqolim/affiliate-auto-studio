# Affiliate Auto Studio v0.2.1 — Visual & Logging Upgrade

**Incremental patch untuk instalasi v0.2.0.** Bukan installer baru. Folder instalasi lama boleh tetap bernama D:\AffiliateAutoStudio-v0.1.0.

## Instalasi Windows

1. Pastikan v0.2.0 bisa berjalan dan dependency Pillow/NumPy sudah tersedia.
2. Hentikan server dengan Ctrl+C pada terminal yang menjalankan start.bat (menutup browser tidak cukup).
3. Ekstrak ZIP ke folder terpisah, misalnya D:\Downloads\AAS-Patch-v0.2.1. Jangan ekstrak payload langsung ke instalasi.
4. Jalankan update-v0.2.1.bat dari folder hasil ekstrak. Masukkan path instalasi lama tanpa tanda kutip.
5. Installer memvalidasi versi, checksum dan dependency; membuat patch_backups/v0.2.0-<timestamp> berisi source yang akan ditimpa, backup SQLite (jika ada) dan visual_templates.json (jika ada). Jika penyalinan/smoke test gagal, source dikembalikan. Data proyek/media/model/output tidak disalin atau ditimpa.
6. Setelah sukses, jalankan start.bat dari instalasi. Refresh Ctrl+F5. Cek http://127.0.0.1:8765/api/health (version 0.2.1).

Jika dependency belum ada, dari root instalasi jalankan:
```powershell
& ".\.venv\Scripts\python.exe" -m pip install "Pillow>=11,<14" "numpy>=1.26,<3"
```
Lalu ulangi installer. Tidak perlu npm build atau download ulang model untuk instalasi patch.

### Rollback
Stop server. Gunakan script dari folder patch:
```powershell
& "D:\AffiliateAutoStudio-v0.1.0\.venv\Scripts\python.exe" ".\install_patch.py" "D:\AffiliateAutoStudio-v0.1.0" --restore "D:\AffiliateAutoStudio-v0.1.0\patch_backups\v0.2.0-<timestamp-aktual>"
```
Rollback source tidak memulihkan DB/konfigurasi secara otomatis (hindari kehilangan project baru). Jika sudah menyimpan template/layout/effect baru v0.2.1, v0.2.0 tidak memahami semua field baru; backup data terkini dahulu dan pikirkan pemulihan database/template sebelum menjalankan versi lama. Backup awal ada di folder patch_backups.

## Perubahan visual

- Apply subtitle menyimpan konfigurasi dan menaikkan visual_revision (terpisah dari revision SRT). Frontend meminta clip berdasarkan visual_revision yang sudah tersimpan. Jika versi berbeda, API mengembalikan 409. Clip aktual FFmpeg tampil di Video preview utama, tidak dilapisi caption CSS lama. Blob URL baru + Cache-Control: no-store menghindari preview lama. Tombol kembali ke video review membuka timeline penuh. Jika posisi yang dipilih tidak mempunyai subtitle dalam tiga detik berikutnya, Apply memilih cue terdekat.
- Preview memakai ASS dan video_filters yang sama dengan final render, termasuk motion dan zoom berdasarkan pengaturan tersimpan. Preview berdurasi hingga 3 detik, 360x640; final 1080x1920. Audio preview tidak mencampurkan musik opsional. Preview draft bukan hasil Apply. Pastikan menyimpan editing settings dan review terlebih dahulu. Approval, SRT dan timestamp tidak diubah oleh visual Apply.
- 9 preset subtitle: 6 preset lama + Bold Impact (hierarki kata terakhir), Split Typography (hierarki/posisi berbeda), Solid Banner (panel ASS). Tidak melakukan analisis semantik AI, kata terakhir bukan selalu kata terpenting. Animasi tetap berbasis ASS.
- 7 layout cover: Editorial, Dynamic, Minimal, Retro, Premium, Brutalist, Collage. Layout membedakan framing foto, panel, aksen bentuk/garis, palet, posisi teks; preset lama tanpa key layout menggunakan legacy. Collage merupakan komposisi foto berbingkai, bukan segmentasi wajah/AI background removal. Face detection tetap opsional; posisi adaptif bersifat heuristik.
- Apply cover juga meregenerasi JPEG. Gallery builtin berupa 16 JPEG sample hasil engine aktual dengan ilustrasi netral (bukan foto user). Custom template ditampilkan sebagai swatch; Apply menampilkan hasil aktual.
- Font OS bisa berbeda (terutama fallback Linux vs Windows). Gallery bersifat demonstrasi; gunakan actual preview untuk menilai hasil Windows.

## Daily logging
Folder logs/ pada AAS_DATA_DIR (default root aplikasi). Nama YYYY-MM-DD.log, zona waktu perangkat, UTF-8. Log baru otomatis saat rollover, periodik setiap 20 detik selama server berjalan, dan pada startup. Hanya nama log tanggal valid yang berusia >=7 hari dihapus; log lain termasuk ffmpeg.log tidak dihapus. Tidak ada log cloud.

Catatan: successful polling health/project list tidak dicatat untuk mengurangi noise. Log mencatat API status/latency, job stage, project ID, job ID per stage, elapsed wall time, CPU time dan RSS proses backend, byte output/durasi video, model dan jumlah cue, visual revision, error stack dan startup/shutdown. CPU/RSS bukan total sistem atau proses anak FFmpeg; duration/bytes menunjukkan throughput, bukan benchmark hardware. Detail exception dapat mengandung path atau informasi diagnostik, tinjau sebelum berbagi. SRT dan naskah tidak sengaja disalin ke log. Format contoh:
```
2026-12-19 17:25:01 [INFO] stage=subtitle_preview project=... job=... event=start
2026-12-19 17:25:03 [INFO] stage=subtitle_preview project=... job=... elapsed_ms=2000.0 backend_cpu_ms=12.0 backend_rss_mib=88.5
```

## Uji manual setelah install
1. Buka project yang sudah approved, pilih Subtitle, Bold Impact, Apply. Pastikan video utama berganti menjadi preview visual diterapkan, tanpa overlay ganda. Pilih Split Typography lalu Apply; tampilannya berubah. Kembali ke review; isi/approval tetap.
2. Uji cover Brutalist dan Premium Cinematic; klik Apply dan bandingkan komposisinya. Render dua kali; output lama tetap ada.
3. Pastikan log harian berisi event Apply dan preview. Jika error, kirim file log tanggal tersebut dan ffmpeg.log render terkait (redaksi data pribadi jika perlu).
4. Jalankan run-tests-v0.2.1.bat di folder instalasi untuk regresi backend. Tes ASR aktual dilewati bila model tidak tersedia.

## Build source (opsional)
Frontend dist sudah dibangun. Untuk build ulang:
```powershell
cd frontend
npm ci
npm run build
```
Gallery disertakan juga dalam frontend/public/assets/gallery. Untuk regenerate dari root dengan font OS sekarang: python -m tools.generate_gallery frontend/public/assets/gallery. Browser test opsional tests/ui_v021.py membutuhkan Playwright dan Chromium kompatibel, gunakan CHROMIUM_BIN (server port 8765 harus bebas).
