"""Satu putaran Whale Tracker: baca semua wallet besar, bandingkan dengan putaran sebelumnya, kirim notif.

Istilah: `pemilik` = satu orang/lembaga. Kalau sebuah alamat adalah sub-akun, pemiliknya adalah akun induknya, dan
posisi semua akunnya dijumlahkan. Kebanyakan pemilik hanya punya satu akun.
"""
import asyncio
import collections
import traceback

import catatan
import gambar
import pengaturan as P
import pesan as T
import waktu
from aturan import bersuara, hitung, jarak, label_posisi, nilai_wallet, tingkat_keluar
from hyperliquid import LATAR, PANTAU, SEGERA, GagalAPI, padanan_perp
from riwayat import Riwayat, statistik
from perintah import Penjawab
from telegram import GagalKirim

UNIFIED = ("unifiedAccount", "portfolioMargin")
JAM = 3600
NOL = (0, 0, 0)                              # (jumlah, entry, nilai) kalau tidak ada posisi


def kunci(o, c, sisi):
    return f"{o}|{c}|{sisi}"


def sisi_dari(jumlah):
    return "LONG" if jumlah > 0 else "SHORT"


def gabung(daftar):
    """[{koin: (jumlah, entry, nilai)}, ...] dari beberapa akun -> satu posisi bersih per koin"""
    kumpul = collections.defaultdict(list)
    for pos in daftar:
        for c, v in pos.items():
            kumpul[c].append(v)
    hasil = {}
    for c, isi in kumpul.items():
        if len(isi) == 1:
            hasil[c] = tuple(isi[0][:3])
            continue
        bersih = sum(v[0] for v in isi)
        kotor = sum(abs(v[0]) for v in isi)
        if abs(bersih) <= 1e-9 * kotor:
            continue
        searah = [v for v in isi if v[0] * bersih > 0]
        entry = sum(abs(v[0]) * v[1] for v in searah) / sum(abs(v[0]) for v in searah)
        px = max(isi, key=lambda v: v[2])
        hasil[c] = (bersih, entry, abs(bersih) * px[2] / abs(px[0]))
    return hasil


