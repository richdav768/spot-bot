"""Pengambil data: Binance (candle), CoinGecko (peringkat, suplai), DefiLlama (unlock, fee, TVL)."""
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import numpy as np
import requests
import analisa as A
import pengaturan as P

_sesi = requests.Session()
_sesi.headers["User-Agent"] = "Mozilla/5.0 (compatible; spot-swing-bot/1.0)"


def sekarang_ms():
    return int(time.time() * 1000)


class GagalAmbil(Exception):
    pass


def ambil(url, params=None, headers=None, coba=3, tunggu=20):
    """GET dengan percobaan ulang. Pesan error sengaja tidak memuat parameter/kunci."""
    akhir = "?"
    for n in range(coba):
        try:
            r = _sesi.get(url, params=params, headers=headers, timeout=tunggu)
            if r.status_code == 200:
                berat = int(r.headers.get("x-mbx-used-weight-1m") or 0)
                if berat > 4800:
                    time.sleep(20)
                return r.text
            akhir = f"HTTP {r.status_code}"
            if r.status_code in (400, 401, 403, 404, 451):
                break
            jeda = r.headers.get("Retry-After", "")
            time.sleep(min(60, int(jeda) if jeda.isdigit() else 3 * (n + 1) ** 2))
        except requests.RequestException as e:
            akhir = type(e).__name__
            time.sleep(1.5 * (n + 1))
    raise GagalAmbil(f"{url.split('?')[0]}: {akhir}")


def ambil_json(url, params=None, headers=None, **k):
    try:
        return json.loads(ambil(url, params, headers, **k))
    except ValueError:
        raise GagalAmbil(f"{url.split('?')[0]}: isi bukan JSON")


# ================================================================== BINANCE
HOST_BINANCE = ["https://data-api.binance.vision", "https://api.binance.com", "https://api-gcp.binance.com"]
_host = [None]


def _binance(path, params=None):
    urut = [_host[0]] if _host[0] else HOST_BINANCE
    salah = None
    for h in urut:
        try:
            x = ambil_json(h + path, params)
            _host[0] = h
            return x
        except GagalAmbil as e:
            salah = e
            if str(e).endswith("HTTP 400"):                           # simbol/parameter salah: host lain tidak akan membantu
                break
    raise salah


def candle(simbol, interval, limit=1000, mulai=None, akhir=None):
    """Candle yang SUDAH DITUTUP saja: [waktu, o, h, l, c, volume_usdt]."""
    q = {"symbol": simbol, "interval": interval, "limit": limit}
    if mulai is not None:
        q["startTime"] = int(mulai)
    if akhir is not None:
        q["endTime"] = int(akhir)
    x = _binance("/api/v3/klines", q)
    now = sekarang_ms()
    x = [[float(k[0]), float(k[1]), float(k[2]), float(k[3]), float(k[4]), float(k[7])] for k in x if k[6] < now]
    return np.array(x, float).reshape(-1, 6)


def candle_panjang(simbol, interval, mulai, akhir):
    potong, t = [], int(mulai)
    while t < akhir:
        x = candle(simbol, interval, 1000, t, akhir)
        if not len(x):
            break
        potong.append(x)
        t = int(x[-1, 0]) + A.MS[interval]
        if len(x) < 1000:
            break
    return np.vstack(potong) if potong else np.empty((0, 6))


def simbol_usdt(termasuk_delisting=False):
    info = _binance("/api/v3/exchangeInfo")
    return {s["baseAsset"]: s["symbol"] for s in info["symbols"]
            if s["quoteAsset"] == "USDT" and (termasuk_delisting or s["status"] == "TRADING")}


def harga(simbol):
    """Harga saat ini untuk satu pasangan."""
    return float(_binance("/api/v3/ticker/price", {"symbol": simbol})["price"])


def harga_semua():
    return {x["symbol"]: float(x["price"]) for x in _binance("/api/v3/ticker/price")}


