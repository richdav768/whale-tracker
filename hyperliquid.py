"""Membaca data publik Hyperliquid. Tidak butuh API key dan tidak bisa membuka posisi apa pun."""
import asyncio
import collections
import heapq
import itertools
import json
import os
import zlib

import aiohttp

import pengaturan as P
import waktu

API = os.environ.get("HL_API", "https://api.hyperliquid.xyz")
PAPAN = os.environ.get("HL_PAPAN", "https://stats-data.hyperliquid.xyz/Mainnet/leaderboard")
WS = os.environ.get("HL_WS", "wss://api.hyperliquid.xyz/ws")

# prioritas antrean: angka kecil didahulukan
SEGERA, PANTAU, LATAR = 1, 5, 9


class GagalAPI(Exception):
    """Data tidak bisa dibaca setelah beberapa kali dicoba."""


def angka(x, bila=0.0):
    try:
        return float(x)
    except (TypeError, ValueError):
        return bila


class Pembatas:
    """Menjaga total bobot permintaan dalam 60 detik terakhir tidak melewati jatah, dengan antrean prioritas."""

    def __init__(self, jatah=P.JATAH_API, jendela=60.0):
        self.jatah, self.jendela = jatah, jendela
        self.log, self.jumlah = collections.deque(), 0.0
        self.antre, self.nomor = [], itertools.count()
        self.tahan, self.tugas, self.total = 0.0, None, 0.0

    def _buang(self, t):
        while self.log and self.log[0][0] <= t - self.jendela:
            self.jumlah -= self.log.popleft()[1]

    def catat(self, bobot):
        """Bobot tambahan yang baru diketahui setelah jawaban datang."""
        if bobot > 0:
            self.log.append((waktu.mono(), bobot))
            self.jumlah += bobot
            self.total += bobot

    def jeda(self, detik):
        self.tahan = max(self.tahan, waktu.mono() + detik)

    async def ambil(self, bobot, prioritas):
        janji = asyncio.get_running_loop().create_future()
        heapq.heappush(self.antre, (prioritas, next(self.nomor), bobot, janji))
        if self.tugas is None or self.tugas.done():
            self.tugas = asyncio.create_task(self._atur())
        await janji

    async def _atur(self):
        while self.antre:
            t = waktu.mono()
            self._buang(t)
            if t < self.tahan:
                await asyncio.sleep(min(self.tahan - t, 1))
                continue
            _, _, bobot, janji = self.antre[0]
            if janji.done():
                heapq.heappop(self.antre)
                continue
            if self.jumlah + bobot <= self.jatah or not self.log:
                heapq.heappop(self.antre)
                self.catat(bobot)
                janji.set_result(None)
                continue
            await asyncio.sleep(min(max(self.log[0][0] + self.jendela - t, 0.02), 0.5))


