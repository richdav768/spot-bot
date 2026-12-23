"""
MESIN ANALISIS TEKNIKAL
Semua fungsi hanya memakai candle yang SUDAH DITUTUP dan tidak pernah melihat ke depan,
sehingga bot live dan backtest memakai rumus yang persis sama.
Format candle: numpy array kolom [waktu_buka_ms, open, high, low, close, volume_usdt]
"""
import numpy as np
import pengaturan as P

T, O, H, L, C, V = range(6)
MS = {"15m": 900_000, "4h": 14_400_000, "1d": 86_400_000}


# ------------------------------------------------------------------ indikator dasar
def ema(x, n):
    x = np.asarray(x, float)
    out = np.full(len(x), np.nan)
    if len(x) < n:
        return out
    a = 2.0 / (n + 1)
    e = float(x[:n].mean())
    out[n - 1] = e
    for i in range(n, len(x)):
        e += a * (x[i] - e)
        out[i] = e
    return out


def atr(d, n=P.ATR_PERIODE):
    out = np.full(len(d), np.nan)
    if len(d) <= n:
        return out
    pc = np.r_[d[0, C], d[:-1, C]]
    tr = np.maximum(d[:, H] - d[:, L], np.maximum(abs(d[:, H] - pc), abs(d[:, L] - pc)))
    e = float(tr[1:n + 1].mean())
    out[n] = e
    for i in range(n + 1, len(d)):
        e += (tr[i] - e) / n
        out[i] = e
    return out


def rasio_volume(d, n=P.VOLUME_BREAKOUT_CANDLE):
    """Volume candle dibanding rata-rata n candle SEBELUMNYA."""
    v = d[:, V]
    cs = np.r_[0.0, np.cumsum(v)]
    out = np.full(len(d), np.nan)
    if len(d) > n:
        rata = (cs[n:-1] - cs[:-n - 1]) / n
        out[n:] = v[n:] / np.maximum(rata, 1e-12)
    return out


def _pivot(x, k, atas=True):
    """Indeks puncak/lembah lokal di dalam potongan x (k candle kiri-kanan)."""
    y = x if atas else -x
    n = len(y)
    hasil = []
    for i in range(n):
        a, b = max(0, i - k), min(n, i + k + 1)
        if y[i] >= y[a:b].max() and (not hasil or i - hasil[-1] >= k + 1):
            hasil.append(i)
    return hasil


# ------------------------------------------------------------------ breakout
def hitung_tap(seg, level, a):
    """Berapa kali level diuji secara terpisah: di antara dua tap, harga harus sempat turun minimal 1 ATR."""
    tap = []
    for p in _pivot(seg[:, H], 2):
        if seg[p, H] < level - P.TOLERANSI_SENTUHAN_ATR * a:
            continue
        if not tap or seg[tap[-1]:p + 1, L].min() <= level - a:
            tap.append(p)
    return len(tap)


