"""
SPOT SWING BOT - sinyal beli spot grade A / AA / AAA ke Telegram.

  python bot.py telegram-test       cek Telegram dan cari Chat ID
  python bot.py cek                 cek semua sumber data satu per satu
  python bot.py backtest --hari 730 uji aturan di data historis
  python bot.py jalan               jalan terus, cek tiap 15 menit (laptop)
  python bot.py sekali              satu kali cek (dipakai GitHub Actions)
  python bot.py laporan             kirim laporan harian sekarang
"""
import argparse
import csv
import json
import os
import sys
import time
import traceback
try:
    for _lib in ("numpy", "requests", "PIL"):
        __import__(_lib)
except ImportError as x:
    sys.exit(f"Library '{x.name}' belum terpasang. Jalankan: pip install -r requirements.txt")
import analisa as A
import berita as N
import data as D
import fundamental as F
import gambar as I
import grade as G
import pengaturan as P
import perintah as Q
import pesan as M
import pola as L
import posisi as X

JAM = 3_600_000
HARI = 86_400_000
KOLOM_JURNAL = ["id", "koin", "nama", "sektor", "grade", "smallcap", "skor", "naik_dari", "jenis", "tf", "pola", "waktu",
                "waktu_keluar", "entry", "sl_awal", "tp1", "tp2", "rr", "keluar", "alasan", "risiko", "hasil_r"]


def catat(x):
    print(f"[{M.wib(D.sekarang_ms()):%d/%m %H:%M}] {x}", flush=True)


# ================================================================== penyimpanan
def _path(n):
    return os.path.join(P.FOLDER_DATA, n)


def muat():
    st = {"posisi": [], "berita": [], "scan_ts": 0, "hampir": [], "gerbang": None, "tanggal_laporan": "",
          "darurat_sampai": 0, "kalender": [], "kalender_ts": 0, "buang": [], "buang_ts": 0, "unlock_daftar": [],
          "unlock_ts": 0, "sumber_mati": {}, "bahaya_terkirim": [], "antrean": [], "gagal_sejak": 0, "gagal_dikabari": False,
          "area": [], "tg_offset": 0, "siap": [], "turun": {}}
    if os.path.exists(_path("state.json")):
        with open(_path("state.json"), encoding="utf-8") as f:
            st.update(json.load(f))
    return st


def simpan(st):
    """Tulis hanya kalau isinya berubah, lewat file sementara supaya tidak rusak kalau proses terputus."""
    os.makedirs(P.FOLDER_DATA, exist_ok=True)
    teks = json.dumps(st, ensure_ascii=False, sort_keys=True, indent=0)
    try:
        with open(_path("state.json"), encoding="utf-8") as f:
            if f.read() == teks:
                return False
    except OSError:
        pass
    with open(_path("state.tmp"), "w", encoding="utf-8") as f:
        f.write(teks)
    os.replace(_path("state.tmp"), _path("state.json"))
    return True


