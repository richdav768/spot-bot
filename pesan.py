"""Format pesan & pengiriman Telegram."""
import html
import json
import math
import os
import re
import time
from datetime import datetime, timedelta, timezone
import requests
import pengaturan as P

WIB = timezone(timedelta(hours=7))
BULAN = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]
HARI = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]
IKON_GRADE = {"A": "🟢", "AA": "🔵", "AAA": "🟣"}
CAPTION_MAKS = 1024                                                   # batas Telegram untuk teks di bawah foto
KAKI = "<i>Alat bantu analisis, bukan nasihat keuangan.</i>"
e = lambda x: html.escape(str(x), quote=False)


def wib(ms):
    return datetime.fromtimestamp(ms / 1000, WIB)


def tgl(ms, jam=False, tahun=False):
    d = wib(ms)
    return f"{d.day} {BULAN[d.month - 1]}" + (f" {d.year}" if tahun else "") + (f" {d:%H:%M} WIB" if jam else "")


def harga(x):
    """Desimal menyesuaikan besar harga. Titik = desimal, supaya bisa langsung ditempel di exchange."""
    if x == 0:
        return "0"
    d = max(0, min(12, 4 - int(math.floor(math.log10(abs(x))))))
    return f"{x:.{d}f}"


def persen(x, d=1, tanda=True):
    return f"{x:{'+' if tanda else ''}.{d}f}".replace(".", ",") + "%"


def angka(x, d=1):
    return f"{x:.{d}f}".replace(".", ",")


def label_mode():
    return "" if P.MODE == "live" else "📝 <b>PAPER TRADE</b>: catat saja, jangan pakai uang asli dulu\n"


def nama_grade(p):
    return "AAA 💎 Small Cap" if p["smallcap"] else p["grade"]


# ================================================================== kirim
class GagalKirim(Exception):
    pass


def _api(metode, isi, tunggu=25, foto=None):
    try:
        url = f"https://api.telegram.org/bot{P.TELEGRAM_BOT_TOKEN}/{metode}"
        if foto is None:
            r = requests.post(url, json=isi, timeout=tunggu)
        else:
            r = requests.post(url, data=isi, files={"photo": ("sinyal.png", foto, "image/png")}, timeout=max(tunggu, 60))
        return r.status_code, r.json()
    except requests.RequestException as x:   # jangan cetak isi error: memuat token
        return 0, {"description": type(x).__name__}
    except ValueError:
        return r.status_code, {"description": "jawaban tidak dikenal"}


def ambil_pesan(offset, tunggu=0):
    """Pesan baru dari pengguna: [(nomor, chat_id, waktu_ms, teks)]. Kosong kalau Telegram gangguan."""
    kode, x = _api("getUpdates", {"offset": offset, "timeout": tunggu, "allowed_updates": ["message"]}, tunggu + 20)
    if kode != 200:
        return None
    out = []
    for u in x.get("result") or []:
        m = u.get("message") or {}
        out.append((u["update_id"], str((m.get("chat") or {}).get("id")), int(m.get("date") or 0) * 1000, m.get("text") or ""))
    return out


def _potong(teks, maks=3900):
    bagian, isi = [], ""
    for baris in teks.split("\n"):
        if len(isi) + len(baris) + 1 > maks:
            bagian.append(isi)
            isi = ""
        isi += baris + "\n"
    return bagian + [isi] if isi.strip() else bagian


def polos(teks):
    return html.unescape(re.sub(r"<[^>]+>", "", teks))


def panjang(teks):
    """Panjang menurut hitungan Telegram: tanpa tag, dalam satuan UTF-16."""
    return len(polos(teks).encode("utf-16-le")) // 2


def _kirim(metode, isi, kolom, foto=None):
    """Kirim dengan percobaan ulang. Kalau format HTML ditolak, dikirim sebagai teks biasa."""
    isi = {"chat_id": P.TELEGRAM_CHAT_ID, "parse_mode": "HTML", **isi}
    ket = ""
    for n in range(4):
        kode, x = _api(metode, isi, foto=foto)
        if kode == 200:
            return
        ket = f"{kode} {x.get('description', '')}"
        if kode == 400 and "parse" in ket and "parse_mode" in isi:
            isi = {k: v for k, v in isi.items() if k != "parse_mode"}
            isi[kolom] = polos(isi[kolom])
            continue
        if kode in (400, 401, 403, 404, 413):
            break
        time.sleep(min(60, (x.get("parameters") or {}).get("retry_after") or 3 * (n + 1)))
    raise GagalKirim(ket)


