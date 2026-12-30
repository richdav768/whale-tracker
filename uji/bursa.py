"""Hyperliquid tiruan dan Telegram tiruan, supaya bot bisa diuji utuh tanpa internet."""
import asyncio
import json
import re

from aiohttp import web

HARI = 86_400


class Bursa:
    def __init__(self, mulai):
        self.kini = mulai
        self.px, self.jejak, self.oi = {}, {}, {}
        self.w = {}
        self.token = [("USDC", 0, 1.0), ("HYPE", 150, None), ("UBTC", 197, None), ("UETH", 221, None), ("USDT0", 268, 1.0), ("SAMPAH", 300, 5.0)]
        self.tid = 0
        self.rusak = set()          # jenis permintaan yang sengaja digagalkan
        self.rusak_wallet = set()
        self.telegram_mati = False
        self.siar = []              # transaksi yang disiarkan lewat websocket
        self.pesan = []             # semua pesan Telegram
        self.ketikan = []           # perintah yang diketik pengguna dan belum dijawab
        self.menu, self.nomor_masuk = None, 500
        self.hitung = {}
        self.bobot = 0

    # ---------------------------------------------------------------- pasar
    def harga(self, koin, px):
        self.px[koin] = px
        self.jejak.setdefault(koin, [(self.kini - 100 * HARI, px)]).append((self.kini, px))

    def di(self, koin, t):
        j = self.jejak[koin]
        for (a, x), (b, y) in zip(j, j[1:]):
            if a <= t <= b:
                return x + (y - x) * (t - a) / (b - a) if b > a else y
        return j[-1][1] if t >= j[-1][0] else j[0][1]

    # ---------------------------------------------------------------- wallet
    def wallet(self, nama, tunai=5e6, papan=True, untung=(1e5, 1e6, 5e6), **k):
        alamat = "0x" + nama.encode().hex().ljust(40, "0")[:40]
        self.w[alamat] = dict(nama=nama, tunai=tunai, pos={}, fills=[], papan=papan, untung=untung, mode=k.get("mode", "default"), spot=k.get("spot", {}),
                              induk=k.get("induk"), transfer=k.get("transfer", []), staking=k.get("staking", 0), av=k.get("av"), vault=k.get("vault"))
        return alamat

    def trade(self, w, koin, q, px=None, t=None, fee=0.0, pecah=1):
        """q bertanda (+ beli, - jual). pecah: berapa transaksi di milidetik yang sama."""
        x, px = self.w[w], px or self.px[koin]
        t = int((t or self.kini) * 1000)
        for _ in range(pecah):
            d = round(q / pecah, 8)
            p = x["pos"].setdefault(koin, {"s": 0.0, "e": 0.0})
            s, pnl = p["s"], 0.0
            if s * d < 0:
                pnl = min(abs(d), abs(s)) * (px - p["e"]) * (1 if s > 0 else -1)
            baru = round(s + d, 8)
            if baru == 0:
                pass
            elif s * d >= 0:
                p["e"] = (abs(s) * p["e"] + abs(d) * px) / abs(baru)
            elif s * baru < 0:
                p["e"] = px
            biaya = abs(d) * px * fee
            self.tid += 1
            x["fills"].append(dict(coin=koin, px=repr(px), sz=repr(abs(d)), side="B" if d > 0 else "A", time=t, startPosition=repr(s), dir="-", closedPnl=repr(pnl),
                                   hash="0x0", oid=self.tid, crossed=True, fee=repr(biaya), tid=(self.tid * 7919) % 2**50, feeToken="USDC", twapId=None))
            x["tunai"] += pnl - biaya
            p["s"] = baru
            if not baru:
                del x["pos"][koin]

    def sejarah(self, w, n, menang, avgw, avgl, juta, jam, koin="ARB", ad=0):
        """Membuat n trade lama dengan win rate dan ukuran tertentu."""
        x = self.w[w]
        simpan = x["tunai"]
        for i in range(n):
            t = self.kini - (85 - 80 * i / max(1, n)) * HARI
            q = juta * 1e6 / 1.0
            naik = (avgw if i < menang else -avgl) / 100
            if i < ad:
                self.trade(w, koin, q / 2, 1.0, t)
                self.trade(w, koin, q / 2, 0.98, t + 61 * 60)
                e = 0.99
                self.trade(w, koin, -q, e * (1 + naik), t + jam * 3600)
            else:
                self.trade(w, koin, q, 1.0, t)
                self.trade(w, koin, -q, 1.0 * (1 + naik), t + jam * 3600)
        x["tunai"] = simpan

    def saldo_perp(self, x):
        return x["tunai"] + sum(p["s"] * (self.px[c] - p["e"]) for c, p in x["pos"].items())

    def negara(self, w):
        x = self.w.get(w) or dict(pos={}, tunai=0, mode="default")
        unified = x["mode"] in ("unifiedAccount", "portfolioMargin")
        av = "0.0" if unified else str(self.saldo_perp(x))
        r = {"accountValue": av, "totalNtlPos": "0", "totalRawUsd": "0", "totalMarginUsed": "0"}
        return {"marginSummary": r, "crossMarginSummary": r, "crossMaintenanceMarginUsed": "0", "withdrawable": "0", "time": int(self.kini * 1000),
                "assetPositions": [{"type": "oneWay", "position": {
                    "coin": c, "szi": str(p["s"]), "leverage": {"type": "cross", "value": 5}, "entryPx": f"{p['e']:.6g}" if p["e"] < 1000 else f"{p['e']:.1f}",
                    "positionValue": str(abs(p["s"]) * self.px[c]), "unrealizedPnl": str(p["s"] * (self.px[c] - p["e"])), "returnOnEquity": "0", "liquidationPx": None,
                    "marginUsed": "0", "maxLeverage": 40, "cumFunding": {"allTime": "0", "sinceOpen": "0", "sinceChange": "0"}}} for c, p in x["pos"].items()]}

    def spot(self, w):
        x = self.w.get(w) or dict(spot={}, mode="default", tunai=0)
        isi = dict(x["spot"])
        if x["mode"] in ("unifiedAccount", "portfolioMargin"):
            isi["USDC"] = isi.get("USDC", 0) + x["tunai"]
        nomor = {n: i for n, i, _ in self.token}
        return {"balances": [{"coin": n, "token": nomor[n], "total": str(v), "hold": "0.0", "entryNtl": "0.0"} for n, v in isi.items()]}

    # ---------------------------------------------------------------- jawaban /info
    async def info(self, req):
        d = await req.json()
        j, w = d["type"], str(d.get("user", "")).lower()
        self.hitung[j] = self.hitung.get(j, 0) + 1
        self.bobot += {"clearinghouseState": 2, "spotClearinghouseState": 2, "allMids": 2, "userRole": 60}.get(j, 20)
        if j in self.rusak or w in self.rusak_wallet:
            return web.Response(status=500)
        return web.json_response(self.jawab(j, w, d))

    def jawab(self, j, w, d):
        x = self.w.get(w)
        koin = list(self.px)
        if j == "metaAndAssetCtxs":
            return [{"universe": [{"name": c, "szDecimals": 3, "maxLeverage": 40, **({"isDelisted": True} if c == "MATI" else {})} for c in koin], "marginTables": []},
                    [{"markPx": str(self.px[c]), "midPx": str(self.px[c]), "openInterest": str(1e9 / self.px[c]), "dayNtlVlm": "1e9", "funding": "0"} for c in koin]]
        if j == "spotMetaAndAssetCtxs":
            harga = {"HYPE": self.px.get("HYPE", 40), "UBTC": self.px["BTC"], "UETH": self.px["ETH"], "USDT0": 1.0, "SAMPAH": 5.0}
            uni = [{"name": f"@{i}", "tokens": [i, 0], "index": i, "isCanonical": False} for n, i, _ in self.token if i]
            nama = {i: n for n, i, _ in self.token}
            return [{"tokens": [{"name": n, "index": i, "szDecimals": 2, "weiDecimals": 8} for n, i, _ in self.token], "universe": uni},
                    [{"coin": u["name"], "markPx": str(harga[nama[u["index"]]]), "midPx": str(harga[nama[u["index"]]]), "dayNtlVlm": "12.0" if nama[u["index"]] == "SAMPAH" else "9e7", "prevDayPx": "1"} for u in uni]]
        if j == "allMids":
            return {c: str(v) for c, v in self.px.items()} | {"@150": "40"}
        if j == "clearinghouseState":
            return self.negara(w)
        if j == "spotClearinghouseState":
            return self.spot(w)
        if j == "userAbstraction":
            return x["mode"] if x else "default"
        if j == "userRole":
            if not x:
                return {"role": "missing"}
            if x["vault"]:
                return {"role": "vault"}
            return {"role": "subAccount", "data": {"master": x["induk"]}} if x["induk"] else {"role": "user"}
        if j == "subAccounts":
            anak = [a for a, v in self.w.items() if v["induk"] == w]
            return [{"name": "s", "subAccountUser": a, "master": w, "clearinghouseState": self.negara(a), "spotState": self.spot(a)} for a in anak] or None
        if j == "portfolio":
            u = x["untung"] if x else (0, 0, 0)
            t = int(self.kini * 1000)
            h = lambda v: {"accountValueHistory": [[t, "1"]], "pnlHistory": [[t - 1000, "0.0"], [t, str(v)]], "vlm": "0"}
            return [["day", h(0)], ["week", h(1)], ["month", h(1)], ["allTime", h(1)], ["perpDay", h(0)], ["perpWeek", h(u[0])], ["perpMonth", h(u[1])], ["perpAllTime", h(u[2])]]
        if j == "userFillsByTime":
            f = [f for f in (x["fills"] if x else []) if f["time"] >= d["startTime"] and f["time"] <= self.kini * 1000]
            f.sort(key=lambda f: f["time"])
            return f[-10_000:][:2000]
        if j == "userNonFundingLedgerUpdates":
            t = int(self.kini * 1000)
            return [{"time": t, "hash": "0x", "delta": {"type": "deposit", "usdc": "5"}}] + \
                   [{"time": t, "hash": "0x", "delta": {"type": "send", "user": w, "destination": a, "token": "USDC", "amount": "1"}} for a in (x["transfer"] if x else [])]
        if j == "delegatorSummary":
            return {"delegated": str(x["staking"] if x else 0), "undelegated": "0.0", "totalPendingWithdrawal": "0.0", "nPendingWithdrawals": 0}
        if j == "vaultDetails":
            return {"name": "HLP", "vaultAddress": d["vaultAddress"], "relationship": {"type": "parent", "data": {"childAddresses": [a for a, v in self.w.items() if v["vault"] == "hlp"]}}}
        if j == "candleSnapshot":
            r = d["req"]
            det = {"1m": 60, "5m": 300, "15m": 900, "1h": 3600, "4h": 14400, "1d": 86400}[r["interval"]]
            hasil, t = [], int(r["startTime"] / 1000 // det * det)
            while t * 1000 <= r["endTime"] and t <= self.kini:
                a, b = self.di(r["coin"], t), self.di(r["coin"], min(t + det, self.kini))
                hasil.append({"t": t * 1000, "T": (t + det) * 1000 - 1, "s": r["coin"], "i": r["interval"], "o": str(a), "c": str(b), "h": str(max(a, b) * 1.0004), "l": str(min(a, b) * .9996), "v": "1", "n": 5})
                t += det
            return hasil[-5000:]
        raise web.HTTPUnprocessableEntity()

    # ---------------------------------------------------------------- leaderboard, websocket, Telegram
    async def papan(self, req):
        if "papan" in self.rusak:
            return web.Response(status=503)
        tanda = f'"{len([1 for v in self.w.values() if v["papan"]])}"'
        if req.headers.get("If-None-Match") == tanda:
            return web.Response(status=304)
        baris = []
        for a, v in self.w.items():
            if v["papan"]:
                av = v["av"] or self.saldo_perp(v) + sum(j * {"USDC": 1, "UBTC": self.px["BTC"], "UETH": self.px["ETH"], "HYPE": self.px["HYPE"], "USDT0": 1, "SAMPAH": 5}[n] for n, j in v["spot"].items())
                baris.append({"ethAddress": a.upper().replace("0X", "0x"), "accountValue": str(av), "displayName": None, "prize": 0,
                              "windowPerformances": [[k, {"pnl": "0", "roi": "0", "vlm": "100.0"}] for k in ("day", "week", "month", "allTime")]})
        return web.json_response({"leaderboardRows": baris}, headers={"ETag": tanda})

    async def ws(self, req):
        ws = web.WebSocketResponse()
        await ws.prepare(req)
        async for m in ws:
            s = json.loads(m.data).get("subscription", {})
            isi = [t for t in self.siar if t["coin"] == s.get("coin")]
            await ws.send_json({"channel": "subscriptionResponse", "data": {}})
            if isi:
                await ws.send_json({"channel": "trades", "data": isi})
        return ws

    def ketik(self, teks, chat=123):
        self.nomor_masuk += 1
        self.ketikan.append({"update_id": self.nomor_masuk, "message": {"message_id": 9000 + self.nomor_masuk, "date": int(self.kini), "chat": {"id": chat}, "text": teks}})

    async def telegram(self, req):
        cara = req.match_info["cara"]
        isi = {}
        if req.content_type.startswith("multipart"):
            async for p in await req.multipart():
                isi[p.name] = await p.read() if p.name == "photo" else (await p.text())
        else:
            isi = dict(await req.post())
        if req.match_info["token"] != "TOKEN":
            return web.json_response({"ok": False, "error_code": 401, "description": "Unauthorized"}, status=401)
        if self.telegram_mati:
            return web.Response(status=502, text="mati")
        if cara == "getMe":
            return web.json_response({"ok": True, "result": {"username": "whale_tracker_uji_bot"}})
        if cara == "getUpdates":
            self.ketikan = [u for u in self.ketikan if u["update_id"] >= int(isi.get("offset", 0))]
            if not self.ketikan:
                await asyncio.sleep(min(float(isi["timeout"]), .1))
            return web.json_response({"ok": True, "result": self.ketikan[:20]})
        if cara in ("setMyCommands", "sendChatAction"):
            self.menu = isi.get("commands", self.menu)
            return web.json_response({"ok": True, "result": True})
        teks = isi.get("caption") or isi.get("text") or ""
        assert isi["parse_mode"] == "HTML" and isi["chat_id"] == "123"
        polos = re.sub(r"</?(b|a)( href=\"[^\"]+\")?>", "", teks)
        assert "<" not in polos.replace("&lt;", ""), polos
        for t in ("b", "a"):
            assert len(re.findall(f"<{t}[ >]", teks)) == teks.count(f"</{t}>"), teks
        assert len(polos.encode("utf-16-le")) // 2 <= (1024 if cara == "sendPhoto" else 4096), len(polos)
        balas = json.loads(isi["reply_parameters"])["message_id"] if "reply_parameters" in isi else None
        self.pesan.append(dict(no=len(self.pesan) + 1, cara=cara, teks=polos, html=teks, suara=isi["disable_notification"] == "false", balas=balas, foto=isi.get("photo"), t=self.kini))
        return web.json_response({"ok": True, "result": {"message_id": len(self.pesan)}})

    def app(self):
        a = web.Application(client_max_size=2**26)
        a.router.add_post("/info", self.info)
        a.router.add_get("/papan", self.papan)
        a.router.add_get("/ws", self.ws)
        a.router.add_post("/bot{token}/{cara}", self.telegram)
        return a
