# Panduan Spot Swing Bot

Bot ini mencari koin top 150 untuk dibeli di spot, memberi grade A, AA, atau AAA, lalu mengirim sinyal beserta alasannya ke Telegram. Bot **tidak pernah membeli atau menjual sendiri** dan tidak butuh API key exchange.

> ## ⚠️ Baca dulu: belum terbukti untung
> Aturan versi ini saya uji di harga Binance asli (171 sinyal):
>
> | Periode | Koin | Sinyal | Menang | Rata-rata | Modal |
> |---|---|---|---|---|---|
> | Mei 2021 – Jul 2022 (spot) | 126 | 30 | 40% | +0,21R | +4,1% |
> | Apr 2021 – Des 2023 (futures) | 17 | 48 | 25% | −0,20R | −3,9% |
> | Jul 2024 – Jun 2025 (futures) | ±320 | 43 | 28% | +0,01R | −0,8% |
> | Jul 2025 – Nov 2026 (futures) | ±320 | 50 | 40% | +0,16R | +5,2% |
>
> R = jumlah yang kamu risikokan per posisi. Rata-rata semuanya **+0,03R, praktis masih impas**.
> Aturan ini dipilih setelah puluhan percobaan di data yang sama, jadi hasil bagusnya bisa saja kebetulan.
> Grade AA (−0,05R) juga belum lebih baik dari A (+0,06R). Fundamental, unlock, dan berita tidak ikut diuji.
>
> **Pakai mode paper trade dulu. Jangan pakai uang asli.**

---

**Sudah pernah memasang versi sebelumnya?**
1. Timpa semua file **kecuali `config.env` dan folder `data`**. Folder `font` yang baru harus ikut.
2. Jalankan `pip install -r requirements.txt` lagi, karena gambar butuh library baru (Pillow).
3. Jalankan `python bot.py telegram-test`. Harus masuk satu pesan tes dan satu contoh gambar.

## Bagian 1. Siapkan di laptop (±15 menit)

1. **Install Python** dari python.org/downloads. Di layar pertama, **centang "Add Python to PATH"**.
2. **Ekstrak zip** ke Desktop. Buka folder `spot-bot`, klik kolom alamat di atas, ketik `cmd`, tekan Enter.
3. **Install library:**
   ```
   pip install -r requirements.txt
   ```
4. **Buat bot Telegram baru** (jangan pakai bot `smc-scanner`, supaya sinyalnya tidak tercampur):
   - Di Telegram, cari **@BotFather**, kirim `/newbot`, lalu ikuti petunjuknya.
   - Buka `config.env` dengan Notepad. Tempel token setelah `TELEGRAM_BOT_TOKEN=`, lalu simpan.
   - Buka bot barumu di Telegram, tekan **START**, kirim `halo`.
   - Jalankan `python bot.py telegram-test`. Salin angka Chat ID ke `TELEGRAM_CHAT_ID=`, lalu simpan.
   - Jalankan perintah yang sama sekali lagi. Pesan tes dan contoh gambar harus masuk.
5. **Ambil kunci CoinGecko gratis** (paket Demo) di coingecko.com/en/api. Tempel di `COINGECKO_API_KEY=`.
6. **Cek semua sumber data:**
   ```
   python bot.py cek
   ```
   Semua yang bertanda WAJIB harus **OK**. Kalau ada yang GAGAL, kirim hasilnya ke Claude.

## Bagian 2. Jalankan bot (pilih salah satu)

### Pilihan A: di laptop
Klik dua kali `jalankan_bot.bat`. Cek tepat tiap 15 menit, tapi laptop harus terus menyala dan terhubung internet.

### Pilihan B: di GitHub, tanpa laptop menyala
1. Di github.com, buat repository baru bernama `spot-bot`, pilih **Private**.
2. Klik **uploading an existing file**, lalu seret semua isi folder **kecuali `config.env` dan folder `data`**.
   Pastikan folder `font` ikut terunggah, karena dipakai untuk membuat gambar.
   Kalau folder `.github` tidak ikut: **Add file → Create new file**, beri nama `.github/workflows/spot-bot.yml`, lalu tempel isinya.
