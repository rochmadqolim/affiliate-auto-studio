# Release history

## v0.10.4 — Segmentation Recovery Fix
- Cue ASR yang tidak punya interval kosong lagi dipulihkan tanpa membuang teks. Jika Words on screen tidak mungkin dipenuhi, batas visual dilonggarkan; batas 500 karakter dan durasi positif tetap berlaku.
- Estimasi lokal berbobot hanya untuk area yang tidak bisa dibagi; anchor yang masih muat dipertahankan. Kasus ekstrem memakai rentang lebih luas yang tetap dibatasi durasi video/range transkripsi ulang.
- Retry memakai prepared video existing; checkpoint segmentasi lama yang belum selesai diperiksa kembali. Project lama, subtitle manual/import, render, history, dan model/dependency tidak diubah.

## v0.10.3 — Subtitle Intelligence Fix
- ASR otomatis melewati cue kosong dan membagi hasil panjang sesuai Words on screen; Full Sentence memakai batas ucapan, tanda baca, panjang dan durasi. Validasi manual/import tetap ketat.
- Timing mempertahankan anchor Whisper yang valid, termasuk saat ejaan/split/merge berubah; hanya kata tanpa boundary valid yang diestimasi berbobot, menggunakan batas VAD existing bila tersedia. Preview dan render memakai timeline identik; estimasi tidak diklaim sebagai forced alignment.
- Review > Rapikan subtitle untuk project existing secara eksplisit, dengan backup serta invalidasi approval/hook hanya ketika berubah. Retry memakai media prepared existing jika valid. Tidak ada model/dependency baru atau migrasi project otomatis.

## v0.10.2 — Render Management
- Exports: hapus satu hasil render melalui ikon tempat sampah dengan konfirmasi. Bersihkan folder output terkait; project, subtitle, konfigurasi, dan render lain tetap tersimpan.
- Statistik historis produksi dan publikasi dipertahankan; output terakhir yang dihapus tidak menghapus approval. Proteksi project ter-pin, proses aktif, folder bersama, download, dan lease preview multi-device.
- Folder dipindahkan sementara sebelum commit SQLite dan dipulihkan jika commit gagal. Tidak ada dependency baru.

## v0.10.1 — Publishing Tracker & Overview Simplification
- Exports: tandai Published secara manual per hasil render, waktu otomatis dan pembatalan melalui ikon yang sama. Status terpisah dari project, dengan revision untuk konflik antar perangkat. Tidak ada upload atau share langsung.
- Project History: jumlah Published per output serta filter status publikasi. Overview: Draft aktif, Konten selesai per project, Total render, Published per output, dan grafik produksi vs publikasi. Distribusi konten, framework, rata-rata dan render ulang tidak lagi ditampilkan; periode dan filter mode tetap.
- Ledger publikasi lokal bertahan setelah cleanup dan rollback; status lama tidak direkonstruksi. Tidak ada dependency baru. Fitur editing dan rendering existing dipertahankan.

## v0.10.0 — Safe Zone & Framing
- Affiliate: panduan Safe Zone normal Shopee dengan toggle toolbar, peringatan subtitle aktif dan soft snapping. Area promosi sementara hanya peringatan; tidak ada simulasi kartu produk, logo, atau platform selector. Guide tidak ikut dirender.
- Editing > Video Framing: Position X/Y, scale 100–150%, Auto Fill, Reset, preview real-time dan Auto Save. Crop proporsional sebelum subtitle/overlay hook; frame rate, output 9:16, audio dan timing tetap.
- Contextual Zoom dibatasi agar total zoom tidak melebihi 150%; preview manual framing mengikuti geometri render. Cover Studio dan Sharing tidak diubah. Tidak ada dependency/schema baru; project lama memakai framing identitas.

## v0.9.3 — First Run Setup Improvement
- Standard Setup memakai production dist yang sudah tersedia; npm/Node.js tidak wajib. Memvalidasi Python, FFmpeg/ffprobe, ass/libx264, dan frontend; menyiapkan dependency Python serta model small-id otomatis.
- Pengulangan setup mempertahankan environment kompatibel, dependency sesuai, model siap, konfigurasi lokal dan seluruh data project. Setup berhenti jika Studio berjalan atau prerequisite gagal; tidak memasang aplikasi sistem otomatis.
- Developer Setup (`setup.bat --dev`) menjalankan npm ci dan build frontend ke staging, memvalidasi sebelum publikasi dan mempertahankan asset lama. Tidak ada perubahan dependency, schema, fitur editing atau production UI dari v0.9.2.

