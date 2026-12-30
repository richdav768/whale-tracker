"""Data contoh (karangan) dari halaman yang sudah di-ACC. Dipakai perintah telegram-test dan pengujian."""
import random

from aturan import hitung, jarak

W = {"long": "0x12ab000000000000000000000000000000000000089ef"[:38] + "89ef", "short": "0x9c40" + "0" * 32 + "1fd2",
     "telat": "0x5de8" + "0" * 32 + "70b3", "hedge": "0xe1f7" + "0" * 32 + "3a56", "pair": "0x3b92" + "0" * 32 + "d81c",
     "kurang": "0xa705" + "0" * 32 + "44ee"}


def data():
    umum = dict(ad=0, e0=None, nambah=True, rugi=0, umur=600, sub=0)
    d = dict(
        long=dict(side="LONG", coin="BTC", size=15, entry=100_000, now=100_600, saldo=6.4, n=36, w=21, avgw=4, avgl=3, avg=8.2, total=19.5, p7=-.2, p30=1.1, ptot=8.3, label="ARAH JELAS", searah=1, holdj=48, adn=2, jam="30 Des 2026, 17.35 WIB", biji=11),
        short=dict(side="SHORT", coin="ETH", size=24, entry=3500, now=3486, saldo=12.5, n=58, w=35, avgw=5, avgl=3.4, avg=14, total=31, p7=.6, p30=2.4, ptot=15.2, label="ARAH JELAS", searah=1, holdj=18, adn=1, jam="30 Des 2026, 19.10 WIB", biji=5),
        telat=dict(side="LONG", coin="SOL", size=11, entry=200, now=205.2, saldo=4, n=14, w=8, avgw=9, avgl=5, avg=9, total=11, p7=-.1, p30=-.3, ptot=5.1, label="ARAH JELAS", searah=0, holdj=120, adn=3, jam="30 Des 2026, 21.05 WIB", biji=8),
        hedge=dict(side="SHORT", coin="BTC", size=15, entry=100_200, now=100_600, saldo=17, n=40, w=22, avgw=2.1, avgl=1.9, avg=11, total=15, p7=.1, p30=.4, ptot=3.7, label="HEDGE", searah=0, holdj=144, adn=0, jam="30 Des 2026, 22.40 WIB", biji=21,
                   pita="Dia juga pegang spot BTC $12 juta, jadi 80% short ini cuma pelindung. Taruhan bersihnya hanya $3 juta."),
        pair=dict(side="LONG", coin="ETH", size=15, entry=3500, now=3521, saldo=9, n=41, w=23, avgw=3.2, avgl=2.6, avg=12, total=30, p7=.3, p30=.7, ptot=4.4, label="PAIR TRADE", searah=0, holdj=40, adn=2, jam="31 Des 2026, 08.15 WIB", biji=3,
                  pita="Pasangannya SHORT BTC $15 juta. Dia bertaruh ETH lebih kuat dari BTC, bukan bahwa pasar akan naik."),
        kurang=dict(side="LONG", coin="HYPE", size=10.4, entry=40, now=40.56, saldo=2, n=7, w=6, avgw=3, avgl=2, avg=3.1, total=10.4, p7=.2, p30=.9, ptot=1.2, label="ARAH JELAS", searah=0, holdj=9, adn=0, jam="31 Des 2026, 10.25 WIB", biji=14))
    return {k: hitung({**umum, **v, "wallet": W[k]}) for k, v in d.items()}


def data_super(belah=False):
    w = [dict(grade="A", wallet="0x7e31" + "0" * 32 + "c204", size=5.1, entry=2.512, w=27, n=44),
         dict(grade="A", wallet="0x18bd" + "0" * 32 + "6e90", size=4.2, entry=2.490, w=30, n=51),
         dict(grade="B", wallet="0xc4a9" + "0" * 32 + "02f7", size=3.6, entry=2.500, w=17, n=33)]
    entry = sum(x["size"] for x in w) / sum(x["size"] / x["entry"] for x in w)
    raw, _, kat, _ = jarak("LONG", entry, 2.515)
    return dict(side="LONG", coin="XRP", w=w, entry=entry, now=2.515, raw=raw, kat=kat, rentang=4 * 3600 + 20 * 60,
                lawan_n=1 if belah else 0, lawan_jt=8.1, jam="31 Des 2026, 13.20 WIB", biji=19)


def candle(side, E, N, biji):
    """Candle karangan yang berakhir tepat di harga N."""
    s = 1 if side == "LONG" else -1
    m = (N / E - 1) * 100
    r = random.Random(biji)
    jalan = [(0, -1.1 * s), (9, -1.75 * s), (17, -1.2 * s), (25, -.7 * s), (33, -.05 * s), (39, -.3 * s), (46, m + .22 * s), (51, m)]
    tutup = []
    for i in range(52):
        for (a, pa), (b, pb) in zip(jalan, jalan[1:]):
            if a <= i <= b:
                v = pa + (pb - pa) * (i - a) / (b - a)
                break
        tutup.append(E * (1 + (v + r.uniform(-.12, .12)) / 100))
    tutup[-1] = N
    hasil, o = [], E * (1 - .011 * s)
    for c in tutup:
        hasil.append((o, max(o, c) + E * r.uniform(.0003, .0016), min(o, c) - E * r.uniform(.0003, .0016), c))
        o = c
    return hasil