def tulis_jurnal(p):
    os.makedirs(P.FOLDER_DATA, exist_ok=True)
    baru = not os.path.exists(_path("jurnal.csv"))
    with open(_path("jurnal.csv"), "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, KOLOM_JURNAL, extrasaction="ignore")
        if baru:
            w.writeheader()
        w.writerow({**p, "hasil_r": round(p["hasil_r"], 4)})


def baca_jurnal():
    try:
        with open(_path("jurnal.csv"), encoding="utf-8") as f:
            out = list(csv.DictReader(f))
    except OSError:
        return []
    for p in out:
        p.update(hasil_r=float(p["hasil_r"]), risiko=float(p["risiko"]), smallcap=p["smallcap"] == "True")
    return out


# ================================================================== antrean pesan
def kabari(st, teks, foto=None, lanjutan=None):
    """Pesan masuk antrean dulu, jadi tidak hilang walaupun Telegram sedang gangguan."""
    now = D.sekarang_ms()
    st["antrean"].append({"teks": teks, "ts": now, **({"foto": foto} if foto else {})})
    if lanjutan:
        st["antrean"].append({"teks": lanjutan, "ts": now, "lanjutan": True})
    kirim_antrean(st)


def kirim_antrean(st):
    while st["antrean"]:
        x = st["antrean"][0]
        telat = D.sekarang_ms() - x["ts"] > JAM and not x.get("lanjutan")
        foto = os.path.join(P.FOLDER_DATA, "gambar", x["foto"]) if x.get("foto") else None
        try:
            M.kirim((f"⏰ <i>Pesan tertunda dari {M.tgl(x['ts'], jam=True)}. Cek harga sekarang dulu.</i>\n" if telat else "") + x["teks"], foto)
        except M.GagalKirim as z:
            catat(f"Telegram gagal ({z}). Pesan disimpan dan dikirim ulang nanti.")
            return False
        st["antrean"].pop(0)
        if foto:
            _hapus_gambar(foto)
        simpan(st)
    return True


def _hapus_gambar(path):
    try:
        os.remove(path)
    except OSError:
        pass


def bersihkan_gambar(st):
    """Hapus gambar yang tidak lagi ditunggu antrean, supaya catatan bot tetap kecil."""
    folder, perlu = os.path.join(P.FOLDER_DATA, "gambar"), {x.get("foto") for x in st["antrean"]}
    if os.path.isdir(folder):
        for f in os.listdir(folder):
            if f not in perlu:
                _hapus_gambar(os.path.join(folder, f))


def buat_gambar(jenis, nama, p, br, d):
    """Hasil: nama file, atau None. Gambar yang gagal dibuat tidak boleh menahan pesannya."""
    try:
        nama = "".join(k if k.isalnum() else "-" for k in nama) + ".png"
        jenis(p, br, d, os.path.join(P.FOLDER_DATA, "gambar", nama))
        return nama
    except Exception as x:
        catat(f"Gambar {p['koin']} gagal dibuat ({type(x).__name__}). Pesan dikirim tanpa gambar.")
        return None


def beri_pola(br, d):
    """Tambahkan nama & bentuk pola. Kalau gagal, sinyalnya tetap jalan tanpa nama pola."""
    try:
        return L.lengkapi(br, d)
    except Exception as x:
        catat(f"Pola tidak terbaca ({type(x).__name__}).")
        ujung = int(d[min(br["i"], len(d) - 1), A.T])
        br.update(pola=L.TANPA_POLA, titik=[], bahu=[], bawah=None,
                  atas=[[int(d[max(0, br["i"] - br["panjang"]), A.T]), br["level"]], [ujung, br["level"]]])
        return br


# ================================================================== berita tiap 15 menit
def cek_berita(st, now):
    semua, hidup, mati = N.ambil_semua()
    for s in hidup:
        st["sumber_mati"].pop(s, None)
    for s in mati:
        st["sumber_mati"].setdefault(s, now)
    ada = {b["id"] for b in st["berita"]}
    pertama = not ada
    for b in sorted(semua, key=lambda b: b["ts"]):
        if b["id"] in ada or b["ts"] < now - 8 * HARI:
            continue
        ada.add(b["id"])
        poin, b["ikon"] = N.nilai_penting(b)
        b["poin"] = poin
        gawat = bool(N.BAHAYA.search(b["judul"]))
        if poin < 4 and not gawat and not (N.PEMICU.search(b["judul"]) and not N.OPINI.search(b["judul"])):
            continue
        st["berita"].append(b)
        if gawat and b["ts"] >= now - (6 * JAM if pertama else 24 * JAM):
            if N.DARURAT.search(b["judul"]) and not N.OPINI.search(b["judul"]):
                st["darurat_sampai"] = max(st["darurat_sampai"], b["ts"] + 24 * JAM)
                kabari(st, M.darurat(b))
            for k in {p["koin"]: p for p in st["posisi"]}.values():
                tanda = f"{k['koin']}:{b['id']}"
                if tanda not in st["bahaya_terkirim"] and N.judul_koin(b["judul"], k["koin"], k["nama"], N.BAHAYA):
                    st["bahaya_terkirim"].append(tanda)
                    kabari(st, M.bahaya_posisi(k, b))
    st["berita"] = [b for b in st["berita"] if b["ts"] >= now - 14 * HARI][-700:]
    st["bahaya_terkirim"] = st["bahaya_terkirim"][-100:]
    return hidup


def perbarui_kalender(st, now):
    if now - st["kalender_ts"] >= 6 * JAM:
        try:
            st["kalender"], st["kalender_ts"] = N.ambil_kalender(), now
            st["sumber_mati"].pop("Kalender ekonomi", None)
        except (D.GagalAmbil, ValueError, TypeError, AttributeError):
            st["sumber_mati"].setdefault("Kalender ekonomi", now)
    kal = st["kalender"] + [c for c in N.fomc_cadangan(now)
                            if not any(N.adalah_fomc(k) and abs(k["ts"] - c["ts"]) < 2 * HARI for k in st["kalender"])]
    return sorted(kal, key=lambda x: x["ts"])


# ================================================================== posisi tiap 15 menit
def pantau_posisi(st, now):
    for p in st["posisi"][:]:
        try:
            c = D.candle(p["simbol"], "15m", 1000, mulai=p["sampai"])
        except D.GagalAmbil as x:
            catat(f"Harga posisi belum bisa diambil: {x}")
            continue
        q = json.loads(json.dumps(p))
        kejadian = X.proses(q, c, A.MS["15m"])
        if now - q["sampai"] > 2 * HARI and not p.get("macet"):
            p["macet"] = True
            kabari(st, f"⚠️ <b>{M.e(p['koin'])}</b>: harga tidak tersedia lebih dari 2 hari. Mungkin perdagangannya dihentikan. Cek di exchange-mu.")
        tanda = [] if "tutup" in kejadian else Q.tanda_posisi(q, c)
        if not kejadian and not tanda:
            # Kalau tidak ada kejadian, catatan cukup diperbarui sesekali agar file tidak terus berubah.
            if q["sampai"] - p["sampai"] >= 4 * JAM or q.get("tanda") != p.get("tanda", {}):
                p.update(q)
            continue
        p.update(q)
        if "tp1" in kejadian:
            kabari(st, M.tp1(p, _periksa(p, st, now)))
        for jenis, px in tanda:
            kabari(st, M.area_beli(p, px) if jenis == "beli" else M.dekat(p, jenis, px))
        if "tutup" in kejadian:
            tulis_jurnal(p)
            st["posisi"].remove(p)
            kabari(st, M.tutup(p))


def _periksa(p, st, now):
    """Titik cek TP1: apakah BTC, kekuatan koin, dan berita masih mendukung? None kalau datanya belum tersedia."""
    try:
        b, d = D.candle("BTCUSDT", "1d", 400), D.candle(p["simbol"], "1d", 400)
        btc = A.kondisi_btc(A.seri_btc(b), len(b) - 1)
        n = min(len(b), len(d))
        r = d[-n:, A.C] / b[-n:, A.C]
        kuat = bool(r[-1] > A.ema(r, 20)[-1] and r[-1] > r[-8])
    except (D.GagalAmbil, IndexError, ValueError):
        return None
    buruk = N.bahaya_untuk(p["koin"], p["nama"], st["berita"], now)
    return [(btc["gerbang"], f"BTC {M.persen(btc['jarak50'] * 100)} dari EMA50 (batas +3%)"),
            (kuat, f"{p['koin']} {M.persen((r[-1] / r[-8] - 1) * 100)} terhadap BTC dalam 7 hari"),
            (not buruk, "Berita: " + (buruk[0]["judul"][:90] if buruk else "tidak ada berita bahaya"))]


def cek_pola_turun(st, now):
    """Pola turun di koin yang sedang dipegang. Dicek tiap candle 4 jam ditutup, tidak tergantung gerbang BTC."""
    milik = {p["koin"]: p for p in st["posisi"]}
    st["turun"] = {k: v for k, v in st["turun"].items() if k in milik}
    empat = A.MS["4h"]
    batas = now // empat * empat
    if now - batas < 60_000:
        return
    for k, p in milik.items():
        t = st["turun"].setdefault(k, {"cek": int(p["waktu"] // empat * empat), "kabar": 0, "level": None})
        if t["cek"] >= batas:
            continue
        ketemu = None
        try:
            for tf in ("1d", "4h"):
                if batas // A.MS[tf] <= t["cek"] // A.MS[tf]:
                    continue                                          # belum ada candle baru di timeframe ini
                d = D.candle(p["simbol"], tf, 500)
                baru = [i for i in range(max(0, len(d) - 3), len(d)) if t["cek"] < d[i, A.T] + A.MS[tf] <= batas]
                for i in reversed(baru):
                    br = L.pola_turun(d[:i + 1], tf)
                    if br and d[-1, A.C] < br["level"]:               # harga sekarang masih di bawah support
                        ketemu = (br, d)
                        break
                if ketemu:
                    break
        except D.GagalAmbil as x:
            catat(f"Pola turun {k} belum bisa dicek: {x}")
            continue
        except Exception as x:
            catat(f"Pola turun {k} dilewati: {type(x).__name__}")
        t["cek"] = batas
        if not ketemu:
            continue
        br, d = ketemu
        if t["level"] and (br["level"] > t["level"] * 0.98 or now - t["kabar"] < HARI):
            continue                                                  # support yang sama tidak diberitahukan dua kali
        t.update(kabar=now, level=br["level"])
        br["harga"] = float(d[-1, A.C])
        kabari(st, M.pola_turun(p, br), buat_gambar(I.peringatan, f"turun-{k}-{now // 1000}", p, br, d))


# ================================================================== scan tiap candle 4 jam ditutup
def _hampir(st, now, koin, alasan):
    st["hampir"] = [x for x in st["hampir"] if x["koin"] != koin and x["ts"] >= now - HARI]
    st["hampir"].append({"koin": koin, "alasan": alasan, "ts": now})


def _daftar_buang(st, now):
    if now - st["buang_ts"] >= 7 * HARI:
        ids, gagal = D.id_kategori_buang()
        st["buang"] = sorted(set(ids) | (set(st["buang"]) if gagal else set()))
        st["buang_ts"] = now if not gagal else now - 6 * HARI
    return st["buang"]


def _daftar_unlock(st, now):
    if now - st["unlock_ts"] >= HARI:
        try:
            st["unlock_daftar"], st["unlock_ts"] = D.daftar_unlock(), now
            st["sumber_mati"].pop("Jadwal unlock", None)
        except D.GagalAmbil:
            st["sumber_mati"].setdefault("Jadwal unlock", now)
    return st["unlock_daftar"]


def pindai(st, now, kalender, sumber_hidup, untuk_laporan=False):
    """
    Analisis penuh. Mengembalikan bahan laporan.
    untuk_laporan=True: tetap menghitung sektor & watchlist walaupun gerbang BTC tertutup.
    """
    batas_4h = now // A.MS["4h"] * A.MS["4h"]                         # waktu tutup candle 4 jam terakhir
    sejak = max(st["scan_ts"], batas_4h - 2 * A.MS["4h"]) if st["scan_ts"] else batas_4h - A.MS["4h"]
    btc1 = D.candle("BTCUSDT", "1d", 1000)
    sb = A.seri_btc(btc1)
    h = len(btc1) - 1
    btc = A.kondisi_btc(sb, h)
    if st["gerbang"] is not None and st["gerbang"] != btc["gerbang"]:
        kabari(st, M.btc_berubah(btc))
    st["gerbang"] = btc["gerbang"]
    hasil = {"btc": btc, "dom": None, "sektor": [], "watchlist": [], "harga": {}}
    if not btc["gerbang"] and not untuk_laporan:
        st["scan_ts"] = batas_4h
        return hasil

    pasar = D.pasar_top()
    harga = D.harga_semua()
    koin = D.petakan_koin(pasar, _daftar_buang(st, now), D.simbol_usdt(), harga)
    dom = hasil["dom"] = D.dominance(pasar)
    hasil["harga"] = {k: harga[x["simbol"]] for k, x in koin.items()}
    harian = D.banyak(lambda k: D.candle(koin[k]["simbol"], "1d", 1000), list(koin))
    harian = {k: d for k, d in harian.items() if len(d) >= 60}
    if len(harian) < 0.8 * len(koin):
        raise D.GagalAmbil(f"candle harian tidak lengkap ({len(harian)}/{len(koin)})")
    peta = D_sektor()
    panel = A.Panel(harian, btc1, peta)
    for k, j in panel.kol.items():
        x = koin[k]
        panel.layak[h, j] &= (x["rank"] <= P.RANK_MAKS and x["volume24"] >= P.VOLUME_HARIAN_MIN
                              and len(harian[k]) >= P.UMUR_LISTING_HARI)
    hasil["sektor"] = panel.sektor_hari(h)
    for k, d in harian.items():
        if koin[k]["rank"] > P.RANK_MAKS:
            br = A.temukan_breakout(d, "1d", len(d) - 1)
            if br:
                hasil["watchlist"].append({"koin": k, "rank": koin[k]["rank"], "volume_x": br[-1]["volume_x"]})
    if not btc["gerbang"]:
        st["scan_ts"] = batas_4h
        return hasil

    calon4 = [k for k in harian if koin[k]["rank"] <= P.RANK_MAKS and (not P.KOIN_TERSEDIA or k in P.KOIN_TERSEDIA)]
    empat = D.banyak(lambda k: D.candle(koin[k]["simbol"], "4h", 500), calon4)
    if len(empat) < 0.8 * len(calon4):
        raise D.GagalAmbil(f"candle 4 jam tidak lengkap ({len(empat)}/{len(calon4)})")
    fomc = N.rem_fomc(kalender, now)
    tahan = ("menunggu keputusan The Fed (" + M.tgl(fomc["ts"], jam=True) + ")" if fomc else
             "berita darurat pasar, sinyal ditahan 24 jam" if now < st["darurat_sampai"] else
             "sumber berita hidup kurang dari 2" if len(sumber_hidup) < P.SUMBER_BERITA_MIN else "")
    lolos, bersiap = [], []
    st["siap"] = [x for x in st["siap"] if now - x["ts"] < P.SIAP_ULANG_HARI * HARI]
    for k in calon4:
        if k not in empat or len(empat[k]) < 200:
            continue
        try:
            bersiap += _bersiap(st, k, koin[k], harian[k], empat[k], panel, h, peta, harga[koin[k]["simbol"]])
            lolos += _nilai_koin(st, now, k, koin[k], harian[k], empat[k], panel, h, btc, dom, harga[koin[k]["simbol"]],
                                 kalender, tahan, sejak, batas_4h)
        except Exception as x:                                        # satu koin bermasalah tidak menghentikan yang lain
            catat(f"Analisis {k} dilewati: {type(x).__name__}")
    lolos.sort(key=lambda z: (-P.URUTAN_GRADE.index(z[3]["grade"]), -z[3]["skor"], z[0]))
    for k, x, c, g in lolos:
        ok, kenapa, lama = X.boleh_masuk(st["posisi"], k, g["grade"], peta.get(k), g["smallcap"], btc["di_atas_200"])
        if not ok:
            if "sudah ada di posisi" not in kenapa:
                _hampir(st, now, k, f"grade {g['grade']} skor {g['skor']:g}, tapi {kenapa}")
            continue
        p = X.buat_posisi(k, x["nama"], peta.get(k), g, c["rencana"], c["br"], c["jenis"], now, lama)
        p["simbol"] = x["simbol"]
        p["maks_beli"] = float(A.entry_maks(p["sl_struktur"], p["sl"], p["tp2"], P.GRADE[g["grade"]]["rr"]))
        p["bawah"] = float(max(p["sl_struktur"], min(p["level"], p["entry"])))
        st["posisi"].append(p)
        st["siap"] = [s for s in st["siap"] if s["koin"] != k]
        teks, lanjutan = M.sinyal(p, c, g)
        kabari(st, teks, buat_gambar(I.sinyal, p["id"], p, c["br"], (harian if c["br"]["tf"] == "1d" else empat)[k]), lanjutan)
    # Peringatan "bersiap": paling siap dulu, dibatasi supaya tidak membanjiri Telegram.
    aktif = {p["koin"] for p in st["posisi"]}
    sisa = P.SIAP_MAKS_PER_HARI - sum(now - x["ts"] < HARI for x in st["siap"])
    bersiap = sorted((x for x in bersiap if x["koin"] not in aktif),
                     key=lambda x: (-x["siap"]["bos"], -x["persentil"], x["koin"]))[:max(0, min(P.SIAP_MAKS_PER_SCAN, sisa))]
    if bersiap:
        st["siap"] += [{"koin": x["koin"], "level": x["siap"]["level"], "ts": now, "kabar": False} for x in bersiap]
        kabari(st, M.siap(bersiap))
    st["scan_ts"] = batas_4h
    return hasil


def _bersiap(st, k, x, d1, h4, panel, h, peta, px):
    """Koin yang sudah triple tap dan mulai break structure, tapi belum breakout."""
    kv, s = panel.koin_vs_btc(k, h), panel.info_sektor(k, h)
    if not panel.layak[h, panel.kol[k]] or not kv or not kv["stabil"] or not s or not s["tidak_melemah"]:
        return []
    for tf, d in (("1d", d1), ("4h", h4)):
        r = A.siap_breakout(d, tf, h4)
        if r and px <= r["level"] and not any(y["koin"] == k and abs(y["level"] / r["level"] - 1) < 0.02 for y in st["siap"]):
            return [{"koin": k, "nama": x["nama"], "rank": x["rank"], "sektor": peta.get(k), "harga": px, "siap": beri_pola(r, d),
                     "persentil": kv["persentil"]}]
    return []


def _tolak(st, now, k, br, jenis, alasan):
    """Kalau koin yang pernah diperingatkan "bersiap" akhirnya breakout tapi tidak lolos, jelaskan alasannya sekali."""
    for y in st["siap"]:
        if y["koin"] == k and not y["kabar"] and jenis == "breakout" and br["close"] > y["level"]:
            y["kabar"] = True
            kabari(st, M.siap_gagal(k, br, alasan))
            break


def _nilai_koin(st, now, k, x, d1, h4, panel, h, btc, dom, entry, kalender, tahan, sejak, batas_4h):
    """Nilai semua pemicu baru pada satu koin. Hasil: daftar (koin, data, konteks, grade) yang lolos."""
    lolos = []
    a4, a1 = A.atr(h4), A.atr(d1)
    for br, jenis, i4, rendah in _pemicu(d1, h4, a4, sejak, batas_4h):
        kv = panel.koin_vs_btc(k, h)
        ren = A.buat_rencana(entry, br, jenis, rendah, a4[i4], a1[-1], d1)
        if kv is None or ren is None or entry < br["level"] - P.RETEST_GAGAL_ATR[br["tf"]] * a4[i4]:
            continue                                                  # data kurang, atau harga sudah jatuh lagi
        e50, e200 = A.ema(d1[:, A.C], 50)[-1], A.ema(d1[:, A.C], 200)[-1]
        c = {"br": br, "jenis": jenis, "rencana": ren, "kv": kv, "btc": btc, "rank": x["rank"],
             "sektor": panel.info_sektor(k, h), "dom": dom,
             "dominance_turun": bool(dom and dom["sekarang"] < dom["lalu"]),
             "tren": {"di_atas_e50": bool(entry > e50), "e50_di_atas_e200": bool(e50 > e200)},
             "naik7": float(entry / d1[-8, A.C] - 1),
             "volume24": x["volume24"], "umur_hari": len(d1), "fund": {"skor": 10}, "smallcap": []}
        gagal, g = G.syarat_wajib(c), G.tentukan_grade(c)
        if gagal or not g["grade"]:
            _tolak(st, now, k, br, jenis, "; ".join(gagal) or g["catatan"][-1])
            continue
        # Baru di tahap ini data fundamental, unlock, dan berita koin diambil.
        f = F.analisis(x, _daftar_unlock(st, now), now)
        c.update(fund=f, unlock=f["unlock"], berita_bahaya=N.bahaya_untuk(k, x["nama"], st["berita"], now),
                 agenda=[a for a in kalender if now <= a["ts"] <= now + 7 * HARI],
                 smallcap=lambda f=f: F.cek_smallcap(x, f, st["berita"], now))
        g = G.tentukan_grade(c)
        gagal = G.syarat_wajib(c)
        if g["grade"] and not gagal and not tahan:
            beri_pola(br, d1 if br["tf"] == "1d" else h4)
            lolos.append((k, x, c, g))
            continue
        alasan = (g["catatan"][-1] if not g["grade"] else f"skor {g['skor']:g}, tapi " + "; ".join(gagal) if gagal else
                  f"grade {g['grade']}, tapi {tahan}")
        _hampir(st, now, k, alasan)
        _tolak(st, now, k, br, jenis, alasan)
    return lolos


def _pemicu(d1, h4, a4, sejak, sampai):
    """Breakout atau retest yang candle-nya ditutup setelah scan terakhir."""
    out = []
    for tf, d, mundur in (("1d", d1, 12), ("4h", h4, P.RETEST_MAKS_CANDLE + 2)):
        for br in A.temukan_breakout(d, tf, max(0, len(d) - mundur)):
            if sejak < br["waktu_tutup"] <= sampai:
                i4 = int(A.np.searchsorted(h4[:, 0], br["waktu_tutup"])) - 1
                out.append((br, "breakout", i4, None))
            status, j, rendah = A.cek_retest(h4, a4, br)
            if status == "bertahan" and sejak < h4[j, 0] + A.MS["4h"] <= sampai:
                out.append((br, "retest", j, rendah))
    return out


def D_sektor():
    with open(os.path.join(P.FOLDER, "sektor.json"), encoding="utf-8") as f:
        return json.load(f)


# ================================================================== laporan
def susun_laporan(st, now, bahan, kalender, mingguan):
    rentang = 7 * HARI if mingguan else HARI
    pilih = sorted([b for b in st["berita"] if b["ts"] >= now - rentang and b.get("poin", 0) >= 4],
                   key=lambda b: (-b["poin"], -b["ts"]))[:10 if mingguan else 7]
    return {"now": now, **bahan, "aktif": st["posisi"], "jurnal": baca_jurnal(), "statistik": X.statistik, "area": st["area"],
            "hampir": [x for x in st["hampir"] if x["ts"] >= now - HARI], "berita": pilih,
            "agenda": [a for a in kalender if now <= a["ts"] <= now + (7 * HARI if mingguan else 2 * HARI)],
            "masalah": [s for s, t in st["sumber_mati"].items() if now - t >= 12 * JAM]}


# ================================================================== satu putaran (tiap 15 menit)
def putaran(paksa_laporan=False):
    now = D.sekarang_ms()
    st = muat()
    masalah = []
    try:
        kirim_antrean(st)
        bersihkan_gambar(st)
        Q.jalankan(st, now, kabari, tulis_jurnal)
        Q.pantau_area(st, now, kabari)
        hidup = cek_berita(st, now)
        kalender = perbarui_kalender(st, now)
        pantau_posisi(st, now)
        cek_pola_turun(st, now)
        w = M.wib(now)
        hari_ini = f"{w:%Y-%m-%d}"
        waktunya = paksa_laporan or (w.hour >= P.JAM_LAPORAN_WIB and st["tanggal_laporan"] != hari_ini)
        batas = now // A.MS["4h"] * A.MS["4h"]
        # Beri jeda 1 menit setelah candle ditutup supaya data exchange sudah final.
        if waktunya or (st["scan_ts"] < batas and now - batas >= 60_000):
            bahan = pindai(st, now, kalender, hidup, untuk_laporan=waktunya)
            if waktunya:
                mingguan = w.weekday() == P.HARI_LAPORAN_MINGGUAN and st["tanggal_laporan"] != hari_ini
                st["tanggal_laporan"] = hari_ini
                kabari(st, M.laporan(susun_laporan(st, now, bahan, kalender, mingguan), mingguan))
                st["hampir"] = [x for x in st["hampir"] if x["ts"] >= now - HARI]
    except D.GagalAmbil as x:
        masalah.append(str(x))
        catat(f"Data belum lengkap, dicoba lagi di putaran berikutnya. {x}")
        st["gagal_sejak"] = st["gagal_sejak"] or now
        if now - st["gagal_sejak"] >= 6 * JAM and not st["gagal_dikabari"]:
            st["gagal_dikabari"] = True
            kabari(st, "🔧 <b>Bot belum bisa menganalisis sejak " + M.tgl(st["gagal_sejak"], jam=True) + "</b>\nSumber data bermasalah: "
                   + M.e(x) + "\nTidak ada sinyal baru sampai pulih. Jalankan perintah <code>cek</code> untuk melihat detailnya.")
    else:
        if st["gagal_dikabari"]:
            kabari(st, "✅ <b>Sumber data pulih.</b> Bot kembali menganalisis.")
        st["gagal_sejak"], st["gagal_dikabari"] = 0, False
    finally:
        berubah = simpan(st)
    catat(f"Selesai. Posisi aktif: {len(st['posisi'])}, gerbang BTC: "
          f"{'terbuka' if st['gerbang'] else 'tertutup' if st['gerbang'] is False else 'belum dicek'}, catatan {'diperbarui' if berubah else 'tetap'}.")
    return not masalah


def jalan():
    catat(f"Bot berjalan, cek tiap {P.INTERVAL_MENIT} menit. Tekan Ctrl+C untuk berhenti.")
    while True:
        try:
            putaran()
        except Exception as x:                                        # satu putaran gagal tidak boleh mematikan bot
            catat(f"Putaran gagal: {type(x).__name__}")
            traceback.print_exc()
        langkah = P.INTERVAL_MENIT * 60
        berikut = time.time() + langkah - (time.time() - 90) % langkah    # 1,5 menit setelah candle 15 menit ditutup
        while (sisa := berikut - time.time()) > 1:                        # sambil menunggu, perintah Telegram dijawab langsung
            try:
                st = muat()
                hidup = Q.jalankan(st, D.sekarang_ms(), kabari, tulis_jurnal, tunggu=int(min(25, sisa)))
                simpan(st)
            except Exception as x:
                catat(f"Perintah Telegram gagal diproses: {type(x).__name__}")
                hidup = False
            if not hidup:
                time.sleep(min(15, max(1, berikut - time.time())))


# ================================================================== perintah bantu
def telegram_test():
    if not P.TELEGRAM_BOT_TOKEN:
        print("TELEGRAM_BOT_TOKEN belum diisi.")
        return False
    kode, x = M._api("getMe", {})
    if kode != 200:
        print(f"Token ditolak Telegram ({x.get('description')}). Salin ulang token dari @BotFather.")
        return False
    print(f"Token benar. Nama bot: @{x['result']['username']}")
    if P.TELEGRAM_CHAT_ID:
        M._api("setMyCommands", {"commands": [{"command": k, "description": v} for k, v in (
            ("pantau", "Pantau area harga, contoh: /pantau SOL 120 125"), ("daftar", "Lihat area pantauan"),
            ("hapus", "Hapus area, contoh: /hapus SOL"), ("posisi", "Lihat posisi aktif"),
            ("bep", "SL ke harga beli, contoh: /bep SOL"), ("tutup", "Tutup catatan posisi, contoh: /tutup SOL"),
            ("bantuan", "Cara memakai bot"))]})
        M.kirim("✅ <b>Spot Swing Bot terhubung.</b>\nSinyal dan laporan akan dikirim ke chat ini. Ketik /bantuan untuk melihat perintahnya.")
        foto = _path("gambar/contoh.png")
        I.contoh(foto)
        M.kirim("🖼 <b>Contoh gambar sinyal.</b> Ini hanya tes, bukan sinyal beli.", foto)
        _hapus_gambar(foto)
        print("Pesan tes dan contoh gambar terkirim. Cek Telegram-mu.")
        return True
    _, x = M._api("getUpdates", {})
    chat = {}
    for u in x.get("result") or []:
        c = (u.get("message") or u.get("channel_post") or u.get("my_chat_member") or {}).get("chat")
        if c:
            chat[c["id"]] = c.get("title") or c.get("first_name") or ""
    if chat:
        print("Salin salah satu Chat ID ini ke TELEGRAM_CHAT_ID:")
        for i, n in chat.items():
            print(f"  {i}   ({n})")
    else:
        print("Belum ada chat. Buka bot-mu di Telegram, tekan START, kirim 'halo', lalu jalankan perintah ini lagi.")
    return bool(chat)


def cek():
    """Uji semua sumber data sungguhan. Yang bertanda WAJIB harus OK."""
    buruk = []

    def uji(nama, wajib, f):
        try:
            print(f"  OK     {nama}: {f()}")
        except Exception as x:
            print(f"  GAGAL  {nama}{' (WAJIB)' if wajib else ''}: {x if isinstance(x, D.GagalAmbil) else type(x).__name__}")
            if wajib:
                buruk.append(nama)
    print("Mengecek sumber data...")

    def gambar():
        I.contoh(_path("gambar/contoh.png"))
        _hapus_gambar(_path("gambar/contoh.png"))
        return "bisa dibuat"
    uji("Gambar sinyal", True, gambar)
    uji("Binance candle", True, lambda: f"BTC {M.harga(D.candle('BTCUSDT', '1d', 5)[-1, 4])} ({D._host[0]})")
    uji("Binance daftar koin", True, lambda: f"{len(D.simbol_usdt())} pasangan USDT")

    def cg():
        x = D.petakan_koin(D.pasar_top(), [], D.simbol_usdt(), D.harga_semua())
        return f"{sum(k['rank'] <= P.RANK_MAKS for k in x.values())} koin top {P.RANK_MAKS} tersedia di Binance"
    uji("CoinGecko" + ("" if P.COINGECKO_API_KEY else " (tanpa kunci, lebih lambat)"), True, cg)
    uji("CoinGecko kategori", False, lambda: f"{len(D.id_kategori_buang()[0])} stablecoin/wrapped dikenali")

    def unlock():
        x = D.unlock_30_hari("arbitrum", "Arbitrum", 1e10, 1e10, D.daftar_unlock())
        if x["sumber"] != "DefiLlama":
            raise D.GagalAmbil("data contoh (ARB) tidak terbaca")
        return "contoh ARB terbaca"
    uji("DefiLlama jadwal unlock", True, unlock)
    uji("DefiLlama fee", False, lambda: f"contoh AAVE {len(D.fee_protokol('aave', 'Aave')['seri'])} hari")
    uji("DefiLlama chain", False, lambda: f"contoh Solana TVL {len(D.tvl_chain(D.jaringan('solana')['name']))} hari")
    uji("Kalender ekonomi", False, lambda: f"{len(N.ambil_kalender())} agenda AS berdampak tinggi minggu ini")
    _, hidup, mati = N.ambil_semua()
    print(f"  {'OK    ' if len(hidup) >= P.SUMBER_BERITA_MIN else 'GAGAL '} Berita: hidup {', '.join(hidup) or '-'}"
          + (f" | mati {', '.join(mati)}" if mati else ""))
    if len(hidup) < P.SUMBER_BERITA_MIN:
        buruk.append("Berita")
    print("\nSemua sumber wajib berfungsi. Bot siap dijalankan." if not buruk else
          f"\nBelum siap. Sumber wajib yang gagal: {', '.join(buruk)}. Lihat bagian 'Kalau ada masalah' di PANDUAN.md.")
    return not buruk


def backtest(hari):
    import backtest as B
    now = D.sekarang_ms()
    mulai = now - hari * HARI
    awal = mulai - 260 * HARI                                         # pemanasan EMA200 & umur listing
    simbol = {D.bersih_nama(b): s for b, s in D.simbol_usdt(termasuk_delisting=True).items()
              if b not in P_BUANG_BACKTEST and D.bersih_nama(b) not in D.STABIL_MANUAL
              and (b in ("JUP", "SYRUP") or not b.endswith(("UP", "DOWN", "BULL", "BEAR")))}
    catat(f"Mengunduh candle {len(simbol)} koin (termasuk yang sudah delisting). Pertama kali bisa 15-30 menit.")
    gudang = _path("cache_backtest")
    os.makedirs(gudang, exist_ok=True)
    selesai = [0]

    def unduh(k):
        f = os.path.join(gudang, f"{k}_{hari}_{M.wib(now):%Y%m%d}.npz")
        if os.path.exists(f):
            with A.np.load(f) as z:
                x = {"1d": z["d1"], "4h": z["h4"]}
        else:
            d1 = D.candle_panjang(simbol[k], "1d", awal, now)
            h4 = D.candle_panjang(simbol[k], "4h", awal, now) if len(d1) >= 60 else A.np.empty((0, 6))
            A.np.savez_compressed(f, d1=d1, h4=h4)
            x = {"1d": d1, "4h": h4}
        selesai[0] += 1
        if selesai[0] % 50 == 0:
            catat(f"{selesai[0]}/{len(simbol)} koin")
        return x
    semua = D.banyak(unduh, list(simbol), 6)
    if "BTC" not in semua:
        raise D.GagalAmbil("data BTC tidak lengkap")
    lama = P.VOLUME_HARIAN_MIN
    P.VOLUME_HARIAN_MIN = lama * P.BACKTEST_PORSI_BINANCE
    try:
        h = B.jalankan(semua, D_sektor(), mulai, now)
    finally:
        P.VOLUME_HARIAN_MIN = lama
    teks = B.ringkasan(h)
    B.simpan_csv(h["posisi"], _path("hasil_backtest.csv"))
    with open(_path("ringkasan_backtest.txt"), "w", encoding="utf-8") as f:
        f.write(teks + "\n")
    print("\n" + teks + f"\n\nDetail tiap posisi: {_path('hasil_backtest.csv')}")


P_BUANG_BACKTEST = {"EUR", "GBP", "AUD", "TRY", "BRL", "BIDR", "IDRT", "UAH", "RUB", "NGN", "DAI", "UST", "SUSD", "PAX",
                    "USDS", "USDSB", "BKRW", "BCHABC", "BCHSV", "VEN"}


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("perintah", choices=["telegram-test", "cek", "backtest", "jalan", "sekali", "laporan"])
    a.add_argument("--hari", type=int, default=730, help="panjang backtest dalam hari (bawaan 730)")
    x = a.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if x.perintah in ("jalan", "sekali", "laporan") and not (P.TELEGRAM_BOT_TOKEN and P.TELEGRAM_CHAT_ID):
        print("TELEGRAM_BOT_TOKEN atau TELEGRAM_CHAT_ID belum diisi. Lihat PANDUAN.md bagian Telegram.")
        return 1
    try:
        ok = {"telegram-test": telegram_test, "cek": cek, "jalan": jalan, "sekali": lambda: putaran() or True,
              "laporan": lambda: putaran(True), "backtest": lambda: backtest(x.hari) or True}[x.perintah]()
    except KeyboardInterrupt:
        print("\nBot dihentikan.")
        return 0
    except (M.GagalKirim, D.GagalAmbil) as z:
        print(f"Gagal: {z}")
        return 1
    return 0 if ok is not False else 1


if __name__ == "__main__":
    sys.exit(main())
