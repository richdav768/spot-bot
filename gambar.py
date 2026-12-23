"""
GAMBAR SINYAL: chart candle, bentuk pola, kotak hijau (TP), kotak merah (SL), harga, persentase, dan risk/reward.
Memakai Pillow saja, tanpa browser atau internet.
"""
import os
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import analisa as A
import pengaturan as P
import pesan as M

S, W, HT = 2, 1200, 1200                                              # digambar 2x lalu diperkecil supaya halus
NAIK, TURUN, BIRU, HITAM, ABU, KISI, HIJAU, MERAH = ((38, 166, 154), (239, 83, 80), (41, 98, 255), (19, 23, 34), (107, 114, 128),
                                                     (236, 239, 243), (8, 153, 129), (229, 57, 53))
WARNA_GRADE = {"A": (22, 163, 74), "AA": (37, 99, 235), "AAA": (126, 34, 206)}
ORANYE = (217, 119, 6)
CX0, CX1, CY0, CY1 = 24, 1010, 214, 1090                              # area chart
_font = {}


def F(ukuran, tebal="Medium"):
    k = (ukuran, tebal)
    if k not in _font:
        _font[k] = ImageFont.truetype(os.path.join(P.FOLDER, "font", f"Inter-{tebal}.otf"), int(ukuran * S))
    return _font[k]


