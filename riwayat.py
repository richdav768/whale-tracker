"""Menyusun transaksi satu wallet menjadi trade utuh (dibuka sampai habis ditutup), lalu menghitung statistiknya.

Patokannya `startPosition`: jumlah posisi menurut Hyperliquid tepat sebelum tiap transaksi. Kalau ada transaksi yang
tidak terbaca, trade yang tidak bisa diikuti dari awal sampai akhir dibuang, bukan ditebak.
"""
import statistics

import pengaturan as P

HARI_MS = 86_400_000
MAKS_TRADE = 5000
MAKS_TUTUPAN = 40


def _nol(x, acuan=0.0):
    return abs(x) <= max(1e-9, 1e-7 * abs(acuan))


def _perp(koin):
    """Hanya perp utama: bukan spot (@107, PURR/USDC), bukan HIP-3 (xyz:TSLA), bukan pasar outcome (#1, +1)."""
    return koin and koin[0] not in "@#+" and "/" not in koin and ":" not in koin


class Transaksi:
    __slots__ = ("t", "awal", "q", "px", "fee", "pnl", "tid")

    def __init__(self, f):
        self.t = int(f["time"])
        self.awal = float(f["startPosition"])
        self.q = float(f["sz"]) * (1 if f["side"] == "B" else -1)
        self.px = float(f["px"])
        self.fee = float(f.get("fee") or 0) if str(f.get("feeToken", "USDC")).startswith("USD") else 0.0
        self.pnl = float(f.get("closedPnl") or 0)
        self.tid = f.get("tid")


def _simpul(x):
    return 0.0 if abs(x) < 1e-9 else float(f"{x:.9g}")


def _rantai(kelompok, posisi):
    """Transaksi di milidetik yang sama harus menyambung: posisi akhir yang satu = posisi awal berikutnya.

    Urutan dari Hyperliquid dipakai kalau sudah menyambung. Kalau tidak, dicari urutan yang memakai semuanya.
    """
    if len(kelompok) == 1:
        return kelompok
    kini = posisi if posisi is not None else kelompok[0].awal
    for f in kelompok:
        if _simpul(f.awal) != _simpul(kini):
            break
        kini = f.awal + f.q
    else:
        return kelompok

    keluar, masuk = {}, {}
    for f in kelompok:
        keluar.setdefault(_simpul(f.awal), []).append(f)
        masuk[_simpul(f.awal + f.q)] = masuk.get(_simpul(f.awal + f.q), 0) + 1
    awal = _simpul(posisi) if posisi is not None and _simpul(posisi) in keluar else next(
        (k for k, v in keluar.items() if len(v) > masuk.get(k, 0)), _simpul(kelompok[0].awal))
    sisa = {k: v[::-1] for k, v in keluar.items()}
    tumpuk, hasil = [(awal, None)], []
    while tumpuk:                                        # jalur yang melewati setiap transaksi tepat satu kali
        titik, lewat = tumpuk[-1]
        if sisa.get(titik):
            f = sisa[titik].pop()
            tumpuk.append((_simpul(f.awal + f.q), f))
        else:
            tumpuk.pop()
            if lewat is not None:
                hasil.append(lewat)
    hasil.reverse()
    return hasil if len(hasil) == len(kelompok) else kelompok


