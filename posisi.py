"""
ATURAN POSISI [ACC]: batas posisi & sektor, naik grade, SL, ambil untung bertahap, jual kalau diam.
Dipakai bersama oleh bot live dan backtest.
"""
import pengaturan as P

HARI_MS = 86_400_000


def _urut(g):
    return P.URUTAN_GRADE.index(g)


def boleh_masuk(aktif, koin, grade, sektor, smallcap, btc_kuat):
    """Hasil: (boleh, alasan, posisi_lama). posisi_lama terisi kalau ini kenaikan grade."""
    milik = [p for p in aktif if p["koin"] == koin]
    if milik:
        tertinggi = max(milik, key=lambda p: _urut(p["grade"]))
        if _urut(grade) <= _urut(tertinggi["grade"]):
            return False, "koin ini sudah ada di posisi aktif", None
        if smallcap and any(p["smallcap"] for p in aktif):
            return False, "sudah ada 1 posisi Small Cap", None
        return True, "naik grade", tertinggi
    mode = "kuat" if btc_kuat else "biasa"
    koin_aktif = {p["koin"]: p["sektor"] for p in aktif}
    if len(koin_aktif) >= P.POSISI_MAKS[mode]:
        return False, f"kuota {P.POSISI_MAKS[mode]} posisi sudah penuh", None
    if sum(1 for s in koin_aktif.values() if s == sektor) >= P.PER_SEKTOR_MAKS[mode]:
        return False, f"kuota sektor {sektor} sudah penuh", None
    if smallcap and sum(p["smallcap"] for p in aktif) >= P.SMALLCAP_POSISI_MAKS:
        return False, "sudah ada 1 posisi Small Cap", None
    return True, "", None


def buat_posisi(koin, nama, sektor, g, rencana, br, jenis, waktu_ms, lama=None):
    """risiko = tambahan risiko posisi ini. risiko_total = total untuk koin tersebut."""
    total = g["risiko"]
    tambah = max(0.0, round(total - lama["risiko_total"], 4)) if lama else total
    return {"id": f"{koin}-{int(waktu_ms // 1000)}-{g['grade']}", "koin": koin, "nama": nama, "sektor": sektor,
            "grade": g["grade"], "smallcap": g["smallcap"], "skor": g["skor"], "jenis": jenis,
            "tf": br["tf"], "pola": br["pola"], "level": rencana["level"],
            "entry": rencana["entry"], "sl": rencana["sl"], "sl_awal": rencana["sl"],
            "tp1": rencana["tp1"], "tp2": rencana["tp2"], "rr": round(rencana["rr_nyata"], 2),
            "sl_struktur": rencana["sl_struktur"], "atr": rencana["atr"],
            "risiko": tambah, "risiko_total": max(total, lama["risiko_total"]) if lama else total,
            "waktu": int(waktu_ms), "sampai": int(waktu_ms), "sisa": 1.0, "tp1_kena": False,
            "tertinggi": rencana["entry"], "hasil_r": 0.0, "naik_dari": lama["grade"] if lama else None}


def _jual(p, porsi, harga):
    b = P.BIAYA_PERSEN / 100
    p["hasil_r"] += porsi * (harga * (1 - b) - p["entry"] * (1 + b)) / (p["entry"] - p["sl_awal"])
    p["sisa"] = round(p["sisa"] - porsi, 6)


def _tutup(p, harga, waktu, alasan):
    _jual(p, p["sisa"], harga)
    p.update(sisa=0.0, keluar=float(harga), waktu_keluar=int(waktu), alasan=alasan)


def proses(p, candle, durasi_ms):
    """
    Jalankan aturan keluar pada candle yang sudah ditutup (kolom seperti analisa.py).
    Kalau SL dan TP tersentuh di candle yang sama, dianggap kena SL dulu (konservatif).
    Mengembalikan daftar kejadian: "tp1", "tutup".
    """
    kejadian = []
    for c in candle:
        t, o, h, l, tutup = c[0], c[1], c[2], c[3], c[4]
        if t < p["sampai"] or p["sisa"] <= 0:
            continue
        selesai = t + durasi_ms
        if l <= p["sl"]:
            _tutup(p, min(p["sl"], o), selesai, "SL di harga entry (setelah TP1)" if p["tp1_kena"] and
                   p["sl"] >= p["entry"] else "Stop loss")
        else:
            if not p["tp1_kena"] and h >= p["tp1"]:
                _jual(p, P.TP1_PORSI, p["tp1"])
                p["tp1_kena"] = True
                kejadian.append("tp1")
                naikkan = P.SL_KE_ENTRY_SETELAH_TP1
            else:
                naikkan = False
            if p["tp1_kena"] and h >= p["tp2"]:
                _tutup(p, p["tp2"], selesai, "Target akhir (TP2)")
            elif naikkan:
                p["sl"] = max(p["sl"], p["entry"])
        p["tertinggi"] = max(p["tertinggi"], h)
        p["sampai"] = int(selesai)
        if p["sisa"] > 0:
            umur = (selesai - p["waktu"]) / HARI_MS
            r_awal = p["entry"] - p["sl_awal"]
            if umur >= P.HARI_MAKS_TAHAN:
                _tutup(p, tutup, selesai, "Batas tahan 1 bulan")
            elif umur >= P.HARI_CEK_DIAM_2 and not p["tp1_kena"]:
                _tutup(p, tutup, selesai, "Tidak bergerak dalam 3 minggu")
            elif umur >= P.HARI_CEK_DIAM_1 and p["tertinggi"] < p["entry"] + P.GERAK_MIN_R * r_awal:
                _tutup(p, tutup, selesai, "Tidak bergerak dalam 2 minggu")
        if p["sisa"] <= 0:
            kejadian.append("tutup")
            break
    return kejadian


def statistik(daftar):
    """Ringkasan sekumpulan posisi yang sudah ditutup."""
    r = [p["hasil_r"] for p in daftar]
    if not r:
        return {"n": 0, "menang": 0.0, "rata_r": 0.0, "pf": 0.0, "total_r": 0.0, "total_persen": 0.0}
    u, g = sum(x for x in r if x > 0), -sum(x for x in r if x < 0)
    return {"n": len(r), "menang": 100 * sum(x > 0 for x in r) / len(r), "rata_r": sum(r) / len(r),
            "pf": u / g if g > 0 else float("inf"), "total_r": sum(r),
            "total_persen": sum(p["hasil_r"] * p["risiko"] for p in daftar)}
