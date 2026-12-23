"""Tes otomatis: setiap aturan yang sudah disepakati dicek satu per satu. Jalankan: python tes.py"""
import copy
import os
import sys
import tempfile
import unittest
import numpy as np
import analisa as A
import berita as N
import bot
import data as D
import gambar as I
import grade as G
import pengaturan as P
import perintah as Q
import pesan as M
import pola as L
import posisi as X

H = 86_400_000


def ideal():
    return {"br": {"tf": "1d", "volume_x": 3.2, "sentuhan": 4, "panjang": 60, "posisi_close": 0.9, "jauh_atr": 0.4,
                   "level": 100, "atr": 4, "pola": "Rectangle"},
            "jenis": "retest", "rencana": {"rr": 3.2, "sl_persen": 8, "entry": 102, "sl": 94, "tp1": 115, "tp2": 128, "level": 100},
            "kv": {"persentil": 95, "di_atas_e20": True, "di_atas_e50": True, "rel7": .05, "rel30": .2, "puncak30": True,
                   "stabil": True, "menguat": True, "terkuat20": True, "korelasi": .6, "beta": 1.2},
            "btc": {"gerbang": True, "di_atas_200": True, "ema50_naik": True}, "dominance_turun": True,
            "sektor": {"nama": "AI", "peringkat": 1, "dari": 10, "rel30": .1, "rel7": .05, "tidak_melemah": True,
                       "kalahkan_btc": True, "teratas": True},
            "tren": {"di_atas_e50": True, "e50_di_atas_e200": True}, "volume24": 9e7, "umur_hari": 400, "rank": 40,
            "fund": {"skor": 8}, "unlock": {"persen": 0.3, "sumber": "x"}, "berita_bahaya": []}


def ubah(**k):
    c = copy.deepcopy(ideal())
    for a, v in k.items():
        bag = a.split("__")
        t = c
        for b in bag[:-1]:
            t = t[b]
        t[bag[-1]] = v
    return c


def posisi(**k):
    p = X.buat_posisi("SOL", "Solana", "Layer 1", {"grade": "A", "risiko": .5, "smallcap": False, "skor": 75},
                      {"entry": 100.0, "sl": 90.0, "tp1": 110.0, "tp2": 120.0, "rr": 2.5, "rr_nyata": 2.0, "level": 99.0,
                       "sl_struktur": 92.0, "atr": 4.0},
                      {"tf": "1d", "pola": "x"}, "breakout", 0)
    p.update(k)
    return p


def c4(hari, o, h, l, c):
    return [hari * H, o, h, l, c, 1]


class SyaratWajib(unittest.TestCase):
    def test_ideal_lolos(self):
        self.assertEqual(G.syarat_wajib(ideal()), [])

    def test_tiap_syarat(self):
        for nama, k in {"btc": dict(btc__gerbang=False), "volume breakout": dict(br__volume_x=1.49),
                        "volume harian": dict(volume24=19_999_999), "umur": dict(umur_hari=179),
                        "unlock": dict(unlock__persen=2.1), "unlock tak diketahui": dict(unlock__persen=None),
                        "berita": dict(berita_bahaya=[{"judul": "X hacked"}]), "SL": dict(rencana__sl_persen=12.1)}.items():
            with self.subTest(nama):
                self.assertEqual(len(G.syarat_wajib(ubah(**k))), 1)

    def test_batas_tepat_masih_lolos(self):
        self.assertEqual(G.syarat_wajib(ubah(br__volume_x=1.5, volume24=20_000_000, umur_hari=180, unlock__persen=2.0,
                                             rencana__sl_persen=12.0)), [])


