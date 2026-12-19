# Motion templates — MVP
Motion graphics ditangani oleh engine/creative.py dan FFmpeg/libass, dengan style
Cinematic Editorial, Dynamic UGC, dan Minimalist. Output menyimpan motion.ass dan
creative_direction.json untuk setiap render. Tidak ada file font atau aset berbayar.

Remotion direncanakan untuk phase berikutnya, bukan dependency runtime pada MVP.
Kontrak scene JSON tersedia dalam creative_direction.json: role, label, start, end,
text, keywords, zoom, source. Scene yang bersumber dari editorial diberi source
"editorial", bukan diklaim sebagai kutipan narasi.