## v0.9.2 — Live Cover Preview
- Tambahkan Full Video Preview pada Video Cover, sambil mempertahankan tombol Preview Video Cover pendek FFmpeg existing. Satu video prepared/proxy yang sama; komposisi still/layer pada browser tanpa encoding ulang seluruh video.
- Static/Motion memiliki prefix hening sesuai durasi, Fade melarut ke frame pertama; Overlay tidak menggeser durasi maupun subtitle. Seek timeline diterjemahkan ke waktu video asli agar karaoke tetap sinkron.
- Auto Save memperbarui hanya layer/config tersimpan, pausakan playback dan kembali ke awal tanpa autoplay. Cache layer terbatas berdasarkan desain dan media; timing-only edits tidak membutuhkan fetch layer tambahan. JPEG tersimpan dipakai ulang pada Static/Motion.
- Tombol keluar kembali ke preview native; kontrol play, pause, seek, mute pada mode penuh inline. Jika browser memblokir playback setelah prefix, tekan Play untuk melanjutkan. Preview bukan render final; treatment lengkap tetap FFmpeg. Tidak ada dependency baru atau perubahan schema.

## v0.9.1 — Transcription Accuracy Fix
- Validasi otomatis subtitle ASR pada timeline audio prepared: satu VAD yang juga dipakai untuk speech-gap recovery, level PCM, dan confidence Whisper. Tidak menggunakan blacklist kata.
- Menghapus cue tanpa dukungan ucapan hanya bila bukti cukup kuat; prefix/suffix beberapa kata dapat dibuang jika alignment utuh dan konteksnya jelas hening. Cue meragukan, kata dekat ucapan, teks manual, dan import SRT dipertahankan.
- Berlaku untuk Affiliate, Sharing, transkripsi ulang penuh dan per cue. Subtitle project lama tidak diubah otomatis; transkripsi ulang tetap memiliki backup dan proteksi hasil kosong. Checkpoint ASR belum selesai dari versi lama divalidasi dengan proses baru saat retry; prepared video tetap dapat digunakan.
- Model, batas RAM, word timing, workflow, dan seluruh fitur v0.9.0 dipertahankan. Tidak ada dependency/model tambahan. Review subtitle masih diperlukan; akurasi dan waktu proses aktual bergantung pada rekaman/perangkat.

## v0.9.0 — Device & Session Management
- Ikon perangkat dan indikator jumlah sesi pada header, modal responsive dengan perangkat, browser, IP koneksi dan terakhir aktif. Secure Access tetap dapat diakses.
- Default 3 sesi browser, batas lokal 1–5. Login baru saat penuh ditolak tanpa menendang sesi yang sudah terhubung. Browser yang sudah login memakai slot yang sama.
- Disconnect manual dengan konfirmasi; penurunan batas di bawah sesi terpakai ditolak. Passcode per startup, rate limit, logout dan aturan jaringan existing dipertahankan. Metadata minimum terpisah dari tabel sesi lama untuk kompatibilitas rollback.

## v0.8.0 — Content Overview Studio
- Tab Overview dalam Project History (Projects tetap default), tanpa menu baru; sorting, pin/unpin, penghapusan, dan Auto Cleanup tidak berubah.
- Statistik Draft aktif, Konten Selesai (render pertama per project), Total Render, render ulang dan rata-rata harian; filter periode kalender dan mode, tren dan distribusi framework.
- Ledger SQLite lokal yang kompatibel untuk rollback, pencatatan atomik saat render berhasil, backfill output lama yang masih tercatat, dan statistik persisten setelah penghapusan. Tidak ada integrasi eksternal atau salinan video.
- Known issue dari v0.7.2: buffering pertama di iPhone/iPad belum terselesaikan.

## v0.7.2 — Smart Playback Optimization
- Native preload untuk preview aktif, streaming MP4 byte-range, cache private dan indikator buffering. Proxy ringan yang sudah siap digunakan otomatis saat video dijeda, tanpa mengganggu seek atau hook.
- Upload sumber baru Affiliate dan Sharing maksimal 60 detik, diperiksa lewat metadata browser dan diverifikasi FFprobe sebelum antrean. Format yang tidak didukung browser divalidasi di server; project lama dan durasi render final tetap bebas batas baru.

## v0.7.1 — Performance & Recovery Studio
- Validasi RAM sebelum preprocessing dan sebelum inferensi; status Menunggu RAM / Siap dicoba lagi menggunakan RAM terkini, termasuk project lama.
- Retry manual dari checkpoint video/subtitle yang tervalidasi, tanpa upload ulang; error lama tidak ditampilkan sebagai kondisi terkini.
- Hindari probe media ganda dan tumpang tindih ekstraksi audio/model; batasi thread saat RAM sangat sempit. Proxy ringan opsional diproses setelah Review siap.
- Profiling tahapan, waktu total dan sampel RAM tersedia terendah, tanpa mengubah kualitas ASR atau resolusi output.