class Grade(unittest.TestCase):
    def g(self, **k):
        return G.tentukan_grade(ubah(**k))

    def test_bobot_total_100(self):
        self.assertEqual(sum(P.BOBOT.values()), 100)
        maks = ubah(fund__skor=10)
        self.assertEqual(G.hitung_skor(maks)[0], 100)

    def test_aaa(self):
        x = self.g()
        self.assertEqual((x["grade"], x["risiko"], x["smallcap"]), ("AAA", 1.0, False))

    def test_skor_tinggi_tanpa_retest_hanya_A(self):
        x = self.g(jenis="breakout", fund__skor=10)
        self.assertGreaterEqual(x["skor"], 90)
        self.assertEqual(x["grade"], "A")

    def test_syarat_aaa_gagal_jadi_AA(self):
        for k in (dict(br__tf="4h"), dict(kv__terkuat20=False), dict(btc__di_atas_200=False), dict(sektor__teratas=False),
                  dict(rencana__rr=2.9)):
            with self.subTest(k):
                x = self.g(**k)
                self.assertEqual((x["grade"], x["risiko"]), ("AA", .75))

    def test_syarat_aa_gagal_jadi_A(self):
        for k in (dict(jenis="breakout"), dict(kv__menguat=False), dict(sektor__kalahkan_btc=False), dict(rencana__rr=2.4)):
            with self.subTest(k):
                x = self.g(**k)
                self.assertEqual((x["grade"], x["risiko"]), ("A", .5))

    def test_syarat_a_gagal_tidak_dikirim(self):
        for k in (dict(kv__stabil=False), dict(sektor__tidak_melemah=False), dict(rencana__rr=1.9), dict(sektor=None)):
            with self.subTest(k):
                self.assertIsNone(self.g(**k)["grade"])

    def test_batas_skor(self):
        asli = G.hitung_skor
        try:
            for skor, harap in ((69.9, None), (70, "A"), (79.9, "A"), (80, "AA"), (89.9, "AA"), (90, "AAA")):
                G.hitung_skor = lambda c, s=skor: (s, {})
                self.assertEqual(self.g()["grade"], harap, skor)
        finally:
            G.hitung_skor = asli


class SmallCap(unittest.TestCase):
    ok = [{"nama": str(i), "ok": True, "ket": ""} for i in range(5)]

    def test_lolos(self):
        x = G.tentukan_grade(ubah(rank=120, smallcap=self.ok))
        self.assertEqual((x["grade"], x["smallcap"], x["risiko"]), ("AAA", True, .5))

    def test_satu_syarat_gagal_maksimal_AA(self):
        for i in range(5):
            s = copy.deepcopy(self.ok)
            s[i]["ok"] = False
            self.assertEqual(G.tentukan_grade(ubah(rank=150, smallcap=s))["grade"], "AA")

    def test_rank_100_jalur_biasa(self):
        self.assertFalse(G.tentukan_grade(ubah(rank=100))["smallcap"])

    def test_maksimal_satu(self):
        a = [posisi(koin="AAA1", smallcap=True, sektor="AI", grade="AAA")]
        self.assertFalse(X.boleh_masuk(a, "SOL", "AAA", "L1", True, True)[0])
        self.assertTrue(X.boleh_masuk(a, "SOL", "AAA", "L1", False, True)[0])


class Kuota(unittest.TestCase):
    def test_jumlah_posisi(self):
        a = [posisi(koin=str(i), sektor=str(i)) for i in range(3)]
        self.assertTrue(X.boleh_masuk(a, "Z", "A", "z", False, True)[0])       # BTC kuat: maksimal 4
        self.assertFalse(X.boleh_masuk(a, "Z", "A", "z", False, False)[0])     # BTC biasa: maksimal 3
        a.append(posisi(koin="9", sektor="9"))
        self.assertFalse(X.boleh_masuk(a, "Z", "AAA", "z", False, True)[0])

    def test_per_sektor(self):
        a = [posisi(koin="1", sektor="AI")]
        self.assertTrue(X.boleh_masuk(a, "Z", "A", "AI", False, True)[0])
        self.assertFalse(X.boleh_masuk(a, "Z", "A", "AI", False, False)[0])
        a.append(posisi(koin="2", sektor="AI"))
        self.assertFalse(X.boleh_masuk(a, "Z", "A", "AI", False, True)[0])

    def test_naik_grade(self):
        a = [posisi()]
        self.assertFalse(X.boleh_masuk(a, "SOL", "A", "Layer 1", False, True)[0])
        ok, _, lama = X.boleh_masuk(a, "SOL", "AA", "Layer 1", False, True)
        self.assertTrue(ok)
        p = X.buat_posisi("SOL", "Solana", "Layer 1", {"grade": "AA", "risiko": .75, "smallcap": False, "skor": 85},
                          {"entry": 100, "sl": 90, "tp1": 112, "tp2": 125, "rr": 2.5, "rr_nyata": 2.5, "level": 99, "sl_struktur": 92, "atr": 4}, {"tf": "1d", "pola": "x"},
                          "retest", 5, lama)
        self.assertEqual((p["risiko"], p["risiko_total"], p["naik_dari"]), (.25, .75, "A"))


