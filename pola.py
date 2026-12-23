"""
BENTUK POLA CHART
Sebuah nama pola hanya diberikan kalau titik-titiknya memang bisa digambar di chart. Kalau bentuknya tidak jelas,
namanya cukup "Breakout Resistance". Nama pola TIDAK ikut dihitung di skor, jadi tidak memengaruhi sinyal.

Pola naik  : Inverse Head and Shoulders, Triple Bottom, Double Bottom, Ascending Triangle, Rectangle,
             Falling Wedge, Channel, Pennant (ditambah Cup and Handle & Triple Tap)
Pola turun : Head and Shoulders, Triple Top, Double Top, Descending Triangle (peringatan untuk posisi aktif)
"""
import numpy as np
import analisa as A
import pengaturan as P

T, O, H, L, C = range(5)
TANPA_POLA = "Breakout Resistance"
KEBALIKAN = {"Inverse Head and Shoulders": "Head and Shoulders", "Triple Bottom": "Triple Top",
             "Double Bottom": "Double Top", "Ascending Triangle": "Descending Triangle"}


def zigzag(seg, amb):
    """Titik ayunan bergantian [(indeks, harga, 'H'/'L')]; ayunan yang lebih kecil dari amb diabaikan."""
    out, hi, lo, arah = [], 0, 0, 0
    for i in range(1, len(seg)):
        if seg[i, H] > seg[hi, H]:
            hi = i
        if seg[i, L] < seg[lo, L]:
            lo = i
        if arah >= 0 and seg[hi, H] - seg[i, L] >= amb and i > hi:
            out.append((hi, seg[hi, H], "H"))
            arah, lo = -1, i
        elif arah <= 0 and seg[i, H] - seg[lo, L] >= amb and i > lo:
            out.append((lo, seg[lo, L], "L"))
            arah, hi = 1, i
        if arah == 1 and seg[i, H] >= seg[hi, H]:
            hi = i
        if arah == -1 and seg[i, L] <= seg[lo, L]:
            lo = i
    return out


def bentuk(seg, level, rendah, sebelum=None):
    """(nama, titik) untuk base di bawah resistance datar, atau (None, None) kalau bentuknya tidak jelas."""
    h, n = level - rendah, len(seg)
    atas = lambda y: y >= level - 0.22 * h                            # puncak yang menempel di resistance
    sama = lambda x, y: abs(x - y) <= 0.14 * h
    dari_bawah = sebelum is not None and len(sebelum) >= 5 and sebelum[:, L].min() < rendah - 0.3 * h
    for amb in (0.6, 0.5, 0.4, 0.32, 0.25):
        z = zigzag(seg, amb * h)
        if z and z[-1][2] == "H":
            j = z[-1][0] + int(seg[z[-1][0]:, L].argmin())
            if j > z[-1][0]:
                z = z + [(j, seg[j, L], "L")]
        if len(z) < 3 or z[-1][2] != "L":
            continue
        if len(z) >= 5:
            l1, h1, l2, h2, l3 = z[-5:]
            jarak = min(l2[0] - l1[0], l3[0] - l2[0]) >= n * 0.1
            imbang = 0.4 < (l2[0] - l1[0]) / max(1, l3[0] - l2[0]) < 2.5
            if jarak and imbang and min(l1[1], l3[1]) >= l2[1] + 0.18 * h and sama(l1[1], l3[1]) \
                    and min(h1[1], h2[1]) >= level - 0.35 * h and l2[1] <= rendah + 0.08 * h:
                return "Inverse Head and Shoulders", z[-5:]
            if jarak and atas(h1[1]) and atas(h2[1]) and sama(l1[1], l2[1]) and sama(l2[1], l3[1]) and sama(l1[1], l3[1]):
                return "Triple Bottom", z[-5:]
            if jarak and atas(h1[1]) and atas(h2[1]) and l2[1] >= l1[1] + 0.1 * h and l3[1] >= l2[1] + 0.1 * h:
                return "Ascending Triangle", z[-5:]
        if len(z) >= 4:
            h1, l1, h2, l2 = z[-4:]
            if atas(h1[1]) and atas(h2[1]):
                if l2[1] >= l1[1] + 0.18 * h and l2[0] - l1[0] >= n * 0.12:
                    return "Ascending Triangle", z[-4:]
                if dari_bawah and sama(l1[1], l2[1]) and l2[0] - l1[0] >= n * 0.12:
                    return "Rectangle", z[-4:]
        l1, h1, l2 = z[-3:]
        if atas(h1[1]) and sama(l1[1], l2[1]) and min(l1[1], l2[1]) <= rendah + 0.1 * h and l2[0] - l1[0] >= n * 0.2 \
                and 0.35 < (h1[0] - l1[0]) / max(1, l2[0] - h1[0]) < 2.8:
            return "Double Bottom", z[-3:]
    return None, None