class Kanvas:
    def __init__(s, d, mulai, akhir, kanan, bawah, atas):
        s.d, s.a0, s.akhir = d, mulai, akhir
        s.n, s.kanan = akhir - mulai + 1, kanan
        m = (atas - bawah) * 0.07
        s.lo, s.hi = bawah - m, atas + m
        s.im = Image.new("RGB", (W * S, HT * S), "white")
        s.dr = ImageDraw.Draw(s.im, "RGBA")

    def X(s, i):
        return (CX0 + (i - s.a0 + 0.5) / (s.n + s.kanan) * (CX1 - CX0)) * S

    def Y(s, y):
        return (CY1 - (y - s.lo) / (s.hi - s.lo) * (CY1 - CY0)) * S

    def I(s, ms):
        """Waktu candle -> indeks."""
        return int(np.searchsorted(s.d[:, A.T], ms))

    def teks(s, x, y, t, f, warna=HITAM, jangkar="la"):
        s.dr.text((x * S, y * S), t, font=f, fill=warna, anchor=jangkar)

    def garis(s, titik, warna, w):
        s.dr.line(titik, fill=warna, width=int(w * S), joint="curve")

    def putus(s, x0, x1, y, warna, w, a=10, g=7):
        x = x0
        while x < x1:
            s.dr.line([(x, y), (min(x + a * S, x1), y)], fill=warna, width=int(w * S))
            x += (a + g) * S

    def pil(s, cx, cy, t, warna, f, pad=14, h=42, jangkar="m"):
        w = s.dr.textlength(t, font=f) / S + 2 * pad
        x = min(cx - w / 2, CX1 - 5 - w) if jangkar == "m" else cx - w
        s.dr.rounded_rectangle([x * S, (cy - h / 2) * S, (x + w) * S, (cy + h / 2) * S], 8 * S, fill=warna)
        s.dr.text(((x + w / 2) * S, cy * S), t, font=f, fill="white", anchor="mm")

    def muat(s, t, u, tebal):
        """Huruf dikecilkan kalau harganya panjang, misalnya 0.000008897."""
        while s.dr.textlength(t, font=F(u, tebal)) > (W - 14 - CX1 - 20) * S and u > 13:
            u -= 1
        return F(u, tebal)

    def label(s, x, y, t, warna=BIRU, f=None, jangkar="mm"):
        f = f or F(24, "SemiBold")
        b = s.dr.textbbox((x, y), t, font=f, anchor=jangkar)
        geser = min(0, (CX1 - 4) * S - b[2] - 6 * S) + max(0, CX0 * S - b[0] + 6 * S)
        x, b = x + geser, (b[0] + geser, b[1], b[2] + geser, b[3])
        s.dr.rounded_rectangle([b[0] - 6 * S, b[1] - 3 * S, b[2] + 6 * S, b[3] + 4 * S], 5 * S, fill=(255, 255, 255, 225))
        s.dr.text((x, y), t, font=f, fill=warna, anchor=jangkar)

    # -------------------------------------------------------------- bagian-bagian gambar
    def kepala(s, koin, tf, waktu, pil, warna_pil, pola, warna_pola):
        s.teks(28, 26, f"{koin}/USDT", F(50, "Bold"))
        s.teks(30, 92, f"{'Harian' if tf == '1d' else '4 jam'} · Binance · {M.tgl(waktu, jam=True, tahun=True)}", F(27), ABU)
        s.pil(W - 28, 56, pil, warna_pil, F(32, "Bold"), 20, 62, "r")
        s.teks(30, 142, "Pola: " + pola, F(36, "Bold"), warna_pola)
        s.teks(30, HT - 44, ("" if P.MODE == "live" else "PAPER TRADE  ·  ") + "Alat bantu analisis, bukan nasihat keuangan", F(23), ABU)

    def sumbu(s, tf, tanda):
        """Kisi, angka harga (disembunyikan kalau tertutup label), dan tanggal."""
        lebar = s.hi - s.lo
        dasar = 10 ** np.floor(np.log10(lebar / 6))
        langkah = next(k * dasar for k in (1, 2, 2.5, 5, 10) if lebar / (k * dasar) <= 9)
        y = np.ceil(s.lo / langkah) * langkah
        while y < s.hi:
            s.dr.line([(CX0 * S, s.Y(y)), (CX1 * S, s.Y(y))], fill=KISI, width=S)
            if y > 0 and min(abs(s.Y(y) - t) for t in tanda) > 34 * S:
                s.dr.text(((CX1 + 12) * S, s.Y(y)), M.harga(y), font=s.muat(M.harga(y), 23, "Medium"), fill=ABU, anchor="lm")
            y += langkah
        lalu, x_lalu = None, -99
        for i in range(s.a0, s.akhir + 1):
            t = M.wib(s.d[i, A.T])
            k = t.month if tf == "1d" else t.isocalendar()[1]
            if lalu is not None and k != lalu and s.X(i) / S - x_lalu > 120:
                s.dr.line([(s.X(i), CY0 * S), (s.X(i), CY1 * S)], fill=KISI, width=S)
                s.dr.text((s.X(i), (CY1 + 12) * S), f"{t.day} {M.BULAN[t.month - 1]}", font=F(23), fill=ABU, anchor="ma")
                x_lalu = s.X(i) / S
            lalu = k
        s.dr.line([(CX1 * S, CY0 * S), (CX1 * S, CY1 * S)], fill=(209, 213, 219), width=S)
        s.dr.line([(CX0 * S, CY1 * S), (CX1 * S, CY1 * S)], fill=(209, 213, 219), width=S)

    def candle(s):
        lebar = (CX1 - CX0) / (s.n + s.kanan)
        bw = max(1.5, lebar * 0.68) * S
        for i in range(s.a0, s.akhir + 1):
            o, h, l, c = s.d[i, 1:5]
            warna, x = NAIK if c >= o else TURUN, s.X(i)
            s.dr.line([(x, s.Y(h)), (x, s.Y(l))], fill=warna, width=max(S, int(lebar * 0.12 * S)))
            ya, yb = s.Y(max(o, c)), s.Y(min(o, c))
            s.dr.rectangle([x - bw / 2, ya, x + bw / 2, max(yb, ya + S)], fill=warna)

    def pola(s, br):
        """Jalur hitam, garis biru, dan lingkaran merah di titik tembus."""
        turun = bool(br.get("turun"))
        ujung, i, level = s.X(s.akhir) + 20 * S, s.I(br["atas"][1][0]), br["level"]
        jalur = [(s.X(s.I(t)), s.Y(y)) for t, y, _ in br["titik"]]
        if jalur:
            s.garis(jalur + [(s.X(i), s.Y(level))], (*HITAM, 205), 3.6)
        (t0, y0), (_, y1) = br["atas"]
        x0, dorong = s.X(s.I(t0)), 1 if turun else -1
        s.garis([(x0, s.Y(y0)), (ujung if y0 == y1 else s.X(i), s.Y(y1))], BIRU, 5)
        s.label(x0 + 4 * S, s.Y(y0) + dorong * (28 if turun else 26) * S, "Support" if turun else "Resistance", jangkar="lm")
        kiri = -99 * S
        for k, (t, _) in enumerate(br.get("titik_tap") or []):               # titik tap ditandai bulatan bernomor di garis resistance
            x, y, rapat = s.X(s.I(t)), s.Y(level), s.X(s.I(t)) - kiri < 27 * S
            r = (5 if rapat else 13) * S
            s.dr.ellipse([x - r, y - r, x + r, y + r], fill=BIRU, outline="white", width=2 * S)
            if not rapat:
                s.dr.text((x, y), str(k + 1), font=F(18, "Bold"), fill="white", anchor="mm")
                kiri = x
        for t, y, nama in br.get("bahu") or []:
            s.label(s.X(s.I(t)), s.Y(y) - dorong * 28 * S, nama, HITAM)
        if br.get("bawah"):
            (t0, y0), (t1, y1) = br["bawah"]
            x0 = s.X(s.I(t0))
            s.garis([(x0, s.Y(y0)), (s.X(s.I(t1)), s.Y(y1))], BIRU, 5)
            miring = y0 != y1
            s.label(x0 + (26 if miring else 4) * S, s.Y(y0) - dorong * (30 if miring else 28) * S,
                    "Resistance" if turun else "Support", jangkar="lm")
        x, y, r = s.X(i), s.Y(level), 19 * S
        s.dr.ellipse([x - r, y - r, x + r, y + r], outline=(255, 0, 0), width=5 * S)
        s.dr.line([(x - 34 * S, y + dorong * 66 * S), (x - 13 * S, y + dorong * 22 * S)], fill=HITAM, width=int(2.5 * S))
        s.label(x - 34 * S, y + dorong * 80 * S, "Breakdown" if turun else "Breakout", (220, 0, 0), F(26, "Bold"), "rm")

    def tanda_harga(s, daftar):
        """Kotak harga berwarna di sumbu kanan. Kalau terlalu rapat, digeser supaya tidak bertumpuk."""
        daftar = sorted(((s.Y(h), h, w) for h, w in daftar), key=lambda t: t[0])
        ys = [t[0] for t in daftar]
        for k in range(1, len(ys)):
            ys[k] = max(ys[k], ys[k - 1] + 40 * S)
        for y, (_, h, warna) in zip(ys, daftar):
            t = M.harga(h)
            s.dr.rectangle([(CX1 + 1) * S, y - 19 * S, (W - 14) * S, y + 19 * S], fill=warna)
            s.dr.text(((CX1 + 12) * S, y), t, font=s.muat(t, 25, "SemiBold"), fill="white", anchor="lm")

    def simpan(s, path):
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        s.im.resize((W, HT), Image.LANCZOS).save(path)
        return path


