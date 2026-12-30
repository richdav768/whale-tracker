"""Menjawab perintah yang diketik di chat Telegram: /pantau /koin /wallet /top /hasil /status.

Bagian ini hanya MEMBACA data pelacak. Tidak ada satu pun catatan, sinyal, atau skor yang diubah dari sini, dan semua
permintaannya ke Hyperliquid mengalah pada permintaan untuk notif dan dibatasi per putaran, supaya pengecekan wallet tidak terganggu.
"""
import asyncio
import copy
import re
import traceback

import catatan
import pengaturan as P
import pesan as T
import waktu
from aturan import bulat, gaya_hold, kelas, label_posisi, nilai_wallet
from hyperliquid import GagalAPI, padanan_perp
from riwayat import Riwayat, statistik
from telegram import GagalKirim

PRIORITAS = 2                    # di bawah notif (1), di atas pengecekan rutin (5)
JAM = 3600
KOIN_MIN = P.CATAT_POSISI_MIN    # posisi yang dihitung di /koin dan /top: minimal $1 juta
STAKING_MIN = P.POSISI_MIN       # short HYPE sebesar ini ke atas ikut dicek staking-nya
JATAH = 500                      # bobot Hyperliquid untuk perintah dalam satu putaran (kapasitasnya sekitar 4.400)
UMUR_SPOT = 3600                 # saldo spot untuk mengenali HEDGE boleh berumur sejam
MAKS_WALLET = 5                  # /wallet per putaran, supaya jatah Hyperliquid tidak habis untuk perintah
MAKS_HURUF = 3800
BELUM_TERBACA = "LABEL BELUM TERBACA"
TOP = 10

MENU = [("pantau", "Whale yang masih memegang posisi"), ("koin", "Long vs short satu koin, contoh: /koin BTC"),
        ("wallet", "Cek satu wallet, contoh: /wallet 0x..."), ("top", "Posisi whale terbesar sekarang"),
        ("hasil", "Rekap sinyal: benar dan salah"), ("status", "Kapan bot terakhir mengecek")]
VERSI_MENU = 1

BANTUAN = """**Yang bisa kamu ketik**

/pantau: whale yang sinyalnya sudah dikirim dan masih memegang posisi
/koin BTC: berapa whale yang long dan short di satu koin (ketik BTC saja juga bisa)
/wallet 0x...: cek satu wallet
/top: posisi whale terbesar sekarang
/hasil: rekap sinyal, berapa yang benar dan salah
/status: kapan bot terakhir mengecek"""


# ------------------------------------------------------------------ potongan teks
def untung(sisi, entry, px, nilai=None):
    """untung 2,4% (+$90 ribu) / rugi 0,3% (-$4 ribu)"""
    x = (px / entry - 1) * (1 if sisi == "LONG" else -1) * 100 if entry else 0
    if T.idn(abs(x)) == "0,0":
        return "impas"
    uang = "" if nilai is None else f" ({T.uang(nilai / px * entry * x / 100, True)})"
    return f"{'untung' if x > 0 else 'rugi'} {T.idn(abs(x))}%{uang}"


def tautan(w):
    return f"{T.pendek(w)} 🔗 [[HypurrScan|{T.scan(w)}]]"


def potong(blok):
    """Menggabungkan blok teks menjadi beberapa pesan yang masing-masing muat di Telegram."""
    hasil = [""]
    for b in blok:
        if hasil[-1] and len(T.polos(hasil[-1])) + len(T.polos(b)) + 2 > MAKS_HURUF:
            hasil.append("")
        hasil[-1] += ("\n\n" if hasil[-1] else "") + b
    return hasil


