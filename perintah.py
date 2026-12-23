"""
PERINTAH TELEGRAM & PERINGATAN AREA HARGA
Bot hanya menuruti perintah dari TELEGRAM_CHAT_ID milikmu.
"""
import re
import analisa as A
import data as D
import pengaturan as P
import pesan as M
import posisi as X

HARI = 86_400_000
JAM = 3_600_000
BANTUAN = """🤖 <b>PERINTAH BOT</b>

<code>/pantau SOL 120 125</code> → beri tahu saat SOL masuk area 120–125
<code>/pantau SOL 120</code> → beri tahu saat SOL menyentuh 120
<code>/daftar</code> → lihat semua area pantauan
<code>/hapus SOL</code> → hapus area pantauan SOL
<code>/posisi</code> → lihat posisi aktif
<code>/bep SOL</code> → SL posisi SOL di catatan bot naik ke harga beli
<code>/tutup SOL</code> → tutup posisi SOL di catatan bot

Desimal boleh pakai titik atau koma, misalnya 0.45 atau 0,45.
<i>Bot hanya mencatat. Beli, jual, dan SL tetap kamu lakukan sendiri di exchange.</i>"""


def angka(x):
    """'1.250,5' -> 1250.5, '1,250.5' -> 1250.5, '0,45' -> 0.45, '1.25' -> 1.25"""
    x = x.strip().lstrip("$").replace(" ", "")
    if "," in x and "." in x:
        x = x.replace(".", "").replace(",", ".") if x.rfind(",") > x.rfind(".") else x.replace(",", "")
    x = x.replace(",", ".")
    if not re.fullmatch(r"\d+(\.\d+)?|\.\d+", x) or float(x) <= 0:
        raise ValueError
    return float(x)


def _koin(x):
    x = re.sub(r"[^A-Z0-9]", "", x.upper())
    return x[:-4] if x.endswith("USDT") and len(x) > 4 else x


def _pantau(st, now, arg):
    contoh = "Contoh: <code>/pantau SOL 120 125</code>"
    arg = [x for x in re.split(r"\s+|(?<=\d)\s*[-–]\s*(?=[\d.$])", " ".join(arg)) if x and x not in "-–"]
    if len(arg) not in (2, 3):
        return "Formatnya belum pas. " + contoh
    k = _koin(arg[0])
    try:
        x = sorted(angka(a) for a in arg[1:])
    except ValueError:
        return "Harganya tidak terbaca. " + contoh
    if len(st["area"]) >= P.AREA_MAKS:
        return f"Sudah ada {P.AREA_MAKS} area. Hapus dulu salah satu dengan <code>/hapus KOIN</code>."
    simbol = px = None
    for nama in dict.fromkeys((k, D.NAMA_BINANCE.get(k, k))):
        try:
            px = D.harga(nama + "USDT")
            simbol = nama + "USDT"
            break
        except D.GagalAmbil as z:
            if "HTTP 400" not in str(z):
                return "Harga belum bisa diambil. Coba kirim lagi sebentar lagi."
    if not simbol:
        return f"<b>{M.e(k or arg[0])}</b> tidak ada di Binance (pasangan USDT). Cek lagi simbolnya."
    a = {"koin": k, "simbol": simbol, "bawah": x[0], "atas": x[-1], "dibuat": now, "sampai": now,
         "di_dalam": x[0] <= px <= x[-1], "luar": 0, "terakhir": px}
    st["area"].append(a)
    t = f"✅ Dipantau: <b>{M.e(k)}</b> di {M._rentang(a)}. Harga sekarang {M.harga(px)}."
    if a["di_dalam"]:
        t += "\nHarganya <b>sudah di dalam area</b>. Aku beri tahu lagi kalau nanti keluar lalu masuk kembali."
    elif not 0.2 <= x[0] / px <= 5:
        t += "\n⚠️ Areanya sangat jauh dari harga sekarang. Cek lagi apakah angkanya benar."
    return t