def kirim(teks, foto=None):
    """foto = alamat file gambar. Kalau gambarnya bermasalah, teksnya tetap dikirim supaya sinyal tidak hilang."""
    if not (P.TELEGRAM_BOT_TOKEN and P.TELEGRAM_CHAT_ID):
        print("----- (Telegram belum diatur, pesan hanya ditampilkan) -----\n" + (f"[gambar: {foto}]\n" if foto else "") + teks + "\n")
        return
    data = None
    if foto:
        try:
            with open(foto, "rb") as f:
                data = f.read()
        except OSError:
            pass
    if data:
        muat = panjang(teks) <= CAPTION_MAKS
        try:
            _kirim("sendPhoto", {"caption": teks} if muat else {}, "caption", data)
            if muat:
                return
        except GagalKirim as x:
            if not str(x).startswith(("400", "413")):                 # Telegram gangguan: biarkan antrean mencoba lagi
                raise
    for b in _potong(teks):
        _kirim("sendMessage", {"text": b, "disable_web_page_preview": True}, "text")


# ================================================================== sinyal
_deskripsi = {}


def deskripsi(koin):
    if not _deskripsi:
        with open(os.path.join(P.FOLDER, "deskripsi.json"), encoding="utf-8") as f:
            _deskripsi.update(json.load(f))
    return _deskripsi.get(koin) or _deskripsi.get({"BEAM": "BEAMX", "RON": "RONIN", "RNDR": "RENDER"}.get(koin, ""))


def _dan(x):
    return x[0] if len(x) == 1 else ", ".join(x[:-1]) + (", dan " if len(x) > 2 else " dan ") + x[-1]


def _porsi(p, risiko):
    jarak = (p["entry"] - p["sl_awal"]) / p["entry"] * 100
    x = risiko / jarak * 100
    t = f"±{angka(x)}% modal"
    if P.MODAL_USDT > 0:
        t += f" (±{x / 100 * P.MODAL_USDT:.0f} USDT)"
    return t


def _lama(br):
    return f"{br['panjang']} hari" if br["tf"] == "1d" else f"{br['panjang'] / 6:.0f} hari"


def _level(br):
    return ("garis tren turun di " if br.get("miring") else "") + harga(br["level"])


def kelemahan(c):
    """Hal yang melemahkan sinyal ini, dari yang paling penting. Selalu ada minimal satu."""
    br, kv, btc, s, f, u = c["br"], c["kv"], c["btc"], c["sektor"], c["fund"], c["unlock"]
    x = []
    if c["jenis"] != "retest":
        x.append("harganya belum retest")
    if not btc["di_atas_200"]:
        x.append("BTC masih di bawah EMA200")
    if u["persen"] is not None and u["persen"] >= 1:
        x.append(f"ada unlock {persen(u['persen'], tanda=False)} suplai dalam 30 hari")
    if c.get("naik7", 0) >= 0.25:
        x.append(f"harganya sudah naik {c['naik7'] * 100:.0f}% dalam seminggu")
    if kv["rel30"] < 0:
        x.append("koin ini masih kalah dari BTC dalam 30 hari")
    if s and s["rel7"] < 0:
        x.append(f"sektor {s['nama']} melemah dalam 7 hari terakhir")
    if f.get("beredar") is not None and f["beredar"] < 0.6:
        x.append(f"baru {f['beredar'] * 100:.0f}% suplainya yang beredar")
    if f.get("tren_fee") is not None and f["tren_fee"] < -10:
        x.append(f"fee jaringannya turun {abs(f['tren_fee']):.0f}% dalam 3 bulan")
    if not math.isnan(kv["beta"]) and kv["beta"] >= 1.3:
        x.append("gerakannya lebih tajam dari BTC, jadi mudah jatuh kalau BTC turun")
    if br["tf"] == "4h":
        x.append("breakout-nya baru di chart 4 jam")
    if c.get("dom") and not c["dominance_turun"]:
        x.append("uang masih lebih banyak mengalir ke BTC")
    return x or ["strategi bot ini sendiri belum terbukti untung"]


