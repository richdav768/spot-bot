"""
PENGATURAN SPOT SWING BOT
Semua angka aturan ada di file ini. Bagian [ACC] adalah aturan yang sudah disepakati,
bagian [TEKNIS] adalah detail pelengkap supaya aturan itu bisa dihitung oleh program.
"""
import os

FOLDER = os.path.dirname(os.path.abspath(__file__))
FOLDER_DATA = os.environ.get("FOLDER_DATA") or os.path.join(FOLDER, "data")


def _muat_config_env():
    """Baca config.env (format KUNCI=nilai). Nilai yang sudah ada di environment tidak ditimpa."""
    path = os.path.join(FOLDER, "config.env")
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8-sig") as f:
        for baris in f:
            baris = baris.strip()
            if not baris or baris.startswith("#") or "=" not in baris:
                continue
            k, v = baris.split("=", 1)
            v = v.strip().strip('"').strip("'")
            if v:
                os.environ.setdefault(k.strip(), v)


_muat_config_env()


def _env(nama, bawaan=""):
    return (os.environ.get(nama) or "").strip() or bawaan


# ------------------------------------------------------------------ rahasia & pilihan pengguna
TELEGRAM_BOT_TOKEN = _env("TELEGRAM_BOT_TOKEN")
TELEGRAM_CHAT_ID = _env("TELEGRAM_CHAT_ID")
COINGECKO_API_KEY = _env("COINGECKO_API_KEY")          # gratis, disarankan
COINMARKETCAL_API_KEY = _env("COINMARKETCAL_API_KEY")  # opsional, kalender event koin
MODE = _env("MODE", "paper").lower()                   # "paper" atau "live" (hanya mengubah label pesan)
MODAL_USDT = float(_env("MODAL_USDT", "0") or 0)       # opsional: pesan ikut menampilkan nominal
# Opsional: hanya kirim koin yang ada di exchange-mu, contoh: SOL,ETH,LINK
KOIN_TERSEDIA = {x.strip().upper() for x in _env("KOIN_TERSEDIA").split(",") if x.strip()}

# ------------------------------------------------------------------ [ACC] pemantauan
INTERVAL_MENIT = 15

# ------------------------------------------------------------------ [ACC] semesta koin
RANK_MAKS = 150             # sinyal hanya dari top 150
RANK_JALUR_KHUSUS = 100     # peringkat 101-150: maksimal AA, kecuali lolos jalur Small Cap
RANK_WATCHLIST = 250        # 151-250 hanya masuk watchlist, tanpa sinyal beli

# ------------------------------------------------------------------ [ACC] syarat wajib semua grade
BTC_EMA_GERBANG = 50        # BTC harus DITUTUP di atas EMA50 harian...
BTC_JARAK_EMA50_MIN = 0.03  # ...minimal 3% di atasnya
VOLUME_BREAKOUT_MIN = 1.5   # minimal 1,5x rata-rata 20 candle
VOLUME_BREAKOUT_CANDLE = 20
VOLUME_HARIAN_MIN = 20_000_000
UMUR_LISTING_HARI = 180     # 6 bulan
UNLOCK_MAKS_PERSEN = 2.0    # dari suplai beredar
UNLOCK_JENDELA_HARI = 30
SL_MAKS_PERSEN = 12.0       # dihitung dari SL akhir (yang sudah diturunkan)
SL_TURUN_ATR = 0.5          # SL ditaruh 0,5 ATR harian di bawah support, supaya tidak kena liquidity sweep

# ------------------------------------------------------------------ [ACC] bobot skor (total 100)
BOBOT = {"teknikal": 30, "kekuatan_btc": 25, "kondisi_btc": 20, "sektor": 15, "fundamental": 10}

# ------------------------------------------------------------------ [ACC] syarat tambahan tiap grade
GRADE = {
    "A":   {"skor": 70, "rr": 2.0, "risiko": 0.50},
    "AA":  {"skor": 80, "rr": 2.5, "risiko": 0.75},
    "AAA": {"skor": 90, "rr": 3.0, "risiko": 1.00},
}
URUTAN_GRADE = ["A", "AA", "AAA"]
PERSENTIL_TERKUAT = 80      # "20% terkuat"
SEKTOR_TERATAS = 3          # "3 sektor terkuat"

# ------------------------------------------------------------------ [ACC] jalur khusus AAA Small Cap
SMALLCAP_BEREDAR_MIN = 0.60       # minimal 60% token sudah beredar
SMALLCAP_VOLUME_HARI = 30         # volume >= $20 juta di SETIAP hari selama 30 hari
SMALLCAP_RISIKO = 0.50
SMALLCAP_POSISI_MAKS = 1
SMALLCAP_TOP10_HOLDER_MAKS = 50.0  # [TEKNIS] batas "tidak menumpuk": 10 wallet terbesar <= 50%

