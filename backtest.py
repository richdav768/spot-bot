"""
BACKTEST: menjalankan aturan yang sama dengan bot live pada data historis, urut waktu, tanpa melihat ke depan.

Yang diuji       : gerbang BTC, breakout, retest, kekuatan vs BTC, sektor, SL/TP, batas posisi, aturan keluar.
Yang TIDAK diuji : fundamental, unlock, berita, dan jalur Small Cap (data masa lalunya tidak tersedia gratis).
                   Skor fundamental dianggap netral (5 dari 10).
Daftar koin      : top 150 berdasarkan volume rata-rata 30 hari PADA MASA ITU, termasuk koin yang sudah
                   delisting, supaya hasilnya tidak dipercantik oleh koin yang bertahan saja.
"""
import csv
import os
from datetime import datetime, timezone
import numpy as np
import analisa as A
import grade as G
import pola as L
import posisi as X
import pengaturan as P

FUND_NETRAL = {"skor": 5}


def _tgl(ms):
    return datetime.fromtimestamp(ms / 1000, timezone.utc).strftime("%Y-%m-%d %H:%M")


def semesta_masa_itu(harian, hari):
    """Matriks layak[hari, koin]: peringkat volume 30 hari <= 150, volume >= $20 juta, umur >= 180 hari."""
    koin = sorted(harian)
    n = len(hari)
    vol, umur = np.full((n, len(koin)), np.nan), np.zeros((n, len(koin)), int)
    for j, k in enumerate(koin):
        d = harian[k]
        pos = np.searchsorted(hari, d[:, 0].astype(np.int64))
        ok = (pos < n) & (hari[np.minimum(pos, n - 1)] == d[:, 0].astype(np.int64))
        vol[pos[ok], j] = d[ok, 5]
        umur[pos[ok], j] = np.arange(1, len(d) + 1)[ok]
    isi = np.isfinite(vol)
    cs = np.vstack([np.zeros(len(koin)), np.cumsum(np.nan_to_num(vol), axis=0)])
    rata = np.full_like(vol, np.nan)
    rata[29:] = (cs[30:] - cs[:-30]) / 30
    rata[~isi] = np.nan
    urut = np.argsort(np.argsort(-np.nan_to_num(rata, nan=-1), axis=1), axis=1) + 1
    layak = isi & (urut <= P.RANK_MAKS) & (umur >= P.UMUR_LISTING_HARI) & (vol >= P.VOLUME_HARIAN_MIN)
    return layak, vol, umur, urut


def jalankan(data, sektor, mulai_ms=None, akhir_ms=None, anggota_min=P.SEKTOR_ANGGOTA_MIN, cetak=print):
    """data = {koin: {"1d": array, "4h": array}} dan wajib ada "BTC"."""
    btc1 = data["BTC"]["1d"]
    sb = A.seri_btc(btc1)
    harian = {k: x["1d"] for k, x in data.items() if k != "BTC" and len(x["1d"]) >= 60 and len(x["4h"]) >= 200}
    hari = btc1[:, 0].astype(np.int64)
    layak, vol, umur, urut = semesta_masa_itu(harian, hari)
    panel = A.Panel(harian, btc1, sektor, layak, anggota_min)

    # 1. kumpulkan semua pemicu (breakout & retest) lintas koin
    pemicu, siap = [], {}
    for k in harian:
        d1, h4 = data[k]["1d"], data[k]["4h"]
        s = siap[k] = {"a1": A.atr(d1), "a4": A.atr(h4), "e50": A.ema(d1[:, 4], 50), "e200": A.ema(d1[:, 4], 200)}
        for tf, d in (("1d", d1), ("4h", h4)):
            for br in A.temukan_breakout(d, tf):
                i4 = int(np.searchsorted(h4[:, 0], br["waktu_tutup"])) - 1
                if i4 < 20:
                    continue
                pemicu.append((br["waktu_tutup"], k, "breakout", br, i4, None))
                st, j, rendah = A.cek_retest(h4, s["a4"], br)
                if st == "bertahan":
                    pemicu.append((int(h4[j, 0]) + A.MS["4h"], k, "retest", br, j, rendah))
    pemicu.sort(key=lambda x: (x[0], x[1]))
    mulai_ms = mulai_ms or int(hari[0]) + 200 * 86_400_000
    akhir_ms = akhir_ms or int(hari[-1]) + 86_400_000
    pemicu = [p for p in pemicu if mulai_ms <= p[0] <= akhir_ms]

    aktif, selesai = [], []
    saring = {"pemicu": len(pemicu), "gagal syarat wajib": 0, "skor/syarat grade kurang": 0, "kuota penuh": 0,
              "sinyal": 0}

    def majukan(t):
        for p in aktif[:]:
            h4 = data[p["koin"]]["4h"]
            a, b = np.searchsorted(h4[:, 0], [p["sampai"], t])
            X.proses(p, h4[a:b], A.MS["4h"])
            if p["sisa"] > 0 and b >= len(h4) and t > h4[-1, 0] + 2 * A.MS["4h"]:
                X._tutup(p, h4[-1, 4], int(h4[-1, 0]) + A.MS["4h"], "Koin delisting")
            if p["sisa"] <= 0:
                aktif.remove(p)
                selesai.append(p)

    i = 0
    while i < len(pemicu):
        t = pemicu[i][0]
        majukan(t)
        h = int(np.searchsorted(hari, t - 86_400_000, side="right")) - 1   # candle harian terakhir yang ditutup
        calon = []
        while i < len(pemicu) and pemicu[i][0] == t:
            _, k, jenis, br, i4, rendah = pemicu[i]
            i += 1
            j = panel.kol[k]
            if h < 60 or not layak[h, j]:
                saring["gagal syarat wajib"] += 1
                continue
            btc, kv = A.kondisi_btc(sb, h), panel.koin_vs_btc(k, h)
            if kv is None:
                saring["gagal syarat wajib"] += 1
                continue
            d1, h4, s = data[k]["1d"], data[k]["4h"], siap[k]
            hk = int(np.searchsorted(d1[:, 0], hari[h], side="right")) - 1
            entry = float(h4[i4, 4]) * (1 + P.SELIP_PERSEN / 100)
            ren = A.buat_rencana(entry, br, jenis, rendah, s["a4"][i4], s["a1"][hk], d1[:hk + 1])
            if ren is None:
                saring["gagal syarat wajib"] += 1
                continue
            ctx = {"br": br, "jenis": jenis, "rencana": ren, "kv": kv, "btc": btc, "rank": 1,
                   "sektor": panel.info_sektor(k, h), "dominance_turun": panel.altcoin_menguat(h) > 0,
                   "tren": {"di_atas_e50": bool(entry > s["e50"][hk]),
                            "e50_di_atas_e200": bool(s["e50"][hk] > s["e200"][hk])},
                   "rank_volume": int(urut[h, j]), "volume24": vol[h, j], "umur_hari": umur[h, j], "fund": FUND_NETRAL}
            if G.syarat_wajib(ctx):
                saring["gagal syarat wajib"] += 1
                continue
            g = G.tentukan_grade(ctx)
            if not g["grade"]:
                saring["skor/syarat grade kurang"] += 1
                continue
            L.lengkapi(br, data[k][br["tf"]])
            calon.append((k, g, ren, br, jenis, btc))
        calon.sort(key=lambda c: (-P.URUTAN_GRADE.index(c[1]["grade"]), -c[1]["skor"], c[0]))
        for k, g, ren, br, jenis, btc in calon:
            ok, _, lama = X.boleh_masuk(aktif, k, g["grade"], sektor.get(k), False, btc["di_atas_200"])
            if not ok:
                saring["kuota penuh"] += 1
                continue
            aktif.append(X.buat_posisi(k, k, sektor.get(k), g, ren, br, jenis, t, lama))
            saring["sinyal"] += 1
    majukan(akhir_ms)
    tutup = sorted(selesai, key=lambda p: p["waktu_keluar"])
    # posisi yang belum tutup di akhir data dilaporkan terpisah, tidak ikut statistik
    return {"posisi": tutup, "terbuka": aktif, "saring": saring, "mulai": mulai_ms, "akhir": akhir_ms, "btc": sb, "hari": hari}