def temukan_breakout(d, tf, mulai=0):
    """
    Breakout sah [ACC]: candle SUDAH DITUTUP di atas resistance, volume >= 1,5x rata-rata 20 candle.
    Resistance = puncak tertinggi sebuah base yang pernah diuji minimal 2 kali.
    """
    jendela = P.JENDELA_BASE[tf]
    n = len(d)
    awal = max(mulai, jendela[0] + 1, P.VOLUME_BREAKOUT_CANDLE + 1, P.ATR_PERIODE + 2)
    if n <= awal:
        return []
    A, rv = atr(d), rasio_volume(d)
    w0 = jendela[0]
    geser = np.lib.stride_tricks.sliding_window_view(d[:, H], w0).max(axis=1)  # geser[i-w0] = max high [i-w0, i)
    idx = np.arange(awal, n)
    calon = idx[(d[idx, C] > geser[idx - w0]) & (rv[idx] >= P.VOLUME_BREAKOUT_MIN)]
    hasil = []
    for i in calon:
        a = A[i - 1]
        if not np.isfinite(a) or a <= 0:
            continue
        terbaik = None
        for w in jendela:
            if i - w < 0:
                break
            seg = d[i - w:i]
            level = seg[:, H].max()
            if d[i, C] <= level:
                break
            rendah = seg[:, L].min()
            tinggi = level - rendah
            if tinggi < P.TINGGI_BASE_MIN_ATR * a or tinggi / level > P.KEDALAMAN_BASE_MAKS[tf]:
                continue
            puncak = [p for p in _pivot(seg[:, H], 2) if seg[p, H] >= level - P.TOLERANSI_SENTUHAN_ATR * a]
            if len(puncak) < P.SENTUHAN_MIN:
                continue
            mutu = min(len(puncak), 4) + jendela.index(w) * 0.5
            if terbaik is None or mutu > terbaik["mutu"]:
                terbaik = {"mutu": mutu, "level": float(level), "rendah": float(rendah), "panjang": int(w),
                           "sentuhan": len(puncak)}
        if terbaik is None:
            continue
        w = terbaik["panjang"]
        rentang = d[i, H] - d[i, L]
        terbaik.update({
            "i": int(i), "tf": tf, "waktu_tutup": int(d[i, T] + MS[tf]), "close": float(d[i, C]),
            "volume_x": float(rv[i]), "atr": float(a),
            "tinggi": terbaik["level"] - terbaik["rendah"],
            "posisi_close": float((d[i, C] - d[i, L]) / rentang) if rentang > 0 else 1.0,
            "jauh_atr": float((d[i, C] - terbaik["level"]) / a),
        })
        hasil.append(terbaik)
    miring = _breakout_trendline(d, tf, A, rv, awal, {b["i"] for b in hasil})
    return sorted(hasil + miring, key=lambda b: b["i"])


