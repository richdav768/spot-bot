"""
SISTEM GRADE [ACC]
1. Syarat wajib  : gagal satu saja = tidak ada sinyal
2. Skor (100)    : teknikal 30, vs BTC 25, kondisi BTC 20, sektor 15, fundamental 10
3. Syarat grade  : skor DAN semua syarat tambahan harus terpenuhi
"""
import math
import pengaturan as P


def syarat_wajib(k):
    """Daftar syarat wajib yang GAGAL. Daftar kosong = lolos."""
    gagal = []
    br, r = k["br"], k["rencana"]
    if not k["btc"]["gerbang"]:
        gagal.append("BTC belum 3% di atas EMA50 harian")
    if br["volume_x"] < P.VOLUME_BREAKOUT_MIN:
        gagal.append("volume breakout di bawah 1,5x")
    if k["volume24"] < P.VOLUME_HARIAN_MIN:
        gagal.append("volume harian di bawah $20 juta")
    if k["umur_hari"] < P.UMUR_LISTING_HARI:
        gagal.append("listing belum 6 bulan")
    if r["sl_persen"] > P.SL_MAKS_PERSEN:
        gagal.append("jarak SL " + f"{r['sl_persen']:.1f}".replace(".", ",") + "% (maksimal 12%)")
    if k["jenis"] == "breakout" and br["jauh_atr"] > P.JAUH_MAKS_ATR:
        gagal.append("harga sudah terlalu jauh dari level, tunggu retest")
    u = k.get("unlock")
    if u is not None:
        if u["persen"] is None:
            gagal.append("jadwal unlock tidak bisa dipastikan")
        elif u["persen"] > P.UNLOCK_MAKS_PERSEN:
            gagal.append("unlock " + f"{u['persen']:.1f}".replace(".", ",") + "% suplai dalam 30 hari")
    if k.get("berita_bahaya"):
        gagal.append("berita bahaya: " + k["berita_bahaya"][0]["judul"][:90])
    return gagal


def hitung_skor(k):
    br, kv, btc, s = k["br"], k["kv"], k["btc"], k["sektor"]
    # --- teknikal 30
    t = 6 if br["tf"] == "1d" else 3
    t += 7 if br["volume_x"] >= 3 else 5 if br["volume_x"] >= 2 else 3
    t += {2: 1, 3: 2}.get(br["sentuhan"], 3)
    hari = br["panjang"] if br["tf"] == "1d" else br["panjang"] / 6
    t += 3 if hari >= 60 else 2 if hari >= 30 else 1
    t += 5 if k["jenis"] == "retest" else 0
    t += (2 if k["tren"]["di_atas_e50"] else 0) + (2 if k["tren"]["e50_di_atas_e200"] else 0)
    t += 2 if br["posisi_close"] >= 0.7 else 1 if br["posisi_close"] >= 0.5 else 0
    # --- kekuatan terhadap BTC 25
    r = 12 * min(1.0, kv["persentil"] / P.PERSENTIL_TERKUAT) + (3 if kv["puncak30"] else 0)
    r += (3 if kv["di_atas_e20"] else 0) + (3 if kv["di_atas_e50"] else 0)
    r += 4 if kv["rel7"] > 0 else 0
    # --- kondisi BTC 20
    b = (8 if btc["gerbang"] else 0) + (5 if btc["di_atas_200"] else 0) + (2 if btc["ema50_naik"] else 0)
    b += 3 if k["dominance_turun"] else 0
    kor = kv["korelasi"]
    b += 2 if btc["di_atas_200"] or (not math.isnan(kor) and kor <= 0.6) else 0
    # --- sektor 15
    e = 0
    if s:
        e += 8 if s["teratas"] else 5 if s["peringkat"] <= max(1, s["dari"] / 2) else 2
        e += (4 if s["rel30"] > 0 else 0) + (3 if s["rel7"] > 0 else 0)
    # --- fundamental 10
    f = max(0, min(10, k["fund"]["skor"]))
    d = {"teknikal": t, "kekuatan_btc": r, "kondisi_btc": b, "sektor": e, "fundamental": f}
    d = {n: round(float(min(v, P.BOBOT[n])), 1) for n, v in d.items()}
    return round(sum(d.values()), 1), d


def syarat_tambahan(k):
    """Syarat per grade. Syarat AA mencakup syarat A, syarat AAA mencakup syarat AA."""
    kv, s, btc, rr = k["kv"], k["sektor"], k["btc"], k["rencana"]["rr"]
    a = [("koin minimal stabil terhadap BTC", kv["stabil"]),
         ("BTC minimal 3% di atas EMA50 harian", btc["gerbang"]),
         ("sektor tidak melemah", bool(s and s["tidak_melemah"])),
         ("untung:rugi minimal 2:1", rr >= P.GRADE["A"]["rr"])]
    aa = [("retest berhasil bertahan", k["jenis"] == "retest"),
          ("koin menguat terhadap BTC", kv["menguat"]),
          ("sektor lebih kuat dari BTC", bool(s and s["kalahkan_btc"])),
          ("untung:rugi minimal 2,5:1", rr >= P.GRADE["AA"]["rr"])]
    aaa = [("breakout di chart harian", k["br"]["tf"] == "1d"),
           ("koin termasuk 20% terkuat vs BTC", kv["terkuat20"]),
           ("BTC di atas EMA200 harian", btc["di_atas_200"]),
           ("sektor termasuk 3 terkuat", bool(s and s["teratas"])),
           ("untung:rugi minimal 3:1", rr >= P.GRADE["AAA"]["rr"])]
    return {"A": a, "AA": a + aa, "AAA": a + aa + aaa}


def tentukan_grade(k):
    """
    Hasil: dict(grade, skor, rincian, risiko, smallcap, catatan). grade None = tidak dikirim.
    Untuk peringkat 101-150, AAA hanya lewat jalur Small Cap; kalau tidak lolos, maksimal AA.
    """
    skor, rincian = hitung_skor(k)
    syarat = syarat_tambahan(k)
    out = {"grade": None, "skor": skor, "rincian": rincian, "risiko": 0.0, "smallcap": False, "catatan": []}
    for g in reversed(P.URUTAN_GRADE):
        kurang = [n for n, ok in syarat[g] if not ok]
        if skor < P.GRADE[g]["skor"]:
            kurang.insert(0, f"skor {skor:g} (butuh {P.GRADE[g]['skor']})")
        if kurang:
            out["catatan"].append(f"Belum {g}: " + ", ".join(kurang))
            continue
        if g == "AAA" and k["rank"] > P.RANK_JALUR_KHUSUS:
            cek = k["smallcap"]() if callable(k.get("smallcap")) else k.get("smallcap") or []
            out["cek_smallcap"] = cek
            tidak = [c["nama"] for c in cek if not c["ok"]]
            if not cek or tidak:
                out["catatan"].append("Belum AAA Small Cap: " + ", ".join(tidak or ["data belum lengkap"]))
                continue
            out.update(grade="AAA", risiko=P.SMALLCAP_RISIKO, smallcap=True)
            return out
        out.update(grade=g, risiko=P.GRADE[g]["risiko"])
        return out
    return out
