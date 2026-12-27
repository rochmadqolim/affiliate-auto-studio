# Affiliate Auto Studio

**v0.10.4 — Segmentation Recovery Fix**

Jika Words on screen tidak dapat dipenuhi karena timestamp terlalu rapat, segmentasi otomatis melonggarkan jumlah kata dan memakai estimasi lokal bila perlu. Cue tetap berdurasi positif, maksimal 500 karakter, dan tidak memperpanjang video. Jika batas teknis benar-benar tidak dapat dipenuhi, transkrip pemulihan disimpan lokal. Gunakan Coba lagi pada project error tanpa upload ulang.

ASR otomatis menyaring cue kosong, membagi cue panjang, dan mengelompokkan subtitle menurut Words on screen tersimpan (1–5 kata atau Full Sentence dengan batas natural). Timestamp kata yang tersedia dipertahankan, kata tanpa timestamp memakai estimasi lokal berbobot dan ditandai sebagai estimasi; timing yang sudah diketahui tidak disamaratakan. Review, Editing dan render memakai perhitungan yang sama. Kata sisipan tanpa ruang timing bisa tetap tampil tanpa highlight tersendiri; dalam kondisi ini kelompok cue dapat sedikit melebihi batas kata daripada menggeser timestamp yang terukur. Validasi manual/SRT tetap ketat. Tidak ada model atau dependency baru.

Project existing tidak diubah saat startup. Untuk menerapkan Words on screen terbaru pada subtitle tersimpan, buka Review > Rapikan subtitle; jika berubah, backup dibuat dan approval/hook perlu ditinjau kembali. Project gagal transkripsi dapat memakai Coba lagi tanpa upload ulang. Timing estimasi bukan forced alignment; dengarkan dan koreksi hasil Review.

### Render Management

Pada Exports > Render history, gunakan ikon tempat sampah untuk menghapus satu hasil render setelah konfirmasi. Video final, thumbnail dan folder output terkait dihapus; project, subtitle, konfigurasi serta ledger produksi/publikasi tetap tersimpan. Jika output terakhir dihapus, project yang sudah disetujui tetap siap dirender kembali. Project ter-pin, proses render aktif, folder bersama, download aktif, dan preview yang masih memiliki lease dilindungi. Preview final memperbarui lease setiap 15 detik; lease berakhir setelah 60 detik jika browser tak lagi aktif. Tidak ada dependency baru.

### Publishing Tracker & Overview Simplification

Pada Exports > Render history, tekan ikon centang per hasil render untuk menandai Published. Tekan kembali untuk membatalkan. Status dan waktu penandaan disimpan lokal, tersinkron melalui polling pada sesi perangkat lain. Ini bukan upload atau verifikasi otomatis oleh platform. Project History menampilkan jumlah Published per output dan filter publikasi.

Overview kini berisi Draft aktif, Konten selesai (render pertama per project), Total render, Published (hasil yang ditandai secara manual pada periode tersebut) dan satu grafik produksi/publikasi. Statistik tetap tercatat setelah cleanup. Status publikasi lama tidak ditebak. Tidak ada dependency baru atau penyiapan ulang.

### Safe Zone & Framing

Affiliate Mode: aktifkan/nonaktifkan panduan Safe Zone dengan ikon scan pada toolbar video. Merah menunjukkan area UI utama yang berisiko tertutup; kuning menunjukkan area promosi sementara. Batas konservatif mengacu pada contoh tampilan normal Shopee, bukan spesifikasi resmi. Peringatan memakai estimasi dimensi subtitle aktif, termasuk stroke/background; snapping lembut saat mendekati batas, tidak mengunci posisi. Tidak ikut dirender. Cover Studio, Sharing, dan posisi subtitle project lama tidak berubah.

Buka **Editing > Video Framing** untuk Position X/Y (-25% hingga +25% dari canvas), Scale 100–150%, Reset dan Auto Save. Pergeseran otomatis menaikkan scale minimum untuk tetap mengisi canvas; menurunkan scale membatasi offset. Tidak ada stretching, blank atau penambahan durasi akibat framing. Framing mempengaruhi footage saja, bukan subtitle dan elemen cover. Crop manual tampak langsung pada preview, dan diterapkan sebelum Contextual Zoom, warna dan subtitle saat FFmpeg render. Gabungan zoom dibatasi 150%; zoom kontekstual dinamis dan treatment lainnya tetap hanya lengkap pada render final. Project lama default 100%, X/Y nol. Tidak ada model atau dependency baru. Tidak perlu setup ulang untuk update dari v0.9.3.

Standard Setup kini otomatis menyiapkan Python dependency dan Small-ID serta memakai frontend production yang sudah tersedia (tanpa Node.js/npm). Developer Setup tersedia melalui `setup.bat --dev`. Konfigurasi, model dan project existing tetap dipertahankan.

Pada Design > Cover > Video Cover, pilih **Full Video Preview** setelah Include Cover aktif dan desain tersimpan. Preview pendek FFmpeg tetap tersedia melalui **Preview Video Cover**. Full preview memakai kembali video prepared/proxy, dengan layer gambar di browser; tidak membuat MP4 baru. Static/Motion menambah prefix hening, Overlay memakai waktu video asli. Perubahan tersimpan diperbarui otomatis saat preview penuh aktif, tanpa autoplay. Gunakan kontrol timeline, play/pause, mute dan tombol keluar. Jika browser membatasi playback otomatis setelah prefix, tekan Play kembali untuk melanjutkan. Preview inline tidak menampilkan seluruh treatment final (render final tetap FFmpeg), dan perlu diuji pada perangkat/mobile aktual.