def paragraf(p, c):
    """Penjelasan satu paragraf. Disusun dari data, jadi angkanya pasti sama dengan yang dipakai bot."""
    br, kv, s, f = c["br"], c["kv"], c["sektor"], c["fund"]
    ket = deskripsi(p["koin"])
    k = [f"{p['koin']} " + (f"adalah {ket}." if ket else f"adalah koin di sektor {p['sektor']}.")]
    t = f"Bot memilihnya karena harganya baru menembus {_level(br)}, level yang sudah menahannya {br['sentuhan']} kali dalam {_lama(br)}, " \
        f"dengan volume {angka(br['volume_x'])}x rata-rata"
    k.append(t + (", lalu kembali menguji level itu dan bertahan." if c["jenis"] == "retest" else "."))
    if br["pola"] != "Breakout Resistance":
        k.append(f"Polanya {br['pola']}.")
    t = f"Dalam 30 hari terakhir {p['koin']} {persen(abs(kv['rel30'] * 100), tanda=False)} " \
        f"{'lebih kuat' if kv['rel30'] >= 0 else 'lebih lemah'} dari BTC"
    k.append(t + (f", dan sektor {s['nama']} berada di peringkat {s['peringkat']} dari {s['dari']}." if s else "."))
    if f.get("tren_fee") is not None and f["tren_fee"] > 0:
        k.append(f"Pemakaiannya juga naik: fee jaringan bertambah {f['tren_fee']:.0f}% dalam 3 bulan.")
    elif f.get("tren_tvl") is not None and f["tren_tvl"] > 0:
        k.append(f"Dana yang tersimpan di dalamnya (TVL) naik {f['tren_tvl']:.0f}% dalam 3 bulan.")
    k.append("Kelemahannya, " + _dan(kelemahan(c)[:3]) + ".")
    return e(" ".join(k))


def _rincian(p, c, g):
    br, kv, btc, s, f, u = c["br"], c["kv"], c["btc"], c["sektor"], c["fund"], c["unlock"]
    L = [f"📈 Chart {'harian' if br['tf'] == '1d' else '4 jam'}: {br['pola']}"]
    r = f"💪 Mengalahkan {kv['persentil']:.0f}% koin lain."
    if not math.isnan(kv["korelasi"]):
        ikat = "tinggi" if kv["korelasi"] >= 0.7 else "sedang" if kv["korelasi"] >= 0.4 else "rendah"
        r += f" Korelasi dengan BTC {ikat} ({angka(kv['korelasi'], 2)})"
        r += f"; kalau BTC turun 5%, koin ini biasanya turun sekitar {persen(5 * kv['beta'], tanda=False)}." if kv["beta"] > 0 else "."
    L.append(r)
    b = f"₿ BTC {persen(btc['jarak50'] * 100)} dari EMA50, {'di atas' if btc['di_atas_200'] else 'masih di bawah'} EMA200."
    if c.get("dom"):
        b += f" Dominance {persen(c['dom']['sekarang'], tanda=False)}, {'turun' if c['dominance_turun'] else 'naik'} dalam 7 hari."
    L.append(b)
    if s:
        L.append(f"🧩 Sektor {e(s['nama'])} {persen(s['rel30'] * 100)} terhadap BTC dalam 30 hari.")
    L.append(f"🏗 Peringkat pasar #{c['rank']}. Fundamental {f['skor']}/10: " + "; ".join(e(x) for x in f["alasan"]) +
             f". Unlock 30 hari: {persen(u['persen'], tanda=False)} suplai ({e(u['sumber'])}).")
    ag = c.get("agenda") or []
    L.append("📰 Tidak ada berita bahaya." + (" Agenda AS: " + "; ".join(
        f"{e(a['judul'])} ({tgl(a['ts'], jam=True)})" for a in ag[:3]) + "." if ag else ""))
    r = g["rincian"]
    L.append(f"🧮 Skor: teknikal {r['teknikal']:g}/30, vs BTC {r['kekuatan_btc']:g}/25, BTC {r['kondisi_btc']:g}/20, "
             f"sektor {r['sektor']:g}/15, fundamental {r['fundamental']:g}/10")
    if g["catatan"]:
        L.append("ℹ️ " + e(g["catatan"][-1]))
    return L