class AturanKeluar(unittest.TestCase):
    def test_stop_loss(self):
        p = posisi()
        self.assertEqual(X.proses(p, [c4(0, 100, 101, 89, 95)], H), ["tutup"])
        self.assertAlmostEqual(p["hasil_r"], -1.019, 3)

    def test_tahan_penuh_sampai_tp2(self):
        p = posisi()
        self.assertEqual(X.proses(p, [c4(0, 100, 111, 99, 110)], H), ["tp1"])
        self.assertEqual((p["sisa"], p["sl"]), (1.0, 90.0))            # TP1: tidak ada yang dijual, SL tidak pindah
        self.assertEqual(X.proses(p, [c4(1, 110, 121, 95, 119)], H), ["tutup"])
        self.assertAlmostEqual(p["hasil_r"], 2.0 - .022, 3)

    def test_bep_otomatis_kalau_dinyalakan(self):
        lama, P.SL_KE_ENTRY_SETELAH_TP1 = P.SL_KE_ENTRY_SETELAH_TP1, True
        try:
            p = posisi()
            X.proses(p, [c4(0, 100, 111, 99, 110)], H)
            self.assertEqual((p["sisa"], p["sl"]), (1.0, 100.0))
        finally:
            P.SL_KE_ENTRY_SETELAH_TP1 = lama

    def test_sl_dan_tp_satu_candle_dihitung_sl(self):
        p = posisi()
        X.proses(p, [c4(0, 100, 125, 89, 120)], H)
        self.assertEqual(p["alasan"], "Stop loss")

    def test_diam_2_minggu(self):
        p = posisi()
        X.proses(p, [c4(i, 101, 104, 98, 101) for i in range(40)], H)
        self.assertEqual((p["alasan"], p["waktu_keluar"] // H), ("Tidak bergerak dalam 2 minggu", 14))

    def test_diam_3_minggu(self):
        p = posisi()
        X.proses(p, [c4(i, 101, 106, 98, 101) for i in range(40)], H)
        self.assertEqual((p["alasan"], p["waktu_keluar"] // H), ("Tidak bergerak dalam 3 minggu", 21))

    def test_maksimal_1_bulan(self):
        p = posisi()
        X.proses(p, [c4(0, 100, 111, 101, 110)] + [c4(i, 110, 115, 105, 112) for i in range(1, 40)], H)
        self.assertEqual((p["alasan"], p["waktu_keluar"] // H), ("Batas tahan 1 bulan", 30))

    def test_diproses_ulang_tidak_dobel(self):
        c = [c4(0, 100, 111, 99, 110), c4(1, 110, 112, 105, 111)]
        p = posisi()
        X.proses(p, c, H)
        self.assertEqual(X.proses(p, c, H), [])
        self.assertEqual((p["sisa"], p["tp1_kena"]), (1.0, True))


class Teknikal(unittest.TestCase):
    def deret(self, vol=300, tutup=106):
        rng = np.random.default_rng(3)
        n = 80
        c = 95 + 4 * np.sin(np.arange(n) / 2.5) + rng.normal(0, .3, n)
        d = np.c_[np.arange(n) * H, c, c + 1, c - 1, c, np.full(n, 100.0)].astype(float)
        return np.vstack([d, [n * H, 99, tutup + .5, 98.5, tutup, vol]])

    def test_breakout_sah(self):
        x = A.temukan_breakout(self.deret(), "1d")
        self.assertEqual([b["i"] for b in x][-1:], [80])

    def test_volume_kurang_ditolak(self):
        self.assertNotIn(80, [b["i"] for b in A.temukan_breakout(self.deret(vol=149), "1d")])

    def test_belum_ditutup_di_atas_level(self):
        self.assertNotIn(80, [b["i"] for b in A.temukan_breakout(self.deret(tutup=99), "1d")])

    def test_tidak_melihat_ke_depan(self):
        d = self.deret()
        lanjut = np.vstack([d, [[(81 + i) * H, 106, 140, 60, 130, 900] for i in range(10)]])
        a = [b for b in A.temukan_breakout(d, "1d")]
        b = [b for b in A.temukan_breakout(lanjut, "1d") if b["i"] <= 80]
        self.assertEqual(a, b)

    def retest(self, baris):
        br = {"waktu_tutup": 20 * A.MS["4h"], "level": 100.0, "close": 104.0, "tf": "1d"}
        d = [[i * A.MS["4h"], 99, 100, 98, 99, 1] for i in range(20)] + \
            [[(20 + i) * A.MS["4h"], *b, 1] for i, b in enumerate(baris)]
        d = np.array(d, float)
        return A.cek_retest(d, A.atr(d), br)[0]

    def test_retest(self):
        self.assertEqual(self.retest([(104, 105, 102, 103), (103, 103, 100.5, 101), (101, 103, 100.4, 102.8)]), "bertahan")
        self.assertEqual(self.retest([(104, 105, 102, 103), (103, 103, 95, 95.5)]), "gagal")
        self.assertEqual(self.retest([(104, 108, 103, 107), (107, 110, 106, 109)]), "menunggu")

    def test_entry_maks_menjaga_rr_dan_sl(self):
        m = A.entry_maks(92, 90, 130, 2.5)
        self.assertGreaterEqual((130 - m) / (m - 92), 2.5 - 1e-9)
        self.assertLessEqual((m - 90) / m, .12 + 1e-9)

    def test_sl_diturunkan_setengah_atr(self):
        d1 = np.array([[i * H, 100, 104, 96, 100, 1] for i in range(80)], float)
        br = {"level": 98.0, "atr": 4.0, "tf": "1d", "tinggi": 20.0}
        r = A.buat_rencana(102.0, br, "breakout", None, 1.0, 4.0, d1)
        self.assertAlmostEqual(r["sl_struktur"], 94.0)
        self.assertAlmostEqual(r["sl"], 92.0)
        self.assertAlmostEqual(r["sl_persen"], 100 * 10 / 102)
        self.assertGreater(r["rr"], r["rr_nyata"])

    def test_gerbang_btc_3_persen(self):
        for harga, harap in ((102.9, False), (103.1, True)):
            s = {"t": np.arange(12), "c": np.full(12, harga), "e50": np.full(12, 100.0), "e200": np.full(12, 90.0)}
            self.assertEqual(A.kondisi_btc(s, 11)["gerbang"], harap)


def garis(titik, lebar=.6):
    """Candle dari titik-titik (indeks, harga) yang dihubungkan garis lurus."""
    x = np.arange(titik[-1][0] + 1)
    c = np.interp(x, [a for a, _ in titik], [b for _, b in titik])
    return np.c_[x * H, c, c + lebar / 2, c - lebar / 2, c, np.full(len(x), 100.0)].astype(float)


NAIK = {
    "Inverse Head and Shoulders": [(0, 90), (6, 99), (14, 91), (22, 99), (32, 85), (42, 99), (50, 91.2), (58, 99), (59, 98)],
    "Triple Bottom": [(0, 92), (6, 99), (15, 88), (24, 99), (33, 88.3), (42, 99), (51, 88.1), (58, 98)],
    "Double Bottom": [(0, 95), (10, 86), (26, 99), (42, 86.4), (56, 98)],
    "Ascending Triangle": [(0, 97), (6, 99), (16, 86), (26, 99), (36, 90), (46, 99), (53, 94), (58, 98)],
}
TURUN = {"Inverse Head and Shoulders": "Head and Shoulders", "Triple Bottom": "Triple Top", "Double Bottom": "Double Top",
         "Ascending Triangle": "Descending Triangle"}


def balik(d):
    x = d.copy()
    x[:, 1], x[:, 2], x[:, 3], x[:, 4] = 190 - d[:, 1], 190 - d[:, 3], 190 - d[:, 2], 190 - d[:, 4]
    return x


class Pola(unittest.TestCase):
    def pola(self, titik):
        d = garis(titik)
        n = len(d)
        d = np.vstack([d, [n * H, 99, 103, 98.5, 102.5, 400]])
        br = {"i": n, "tf": "1d", "panjang": n, "level": float(d[:n, 2].max()), "rendah": float(d[:n, 3].min()), "atr": 1.0}
        return L.lengkapi(br, d), d

    def test_pola_naik_dan_garisnya(self):
        for nama, titik in NAIK.items():
            with self.subTest(nama):
                br, d = self.pola(titik)
                self.assertEqual(br["pola"], nama)
                self.assertGreaterEqual(len(br["titik"]), 3)
                for t, y, j in br["titik"]:                            # setiap titik benar-benar ada di chart
                    c = d[int(t // H)]
                    self.assertAlmostEqual(y, c[2] if j == "H" else c[3])

    def test_bentuk_tidak_jelas_tidak_diberi_nama_pola(self):
        self.assertEqual(self.pola([(0, 85), (30, 95), (50, 97), (58, 98)])[0]["pola"], L.TANPA_POLA)

    def test_pola_turun(self):
        for nama, titik in NAIK.items():
            with self.subTest(TURUN[nama]):
                d = garis([(0, 99), (9, 96)] + [(10 + a, b) for a, b in titik])
                d = balik(np.vstack([d, [len(d) * H, 97, 97.5, 104, 104, 400]]))
                d[-1, 2:4] = d[-1, 1:5].max(), d[-1, 1:5].min()
                x = L.pola_turun(d, "1d")
                self.assertTrue(x, nama)
                self.assertLess(x["close"], x["level"])
                self.assertIn(x["pola"], TURUN.values())
                self.assertIsNone(L.pola_turun(d[:-1], "1d"))          # sebelum support ditembus: belum ada peringatan

    def test_cup_and_handle(self):
        t = np.linspace(-1, 1, 46)
        d = garis([(i, 90 + 10 * v * v) for i, v in enumerate(t)] + [(50, 96), (54, 98)])
        self.assertTrue(L._cangkir(d, d[:, 2].max(), d[:, 3].min()))
        miring = garis([(0, 100), (6, 90), (45, 100), (50, 96), (54, 98)])   # dasarnya di pinggir, bukan cangkir
        self.assertFalse(L._cangkir(miring, miring[:, 2].max(), miring[:, 3].min()))

    def test_nama_pola_tidak_mengubah_skor(self):
        a = G.tentukan_grade(ubah(br__pola="Double Bottom"))
        b = G.tentukan_grade(ubah(br__pola=L.TANPA_POLA))
        self.assertEqual((a["skor"], a["grade"]), (b["skor"], b["grade"]))

    def test_tap_harus_terpisah(self):
        d = garis([(0, 95), (10, 100), (13, 99.8), (16, 100), (19, 99.8), (22, 100), (30, 95)])
        self.assertEqual(A.hitung_tap(d, d[:, 2].max(), 1.0), 1)

    def test_trendline_turun(self):
        d = garis([(0, 112), (30, 118), (38, 106), (48, 112), (56, 101), (66, 106), (74, 96), (79, 98)])
        d = np.vstack([d, [80 * H, 98, 104, 97.5, 103.5, 400]])
        x = [b for b in A.temukan_breakout(d, "1d") if b["i"] == 80]
        self.assertTrue(x and x[0]["miring"])
        L.lengkapi(x[0], d)
        self.assertIn(x[0]["pola"], ("Trendline Breakout", "Falling Wedge", "Channel"))
        self.assertGreater(x[0]["atas"][0][1], x[0]["atas"][1][1])     # garis resistance memang turun

    def test_bersiap(self):
        d = garis([(0, 95), (30, 95), (38, 100), (44, 94), (54, 100), (61, 94.5), (71, 100), (76, 96), (80, 99.7)])
        s = A.siap_breakout(d, "1d", d)
        self.assertTrue(s and s["tap"] >= 3 and s["level"] > d[-1, 4])
        bot.beri_pola(s, d)
        x = {"koin": "SOL", "nama": "Solana", "rank": 5, "sektor": "Layer 1", "harga": 99.7, "siap": s}
        self.assertRegex(M.siap([x]), r"sudah diuji <b>[3-9]x</b>")
        jauh = d.copy()
        jauh[-1, 1:5] -= 6
        self.assertIsNone(A.siap_breakout(jauh, "1d", jauh))


class Perintah(unittest.TestCase):
    def setUp(self):
        self.asli = D.candle, D.harga, M.ambil_pesan, P.TELEGRAM_CHAT_ID
        P.TELEGRAM_CHAT_ID = "9"
        self.harga = 130.0
        self.c15 = []

        def harga(simbol):
            if simbol not in ("SOLUSDT", "RENDERUSDT"):
                raise D.GagalAmbil("ticker/price: HTTP 400")
            return self.harga
        D.harga = harga
        D.candle = lambda simbol, iv, limit=1000, mulai=None, akhir=None: np.array(
            [x for x in self.c15 if x[0] >= mulai], float).reshape(-1, 6)
        self.st = {"area": [], "tg_offset": 0, "posisi": [], "berita": []}
        self.keluar, self.jurnal = [], []

    def tearDown(self):
        D.candle, D.harga, M.ambil_pesan, P.TELEGRAM_CHAT_ID = self.asli

    def kirim(self, teks, chat="9", now=0):
        n = self.st["tg_offset"]
        M.ambil_pesan = lambda offset, tunggu=0: [(n, chat, now, teks)]
        self.keluar.clear()
        Q.jalankan(self.st, now, lambda st, t: self.keluar.append(t), self.jurnal.append)
        return self.keluar[0] if self.keluar else None

    def test_baca_angka(self):
        for t, h in (("120", 120), ("0,45", .45), ("0.45", .45), ("1.250,5", 1250.5), ("1,250.5", 1250.5), ("$99", 99)):
            self.assertAlmostEqual(Q.angka(t), h)
        for t in ("abc", "-5", "0", "1.2.3", ""):
            self.assertRaises(ValueError, Q.angka, t)

    def test_pantau(self):
        for t in ("/pantau SOL 120 125", "/pantau sol 125 120", "/pantau SOL 120-125", "/pantau SOLUSDT 120 - 125"):
            self.st["area"] = []
            self.assertIn("Dipantau", self.kirim(t), t)
            self.assertEqual((self.st["area"][0]["bawah"], self.st["area"][0]["atas"]), (120, 125), t)

    def test_pantau_salah(self):
        self.assertIn("tidak ada di Binance", self.kirim("/pantau NGAWUR 1 2"))
        self.assertIn("Contoh", self.kirim("/pantau SOL"))
        self.assertIn("Contoh", self.kirim("/pantau SOL abc"))
        self.assertEqual(self.st["area"], [])

    def test_orang_lain_diabaikan(self):
        self.assertIsNone(self.kirim("/pantau SOL 120 125", chat="666"))
        self.assertEqual(self.st["area"], [])

    def test_peringatan_area_sekali_lalu_aktif_lagi(self):
        self.kirim("/pantau SOL 120 125")
        m = A.MS["15m"]
        jalur = [130, 128, 124, 123, 127, 128, 129, 130, 131, 124]
        self.c15 = [[i * m, x, x + .5, x - .5, x, 1] for i, x in enumerate(jalur)]
        self.keluar.clear()
        for i in range(1, len(jalur) + 1):
            penuh, self.c15 = self.c15, self.c15[:i]
            Q.pantau_area(self.st, i * m, lambda st, t: self.keluar.append(t))
            self.c15 = penuh
        self.assertEqual(len(self.keluar), 2)
        self.assertIn("turun dari atas", self.keluar[0])

    def test_hapus_daftar(self):
        self.kirim("/pantau SOL 120 125")
        self.assertIn("SOL", self.kirim("/daftar"))
        self.assertIn("1 area", self.kirim("/hapus SOL"))
        self.assertIn("Belum ada", self.kirim("/daftar"))

    def test_bep_dan_tutup(self):
        self.st["posisi"] = [posisi(simbol="SOLUSDT")]
        self.harga = 95.0
        self.assertIn("tidak dinaikkan", self.kirim("/bep SOL"))
        self.assertEqual(self.st["posisi"][0]["sl"], 90)
        self.harga = 112.0
        self.kirim("/bep SOL")
        self.assertEqual(self.st["posisi"][0]["sl"], 100)
        self.assertIn("Ditutup sendiri", self.kirim("/tutup SOL"))
        self.assertEqual((len(self.st["posisi"]), len(self.jurnal)), (0, 1))
        self.assertAlmostEqual(self.jurnal[0]["hasil_r"], 1.2 - .0212, 3)

    def test_peringatan_posisi(self):
        p = posisi(maks_beli=103.0, bawah=98.0)
        j = lambda *b: [x[0] for x in Q.tanda_posisi(p, [c4(i, *x) for i, x in enumerate(b)])]
        self.assertEqual(j((100, 105.5, 100, 105)), [])                # menjauh dari area beli
        self.assertEqual(j((105, 105, 101, 102)), ["beli"])            # kembali ke area beli
        self.assertEqual(j((102, 103, 101, 102)), [])                  # tidak diulang
        self.assertEqual(j((102, 109.2, 102, 108)), ["tp1"])
        self.assertEqual(j((108, 108, 90.8, 92)), ["sl"])
        self.assertEqual(j((92, 93, 90.5, 92)), [])
        self.assertEqual(j((92, 101, 92, 101), (101, 101, 90.9, 91)), ["sl"])   # aktif lagi setelah pulih


class Penjelasan(unittest.TestCase):
    def konteks(self, **k):
        c = ubah(**k)
        c["br"].update(pola="Ascending Triangle")
        c["fund"].update(alasan=["x"], beredar=.9, tren_fee=12.0, tren_tvl=None)
        c["btc"].update(jarak50=.08, batas=103.0, harga=108.0, ema50=100.0, ema200=90.0)
        return c

    def test_satu_paragraf_dengan_kelemahan(self):
        for k in (dict(), dict(jenis="breakout"), dict(btc__di_atas_200=False, kv__rel30=-.02), dict(sektor__rel7=-.04)):
            t = M.paragraf(posisi(koin="SOL"), self.konteks(**k))
            self.assertNotIn("\n", t)
            self.assertIn("Kelemahannya, ", t)
            self.assertIn("Polanya Ascending Triangle.", t)
            self.assertLess(len(t), 1000)

    def test_koin_tanpa_deskripsi(self):
        self.assertIn("adalah koin di sektor Layer 1", M.paragraf(posisi(koin="XYZ", nama="Xyz"), self.konteks()))

    def test_tanpa_pola_tidak_disebut(self):
        self.assertNotIn("Polanya", M.paragraf(posisi(), self.konteks(br__pola=L.TANPA_POLA) | {"br": {**ideal()["br"], "pola": L.TANPA_POLA}}))

    def test_pesan_sinyal_muat_di_bawah_gambar(self):
        p = posisi(maks_beli=103.0, bawah=98.0)
        for catatan, nama in (("x", "Solana"), ("x" * 300, "Nama Koin " * 60)):
            p["nama"] = nama
            g = {"skor": 75, "rincian": {k: 1 for k in P.BOBOT}, "catatan": ["Belum AA: " + catatan]}
            a, b = M.sinyal(p, {**self.konteks(), "agenda": []}, g)
            if nama == "Solana":
                self.assertLessEqual(M.panjang(a), 1024)
                self.assertIn("Kelemahannya", a)
            self.assertIn("Kelemahannya", a + b)
            self.assertLess(len(b), 3900)
            self.assertEqual(b.count("<blockquote"), b.count("</blockquote>"))
            for t in ("Stop loss", "TP1", "TP2", "Risk/reward", "Area beli"):
                self.assertIn(t, a)


class Gambar(unittest.TestCase):
    def setUp(self):
        self.folder, self.asli = tempfile.mkdtemp(), (M._api, P.TELEGRAM_BOT_TOKEN, P.TELEGRAM_CHAT_ID, P.FOLDER_DATA, M.time.sleep)
        P.TELEGRAM_BOT_TOKEN, P.TELEGRAM_CHAT_ID, P.FOLDER_DATA = "1:x", "9", self.folder
        M.time.sleep = lambda x: None
        self.kiriman, self.jawab = [], lambda metode, isi: (200, {})

        def api(metode, isi, tunggu=0, foto=None):
            kode, x = self.jawab(metode, isi)
            if kode == 200:
                self.kiriman.append((metode, isi.get("caption") or isi.get("text"), bool(foto)))
            return kode, x
        M._api = api
        self.st = {"antrean": [], "turun": {}, "posisi": []}

    def tearDown(self):
        M._api, P.TELEGRAM_BOT_TOKEN, P.TELEGRAM_CHAT_ID, P.FOLDER_DATA, M.time.sleep = self.asli

    def foto(self):
        I.contoh(os.path.join(self.folder, "gambar", "a.png"))
        return "a.png"

    def test_ukuran_gambar(self):
        with I.Image.open(I.contoh(os.path.join(self.folder, "x.png"))) as im:
            self.assertEqual((im.size, im.format), ((1200, 1200), "PNG"))

    def test_foto_lalu_lanjutan(self):
        bot.kabari(self.st, "satu", self.foto(), "dua")
        self.assertEqual([(m, t.strip()) for m, t, _ in self.kiriman], [("sendPhoto", "satu"), ("sendMessage", "dua")])
        self.assertEqual((self.st["antrean"], os.listdir(os.path.join(self.folder, "gambar"))), ([], []))

    def test_foto_ditolak_teks_tetap_terkirim(self):
        self.jawab = lambda m, isi: (400, {"description": "PHOTO_INVALID"}) if m == "sendPhoto" else (200, {})
        bot.kabari(self.st, "satu", self.foto(), "dua")
        self.assertEqual([t.strip() for _, t, _ in self.kiriman], ["satu", "dua"])

    def test_gambar_hilang_teks_tetap_terkirim(self):
        bot.kabari(self.st, "satu", "tidak-ada.png", "dua")
        self.assertEqual([t.strip() for _, t, _ in self.kiriman], ["satu", "dua"])

    def test_telegram_mati_lalu_pulih(self):
        self.jawab = lambda m, isi: (0, {"description": "ConnectionError"})
        bot.kabari(self.st, "satu", self.foto(), "dua")
        bot.bersihkan_gambar(self.st)
        self.assertEqual((len(self.st["antrean"]), self.kiriman, os.listdir(os.path.join(self.folder, "gambar"))), (2, [], ["a.png"]))
        self.jawab = lambda m, isi: (200, {})
        bot.kirim_antrean(self.st)
        self.assertEqual([(m, f) for m, _, f in self.kiriman], [("sendPhoto", True), ("sendMessage", False)])

    def test_caption_terlalu_panjang_dipisah(self):
        bot.kabari(self.st, "x" * 1500, self.foto())
        self.assertEqual([(m, t is None) for m, t, _ in self.kiriman], [("sendPhoto", True), ("sendMessage", False)])

    def test_gambar_gagal_dibuat_tidak_menahan_pesan(self):
        self.assertIsNone(bot.buat_gambar(I.sinyal, "x", posisi(), {}, None))

    def turun(self, jam, posisi_, d):
        asli = D.candle
        D.candle = lambda simbol, tf, limit=0, mulai=None: d if tf == "1d" else balik(garis([(0, 90), (60, 91)]))
        try:
            self.st["posisi"] = posisi_
            bot.cek_pola_turun(self.st, jam)
        finally:
            D.candle = asli

    def test_peringatan_pola_turun_hanya_untuk_posisi_dan_sekali(self):
        d = garis([(0, 99), (9, 96)] + [(10 + a, b) for a, b in NAIK["Double Bottom"]])
        d = balik(np.vstack([d, [len(d) * H, 97, 104, 97, 104, 400]]))
        akhir = int(d[-1, 0]) + H
        p = posisi(simbol="SOLUSDT", waktu=akhir - H, entry=92.0, sl=80.0)
        self.turun(akhir + 90_000, [], d)
        self.assertEqual(self.kiriman, [])                             # tidak punya posisi: diam
        self.turun(akhir + 30_000, [p], d)
        self.assertEqual(self.kiriman, [])                             # candle baru ditutup < 1 menit: tunggu
        self.turun(akhir + 90_000, [p], d)
        self.assertEqual([(m, f) for m, _, f in self.kiriman], [("sendPhoto", True)])
        self.assertIn("Double Top", self.kiriman[0][1])
        self.assertIn("bukan perintah jual", self.kiriman[0][1])
        self.assertEqual((p["sl"], p["sisa"]), (80.0, 1.0))            # posisinya tidak diubah
        self.turun(akhir + 990_000, [p], d)
        self.assertEqual(len(self.kiriman), 1)                         # tidak diulang


class Berita(unittest.TestCase):
    def test_bahaya(self):
        for j, s, n, harap in (
                ("Aave exploited for $30M in flash loan attack", "AAVE", "Aave", True),
                ("Binance Will Delist ANT, MULTI, VAI on 2026-02-20", "ANT", "Aragon", True),
                ("Solana-based DEX hacked for $5M", "SOL", "Solana", False),
                ("Lending protocol on Solana drained of $5M", "SOL", "Solana", False),
                ("Near miss for traders as exchange hacked", "NEAR", "NEAR Protocol", False),
                ("Gala exploited for $20M, team confirms breach", "GALA", "Gala", True),
                ("Flow blockchain halted after exploit", "FLOW", "Flow", True),
                ("Cash flow problems lead lender to bankruptcy", "FLOW", "Flow", False),
                ("Hackathon on Aptos draws 500 teams", "APT", "Aptos", False),
                ("Solana network outage halts blocks for 5 hours", "SOL", "Solana", True),
                ("Chainlink launches new upgrade", "LINK", "Chainlink", False)):
            b = [{"judul": j, "ts": 1000}]
            self.assertEqual(bool(N.bahaya_untuk(s, n, b, 2000)), harap, j)

    def test_kedaluwarsa_7_hari(self):
        b = [{"judul": "Aave exploited", "ts": 0}]
        self.assertTrue(N.bahaya_untuk("AAVE", "Aave", b, 7 * H))
        self.assertFalse(N.bahaya_untuk("AAVE", "Aave", b, 7 * H + 1))

    def test_fomc(self):
        k = [{"judul": "Federal Funds Rate", "ts": 100 * 3_600_000}, {"judul": "Core CPI m/m", "ts": 50 * 3_600_000}]
        for jam, harap in ((75, False), (76, True), (100, True), (102, True), (103, False), (49, False)):
            self.assertEqual(bool(N.rem_fomc(k, jam * 3_600_000)), harap, jam)


class Unlock(unittest.TestCase):
    def setUp(self):
        self.asli, self.jam = D.ambil_json, D.sekarang_ms
        D.sekarang_ms = lambda: 1_000_000 * 86_400
        now = 1_000_000 * 86_400 / 1000
        seri = lambda f: [{"timestamp": now + (i - 5) * 86400, "unlocked": f(i - 5)} for i in range(60)]
        self.dok = {"gecko_id": "arbitrum", "categories": {"noncirculating": ["DAO"]}, "documentedData": {"data": [
            {"label": "Tim", "data": seri(lambda h: 100 if h < 10 else 130)}, {"label": "Harian", "data": seri(lambda h: 50 + h)},
            {"label": "DAO", "data": seri(lambda h: 0 if h < 3 else 9999)}]}}
        D.ambil_json = lambda *a, **k: self.dok

    def tearDown(self):
        D.ambil_json, D.sekarang_ms = self.asli, self.jam

    def test_cliff_dan_bertahap(self):
        x = D.unlock_30_hari("arbitrum", "Arbitrum", 1000, 2000, ["arbitrum-foundation"])
        self.assertAlmostEqual(x["persen"], 6.0)                      # 30 cliff + 30 bertahap dari 1000

    def test_id_tidak_cocok(self):
        self.assertIsNone(D.unlock_30_hari("lain", "Arbitrum", 1000, 2000, ["arbitrum"])["persen"])

    def test_suplai_penuh(self):
        self.assertAlmostEqual(D.unlock_30_hari("litecoin", "Litecoin", 1000, 1005, [])["persen"], .5)


if __name__ == "__main__":
    sys.exit(not unittest.main(verbosity=1, exit=False).result.wasSuccessful())