Transkripsi otomatis memakai deteksi speech lokal yang sudah tersedia untuk menyaring subtitle pada interval tanpa dukungan ucapan, dengan konfirmasi level audio dan/atau confidence decoder. Tidak ada blacklist kalimat, model baru, pemotongan video tambahan, atau perubahan timing kata yang dipertahankan. Dalam kondisi ragu, subtitle dipertahankan untuk Review. Berlaku untuk Affiliate dan Sharing serta transkripsi ulang. Project lama tidak berubah otomatis; gunakan Ulangi transkrip bila perlu dan periksa hasilnya. Jika hasil ulang kosong, subtitle sebelumnya tetap disimpan. VAD yang tidak tersedia/gagal tidak menghapus teks otomatis.

Ikon perangkat pada header membuka modal Device Management. Default 3 sesi browser (batas 1–5, tersimpan lokal), login baru ditolak ketika penuh tanpa mengeluarkan sesi lain. Disconnect manual, status permintaan terakhir, serta Secure Access existing tetap tersedia. Restart tetap merotasi passcode dan mencabut sesi, tetapi mempertahankan batas yang dikonfigurasi.

Project History memiliki tab Projects (default) dan Overview. Statistik produksi tersimpan lokal pada SQLite dan tetap tersedia setelah project/output dihapus. Hasil render sebelum upgrade yang masih tercatat akan diimpor tanpa duplikasi; data yang telah terhapus tidak direkonstruksi. Periode mengikuti waktu lokal laptop.

Upload video baru (Affiliate/Sharing) maksimal 60 detik; video lama dan hasil render tidak dibatasi. Preview ringan dipilih secara aman saat video dijeda, dengan native preload dan HTTP byte ranges.

Affiliate Auto Studio adalah aplikasi editing video berbasis web lokal untuk mempercepat produksi video vertikal affiliate dan konten umum. Transkripsi, analisis, editing otomatis, dan rendering berjalan pada komputer pengguna tanpa API AI berbayar.

### Performance & Recovery

Jika Project History menampilkan **Menunggu RAM**, Studio memeriksa RAM fisik tersedia terbaru secara berkala. Setelah status **Siap dicoba lagi**, buka project lalu pilih Coba lagi; video tidak perlu di-upload ulang. Project lama dengan pesan RAM v0.7.0 juga didukung. Proses hanya berjalan setelah tindakan pengguna, dengan pemeriksaan RAM ulang sebelum kerja berat. Batas aman small-id tetap 1250 MB (perkiraan ruang kerja awal), bukan jaminan RAM maksimum.

Processing terakhir menampilkan waktu tahapan dan RAM tersedia terendah yang disampel. Log harian mencatat detail sub-tahapan dan proxy terpisah. Proxy ringan tersedia setelah dibuat secara serial; saat pertama membuka Review, video master dapat dipakai sementara. Buka ulang project untuk memilih proxy yang sudah siap. Hasil final tetap 1080 × 1920, 30 fps.

### Video Cover

Pada Design > Cover, buka kategori Video Cover (default OFF). Static memakai JPG desain tersimpan, Motion memberi zoom ringan; keduanya menambahkan durasi cover sebelum narasi. Overlay memakai typography dan logo dari desain di atas footage tanpa memperpanjang video. Cut instan; Fade 0,3 detik, tanpa layar hitam. Preview pendek memperlihatkan efek pada prepared video (tanpa treatment final). JPG tetap terpisah. Subtitle dan narasi tetap sinkron, dan tipografi otomatis pembuka dihilangkan tanpa menonaktifkan zoom.

Dokumentasi ini mengikuti source aktif pada `backend/`, `engine/`, `frontend/`, serta script instalasi di root project. Target laptop Intel Gen 8 dengan RAM 4–8 GB adalah sasaran penggunaan, bukan klaim benchmark atau jaminan kinerja.

## Daftar Isi