def angka(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def rekap(baris):
    """Rekap hasil.csv. Benar = harga bergerak searah whale pada waktu penilaiannya (4 jam, 24 jam, atau saat whale keluar)."""
    pakai = [b for b in baris if b.get("label") != "HEDGE"]
    nilai = [(b, angka(b.get("hasil_penilaian_persen"))) for b in pakai]
    sudah = [(b, x) for b, x in nilai if x is not None]
    if not pakai:
        return "📊 **HASIL SINYAL**\n\nBelum ada sinyal yang dikirim."
    if not sudah:
        return f"📊 **HASIL SINYAL**\n\nBelum ada yang bisa dinilai. {len(pakai)} sinyal masih menunggu waktunya (paling cepat 4 jam setelah dikirim)."

    def satu(nama, isi):
        benar = sum(1 for _, x in isi if x > 0)
        return f"{nama}: {benar} benar, {len(isi) - benar} salah ({bulat(benar / len(isi) * 100)}% benar), rata-rata {T.idn(sum(x for _, x in isi) / len(isi), 2, True)}%"
    b = ["📊 **HASIL SINYAL**", "", f"**{satu('Semua', sudah)}**"]
    if len(sudah) < 30:
        b += [f"Baru {len(sudah)} sinyal, belum cukup untuk menilai apakah skornya bagus."]
    b += [""]
    for k in ("KUAT", "CUKUP", "LEMAH"):
        isi = [(r, x) for r, x in sudah if r.get("jenis") == "SINYAL" and r.get("kelas") == k]
        if isi:
            b += [satu(k, isi)]
    isi = [(r, x) for r, x in sudah if r.get("jenis") == "SUPER"]
    if isi:
        b += [satu("SUPER", isi)]
    b += ["", "**Terakhir dinilai**"]
    for r, x in sudah[-5:][::-1]:
        b += [f"{'✅' if x > 0 else '❌'} {'SUPER ' if r.get('jenis') == 'SUPER' else ''}{r['arah']} {r['koin']} {T.idn(x, 1, True)}% ({r['waktu'].split(',')[0]})"]
    b += [""]
    if len(pakai) > len(sudah):
        b += [f"Masih menunggu dinilai: {len(pakai) - len(sudah)}"]
    if len(baris) > len(pakai):
        b += [f"HEDGE tidak dihitung: {len(baris) - len(pakai)}"]
    b += ["Dihitung dari harga saat sinyal dikirim, sebelum fee. Benar berarti harga bergerak searah whale."]
    return "\n".join(b)


class Penjawab:
    """Mendengarkan perintah selama satu putaran berjalan."""

    def __init__(self, pelacak):
        self.p, self.tg, self.api, self.st = pelacak, pelacak.tg, pelacak.api, pelacak.st
        self.berhenti, self.sibuk, self.tugas = False, False, None
        self.habis = 0                                            # jatah yang sudah terpakai di putaran ini
        self.lama = {"pos": {}, "spot": {}, "stake": {}} | catatan.baca_simpanan("perintah", {})     # dari putaran sebelumnya
        self.mids, self.mids_t = {}, -1e9
        self.wallet_dicek = 0

    # ================================================================ mendengarkan
    def mulai(self):
        self.tugas = asyncio.create_task(self.dengar())

    async def selesai(self, sabar):
        """Perintah yang sedang dikerjakan boleh diselesaikan dulu. Yang belum, dijawab di putaran berikutnya."""
        self.berhenti = True
        if self.sibuk and sabar > 0:
            await asyncio.wait([self.tugas], timeout=sabar)
        self.tugas.cancel()
        await asyncio.gather(self.tugas, return_exceptions=True)
        self.simpan()

    def simpan(self):
        """Posisi semua pemegang posisi besar, supaya perintah di awal putaran berikutnya tidak perlu membaca ulang."""
        akun, kini, pos = self.st["akun"], waktu.sekarang(), {}
        for a, r in akun.items():
            n = self.p.baru.get(a)
            if n and r.get("p"):
                pos[a] = {c: [v[0], v[1], round(v[2])] for c, v in n["pos"].items() if v[2] >= P.POSISI_DEBU}
            elif not n and a in self.lama["pos"]:
                pos[a] = self.lama["pos"][a]
        try:
            catatan.tulis_simpanan("perintah", {"pos": pos, **{k: {a: v for a, v in self.lama[k].items() if kini - v[0] < 6 * UMUR_SPOT} for k in ("spot", "stake")}})
        except OSError as e:
            self.p.cetak(f"  simpanan perintah gagal ditulis: {e}")

    async def dengar(self):
        # Nomor pesan terakhir tidak disimpan: Telegram sendiri yang mengingat mana yang sudah dijawab.
        nomor = 0
        while not self.berhenti:
            try:
                if self.st.get("menu") != VERSI_MENU:
                    await self.tg.pasang_menu(MENU)
                    self.st["menu"] = VERSI_MENU
                for u in await self.tg.pembaruan(nomor):
                    if self.berhenti or not self.boleh(u):
                        return
                    self.sibuk = True
                    await self.tangani(u.get("message") or {})
                    nomor = u["update_id"] + 1
                    await self.tg.pembaruan(nomor, 0)         # ditandai sudah dijawab
                    self.sibuk = False
                await asyncio.sleep(0.05)
            except asyncio.CancelledError:
                raise
            except Exception as e:
                self.sibuk = False
                if not isinstance(e, GagalKirim):
                    self.p.cetak(f"  perintah: {type(e).__name__}")
                await asyncio.sleep(5)

    def boleh(self, u):
        """Kalau jatah putaran ini habis, sisanya tetap antre dan dijawab di putaran berikutnya."""
        nama, _ = self.baca((u.get("message") or {}).get("text", ""))
        if nama not in ("wallet", "koin", "top"):
            return True
        return self.habis < JATAH and (nama != "wallet" or self.wallet_dicek < MAKS_WALLET)

    async def tangani(self, m):
        if str((m.get("chat") or {}).get("id")) != self.tg.chat or not m.get("text"):
            return                                                # orang lain tidak dijawab
        nama, isi = self.baca(m["text"])
        ketik = asyncio.create_task(self.mengetik())
        try:
            jawaban = await self.jawab(nama, isi)
        except GagalAPI:
            jawaban = ["Hyperliquid sedang tidak bisa dibaca. Coba lagi sebentar lagi."]
        except Exception:
            self.p.cetak(f"  perintah /{nama}:\n{traceback.format_exc()}")
            jawaban = ["Perintah ini gagal dikerjakan. Coba lagi sebentar lagi."]
        finally:
            ketik.cancel()
        for t in jawaban:
            try:
                await self.tg.teks(t, False, m.get("message_id"))
            except GagalKirim as e:
                if not e.tetap:
                    raise
        self.p.cetak(f"  dijawab: /{nama}")

    async def mengetik(self):
        while True:
            try:
                await self.tg.mengetik()
            except GagalKirim:
                pass
            await asyncio.sleep(4.5)

    def baca(self, teks):
        """Teks -> (nama perintah, isinya). 'BTC' saja = /koin BTC, alamat saja = /wallet."""
        kata = (teks or "").split()
        if not kata:
            return "bantuan", ""
        isi = kata[1] if len(kata) > 1 else ""
        if kata[0].startswith("/"):
            nama = kata[0][1:].split("@")[0].lower()
            return (nama, isi) if nama in dict(MENU) else ("bantuan", "")
        if len(kata) == 1:
            if kata[0].lower().startswith("0x"):
                return "wallet", kata[0]
            if self.cari_koin(kata[0]):
                return "koin", kata[0]
        return "bantuan", ""

    async def jawab(self, nama, isi):
        if nama == "bantuan":
            return [BANTUAN]
        if nama in ("pantau", "koin", "top") and not self.st["aktif"]:
            return ["Bot baru dinyalakan dan masih membaca semua wallet untuk pertama kali. Coba lagi sekitar 5 menit lagi."]
        for _ in range(100):                                      # daftar wallet disusun di detik-detik pertama putaran
            if self.p.milik or not self.st["aktif"]:
                break
            await asyncio.sleep(0.1)
        return await getattr(self, "_" + nama)(isi)

    # ================================================================ membaca data (tanpa menyentuh catatan pelacak)
    async def harga(self):
        if waktu.mono() - max(self.mids_t, self.p.mids_t) > 45:
            try:
                self.mids, self.mids_t = await asyncio.wait_for(self.api.harga(PRIORITAS), 5), waktu.mono()
            except (GagalAPI, asyncio.TimeoutError):
                pass
        return self.mids if self.mids_t > self.p.mids_t else self.p.mids

    def cari_koin(self, teks):
        """btc, $BTC, BTCUSDT, PEPE -> nama resminya di Hyperliquid"""
        nama = {c.lower(): c for c in self.p.perp}
        x = teks.lower().lstrip("$#")
        for y in (x, re.sub(r"[/_-]?(usdt|usdc|usd|perp)$", "", x)):
            if y and (y in nama or "k" + y in nama):
                return nama.get(y) or nama["k" + y]
        return None

    def semua(self, px, koin=None):
        """[(nilai, pemilik, koin, arah, entry)] semua posisi >= $1 juta dari wallet yang dipantau, terbesar dulu"""
        hasil = []
        for o in list(self.p.milik):
            for c, (jumlah, entry, _) in self.p.ringkas(o)[1].items():
                if c in self.p.perp and (koin is None or c == koin):
                    nilai = abs(jumlah) * (px.get(c) or self.p.perp[c]["mark"])
                    if nilai >= KOIN_MIN:
                        hasil.append((nilai, o, c, "LONG" if jumlah > 0 else "SHORT", entry))
        return sorted(hasil, reverse=True)

    async def posisi(self, a):
        """Posisi satu akun: dari putaran ini kalau sudah dibaca, kalau belum dari putaran sebelumnya."""
        if a in self.p.baru:
            return self.p.baru[a]
        if a not in self.lama["pos"]:
            self.habis += 2
            self.lama["pos"][a] = {c: list(v[:3]) for c, v in (await self.api.posisi(a, PRIORITAS))["pos"].items()}
        return {"pos": self.lama["pos"][a]}

    async def spot(self, a, umur=UMUR_SPOT):
        """(nilai spot, {koin perp: nilai spot}), cara hitungnya sama dengan yang dipakai notif"""
        s, kini = self.lama["spot"].get(a), waktu.sekarang()
        if not s or kini - s[0] > umur:
            nilai, per = 0.0, {}
            self.habis += 2
            for token, _, jumlah in await self.api.spot(a, PRIORITAS):
                t = self.p.token.get(token)
                if not t or t["vol"] < P.TOKEN_VOLUME_MIN:
                    continue
                v = jumlah * t["px"]
                nilai += v
                c = padanan_perp(t["nama"], t["px"], self.p.perp) if v > 0 and not t["nama"].startswith("USD") else None
                if c:
                    per[c] = per.get(c, 0) + v
            s = self.lama["spot"][a] = [int(kini), nilai, per]
        return s[1], s[2]

    async def label(self, akun, c, pos=None):
        """Label satu posisi, dengan aturan yang sama seperti di notif."""
        from pelacak import gabung
        if set(akun) & set(self.st["vault_mm"]["a"]):
            return "MARKET MAKER"
        if pos is None:
            pos = gabung([{k: v[:3] for k, v in n["pos"].items()} for n in await asyncio.gather(*[self.posisi(a) for a in akun])])
        if c not in pos:
            return "ARAH JELAS"
        spot = 0
        if pos[c][0] < 0:                                         # hanya short yang bisa berupa hedge
            spot = sum(per.get(c, 0) for _, per in await asyncio.gather(*[self.spot(a) for a in akun]))
            if c == "HYPE" and pos[c][2] >= STAKING_MIN:
                for a in akun:
                    s = self.lama["stake"].get(a)
                    if not s or waktu.sekarang() - s[0] > 6 * UMUR_SPOT:
                        self.habis += 20
                        s = self.lama["stake"][a] = [int(waktu.sekarang()), await self.api.staking(a, PRIORITAS)]
                    spot += s[1] * self.p.perp["HYPE"]["mark"]
        return label_posisi(c, {k: v[2] * (1 if v[0] > 0 else -1) for k, v in pos.items()}, {c: spot})

    async def label_semua(self, daftar):
        """Label untuk banyak posisi. BELUM_TERBACA kalau datanya gagal dibaca: tidak ditebak."""
        async def satu(d):
            try:
                return await self.label(self.p.milik.get(d[1]) or [d[1]], d[2])
            except GagalAPI:
                return BELUM_TERBACA
        return await asyncio.gather(*[satu(d) for d in daftar])

    def wakil(self, o, c):
        """Alamat yang memegang posisi terbesar di koin ini (untuk tautan)"""
        def nilai(a):
            n = self.p.baru.get(a)
            v = n["pos"].get(c) if n else self.st["akun"].get(a, {}).get("p", {}).get(c)
            return v[2] if v else 0
        return max(self.p.milik.get(o) or [o], key=nilai)

    def data_dari(self):
        """Kapan data posisinya dibaca"""
        t = self.st["cek"]
        return f"Data posisi: {waktu.cap(t).split(', ')[1]}" if t else "Data posisi: putaran ini"

    # ================================================================ /pantau
    async def _pantau(self, _):
        sinyal, px = sorted(self.p.sinyal_aktif(), key=lambda s: -s["t"]), await self.harga()
        if not sinyal:
            return ["👀 **WHALE YANG DIPANTAU**\n\nBelum ada. Tidak ada sinyal terkirim yang posisinya masih dipegang whale."]
        blok, naik, turun = [], 0, 0
        for i, s in enumerate(sinyal, 1):
            c, kini = s["c"], px.get(s["c"]) or self.p.perp.get(s["c"], {}).get("mark") or s["entry"]
            u = untung(s["s"], s["entry"], kini, s["sz"] * kini)
            naik, turun = naik + u.startswith("untung"), turun + u.startswith("rugi")
            nilai = "HEDGE, JANGAN DIIKUTI" if s["label"] == "HEDGE" else f"Score {s['skor']}, {kelas(s['skor'])}"
            ad = f" | {T.nama_ad(s['ad'])}" if s["ad"] else ""
            sisa = f"Sisa {bulat(s['sz'] / s['puncak'] * 100)}% dari ukuran terbesarnya\n" if s["sz"] < s["puncak"] * 0.995 else ""
            blok.append(f"**{i}. {s['s']} {c} {T.juta(s['sz'] * kini / 1e6)}** | {nilai}{ad}\nEntry {T.harga(s['entry'])} | sekarang {T.harga(kini)} → **{u}**\n"
                        f"{sisa}Sinyal dikirim {T.lama(waktu.sekarang() - s['t'])} lalu\n{tautan(s['w'])}")
        kepala = f"👀 **WHALE YANG DIPANTAU: {len(sinyal)}**\n{naik} sedang untung, {turun} sedang rugi"
        return potong([kepala] + blok + [f"Untung/rugi dihitung dari entry whale, sebelum fee. {self.data_dari()}"])

    # ================================================================ /koin
    async def _koin(self, isi):
        if not isi:
            return ["Tulis nama koinnya, misalnya /koin BTC"]
        c = self.cari_koin(isi)
        if not c:
            bersih = re.sub(r"[^A-Za-z0-9]", "", isi)[:15] or "Koin itu"
            return [f"{bersih} tidak ada di perp utama Hyperliquid. Saham, komoditas, dan token yang hanya ada di spot tidak ikut dipantau."]
        px = await self.harga()
        kini = px.get(c) or self.p.perp[c]["mark"]
        daftar = self.semua(px, c)
        if not daftar:
            return [f"**{c}, sekarang {T.harga(kini)}**\n\nBelum ada whale di koin ini (posisi minimal $1 juta dari wallet yang dipantau). {self.data_dari()}"]
        label = await self.label_semua(daftar)
        arah = [d for d, l in zip(daftar, label) if l not in ("HEDGE", "MARKET MAKER", BELUM_TERBACA)]
        L, S = ([d for d in arah if d[3] == x] for x in ("LONG", "SHORT"))
        jl, js = sum(d[0] for d in L), sum(d[0] for d in S)
        b = [f"**{c}, sekarang {T.harga(kini)}**", ""] + [f"{x}: {len(y)} whale, total {T.juta(j / 1e6)}" if y else f"{x}: tidak ada" for x, y, j in (("LONG", L, jl), ("SHORT", S, js))]
        if BELUM_TERBACA in label:
            b += ["→ Belum bisa disimpulkan, sebagian datanya belum terbaca. Coba lagi sebentar lagi."]
        elif arah and not (L and S):
            b += [f"→ **Semua uang di {'LONG' if L else 'SHORT'}**"]
        elif arah:
            p = bulat(max(jl, js) / (jl + js) * 100)
            b += ["→ Uang di LONG dan SHORT seimbang" if p == 50 else f"→ **Lebih banyak uang di {'LONG' if jl > js else 'SHORT'} ({p}%)**"]
        for nama in ("HEDGE", "MARKET MAKER", BELUM_TERBACA):
            isi_l = [d for d, l in zip(daftar, label) if l == nama]
            if isi_l:
                b += [f"Tidak dihitung: {len(isi_l)} {nama}, {T.juta(sum(d[0] for d in isi_l) / 1e6)}"]
        if arah:
            b += ["", "**Posisi terbesar**"]
            b += [f"{i}. {s} {T.juta(n / 1e6)}, entry {T.harga(e)}, {untung(s, e, kini)}\n    {tautan(self.wakil(o, c))}" for i, (n, o, _, s, e) in enumerate(arah[:3], 1)]
        nl, ns = (len({m["o"] for m in self.p.masih_masuk(c, x)}) for x in ("LONG", "SHORT"))
        b += ["", f"**{P.SUPER_JAM} jam terakhir**", f"{nl} whale baru masuk LONG, {ns} baru masuk SHORT (minimal $3 juta)" if nl or ns else "Belum ada whale baru yang masuk (minimal $3 juta)"]
        sig = sorted((s for s in self.p.sinyal_aktif() if s["c"] == c), key=lambda s: -s["t"])
        if sig:
            b += ["", "**Sinyal yang masih dipantau**"]
            b += [f"{s['s']} {T.juta(s['sz'] * kini / 1e6)}, " + ("HEDGE" if s["label"] == "HEDGE" else f"skor {s['skor']}, {kelas(s['skor'])}") for s in sig[:5]]
        b += ["", f"Dihitung dari posisi minimal $1 juta. {self.data_dari()}"]
        return ["\n".join(b)]

    # ================================================================ /top
    async def _top(self, _):
        px = await self.harga()
        calon = self.semua(px)[:3 * TOP]
        label = await self.label_semua(calon)
        pakai = [(d, l) for d, l in zip(calon, label) if l != "MARKET MAKER"][:TOP]
        if not pakai:
            return ["🏆 **POSISI WHALE TERBESAR**\n\nBelum ada posisi yang terbaca."]
        blok = ["🏆 **POSISI WHALE TERBESAR**"]
        for i, ((n, o, c, s, e), l) in enumerate(pakai, 1):
            kini = px.get(c) or self.p.perp[c]["mark"]
            blok.append(f"**{i}. {s} {c} {T.juta(n / 1e6)}**{'' if l == 'ARAH JELAS' else f' | {l}'}\n"
                        f"Entry {T.harga(e)} | sekarang {T.harga(kini)} → {untung(s, e, kini, n)}\n{tautan(self.wakil(o, c))}")
        return potong(blok + [f"MARKET MAKER tidak ditampilkan. {self.data_dari()}"])

    # ================================================================ /hasil
    async def _hasil(self, _):
        return [rekap(self.p.hasil if self.p.hasil is not None else catatan.baca_hasil())]

    # ================================================================ /status
    async def _status(self, _):
        kini, lap = waktu.sekarang(), self.st.get("lap")
        b = [f"✅ **{P.NAMA} menyala**", ""]
        if lap:
            b += [f"Pengecekan terakhir selesai: {waktu.cap(lap['t'])} ({T.lama(kini - lap['t'])} lalu)",
                  f"Wallet terbaca: {T.idn(lap['n'], 0)}" + (f", {lap['g']} gagal dibaca" if lap["g"] else ", tidak ada yang gagal")]
        else:
            b += ["Belum ada pengecekan yang selesai. Ini putaran pertama."]
        if self.p.dicek and not self.p.lap_selesai:
            b += [f"Sedang mengecek sekarang: {T.idn(self.p.dicek, 0)} wallet sudah terbaca"]
        besar = sum(1 for d in self.semua(self.p.mids) if d[0] >= P.POSISI_MIN)
        aktif = [a for a, r in self.st["akun"].items() if r.get("p") or r.get("v", 1)]
        penuh = sum(1 for a in aktif if a in self.p.riw and self.p.riw[a].penuh)
        b += ["", f"Posisi di atas $10 juta: {besar}", f"Sinyal yang masih dipantau: {len(self.p.sinyal_aktif())}"]
        if aktif:
            b += [f"Riwayat trade terkumpul: {T.idn(penuh, 0)} dari {T.idn(len(aktif), 0)} wallet aktif"]
        if self.st["tertunda"]:
            b += [f"Pesan yang belum terkirim: {len(self.st['tertunda'])}"]
        return ["\n".join(b)]

    # ================================================================ /wallet
    def cari_alamat(self, x):
        """Alamat lengkap, atau bentuk pendek seperti di notif (0x6269…0000) kalau walletnya dikenal."""
        x = x.lower().strip()
        if re.fullmatch(r"0x[0-9a-f]{40}", x):
            return x
        m = re.fullmatch(r"(0x[0-9a-f]{4,})(?:…|\.{2,3})([0-9a-f]{4,})", x)
        cocok = [a for a in self.st["akun"] if a.startswith(m[1]) and a.endswith(m[2])] if m else []
        return cocok[0] if len(cocok) == 1 else None

    async def _wallet(self, isi):
        if not isi:
            return ["Tulis alamat walletnya, misalnya /wallet 0x1234... (alamat lengkapnya bisa disalin dari HypurrScan)"]
        a = self.cari_alamat(isi)
        if not a:
            return ["Alamatnya tidak dikenali. Salin alamat lengkapnya, diawali 0x dan panjangnya 42 huruf."]
        self.wallet_dicek += 1
        self.habis += 40
        from pelacak import UNIFIED, gabung
        akun = list(self.p.milik.get(self.p.pemilik(a)) or [a])
        negara = dict(zip(akun, await asyncio.gather(*[self.api.posisi(x, PRIORITAS) for x in akun])))
        akun.sort(key=lambda x: (-sum(v[2] for v in negara[x]["pos"].values()), x != a))
        utama = akun[:6]                                          # sama seperti notif: maksimal 6 akun terbesar

        async def saldo(x):
            r = self.st["akun"].get(x, {})
            (nilai, _), mode = await asyncio.gather(self.spot(x, 60), self.mode(x, r))
            return nilai + (sum(v[3] for v in negara[x]["pos"].values()) if mode in UNIFIED else negara[x]["av"])
        jumlah, laba, trade = await asyncio.gather(asyncio.gather(*[saldo(x) for x in akun]),
                                                   asyncio.gather(*[self.api.untung_rugi(x, PRIORITAS) for x in utama]),
                                                   asyncio.gather(*[self.trade(x, negara[x]) for x in utama]))
        total_saldo = sum(jumlah)
        _, p30, ptot = (sum(x[i] for x in laba) / 1e6 for i in range(3))
        st = statistik(trade, waktu.sekarang())
        pos = {c: v for c, v in gabung([{k: v[:3] for k, v in n["pos"].items()} for n in negara.values()]).items() if v[2] >= P.POSISI_DEBU}
        urut = sorted(pos.items(), key=lambda x: -x[1][2])
        if not urut and not st["n"] and total_saldo < 1:
            return [f"👛 **WALLET {T.pendek(a)}**\n\nWallet ini kosong dan belum pernah trading perp di Hyperliquid dalam {P.RIWAYAT_HARI} hari terakhir."]
        besar = urut[0][1][2] if urut else 0
        r = besar / total_saldo if total_saldo > 0 else (99 if urut else 0)
        s = dict(p30=p30, ptot=ptot, r=r, saldo=total_saldo / 1e6)
        nilai = nilai_wallet(p30, ptot, r)
        ekor = f", posisi terbesar {T.idn(r)}x saldo{', risiko tinggi' if r >= P.NILAI_C_MIN else ''}" if urut else ""
        b = [f"👛 **WALLET {T.pendek(a)}**" + (f" (digabung dengan {len(akun) - 1} akun lain miliknya)" if len(akun) > 1 else ""), "",
             f"**Nilai {nilai}:** {T.ket_untung(s)}{ekor}", f"Saldo: {T.juta(total_saldo / 1e6)} (perp + spot)", ""]
        if urut:
            label = await self.label(akun, urut[0][0], pos)
            b += [f"**{len(urut)} posisi terbuka, total {T.juta(sum(v[2] for v in pos.values()) / 1e6)}** | {label}"]
            for c, (q, e, n) in urut[:10]:
                sisi = "LONG" if q > 0 else "SHORT"
                b += [f"{sisi} {c} {T.juta(n / 1e6)}, entry {T.harga(e)}, {untung(sisi, e, n / abs(q), n)}"]
            if len(urut) > 10:
                b += [f"dan {len(urut) - 10} posisi lain yang lebih kecil"]
        else:
            b += ["Tidak ada posisi terbuka"]
        b += ["", f"Win rate: {bulat(st['w'] / st['n'] * 100)}% ({st['w']} dari {st['n']} trade)" if st["n"] else "Win rate: belum ada trade selesai (90 hari)"]
        if st["n"] < P.TRADE_MIN_EV:
            b += [f"EV: **DATA KURANG** (di bawah {P.TRADE_MIN_EV} trade)"]
        else:
            wr = st["w"] / st["n"]
            b += [f"EV: {T.idn(wr * st['avgw'] - (1 - wr) * st['avgl'], 2, True)}% per trade"]
        if st["n"]:
            b += [f"Average size: {T.juta(st['avg'])}", f"Lama hold: biasanya {T.biasa(st['holdj'])} ({gaya_hold(st['holdj'])})", f"Averaging down: {st['adn']} dari {st['n']} trade"]
        if total_saldo < P.SALDO_MIN:
            b += ["", "Saldonya di bawah $2 juta, jadi wallet ini tidak memicu notif."]
        b += ["", f"🔗 [[Cek di HypurrScan|{T.scan(a)}]]"]
        return ["\n".join(b)]

    async def mode(self, a, r):
        return r["md"] if waktu.sekarang() - r.get("mdt", 0) < 86400 and "md" in r else await self.api.mode(a, PRIORITAS)

    async def trade(self, a, negara):
        """Daftar trade 90 hari. Bekerja di salinan, jadi riwayat milik pelacak tidak berubah."""
        r = Riwayat()
        if a in self.p.riw:
            async with self.p.gembok.setdefault(a, asyncio.Lock()):
                r = Riwayat.dari(copy.deepcopy(self.p.riw[a].jadi()))
        n = await r.perbarui(self.api, a, waktu.sekarang(), PRIORITAS)
        self.habis += 20 + n * 0.06
        return r.trade
