"""Pengujian aturan, teks, dan riwayat trade. Jalankan: python3 uji/tes.py"""
import asyncio
import json
import os
import random
import sys
import time

SINI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(SINI))
import contoh  # noqa: E402
import gambar  # noqa: E402
import pesan as T  # noqa: E402
from aturan import bersuara, hitung, jarak, label_posisi, nilai_wallet, tingkat_keluar  # noqa: E402
from hyperliquid import Pembatas, padanan_perp, urai_papan, urai_posisi, urai_spot  # noqa: E402
from riwayat import Riwayat, statistik  # noqa: E402

lulus = gagal = 0


def cek(nama, benar, ket=""):
    global lulus, gagal
    if benar:
        lulus += 1
    else:
        gagal += 1
        print(f"SALAH  {nama} {ket}")


def sama(nama, a, b):
    if a != b:
        for x, y in zip(a.split("\n") + [""] * 50, b.split("\n") + [""] * 50):
            if x != y:
                return cek(nama, False, f"\n   bot   : {x}\n   contoh: {y}")
    cek(nama, True)


# ------------------------------------------------------------------ 1. teks sama persis dengan halaman yang di-ACC
def tes_teks():
    acc = json.load(open(os.path.join(SINI, "pesan_acc.json"), encoding="utf-8"))
    S = contoh.data()
    teks = [T.sinyal(S[k]) for k in ("long", "short", "telat", "hedge", "pair", "kurang")]
    teks += [T.super_(contoh.data_super()), T.super_(contoh.data_super(True))]
    b = S["long"]
    teks += [T.berkurang(25, "LONG", "BTC", 110, 150, 101_800, 100_000), T.berkurang(50, "LONG", "BTC", 72, 150, 103_000, 100_000),
             T.berkurang(75, "LONG", "BTC", 35, 150, 103_900, 100_000),
             T.keluar("LONG", "BTC", 150, 104_200, 100_000, 477_300, 15e6, (24 + 20) * 3600)]
    umum = {k: b[k] for k in ("side", "coin", "n", "w", "avgw", "avgl", "avg", "p7", "p30", "ptot", "label", "searah", "holdj", "adn")}
    a1 = hitung(dict(umum, size=190 * .097, total=190 * .097 + 4.5, now=97_000, entry=18_880_000 / 190, saldo=6.4 - .45, ad=1, e0=100_000,
                     rugi=.45 / 5.95, nambah=True))
    a2 = hitung(dict(umum, size=250 * .0955, total=250 * .0955 + 4.5, now=95_500, entry=98_440, saldo=6.4 - .735, ad=2, e0=100_000,
                     rugi=.735 / 5.665, nambah=True))
    teks += [T.averaging(a1, dict(q=40, px=97_000, buruk=3, n0=150, e0=100_000), b["score"], 190),
             T.averaging(a2, dict(q=60, px=95_500, buruk=(1 - 95_500 / (18_880_000 / 190)) * 100, n0=190, e0=18_880_000 / 190), a1["score"], 250)]
    so = S["telat"]
    r = hitung(dict({k: v for k, v in so.items()}, now=200.6))
    r.update(pegang=55_000, puncak=55_000)
    teks += [T.kembali(r, dict(raw=so["raw"], score=so["score"], sisa=so["sisa"], kurang=False)),
             T.keluar("LONG", "SOL", 55_000, 193, 200, -385_000, 11e6, (3 * 24 + 4) * 3600),
             T.balik("SHORT", "ETH", 24, 3395, 3500, 720_000, 24e6, 30 * 3600, 12, 3395, True)]
    cek("jumlah pesan contoh", len(teks) == len(acc) == 17, f"{len(teks)} vs {len(acc)}")
    for i, (x, y) in enumerate(zip(teks, acc), 1):
        sama(f"pesan {i}: {y.splitlines()[0]}", T.polos(x), y)
    cek("skor contoh", [S[k]["score"] for k in S if k != "hedge"] == [71, 87, 63, 56, 39], [S[k]["score"] for k in S])
    cek("tautan", '<a href="https://hypurrscan.io/address/0x12ab' in T.html(teks[0]))
    cek("panjang caption", max(len(T.polos(t).encode("utf-16-le")) // 2 for t in teks) <= 1024)
    suara = [bersuara("sinyal", S[k]) for k in ("long", "short", "telat", "hedge", "pair", "kurang")]
    cek("suara sinyal pertama", suara == [False, True, False, False, False, False], suara)
    cek("suara lain", bersuara("super") and bersuara("keluar") and bersuara("balik") and not bersuara("averaging") and not bersuara("kembali", r))


# ------------------------------------------------------------------ 2. aturan di batas-batasnya
def tes_aturan():
    j = lambda s, e, n: jarak(s, e, n)[2:]
    cek("jarak long", [j("LONG", 100, x) for x in (102.01, 102, 101, 100.99, 100, 99.99, 98, 97.99)] ==
        [("SUDAH TELAT, JANGAN KEJAR", 0), ("HATI-HATI", 5), ("HATI-HATI", 5), ("MASIH DEKAT", 10), ("MASIH DEKAT", 10),
         ("LEBIH MURAH DARI WHALE", 10), ("LEBIH MURAH DARI WHALE", 10), ("WHALE SEDANG RUGI", 0)])
    cek("jarak short", [j("SHORT", 100, x)[0] for x in (97.9, 98.5, 99.5, 101, 102.1)] ==
        ["SUDAH TELAT, JANGAN KEJAR", "HATI-HATI", "MASIH DEKAT", "LEBIH MAHAL DARI WHALE", "WHALE SEDANG RUGI"])
    J = 1e6
    cek("arah jelas", label_posisi("BTC", {"BTC": 15 * J}, {}) == "ARAH JELAS")
    cek("hedge", label_posisi("BTC", {"BTC": -15 * J}, {"BTC": 7.5 * J}) == "HEDGE" and label_posisi("BTC", {"BTC": -15 * J}, {"BTC": 7.4 * J}) == "ARAH JELAS")
    cek("long dengan spot bukan hedge", label_posisi("BTC", {"BTC": 15 * J}, {"BTC": 20 * J}) == "ARAH JELAS")
    cek("pair", label_posisi("ETH", {"ETH": 15 * J, "BTC": -15 * J}, {}) == "PAIR TRADE")
    cek("selisih 71%", label_posisi("ETH", {"ETH": 30 * J, "BTC": -5 * J}, {}) == "ARAH JELAS")
    banyak = {f"K{i}": (5 if i % 2 else -5) * J for i in range(9)} | {"BTC": 10 * J}
    cek("market maker 10 posisi", label_posisi("BTC", banyak, {}) in ("MARKET MAKER", "ARAH JELAS"))
    seimbang = {f"K{i}": (4.2 if i % 2 else -3.8) * J for i in range(20)}
    cek("market maker 5%", label_posisi("K1", seimbang, {}) == "MARKET MAKER")
    cek("debu tidak dihitung", label_posisi("ETH", {"ETH": 15 * J, "BTC": -15 * J} | {f"D{i}": 500 for i in range(20)}, {}) == "PAIR TRADE")
    cek("nilai wallet", [nilai_wallet(*x) for x in ((1, 1, 3), (1, 1, 3.01), (1, 1, 4.99), (1, 1, 5), (-1, 1, 1), (1, -1, 1), (-1, -1, 1), (0, 1, 1))] == list("ABBCBBCB"))
    cek("tingkat keluar", [tingkat_keluar(x, 100) for x in (76, 75, 51, 50, 26, 25, 1)] == [0, 25, 25, 50, 50, 75, 75])
    d = dict(side="LONG", coin="BTC", size=20, entry=100, now=100, saldo=20, total=20, w=0, avgw=4, avgl=1, avg=10, p7=1, p30=1, ptot=1,
             label="ARAH JELAS", searah=2, holdj=10, adn=0, ad=0, e0=None, nambah=True, rugi=0)
    s = lambda **k: hitung({**d, **k})
    cek("skor penuh 100", s(n=60, w=50)["score"] == 100, s(n=60, w=50)["score"])
    cek("di bawah 30 trade maksimal 74", s(n=29, w=25)["score"] == 74 and s(n=30, w=26)["score"] > 74)
    cek("di bawah 10 trade EV tanpa poin", s(n=9, w=9)["kurang"] and s(n=9, w=9)["score"] <= 65)
    cek("rugi mengambang tepat 10% belum dipotong", s(n=60, w=50, rugi=.10)["conf"] == 100 and s(n=60, w=50, rugi=.101)["conf"] == 80)
    cek("averaging down 2x maksimal 59", s(n=60, w=50, ad=2, e0=100)["score"] <= 59)
    cek("averaging down: poin jarak dan tambah nol", s(n=60, w=50, ad=1, e0=100)["score"] == 100 - 10 - 6)
    cek("tidak menambah: conviction -30", s(n=60, w=50, nambah=False)["conv"] == 70)
    x = s(n=0)
    cek("tanpa riwayat tetap jalan", x["score"] >= 0 and x["kurang"] and "belum ada trade selesai" in T.sinyal({**x, "avg": 0, "holdj": None, "wallet": "0x" + "a" * 40, "gaya": None}))
    cek("batas kelas", [T and __import__("aturan").kelas(k) for k in (75, 74, 60, 59)] == ["KUAT", "CUKUP", "CUKUP", "LEMAH"])


# ------------------------------------------------------------------ 3. riwayat trade: dibandingkan dengan hitungan langsung
class Bursa:
    """Membuat transaksi acak seperti Hyperliquid, sambil mencatat jawabannya dengan cara yang sederhana."""

    def __init__(self, biji):
        self.r = random.Random(biji)
        self.fills, self.jawab, self.pos, self.t = [], [], {}, 1_790_000_000_000
        self.px = {"BTC": 100_000.0, "ETH": 3500.0, "kPEPE": 0.0123}

    def jalan(self, n):
        r = self.r
        for _ in range(n):
            if r.random() < .7:                      # sebagian transaksi terjadi di milidetik yang sama
                self.t += r.randint(1, 3_600_000)
            c = r.choice(list(self.px))
            self.px[c] *= 1 + r.uniform(-.02, .02)
            p = self.pos.get(c)
            s = p["s"] if p else 0.0
            acak = r.random()
            besar = round(r.uniform(.1, 5), 3)
            if s and acak < .35:
                q = -s                               # tutup semua
            elif s and acak < .55:
                q = -s * r.uniform(.1, .9)           # tutup sebagian
            elif s and acak < .63:
                q = -s * r.uniform(1.1, 2.5)         # berbalik arah
            elif s:
                q = (1 if s > 0 else -1) * besar     # menambah
            else:
                q = r.choice((1, -1)) * besar
            self.isi(c, round(q, 6), self.px[c])
        return self.fills

    def isi(self, c, q, px):
        p = self.pos.get(c)
        s = p["s"] if p else 0.0
        fee = round(abs(q) * px * .0004, 6)
        baru = s + q
        if abs(baru) < 1e-7:
            baru = 0.0
        tutup = min(abs(q), abs(s)) if s * q < 0 else 0.0
        pnl = tutup * (px - p["e"]) * (1 if s > 0 else -1) if tutup else 0.0
        self.fills.append({"coin": c, "px": repr(px), "sz": repr(abs(q)), "side": "B" if q > 0 else "A", "time": self.t, "startPosition": repr(s),
                           "closedPnl": repr(pnl), "fee": repr(fee), "feeToken": "USDC", "tid": self.r.getrandbits(50), "dir": "x"})
        if p:
            bagian = 1.0 if baru == 0 or baru * s > 0 else tutup / abs(q)
            p["pnl"] += pnl - fee * bagian
            if tutup and (baru == 0 or baru * s < 0):
                self.jawab.append((self.t // 1000, max(1, (self.t - p["t"]) // 1000), p["pnl"] / p["nv"] * 100, p["nv"], c))
                self.pos.pop(c)
                p = None
                if baru:
                    self.pos[c] = {"s": baru, "e": px, "t": self.t, "nv": abs(baru) * px, "pnl": -fee * (1 - bagian)}
            else:
                if not tutup:
                    p["e"] = (abs(s) * p["e"] + abs(q) * px) / abs(baru)
                p["s"] = baru
                p["nv"] = max(p["nv"], abs(baru) * p["e"])
        else:
            self.pos[c] = {"s": baru, "e": px, "t": self.t, "nv": abs(baru) * px, "pnl": -fee}


def tes_riwayat():
    for biji in range(300):
        b = Bursa(biji)
        fills = b.jalan(400)
        # urutan di dalam milidetik yang sama diacak, dan data datang per potongan
        r = random.Random(biji)
        kelompok = {}
        for f in fills:
            kelompok.setdefault(f["time"], []).append(f)
        for v in kelompok.values():
            r.shuffle(v)
        rata = [f for t in sorted(kelompok) for f in kelompok[t]]
        h = Riwayat()
        h.penuh = True                               # bursa buatan ini mulai dari nol, jadi posisi awalnya diketahui
        batas = sorted(r.sample(range(1, len(rata)), 4))
        batas = [next((i for i in range(x, len(rata)) if rata[i]["time"] != rata[i - 1]["time"]), len(rata)) for x in batas]
        for a, z in zip([0] + batas, batas + [len(rata)]):
            h.proses(rata[a:z])
            h = Riwayat.dari(json.loads(json.dumps(h.jadi())))
        a = sorted((t[0], t[1], round(t[2], 2), round(t[3], -1)) for t in h.trade)
        z = sorted((t[0], t[1], round(t[2], 2), round(t[3], -1)) for t in b.jawab)
        beda = [(x, y) for x, y in zip(a, z) if x[:2] != y[:2] or abs(x[2] - y[2]) > .02 or abs(x[3] - y[3]) > 20]
        cek(f"trade acak {biji}", len(a) == len(z) and not beda, f"{len(a)} vs {len(z)} {beda[:2]}")
        cek(f"posisi terbuka {biji}", {c: round(p["s"], 5) for c, p in h.buka.items()} == {c: round(p["s"], 5) for c, p in b.pos.items()})
        cek(f"entry {biji}", all(abs(h.buka[c]["e"] / p["e"] - 1) < 1e-9 for c, p in b.pos.items()))

    for biji in range(100):
        b = Bursa(biji)
        h = Riwayat()
        h.proses(b.jalan(300))
        cek(f"urutan asli {biji}", sorted(t[:2] for t in h.trade) == sorted(list(t[:2]) for t in b.jawab))

    # transaksi hilang di tengah: trade yang tidak utuh dibuang, sisanya tetap benar
    b = Bursa(999)
    b.jalan(300)
    hilang = b.fills[:100] + b.fills[130:]
    h = Riwayat()
    h.proses(hilang)
    benar = {(t[0], t[1]) for t in b.jawab}
    cek("transaksi hilang tidak menghasilkan trade palsu", all((t[0], t[1]) in benar for t in h.trade) and 0 < len(h.trade) < len(b.jawab), f"{len(h.trade)}/{len(b.jawab)}")

    # posisi yang sudah terbuka sebelum data dimulai tidak dihitung
    h = Riwayat()
    f = lambda t, s, q, px, pnl=0: {"coin": "BTC", "px": str(px), "sz": str(abs(q)), "side": "B" if q > 0 else "A", "time": t, "startPosition": str(s), "closedPnl": str(pnl), "fee": "0", "feeToken": "USDC", "tid": t}
    h.proses([f(1000, 5, -5, 100, 50), f(2000, 0, 3, 100), f(3_602_000, 3, -3, 110, 30)])
    cek("posisi sebelum data dibuang", len(h.trade) == 1 and h.trade[0][1] == 3600 and h.trade[0][2] == 10.0, h.trade)
    h.proses([f(4_000_000, 0, -2, 100) | {"coin": "@107"}, f(4_000_001, 0, 2, 100) | {"coin": "xyz:TSLA"}, f(4_000_002, 0, 2, 100) | {"coin": "PURR/USDC"}])
    cek("spot dan HIP-3 dilewati", not h.buka)

    st = statistik([[[1000, 7200, 4.0, 10e6, 0], [2000, 3600, -3.0, 6e6, 1], [3000, 10800, 0.0, 8e6, 0]]], 3000)
    cek("statistik", st == dict(n=3, w=1, avgw=4.0, avgl=1.5, avg=8.0, holdj=2.0, adn=1), st)
    cek("trade lama tidak dihitung", statistik([[[0, 1, 1, 1, 0]]], 91 * 86400)["n"] == 0)


# ------------------------------------------------------------------ 4. averaging down
def tes_averaging():
    M = 60_000
    f = lambda t, s, q, px, pnl=0: {"coin": "BTC", "px": str(px), "sz": str(abs(q)), "side": "B" if q > 0 else "A", "time": t * M, "startPosition": str(s), "closedPnl": str(pnl), "fee": "0", "feeToken": "USDC", "tid": t}
    h = Riwayat()
    h.proses([f(1, 0, 150, 100_000), f(400, 150, 40, 97_000)])
    p = h.buka["BTC"]
    cek("contoh 1: 150 + 40 BTC di 97.000", p["ad"] == 1 and p["e0"] == 100_000 and round(p["e"]) == 99_368 and round(p["adl"][-1]["buruk"], 1) == 3.0 and p["adl"][-1]["n0"] == 150, p)
    h.proses([f(700, 190, 60, 95_500)])
    p = h.buka["BTC"]
    cek("contoh 2: tambah 60 BTC di 95.500", p["ad"] == 2 and p["e0"] == 100_000 and round(p["e"]) == 98_440 and round(p["adl"][-1]["buruk"], 1) == 3.9 and p["adl"][-1]["q"] == 60, p)
    h.proses([f(710, 250, 30, 95_400)])
    cek("mencicil dalam 60 menit tetap satu kejadian", h.buka["BTC"]["ad"] == 2 and h.buka["BTC"]["adl"][-1]["q"] == 90)
    h.proses([f(900, 280, 10, 100_100)])
    cek("harga kembali melewati entry awal: label dicabut", h.buka["BTC"]["ad"] == 0 and h.buka["BTC"]["e0"] is None and h.buka["BTC"]["adn"] == 2)
    h.proses([f(1000, 290, -290, 99_000, 100)])
    cek("trade tercatat averaging down", h.trade[-1][4] == 1)
    h = Riwayat()
    h.proses([f(1, 0, 150, 100_000), f(400, 150, 40, 99_100)])
    cek("harga berdekatan (0,9%) tidak kena", h.buka["BTC"]["ad"] == 0)
    h = Riwayat()
    h.proses([f(1, 0, 150, 100_000), f(400, 150, 14, 97_000)])
    cek("tambah 9% tidak kena", h.buka["BTC"]["ad"] == 0)
    h.proses([f(410, 164, 2, 97_000)])
    cek("dicicil sampai 10% kena", h.buka["BTC"]["ad"] == 1)
    h = Riwayat()
    h.proses([f(1, 0, -100, 100_000), f(400, -100, -20, 102_000)])
    cek("short: menambah saat harga naik", h.buka["BTC"]["ad"] == 1 and round(h.buka["BTC"]["adl"][-1]["buruk"], 1) == 2.0)
    h = Riwayat()
    h.proses([f(1, 0, -100, 100_000), f(400, -100, -50, 96_000)])
    cek("short: menambah saat untung bukan averaging down", h.buka["BTC"]["ad"] == 0)


# ------------------------------------------------------------------ 5. mengurai data dan pembatas jatah
def tes_data():
    d = {"marginSummary": {"accountValue": "5000000.5"}, "assetPositions": [{"type": "oneWay", "position": {
        "coin": "BTC", "szi": "-150.5", "entryPx": "100000.0", "positionValue": "15050000.0", "unrealizedPnl": "-1000.0", "leverage": {"type": "cross", "value": 5}, "liquidationPx": None}}]}
    x = urai_posisi(d)
    cek("urai posisi", x["av"] == 5000000.5 and x["pos"]["BTC"] == (-150.5, 100000.0, 15050000.0, -1000.0))
    cek("posisi kosong", urai_posisi({})["pos"] == {} and urai_posisi({"assetPositions": None})["av"] == 0)
    cek("urai spot", urai_spot({"balances": [{"coin": "USDC", "token": 0, "total": "100.0"}, {"coin": "+12", "total": "5"}, {"coin": "UBTC", "token": 197, "total": "0.0"}]}) == [(0, "USDC", 100.0)])
    a, n = urai_papan({"leaderboardRows": [{"ethAddress": "0xAB", "accountValue": "2000000.0", "windowPerformances": [["day", {"vlm": "5"}], ["week", {"vlm": "7.0"}], ["month", {"pnl": "-3.2"}]], "displayName": None},
                                            {"ethAddress": "0xCD", "accountValue": "1000.0", "windowPerformances": []}]})
    cek("urai leaderboard", a == {"0xab": [2000000, 7, 0, -3, 0]} and n == 2, a)
    perp = {k: {"mark": v} for k, v in dict(BTC=100_000, ETH=3500, HYPE=40, FARTCOIN=1.0, kBONK=.02, PUMP=.005, UNI=8, S=.5).items()}
    cek("token spot ke koin perp", [padanan_perp(*x, perp) for x in (("UBTC", 100_100), ("UETH", 3490), ("HYPE", 40.1), ("UFART", 1.01), ("UBONK", .00002), ("UPUMP", .005), ("UNI", 8),
                                                                     ("kHYPE", 41), ("BTC", 5), ("PURR", .1), ("USDT0", 1.0), ("STHYPE", 40))] ==
        ["BTC", "ETH", "HYPE", "FARTCOIN", "kBONK", "PUMP", "UNI", "HYPE", None, None, None, "HYPE"])

    async def pembatas():
        p = Pembatas(100, .5)
        log = []

        async def minta(i, b, prio):
            await p.ambil(b, prio)
            log.append((time.monotonic(), b, prio))
        await asyncio.gather(*[minta(i, 10, 9 if i % 2 else 1) for i in range(40)])
        for t, _, _ in log:
            if sum(b for u, b, _ in log if t - .495 < u <= t) > 100:
                return False
        return [x[2] for x in log[:20]] == [1] * 20 and .9 < log[-1][0] - log[0][0] < 2.5
    cek("jatah API dijaga dan yang penting didahulukan", asyncio.run(pembatas()))


# ------------------------------------------------------------------ 6. format angka
def tes_format():
    cek("juta", [T.juta(x) for x in (15, 15.04, 8.2, .4, .04, 1234.5)] == ["$15 juta", "$15 juta", "$8,2 juta", "$0,4 juta", "$40 ribu", "$1,2 miliar"])
    cek("harga", [T.harga(x) for x in (100_600, 205.2, 40.56, 2.515, .012345, 1.0)] == ["100.600", "205,20", "40,56", "2,515", "0,01235", "1,000"], [T.harga(x) for x in (.012345,)])
    cek("nol tanpa minus", T.idn(-.04) == "0,0" and T.idn(-.04, 1, True) == "+0,0")
    cek("tanda HTML aman", T.html("a<b & **c>d**") == "a&lt;b &amp; <b>c&gt;d</b>")
    cek("hedge penuh", T.kalimat_hedge("BTC", 15, 20) == "Dia juga pegang spot BTC $20 juta, jadi seluruh short ini cuma pelindung.")
    cek("pair short", T.kalimat_pair("BTC", "SHORT", [("ETH", 15)]) == "Pasangannya LONG ETH $15 juta. Dia bertaruh BTC lebih lemah dari ETH, bukan bahwa pasar akan turun.")
    cek("pair banyak", "SHORT BTC $9 juta, SHORT SOL $5 juta dan 2 posisi lain" in T.kalimat_pair("ETH", "LONG", [("BTC", 9), ("SOL", 5), ("XRP", 1), ("DOGE", 1)]))


# ------------------------------------------------------------------ 7. gambar
def tes_gambar():
    from PIL import Image
    import io
    S = contoh.data()
    for k, s in S.items():
        im = Image.open(io.BytesIO(gambar.buat("sinyal", s, contoh.candle(s["side"], s["entry"], s["now"], s["biji"]))))
        cek(f"gambar {k}", im.width == 1620 and 2300 < im.height < 2800 and im.width + im.height < 10_000, im.size)
    d = contoh.data_super(True)
    im = Image.open(io.BytesIO(gambar.buat("super", d, contoh.candle("LONG", d["entry"], d["now"], 19))))
    cek("gambar super", im.width == 1620 and im.height > 1900, im.size)


if __name__ == "__main__":
    for f in (tes_teks, tes_aturan, tes_riwayat, tes_averaging, tes_data, tes_format) + (() if "cepat" in sys.argv else (tes_gambar,)):
        sebelum = lulus, gagal
        f()
        print(f"{f.__name__[4:]:<10} {lulus - sebelum[0]} lulus, {gagal - sebelum[1]} gagal")
    print(f"\n{lulus} pemeriksaan lulus, {gagal} gagal")
    sys.exit(1 if gagal else 0)