def banyak(fungsi, daftar, pekerja=8):
    """Jalankan paralel; yang gagal dilewati. Hasil: {kunci: nilai}."""
    def satu(x):
        try:
            return x, fungsi(x)
        except (GagalAmbil, ValueError, IndexError, KeyError, TypeError):
            return x, None
    with ThreadPoolExecutor(pekerja) as ex:
        return {k: v for k, v in ex.map(satu, daftar) if v is not None}


# ================================================================== COINGECKO
CG = "https://api.coingecko.com/api/v3"
_cg_terakhir = [0.0]


def _coingecko(path, params=None):
    jeda = 0.8 if P.COINGECKO_API_KEY else 13.0     # tanpa kunci batasnya ±5 panggilan/menit
    lama = time.time() - _cg_terakhir[0]
    if lama < jeda:
        time.sleep(jeda - lama)
    try:
        h = {"x-cg-demo-api-key": P.COINGECKO_API_KEY} if P.COINGECKO_API_KEY else None
        return ambil_json(CG + path, params, h)
    finally:
        _cg_terakhir[0] = time.time()


def pasar_top():
    return _coingecko("/coins/markets", {"vs_currency": "usd", "order": "market_cap_desc", "page": 1,
                                         "per_page": P.RANK_WATCHLIST, "price_change_percentage": "7d"})


KATEGORI_BUANG = ["stablecoins", "wrapped-tokens", "liquid-staking-tokens", "tokenized-gold"]


def id_kategori_buang():
    hasil, gagal = set(), []
    for kat in KATEGORI_BUANG:
        try:
            for x in _coingecko("/coins/markets", {"vs_currency": "usd", "category": kat,
                                                   "order": "market_cap_desc", "per_page": 250, "page": 1}):
                hasil.add(x["id"])
        except GagalAmbil:
            gagal.append(kat)
    return sorted(hasil), gagal


def detail_koin(cg_id):
    return _coingecko(f"/coins/{cg_id}", {"localization": "false", "tickers": "false", "market_data": "true",
                                          "community_data": "false", "developer_data": "false"})


def volume_30_hari(cg_id):
    x = _coingecko(f"/coins/{cg_id}/market_chart", {"vs_currency": "usd", "days": 30, "interval": "daily"})
    return [float(v) for _, v in x["total_volumes"]]


JARINGAN = {"ethereum": "eth", "binance-smart-chain": "bsc", "solana": "solana", "base": "base",
            "arbitrum-one": "arbitrum", "polygon-pos": "polygon_pos", "avalanche": "avax",
            "optimistic-ethereum": "optimism", "sui": "sui-network", "the-open-network": "ton", "tron": "tron"}


def top10_holder(platforms):
    """Persentase suplai di 10 wallet terbesar, atau None kalau datanya tidak ada."""
    for nama, net in JARINGAN.items():
        alamat = (platforms or {}).get(nama)
        if not alamat:
            continue
        try:
            x = _coingecko(f"/onchain/networks/{net}/tokens/{alamat}/info")
            v = (((x.get("data") or {}).get("attributes") or {}).get("holders") or {}).get("distribution_percentage")
            if v and v.get("top_10") is not None:
                return float(v["top_10"])
        except (GagalAmbil, ValueError, TypeError, AttributeError):
            continue
    return None


STABIL_MANUAL = {"USDT", "USDC", "DAI", "FDUSD", "TUSD", "USDE", "USDS", "USD1", "PYUSD", "USDP", "BUSD", "EURI",
                 "EUR", "AEUR", "XUSD", "BFUSD", "RLUSD", "USDD", "FRAX", "GHO", "USDG", "USTC", "PAXG", "XAUT",
                 "WBTC", "WETH", "WBETH", "WEETH", "STETH", "WSTETH", "BNSOL", "CBBTC", "JITOSOL", "MSOL", "RETH",
                 "LBTC", "SOLVBTC", "WBNB", "BTCB", "KHYPE", "U"}
NAMA_BINANCE = {"SATS": "1000SATS", "CAT": "1000CAT", "CHEEMS": "1000CHEEMS", "BABYDOGE": "1MBABYDOGE",
                "BTT": "BTTC", "MIOTA": "IOTA", "RNDR": "RENDER", "MATIC": "POL", "BEAM": "BEAMX", "RON": "RONIN",
                "TONCOIN": "TON"}