def drawdown(posisi, modal=100.0):
    """Modal majemuk berdasarkan risiko per posisi."""
    puncak, turun, m = modal, 0.0, modal
    for p in posisi:
        m *= 1 + p["hasil_r"] * p["risiko"] / 100
        puncak = max(puncak, m)
        turun = max(turun, (puncak - m) / puncak * 100)
    return m / modal * 100 - 100, turun


def ringkasan(h):
    s = h["saring"]
    b = [f"Periode {_tgl(h['mulai'])[:10]} s/d {_tgl(h['akhir'])[:10]}",
         f"Pemicu teknikal {s['pemicu']} -> gagal syarat wajib {s['gagal syarat wajib']}, "
         f"grade kurang {s['skor/syarat grade kurang']}, kuota penuh {s['kuota penuh']}, sinyal {s['sinyal']}", "",
         f"{'Grade':<7}{'Jumlah':>7}{'Menang':>9}{'Rata2 R':>9}{'PF':>7}{'Total R':>9}"]
    for g in P.URUTAN_GRADE + ["SEMUA"]:
        x = X.statistik([p for p in h["posisi"] if g in ("SEMUA", p["grade"])])
        b.append(f"{g:<7}{x['n']:>7}{x['menang']:>8.1f}%{x['rata_r']:>9.2f}{x['pf']:>7.2f}{x['total_r']:>9.1f}")
    naik, dd = drawdown(h["posisi"])
    a, z = np.searchsorted(h["hari"], [h["mulai"], h["akhir"] - 86_400_000])
    c = h["btc"]["c"]
    z = min(z, len(c) - 1)
    b += ["", f"Modal: {naik:+.1f}% dengan penurunan terdalam {dd:.1f}% (risiko 0,5-1% per posisi, biaya termasuk)",
          f"Pembanding, beli & simpan BTC: {(c[z] / c[a] - 1) * 100:+.1f}%"]
    kurang = [g for g in P.URUTAN_GRADE
              if sum(p["grade"] == g for p in h["posisi"]) < P.SINYAL_MIN_PER_GRADE]
    if kurang:
        b.append(f"Catatan: grade {', '.join(kurang)} belum mencapai {P.SINYAL_MIN_PER_GRADE} sinyal, "
                 "jadi angkanya belum bisa dijadikan pegangan.")
    return "\n".join(b)


def simpan_csv(posisi, path):
    kol = ["koin", "sektor", "grade", "skor", "naik_dari", "jenis", "tf", "pola", "masuk", "keluar_tgl", "entry",
           "sl_awal", "tp1", "tp2", "rr", "keluar", "alasan", "risiko", "hasil_r"]
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, kol, extrasaction="ignore")
        w.writeheader()
        for p in posisi:
            w.writerow({**p, "masuk": _tgl(p["waktu"]), "keluar_tgl": _tgl(p["waktu_keluar"]),
                        "hasil_r": round(p["hasil_r"], 3)})