def sinyal(p, c, g):
    """Dua pesan: (teks di bawah gambar, lanjutan). Paragraf pindah ke lanjutan kalau tidak muat di bawah gambar."""
    naik = p.get("naik_dari")
    ubah = lambda x: persen((x / p["entry"] - 1) * 100)
    atas = [f"{IKON_GRADE[p['grade']]} <b>{'NAIK GRADE ' + naik + ' → ' if naik else 'SINYAL BELI SPOT · GRADE '}{nama_grade(p)}</b>"]
    if label_mode():
        atas.append(label_mode().rstrip("\n"))
    atas += [f"<b>{e(p['nama'])} ({e(p['koin'])})</b> · {e(p['sektor'])} · skor <b>{angka(g['skor'])}/100</b>", ""]
    R = ["💵 <b>RENCANA</b>",
         f"Area beli: <code>{harga(p['bawah'])}</code> – <code>{harga(p['maks_beli'])}</code>",
         f"Stop loss: <code>{harga(p['sl'])}</code> ({ubah(p['sl'])})",
         f"TP1: <code>{harga(p['tp1'])}</code> ({ubah(p['tp1'])}) → titik cek" + (", SL naik ke harga beli" if P.SL_KE_ENTRY_SETELAH_TP1 else ""),
         f"TP2: <code>{harga(p['tp2'])}</code> ({ubah(p['tp2'])}) → jual semua",
         f"Risk/reward: <b>1 : {angka(p['rr'])}</b>"]
    if naik:
        R += [f"Risiko: total {angka(p['risiko_total'], 2)}% modal untuk koin ini",
              f"• Belum punya: beli {_porsi(p, p['risiko_total'])}",
              f"• Sudah punya dari grade {naik}: " + (f"boleh tambah {_porsi(p, p['risiko'])}" if p["risiko"] > 0 else "tidak perlu tambah")]
    else:
        R.append(f"Risiko {angka(p['risiko'], 2)}% modal → beli {_porsi(p, p['risiko'])}")
    R.append(f"Tahan maksimal sampai {tgl(p['waktu'] + P.HARI_MAKS_TAHAN * 86_400_000, tahun=True)}")
    L = []
    if g.get("cek_smallcap") and p["smallcap"]:
        L += ["💎 <b>SYARAT SMALL CAP</b>"] + [f"✅ {e(x['nama'])}: {e(x['ket'])}" for x in g["cek_smallcap"]] + [""]
    L += ["🚫 <b>BATALKAN KALAU</b>",
          f"• Harga sudah di atas {harga(p['maks_beli'])}: jangan dikejar",
          f"• Sebelum kamu beli, harga sudah menyentuh {harga(p['sl'])}",
          f"• BTC ditutup di bawah {harga(c['btc']['batas'])} (batas gerbang)", "",
          "<blockquote expandable><b>Data lengkap</b>\n" + "\n".join(_rincian(p, c, g)) + "</blockquote>", KAKI]
    kata = paragraf(p, c)
    teks = "\n".join(atas + [kata, ""] + R)
    if panjang(teks) > CAPTION_MAKS:
        teks, L = "\n".join(atas + R), [f"<b>{e(p['koin'])}</b>", kata, ""] + L
    return teks, "\n".join(L)


# ================================================================== peringatan area
def siap(daftar):
    L = ["👀 <b>BERSIAP BREAKOUT</b> (belum sinyal beli)"]
    for x in daftar:
        s = x["siap"]
        struktur = " dan ".join(t for t, ok in (("lembahnya makin tinggi", s["lembah_naik"]), ("sudah break structure di chart 4 jam", s["bos"])) if ok)
        L += ["", f"<b>{e(x['nama'])} ({e(x['koin'])})</b> · #{x['rank']} · {e(x['sektor'])}",
              f"Level {harga(s['level'])} sudah diuji <b>{s['tap']}x</b> ({'chart harian' if s['tf'] == '1d' else 'chart 4 jam'}). "
              f"Harga {harga(x['harga'])}, tinggal {persen(s['jarak'] * 100, tanda=False)} lagi.",
              f"Pola: {e(s['pola'])}. {struktur[0].upper() + struktur[1:]}."]
    return "\n".join(L + ["", "Jangan beli dulu. Tunggu candle ditutup di atas level dengan volume minimal 1,5x. Kalau semua syarat lolos, bot akan mengirim sinyalnya.",
                          "<i>Di data 2024–2026, sekitar 6 dari 10 peringatan seperti ini berujung breakout dalam 5 hari.</i>"])