3. **Settings → Secrets and variables → Actions → New repository secret.** Buat tiga secret: `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `COINGECKO_API_KEY`.
4. Tab **Actions → Spot Swing Bot → Run workflow**. Pilih `cek` dulu, lalu `sekali`.
5. Setelah itu bot jalan sendiri.

**Dua hal tentang GitHub:**
- Jadwalnya kadang telat beberapa menit atau terlewat. Bot tetap memeriksa candle yang terlewat.
- Repository private punya jatah gratis $12 per bulan. Bot ini memakai mesin paling murah, perkiraan saya sekitar $6 per bulan. Kalau `smc-scanner` juga private dan jalan tiap 15 menit, jatahnya bisa habis berdua. Cek di **Settings → Billing**.

**Jangan jalankan A dan B bersamaan**, karena sinyalnya akan dobel dan perintah Telegram bisa tertukar.

## Bagian 3. Pesan yang akan kamu terima

| Pesan | Kapan |
|---|---|
| 🟢🔵🟣 Sinyal beli A / AA / AAA, **dengan gambar** | Setelah candle 4 jam atau harian ditutup. Dari hasil uji, sekitar 3 per bulan, dan bisa kosong lama saat BTC jelek |
| 👀 Bersiap breakout | Koin sudah triple tap dan strukturnya mulai naik, tapi **belum** breakout. Bukan sinyal beli |
| ℹ️ Sudah breakout, tapi tidak menjadi sinyal | Kelanjutan dari pesan "bersiap", lengkap dengan alasannya |
| 🔔 Kembali ke area beli | Harga sempat menjauh, lalu turun lagi ke area beli (berlaku 5 hari) |
| 🎯 Mendekati TP1 / TP2, ⚠️ mendekati SL | Harga tinggal sekitar 2% lagi |
| ⚠️ Pola turun, **dengan gambar** | Hanya untuk koin yang sedang kamu pegang. Dicek setiap candle 4 jam atau harian ditutup |
| 🎯 TP1 tercapai | Titik cek: kondisi BTC, kekuatan koin, dan berita |
| 🏁🛑 Posisi ditutup | Kena TP2, SL, atau batas waktu |
| 🚨 Berita bahaya | Dicek tiap 15 menit |
| 🔴🟢 Gerbang BTC | Saat BTC menembus batas EMA50 + 3% |
| ☀️ Laporan harian | Jam 07:00 WIB |
| 🗓 Laporan mingguan | Senin 07:00 WIB, ditambah hasil per grade |

### Isi satu sinyal

1. **Gambar chart.** Kotak hijau = TP, kotak merah = SL, lengkap dengan harga, persentase, dan risk/reward. Garis biru = resistance dan support, garis hitam = bentuk polanya, lingkaran merah = titik breakout.
2. **Teks di bawah gambar:** satu paragraf alasan (selalu menyebut kelemahannya) dan rencana beli. Kalau terlalu panjang untuk batas Telegram, paragrafnya pindah ke pesan kedua.
3. **Pesan kedua:** kapan sinyal batal. Ketuk **Data lengkap** untuk melihat rinciannya.

Kalau gambarnya gagal dibuat atau ditolak Telegram, teksnya tetap dikirim.

### Pola yang dikenali

| Arah | Pola | Dipakai untuk |
|---|---|---|
| Naik | Inverse Head and Shoulders, Double Bottom, Triple Bottom, Ascending Triangle, Falling Wedge, Channel, Pennant, Rectangle, Cup and Handle, Triple Tap | Sinyal beli |
| Turun | Head and Shoulders, Double Top, Triple Top, Descending Triangle | Peringatan untuk posisi aktif, **bukan** sinyal jual |

- Nama pola hanya muncul kalau bentuknya memang bisa digambar. Kalau tidak jelas, tertulis **Breakout Resistance** atau **Trendline Breakout**. Satu sinyal memakai satu nama, yaitu yang bentuknya paling jelas.
- Nama pola tidak menambah skor dan tidak mengubah sinyal.
- **Seberapa sering muncul?** Dari 171 sinyal uji: Breakout Resistance 59, Triple Tap 43, Ascending Triangle 32, Double Bottom 15, Rectangle 8, Inverse Head and Shoulders 7, Triple Bottom 7.
- **Falling Wedge, Channel, dan Pennant akan sangat jarang.** Di data uji hanya 5 yang lolos syarat grade, dan semuanya tertahan kuota posisi. Penyebabnya: resistance yang menurun berarti harganya sedang melemah, jadi sering gagal di syarat kekuatan terhadap BTC, SL maksimal 12%, dan untung:rugi minimal 2.
- **Peringatan pola turun belum terbukti menguntungkan.** Di data uji, peringatan muncul di 28 dari 171 posisi. Langsung keluar menghasilkan rata-rata −0,34R, sedangkan menahan sesuai rencana −0,30R. Jadi pakai sebagai tanda untuk mengecek ulang, bukan perintah menjual.

### Perintah yang bisa kamu kirim ke bot

| Kirim | Hasil |
|---|---|
| `/pantau SOL 120 125` | Diberi tahu saat SOL masuk area 120–125 |
| `/pantau SOL 120` | Diberi tahu saat SOL menyentuh 120 |
| `/daftar`, `/hapus SOL` | Lihat atau hapus area pantauan |
| `/posisi` | Lihat posisi aktif |
| `/bep SOL` | SL di **catatan bot** naik ke harga beli |
| `/tutup SOL` | Posisi di **catatan bot** ditutup di harga sekarang |

- Di laptop, bot menjawab dalam beberapa detik. Di GitHub, jawabannya bisa menunggu sampai 15 menit atau lebih.
- Peringatan harga juga bisa telat sampai 15 menit. **SL tetap wajib kamu pasang di exchange.**
- Bot hanya menuruti perintah dari Chat ID-mu.

**Hampir lolos** di laporan berisi koin yang bagus tapi gagal di satu syarat. Kalau alasannya *"jadwal unlock tidak bisa dipastikan"*, kamu bisa mengeceknya sendiri (misalnya di tokenomist.ai), lalu mengisi `verifikasi_manual.json` mengikuti contoh di dalamnya. Ganti `CONTOH` dengan simbol koinnya.

## Bagian 4. Aturan yang dipakai

Semua angka ada di `pengaturan.py`. Bagian **[ACC]** adalah aturan yang kamu setujui. Bagian **[TEKNIS]** adalah detail yang saya isi supaya aturannya bisa dihitung:

| Yang kamu setujui | Cara bot menghitungnya |
|---|---|
| Gerbang BTC | BTC ditutup minimal 3% di atas EMA50 harian |
| SL di bawah support, supaya tidak kena sweep | Support dikurangi 0,5x gerak harian rata-rata (ATR). Kalau jaraknya jadi lebih dari 12%, koin dilewati |
| Tidak jual setengah | Semua dijual di TP2. TP1 (tengah jalan) hanya titik cek dan SL tidak dipindah. Ingin BEP otomatis? Isi `BEP_OTOMATIS=ya` di `config.env` |
| Untung:rugi 2 / 2,5 / 3 | Untuk menentukan grade, dihitung dari support. Angka di pesan sudah memakai SL yang diturunkan, jadi lebih kecil |
| Risiko 0,5 / 0,75 / 1% modal | Porsi beli otomatis mengecil kalau SL-nya lebih jauh |
| Maksimal 3-4 posisi, 1-2 per sektor | BTC di atas EMA200: 4 posisi, 2 per sektor. Di bawahnya: 3 posisi, 1 per sektor |
| Banyak pola breakout | Lihat **Pola yang dikenali** di Bagian 3 |
| Pola turun | Candle ditutup di bawah support polanya. Support yang sama tidak diberitahukan dua kali, dan maksimal satu peringatan per koin dalam 24 jam |
| Bersiap breakout | Level diuji minimal 3x, harga tinggal 0,75 ATR di bawahnya, dan struktur 4 jam mulai naik |
| Target | Tinggi pola x 1,618, dibatasi resistance besar terdekat dan jarak yang wajar dalam 1 bulan |
| Jual kalau diam 2-3 minggu | Hari ke-14: belum pernah naik 0,5R. Hari ke-21: TP1 belum tercapai |
| Koin minimal stabil terhadap BTC | Tidak kalah lebih dari 3% dari BTC dalam 30 hari |
| Kepemilikan tidak menumpuk (Small Cap) | 10 wallet terbesar memegang maksimal 50% |
| Rapat The Fed | Sinyal baru ditahan 24 jam sebelum sampai 2 jam sesudahnya |
| Berita bahaya | Memblokir koin selama 7 hari |
| Data tidak tersedia | Dianggap **tidak lolos** |

**Yang perlu kamu tahu:**
- Harga dan daftar koin diambil dari **Binance**. Kalau kamu beli di exchange lain, isi `KOIN_TERSEDIA` dengan koin yang ada di sana.
- Pembaca berita memakai kata kunci, bukan AI. Berita bisa salah tangkap atau terlewat, jadi baca juga judulnya.
- Di minggu pertama, bot hanya mengenal berita sejak ia dinyalakan.
- Berita, unlock, dan "pemicu" Small Cap tetap perlu kamu cek sebelum percaya.

## Bagian 5. Perintah lain

| Perintah | Fungsi |
|---|---|
| `python bot.py laporan` | Kirim laporan sekarang |
| `python bot.py backtest --hari 730` | Uji ulang aturan di data 2 tahun terakhir (15-30 menit pertama kali) |
| `python tes.py` | Pastikan semua aturan masih benar setelah kamu mengubah sesuatu |

Catatan semua posisi yang sudah ditutup ada di `data/jurnal.csv` (di GitHub: branch `data`).

## Kalau ada masalah

| Masalah | Solusi |
|---|---|
| `pip` tidak dikenali | Pakai `python -m pip install -r requirements.txt` |
| Library belum terpasang | Jalankan `pip install -r requirements.txt` |
| Sinyal masuk tanpa gambar | Pastikan folder `font` ada, lalu jalankan `python bot.py cek` |
| Binance GAGAL | Ganti jaringan (misalnya hotspot HP), atau pakai GitHub |
| CoinGecko GAGAL (HTTP 429) | Kunci belum diisi, atau tunggu 1-2 menit |
| Tidak ada sinyal berhari-hari | Lihat laporan harian. Kalau gerbang BTC tertutup, itu memang aturannya |
| Pesan "Bot belum bisa menganalisis" | Jalankan `python bot.py cek`, lalu kirim hasilnya ke Claude |

*Alat bantu analisis, bukan nasihat keuangan. Saya bukan penasihat keuangan berlisensi.*