class Hyperliquid:
    def __init__(self, sesi, jatah=P.JATAH_API):
        self.sesi = sesi
        self.batas = Pembatas(jatah)
        self.pintu = asyncio.Semaphore(24)
        self.ditolak = 0                     # berapa kali kena "terlalu sering" (429)

    # -------------------------------------------------------------- permintaan dasar
    async def info(self, badan, bobot, prioritas=PANTAU, isi_per=None):
        """POST /info. isi_per: bobot tambahan 1 untuk tiap sekian baris jawaban."""
        salah = None
        for ke in range(5):
            await self.batas.ambil(bobot, prioritas)
            try:
                async with self.pintu:
                    async with self.sesi.post(f"{API}/info", json=badan, timeout=aiohttp.ClientTimeout(total=25)) as r:
                        if r.status == 200:
                            hasil = json.loads(await r.read())
                            if isi_per and isinstance(hasil, list):
                                self.batas.catat(len(hasil) / isi_per)
                            return hasil
                        salah = f"HTTP {r.status}"
                        if r.status == 429:
                            self.ditolak += 1
                            self.batas.jeda(4 * (ke + 1))
                            continue
                        if r.status in (400, 404, 422):
                            raise GagalAPI(f"{badan.get('type')}: {salah}")
            except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as e:
                salah = type(e).__name__
            await asyncio.sleep(0.6 * (ke + 1))
        raise GagalAPI(f"{badan.get('type')}: {salah}")

    # -------------------------------------------------------------- pasar
    async def pasar_perp(self, prioritas=SEGERA):
        """{koin: {mark, oi (dolar), vol}} untuk semua koin perp utama yang masih aktif"""
        meta, ctx = await self.info({"type": "metaAndAssetCtxs"}, 20, prioritas)
        hasil = {}
        for u, c in zip(meta["universe"], ctx):
            mark = angka(c.get("markPx"))
            if u.get("isDelisted") or mark <= 0:
                continue
            hasil[u["name"]] = {"mark": mark, "oi": angka(c.get("openInterest")) * mark, "vol": angka(c.get("dayNtlVlm"))}
        return hasil

    async def pasar_spot(self, prioritas=SEGERA):
        """{nomor token: {nama, px (dolar), vol}}"""
        meta, ctx = await self.info({"type": "spotMetaAndAssetCtxs"}, 20, prioritas)
        token = {t["index"]: t["name"] for t in meta["tokens"]}
        ctx_nama = {c.get("coin"): c for c in ctx if c.get("coin")}
        pasangan = []
        for i, u in enumerate(meta["universe"]):
            c = ctx_nama.get(u["name"]) or (ctx[i] if i < len(ctx) else {})
            px = angka(c.get("midPx")) or angka(c.get("markPx"))
            if px > 0 and len(u.get("tokens", [])) == 2:
                pasangan.append((u["tokens"][0], u["tokens"][1], px, angka(c.get("dayNtlVlm"))))
        hasil = {0: {"nama": "USDC", "px": 1.0, "vol": 1e12}}
        for putaran in range(2):             # pasangan USDC dulu, lalu pasangan stablecoin lain
            for dasar, kutip, px, vol in sorted(pasangan, key=lambda p: -p[3]):
                if dasar in hasil or kutip not in hasil or (putaran == 0 and kutip != 0):
                    continue
                hasil[dasar] = {"nama": token.get(dasar, "?"), "px": px * hasil[kutip]["px"], "vol": vol}
        for i, n in token.items():
            if i not in hasil and n.startswith("USD"):
                hasil[i] = {"nama": n, "px": 1.0, "vol": 1e12}
        for v in hasil.values():
            if v["nama"].startswith("USD") and 0.95 < v["px"] < 1.05:
                v["vol"] = 1e12              # stablecoin selalu dihitung sebagai saldo
        return hasil

    async def harga(self, prioritas=SEGERA):
        d = await self.info({"type": "allMids"}, 2, prioritas)
        return {k: angka(v) for k, v in d.items() if angka(v) > 0}

    async def candle(self, koin, interval, mulai, akhir, prioritas=SEGERA):
        """mulai/akhir dalam detik"""
        d = await self.info({"type": "candleSnapshot", "req": {"coin": koin, "interval": interval,
                                                                "startTime": int(mulai * 1000), "endTime": int(akhir * 1000)}}, 20, prioritas, 60)
        return sorted(d or [], key=lambda c: c["t"])

    # -------------------------------------------------------------- wallet
    async def posisi(self, w, prioritas=PANTAU):
        """{av, pos: {koin: (jumlah bertanda, entry, nilai, untung mengambang)}, sidik}"""
        return urai_posisi(await self.info({"type": "clearinghouseState", "user": w}, 2, prioritas))

    async def spot(self, w, prioritas=SEGERA):
        """[(nomor token, nama, jumlah)]"""
        d = await self.info({"type": "spotClearinghouseState", "user": w}, 2, prioritas)
        return urai_spot(d)

    async def mode(self, w, prioritas=SEGERA):
        """unifiedAccount / portfolioMargin / disabled / default / dexAbstraction"""
        return str(await self.info({"type": "userAbstraction", "user": w}, 20, prioritas))

    async def peran(self, w, prioritas=SEGERA):
        """(peran, alamat induk)"""
        d = await self.info({"type": "userRole", "user": w}, 60, prioritas) or {}
        return d.get("role", "user"), str((d.get("data") or {}).get("master", "")).lower()

    async def sub_akun(self, w, prioritas=SEGERA):
        """[(alamat, data posisi)]"""
        d = await self.info({"type": "subAccounts", "user": w}, 20, prioritas)
        return [(x["subAccountUser"].lower(), urai_posisi(x.get("clearinghouseState") or {})) for x in d or []]

    async def untung_rugi(self, w, prioritas=SEGERA):
        """(7 hari, 30 hari, total) dalam dolar, khusus trading perp"""
        d = {k: v for k, v in await self.info({"type": "portfolio", "user": w}, 20, prioritas) or []}

        def ambil(*nama):
            for n in nama:
                h = (d.get(n) or {}).get("pnlHistory") or []
                if h:
                    return angka(h[-1][1]) - angka(h[0][1])
            return 0.0
        return ambil("perpWeek", "week"), ambil("perpMonth", "month"), ambil("perpAllTime", "allTime")

    async def transaksi(self, w, mulai_ms, prioritas=SEGERA):
        """Maksimal 2.000 transaksi sejak mulai_ms, dari yang terlama."""
        d = await self.info({"type": "userFillsByTime", "user": w, "startTime": int(mulai_ms)}, 20, prioritas, 20) or []
        if len(d) > 1 and d[0]["time"] > d[-1]["time"]:
            d.reverse()
        return d

    async def lawan_transfer(self, w, mulai_ms, prioritas=SEGERA):
        """Alamat-alamat yang pernah transfer langsung dengan wallet ini."""
        d = await self.info({"type": "userNonFundingLedgerUpdates", "user": w, "startTime": int(mulai_ms)}, 20, prioritas, 20) or []
        hasil = set()
        for x in d:
            e = x.get("delta") or {}
            if e.get("type") in ("internalTransfer", "spotTransfer", "send", "subAccountTransfer"):
                hasil |= {str(e.get("user", "")).lower(), str(e.get("destination", "")).lower()}
        return hasil - {w, ""}

    async def staking(self, w, prioritas=SEGERA):
        """Jumlah HYPE yang di-staking"""
        d = await self.info({"type": "delegatorSummary", "user": w}, 20, prioritas) or {}
        return angka(d.get("delegated")) + angka(d.get("undelegated")) + angka(d.get("totalPendingWithdrawal"))

    async def keluarga_vault(self, w, prioritas=SEGERA):
        """Alamat vault beserta anak-anaknya"""
        d = await self.info({"type": "vaultDetails", "vaultAddress": w}, 20, prioritas) or {}
        anak = ((d.get("relationship") or {}).get("data") or {}).get("childAddresses") or []
        return [w] + [a.lower() for a in anak]

    # -------------------------------------------------------------- daftar wallet besar
    async def papan(self, tanda=None):
        """Leaderboard Hyperliquid (~40 MB). tanda = {etag, lm} dari unduhan terakhir; None kalau belum berubah.

        -> (daftar {alamat: [saldo, volume 7 hari, untung 7 hari, 30 hari, total]}, jumlah akun, tanda baru)
        """
        kepala = {"Accept-Encoding": "gzip, deflate"}
        if tanda and tanda.get("etag"):
            kepala["If-None-Match"] = tanda["etag"]
        if tanda and tanda.get("lm"):
            kepala["If-Modified-Since"] = tanda["lm"]
        salah = None
        for ke in range(3):
            try:
                async with self.sesi.get(PAPAN, headers=kepala, timeout=aiohttp.ClientTimeout(total=75)) as r:
                    if r.status == 304:
                        return None
                    if r.status != 200:
                        raise GagalAPI(f"leaderboard: HTTP {r.status}")
                    mentah = await r.read()
                    baru = {"etag": r.headers.get("ETag", ""), "lm": r.headers.get("Last-Modified", "")}
                return (*urai_papan(json.loads(mentah)), baru)
            except (aiohttp.ClientError, asyncio.TimeoutError, ValueError, KeyError, GagalAPI) as e:
                salah = str(e) or type(e).__name__
                await asyncio.sleep(1.5 * (ke + 1))
        raise GagalAPI(f"leaderboard: {salah}")

    # -------------------------------------------------------------- arus transaksi langsung
    async def arus(self, koin, tampung, berhenti):
        """Mendengarkan semua transaksi selama bot berjalan, menjumlahkan nilainya per wallet."""
        while not berhenti.is_set():
            try:
                async with self.sesi.ws_connect(WS, heartbeat=20, max_msg_size=0, timeout=aiohttp.ClientWSTimeout(ws_close=3)) as ws:
                    for c in koin:
                        await ws.send_json({"method": "subscribe", "subscription": {"type": "trades", "coin": c}})
                    while not berhenti.is_set():
                        try:
                            m = await ws.receive(timeout=2)
                        except asyncio.TimeoutError:
                            continue
                        if m.type != aiohttp.WSMsgType.TEXT:
                            break
                        d = json.loads(m.data)
                        if d.get("channel") == "trades":
                            for t in d.get("data") or []:
                                nilai = angka(t.get("px")) * angka(t.get("sz"))
                                for w in t.get("users") or []:
                                    tampung[w.lower()] = tampung.get(w.lower(), 0) + nilai
            except (aiohttp.ClientError, asyncio.TimeoutError, ValueError, OSError):
                pass
            if not berhenti.is_set():
                await asyncio.sleep(3)