def _cangkir(seg, level, rendah):
    """Cup and Handle: dasar membulat (cocok dengan parabola), kembali ke bibir, lalu koreksi kecil."""
    n, h = len(seg), level - rendah
    dasar = int(seg[:, L].argmin())
    if n < 30 or not 0.25 * n <= dasar <= 0.65 * n:
        return None
    kiri = int(seg[:max(3, n // 5), H].argmax())
    kanan = dasar + int(seg[dasar:, H].argmax())
    if min(seg[kiri, H], seg[kanan, H]) < level - 0.15 * h or not 0.65 * n <= kanan <= n - 4:
        return None
    gagang = kanan + int(seg[kanan:, L].argmin())
    if not level - 0.45 * h <= seg[gagang, L] <= level - 0.12 * h:
        return None
    t = np.arange(kiri, kanan + 1)
    y = seg[kiri:kanan + 1, L]
    k = np.polyfit(t, y, 2)
    if k[0] <= 0 or ((y - np.polyval(k, t)) ** 2).sum() > 0.25 * ((y - y.mean()) ** 2).sum():
        return None
    return [(int(i), float(np.polyval(k, i)), "C") for i in np.linspace(kiri, kanan, 14)] + [(gagang, seg[gagang, L], "L")]


def _tap(seg, level, a):
    """Titik-titik tap terpisah di resistance (aturan yang sama dengan analisa.hitung_tap)."""
    tap = []
    for p in A._pivot(seg[:, H], 2):
        if seg[p, H] >= level - P.TOLERANSI_SENTUHAN_ATR * a and (not tap or seg[tap[-1]:p + 1, L].min() <= level - a):
            tap.append(p)
    return tap


def lengkapi(br, d):
    """
    Tambahkan nama pola dan garis gambarnya ke data breakout.
    titik : jalur hitam   | atas, bawah : garis biru resistance & support   (semua memakai waktu candle, bukan indeks)
    """
    if "pola" in br:
        return br
    i, w = br["i"], br["panjang"]
    i0 = i - w
    ms = lambda j: int(d[max(0, min(len(d) - 1, int(j))), T])
    seg, level, rendah = d[i0:i], br["level"], br["rendah"]
    if br.get("miring"):
        return _lengkapi_miring(br, d, i0, ms)
    nama, titik = bentuk(seg, level, rendah, d[max(0, i0 - 20):i0])
    if not nama:
        c = _cangkir(seg, level, rendah)
        nama, titik = ("Cup and Handle", c) if c else (None, None)
    puncak = [t[0] for t in titik if t[2] == "H"] if titik else []
    tap = _tap(seg, level, br["atr"])
    if not nama:
        nama, titik = ("Triple Tap" if len(tap) >= 3 else TANPA_POLA), []
        puncak = tap or [int(seg[:, H].argmax())]
        br["titik_tap"] = [[ms(i0 + j), float(seg[j, H])] for j in tap] if len(tap) >= 3 else []
    mulai = i0 + max(0, min(puncak or [titik[0][0]]) - max(3, w // 14))
    br["atas"] = [[ms(mulai), level], [ms(i), level]]
    lembah = [t for t in titik if t[2] == "L"]
    if nama == "Ascending Triangle":
        i1, y1 = lembah[0][0], lembah[0][1]
        m = min((t[1] - y1) / (t[0] - i1) for t in lembah[1:])
        br["bawah"] = [[ms(i0 + i1), float(y1)], [ms(i), float(y1 + m * (i - i0 - i1))]]
    elif nama in ("Double Bottom", "Triple Bottom", "Rectangle"):
        y = min(t[1] for t in lembah)
        br["bawah"] = [[ms(i0 + max(0, lembah[0][0] - max(3, w // 14))), float(y)],
                       [ms(min(i, i0 + lembah[-1][0] + max(3, w // 9))), float(y)]]
    if nama == "Inverse Head and Shoulders":
        br["bahu"] = [[ms(i0 + t[0]), float(t[1]), k] for t, k in zip(lembah, ("Bahu kiri", "Kepala", "Bahu kanan"))]
    if titik and titik[0][2] == "L" and titik[0][0] > 2:              # jalur dimulai dari puncak sebelum lembah pertama
        j = max(0, titik[0][0] - max(6, w // 5))
        k = j + int(seg[j:titik[0][0], H].argmax())
        titik = [(k, seg[k, H], "H")] + list(titik)
    br["titik"] = [[ms(i0 + t[0]), float(t[1]), t[2]] for t in titik]
    br["pola"] = nama
    return br


def _lengkapi_miring(br, d, i0, ms):
    """Resistance turun: Falling Wedge, Channel, atau Pennant, tergantung arah garis bawahnya."""
    i, a = br["i"], br["atr"]
    n = i - i0
    hi, lo = d[i0:i, H], d[i0:i, L]
    m = (br["level"] - hi[0]) / n
    nama, bawah, terbaik = "Trendline Breakout", None, 0
    lembah = [p for p in A._pivot(lo, 3, atas=False) if p >= 1]
    for x in lembah:
        for y in lembah:
            if y - x < 0.35 * n:
                continue
            k = (lo[y] - lo[x]) / (y - x)
            garis = lo[x] + k * (np.arange(n) - x)
            if (lo[x:] - garis[x:]).min() < -0.35 * a:
                continue
            sentuh = sum(abs(lo[p] - garis[p]) <= 0.5 * a for p in lembah if p >= x)
            if sentuh > terbaik and garis[-1] < br["level"] - 0.3 * a:
                terbaik, bawah = sentuh, (x, lo[x], k)
    if bawah:
        r = bawah[2] / m                                              # perbandingan kemiringan garis bawah : garis atas
        nama = "Channel" if 0.75 <= r <= 1.35 else "Falling Wedge" if 0.12 <= r < 0.75 else "Pennant" if r <= -0.12 else nama
        if nama != "Trendline Breakout":
            x, y, k = bawah
            br["bawah"] = [[ms(i0 + x), float(y)], [ms(i), float(y + k * (n - x))]]
    br["atas"] = [[ms(i0), float(hi[0])], [ms(i), br["level"]]]
    z = zigzag(d[i0:i], 0.3 * (hi.max() - lo.min()))
    br["titik"] = [[ms(i0 + t[0]), float(t[1]), t[2]] for t in z]
    if not br["titik"] or br["titik"][0][2] == "L":
        br["titik"].insert(0, [ms(i0), float(hi[0]), "H"])
    br["pola"] = nama
    return br


def _cermin(d):
    """Balik chart atas-bawah, supaya pola turun bisa dicari dengan rumus pola naik."""
    m = d.copy()
    m[:, O], m[:, H], m[:, L], m[:, C] = -d[:, O], -d[:, L], -d[:, H], -d[:, C]
    return m


def pola_turun(d, tf):
    """Pola turun yang support-nya BARU ditembus oleh candle terakhir yang sudah ditutup, atau None."""
    i = len(d) - 1
    if i < P.JENDELA_BASE[tf][0] + P.ATR_PERIODE + 2:
        return None
    m, a = _cermin(d), A.atr(d[-260:])[-2]
    for w in P.JENDELA_BASE[tf]:
        if i - w < 0:
            break
        seg = m[i - w:i]
        level, rendah = seg[:, H].max(), seg[:, L].min()
        if m[i, C] <= level + 0.1 * a:
            break
        h = level - rendah
        if h < P.TINGGI_BASE_MIN_ATR * a or h / -rendah > P.KEDALAMAN_BASE_MAKS[tf]:
            continue
        nama, _ = bentuk(seg, level, rendah)
        if nama not in KEBALIKAN:
            continue
        x = lengkapi({"i": i, "tf": tf, "panjang": w, "level": level, "rendah": rendah, "atr": a}, m)
        for k in ("titik", "atas", "bawah", "bahu"):
            for t in x.get(k) or []:
                t[1] = -t[1]
                if k == "titik":
                    t[2] = {"H": "L", "L": "H"}[t[2]]
        x.update(pola=KEBALIKAN[nama], level=float(-level), turun=True, waktu_tutup=int(d[i, T] + A.MS[tf]), close=float(d[i, C]))
        return x
    return None