def _daftar(st):
    if not st["area"]:
        return "Belum ada area pantauan. Tambahkan dengan <code>/pantau SOL 120 125</code>."
    return "🔔 <b>AREA PANTAUAN</b>\n" + "\n".join(
        f"• <b>{M.e(a['koin'])}</b> {M._rentang(a)}" + (" (harga di dalam area)" if a["di_dalam"] else "") for a in st["area"])


def _hapus(st, arg):
    k = _koin(arg[0]) if arg else ""
    n = len(st["area"])
    st["area"] = [a for a in st["area"] if a["koin"] != k]
    n -= len(st["area"])
    return f"🗑 {n} area {M.e(k)} dihapus." if n else f"Tidak ada area untuk {M.e(k or '-')}. Lihat <code>/daftar</code>."


def _posisi(st):
    if not st["posisi"]:
        return "Tidak ada posisi aktif."
    L = ["💼 <b>POSISI AKTIF</b>"]
    for p in st["posisi"]:
        try:
            px = D.harga(p["simbol"])
            u = f"{M.harga(px)} ({M.persen((px / p['entry'] - 1) * 100)})"
        except D.GagalAmbil:
            u = "tidak tersedia"
        L.append(f"\n<b>{M.e(p['koin'])}</b> grade {M.nama_grade(p)}, harga {u}\nBeli {M.harga(p['entry'])} · SL {M.harga(p['sl'])} · "
                 f"TP1 {M.harga(p['tp1'])}{' ✅' if p['tp1_kena'] else ''} · TP2 {M.harga(p['tp2'])}")
    return "\n".join(L)


def _bep(st, arg):
    k = _koin(arg[0]) if arg else ""
    milik = [p for p in st["posisi"] if p["koin"] == k]
    if not milik:
        return f"Tidak ada posisi aktif {M.e(k or '-')}. Lihat <code>/posisi</code>."
    hasil = []
    for p in milik:
        try:
            px = D.harga(p["simbol"])
        except D.GagalAmbil:
            return "Harga belum bisa diambil. Coba lagi sebentar lagi."
        if px <= p["entry"]:
            hasil.append(f"⚠️ {M.e(k)} grade {M.nama_grade(p)}: harga {M.harga(px)} masih di bawah harga beli {M.harga(p['entry'])}, jadi SL tidak dinaikkan.")
        else:
            p["sl"] = max(p["sl"], p["entry"])
            hasil.append(f"✅ {M.e(k)} grade {M.nama_grade(p)}: SL di catatan bot sekarang {M.harga(p['sl'])}. Naikkan juga di exchange-mu.")
    return "\n".join(hasil)


def _tutup(st, now, arg, tulis_jurnal):
    k = _koin(arg[0]) if arg else ""
    milik = [p for p in st["posisi"] if p["koin"] == k]
    if not milik:
        return f"Tidak ada posisi aktif {M.e(k or '-')}. Lihat <code>/posisi</code>."
    try:
        px = D.harga(milik[0]["simbol"])
    except D.GagalAmbil:
        return "Harga belum bisa diambil. Coba lagi sebentar lagi."
    hasil = []
    for p in milik:
        X._tutup(p, px, now, "Ditutup sendiri olehmu")
        tulis_jurnal(p)
        st["posisi"].remove(p)
        hasil.append(M.tutup(p))
    return "\n\n".join(hasil)


def _jawab(st, now, kata, tulis_jurnal):
    nama, arg = kata[0].split("@")[0].lower(), kata[1:]
    if nama == "/pantau":
        return _pantau(st, now, arg)
    if nama == "/daftar":
        return _daftar(st)
    if nama == "/hapus":
        return _hapus(st, arg)
    if nama == "/posisi":
        return _posisi(st)
    if nama == "/bep":
        return _bep(st, arg)
    if nama == "/tutup":
        return _tutup(st, now, arg, tulis_jurnal)
    return BANTUAN