def siap_gagal(koin, br, alasan):
    return (f"ℹ️ <b>{e(koin)} sudah breakout</b> di {_level(br)}, tapi <b>tidak menjadi sinyal</b>.\nAlasan: {e(alasan[:300])}")


def dekat(p, jenis, px):
    j, target = {"tp1": ("🎯", "TP1"), "tp2": ("🎯", "TP2"), "sl": ("⚠️", "STOP LOSS")}[jenis]
    t = {"tp1": "TP1 hanya titik cek. Belum perlu menjual.", "tp2": "Kalau belum, pasang order jual semua di TP2.",
         "sl": "Pastikan SL-mu sudah terpasang di exchange. Jangan menurunkannya."}[jenis]
    return (f"{j} <b>{e(p['koin'])} MENDEKATI {target}</b> (grade {nama_grade(p)})\nHarga {harga(px)}, "
            f"{target} di <code>{harga(p[jenis])}</code>.\n{t}")


def pola_turun(p, br):
    """Peringatan untuk koin yang sedang dipegang. Bukan sinyal jual."""
    px, k = br["harga"], e(p["koin"])
    ubah = (px / p["entry"] - 1) * 100
    pilihan = ["tahan dengan SL yang sama"]
    if px > p["entry"] > p["sl"]:
        pilihan.append(f"naikkan SL ke harga beli lalu kirim <code>/bep {k}</code>")
    pilihan.append(f"keluar lalu kirim <code>/tutup {k}</code>")
    return "\n".join([f"⚠️ <b>POLA TURUN · {k}</b> (grade {nama_grade(p)})"] + ([label_mode().rstrip("\n")] if label_mode() else []) + [
        f"Pola <b>{br['pola']}</b> muncul di chart {'harian' if br['tf'] == '1d' else '4 jam'}: candle ditutup di bawah support <code>{harga(br['level'])}</code>.", "",
        f"Harga sekarang <code>{harga(px)}</code> ({persen(ubah)} dari harga beli)",
        f"SL <code>{harga(p['sl'])}</code>, " + (f"tinggal {persen((1 - p['sl'] / px) * 100, tanda=False)} lagi" if px > p["sl"] else "sudah tersentuh"), "",
        "Pilihanmu: " + ", atau ".join([", ".join(pilihan[:-1]), pilihan[-1]]) + ".",
        "<i>Ini peringatan, bukan perintah jual. Di data 2021–2026 muncul di 28 dari 171 posisi, dan langsung keluar hasilnya "
        "tidak lebih baik daripada menahan sesuai rencana.</i>"])


def area_beli(p, px):
    return (f"🔔 <b>{e(p['koin'])} KEMBALI KE AREA BELI</b> (grade {nama_grade(p)})\nHarga {harga(px)}, area beli "
            f"<code>{harga(p['bawah'])}</code> – <code>{harga(p['maks_beli'])}</code>, SL <code>{harga(p['sl'])}</code>.\n"
            "Kalau kemarin belum sempat beli, rencananya masih berlaku.")


def _rentang(a):
    return f"<code>{harga(a['bawah'])}</code>" + (f" – <code>{harga(a['atas'])}</code>" if a["atas"] > a["bawah"] else "")


def area_pilihan(a, px, arah):
    return (f"🔔 <b>{e(a['koin'])} MASUK AREA PANTAUANMU</b>\nArea {_rentang(a)}, harga sekarang {harga(px)}{arah}.\n"
            "<i>Ini peringatan harga, bukan sinyal beli.</i>")