class Riwayat:
    """Riwayat trade satu akun."""

    def __init__(self):
        self.kursor = 0          # waktu transaksi terakhir yang sudah dibaca (ms)
        self.tid = []            # nomor transaksi di waktu kursor, supaya tidak dobel
        self.penuh = False       # riwayat 90 hari sudah selesai diambil
        self.buka = {}           # {koin: posisi yang masih terbuka}
        self.trade = []          # [waktu tutup (detik), lama (detik), hasil %, nilai $, averaging down 0/1]
        self.tutupan = []        # rincian beberapa penutupan terakhir
        self.sidik = None        # sidik posisi saat terakhir diperbarui
        self.kapan = 0           # kapan terakhir diperbarui (detik)
        self.padat = False       # terlalu aktif untuk diperbarui terus di latar

    # -------------------------------------------------------------- simpan dan muat
    def jadi(self):
        return {k: getattr(self, k) for k in ("kursor", "tid", "penuh", "buka", "trade", "tutupan", "sidik", "kapan", "padat")}

    @classmethod
    def dari(cls, d):
        r = cls()
        for k, v in d.items():
            if hasattr(r, k):
                setattr(r, k, v)
        return r

    # -------------------------------------------------------------- memperbarui dari Hyperliquid
    async def perbarui(self, api, wallet, kini, prioritas, maks_halaman=6):
        """Mengambil transaksi baru sejak kursor. Pertama kali: 90 hari terakhir (maksimal 10.000 transaksi)."""
        mulai = self.kursor if self.kursor else int(kini * 1000) - P.RIWAYAT_HARI * HARI_MS
        jumlah = 0
        for _ in range(maks_halaman):
            d = await api.transaksi(wallet, mulai, prioritas)
            baru = [f for f in d if f["time"] > self.kursor or (f["time"] == self.kursor and f.get("tid") not in self.tid)]
            if baru:
                self.proses(baru)
                jumlah += len(baru)
                akhir = max(f["time"] for f in baru)
                tid = [f.get("tid") for f in baru if f["time"] == akhir]
                self.tid = (self.tid if akhir == self.kursor else []) + tid
                self.kursor = akhir
            if len(d) < 2000:
                break
            mulai = self.kursor if baru else self.kursor + 1
        if not self.kursor:
            self.kursor = int(kini * 1000) - 600_000
        self.padat = jumlah >= 2000 and self.penuh
        self.penuh = True
        self.kapan = int(kini)
        self.rapikan(kini)
        return jumlah

    def rapikan(self, kini):
        batas = kini - P.RIWAYAT_HARI * 86400
        self.trade = [t for t in self.trade if t[0] >= batas][-MAKS_TRADE:]

    # -------------------------------------------------------------- menyusun trade
    def proses(self, mentah):
        koin = {}
        for f in mentah:
            if _perp(f.get("coin", "")):
                koin.setdefault(f["coin"], []).append(Transaksi(f))
        ada = len(self.trade)
        for c, isi in koin.items():
            isi.sort(key=lambda f: f.t)                  # stabil: urutan dari Hyperliquid tetap terjaga
            i = 0
            while i < len(isi):
                j = i
                while j < len(isi) and isi[j].t == isi[i].t:
                    j += 1
                p = self.buka.get(c)
                for f in _rantai(isi[i:j], p["s"] if p else (0.0 if self.penuh else None)):
                    self._satu(c, f)
                i = j
        if len(self.trade) > ada:
            self.trade.sort(key=lambda t: t[0])

    def _satu(self, c, f):
        p = self.buka.get(c)
        if not _nol((p["s"] if p else 0.0) - f.awal, f.awal):
            # ada transaksi yang tidak terbaca: ikuti angka Hyperliquid, trade ini tidak dihitung ke statistik
            p = self.buka[c] = self._posisi(f.awal, f.px, 0, False) if not _nol(f.awal) else None
            if p is None:
                self.buka.pop(c, None)
        akhir = f.awal + f.q
        if _nol(akhir, f.awal):
            akhir = 0.0
        if p is None:
            if akhir:
                self._buka(c, akhir, f.px, f.t, f.fee)
        elif akhir and (akhir > 0) == (p["s"] > 0) and abs(akhir) > abs(p["s"]):
            self._tambah(p, abs(f.q), f.px, f.t, akhir)
            p["pnl"] -= f.fee
        elif akhir == 0:
            self._kurang(p, abs(p["s"]), f, f.fee)
            self._tutup(c, p, f)
        elif (akhir > 0) == (p["s"] > 0):
            self._kurang(p, abs(f.q), f, f.fee)
            p["s"] = akhir
        else:                                            # berbalik arah dalam satu transaksi
            bagian = abs(p["s"]) / abs(f.q)
            self._kurang(p, abs(p["s"]), f, f.fee * bagian)
            self._tutup(c, p, f)
            self._buka(c, akhir, f.px, f.t, f.fee * (1 - bagian))

    @staticmethod
    def _posisi(jumlah, px, t, lengkap):
        """s jumlah, e entry rata-rata, t dibuka, pk puncak, nv nilai terbesar, ta terakhir menambah,
        kq/kv jumlah dan nilai yang sudah dikurangi, l3/l10 kapan melewati $3 juta/$10 juta,
        ad averaging down aktif, e0 entry awal, adn total kejadian, adl rinciannya, adx posisi awal terbesar saat averaging down"""
        return {"s": jumlah, "e": px, "t": t, "ok": lengkap, "pk": abs(jumlah), "nv": abs(jumlah) * px, "pnl": 0.0, "ta": t,
                "kq": 0.0, "kv": 0.0, "l3": 0, "l10": 0, "adn": 0, "ad": 0, "e0": None, "adl": [], "adx": 0.0, "ep": None}

    def _buka(self, c, jumlah, px, t, fee):
        p = self.buka[c] = self._posisi(jumlah, px, t, True)
        p["pnl"] = -fee
        self._lewat(p, 0, abs(jumlah) * px, t)

    @staticmethod
    def _lewat(p, sebelum, sesudah, t):
        if sebelum < P.SUPER_POSISI_MIN <= sesudah:
            p["l3"] = t
        if sebelum < P.POSISI_MIN <= sesudah:
            p["l10"] = t

    def _tambah(self, p, q, px, t, akhir):
        arah = 1 if p["s"] > 0 else -1
        n0, e0 = abs(p["s"]), p["e"]
        if p["ad"] and p["e0"] and arah * (px - p["e0"]) > 0:       # harga kembali melewati entry awal: label dicabut
            p["ad"], p["e0"], p["ep"] = 0, None, None
        ep = p["ep"]
        if ep and t - ep["t"] > P.AD_JEDA_MENIT * 60_000:
            ep = p["ep"] = None
        acuan = ep["e"] if ep else e0
        if acuan and arah * (acuan - px) / acuan * 100 >= P.AD_HARGA_MIN:
            if ep is None:
                ep = p["ep"] = {"n": n0, "e": e0, "q": 0.0, "v": 0.0, "t": t, "x": 0}
            ep["q"] += q
            ep["v"] += q * px
            ep["t"] = t
            if not ep["x"] and ep["q"] >= P.AD_TAMBAH_MIN * ep["n"] * (1 - 1e-9):
                ep["x"] = 1
                p["adn"] += 1
                p["ad"] += 1
                p["adx"] = max(p["adx"], ep["n"])
                if p["e0"] is None:
                    p["e0"] = ep["e"]
                p["adl"] = p["adl"][-4:] + [{}]
            if ep["x"] and p["adl"]:
                rata = ep["v"] / ep["q"]
                p["adl"][-1] = {"n0": ep["n"], "e0": ep["e"], "q": ep["q"], "px": rata, "t": t,
                                "buruk": arah * (ep["e"] - rata) / ep["e"] * 100, "ke": p["adn"]}
        p["e"] = (n0 * e0 + q * px) / (n0 + q)
        p["s"] = akhir
        p["ta"] = t
        p["pk"] = max(p["pk"], abs(akhir))
        p["nv"] = max(p["nv"], abs(akhir) * p["e"])
        self._lewat(p, n0 * px, abs(akhir) * px, t)

    @staticmethod
    def _kurang(p, q, f, fee):
        p["pnl"] += f.pnl - fee
        p["kq"] += q
        p["kv"] += q * f.px

    def _tutup(self, c, p, f):
        del self.buka[c]
        lengkap = bool(p["ok"] and p["nv"])
        if lengkap:
            lama = max(1, (f.t - p["t"]) // 1000)
            ad = 1 if p["adn"] and p["adx"] >= P.AD_AWAL_MIN * p["pk"] else 0
            self.trade.append([f.t // 1000, lama, round(p["pnl"] / p["nv"] * 100, 3), round(p["nv"]), ad])
        self.tutupan = self.tutupan[-(MAKS_TUTUPAN - 1):] + [
            {"c": c, "sisi": "LONG" if p["s"] > 0 else "SHORT", "t0": p["t"], "t1": f.t, "px": f.px, "e": p["e"], "ok": lengkap,
             "pnl": round(p["pnl"], 2), "nv": p["nv"], "pk": p["pk"], "kq": p["kq"], "kv": p["kv"]}]

    def selaras(self, pos):
        """Memakai entry rata-rata dari Hyperliquid kalau jumlahnya cocok (penting untuk posisi yang dibuka sebelum data tersedia)."""
        for c, p in self.buka.items():
            if c in pos and pos[c][1] > 0 and _nol(pos[c][0] - p["s"], p["s"]):
                p["e"] = pos[c][1]
                if not p["ok"]:
                    p["nv"] = max(p["pk"], abs(p["s"])) * p["e"]


# ------------------------------------------------------------------ statistik gabungan (semua akun milik satu pemilik)
def statistik(daftar_trade, kini):
    """-> {n, w, avgw, avgl, avg (juta), holdj (jam, nilai tengah), adn}"""
    batas = kini - P.RIWAYAT_HARI * 86400
    tr = [t for d in daftar_trade for t in d if t[0] >= batas]
    if not tr:
        return dict(n=0, w=0, avgw=0.0, avgl=0.0, avg=0.0, holdj=None, adn=0)
    untung = [t[2] for t in tr if t[2] > 0]
    rugi = [-t[2] for t in tr if t[2] <= 0]
    return dict(n=len(tr), w=len(untung), avgw=statistics.fmean(untung) if untung else 0.0, avgl=statistics.fmean(rugi) if rugi else 0.0,
                avg=statistics.fmean(t[3] for t in tr) / 1e6, holdj=statistics.median(t[1] for t in tr) / 3600, adn=sum(t[4] for t in tr))