def bersih_nama(simbol):
    return re.sub(r"^(1000000|1000|1M)(?=[A-Z])", "", simbol)


def petakan_koin(pasar, id_buang, simbol, harga):
    """
    Cocokkan daftar CoinGecko dengan pasangan USDT Binance. Harga harus cocok (selisih < 5%)
    supaya koin lain yang kebetulan punya simbol sama tidak tertukar.
    """
    buang, hasil = set(id_buang), {}
    for m in pasar:
        s = (m.get("symbol") or "").upper()
        rank, px = m.get("market_cap_rank"), m.get("current_price")
        if not s or not rank or not px or rank > P.RANK_WATCHLIST or s == "BTC":
            continue
        nama = (m.get("name") or "").lower()
        if m["id"] in buang or s in STABIL_MANUAL or re.search(r"\b(wrapped|bridged|staked|usd)\b", nama):
            continue
        dasar = next((b for b in (s, NAMA_BINANCE.get(s)) if b and b in simbol and simbol[b] in harga), None)
        if not dasar or s in hasil:
            continue
        kali = harga[simbol[dasar]] / px
        if not any(abs(kali / f - 1) < 0.05 for f in (1, 1000, 1_000_000)):
            continue
        hasil[s] = {"koin": s, "id": m["id"], "nama": m.get("name") or s, "rank": int(rank), "simbol": simbol[dasar],
                    "volume24": float(m.get("total_volume") or 0), "mcap": float(m.get("market_cap") or 0),
                    "fdv": float(m.get("fully_diluted_valuation") or 0),
                    "beredar": float(m.get("circulating_supply") or 0), "total": float(m.get("total_supply") or 0),
                    "maks": float(m.get("max_supply") or 0)}
    return hasil


def dominance(pasar):
    """BTC dominance sekarang dan perkiraan 7 hari lalu, dihitung dari top 250."""
    now = lalu = btc_now = btc_lalu = 0.0
    for m in pasar:
        c = m.get("market_cap") or 0
        ch = m.get("price_change_percentage_7d_in_currency")
        if not c or ch is None or ch <= -100:
            continue
        w = c / (1 + ch / 100)
        now, lalu = now + c, lalu + w
        if m["id"] == "bitcoin":
            btc_now, btc_lalu = c, w
    if not now or not btc_now:
        return None
    return {"sekarang": 100 * btc_now / now, "lalu": 100 * btc_lalu / lalu}


# ================================================================== DEFILLAMA
LLAMA = "https://api.llama.fi"
UNLOCK = "https://defillama-datasets.llama.fi"
AKHIRAN = ("protocol", "network", "finance", "foundation", "token", "dao", "chain", "exchange", "ai", "labs", "2")


def _slug(x):
    return re.sub(r"[^a-z0-9.]+", "-", x.lower()).strip("-")


def tebakan_slug(cg_id, nama):
    out = []
    for x in (cg_id, _slug(nama)):
        out.append(x)
        b = x.split("-")
        while len(b) > 1 and b[-1] in AKHIRAN:
            b = b[:-1]
            out.append("-".join(b))
    return list(dict.fromkeys(o for o in out if o))


def daftar_unlock():
    return ambil_json(UNLOCK + "/emissionsProtocolsList")