def sinyal(p, br, d, path):
    """d = candle (yang sudah ditutup) pada timeframe breakout-nya."""
    akhir = len(d) - 1
    mulai = max(0, br["i"] - br["panjang"] - 8)
    n = akhir - mulai + 1
    v = d[mulai:]
    k = Kanvas(d, mulai, akhir, max(12, int(n * 0.42)), min(v[:, A.L].min(), p["sl"]), max(v[:, A.H].max(), p["tp2"]))
    grade = ("AAA SMALL CAP" if p["smallcap"] else "GRADE " + p["grade"]) + f"  ·  {M.angka(p['skor'])}/100"
    k.kepala(p["koin"], br["tf"], p["waktu"], grade, WARNA_GRADE[p["grade"]], br["pola"], BIRU)
    Y = {j: k.Y(p[j]) for j in ("tp2", "tp1", "entry", "sl")}
    k.sumbu(br["tf"], list(Y.values()))
    x0 = k.X(akhir) + (CX1 - CX0) / (k.n + k.kanan) * S * 0.6
    x1 = (CX1 - 6) * S
    k.dr.rectangle([x0, Y["tp2"], x1, Y["entry"]], fill=(*NAIK, 58))
    k.dr.rectangle([x0, Y["entry"], x1, Y["sl"]], fill=(*TURUN, 58))
    k.candle()
    k.pola(br)
    for j, warna in (("tp2", HIJAU), ("entry", HITAM), ("sl", MERAH)):
        k.dr.line([(x0, Y[j]), (x1, Y[j])], fill=warna, width=3 * S)
    k.putus(x0, x1, Y["tp1"], HIJAU, 2.5)
    ubah = lambda j: M.persen((p[j] / p["entry"] - 1) * 100)
    xm, f, ye = (x0 + x1) / 2 / S, F(25, "SemiBold"), Y["entry"] / S
    k.pil(xm, Y["tp2"] / S - 26, f"TP2: {M.harga(p['tp2'])} ({ubah('tp2')})", HIJAU, f)
    k.pil(xm, max(Y["sl"] / S + 26, ye + 39 + 24), f"SL: {M.harga(p['sl'])} ({ubah('sl')})", MERAH, f)
    y_tp1 = min(Y["tp1"] / S - 20, ye - 39 - 20)
    if y_tp1 > Y["tp2"] / S + 18:
        k.label((x0 + x1) / 2, y_tp1 * S, f"TP1: {M.harga(p['tp1'])} ({ubah('tp1')})", HIJAU, F(24, "SemiBold"))
    baris = [f"Beli: {M.harga(p['entry'])}", f"Risk/Reward: 1 : {M.angka(p['rr'])}"]
    w = max(258, max(k.dr.textlength(t, font=f) for t in baris) / S + 20)
    x = min(xm - w / 2, CX1 - 5 - w)
    k.dr.rounded_rectangle([x * S, (ye - 39) * S, (x + w) * S, (ye + 39) * S], 9 * S, fill=HITAM)
    for t, geser in zip(baris, (-17, 18)):
        k.dr.text(((x + w / 2) * S, (ye + geser) * S), t, font=f, fill="white", anchor="mm")
    k.tanda_harga([(p["tp2"], HIJAU), (p["tp1"], HIJAU), (p["entry"], HITAM), (p["sl"], MERAH)])
    return k.simpan(path)