## v0.7.0 — Integrated Video Cover & Clean Opening
- Video Cover opsional pada Cover Studio Affiliate dan Sharing: Static, Motion, Overlay; durasi 0,5–3 detik; Cut atau Fade 0,3 detik. Default OFF.
- Auto Apply & Auto Save, preview pendek pada canvas; cover JPG tetap terpisah.
- Clean Opening tanpa tipografi pembuka otomatis, dengan subtitle, contextual zoom dan Smart Opening Hook tetap aktif.

## v0.6.4 — Legacy Snapshot Compatibility
- Kenali dua snapshot lama pada root backup metadata boolean: studio.sqlite3 dan visual_templates.json.
- Pertahankan pemeriksaan struktur source, penolakan file asing dan link, proteksi runtime, pin, transisi dan update pending; cleanup tetap manual.

## v0.6.3 — Legacy Backup Compatibility
- Kenali metadata boolean backup installer v0.2.0–v0.4.3 yang telah diverifikasi struktural; tanpa klaim checksum historis.
- Kenali record pembuatan konfigurasi v0.5.5 tanpa menimpa atau menghapus konfigurasi hidup.
- Tampilkan alasan backup legacy dilewati; tetap memerlukan konfirmasi dan melindungi data aktif, backup transisi, pinned, serta update pending.

## v0.6.2 — Release & Backup Management
- Release History dari CHANGELOG.md, offline, dengan indikator versi baru per browser.
- Monitor kapasitas Application Backup melalui Storage Management.
- Retensi dua backup Git terbaru setelah validasi update berhasil; lindungi rollback aktif, pinned dan migrasi.
- Cleanup backup patch lama secara manual, dengan preview, konfirmasi dan validasi folder.

## v0.6.1 — Open Source Git-based Update System
- Update berbasis Git tag stable pada main; validasi fast-forward, kompatibilitas dan production assets.
- Snapshot SQLite dan konfigurasi lokal; rollback source tanpa menimpa database hidup.
- Pisahkan data runtime dan file privat dari tracking release; pertahankan riwayat Git lama.

## v0.6.0 — Transcription Intelligence
- Rekonsiliasi timestamp kata, gap recovery dan semantic segmentation berbasis aturan.
- Confidence flags, transkripsi ulang sebagian cue, ASR memory dan benchmark opsional.

## v0.5.6 — Lightweight Studio
- Resource profile, memory guard, proses terisolasi, preview proxy dan opsi Intel QSV dengan fallback CPU.

## v0.5.5 — Secure Access
- Autentikasi wajib, dynamic passcode dan pengaturan jaringan lokal.

## v0.5.4.1 — Mobile Workspace Refinement
- Fokus editing mobile, layout New Project dan Project History tanpa page scroll panjang.

## v0.5.4 — Mobile Design Studio
- Fixed preview, panel scroll independen, drag posisi, center guides dan snapping.

## v0.5.3 — Storage Management & Auto Cleanup
- Retensi project, cache dan log; monitoring, hard limit, pin dan proteksi project aktif.

## v0.5.2 — Structured Typography Thumbnail
- Blok tipografi, preset cover, pengaturan spacing, posisi dan skala.

## v0.5.1.1 — Subtitle Studio Refinement
- Perbaikan opsi uppercase, active word box dan preview efek.

## v0.5.1 — Unified Subtitle Studio
- Preset subtitle, efek, download font, outline, text background dan auto-save.

## v0.5.0 — Sharing Mode
- Mode konten umum, profil visual, subtitle review dan impor SRT.

## v0.4.4 — Canvas Workspace
- Penyederhanaan input New Project dan layout workspace.

## v0.3.4 — Smart Audio & Color
- Smart audio, normalisasi dan color treatment.

## v0.3.3 — Smart Visual Direction
- Contextual zoom dan smart opening hook.

## v0.3.2 — Smart Auto Cut
- Mode pemotongan dan perlindungan ucapan.

## v0.2.5 — Smart Thumbnail Designer
- Pemilihan frame, template, OCR dan segmentasi opsional.

## v0.2.3 — Realtime Subtitle Overlay
- Preview subtitle pada video saat editing.

# v0.2.1
- Persisted subtitle visual revision + cache-bypassing regenerated actual preview in primary player.
- 3 new subtitle presets, 7 compositional cover presets, legacy style fallback.
- Gallery with 16 engine-rendered example stills, custom style swatches.
- Local daily logger, 7-day cleanup, stage/API timing and backend resource snapshots.
- Manifest-verified staged update, automatic source backup/rollback, isolated backend smoke test.
- Updated frontend production build, tests, documentation.