# ================================================================== posisi
def tp1(p, periksa=None):
    """TP1 = titik cek. periksa = [(mendukung?, keterangan)]."""
    L = [f"🎯 <b>TP1 TERCAPAI · {e(p['koin'])}</b> (grade {nama_grade(p)})"]
    if label_mode():
        L.append(label_mode().rstrip("\n"))
    L += [f"Harga menyentuh <code>{harga(p['tp1'])}</code> ({persen((p['tp1'] / p['entry'] - 1) * 100)}). Target berikutnya TP2 <code>{harga(p['tp2'])}</code>.", ""]
    if P.SL_KE_ENTRY_SETELAH_TP1:
        L.append(f"SL di catatan bot dinaikkan ke harga beli <code>{harga(p['entry'])}</code>. Naikkan juga di exchange-mu.")
        return "\n".join(L)
    if periksa:
        L += ["<b>Masih meyakinkan?</b>"] + [f"{'✅' if ok else '❌'} {e(t)}" for ok, t in periksa] + [""]
        if all(ok for ok, _ in periksa):
            L.append("Semua masih mendukung. <b>Tahan, SL tidak perlu dipindah.</b>")
        else:
            L.append("Ada yang melemah. Pilihanmu: tahan, naikkan SL ke harga beli, atau keluar.")
    k = e(p["koin"])
    return "\n".join(L + [f"Kalau kamu mengubah posisinya, beri tahu bot: <code>/bep {k}</code> atau <code>/tutup {k}</code>."])


def tutup(p):
    hari = (p["waktu_keluar"] - p["waktu"]) / 86_400_000
    ikon = "🏁" if p["hasil_r"] > 0 else "🛑"
    return "\n".join([f"{ikon} <b>POSISI DITUTUP · {e(p['koin'])}</b> (grade {nama_grade(p)})", label_mode().rstrip("\n"),
                      f"Alasan: {e(p['alasan'])}",
                      f"Beli <code>{harga(p['entry'])}</code> → jual <code>{harga(p['keluar'])}</code>, ditahan {angka(hari)} hari",
                      f"Hasil <b>{angka(p['hasil_r'], 2)}R</b> = {persen(p['hasil_r'] * p['risiko'], 2)} modal"]).replace("\n\n", "\n")


def bahaya_posisi(p, b):
    return (f"🚨 <b>BERITA BAHAYA · {e(p['koin'])}</b>\nKamu punya sinyal aktif di koin ini (grade {nama_grade(p)}).\n"
            f"{_berita(b)}\nCek kebenarannya sekarang, lalu pertimbangkan keluar.")


def darurat(b):
    return (f"🚨 <b>BERITA DARURAT PASAR</b>\n{_berita(b)}\nSinyal baru ditahan 24 jam. Cek posisi dan asetmu di exchange itu.")


def btc_berubah(btc):
    if btc["gerbang"]:
        return (f"🟢 <b>GERBANG BTC DIBUKA</b>\nBTC ditutup di {harga(btc['harga'])}, lebih dari 3% di atas EMA50 harian (batas {harga(btc['batas'])}). "
                "Bot kembali mencari sinyal beli.")
    return (f"🔴 <b>GERBANG BTC DITUTUP</b>\nBTC ditutup di {harga(btc['harga'])}, di bawah batas gerbang {harga(btc['batas'])} (EMA50 + 3%). "
            "Tidak ada sinyal beli baru sampai BTC kembali di atasnya. Posisi yang sudah ada tetap mengikuti SL dan TP.")


def _berita(b):
    j = e(b["judul"][:200])
    link = html.escape(b.get("link") or "", quote=True)
    return (f'<a href="{link}">{j}</a>' if link.startswith("https://") else j) + f" <i>({e(b['sumber'])}, {tgl(b['ts'])})</i>"


# ================================================================== laporan
def tabel_grade(jurnal, statistik):
    b = []
    for g in P.URUTAN_GRADE + ["AAA 💎"]:
        x = [p for p in jurnal if (p["smallcap"] if g == "AAA 💎" else p["grade"] == g and not p["smallcap"])]
        if x:
            s = statistik(x)
            b.append(f"• <b>{g}</b>: {s['n']} selesai, menang {s['menang']:.0f}%, rata-rata {angka(s['rata_r'], 2)}R")
        else:
            b.append(f"• <b>{g}</b>: belum ada")
    n = min(sum(p["grade"] == g and not p["smallcap"] for p in jurnal) for g in P.URUTAN_GRADE)
    if n < P.SINYAL_MIN_PER_GRADE:
        b.append(f"<i>Tiap grade baru bisa dinilai setelah sekitar {P.SINYAL_MIN_PER_GRADE} sinyal.</i>")
    else:
        a, z = (statistik([p for p in jurnal if p["grade"] == g and not p["smallcap"]])["rata_r"] for g in ("A", "AAA"))
        if z <= a:
            b.append("⚠️ <b>AAA tidak lebih baik dari A. Rumus grade perlu diperbaiki.</b>")
    return b