1. [Tentang Aplikasi](#1-tentang-aplikasi)
2. [Fitur Utama](#2-fitur-utama)
3. [Teknologi yang Digunakan](#3-teknologi-yang-digunakan)
4. [Persyaratan Sistem](#4-persyaratan-sistem)
5. [Instalasi](#5-instalasi)
6. [Menjalankan Aplikasi](#6-menjalankan-aplikasi)
7. [Alur Penggunaan](#7-alur-penggunaan)
8. [Model AI dan Pemrosesan Offline](#8-model-ai-dan-pemrosesan-offline)
9. [Optimasi Performa](#9-optimasi-performa)
10. [Konfigurasi Aplikasi](#10-konfigurasi-aplikasi)
11. [Pengelolaan Penyimpanan](#11-pengelolaan-penyimpanan)
12. [Struktur Direktori Project](#12-struktur-direktori-project)
13. [Update dan Rollback](#13-update-dan-rollback)
14. [Troubleshooting](#14-troubleshooting)

## 1. Tentang Aplikasi

Aplikasi mengurangi pekerjaan berulang: memotong jeda, menyiapkan video vertikal, mentranskripsikan narasi, menata subtitle, memberi arahan visual, dan membuat thumbnail. Hasil otomatis tetap perlu ditinjau, terutama teks, framing, dan ketepatan informasi produk.

**Offline-first:** media diproses menggunakan file dan model lokal setelah persiapan selesai. Instalasi dependency, download model, dan download font tambahan dapat membutuhkan internet. Akses jarak jauh melalui Tailscale mengikuti kebutuhan konektivitas Tailscale.

**Lightweight:** aplikasi memakai satu antrean editing, batas thread, proxy preview, pemeriksaan RAM, dan proses terpisah untuk inferensi tertentu. Saat dibuka dari ponsel, pemrosesan dan penyimpanan tetap berlangsung pada komputer yang menjalankan backend.

## 2. Fitur Utama

| Fitur | Implementasi yang tersedia |
| --- | --- |
| Affiliate Mode | Brief produk dan masalah audiens; framework AIDA, PAS, dan BAB; profil Clean, Dynamic, dan Cinematic. Arahan editing memakai analisis lokal dan aturan. |
| Sharing Mode | Konten umum dengan profil Natural Dynamic, Cinematic Editorial, dan Dynamic Pop, tanpa brief penjualan. |
| Smart Auto Cut | Mode Off, Natural, dan Dynamic; menggabungkan level hening dan speech detection dengan padding ucapan. Kegagalan deteksi mempertahankan media secara konservatif. |
| Smart Visual Direction | Opening hook, contextual zoom, motion, dan arahan visual sesuai mode/profil. |
| Smart Audio & Color | Normalisasi, musik lokal dengan ducking dan fade, noise reduction opsional, limiter, serta color treatment. |
| Unified Subtitle Studio | Review teks dan waktu, impor SRT, transkripsi ulang, preset, font, styling, posisi, animasi, dan persetujuan review sebelum render. |
| Structured Typography Thumbnail | Cover statis dengan blok tipografi terstruktur, preset, layout, frame otomatis/manual atau gambar upload, preview, dan export. Segmentasi subjek dan OCR memerlukan dependency Smart Thumbnail opsional. |
| Mobile Design Studio | Layout responsif, penggeseran posisi melalui pointer/sentuhan, panduan posisi, dan snapping ke tengah. |
| Storage Management & Auto Cleanup | Inventaris, retention, batas kapasitas, pin project, preview cleanup, dan pembersihan berkala. |
| Secure Access & Dynamic Passcode | Login wajib, passcode baru setiap startup, pengelolaan sesi, dan pembatasan percobaan login. |
| Lightweight Resource Optimization | Profil otomatis, batas thread, Memory Guard, proxy, isolated worker, dan Intel QSV opsional dengan fallback CPU. |
| Release & Backup Management | Riwayat release offline, ukuran backup aplikasi, retensi Git setelah update, dan cleanup legacy manual. |
| Project History dan Smart Caption | Membuka kembali project, re-edit/re-render, mengunduh hasil, serta menyiapkan caption dan hashtag secara lokal. |

## 3. Teknologi yang Digunakan

| Lapisan | Teknologi |
| --- | --- |
| Frontend | React 19, TypeScript 5.8, Vite 6, Lucide React, CSS |
| Backend | Python, FastAPI, Uvicorn, Pydantic, python-multipart |
| Video/audio | FFmpeg, ffprobe, libass, libx264/AAC; Intel QSV opsional |
| AI transkripsi | Faster Whisper 1.2.1, CTranslate2, CPU INT8; NumPy untuk audio |
| Gambar/thumbnail | Pillow; ONNX Runtime + U2-Net dan Tesseract opsional |
| Face detection Sharing | OpenCV opsional; Haar cascade atau model YuNet lokal jika disediakan |
| Database | SQLite melalui standard library Python; metadata project dan autentikasi terpisah |
| Download model | huggingface-hub untuk download eksplisit; runtime memakai path lokal |

Dependency utama tercantum pada [requirements.txt](requirements.txt) dan [frontend/package.json](frontend/package.json). Package Smart Thumbnail dan face detection dipasang melalui script opsional.

## 4. Persyaratan Sistem

| Komponen | Minimum yang ditargetkan | Rekomendasi penggunaan |
| --- | --- | --- |
| CPU | Intel Core Gen 8 atau kelas setara | CPU multi-core; Intel iGPU dengan driver aktif jika mencoba QSV |
| RAM | 4 GB, profil Eco, dengan RAM tersedia yang cukup | 8 GB atau lebih; tutup aplikasi berat |
| Storage | Ruang untuk dependency, model, input, file kerja, dan output | SSD dengan ruang cukup untuk beberapa salinan media |
| GPU | Tidak wajib | Intel QSV opsional; transkripsi tetap CPU INT8 |
| OS | Windows sebagai jalur instalasi yang disediakan | Windows 64-bit dengan dependency pada PATH |

README ini tidak menyatakan hardware tertentu telah lolos benchmark. Kebutuhan aktual mengikuti durasi, resolusi sumber, model, efek, serta RAM tersedia. Script pengujian/benchmark dalam repository bukan jaminan kinerja pada perangkat pengguna.

Dependency sistem:

- Python **3.10–3.14** (64-bit; 3.12 disarankan untuk instalasi baru). Ketersediaan wheel bergantung pada interpreter/platform. Environment kompatibel yang sudah ada dipakai kembali.
- FFmpeg full build, `ffprobe`, filter `ass`/libass, serta encoder `libx264`.
- Browser modern. Tesseract 5 hanya diperlukan untuk OCR Smart Thumbnail.
- **Khusus Developer Setup:** Node.js 20+ (22/24 LTS disarankan), npm, dan `frontend/package-lock.json`. Standard Setup tidak membutuhkan Node.js/npm.

Beberapa bagian engine lintas platform, tetapi script instalasi dan deteksi LAN otomatis ditujukan untuk Windows.

## 5. Instalasi

Instal Git, Python dan FFmpeg terlebih dahulu. Buka PowerShell baru dengan izin tulis. Setelah tag v0.10.4 dipublikasikan, clone release ke folder baru (jangan menimpa project existing):

```powershell
git clone --branch v0.10.4 https://github.com/rochmadqolim/affiliate-auto-studio.git AffiliateAutoStudio
cd AffiliateAutoStudio
git switch -c main
.\setup.bat
.\start.bat
```

Jika sudah berada di folder repository, cukup jalankan `.\setup.bat`. Hentikan Studio sebelum setup.

### Standard Setup (default)

- Validasi Python, FFmpeg/ffprobe, filter `ass`, encoder `libx264`, dan file production frontend.
- Buat `.venv` bila belum ada; gunakan kembali environment yang kompatibel. Pasang dependency dari requirements hanya bila belum sesuai, tanpa meminta pip upgrade rutin.
- Unduh Small-ID INT8 otomatis bila belum siap; gunakan model existing tanpa download ulang.
- Buat `.env.aas` dari default lokal hanya bila belum ada. Tidak mengubah database, project, output, backup, atau konfigurasi existing.
- Tidak menjalankan npm, tidak menghapus node_modules, dan tidak mengubah `frontend/dist`. Internet diperlukan untuk dependency/model yang belum tersedia.

Jalankan ulang perintah yang sama setelah memperbaiki error. Jika .venv rusak, hentikan Studio dan pindahkan .venv ke folder cadangan secara manual sebelum menjalankan setup kembali. Jika dist hilang, pulihkan file release yang sesuai atau gunakan mode developer.

### Developer Setup (opsional)

```powershell
.\setup.bat --dev
```

Menjalankan instalasi dependency frontend terkunci (`npm ci`) dan build TypeScript/Vite ke folder staging. Setelah dist baru terverifikasi, asset dipublikasikan dan index diperbarui terakhir tanpa menghapus asset lama. Developer perlu meninjau dan commit perubahan dist bila membuat release. Standard Setup tetap tidak mengubah source/frontend build.

### Download model dan fitur opsional

```powershell
.\download-model.bat small-id
```

Tanpa argumen, script juga memilih `small-id`. Download membutuhkan internet dan memvalidasi `model.bin`, `config.json`, serta `tokenizer.json`.

Setup opsional:

```powershell
.\setup-smart-thumbnail.bat
.\setup-sharing-face.bat
```

Script Smart Thumbnail memasang ONNX Runtime, mengunduh U2-Net Standard serta OCR language data `eng`/`ind`, lalu memeriksa Tesseract. Instal executable Tesseract 5 secara terpisah dan tambahkan ke PATH atau atur `AAS_TESSERACT`.

Script Sharing memasang `opencv-python-headless==4.10.0.84` jika OpenCV belum tersedia. Tanpa face detector, Sharing memakai zoom tengah yang konservatif.

### Konfigurasi awal

Tidak diperlukan token layanan AI. Untuk penggunaan pada komputer sendiri, gunakan `--mode local`. Pengaturan persisten jaringan tersedia pada `.env.aas`.

Standard Setup mengikuti `AAS_MODELS_DIR` atau `AAS_DATA_DIR/models` (default root/models), sama seperti backend. Jika menjalankan download-model.bat secara terpisah dengan direktori data khusus, tetapkan AAS_MODELS_DIR secara eksplisit.

## 6. Menjalankan Aplikasi

```powershell
.\start.bat
```

Launcher membuka browser setelah server siap. Alamat lokal default: **http://127.0.0.1:8765** atau **http://localhost:8765**. Jika port diubah, ikuti alamat pada terminal. Hentikan server dengan **Ctrl+C** pada terminal yang sama. Lock aplikasi membatasi satu instance aktif.

Opsi startup yang tersedia:

```powershell
.\start.bat --mode local
.\start.bat --mode private
.\start.bat --mode lan
.\start.bat --mode all
.\start.bat --port 8877 --no-browser
.\start.bat --profile eco --encoder cpu
```

| Mode | Akses |
| --- | --- |
| `local` | Loopback komputer server. |
| `private` | Loopback dan IPv4 Tailscale jika aktif; default konfigurasi launcher. Tanpa Tailscale tetap lokal, tanpa fallback LAN otomatis. |
| `lan` | Loopback dan satu IPv4 LAN yang dipilih. Beberapa adapter aktif akan memunculkan pilihan. |
| `all` | Loopback, Tailscale jika aktif, dan LAN yang dipilih secara eksplisit. |

Untuk ponsel/perangkat lain, gunakan mode LAN pada jaringan pribadi yang sama atau Tailscale pada perangkat yang diizinkan. Buka alamat yang ditampilkan launcher. `--lan-ip` dapat menentukan IPv4 privat milik komputer server secara manual. Launcher tidak mengubah firewall; bila diperlukan, izinkan akses hanya pada profil jaringan pribadi. LAN memakai HTTP tanpa enkripsi, sehingga gunakan pada jaringan tepercaya.

**Autentikasi wajib**, termasuk localhost. Masukkan passcode enam digit yang tampil di terminal lokal. Setiap startup normal membuat passcode baru dan mencabut seluruh sesi sebelumnya. Jangan menyimpan passcode di dokumentasi, screenshot publik, log, atau URL. Launcher harus berjalan di terminal interaktif tanpa redirect output.

Opsi mengingat perangkat memiliki batas maksimum 14 hari dan idle 7 hari, tetapi tetap berakhir saat restart. Sesi biasa memiliki batas 12 jam dan idle 1 jam. Logout perangkat atau semua perangkat tersedia melalui `/auth/account`. Opsi lama `--reset-pin` hanya menampilkan penjelasan; restart normal sudah merotasi passcode.

## 7. Alur Penggunaan

1. **Buat project.** Pilih Affiliate atau Sharing. Isi produk, masalah, dan framework pada Affiliate, atau judul serta profil Sharing. Upload video bernarasi. Format yang diterima: `.mp4`, `.mov`, `.m4v`, `.mkv`, `.webm`, `.avi`; batas upload default 2 GiB.
2. **Atur pemrosesan.** Pilih model lokal, Smart Auto Cut, unmirror, normalisasi, warna, serta profil editing. Vocabulary membantu pengenalan istilah; hasil tetap perlu diperiksa.
3. **Proses video.** Tunggu preprocessing vertikal dan transkripsi. Satu pekerjaan editing dijalankan pada satu waktu.
4. **Review subtitle.** Koreksi teks/timestamp atau impor SRT. Cue harus berurutan, tidak overlap, dan berada dalam durasi video. Transkripsi ulang tersedia, dengan backup transkrip pada project.
5. **Editing.** Atur opening hook, musik, warna, dan tampilan subtitle. Tinjau preview lalu berikan persetujuan review sebelum render; ikuti permintaan persetujuan ulang setelah perubahan.
6. **Buat thumbnail.** Pilih frame/gambar, hook, preset tipografi, font, dan layout. Periksa preview sebelum menyimpan atau mengunduh. Segmentasi/OCR bergantung pada setup opsional.
7. **Export.** Render lalu unduh hasil. Tombol membuka folder bekerja pada komputer server, bukan file manager ponsel. Tinjau caption dan hashtag sebelum publikasi.
8. **Project History.** Buka kembali project untuk re-edit/re-render, mengunduh hasil, pin, atau menghapusnya. Perhatikan retention agar project penting tetap terlindungi.

### Preview dan final export

| Media | Resolusi/perilaku |
| --- | --- |
| Master preprocessing | 1080 × 1920, 9:16, 30 fps; sumber di-scale dan di-crop memenuhi kanvas. |
| Proxy Eco | Lebar 480 piksel; tinggi mengikuti rasio dan pembulatan genap. |
| Proxy Balanced | Lebar 540 piksel; tinggi mengikuti rasio dan pembulatan genap. |
| Preview Performance | Tidak meminta proxy baru; memakai master. Kegagalan pembuatan proxy juga memiliki fallback master. |
| Preview Structured Typography Thumbnail | Lebar 540 piksel untuk preview cover. |
| Final video | MP4, 1080 × 1920, 30 fps, H.264, AAC 48 kHz stereo. Jalur CPU memakai libx264, CRF 20, audio 160 kbps. |

Proxy mengurangi beban pemutaran dan tidak menurunkan resolusi export. Preview dasar belum tentu memuat seluruh efek final; gunakan preview khusus visual/subtitle yang tersedia dan periksa hasil render. Upscaling sumber kecil tidak mengembalikan detail asli.

## 8. Model AI dan Pemrosesan Offline

### Transkripsi

Default adalah **Faster Whisper Small-ID**, dari `maleo-ai/whisper-small-id`, artefak CTranslate2 INT8 pada subfolder `ct2-int8`. Backend memakai CPU INT8, Bahasa Indonesia (`language="id"`), dan word timestamps. Small-ID menggunakan greedy decoding; model standar memakai beam search sesuai engine.

| Nama pada aplikasi/script | Sumber | Catatan |
| --- | --- | --- |
| `small-id` | `maleo-ai/whisper-small-id` | Default Bahasa Indonesia. |
| `tiny` | `Systran/faster-whisper-tiny` | Alternatif lebih kecil. |
| `base` | `Systran/faster-whisper-base` | Alternatif ringan. |
| `small` | `Systran/faster-whisper-small` | Varian Small standar. |
| `medium` | `Systran/faster-whisper-medium` | Lebih berat untuk RAM terbatas. |
| `large-v3-turbo` | `dropbox-dash/faster-whisper-large-v3-turbo` | Didukung katalog; resource lebih tinggi. |

Contoh alternatif: `.\download-model.bat base`. Model berada pada `models/faster-whisper-<nama>/`; Small-ID pada `models/faster-whisper-small-id/ct2-int8/`. Terdaftar dalam katalog tidak berarti sudah diunduh atau sesuai untuk setiap perangkat.

### Thumbnail dan model opsional

U2-Net Standard berada pada `models/smart-thumbnail/u2net.onnx` dan berjalan melalui ONNX Runtime CPU untuk segmentasi. OCR memakai Tesseract serta `eng.traineddata`/`ind.traineddata` di `models/smart-thumbnail/tessdata/`. Fitur ini tidak menggunakan layanan generative image cloud.

Sharing memakai Haar cascade OpenCV jika tersedia; YuNet opsional dikenali pada `models/sharing/face_detection_yunet.onnx`. Script Sharing memasang OpenCV, bukan mengunduh YuNet.

Whisper memakai `local_files_only=True`. Worker inferensi menetapkan mode offline Hugging Face/Transformers. Startup/render tidak mengunduh model otomatis. Selesaikan download dependency, model, dan font yang diperlukan saat online sebelum pemakaian offline.

## 9. Optimasi Performa

### Automatic Resource Profile

`auto` memilih profil dari RAM total, kemudian menurunkannya jika RAM tersedia rendah. Ini kebijakan kode, bukan hasil benchmark.

| Profil | Pemilihan otomatis | Maks. thread Whisper / FFmpeg | Lebar proxy |
| --- | --- | --- | --- |
| Eco | RAM total kurang dari 5 GiB atau tidak diketahui | 2 / 2 | 480 px |
| Balanced | RAM total 5 sampai kurang dari 10 GiB | 4 / 3 | 540 px |
| Performance | RAM total minimal 10 GiB | 6 / 4 | Tanpa proxy baru |

Thread juga dibatasi jumlah CPU logis. RAM tersedia kurang dari 2 GiB memaksa Eco; kurang dari 4 GiB menurunkan Performance ke Balanced, termasuk pilihan manual. Eco/Balanced memakai prioritas subprocess lebih rendah pada Windows.

### Isolated Process dan Memory Guard

Transkripsi dan speech detection/VAD memakai child process berumur pendek sehingga resource inferensi dilepas setelah selesai. Mekanisme ini tidak mencakup semua operasi backend/thumbnail.

Memory Guard memeriksa RAM fisik tersedia sebelum tahap berat. Ambang awal antara lain 512 MiB untuk prepare/thumbnail, 768 MiB untuk preview/render, dan 1.250 MiB untuk Small-ID. Ini pagar awal, bukan batas maksimum penggunaan atau jaminan bebas kehabisan RAM. Tutup aplikasi lain dan coba lagi jika ditolak; project tetap disimpan.

### Hardware acceleration dan fallback CPU

- `--encoder auto`: QSV dapat digunakan untuk proxy setelah uji encode berhasil; final default tetap CPU.
- `--encoder cpu`: encoding CPU.
- `--encoder qsv`: mengizinkan QSV untuk proxy dan final; kegagalan QSV dicoba ulang melalui CPU.

Deteksi QSV berlaku pada Windows. Encoder yang tercantum di FFmpeg belum menjamin driver/perangkat dapat memakainya. QSV mempercepat tahap encoding yang didukung; transkripsi tetap CPU dan filter tidak otomatis berpindah ke GPU.

## 10. Konfigurasi Aplikasi

### Jaringan dan keamanan

`.env.aas` hanya menerima empat key berikut. Contoh aman untuk penggunaan lokal:

```dotenv
AAS_PORT=8765
AAS_ACCESS_MODE=local
AAS_AUTH_ENABLED=true
AAS_LAN_IP=
```

| Key | Default kode | Nilai |
| --- | --- | --- |
| `AAS_PORT` | `8765` | 1024–65535. |
| `AAS_ACCESS_MODE` | `private` | `local`, `private`, `lan`, `all`. |
| `AAS_AUTH_ENABLED` | `true` | Wajib `true`; menonaktifkan autentikasi ditolak. |
| `AAS_LAN_IP` | Kosong | IPv4 privat komputer server; kosong memakai deteksi/pilihan adapter saat mode LAN. |

Environment proses mengungguli file; argumen `--port`, `--mode`, dan `--lan-ip` mengungguli hasil konfigurasi. Key lain pada `.env.aas` ditolak. Tetapkan opsi berikut sebagai environment terminal, bukan menambahkannya ke file tersebut.

### Data dan performa

| Environment variable | Default/perilaku |
| --- | --- |
| `AAS_DATA_DIR` | Root repository; data project, output, musik, database project, log, template. |
| `AAS_MODELS_DIR` | Backend: `<AAS_DATA_DIR>/models`; downloader Whisper: `<root repository>/models`. |
| `AAS_UPLOAD_MAX_BYTES` | `2147483648` byte (2 GiB). |
| `AAS_RESOURCE_PROFILE` | `auto`; opsi `eco`, `balanced`, `performance`; ditimpa `--profile`. |
| `AAS_ENCODER` | `auto`; opsi `cpu`, `qsv`; ditimpa `--encoder`. |
| `AAS_FFMPEG_THREADS` | Batas tambahan thread FFmpeg, tidak menaikkan batas profil. |
| `FFMPEG_PATH`, `FFPROBE_PATH` | Executable khusus; default dicari pada PATH. Setup tetap memeriksa perintah pada PATH. |
| `AAS_TESSERACT` | `tesseract`; dapat diarahkan ke executable Tesseract. |
| `HF_HUB_OFFLINE`, `TRANSFORMERS_OFFLINE` | Launcher memberi default `1`; worker memaksakan `1`. Script download Whisper mengosongkannya untuk download eksplisit. |

Contoh untuk terminal saat ini:

```powershell
$env:AAS_RESOURCE_PROFILE = 'eco'
$env:AAS_ENCODER = 'cpu'
.\start.bat --mode local
```

Database autentikasi dan lock tetap pada `<root repository>/secure_access/` meskipun direktori data dipindahkan. Jangan membagikan isinya, cookie, atau credential.

### Developer dan API

Startup melalui `.\start.bat` atau `.\.venv\Scripts\python.exe -m backend.launch` menyiapkan autentikasi serta listener. Uvicorn langsung tidak menggantikan langkah launcher.

Build frontend:

```powershell
Push-Location frontend
npm ci --no-audit --no-fund
npm run build
Pop-Location
```

Backend menyajikan `frontend/dist/`. `npm run dev` dari `frontend/` menjalankan Vite dengan proxy `/api` ke `http://127.0.0.1:8765`. Konfigurasi hanya mem-proxy `/api`; alur `/auth` dan pemeriksaan origin tidak otomatis mengikuti origin Vite. Gunakan build yang disajikan backend untuk pengujian login dan alur lengkap.

Kelompok API utama, semuanya di balik autentikasi:

| Endpoint | Fungsi |
| --- | --- |
| `GET /api/health` | Status FFmpeg, model lokal, musik, versi, resource. |
| `GET /api/projects`, `POST /api/projects` | Daftar/pembuatan; POST memakai multipart `config` dan `video`. |
| `GET /api/projects/{pid}`, `DELETE /api/projects/{pid}` | Detail dan hapus project. |
| `PUT /api/projects/{pid}/review` | Koreksi subtitle. |
| `POST /api/projects/{pid}/import-srt` | Impor subtitle. |
| `POST /api/projects/{pid}/approve` | Persetujuan review. |
| `POST /api/projects/{pid}/retranscribe` | Transkripsi ulang. |
| `POST /api/projects/{pid}/render`, `POST /api/projects/{pid}/retry` | Render/retry. |
| `/api/projects/{pid}/subtitle-studio`, `/api/projects/{pid}/visuals` | Pengaturan subtitle/visual. |
| `GET /api/projects/{pid}/outputs/{oid}/download` | Unduh export. |
| `GET /api/storage`, `PUT /api/storage/policy` | Inventaris/kebijakan. |
| `GET /api/storage/cleanup`, `POST /api/storage/cleanup` | Preview/eksekusi cleanup. |
| `GET /api/releases` | Riwayat release lokal. |
| `GET /api/storage/legacy-backups`, `POST /api/storage/legacy-backups` | Preview/cleanup backup legacy manual. |

Operasi edit tertentu memerlukan `revision` terkini. Kontrak field ada pada model Pydantic dan route `backend/main.py`, `backend/smart_routes.py`, serta `backend/caption_routes.py`.

## 11. Pengelolaan Penyimpanan

Storage Management menghitung kategori project, output, model, font, backup, database, log, cache, dan aplikasi. Ukuran logis file dapat berbeda dari alokasi fisik disk.

Default saat `storage_policy.json` pertama kali dibuat:

| Aturan | Default |
| --- | --- |
| Auto cleanup | Aktif |
| Project rendered | 7 hari |
| Project belum selesai | 14 hari |
| Log harian | 7 hari |
| Cache yang memenuhi syarat | 24 jam |
| Hard limit | `0`: tanpa batas total dari policy; pemeriksaan disk tetap aktif |
| Grace period awal | 24 jam |

Retention project mengikuti waktu pembaruan. Project pinned, sedang queued/processing/rendering, atau memiliki lease/request aktif dilindungi. Lease berlaku 15 menit dan dapat diperbarui frontend. Melepas pin memulai kembali retention.

Cleanup berjalan saat aplikasi aktif, pada startup dan sekitar setiap satu jam. Project kedaluwarsa yang memenuhi syarat dapat dihapus bersama hasilnya. Cleanup manual menampilkan kandidat dan memerlukan konfirmasi daftar terkini; refresh jika daftar berubah.

Hard limit memperhitungkan inventaris dan reservasi pekerjaan; pemeriksaan disk menyisakan buffer 128 MiB. Upload/pemrosesan dapat ditolak dengan HTTP 507. Penurunan limit tidak otomatis menghapus semua file sampai target tercapai; tinjau cleanup atau sesuaikan limit.

Pembersihan mencakup cache frame/mask thumbnail, proxy, log lama, dan file kerja sementara tertentu. Model, font, database, dan patch backup bukan kandidat penghapusan otomatis umum. Application Backup mencakup patch_backups. Git backup memiliki retensi terpisah setelah update berhasil; legacy patch backup hanya dibersihkan secara manual melalui preview dan konfirmasi. Format metadata boolean pada installer awal juga dikenal; alasan folder yang tidak bisa dihapus tersedia pada detail cleanup. Lihat GIT_UPDATE.md. Hapus project melalui UI agar metadata dan output konsisten. Simpan hasil penting pada backup terpisah; pin bukan pengganti backup.

## 12. Struktur Direktori Project

```text
AffiliateAutoStudio/
  backend/                 API, launcher, jaringan, autentikasi, storage
  engine/                  Media, subtitle, visual, thumbnail, resource
  frontend/
    src/                   React/TypeScript dan studio responsif
    dist/                  Build yang disajikan backend
    package.json
    package-lock.json
    vite.config.ts
  tools/                   Setup thumbnail, download font, galeri
  tests/                   Pipeline, regresi versi, UI, benchmark
  docs/                    Aset dokumentasi
  motion-templates/        Aset/template motion
  models/                  Model lokal
  music/                   Musik lokal
  projects/                Input, prepared video, review, cache
  output/                  Hasil export
  logs/                    Log harian
  secure_access/           Database autentikasi dan lock; sensitif
  patch_backups/           Backup patch yang mungkin tersedia
  .venv/                   Environment Python
  .env.aas                 Konfigurasi jaringan launcher
  studio.sqlite3           Metadata project
  storage_policy.json      Retention, pin, metadata cleanup
  visual_templates.json    Template visual
  requirements.txt
  setup.bat
  start.bat
  download-model.bat
  setup-smart-thumbnail.bat
  setup-sharing-face.bat
  CHANGELOG.md
  README.md
```

Folder runtime dibuat sesuai kebutuhan. `AAS_DATA_DIR` memindahkan sebagian data, bukan seluruh repository. File tambahan seperti `smart_templates.json`, `subtitle_studio_templates.json`, dan `caption_bank.json` dapat dibuat pada direktori data.

## 13. Update dan Rollback

Source aktif yang diaudit tidak menyediakan script installer patch atau rollback yang dapat dijalankan dari repository. Keberadaan `patch_backups/` dan catatan changelog tidak berarti updater otomatis tersedia.

Prosedur manual:

1. Selesaikan pekerjaan, unduh hasil penting, lalu hentikan server dengan Ctrl+C.
2. Backup folder aplikasi ke lokasi terpisah, termasuk direktori data/model eksternal. Salin SQLite setelah server berhenti; sertakan file pendamping `-wal`/`-shm` jika masih ada.
3. Pertahankan project, output, model, musik, font/template pengguna, database, storage policy, serta konfigurasi lokal. Lindungi backup `secure_access/` sebagai data sensitif.
4. Baca instruksi paket patch dan pastikan versi asal/tujuannya sesuai. Terapkan file aplikasi yang dinyatakan paket; jangan mengganti data pengguna dengan contoh atau database kosong.
5. Jika dependency berubah, pasang requirements pada environment yang sesuai. Jika frontend berubah, jalankan `npm ci` dan `npm run build` dari `frontend/`.
6. Jalankan launcher, login dengan passcode baru, lalu periksa History, model, preview, dan satu alur render yang relevan.

Untuk rollback, hentikan server lalu kembalikan source, build, dan dependency dari versi sebelumnya. Jika format data berubah, pulihkan database/data dari backup sebelum update; jangan mengasumsikan kode lama dapat membaca database baru. Pulihkan ke lokasi terpisah dahulu bila perlu menyelamatkan pekerjaan yang dibuat sesudah update.

## 14. Troubleshooting

| Gejala | Pemeriksaan dan tindakan |
| --- | --- |
| Python tidak dikenali | Pastikan Python 3.10–3.14 tersedia. Setup memakai .venv yang sudah tersedia; instalasi baru mencoba `py -3.12`, lalu `python` dan launcher versi lain. |
| `ModuleNotFoundError`/download model saat setup gagal | Jalankan ulang `.\setup.bat` setelah memperbaiki koneksi, ruang disk, atau kompatibilitas Python. Setup otomatis memasang dependency yang belum sesuai. |
| Wheel package tidak tersedia | Periksa kompatibilitas interpreter/platform pada pesan pip. Buat environment terpisah memakai versi Python lain dalam rentang yang diterima; hentikan server sebelum mengganti environment. |
| npm/build gagal (developer) | Periksa Node.js/npm; jalankan `npm ci` dan `npm run build` dari `frontend/`. Download membutuhkan internet. |
| Frontend belum dibangun | Pastikan build menghasilkan `frontend/dist/index.html`. |
| FFmpeg/ffprobe/filter subtitle hilang | Periksa PATH, `ass`/libass, dan `libx264`. Buka terminal baru setelah instalasi. |
| Model Whisper belum tersedia | Download model saat online dan cocokkan `AAS_MODELS_DIR`. Periksa tiga file wajib serta subfolder `ct2-int8` Small-ID. |
| Thumbnail/OCR belum siap | Jalankan setup opsional; periksa ONNX Runtime, U2-Net, Tesseract dan data `eng`/`ind`. |
| Port/alamat gagal dibuka | Hentikan instance lama, pilih `--port`, atau ikuti prompt. Port tidak berubah diam-diam; IP LAN harus masih terpasang pada server. |
| Studio dianggap sedang berjalan | Hentikan instance lain dengan Ctrl+C. File `run.lock` yang ada sendiri tidak berarti lock OS aktif; jangan menghapusnya saat server lain berjalan. |
| Login ditolak setelah restart | Gunakan passcode baru di terminal; passcode dan sesi lama sudah dicabut. |
| Terlalu banyak percobaan login | Tunggu jendela pembatasan 15 menit. Restart tidak menghapus catatan kegagalan. |
| Startup gagal saat output diarahkan ke file | Jalankan terminal lokal interaktif tanpa redirect agar passcode tidak masuk log. |
| Perangkat lain tidak bisa mengakses | Untuk LAN pilih `lan`/`all`, periksa adapter, jaringan yang sama, dan firewall privat. Untuk `private`, pastikan Tailscale aktif; tidak ada fallback LAN otomatis. |
| HTTP 403/origin ditolak | Gunakan alamat/port dari launcher; hindari hostname atau proxy tambahan. Origin Vite tidak setara dengan akses backend. |
| RAM tidak cukup | Tutup aplikasi lain, gunakan Eco, pilih model lebih kecil yang tersedia, atau video lebih pendek. Memory Guard memakai RAM tersedia. |
| Transkripsi gagal/kurang tepat | Periksa audio narasi, model, RAM, dan decoding FFmpeg. Koreksi review, tambahkan vocabulary, impor SRT, atau transkripsi ulang. |
| Rendering gagal | Periksa ruang disk, review/approval, FFmpeg, dan log. Coba `--encoder cpu` jika terkait QSV, lalu retry/re-render. |
| HTTP 507/storage limit | Tinjau kandidat Storage Management, hapus project yang tidak diperlukan, atau sesuaikan limit/ruang disk. |
| Preview buram | Eco/Balanced memakai proxy 480/540 piksel; final tetap 1080 × 1920. |
| Konflik revisi | Muat ulang project dan tinjau perubahan terbaru; hindari edit bersamaan dari beberapa perangkat. |

Log harian berada di `<AAS_DATA_DIR>/logs/`; FFmpeg menulis `ffmpeg.log` pada direktori kerja tahap terkait. Periksa secara lokal dan hapus informasi sensitif sebelum membagikan log. Pengujian tersedia pada `tests/`; hasil uji lama tidak menggantikan verifikasi pada perangkat sendiri.


## Git-based Update System (v0.6.1)

See [GIT_UPDATE.md](GIT_UPDATE.md) for update and rollback.