class Pelacak:
    def __init__(self, api, tg, st, riw, papan, cetak=print):
        self.api, self.tg, self.st, self.riw, self.papan, self.cetak = api, tg, st, riw, papan, cetak
        self.baru, self.gagal, self.awal = {}, set(), {}
        self.perp, self.token, self.mids, self.mids_t = {}, {}, {}, -1e9
        self.milik = {}
        self.saldo_simpan, self.untung = {}, {}
        self.gembok, self.segar = {}, {}
        self.gagal_kini = set()              # pekerjaan yang gagal di putaran ini
        self.arus, self.berhenti = {}, asyncio.Event()
        self.kerjakan = set()                # posisi yang sudah ditangani di putaran ini
        self.hasil = None                    # isi hasil.csv
        self.terkirim, self.galat, self.dicek, self.telegram_ditolak = 0, 0, 0, None
        self.jeda, self.longgar, self.latar_sisa = 0, False, 0
        self.lap_selesai = False             # pengecekan wallet di putaran ini sudah selesai (untuk /status)

    # ================================================================ urutan satu putaran
    async def putaran(self):
        self.t0 = waktu.mono()
        st = self.st
        kini = waktu.sekarang()
        self.jeda = kini - st["cek"] if st["cek"] else 0
        if not st["mulai"]:
            st["mulai"] = int(kini)
        await self.muat_pasar()
        dengar = asyncio.create_task(self.api.arus(self.koin_ramai(), self.arus, self.berhenti))
        unduh = asyncio.create_task(self.unduh_papan())
        penjawab = Penjawab(self)
        penjawab.mulai()
        try:
            async with asyncio.timeout(P.BATAS_PUTUS):
                await self.kirim_tertunda()
                if st["aktif"]:                      # yang penting dulu, tanpa menunggu unduhan leaderboard
                    self.susun_milik()
                    await self.jalankan(self.gelombang(penting=True))
                    await self.aman(self.cek_kembali())
                self.pasang_papan(await unduh)
                self.susun_milik()
                await self.jalankan(self.gelombang())
                await self.aman(self.cek_kembali())
                await self.aman(self.cek_calon())
                await self.aman(self.nilai_hasil())
                if not st["aktif"] and self.dicek and self.dicek >= 0.8 * (self.dicek + len(self.gagal)):
                    st["aktif"] = True
                    await self.kirim(T.aktif(self.dicek, len(st["dasar"])), True)
                st["cek"] = int(kini)
                st["lap"], self.lap_selesai = {"t": int(waktu.sekarang()), "n": self.dicek, "g": len(self.gagal)}, True
                self.bersihkan()
                self.simpan(penting=True)            # catatan penting disimpan dulu sebelum pekerjaan latar
                await self.latar()
                if self.sisa(P.DENGAR_MIN) > 0:
                    await asyncio.sleep(self.sisa(P.DENGAR_MIN))
                await self.aman(self.cek_calon())
        except TimeoutError:
            self.cetak("  waktu putaran habis, sisanya dilanjutkan di putaran berikutnya")
        finally:
            self.berhenti.set()
            await penjawab.selesai(min(30, self.sisa(P.BATAS_PUTUS)))
            for t in (dengar, unduh):
                t.cancel()
            await asyncio.gather(dengar, unduh, return_exceptions=True)
            self.simpan()

    async def jalankan(self, gelombang):
        for kelompok in gelombang:
            if self.sisa(P.BATAS_KERAS - 30) <= 0:
                return
            await self.cek(kelompok)
            await self.proses(kelompok)
            await self.aman(self.cek_super())

    def sisa(self, batas):
        return batas - (waktu.mono() - self.t0)

    async def aman(self, kerja):
        """Satu bagian yang gagal tidak boleh menghentikan bagian lain."""
        try:
            await kerja
        except GagalAPI as e:
            self.cetak(f"  data belum terbaca, dicoba lagi putaran berikutnya: {e}")
        except TimeoutError:
            raise
        except Exception:
            self.galat += 1
            self.cetak(traceback.format_exc())

    # ================================================================ data awal
    async def muat_pasar(self):
        self.perp, self.token, self.mids = await asyncio.gather(self.api.pasar_perp(), self.api.pasar_spot(), self.api.harga())
        self.mids_t = waktu.mono()
        v = self.st["vault_mm"]
        if waktu.sekarang() - v["t"] > 86400:
            try:
                self.st["vault_mm"] = {"t": int(waktu.sekarang()), "a": await self.api.keluarga_vault(P.HLP)}
            except GagalAPI:
                if not v["a"]:
                    v["a"] = [P.HLP]

    def koin_ramai(self):
        """Koin yang cukup besar untuk memuat posisi jutaan dolar."""
        return [c for c, v in sorted(self.perp.items(), key=lambda x: -x[1]["oi"]) if v["oi"] >= P.SUPER_POSISI_MIN][:250]

    async def unduh_papan(self):
        try:
            return await self.api.papan(self.papan.get("tanda") if self.papan.get("a") else None)
        except GagalAPI as e:
            self.cetak(f"  {e}. Memakai daftar wallet terakhir ({len(self.papan.get('a', {}))}).")

    def pasang_papan(self, d):
        if d:
            self.papan.update(a=d[0], jumlah=d[1], tanda=d[2])
        ak, kini = self.st["akun"], int(waktu.sekarang())
        for a, v in self.papan.get("a", {}).items():
            r = ak.setdefault(a, {})
            r["av"], r["v"], r["l"] = v[0], int(v[1] > 0), kini

    async def harga(self, c):
        if waktu.mono() - self.mids_t > 20:
            try:
                self.mids = await self.api.harga()
                self.mids_t = waktu.mono()
            except GagalAPI:
                pass
        return self.mids.get(c) or self.perp[c]["mark"]

    # ================================================================ daftar wallet
    def pemilik(self, a):
        return self.st["akun"].get(a, {}).get("m") or a

    def susun_milik(self):
        self.milik = collections.defaultdict(list)
        for a in self.st["akun"]:
            self.milik[self.pemilik(a)].append(a)

    def sinyal_aktif(self, akun=None):
        s = [x for x in self.st["sinyal"].values() if not x["usai"]]
        return s if akun is None else [x for x in s if set(x["ak"]) & set(akun)]

    def gelombang(self, penting=False):
        """Wallet diurutkan dari yang paling penting, per kelompok 200. penting=True: hanya yang dipantau atau punya posisi besar."""
        ak = self.st["akun"]
        dipantau = {a for s in self.sinyal_aktif() for a in s["ak"]}
        masuk = {m["o"] for m in self.st["masuk"]}
        unit = []
        for o, akun in self.milik.items():
            if all(a in self.baru or a in self.gagal for a in akun):
                continue
            r = [ak[a] for a in akun]
            av = max(x.get("av", 0) for x in r)
            if dipantau & set(akun):
                p = 0
            elif o in masuk or any(x.get("p") for x in r):
                p = 1
            elif any(x.get("v", 1) for x in r):
                p = 2 if av >= P.SALDO_MIN else 3
            else:
                p = 4
            if not penting or p <= 1:
                unit.append((p, av, min(x.get("t", 0) for x in r), akun))
        sudah = len(self.baru) + len(self.gagal)
        ramai = sudah + sum(len(u[3]) for u in unit if u[0] <= 3) > P.MAKS_WALLET      # terlalu banyak: yang lama tidak dicek didahulukan
        unit.sort(key=lambda u: (u[0], u[2] if u[0] == 4 or (ramai and u[0] >= 2) else -u[1]))
        kelompok, jumlah, tidur = [[]], 0, 0
        for p, _, terakhir, akun in unit:
            if p >= 2 and sudah + jumlah + len(akun) > P.MAKS_WALLET:
                continue
            if p == 4 and terakhir:                  # yang belum pernah dicek sama sekali tidak kena batas ini
                if tidur >= P.MAKS_TIDUR:
                    continue
                tidur += len(akun)
            if kelompok[-1] and len(kelompok[-1]) + len(akun) > 200:     # akun-akun milik satu orang tidak dipisah
                kelompok.append([])
            kelompok[-1].extend(akun)
            jumlah += len(akun)
        return [k for k in kelompok if k]

    async def cek(self, daftar):
        async def satu(a):
            try:
                self.baru[a] = await self.api.posisi(a, PANTAU)
                self.dicek += 1
            except GagalAPI:
                self.gagal.add(a)
        await asyncio.gather(*[satu(a) for a in daftar if a not in self.baru])

    # ================================================================ membandingkan dengan putaran sebelumnya
    def ringkas(self, o):
        """Posisi gabungan (sebelum, sekarang). Akun yang baru pertama terlihat dianggap sudah punya posisinya dari dulu."""
        sebelum, sekarang = [], []
        for a in self.milik[o]:
            r, n = self.st["akun"][a], self.baru.get(a)
            tersimpan = {c: tuple(v) for c, v in r.get("p", {}).items()}
            if n:
                kini = {c: v[:3] for c, v in n["pos"].items()}
            elif "t" in r:
                kini = tersimpan
            else:
                continue
            sebelum.append(tersimpan if "t" in r else self.awal.get(a, kini))
            sekarang.append(kini)
        return gabung(sebelum), gabung(sekarang)

    def lintasan(self, o, L, B):
        """Posisi yang bertambah dan baru melewati $3 juta (l3) atau $10 juta (l10)."""
        hasil = []
        punya = {(s["c"], s["s"]) for s in self.sinyal_aktif(self.milik[o])}
        for c, (jumlah, _, nilai) in B.items():
            if nilai < P.SUPER_POSISI_MIN or c not in self.perp:
                continue
            sisi = sisi_dari(jumlah)
            lama = L.get(c, NOL)
            if lama[0] * jumlah <= 0:
                lama = NOL
            k = kunci(o, c, sisi)
            if abs(jumlah) <= abs(lama[0]) * 1.001:
                continue
            l3 = lama[2] < P.SUPER_POSISI_MIN
            l10 = (nilai >= P.POSISI_MIN and (c, sisi) not in punya and k not in self.st["dasar"] and k not in self.kerjakan
                   and waktu.sekarang() - self.st["tolak"].get(k, 0) > JAM)
            if l3 or l10:
                hasil.append((c, sisi, l10))
        return hasil

    def catat_dasar(self, o, pos):
        """Posisi >= $10 juta yang sudah ada sebelum bot melihatnya: dicatat, tidak dikirim."""
        punya = {(s["c"], s["s"]) for s in self.sinyal_aktif(self.milik[o])}
        for c, (jumlah, _, nilai) in pos.items():
            if nilai >= P.POSISI_MIN and c in self.perp and (c, sisi_dari(jumlah)) not in punya:
                self.st["dasar"].setdefault(kunci(o, c, sisi_dari(jumlah)), int(waktu.sekarang()))

    async def proses(self, daftar):
        for o in dict.fromkeys(self.pemilik(a) for a in daftar):
            if any(a in self.baru for a in self.milik.get(o, [])):
                await self.coba(o, T.pendek(o), self.proses_pemilik, o)

    async def coba(self, kunci_coba, nama, kerja, *isi):
        """Menjalankan satu pekerjaan tanpa mengganggu yang lain. Kalau datanya gagal dibaca, dicoba lagi putaran berikutnya.
        Setelah 2 putaran gagal, dijalankan dengan data yang ada (lihat `atau`)."""
        if kunci_coba in self.gagal_kini:            # sudah gagal di putaran ini
            return
        n = self.st["coba"].get(kunci_coba, [0])[0]
        self.longgar = n >= P.COBA_MAKS
        try:
            await kerja(*isi)
            self.st["coba"].pop(kunci_coba, None)
        except GagalAPI as e:
            self.gagal_kini.add(kunci_coba)
            self.st["coba"][kunci_coba] = [n + 1, int(waktu.sekarang())]
            self.cetak(f"  {nama}: {e}. Dicoba lagi putaran berikutnya.")
        except TimeoutError:
            raise
        except Exception:
            self.galat += 1
            self.cetak(f"  {nama}:\n{traceback.format_exc()}")
        finally:
            self.longgar = False

    async def atau(self, kerja, cadangan):
        """Data yang terus gagal dibaca diganti cadangan setelah beberapa putaran, supaya notifnya tidak hilang."""
        try:
            return await kerja
        except GagalAPI:
            if not self.longgar:
                raise
            return cadangan

    async def proses_pemilik(self, o):
        st = self.st
        if st["aktif"]:
            await self.lengkapi(o)
            await self.periksa_akun_baru(o)
        ada_baru = any("t" not in st["akun"][a] for a in self.milik[o])
        L, B = self.ringkas(o)
        if not st["aktif"]:                          # putaran pertama: hanya mencatat titik awal
            self.catat_dasar(o, B)
            return self.simpan_akun(o)
        if ada_baru:
            self.catat_dasar(o, L)

        for s in self.sinyal_aktif(self.milik[o]):
            await self.perbarui_sinyal(s, o)

        lintas = self.lintasan(o, L, B)
        if lintas and await self.kenali_semua(o, SEGERA):    # ternyata ada akun lain milik orang yang sama
            o = self.pemilik(self.milik_lama[0])
            await self.lengkapi(o)
            await self.periksa_akun_baru(o)
            L, B = self.ringkas(o)
            self.catat_dasar(o, L)
            lintas = self.lintasan(o, L, B)
        for c, sisi, l10 in lintas:
            await self.whale_masuk(o, c, sisi)
            if l10:
                paket = await self.siapkan_sinyal(o, c, sisi)
                if paket:
                    await self.kirim_sinyal(paket)
        self.lepas_dasar(o, B)
        self.simpan_akun(o)

    async def lengkapi(self, o):
        """Semua akun milik satu orang harus terbaca dulu. Kalau hanya sebagian, posisi yang cuma dipindah antar akun terlihat seperti posisi baru."""
        await asyncio.gather(*[self.atau(self.posisi_akun(a), None) for a in self.milik[o]])

    def lepas_dasar(self, o, B):
        for k in [k for k in list(self.st["dasar"]) + list(self.st["tolak"]) if k.startswith(o + "|")]:
            _, c, sisi = k.split("|")
            v = B.get(c)
            if not v or sisi_dari(v[0]) != sisi or v[2] < P.POSISI_MIN * P.DASAR_LEPAS:
                self.st["dasar"].pop(k, None)
                self.st["tolak"].pop(k, None)

    def simpan_akun(self, o):
        """Catatan posisi hanya diperbarui setelah semua notifnya beres, jadi kalau gagal di tengah akan dicoba lagi."""
        for a in self.milik[o]:
            n = self.baru.get(a)
            if not n:
                continue
            r = self.st["akun"][a]
            wajib = {s["c"] for s in self.sinyal_aktif([a])}
            r["t"], r["s"] = int(waktu.sekarang()), n["sidik"]
            r["p"] = {c: [v[0], float(f"{v[1]:.7g}"), round(v[2])] for c, v in n["pos"].items() if v[2] >= P.CATAT_POSISI_MIN or c in wajib}
            if not r["p"]:
                del r["p"]

    async def periksa_akun_baru(self, o):
        for a in list(self.milik[o]):
            if a in self.baru and "t" not in self.st["akun"][a] and a not in self.awal:
                await self.akun_baru(a)

    async def akun_baru(self, a):
        """Wallet yang baru ketemu setelah bot berjalan. Kalau posisinya dibuka barusan, tetap dianggap baru dibuka."""
        pos = {c: v[:3] for c, v in self.baru[a]["pos"].items()}
        besar = [c for c, v in pos.items() if v[2] >= P.SUPER_POSISI_MIN and c in self.perp]
        if besar and waktu.sekarang() - self.st["mulai"] > P.MASA_AWAL_JAM * JAM:
            await self.segarkan(a, SEGERA)
            batas = (waktu.sekarang() - P.WALLET_BARU_MENIT * 60) * 1000
            for c in besar:
                p = self.riw[a].buka.get(c)
                if p and p["l3"] >= batas:
                    del pos[c]
                elif p and p["l10"] >= batas:
                    skala = P.POSISI_MIN * 0.99 / pos[c][2]
                    pos[c] = (pos[c][0] * skala, pos[c][1], P.POSISI_MIN * 0.99)
        self.awal[a] = pos

    # ================================================================ siapa pemiliknya
    async def kenali_semua(self, o, prioritas):
        """Memastikan induk dan sub-akun semua akun ini sudah diketahui. True kalau kelompoknya berubah."""
        self.milik_lama = list(self.milik[o])
        berubah = False
        for a in self.milik_lama:
            berubah |= await self.atau(self.kenali(a, prioritas), False)
        return berubah

    async def kenali(self, a, prioritas):
        ak = self.st["akun"]
        r = ak.setdefault(a, {})
        if r.get("mt"):
            return False
        if a in self.st["vault_mm"]["a"]:
            r["mt"] = int(waktu.sekarang())
            return False
        peran, induk = await self.api.peran(a, prioritas)
        m = induk if peran == "subAccount" and induk else a
        daftar = await self.api.sub_akun(m, prioritas)
        sebelum = set(self.milik.get(self.pemilik(a), [a]))
        kini = int(waktu.sekarang())
        lama = {self.pemilik(a)}
        for x, pos in daftar:
            besar = pos["av"] >= 100_000 or any(v[2] >= 100_000 for v in pos["pos"].values())
            if x not in ak and not besar and x != a:
                continue
            lama.add(self.pemilik(x))
            rx = ak.setdefault(x, {"src": "sub"})
            rx["m"], rx["mt"] = m, kini
            self.baru.setdefault(x, pos)
        if m != a:
            rm = ak.setdefault(m, {"src": "sub"})
            rm["mt"] = kini
            r["m"] = m
            if m not in self.baru:
                self.baru[m] = await self.api.posisi(m, prioritas)
        r["mt"] = kini
        self.susun_milik()
        for o in lama - {m}:
            self.ganti_pemilik(o, m)
        berubah = set(self.milik[m]) != sebelum
        if berubah:                                  # gabungan posisi lama tidak boleh dianggap "baru dibuka"
            self.catat_dasar(m, gabung([{c: tuple(v) for c, v in ak[x].get("p", {}).items()} for x in self.milik[m]]))
        return berubah

    def ganti_pemilik(self, lama, baru):
        for d in ("dasar", "tolak"):
            for k in [k for k in self.st[d] if k.startswith(lama + "|")]:
                self.st[d].setdefault(baru + k[len(lama):], self.st[d].pop(k))
        for x in self.st["masuk"] + list(self.st["sinyal"].values()):
            if x["o"] == lama:
                x["o"] = baru

    # ================================================================ saldo, riwayat, statistik
    async def segarkan(self, a, prioritas):
        """Memperbarui riwayat trade satu akun sampai detik ini."""
        async with self.gembok.setdefault(a, asyncio.Lock()):
            if waktu.mono() - self.segar.get(a, -1e9) < 15:
                return
            if self.sisa(P.BATAS_KERAS) <= 0:
                raise GagalAPI("waktu putaran habis")
            r = self.riw.setdefault(a, Riwayat())
            await r.perbarui(self.api, a, waktu.sekarang(), prioritas)
            n = self.baru.get(a)
            if n:
                r.selaras(n["pos"])
                r.sidik = n["sidik"]
            self.segar[a] = waktu.mono()

    async def posisi_akun(self, a):
        if a not in self.baru:
            self.baru[a] = await self.api.posisi(a, SEGERA)
            self.gagal.discard(a)
        return self.baru[a]

    def posisi_terbaca(self, akun):
        """Posisi bersih per koin, hanya dari akun yang benar-benar terbaca di putaran ini."""
        return gabung([{k: v[:3] for k, v in self.baru[a]["pos"].items()} for a in akun if a in self.baru])

    async def saldo_akun(self, a):
        """(saldo perp + spot, {koin perp: nilai spot}). Akun unified menyimpan saldo perp-nya di sisi spot."""
        if a in self.saldo_simpan:
            return self.saldo_simpan[a]
        r = self.st["akun"].setdefault(a, {})
        n, isi = await asyncio.gather(self.posisi_akun(a), self.atau(self.api.spot(a), None))
        if waktu.sekarang() - r.get("mdt", 0) > 86400:
            r["md"], r["mdt"] = await self.atau(self.api.mode(a), r.get("md", "default")), int(waktu.sekarang())
        nilai, per = 0.0, {}
        for token, _, jumlah in isi or []:
            t = self.token.get(token)
            if not t or t["vol"] < P.TOKEN_VOLUME_MIN:
                continue
            v = jumlah * t["px"]
            nilai += v
            c = padanan_perp(t["nama"], t["px"], self.perp) if v > 0 and not t["nama"].startswith("USD") else None
            if c:
                per[c] = per.get(c, 0) + v
        mengambang = sum(v[3] for v in n["pos"].values())
        saldo = nilai + (mengambang if r["md"] in UNIFIED else n["av"])
        if isi is None:                              # sisi spot tidak terbaca: pakai saldo dari leaderboard
            saldo = max(saldo, r.get("av", 0))
        self.saldo_simpan[a] = (saldo, per)
        return self.saldo_simpan[a]

    async def saldo(self, akun):
        d = await asyncio.gather(*[self.saldo_akun(a) for a in akun])
        per = collections.Counter()
        for _, p in d:
            per.update(p)
        return sum(x[0] for x in d), dict(per)

    async def label(self, akun, c):
        """(label, posisi bersih semua koin, saldo, nilai spot koin ini, pakai staking?)"""
        pos = self.posisi_terbaca(akun)
        if set(akun) & set(self.st["vault_mm"]["a"]):
            return "MARKET MAKER", pos, 0, 0, False
        saldo, spot = await self.saldo(akun)
        staking = False
        if c == "HYPE" and pos[c][0] < 0:
            jumlah = sum(await asyncio.gather(*[self.atau(self.api.staking(a), 0) for a in akun]))
            if jumlah * self.perp["HYPE"]["mark"] >= 1000:
                spot["HYPE"] = spot.get("HYPE", 0) + jumlah * self.perp["HYPE"]["mark"]
                staking = True
        bertanda = {k: v[2] * (1 if v[0] > 0 else -1) for k, v in pos.items()}
        return label_posisi(c, bertanda, spot), pos, saldo, spot.get(c, 0), staking

    def akun_utama(self, akun, c=None):
        """Akun yang paling penting dari satu pemilik (maksimal 6), yang memegang koin c di depan."""
        def bobot(a):
            n = self.baru.get(a) or {"pos": {}, "av": 0}
            v = n["pos"].get(c)
            return (-(v[2] if v else 0), -sum(x[2] for x in n["pos"].values()), -n["av"])
        return sorted(akun, key=bobot)[:6]

    def terbuka(self, akun, c, sisi):
        """Rincian posisi yang sedang terbuka dari riwayat transaksi (gabungan kalau akunnya lebih dari satu)."""
        p = []
        for a in akun:
            r = self.riw.get(a)
            x = r.buka.get(c) if r else None
            if x and sisi_dari(x["s"]) == sisi:
                p.append(x)
        if not p:
            return None
        if len(p) == 1:
            return p[0]
        utama = max(p, key=lambda x: abs(x["s"]))
        ok = all(x["ok"] for x in p)
        return {**utama, "s": sum(x["s"] for x in p), "ok": ok, "t": min(x["t"] for x in p) if ok else 0, "ta": max(x["ta"] for x in p),
                "pk": max(utama["pk"], sum(abs(x["s"]) for x in p)), "kq": sum(x["kq"] for x in p), "kv": sum(x["kv"] for x in p),
                "nv": sum(x["nv"] for x in p), "l10": max(x["l10"] for x in p)}

    async def untung_rugi(self, akun):
        async def satu(a):
            if a not in self.untung:
                self.untung[a] = await self.atau(self.api.untung_rugi(a), self.papan.get("a", {}).get(a, [0] * 5)[2:5])
            return self.untung[a]
        d = await asyncio.gather(*[satu(a) for a in akun])
        return [sum(x[i] for x in d) / 1e6 for i in range(3)]

    async def nilai_posisi(self, akun, c, sisi, o, label=None, ad=None):
        """Semua angka untuk satu posisi: skor, EV, conviction, confidence, dan seterusnya."""
        lbl, pos, saldo, spot, staking = await self.label(akun, c)
        jumlah, entry, nilai = pos[c]
        utama = self.akun_utama(akun, c)
        (p7, p30, ptot), *_ = await asyncio.gather(self.untung_rugi(utama), *[self.atau(self.segarkan(a, SEGERA), None) for a in utama])
        kini, px = waktu.sekarang(), await self.harga(c)
        st = statistik([self.riw[a].trade for a in utama if a in self.riw], kini)
        p = self.terbuka(utama, c, sisi)
        rugi = sum(max(0, -v[3]) for a in akun if a in self.baru for v in self.baru[a]["pos"].values())
        s = dict(side=sisi, coin=c, size=nilai / 1e6, entry=entry, now=px, saldo=saldo / 1e6, total=sum(v[2] for v in pos.values()) / 1e6,
                 p7=p7, p30=p30, ptot=ptot, label=label or lbl, wallet=utama[0], sub=len([a for a in akun if a != utama[0] and c in self.baru.get(a, {"pos": {}})["pos"]]),
                 jam=waktu.cap(kini), umur=kini - p["t"] / 1000 if p and p["ok"] and p["t"] else None,
                 nambah=not p or kini - p["ta"] / 1000 <= P.NAMBAH_MENIT * 60, rugi=rugi / saldo if saldo > 0 else 1, **st)
        s.update(self.averaging_aktif(p, jumlah, sisi, px) if ad is None else ad)
        s["searah"] = await self.whale_searah(o, c, sisi)
        if s["label"] == "HEDGE":
            s["pita"] = T.kalimat_hedge(c, nilai / 1e6, spot / 1e6, staking)
        elif s["label"] == "PAIR TRADE":
            lawan = sorted(((k, v[2] / 1e6) for k, v in pos.items() if v[0] * jumlah < 0 and v[2] >= P.POSISI_DEBU), key=lambda x: -x[1])
            s["pita"] = T.kalimat_pair(c, sisi, lawan) if lawan else None
        s["_koin"], s["_buka"], s["_saldo"] = abs(jumlah), p, saldo
        return hitung(s)

    @staticmethod
    def averaging_aktif(p, jumlah, sisi, px):
        """Averaging down yang labelnya masih berlaku."""
        kosong = dict(ad=0, e0=None, adk=None)
        if not p or not p["ad"] or not p["e0"] or not p["adl"]:
            return kosong
        if (px - p["e0"]) * (1 if sisi == "LONG" else -1) > 0:          # harga sudah kembali melewati entry awal
            return kosong
        k = p["adl"][-1]
        if k["n0"] < P.AD_AWAL_MIN * abs(jumlah):                        # posisi awalnya cuma pancingan
            return kosong
        return dict(ad=p["ad"], e0=p["e0"], adk=k)

    # ================================================================ whale lain yang searah dan notif SUPER
    async def whale_masuk(self, o, c, sisi):
        """Mencatat whale yang baru masuk minimal $3 juta (dipakai untuk 'whale lain searah' dan SUPER)."""
        kini = waktu.sekarang()
        if any(m["o"] == o and m["c"] == c and m["s"] == sisi and kini - m["t"] <= P.SUPER_JAM * JAM for m in self.st["masuk"]):
            return
        akun = self.milik[o]
        if self.posisi_terbaca(akun).get(c, NOL)[2] < P.SUPER_POSISI_MIN:
            return
        label, _, saldo, _, _ = await self.label(akun, c)
        if label in ("MARKET MAKER", "HEDGE") or saldo < P.SALDO_MIN:
            return
        if self.jeda > P.BOT_MATI_JAM * JAM and await self.dibuka_lama(akun, c, sisi, "l3"):
            return
        self.st["masuk"].append({"o": o, "c": c, "s": sisi, "t": int(kini)})

    async def dibuka_lama(self, akun, c, sisi, batas):
        """Setelah bot mati lama: apakah posisi ini sudah melewati batasnya lebih dari 6 jam lalu?"""
        utama = self.akun_utama(akun, c)
        await asyncio.gather(*[self.segarkan(a, SEGERA) for a in utama])
        p = self.terbuka(utama, c, sisi)
        return bool(p) and p[batas] < (waktu.sekarang() - P.BOT_MATI_JAM * JAM) * 1000

    def posisi_kini(self, o, c):
        """(jumlah, entry, nilai) posisi terakhir yang diketahui"""
        return self.ringkas(o)[1].get(c, NOL) if o in self.milik else NOL

    def masih_masuk(self, c, sisi):
        batas = waktu.sekarang() - P.SUPER_JAM * JAM
        hasil = []
        for m in self.st["masuk"]:
            if m["c"] == c and m["s"] == sisi and m["t"] >= batas:
                v = self.posisi_kini(m["o"], c)
                if v[2] >= P.SUPER_POSISI_MIN and sisi_dari(v[0]) == sisi:
                    hasil.append(m)
        return hasil

    async def kelompok(self, pemilik):
        """Menggabungkan pemilik yang pernah transfer langsung satu sama lain. -> [{pemilik, ...}, ...]"""
        kini = waktu.sekarang()

        async def satu(o):
            r = self.st["relasi"].get(o)
            if not r or kini - r["t"] > 86400:
                lawan, umur = set(), 0
                for a in self.akun_utama(self.milik[o])[:3]:
                    try:
                        lawan |= await self.api.lawan_transfer(a, (kini - 180 * 86400) * 1000)
                    except GagalAPI:
                        umur = 86400 - 1800          # gagal dibaca: coba lagi 30 menit kemudian
                self.st["relasi"][o] = {"t": int(kini) - umur, "a": sorted(x for x in lawan if x in self.st["akun"])}
        await asyncio.gather(*[satu(o) for o in pemilik])
        grup = [{o} for o in pemilik]
        for i, a in enumerate(pemilik):
            for b in pemilik[i + 1:]:
                if set(self.st["relasi"][a]["a"]) & set(self.milik[b]) or set(self.st["relasi"][b]["a"]) & set(self.milik[a]):
                    ga, gb = next(g for g in grup if a in g), next(g for g in grup if b in g)
                    if ga is not gb:
                        ga |= gb
                        grup.remove(gb)
        return grup

    async def whale_searah(self, o, c, sisi):
        lain = [m["o"] for m in self.masih_masuk(c, sisi) if m["o"] != o]
        if not lain:
            return 0
        return len([g for g in await self.kelompok([o] + lain) if o not in g])

    async def cek_super(self):
        """3 pemilik berbeda atau lebih masuk ke koin dan arah yang sama dalam 6 jam, masing-masing minimal $3 juta."""
        if not self.st["aktif"]:
            return
        kini = waktu.sekarang()
        for c, sisi in {(m["c"], m["s"]) for m in self.st["masuk"]}:
            if kini - self.st["super"].get(f"{c}|{sisi}", 0) < P.SUPER_JAM * JAM or c not in self.perp:
                continue
            if len({m["o"] for m in self.masih_masuk(c, sisi)}) >= P.SUPER_PEMILIK_MIN:
                await self.coba(f"super|{c}|{sisi}", f"SUPER {sisi} {c}", self.periksa_super, c, sisi)

    async def periksa_super(self, c, sisi):
        masuk = self.masih_masuk(c, sisi)
        grup = await self.kelompok(list(dict.fromkeys(m["o"] for m in masuk)))
        if len(grup) >= P.SUPER_PEMILIK_MIN:
            await self.kirim_super(c, sisi, grup, masuk)

    async def kirim_super(self, c, sisi, grup, masuk):
        kini = waktu.sekarang()

        async def satu(g):
            akun = [a for o in g for a in self.milik[o]]
            for a in akun:
                await self.posisi_akun(a)
            utama = self.akun_utama(akun, c)
            (p7, p30, ptot), (saldo, _), *_ = await asyncio.gather(self.untung_rugi(utama), self.saldo(akun), *[self.segarkan(a, SEGERA) for a in utama])
            jumlah, entry, nilai = self.posisi_terbaca(akun)[c]
            st = statistik([self.riw[a].trade for a in utama if a in self.riw], kini)
            return dict(grade=nilai_wallet(p30, ptot, nilai / saldo if saldo > 0 else 99), wallet=utama[0], size=nilai / 1e6, entry=entry, w=st["w"], n=st["n"])
        w = sorted(await asyncio.gather(*[satu(g) for g in grup]), key=lambda x: -x["size"])
        entry = sum(x["size"] for x in w) / sum(x["size"] / x["entry"] for x in w)
        px = await self.harga(c)
        mentah, _, kat, _ = jarak(sisi, entry, px)
        lawan = self.masih_masuk(c, "SHORT" if sisi == "LONG" else "LONG")
        pemilik_lawan = {m["o"] for m in lawan}
        waktu_masuk = [m["t"] for m in masuk]
        d = dict(side=sisi, coin=c, w=w, entry=entry, now=px, raw=mentah, kat=kat, rentang=max(waktu_masuk) - min(waktu_masuk),
                 lawan_n=len(pemilik_lawan), lawan_jt=sum(self.posisi_kini(o, c)[2] for o in pemilik_lawan) / 1e6, jam=waktu.cap(kini))
        await self.kirim(T.super_(d), bersuara("super"), kartu=["super", d, await self.candle(c)])
        self.st["super"][f"{c}|{sisi}"] = int(kini)
        self.catat_hasil({"id": f"super-{c}-{sisi}-{int(kini)}", "jenis": "SUPER", "koin": c, "arah": sisi, "kategori_jarak": kat, "whale_searah": len(w),
                          "posisi_juta": round(sum(x["size"] for x in w), 2), "harga_sinyal": px, "entry_whale": f"{entry:.7g}",
                          "wallet": " ".join(x["wallet"] for x in w), "dinilai_saat": "24 jam"}, px, None)

    # ================================================================ sinyal pertama
    async def candle(self, c):
        kini = waktu.sekarang()
        try:
            return gambar.dari_candle(await self.api.candle(c, "15m", kini - 52 * 900, kini))[-52:]
        except GagalAPI:
            return []                                # sinyal tetap dikirim, chart-nya tanpa candle

    async def siapkan_sinyal(self, o, c, sisi):
        """Menghitung semuanya. None kalau tidak perlu dikirim (market maker, atau saldo di bawah $2 juta)."""
        akun = list(self.milik[o])
        if self.posisi_terbaca(akun).get(c, NOL)[2] < P.POSISI_MIN:      # sebagian akunnya tidak terbaca, dan sisanya belum $10 juta
            return None
        k = kunci(o, c, sisi)
        self.kerjakan.add(k)
        label, _, saldo, _, _ = await self.label(akun, c)
        if label == "MARKET MAKER":
            self.st["dasar"][k] = int(waktu.sekarang())
            return None
        if saldo < P.SALDO_MIN:
            self.st["tolak"][k] = int(waktu.sekarang())
            return None
        if self.jeda > P.BOT_MATI_JAM * JAM and await self.dibuka_lama(akun, c, sisi, "l10"):
            self.st["dasar"][k] = int(waktu.sekarang())
            return None
        s = await self.nilai_posisi(akun, c, sisi, o)
        return {"o": o, "ak": akun, "s": s, "candle": await self.candle(c)}

    async def kirim_sinyal(self, paket):
        s, o = paket["s"], paket["o"]
        p, kini = s.pop("_buka"), int(waktu.sekarang())
        koin = s.pop("_koin")
        s.pop("_saldo")
        no = f"{s['wallet'][:8]}-{s['coin']}-{s['side']}-{kini}"
        sig = {"id": no, "o": o, "ak": paket["ak"], "w": s["wallet"], "c": s["coin"], "s": s["side"], "t": kini, "msg": None,
               "t0": p["t"] if p and p["ok"] else 0, "raw": s["raw"], "telat": s["m"] > P.JARAK_TELAT, "kembali": False,
               "label": s["label"], "skor": s["score"], "sisa": s["sisa"], "kurang": s["kurang"], "entry": s["entry"], "nilai": s["size"],
               "sz": koin, "puncak": koin, "lvl": 0,
               "ad": s["ad"], "adn": p["adn"] if p else 0, "e0": s["e0"], "kq": p["kq"] if p else 0, "kv": p["kv"] if p else 0, "usai": 0}
        self.st["sinyal"][no] = sig
        await self.kirim(T.sinyal(s), bersuara("sinyal", s), kartu=["sinyal", s, paket["candle"]], untuk=no)
        self.catat_hasil({"id": no, "jenis": "SINYAL", "koin": s["coin"], "arah": s["side"], "label": s["label"], "nilai_wallet": s["grade"],
                          "skor": "" if s["label"] == "HEDGE" else s["score"], "kelas": "" if s["label"] == "HEDGE" else s["kls"],
                          "ev_persen": "" if s["kurang"] else round(s["ev"], 2), "winrate_persen": round(s["wr"], 1) if s["n"] else "", "jumlah_trade": s["n"],
                          "conviction": s["conv"], "confidence": s["conf"], "whale_searah": s["searah"], "kategori_jarak": s["kat"], "gaya": s["gaya"] or "",
                          "posisi_juta": round(s["size"], 2), "harga_sinyal": s["now"], "entry_whale": f"{s['entry']:.7g}", "wallet": s["wallet"],
                          "dinilai_saat": {"SCALP": "4 jam", "SWING PANJANG": "whale menutup posisi"}.get(s["gaya"], "24 jam")}, s["now"], no)

    # ================================================================ memantau sinyal yang sudah dikirim
    async def perbarui_sinyal(self, sig, o):
        akun, c, sisi = sig["ak"], sig["c"], sig["s"]
        if any(a in self.gagal for a in akun):       # data tidak lengkap: jangan menebak, tunggu putaran berikutnya
            return
        for a in akun:
            await self.posisi_akun(a)
        arah = 1 if sisi == "LONG" else -1
        jumlah, entry, nilai = self.posisi_terbaca(akun).get(c, NOL)
        kini = jumlah * arah
        nol = 1e-6 * sig["puncak"]
        if abs(kini - sig["sz"]) <= nol and abs(entry - sig["entry"]) <= 1e-4 * sig["entry"]:
            return await self.lepas_label_ad(sig)

        utama = self.akun_utama(akun, c)
        for a in akun:                               # akun yang sudah menutup posisinya tetap harus dibaca riwayatnya
            if a not in utama and c in self.st["akun"].get(a, {}).get("p", {}):
                utama.append(a)
        for a in utama:
            self.segar.pop(a, None)
        await asyncio.gather(*[self.atau(self.segarkan(a, SEGERA), None) for a in utama])
        p = self.terbuka(utama, c, sisi)

        if kini <= nol:
            return await self.whale_keluar(sig, o, utama, jumlah, entry, nilai, balik=kini < -nol)
        if sig["t0"] and p and p["ok"] and p["t"] > sig["t0"]:       # sempat ditutup lalu dibuka lagi di antara dua pengecekan
            await self.whale_keluar(sig, o, utama, 0, 0, 0, balik=False)
            if nilai >= P.POSISI_MIN:
                paket = await self.siapkan_sinyal(o, c, sisi)
                if paket:
                    await self.kirim_sinyal(paket)
            return

        px = await self.harga(c)
        puncak = max(sig["puncak"], kini)
        if p and p["ok"] and p["t"] == sig["t0"] and len(utama) == 1:
            puncak = max(puncak, p["pk"])
        if p and p["adn"] > sig["adn"]:
            ad = self.averaging_aktif(p, jumlah, sisi, px)
            if ad["ad"]:
                s = await self.nilai_posisi(akun, c, sisi, o, label=sig["label"], ad=ad)
                await self.kirim(T.averaging(s, ad["adk"], sig["skor"], kini), bersuara("averaging"), balas=sig)
                sig.update(ad=ad["ad"], e0=ad["e0"], skor=s["score"])
            sig["adn"] = p["adn"]
        tingkat = tingkat_keluar(kini, puncak)
        if tingkat > sig["lvl"]:
            dq, dv = (p["kq"] - sig["kq"], p["kv"] - sig["kv"]) if p else (0, 0)
            jual = dv / dq if dq > nol else px
            await self.kirim(T.berkurang(tingkat, sisi, c, kini, puncak, jual, entry), bersuara("keluar"), balas=sig)
            sig["lvl"] = tingkat
        sig.update(sz=kini, puncak=puncak, entry=entry, kq=p["kq"] if p else sig["kq"], kv=p["kv"] if p else sig["kv"])
        await self.lepas_label_ad(sig)

    async def lepas_label_ad(self, sig):
        """Label averaging down dicabut kalau harga kembali melewati entry awalnya."""
        if sig["ad"] and sig["e0"]:
            px = await self.harga(sig["c"])
            if (px - sig["e0"]) * (1 if sig["s"] == "LONG" else -1) > 0:
                sig["ad"], sig["e0"] = 0, None
                for a in sig["ak"]:
                    p = self.riw[a].buka.get(sig["c"]) if a in self.riw else None
                    if p:
                        p["ad"], p["e0"], p["ep"] = 0, None, None

    async def whale_keluar(self, sig, o, akun, jumlah, entry, nilai, balik):
        """Posisi habis ditutup, atau berbalik arah."""
        c, sisi = sig["c"], sig["s"]
        d = self.rincian_tutup(sig, akun, await self.harga(c))
        if balik:
            lain = "SHORT" if sisi == "LONG" else "LONG"
            paket = None
            if nilai >= P.POSISI_MIN and set(self.milik.get(o, [])) >= set(sig["ak"]):
                sig["usai"] = int(waktu.sekarang())  # supaya posisi baru tidak dianggap bagian sinyal lama
                paket = await self.siapkan_sinyal(o, c, lain)
            await self.kirim(T.balik(sisi, c, d["nv"] / 1e6, d["px"], d["e"], d["pnl"], d["nv"], d["umur"], nilai / 1e6, entry, bool(paket)),
                             bersuara("balik"), balas=sig)
            if paket:
                await self.kirim_sinyal(paket)
        else:
            await self.kirim(T.keluar(sisi, c, sig["puncak"], d["px"], d["e"], d["pnl"], d["nv"], d["umur"]), bersuara("keluar"), balas=sig)
        sig["usai"] = d["t1"]
        sig["px_tutup"] = d["px"]
        for x in self.st["nilai"]:
            if x["id"] == sig["id"]:
                x["tt"], x["pt"] = d["t1"], d["px"]

    def rincian_tutup(self, sig, akun, px):
        """Harga dan hasil penutupan dari riwayat transaksi. Kalau riwayatnya belum muncul, dihitung dari harga sekarang."""
        arah = 1 if sig["s"] == "LONG" else -1
        cocok = []
        for a in akun:
            t = [x for x in (self.riw[a].tutupan if a in self.riw else [])
                 if x["c"] == sig["c"] and x["sisi"] == sig["s"] and x["t1"] >= (sig["t"] - 900) * 1000]
            pas = [x for x in t if sig["t0"] and x["t0"] == sig["t0"]] or [x for x in t if not sig["t0"] or x["t0"] >= sig["t0"]]
            cocok += pas[:1]
        kini = waktu.sekarang()
        if not cocok:
            nv = sig["puncak"] * sig["entry"]
            return dict(px=px, e=sig["entry"], pnl=arah * (px / sig["entry"] - 1) * nv, nv=nv, t1=int(kini), umur=kini - sig["t0"] / 1000 if sig["t0"] else None)
        akhir = max(cocok, key=lambda x: x["t1"])
        berat = sum(x["pk"] for x in cocok)
        hasil = [x["pnl"] if x["ok"] else arah * (x["kv"] / x["kq"] - x["e"]) * x["kq"] if x["kq"] else 0 for x in cocok]
        t0 = min(x["t0"] for x in cocok) if all(x["ok"] for x in cocok) else sig["t0"]
        return dict(px=akhir["px"], e=sum(x["e"] * x["pk"] for x in cocok) / berat, pnl=sum(hasil), nv=sum(x["nv"] for x in cocok),
                    t1=akhir["t1"] // 1000, umur=(akhir["t1"] - t0) / 1000 if t0 else None)

    async def cek_kembali(self):
        """Sinyal yang tadinya SUDAH TELAT: kabari sekali saat harga kembali ke entry whale dan whale-nya masih memegang posisi."""
        for sig in self.sinyal_aktif():
            if not sig["telat"] or sig["kembali"] or not all(a in self.baru for a in sig["ak"]):
                continue
            px = await self.harga(sig["c"])
            acuan = sig["e0"] if sig["ad"] and sig["e0"] else sig["entry"]
            if abs(px / acuan - 1) * 100 <= P.KEMBALI_PERSEN:
                await self.coba(f"kembali|{sig['id']}", f"harga {sig['c']} kembali", self.kirim_kembali, sig)

    async def kirim_kembali(self, sig):
        s = await self.nilai_posisi(sig["ak"], sig["c"], sig["s"], sig["o"], label=sig["label"])
        s["pegang"], s["puncak"] = sig["sz"], sig["puncak"]
        awal = dict(raw=sig["raw"], score=sig["skor"], sisa=sig["sisa"], kurang=sig["kurang"])
        await self.kirim(T.kembali(s, awal), bersuara("kembali", s), balas=sig)
        sig["kembali"], sig["skor"] = True, s["score"]

    # ================================================================ mengirim
    async def kirim(self, teks, suara, balas=None, kartu=None, untuk=None):
        """Mengirim satu pesan. Kalau Telegram sedang bermasalah, pesannya disimpan dan dicoba lagi di putaran berikutnya."""
        d = {"t": int(waktu.sekarang()), "teks": teks, "suara": suara, "balas": balas["id"] if balas else None, "kartu": kartu, "untuk": untuk}
        if not await self._kirim(d):
            self.st["tertunda"].append(d)

    async def _kirim(self, d):
        """True kalau urusannya selesai (terkirim, atau ditolak permanen)."""
        png = None
        if d["kartu"]:
            try:
                png = await asyncio.to_thread(gambar.buat, *d["kartu"])
            except Exception as e:
                self.cetak(f"  gambar gagal dibuat, dikirim teksnya saja: {e}")
        induk = self.st["sinyal"].get(d["balas"]) if d["balas"] else None
        nomor = induk["msg"] if induk else None
        try:
            no = await (self.tg.foto(png, d["teks"], d["suara"], nomor) if png else self.tg.teks(d["teks"], d["suara"], nomor))
        except GagalKirim as e:
            self.cetak(f"  Telegram: {e}")
            self.telegram_ditolak = str(e) if e.tetap else self.telegram_ditolak
            return e.tetap
        self.terkirim += 1
        self.cetak("  terkirim: " + T.polos(d["teks"]).split("\n")[0])
        if d["untuk"] in self.st["sinyal"]:
            self.st["sinyal"][d["untuk"]]["msg"] = no
        return True

    async def kirim_tertunda(self):
        antre, self.st["tertunda"] = self.st["tertunda"], []
        for d in antre:
            if waktu.sekarang() - d["t"] < 3 * JAM and not await self._kirim(d):
                self.st["tertunda"].append(d)

    # ================================================================ wallet dari arus transaksi langsung
    async def cek_calon(self):
        """Wallet yang bertransaksi besar tapi belum ada di daftar: dicek saldonya, dan mulai dipantau kalau >= $1,5 juta."""
        kini, st = waktu.sekarang(), self.st
        st["calon"] = {a: t for a, t in st["calon"].items() if kini - t < 86400}
        ramai = [a for a, v in sorted(self.arus.items(), key=lambda x: -x[1]) if v >= P.ARUS_MIN and a not in self.baru]
        lama = [a for a in ramai if a in st["akun"]]                     # sudah dikenal, tapi belum kebagian giliran di putaran ini
        if lama:
            await self.cek(lama)
            await self.proses(lama)
        if self.sisa(P.BATAS_LATAR) <= 0:
            return

        async def saldo_kasar(a):
            try:
                n, isi = await asyncio.gather(self.api.posisi(a, PANTAU), self.api.spot(a, PANTAU))
            except GagalAPI:
                return a, None, 0
            spot = sum(j * self.token[t]["px"] for t, _, j in isi if t in self.token and self.token[t]["vol"] >= P.TOKEN_VOLUME_MIN)
            return a, n, n["av"] + spot
        calon = [a for a in ramai if a not in st["akun"] and a not in st["calon"]][:P.ARUS_MAKS_CEK]
        for a, n, kasar in await asyncio.gather(*[saldo_kasar(a) for a in calon]):
            if n is None:
                continue
            if kasar < P.AV_PANTAU:
                st["calon"][a] = int(kini)
                continue
            st["akun"][a] = {"src": "arus", "av": round(kasar), "v": 1, "l": int(kini)}
            self.baru[a] = n
            self.susun_milik()
            await self.proses([a])
        await self.cek_super()

    # ================================================================ catatan hasil (untuk menguji skornya nanti)
    def catat_hasil(self, baris, px, sinyal):
        kini = waktu.sekarang()
        if self.hasil is None:
            self.hasil = catatan.baca_hasil()
        self.hasil.append({"waktu": waktu.cap(kini), **baris})
        self.st["nilai"].append({"id": baris["id"], "c": baris["koin"], "s": baris["arah"], "t": int(kini), "px": px, "h4": 0, "h24": 0,
                                 "tutup": 0 if sinyal else 1, "tt": 0, "pt": 0, "saat": baris["dinilai_saat"]})

    async def nilai_hasil(self):
        """Mencatat harga 4 jam, 24 jam, dan saat whale menutup posisi, plus seberapa jauh harga sempat berlawanan."""
        kini, sisa = waktu.sekarang(), []
        for x in self.st["nilai"]:
            jatuh = [(n, x["t"] + j * JAM, akhiran) for n, j, akhiran in (("h4", 4, "4j"), ("h24", 24, "24j")) if not x[n] and kini >= x["t"] + j * JAM + 60]
            if not x["tutup"] and x["tt"]:
                jatuh.append(("tutup", max(x["tt"], x["t"] + 60), "tutup"))
            for n, akhir, akhiran in jatuh:
                if kini - x.get("coba", 0) < JAM:
                    continue
                try:
                    px, hasil, buruk = await self.ukur_hasil(x, akhir, x["pt"] if n == "tutup" else None)
                except GagalAPI:
                    x["coba"] = int(kini)
                    continue
                self.isi_hasil(x, akhiran, px, hasil, buruk, akhir)
                x[n] = 1
            if not (x["h4"] and x["h24"] and x["tutup"]) and kini - x["t"] < 120 * 86400:
                sisa.append(x)
        self.st["nilai"] = sisa

    async def ukur_hasil(self, x, akhir, px_tutup):
        lama = akhir - x["t"]
        jeda = next((n for n, d in (("1m", 60), ("5m", 300), ("15m", 900), ("1h", 3600), ("4h", 14400)) if lama / d <= 600), "1d")
        c = [k for k in await self.api.candle(x["c"], jeda, x["t"], akhir, PANTAU) if k["t"] <= akhir * 1000]
        if not c:
            raise GagalAPI("candle kosong")
        arah = 1 if x["s"] == "LONG" else -1
        px = px_tutup or float(c[-1]["c"])
        buruk = min(float(k["l"]) for k in c) if arah > 0 else max(float(k["h"]) for k in c)
        return px, arah * (px / x["px"] - 1) * 100, min(0, arah * (buruk / x["px"] - 1) * 100)

    def isi_hasil(self, x, akhiran, px, hasil, buruk, akhir):
        if self.hasil is None:
            self.hasil = catatan.baca_hasil()
        b = next((b for b in self.hasil if b["id"] == x["id"]), None)
        if b is None:
            return
        b[f"harga_{akhiran}"], b[f"hasil_{akhiran}_persen"], b[f"terburuk_{akhiran}_persen"] = f"{px:.7g}", round(hasil, 2), round(buruk, 2)
        if akhiran == "tutup":
            b["waktu_tutup"] = waktu.cap(akhir)
        if {"4 jam": "4j", "24 jam": "24j", "whale menutup posisi": "tutup"}[x["saat"]] == akhiran:
            b["hasil_penilaian_persen"] = round(hasil, 2)

    # ================================================================ pekerjaan latar: riwayat dan pemilik semua wallet
    def antrean_latar(self):
        """Urutan: riwayat pemegang posisi >= $3 juta, lalu wallet aktif lainnya (sambil mengenali sub-akun), terakhir wallet yang sedang tidur.
        Wallet yang memicu notif tidak menunggu antrean ini, riwayatnya selalu dibaca saat itu juga."""
        ak, segera, pemilik, ubah, lain, tidur = self.st["akun"], [], [], [], [], []
        for a, r in ak.items():
            besar = max([v[2] for v in r.get("p", {}).values()], default=0)
            h = self.riw.get(a)
            if besar and not r.get("mt"):
                pemilik.append((-besar, a, self.kenali))
            if h is None or not h.penuh:
                (segera if besar >= P.SUPER_POSISI_MIN else lain if besar or r.get("v", 1) else tidur).append((-besar, -r.get("av", 0), a, self.segarkan))
            elif "s" in r and h.sidik != r["s"] and (not h.padat or waktu.sekarang() - h.kapan > JAM):
                ubah.append((0 if besar else 1, h.kapan, a, self.segarkan))
        segera, pemilik, ubah, lain, tidur = (collections.deque((x[-2], x[-1]) for x in sorted(d, key=lambda x: x[:-1])) for d in (segera, pemilik, ubah, lain, tidur))
        antre = segera
        while pemilik or ubah or lain:                # bergiliran supaya semuanya maju
            for d, n in ((lain, 4), (pemilik, 1), (ubah, 1)):
                for _ in range(n):
                    if d:
                        antre.append(d.popleft())
        return antre + tidur

    async def latar(self):
        antre = self.antrean_latar()
        self.latar_total = len(antre)

        async def pekerja():
            while antre and self.sisa(P.BATAS_LATAR) > 0:
                a, kerja = antre.popleft()
                try:
                    await kerja(a, LATAR)
                except GagalAPI:
                    pass
                except Exception as e:
                    self.galat += 1
                    self.cetak(f"  latar {T.pendek(a)}: {e!r}")
        tugas = [asyncio.create_task(pekerja()) for _ in range(6)]
        _, belum = await asyncio.wait(tugas, timeout=max(1, self.sisa(P.BATAS_KERAS - 15)))
        for t in belum:
            t.cancel()
        await asyncio.gather(*tugas, return_exceptions=True)
        self.latar_sisa = len(antre)

    # ================================================================ merapikan dan menyimpan
    def bersihkan(self):
        st, kini = self.st, waktu.sekarang()
        st["masuk"] = [m for m in st["masuk"] if kini - m["t"] <= P.SUPER_JAM * JAM]
        st["super"] = {k: t for k, t in st["super"].items() if kini - t < 86400}
        st["relasi"] = {k: v for k, v in st["relasi"].items() if kini - v["t"] < 2 * 86400}
        st["tolak"] = {k: t for k, t in st["tolak"].items() if kini - t < 86400}
        st["coba"] = {k: v for k, v in st["coba"].items() if kini - v[1] < 3600}
        ditunggu = {x["id"] for x in st["nilai"]}
        st["sinyal"] = {k: s for k, s in st["sinyal"].items() if not s["usai"] or k in ditunggu or kini - s["usai"] < 86400}
        dipakai = {a for s in self.sinyal_aktif() for a in s["ak"]} | {a for m in st["masuk"] for a in self.milik.get(m["o"], [])}
        papan = self.papan.get("a", {})
        for a in list(st["akun"]):
            r = st["akun"][a]
            if a in papan or a in dipakai or r.get("p") or "t" not in r:
                continue
            if r.get("src") == "sub" and self.pemilik(a) in st["akun"] and self.pemilik(a) != a:
                continue
            if kini - r.get("l", r["t"]) > 2 * 86400:     # sudah tidak masuk daftar wallet besar
                del st["akun"][a]
                self.riw.pop(a, None)

    def simpan(self, penting=False):
        catatan.simpan(self.st)
        if self.hasil is not None:
            catatan.tulis_hasil(self.hasil)
        if penting:
            return
        catatan.tulis_simpanan("riwayat", {a: r.jadi() for a, r in self.riw.items() if a in self.st["akun"]})
        catatan.tulis_simpanan("papan", self.papan)

    def laporan(self):
        besar = sum(1 for o in self.milik for v in self.ringkas(o)[1].values() if v[2] >= P.POSISI_MIN)
        aktif = [a for a, r in self.st["akun"].items() if r.get("p") or r.get("v", 1)]
        penuh = sum(1 for a in aktif if a in self.riw and self.riw[a].penuh)
        return (f"{self.dicek} wallet dicek ({len(self.gagal)} gagal), {besar} posisi di atas $10 juta, {len(self.sinyal_aktif())} sinyal dipantau, "
                f"{self.terkirim} pesan terkirim, riwayat {penuh} dari {len(aktif)} wallet aktif, antrean latar {self.latar_sisa}, {waktu.mono() - self.t0:.0f} detik")