# ------------------------------------------------------------------ [ACC] batas posisi: 3-4 posisi, 1-2 per sektor
# [TEKNIS] angka atas dipakai saat BTC kuat (di atas EMA200), angka bawah saat BTC belum kuat
POSISI_MAKS = {"kuat": 4, "biasa": 3}
PER_SEKTOR_MAKS = {"kuat": 2, "biasa": 1}

# ------------------------------------------------------------------ [ACC] aturan keluar
TP1_PORSI = 0.0             # tidak jual setengah: semua dijual di TP2, TP1 hanya titik cek
TP1_LETAK = 0.5             # [TEKNIS] TP1 di tengah jalan menuju TP2
SL_KE_ENTRY_SETELAH_TP1 = _env("BEP_OTOMATIS", "tidak").lower() in ("ya", "yes", "true", "1")
HARI_CEK_DIAM_1 = 14        # 2 minggu: jual kalau belum pernah naik 0,5R
HARI_CEK_DIAM_2 = 21        # 3 minggu: jual kalau TP1 belum tercapai
GERAK_MIN_R = 0.5
HARI_MAKS_TAHAN = 30        # maksimal 1 bulan

# ------------------------------------------------------------------ [ACC] berita = rem
BAHAYA_BERLAKU_HARI = 7     # [TEKNIS] berita bahaya memblokir koin selama 7 hari
FOMC_TAHAN_JAM_SEBELUM = 24 # [TEKNIS] sinyal baru ditahan 24 jam sebelum keputusan The Fed
FOMC_TAHAN_JAM_SESUDAH = 2
SUMBER_BERITA_MIN = 2       # [TEKNIS] minimal 2 sumber berita hidup, kalau tidak sinyal ditahan

# ------------------------------------------------------------------ [ACC] pembuktian
SINYAL_MIN_PER_GRADE = 30

# ------------------------------------------------------------------ [TEKNIS] definisi teknikal
EMA_CEPAT, EMA_TENGAH, EMA_LAMBAT = 20, 50, 200
ATR_PERIODE = 14
JENDELA_BASE = {"1d": (20, 30, 45, 60, 90, 120), "4h": (30, 45, 60, 90, 120, 180)}
JENDELA_TRENDLINE = {"1d": (30, 45, 60, 90), "4h": (45, 60, 90, 120)}
SENTUHAN_MIN = 2                 # resistance harus pernah diuji minimal 2x
TOLERANSI_SENTUHAN_ATR = 0.75
TINGGI_BASE_MIN_ATR = 1.5
KEDALAMAN_BASE_MAKS = {"1d": 0.50, "4h": 0.30}
JAUH_MAKS_ATR = 1.5              # close lebih dari 1,5 ATR di atas level = jangan dikejar, tunggu retest
SIAP_TAP_MIN = 3                 # peringatan "bersiap": level sudah diuji minimal 3x (triple tap)
SIAP_DEKAT_ATR = 0.75            # dan harga tinggal 0,75 ATR atau kurang di bawah level
RETEST_MAKS_CANDLE = 60          # 10 hari (candle 4 jam)
RETEST_DEKAT_ATR = 0.5
RETEST_GAGAL_ATR = {"1d": 1.5, "4h": 1.0}
SL_ATR = {"1d": 1.0, "4h": 1.5}
SL_MIN_ATR_HARIAN = 1.0          # SL tidak boleh lebih dekat dari 1 ATR harian (supaya tidak kena noise)
EKSTENSI_TARGET = 1.618          # target = tinggi base x 1,618
TARGET_DIBATASI_RESISTANCE = True
TARGET_MAKS_ATR_HARIAN = 6.0     # target harus realistis dicapai dalam 1 bulan
STABIL_MIN = -0.03               # "minimal stabil": tidak kalah lebih dari 3% dari BTC dalam 30 hari
SEKTOR_ANGGOTA_MIN = 3           # sektor baru dinilai kalau punya minimal 3 koin
BIAYA_PERSEN = 0.10              # biaya per transaksi, dipakai di backtest & jurnal
SELIP_PERSEN = 0.10

# ------------------------------------------------------------------ [TEKNIS] peringatan area
DEKAT_ATR = 0.25                 # "mendekati" TP/SL = tinggal 0,25 ATR harian (sekitar 2%)
AREA_BELI_BERLAKU_HARI = 5       # peringatan "kembali ke area beli" berlaku 5 hari setelah sinyal
AREA_MAKS = 30                   # jumlah maksimal area pilihan sendiri
AREA_BERLAKU_HARI = 60
SIAP_ULANG_HARI = 7              # koin & level yang sama tidak diperingatkan lagi selama 7 hari
SIAP_MAKS_PER_SCAN = 3
SIAP_MAKS_PER_HARI = 6

# ------------------------------------------------------------------ [TEKNIS] laporan
JAM_LAPORAN_WIB = 7
HARI_LAPORAN_MINGGUAN = 0        # 0 = Senin

# ------------------------------------------------------------------ [TEKNIS] backtest
BACKTEST_PORSI_BINANCE = 0.25    # volume spot Binance dianggap ±25% volume semua exchange
