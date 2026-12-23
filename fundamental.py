"""ANALISIS FUNDAMENTAL (skor 0-10) dan 5 syarat jalur khusus AAA Small Cap [ACC]."""
import json
import os
from datetime import date, datetime, timezone
import berita as N
import data as D
import pengaturan as P


def verifikasi_manual(simbol, now):
    """Catatan yang kamu isi sendiri di verifikasi_manual.json untuk koin yang datanya tidak tersedia otomatis."""
    try:
        with open(os.path.join(P.FOLDER, "verifikasi_manual.json"), encoding="utf-8-sig") as f:
            x = json.load(f).get(simbol) or {}
        if x and date.fromisoformat(x["berlaku_sampai"]) >= datetime.fromtimestamp(now / 1000, timezone.utc).date():
            return x
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        pass
    return {}


def _tren_90_hari(seri):
    """Rata-rata 30 hari terakhir dibanding 30 hari pada 3 bulan lalu (dalam persen)."""
    if not seri or len(seri) < 90:
        return None
    akhir = seri[-1][0]
    baru = [v for t, v in seri if t > akhir - 30 * 86400]
    lama = [v for t, v in seri if akhir - 90 * 86400 < t <= akhir - 60 * 86400]
    if len(baru) < 20 or len(lama) < 20 or sum(lama) <= 0:
        return None
    return 100 * ((sum(baru) / len(baru)) / (sum(lama) / len(lama)) - 1)


def _aman(f, *a):
    try:
        return f(*a)
    except (D.GagalAmbil, KeyError, TypeError, ValueError, AttributeError):
        return None


def analisis(k, daftar_unlock, now):
    """k = data koin dari petakan_koin()."""
    man = verifikasi_manual(k["koin"], now)
    unlock = _aman(D.unlock_30_hari, k["id"], k["nama"], k["beredar"], k["total"], daftar_unlock) \
        or {"persen": None, "sumber": "data unlock tidak terbaca"}
    if unlock["persen"] is None and isinstance(man.get("unlock_persen_30hari"), (int, float)):
        unlock = {"persen": float(man["unlock_persen_30hari"]), "sumber": "dicek manual olehmu"}
    chain = _aman(D.jaringan, k["id"])
    fee = _aman(D.fee_protokol, k["id"], k["nama"])
    tvl = _aman(D.tvl_chain, chain["name"]) if chain else None
    if tvl is None and not fee:
        tvl = _aman(D.tvl_protokol, k["id"], k["nama"])
    tren_fee, tren_tvl = _tren_90_hari(fee["seri"]) if fee else None, _tren_90_hari(tvl)
    penuh = k["maks"] or k["total"]
    beredar = min(1.0, k["beredar"] / penuh) if penuh else None

    skor, alasan = 0, []
    if beredar is not None:
        skor += 2 if beredar >= 0.8 else 1 if beredar >= 0.6 else 0
        alasan.append(f"{beredar * 100:.0f}% suplai sudah beredar")
    if tren_fee is not None:
        skor += 2 if tren_fee > 0 else 0
        alasan.append(f"fee jaringan/protokol {tren_fee:+.0f}% dalam 3 bulan")
    if tren_tvl is not None:
        skor += 1 if tren_tvl > 0 else 0
        alasan.append(f"TVL {tren_tvl:+.0f}% dalam 3 bulan")
    untung = "token dipakai untuk membayar biaya jaringan" if chain else \
        "pemegang token mendapat bagian pendapatan" if fee and fee["pemegang30"] > 0 else None
    if untung:
        skor += 2
        alasan.append(untung)
    if unlock["persen"] is not None and unlock["persen"] < 0.5:
        skor += 1
    if k["volume24"] >= 100_000_000:
        skor += 1
    if k["rank"] <= 50:
        skor += 1
    if tren_fee is None and tren_tvl is None:
        alasan.append("data pemakaian (fee/TVL) tidak tersedia")
    return {"skor": skor, "alasan": alasan, "unlock": unlock, "beredar": beredar, "tren_fee": tren_fee,
            "tren_tvl": tren_tvl, "untung_token": untung, "manual": man}


def cek_smallcap(k, f, arsip, now):
    """5 syarat [ACC]. Data yang tidak tersedia dianggap TIDAK lolos."""
    man, out = f["manual"], []
    naik = [f"{n} {v:+.0f}%" for n, v in (("fee", f["tren_fee"]), ("TVL", f["tren_tvl"])) if v is not None and v > 0]
    out.append({"nama": "pemakaian naik dalam 3 bulan", "ok": bool(naik), "ket": ", ".join(naik) or "tidak terbukti"})
    out.append({"nama": "token ikut diuntungkan", "ok": bool(f["untung_token"]), "ket": f["untung_token"] or "tidak terbukti"})

    detail = _aman(D.detail_koin, k["id"]) or {}
    top10 = _aman(D.top10_holder, detail.get("platforms"))
    if top10 is None and isinstance(man.get("top10_holder_persen"), (int, float)):
        top10 = float(man["top10_holder_persen"])
    b = f["beredar"]
    sehat = b is not None and b >= P.SMALLCAP_BEREDAR_MIN and top10 is not None and top10 <= P.SMALLCAP_TOP10_HOLDER_MAKS
    out.append({"nama": "suplai sehat", "ok": sehat,
                "ket": f"beredar {b * 100:.0f}%" if b is not None else "suplai tidak diketahui"})
    out[-1]["ket"] += f", 10 wallet terbesar {top10:.0f}%" if top10 is not None else ", data wallet tidak tersedia"

    v = _aman(D.volume_30_hari, k["id"]) or []
    ok = len(v) >= P.SMALLCAP_VOLUME_HARI and min(v[-P.SMALLCAP_VOLUME_HARI:]) >= P.VOLUME_HARIAN_MIN
    out.append({"nama": "volume 30 hari stabil di atas $20 juta", "ok": ok,
                "ket": f"terendah ${min(v) / 1e6:.0f} juta" if v else "data tidak tersedia"})

    pemicu = [man["pemicu"]] if man.get("pemicu") else []
    pemicu = pemicu or _aman(D.event_coinmarketcal, k["id"], k["koin"]) or []
    if not pemicu:
        batas = now - 14 * 86_400_000
        pemicu = [x["judul"] for x in arsip if x["ts"] >= batas and not N.OPINI.search(x["judul"])
                  and not N.BAHAYA.search(x["judul"]) and N.judul_koin(x["judul"], k["koin"], k["nama"], N.PEMICU)]
    out.append({"nama": "ada pemicu dalam 1 bulan", "ok": bool(pemicu), "ket": pemicu[0][:110] if pemicu else "tidak ditemukan"})
    return out