def peringatan(p, br, d, path):
    """Pola turun di koin yang sedang dipegang: bentuk polanya, harga beli, dan SL."""
    akhir = len(d) - 1
    mulai = max(0, br["i"] - br["panjang"] - 8)
    n = akhir - mulai + 1
    v = d[mulai:]
    k = Kanvas(d, mulai, akhir, max(8, int(n * 0.16)), min(v[:, A.L].min(), p["sl"]), max(v[:, A.H].max(), p["entry"]))
    k.kepala(p["koin"], br["tf"], br["waktu_tutup"], "PERINGATAN", ORANYE, br["pola"], (220, 0, 0))
    harga = float(d[-1, A.C])
    k.sumbu(br["tf"], [k.Y(p["entry"]), k.Y(p["sl"]), k.Y(harga)])
    k.candle()
    k.pola(br)
    for j, warna, nama in (("entry", HITAM, "Harga beli"), ("sl", MERAH, "SL")):
        k.putus(CX0 * S, CX1 * S, k.Y(p[j]), warna, 2.5)
        k.label((CX1 - 10) * S, k.Y(p[j]) - 20 * S, nama, warna, jangkar="rm")
    k.tanda_harga([(p["entry"], HITAM), (p["sl"], MERAH), (harga, NAIK if harga >= p["entry"] else TURUN)])
    return k.simpan(path)


def contoh(path):
    """Gambar tes dengan harga buatan, untuk memastikan gambar bisa dibuat dan dikirim."""
    import pola
    x = np.arange(62)
    c = np.interp(x, [0, 8, 20, 32, 46, 60, 61], [92, 99, 88, 99, 88.4, 99, 103]) + 0.5 * np.sin(x * 1.7)
    o = np.r_[c[0], c[:-1]]
    awal = 1_767_225_600_000                                          # 1 Januari 2026
    d = np.c_[awal + x * A.MS["1d"], o, np.maximum(o, c) + 0.6, np.minimum(o, c) - 0.6, c, np.ones(62)]
    seg = d[1:61]
    br = {"i": 61, "tf": "1d", "panjang": 60, "level": float(seg[:, A.H].max()), "rendah": float(seg[:, A.L].min()), "atr": 1.7}
    p = {"koin": "CONTOH", "entry": 103.0, "sl": 95.0, "tp1": 111.0, "tp2": 119.0, "rr": 2.0, "grade": "A", "smallcap": False,
         "skor": 70.0, "waktu": int(d[-1, A.T] + A.MS["1d"])}
    return sinyal(p, pola.lengkapi(br, d), d, path)