def unlock_30_hari(cg_id, nama, beredar, total, daftar, hari=P.UNLOCK_JENDELA_HARI):
    """
    Persen suplai beredar yang akan unlock dalam 30 hari (cliff + bertahap).
    persen None berarti datanya tidak tersedia, sehingga syarat wajib dianggap TIDAK terpenuhi.
    """
    if not beredar:
        return {"persen": None, "sumber": "suplai beredar tidak diketahui"}
    tebak = tebakan_slug(cg_id, nama)
    calon = [s for s in tebak if s in daftar]
    for t in tebak:
        calon += [s for s in daftar if s.startswith(t + "-") and s not in calon]
    for s in calon[:6]:
        try:
            x = ambil_json(f"{UNLOCK}/emissions/{s}", tunggu=40)
        except GagalAmbil:
            continue
        if x.get("gecko_id") != cg_id:
            continue
        seri = ((x.get("documentedData") or {}).get("data")) or []
        if not seri:
            continue
        kat = x.get("categories")
        lewati = set(kat.get("noncirculating") or []) if isinstance(kat, dict) else set()
        now = sekarang_ms() / 1000
        nanti = now + hari * 86400
        tambah = 0.0
        for lab in seri:
            if lab.get("label") in lewati:
                continue
            a = b = 0.0
            for r in lab.get("data") or []:
                if r["timestamp"] <= now:
                    a = float(r.get("unlocked") or 0)
                if r["timestamp"] <= nanti:
                    b = float(r.get("unlocked") or 0)
                else:
                    break
            tambah += max(0.0, b - a)
        return {"persen": 100 * tambah / beredar, "sumber": "DefiLlama"}
    if total and (total - beredar) / beredar * 100 <= P.UNLOCK_MAKS_PERSEN:
        return {"persen": max(0.0, (total - beredar) / beredar * 100), "sumber": "hampir semua suplai sudah beredar"}
    return {"persen": None, "sumber": "tidak ada data jadwal unlock"}


def fee_protokol(cg_id, nama):
    """Seri fee harian [[detik, usd], ...] dan pendapatan untuk pemegang token 30 hari."""
    for s in tebakan_slug(cg_id, nama)[:4]:
        try:
            x = ambil_json(f"{LLAMA}/summary/fees/{s}", {"dataType": "dailyFees"}, tunggu=40, coba=2)
        except GagalAmbil:
            continue
        if x.get("gecko_id") != cg_id:
            continue
        pemegang = 0.0
        try:
            y = ambil_json(f"{LLAMA}/summary/fees/{s}", {"dataType": "dailyHoldersRevenue"}, tunggu=40, coba=1)
            pemegang = float(y.get("total30d") or 0)
        except GagalAmbil:
            pass
        return {"slug": s, "seri": x.get("totalDataChart") or [], "pemegang30": pemegang}
    return None


def jaringan(cg_id):
    """Data chain kalau koin ini adalah token gas sebuah blockchain."""
    for c in ambil_json(LLAMA + "/v2/chains"):
        if cg_id in (c.get("gecko_id"), c.get("gasTokenGeckoId")):
            return c
    return None


def tvl_chain(nama):
    return [[x["date"], x["tvl"]] for x in ambil_json(f"{LLAMA}/v2/historicalChainTvl/{nama}", tunggu=40)]


def tvl_protokol(cg_id, nama):
    for s in tebakan_slug(cg_id, nama)[:3]:
        try:
            x = ambil_json(f"{LLAMA}/protocol/{s}", tunggu=60, coba=1)
        except GagalAmbil:
            continue
        if x.get("gecko_id") == cg_id and isinstance(x.get("tvl"), list):
            return [[r["date"], r["totalLiquidityUSD"]] for r in x["tvl"]]
    return None


# ================================================================== COINMARKETCAL (opsional)
def event_coinmarketcal(cg_id, simbol, hari=30):
    if not P.COINMARKETCAL_API_KEY:
        return []
    now = sekarang_ms() / 1000
    tgl = lambda d: datetime.fromtimestamp(now + d * 86400, timezone.utc).strftime("%d/%m/%Y")
    x = ambil_json("https://developers.coinmarketcal.com/v1/events",
                   {"coins": cg_id, "dateRangeStart": tgl(0), "dateRangeEnd": tgl(hari), "max": 20},
                   {"x-api-key": P.COINMARKETCAL_API_KEY, "Accept": "application/json"}, coba=1)
    out = []
    for e in (x.get("body") if isinstance(x, dict) else None) or []:
        if any((c.get("symbol") or "").upper() == simbol for c in e.get("coins") or []):
            j = e.get("title")
            j = j.get("en") if isinstance(j, dict) else j
            out.append(f"{j} ({str(e.get('date_event') or '')[:10]})")
    return out