def laporan(d, mingguan=False):
    """d disusun oleh bot.susun_laporan()."""
    t = wib(d["now"])
    btc = d["btc"]
    L = [f"{'🗓 <b>LAPORAN MINGGUAN</b>' if mingguan else '☀️ <b>LAPORAN HARIAN</b>'} · {HARI[t.weekday()]}, {tgl(d['now'], tahun=True)}", "",
         f"{'🟢' if btc['gerbang'] else '🔴'} <b>BTC {harga(btc['harga'])}</b> · 7 hari {persen(btc['ubah7'] * 100)}, 30 hari {persen(btc['ubah30'] * 100)}",
         f"EMA50 {harga(btc['ema50'])} · batas gerbang {harga(btc['batas'])} · EMA200 {harga(btc['ema200'])}",
         "Gerbang <b>TERBUKA</b>: bot mencari sinyal." if btc["gerbang"] else "Gerbang <b>TERTUTUP</b>: tidak ada sinyal beli baru."]
    if d.get("dom"):
        x = d["dom"]
        L.append(f"Dominance {persen(x['sekarang'], tanda=False)} (7 hari lalu ±{persen(x['lalu'], tanda=False)})")
    if d.get("sektor"):
        L += ["", "🧩 <b>Sektor terkuat vs BTC (30 hari)</b>"] + [
            f"{i + 1}. {e(s['nama'])} {persen(s['rel30'] * 100)}" for i, s in enumerate(d["sektor"][:5])]
    L += ["", f"💼 <b>Posisi aktif ({len({p['koin'] for p in d['aktif']})})</b>"]
    for p in d["aktif"]:
        px = d["harga"].get(p["koin"])
        L.append(f"• <b>{e(p['koin'])}</b> {nama_grade(p)}, hari ke-{(d['now'] - p['waktu']) // 86_400_000 + 1}"
                 + (f", {persen((px / p['entry'] - 1) * 100)}" if px else "") + (", TP1 ✅" if p["tp1_kena"] else ""))
    if not d["aktif"]:
        L.append("Tidak ada.")
    if mingguan:
        L += ["", "📒 <b>Hasil per grade</b>"] + tabel_grade(d["jurnal"], d["statistik"])
    if d.get("area"):
        L += ["", f"🔔 <b>Area pantauanmu ({len(d['area'])})</b>"] + [f"• {e(a['koin'])} {_rentang(a)}" for a in d["area"][:10]]
    if d.get("hampir"):
        L += ["", "🟡 <b>Hampir lolos, tidak dikirim sebagai sinyal</b>"] + [
            f"• {e(x['koin'])}: {e(x['alasan'][:160])}" for x in d["hampir"][-6:]]
    if d.get("watchlist"):
        L += ["", "👀 <b>Watchlist di luar top 150 (bukan sinyal beli)</b>"] + [
            f"• {e(x['koin'])} #{x['rank']}: breakout harian, volume {angka(x['volume_x'])}x" for x in d["watchlist"][:6]]
    if d.get("berita"):
        L += ["", f"📰 <b>Berita penting {'minggu ini' if mingguan else '24 jam terakhir'}</b>"] + [
            f"{x['ikon']} {_berita(x)}" for x in d["berita"]]
    if d.get("agenda"):
        L += ["", "📅 <b>Agenda ekonomi AS berdampak tinggi</b>"] + [
            f"• {tgl(a['ts'], jam=True)}: {e(a['judul'])}" for a in d["agenda"][:8]]
    if d.get("masalah"):
        L += ["", "🔧 <b>Sumber data bermasalah</b>: " + e(", ".join(d["masalah"]))]
    return "\n".join(L + ["", KAKI])