# ------------------------------------------------------------------ mengurai jawaban
def urai_posisi(d):
    pos = {}
    for x in d.get("assetPositions") or []:
        p = x.get("position") or {}
        jumlah = angka(p.get("szi"))
        if jumlah:
            pos[p["coin"]] = (jumlah, angka(p.get("entryPx")), abs(angka(p.get("positionValue"))), angka(p.get("unrealizedPnl")))
    sidik = zlib.crc32("|".join(f"{k}:{v[0]}" for k, v in sorted(pos.items())).encode())
    return {"av": angka((d.get("marginSummary") or {}).get("accountValue")), "pos": pos, "sidik": sidik}


def urai_spot(d):
    hasil = []
    for b in (d or {}).get("balances") or []:
        if "token" in b and angka(b.get("total")):
            hasil.append((b["token"], b.get("coin", ""), angka(b["total"])))
    return hasil


def urai_papan(d):
    baris = d["leaderboardRows"]
    hasil = {}
    for r in baris:
        saldo = angka(r.get("accountValue"))
        if saldo < P.AV_PANTAU:
            continue
        v = {k: x or {} for k, x in r.get("windowPerformances") or []}
        hasil[r["ethAddress"].lower()] = [round(saldo), round(angka(v.get("week", {}).get("vlm")))] + [
            round(angka(v.get(k, {}).get("pnl"))) for k in ("week", "month", "allTime")]
    return hasil, len(baris)


def padanan_perp(nama, px, perp):
    """Token spot -> koin perp yang sama: UBTC -> BTC, HYPE -> HYPE, UBONK -> kBONK. Harganya harus cocok (+-10%)."""
    dasar = [nama] + ([nama[1:]] if nama.startswith("U") and len(nama) > 2 else [])
    calon = [(d, 1) for d in dasar if d in perp] + [("k" + d, 1000) for d in dasar if "k" + d in perp]
    if nama.startswith("U") and len(nama) >= 5:
        calon += [(p, 1) for p in perp if p.startswith(nama[1:])]
    calon += [(p, 1) for p in perp if len(p) >= 3 and nama.upper().endswith(p.upper())]
    for p, kali in calon:
        if perp[p]["mark"] > 0 and 0.9 <= px * kali / perp[p]["mark"] <= 1.1:
            return p
    return None