def jalankan(st, now, kabari, tulis_jurnal, tunggu=0):
    """Ambil dan jalankan perintah baru. Hasil: False kalau Telegram tidak bisa dihubungi."""
    baru = M.ambil_pesan(st["tg_offset"], tunggu)
    if baru is None:
        return False
    for nomor, chat, waktu, teks in baru:
        st["tg_offset"] = nomor + 1                                   # tandai dulu, supaya perintah tidak jalan dua kali
        if chat != str(P.TELEGRAM_CHAT_ID) or not teks.startswith("/") or now - waktu > HARI:
            continue
        try:
            t = _jawab(st, now, teks.split(), tulis_jurnal)
        except Exception as x:                                        # perintah yang error tidak boleh menghentikan bot
            print(f"Perintah gagal: {type(x).__name__}")
            t = "Perintahnya gagal diproses. Coba lagi, atau lihat <code>/bantuan</code>."
        kabari(st, t)
    return True


def pantau_area(st, now, kabari):
    """Cek area pilihan pengguna memakai harga tertinggi & terendah tiap candle 15 menit."""
    for a in st["area"][:]:
        if now - a["dibuat"] > P.AREA_BERLAKU_HARI * HARI:
            st["area"].remove(a)
            kabari(st, f"⌛ Area {M.e(a['koin'])} {M._rentang(a)} sudah {P.AREA_BERLAKU_HARI} hari, jadi dihapus. Tambahkan lagi kalau masih perlu.")
            continue
        try:
            c = D.candle(a["simbol"], "15m", 1000, mulai=a["sampai"])
        except D.GagalAmbil:
            continue
        b, bunyi = dict(a), None
        for x in c:
            if x[A.T] < b["sampai"]:
                continue
            masuk = x[A.L] <= b["atas"] and x[A.H] >= b["bawah"]
            if masuk:
                if not b["di_dalam"]:
                    bunyi = ", turun dari atas" if b["terakhir"] > b["atas"] else ", naik dari bawah" if b["terakhir"] < b["bawah"] else ""
                b["di_dalam"], b["luar"] = True, 0
            else:
                b["luar"] += 1
                if b["luar"] >= 4:                                    # baru dianggap keluar setelah 1 jam penuh di luar area
                    b["di_dalam"] = False
            b["terakhir"], b["sampai"] = float(x[A.C]), int(x[A.T]) + A.MS["15m"]
        # Catatan ditulis hanya kalau ada perubahan penting, supaya file tidak terus berubah.
        if bunyi is not None or b["di_dalam"] != a["di_dalam"] or b["sampai"] - a["sampai"] >= 4 * JAM:
            a.update(b)
        if bunyi is not None:
            if not a["bawah"] <= a["terakhir"] <= a["atas"]:
                bunyi = ". Harganya sempat menyentuh area ini, lalu keluar lagi"
            kabari(st, M.area_pilihan(a, a["terakhir"], bunyi))


def tanda_posisi(p, candle):
    """
    Peringatan area untuk posisi aktif: mendekati TP/SL dan kembali ke area beli.
    Hasil: daftar (jenis, harga). Setiap jenis hanya sekali; peringatan SL aktif lagi kalau harga sudah pulih ke harga beli.
    """
    t, out = p.setdefault("tanda", {}), []
    dekat = P.DEKAT_ATR * p.get("atr", 0)
    if not dekat or "maks_beli" not in p:
        return out
    for c in candle:
        for j in ("tp2", "tp1"):
            if not t.get(j) and c[A.H] >= p[j] - dekat and not (j == "tp1" and p["tp1_kena"]):
                t[j] = True
                out.append((j, float(c[A.C])))
        if c[A.C] >= p["entry"]:
            t.pop("sl", None)
        if not t.get("sl") and c[A.L] <= p["sl"] + dekat and p["sl"] < p["entry"]:
            t["sl"] = True
            out.append(("sl", float(c[A.C])))
        if c[A.C] > p["maks_beli"] + dekat:
            t["lepas"] = True
        if t.get("lepas") and not t.get("beli") and p["bawah"] <= c[A.C] <= p["maks_beli"] \
                and c[A.T] - p["waktu"] <= P.AREA_BELI_BERLAKU_HARI * HARI:
            t["beli"] = True
            out.append(("beli", float(c[A.C])))
    return out