def _breakout_trendline(d, tf, A, rv, mulai, sudah):
    """
    Breakout dari garis tren TURUN (trendline / falling wedge): minimal 3 puncak makin rendah di satu garis,
    lalu candle ditutup di atas garis itu dengan volume >= 1,5x. "level" = nilai garis saat ditembus.
    Bentuk lengkapnya (wedge, channel, pennant) ditentukan di pola.py.
    """
    hasil = []
    for i in range(max(mulai, 60), len(d)):
        a = A[i - 1]
        if rv[i] < P.VOLUME_BREAKOUT_MIN or d[i, C] <= d[i, O] or i in sudah or not np.isfinite(a) or a <= 0:
            continue
        terbaik = None
        for w in P.JENDELA_TRENDLINE[tf]:
            if i - w < 0:
                break
            hi = d[i - w:i, H]
            pv = [p for p in _pivot(hi, 3) if p <= w - 3]
            if len(pv) < 3:
                continue
            p0 = max(pv[:max(1, len(pv) // 2)], key=lambda p: hi[p])
            for p1 in reversed(pv):
                if p1 - p0 < w * 0.35:
                    break
                m = (hi[p1] - hi[p0]) / (p1 - p0)
                if m >= 0 or (hi[p0:] - (hi[p0] + m * np.arange(w - p0))).max() > 0.35 * a:
                    continue
                tap = sum(abs(hi[p] - (hi[p0] + m * (p - p0))) <= 0.5 * a for p in pv if p >= p0)
                level = float(hi[p0] + m * (w - p0))
                rendah = float(d[i - w + p0:i, L].min())
                if tap >= 3 and -m * (w - p0) >= 1.5 * a and d[i - 1, C] <= level < d[i, C] - 0.1 * a \
                        and level - rendah >= a and (terbaik is None or tap > terbaik["sentuhan"]):
                    terbaik = {"level": level, "rendah": rendah, "panjang": int(w - p0), "sentuhan": int(tap), "mutu": float(tap),
                               "tinggi": float(max(level - rendah, (hi[p0:].max() - rendah) * 0.618))}
                    break
        if terbaik is None:
            continue
        rentang = d[i, H] - d[i, L]
        terbaik.update({"i": int(i), "tf": tf, "waktu_tutup": int(d[i, T] + MS[tf]), "close": float(d[i, C]),
                        "volume_x": float(rv[i]), "atr": float(a), "miring": True,
                        "posisi_close": float((d[i, C] - d[i, L]) / rentang) if rentang > 0 else 1.0,
                        "jauh_atr": float((d[i, C] - terbaik["level"]) / a)})
        hasil.append(terbaik)
    return hasil


# ------------------------------------------------------------------ retest
def cek_retest(h4, A4, br):
    """
    Setelah breakout, harga kembali menyentuh level lalu candle 4 jam ditutup naik di atasnya.
    Hasil: ("bertahan", indeks, titik_terendah) / ("gagal", indeks, None) / ("menunggu", None, None)
    """
    mulai = int(np.searchsorted(h4[:, T], br["waktu_tutup"]))
    if mulai <= 0 or mulai >= len(h4):
        return "menunggu", None, None
    a = A4[mulai - 1]
    if not np.isfinite(a) or a <= 0:
        return "menunggu", None, None
    level = br["level"]
    tertinggi = br["close"]
    sentuh, rendah = False, np.inf
    akhir = min(len(h4), mulai + P.RETEST_MAKS_CANDLE)
    for j in range(mulai, akhir):
        c = h4[j]
        if c[C] < level - P.RETEST_GAGAL_ATR[br["tf"]] * a:
            return "gagal", j, None
        if tertinggi >= level + a and c[L] <= level + P.RETEST_DEKAT_ATR * a:
            sentuh = True
        if sentuh:
            rendah = min(rendah, c[L])
            if j - mulai >= 1 and c[C] > level and c[C] > c[O] and c[C] > h4[j - 1, C]:
                return "bertahan", j, float(rendah)
        tertinggi = max(tertinggi, c[H])
    if akhir - mulai >= P.RETEST_MAKS_CANDLE:
        return "gagal", akhir - 1, None
    return "menunggu", None, None


# ------------------------------------------------------------------ bersiap breakout (peringatan, bukan sinyal)
def struktur_4h(h4):
    """(lembah makin tinggi, sudah break structure) dari candle 4 jam yang sudah ditutup."""
    d = h4[-120:]
    k = 3
    bawah = [p for p in _pivot(d[:, L], k, atas=False) if p <= len(d) - 1 - k]
    atas = [p for p in _pivot(d[:, H], k) if p <= len(d) - 1 - k]
    naik = len(bawah) >= 2 and d[bawah[-1], L] > d[bawah[-2], L]
    return bool(naik), bool(atas and d[-1, C] > d[atas[-1], H])


def siap_breakout(d, tf, h4):
    """
    Koin yang BELUM breakout tapi sudah menempel di bawah resistance yang diuji >= 3 kali (triple tap),
    dan struktur 4 jam-nya mulai naik. None kalau tidak ada.
    """
    if len(d) < P.JENDELA_BASE[tf][0] + 20:
        return None
    a, harga = atr(d[-200:])[-1], h4[-1, C]
    terbaik = None
    for w in P.JENDELA_BASE[tf]:
        if len(d) < w:
            break
        seg = d[-w:]
        level, rendah = seg[:, H].max(), seg[:, L].min()
        tinggi = level - rendah
        if not (0 <= level - harga <= P.SIAP_DEKAT_ATR * a) or tinggi < P.TINGGI_BASE_MIN_ATR * a \
                or tinggi / level > P.KEDALAMAN_BASE_MAKS[tf]:
            continue
        tap = hitung_tap(seg, level, a)
        if tap >= P.SIAP_TAP_MIN and (terbaik is None or tap > terbaik["tap"]):
            terbaik = {"tf": tf, "level": float(level), "rendah": float(rendah), "panjang": w, "tap": tap, "atr": float(a),
                       "i": len(d), "jarak": float((level - harga) / harga)}
    if terbaik is None:
        return None
    naik, bos = struktur_4h(h4)
    if not (naik or bos):
        return None
    terbaik.update(lembah_naik=naik, bos=bos)
    return terbaik


# ------------------------------------------------------------------ rencana trading
def resistance_besar(d1, harga, jarak_min):
    """Puncak besar (10 hari kiri-kanan) terdekat di atas harga dalam 1 tahun terakhir."""
    seg = d1[-365:]
    atas = [seg[p, H] for p in _pivot(seg[:, H], 10) if p <= len(seg) - 6 and seg[p, H] > harga + jarak_min]
    return float(min(atas)) if atas else None


def buat_rencana(entry, br, jenis, rendah_retest, atr4, atr_harian, d1):
    """Hitung SL, TP1, TP2 dan untung:rugi dari struktur harga."""
    level = br["level"]
    if jenis == "retest":
        sl = min(rendah_retest - 0.25 * atr4, level - 0.5 * atr4)
    else:
        sl = level - P.SL_ATR[br["tf"]] * br["atr"]
    struktur = min(sl, entry - P.SL_MIN_ATR_HARIAN * atr_harian)        # SL di support
    sl = struktur - P.SL_TURUN_ATR * atr_harian                        # diturunkan supaya tidak kena sweep
    if sl <= 0 or entry <= struktur:
        return None
    calon = {"pola": level + P.EKSTENSI_TARGET * br["tinggi"],
             "batas wajar 1 bulan": entry + P.TARGET_MAKS_ATR_HARIAN * atr_harian}
    res = resistance_besar(d1, entry, 0.5 * atr_harian)
    if res and P.TARGET_DIBATASI_RESISTANCE:
        calon["resistance besar"] = res - 0.25 * atr_harian
    dasar = min(calon, key=calon.get)
    tp2 = calon[dasar]
    if tp2 <= entry:
        return None
    return {"entry": float(entry), "sl": float(sl), "tp1": float(entry + P.TP1_LETAK * (tp2 - entry)),
            "tp2": float(tp2), "rr": float((tp2 - entry) / (entry - struktur)),
            "rr_nyata": float((tp2 - entry) / (entry - sl)), "sl_struktur": float(struktur), "atr": float(atr_harian),
            "sl_persen": float((entry - sl) / entry * 100), "dasar_target": dasar, "level": level}


def entry_maks(sl_struktur, sl, tp2, rr_min):
    """Harga beli tertinggi yang masih memenuhi untung:rugi minimal (dari support) DAN batas SL 12%."""
    return min((tp2 + rr_min * sl_struktur) / (1 + rr_min), sl / (1 - P.SL_MAKS_PERSEN / 100))


# ------------------------------------------------------------------ BTC
def seri_btc(d1):
    c = d1[:, C]
    e50, e200 = ema(c, P.EMA_TENGAH), ema(c, P.EMA_LAMBAT)
    return {"t": d1[:, T], "c": c, "e50": e50, "e200": e200}


def kondisi_btc(s, k):
    """Kondisi BTC pada candle harian ke-k (sudah ditutup)."""
    c, e50, e200 = s["c"][k], s["e50"][k], s["e200"][k]
    lalu = s["e50"][k - 10] if k >= 10 else np.nan
    return {"harga": float(c), "ema50": float(e50), "ema200": float(e200),
            "batas": float(e50 * (1 + P.BTC_JARAK_EMA50_MIN)), "jarak50": float(c / e50 - 1),
            "gerbang": bool(np.isfinite(e50) and c > e50 * (1 + P.BTC_JARAK_EMA50_MIN)),
            "di_atas_200": bool(np.isfinite(e200) and c > e200),
            "ema50_naik": bool(np.isfinite(lalu) and e50 > lalu),
            "ubah7": float(c / s["c"][k - 7] - 1) if k >= 7 else 0.0,
            "ubah30": float(c / s["c"][k - 30] - 1) if k >= 30 else 0.0}


# ------------------------------------------------------------------ kekuatan relatif & sektor
class Panel:
    """Harga penutupan harian semua koin yang disejajarkan per hari, dibanding BTC."""

    def __init__(self, harian, btc, sektor, layak=None, anggota_min=P.SEKTOR_ANGGOTA_MIN):
        self.hari = btc[:, T].astype(np.int64)
        self.koin = sorted(harian)
        self.kol = {k: j for j, k in enumerate(self.koin)}
        n, m = len(self.hari), len(self.koin)
        M = np.full((n, m), np.nan)
        for k, j in self.kol.items():
            d = harian[k]
            pos = np.searchsorted(self.hari, d[:, T].astype(np.int64))
            ok = (pos < n) & (self.hari[np.minimum(pos, n - 1)] == d[:, T].astype(np.int64))
            M[pos[ok], j] = d[ok, C]
        self.tutup = M
        self.rasio = M / btc[:, C][:, None]
        self.rel30, self.rel7 = self._rel(30), self._rel(7)
        self.layak = layak if layak is not None else np.isfinite(M)
        self.sektor = sektor
        self.anggota_min = anggota_min
        self._ema = {}
        self._cache = {}

    def _rel(self, n):
        out = np.full_like(self.rasio, np.nan)
        if len(out) > n:
            out[n:] = self.rasio[n:] / self.rasio[:-n] - 1
        return out

    def _garis(self, j):
        if j not in self._ema:
            r = self.rasio[:, j]
            ok = np.isfinite(r)
            a, b = np.full(len(r), np.nan), np.full(len(r), np.nan)
            a[ok], b[ok] = ema(r[ok], P.EMA_CEPAT), ema(r[ok], P.EMA_TENGAH)
            self._ema[j] = (a, b)
        return self._ema[j]

    def koin_vs_btc(self, k, h):
        """h = indeks hari (candle harian terakhir yang sudah ditutup)."""
        j = self.kol[k]
        r = self.rasio[h, j]
        e20, e50 = (x[h] for x in self._garis(j))
        r30, r7 = self.rel30[h, j], self.rel7[h, j]
        if not np.isfinite([r, e20, e50, r30, r7]).all():
            return None
        ok = self.layak[h] & np.isfinite(self.rel30[h])
        semua = self.rel30[h, ok]
        pers = float((semua < r30).mean() * 100) if len(semua) >= 5 else 0.0
        jendela = self.rasio[max(0, h - 30):h, j]
        seg = slice(max(0, h - 30), h + 1)
        a = np.diff(np.log(self.tutup[seg, j]))
        b = np.diff(np.log((self.tutup[seg, j] / self.rasio[seg, j])))
        baik = np.isfinite(a) & np.isfinite(b)
        kor = float(np.corrcoef(a[baik], b[baik])[0, 1]) if baik.sum() >= 20 else float("nan")
        beta = float(np.cov(a[baik], b[baik])[0, 1] / np.var(b[baik], ddof=1)) if baik.sum() >= 20 else float("nan")
        return {"rel30": float(r30), "rel7": float(r7), "persentil": pers,
                "di_atas_e20": bool(r > e20), "di_atas_e50": bool(r > e50),
                "puncak30": bool(r >= np.nanmax(jendela)), "korelasi": kor, "beta": beta,
                "stabil": bool(r30 >= P.STABIL_MIN),
                "menguat": bool(r30 > 0 and r > e20 and r > e50),
                "terkuat20": bool(pers >= P.PERSENTIL_TERKUAT)}

    def sektor_hari(self, h):
        """Median kekuatan tiap sektor terhadap BTC, diurutkan dari yang terkuat."""
        if h not in self._cache:
            kel = {}
            for k, j in self.kol.items():
                s = self.sektor.get(k)
                if s and self.layak[h, j] and np.isfinite(self.rel30[h, j]) and np.isfinite(self.rel7[h, j]):
                    kel.setdefault(s, []).append((self.rel30[h, j], self.rel7[h, j]))
            daftar = [{"nama": s, "rel30": float(np.median([a for a, _ in x])),
                       "rel7": float(np.median([b for _, b in x])), "anggota": len(x)}
                      for s, x in kel.items() if len(x) >= self.anggota_min]
            daftar.sort(key=lambda s: -s["rel30"])
            for i, s in enumerate(daftar):
                s["peringkat"], s["dari"] = i + 1, len(daftar)
            self._cache[h] = daftar
        return self._cache[h]

    def info_sektor(self, k, h):
        nama = self.sektor.get(k)
        for s in self.sektor_hari(h):
            if s["nama"] == nama:
                return {**s, "tidak_melemah": s["rel30"] >= P.STABIL_MIN and s["rel7"] >= P.STABIL_MIN,
                        "kalahkan_btc": s["rel30"] > 0,
                        "teratas": s["peringkat"] <= P.SEKTOR_TERATAS and s["rel30"] > 0}
        return None

    def altcoin_menguat(self, h):
        """Median altcoin vs BTC 7 hari (pengganti BTC dominance di backtest)."""
        x = self.rel7[h, self.layak[h] & np.isfinite(self.rel7[h])]
        return float(np.median(x)) if len(x) else 0.0
