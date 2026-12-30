"""Simulasi utuh: bot sungguhan dijalankan berkali-kali melawan Hyperliquid dan Telegram tiruan.

python3 uji/simulasi.py            semua skenario
python3 uji/simulasi.py lihat      juga menampilkan semua pesan dan menyimpan gambarnya di /tmp/whale-sim
"""
import asyncio
import json
import os
import shutil
import sys
import tempfile

SINI = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(SINI), SINI]
KERJA = tempfile.mkdtemp()
PORT = 18_765
os.environ.update(HL_API=f"http://127.0.0.1:{PORT}", HL_PAPAN=f"http://127.0.0.1:{PORT}/papan", HL_WS=f"ws://127.0.0.1:{PORT}/ws", TG_API=f"http://127.0.0.1:{PORT}",
                  WT_DATA=f"{KERJA}/data", WT_SIMPANAN=f"{KERJA}/simpanan", TELEGRAM_BOT_TOKEN="TOKEN", TELEGRAM_CHAT_ID="123")

import bot  # noqa: E402
import pengaturan as P  # noqa: E402
import waktu  # noqa: E402
from aiohttp import web  # noqa: E402
from bursa import Bursa  # noqa: E402

LIHAT = "lihat" in sys.argv
P.DENGAR_MIN = 0.6
lulus, salah = 0, 0


def cek(nama, benar, ket=""):
    global lulus, salah
    if benar:
        lulus += 1
        if LIHAT:
            print(f"   ok  {nama}")
    else:
        salah += 1
        print(f"SALAH  {nama}  {ket}")


async def main():
    b = Bursa(1_798_600_000)
    waktu.sekarang = lambda: b.kini
    for c, p in dict(BTC=100_000, ETH=3500, SOL=200, XRP=2.5, HYPE=40, ARB=1.0, DOGE=.2, AVAX=30, LINK=20, SUI=4, NEAR=5, LTC=100, BNB=700, ADA=.8, APT=9, OP=2, TIA=5, kPEPE=.0123).items():
        b.harga(c, p)
    jalan = web.AppRunner(b.app())
    await jalan.setup()
    await web.TCPSite(jalan, "127.0.0.1", PORT).start()

    async def putaran(menit=5, **px):
        """Waktu maju, harga bergerak, lalu bot dijalankan satu kali. -> pesan baru"""
        b.kini += menit * 60
        for c, p in px.items():
            b.harga(c, p)
        return await jalankan()

    async def jalankan():
        n = len(b.pesan)
        kode = await bot.sekali()
        cek("bot selesai tanpa galat", kode == 0, kode)
        return b.pesan[n:]

    def awal(m):
        return [x["teks"].split("\n")[0] for x in m]

    def cari(m, teks):
        return next((x for x in m if teks in x["teks"]), None)

    # =============================================================== wallet
    W = {}

    def baru(nama, tunai=5e6, n=36, menang=21, avgw=4, avgl=3, juta=8.2, jam=48, ad=2, **k):
        W[nama] = b.wallet(nama, tunai, **k)
        if n:
            b.sejarah(W[nama], n, menang, avgw, avgl, juta, jam, ad=ad)
        return W[nama]

    baru("lama", 20e6)                                                       # sudah punya posisi besar sebelum bot dinyalakan
    b.trade(W["lama"], "BTC", 150)
    baru("hanyut", 8e6)
    b.trade(W["hanyut"], "BNB", 14_140)                                      # $9,898 juta
    baru("biasa", 6.4e6)
    baru("kuat", 12.5e6, n=58, menang=35, avgw=5, avgl=3.4, juta=14, jam=18, ad=1, untung=(6e5, 2.4e6, 15.2e6))
    baru("telat", 4e6, n=14, menang=8, avgw=9, avgl=5, juta=9, jam=120, ad=3, untung=(-1e5, -3e5, 5.1e6))
    baru("hedge", 5e6, n=40, menang=22, avgw=2.1, avgl=1.9, juta=11, jam=144, ad=0, spot={"UBTC": 120}, untung=(1e5, 4e5, 3.7e6))
    baru("pair", 9e6, n=41, menang=23, avgw=3.2, avgl=2.6, juta=12, jam=40)
    baru("kurang", 1.9e6, n=7, menang=6, avgw=3, avgl=2, juta=3.1, jam=9, ad=0, untung=(2e5, 9e5, 1.2e6))
    for i in range(3):
        baru(f"xrp{i}", 5e6, n=33 + i, menang=17 + i)
    baru("xrplawan", 5e6)
    baru("satu1", 5e6)
    baru("satu2", 5e6)
    baru("satu3", 5e6)
    b.w[W["satu1"]]["transfer"] = [W["satu2"]]
    baru("tambah", 6.4e6)
    baru("mm", 50e6)
    baru("miskin", 1.4e6, av=2.4e6)                                          # leaderboard bilang $2,4 juta, padahal saldonya kurang
    baru("sampah", 1.0e6, spot={"SAMPAH": 1e6}, av=6e6)                      # saldonya berupa token yang tidak laku
    baru("induk", 6e6)
    baru("anak", 5e6, n=10, menang=5, induk=W["induk"], papan=False)
    baru("unified", 5e6, mode="unifiedAccount", n=36)
    baru("bolak", 8e6)
    baru("hlpanak", 90e6, vault="hlp")
    baru("staker", 5e6, staking=600_000)
    baru("dibalik", 9e6)
    baru("rahasia", 7e6, papan=False)                                        # tidak ada di leaderboard
    for i in range(25):
        baru(f"penonton{i}", 2.5e6 + i * 1e5, n=0)

    # =============================================================== skenario
    print("1. Putaran pertama: hanya mencatat titik awal")
    m = await jalankan()
    cek("hanya pesan aktif", awal(m) == ["✅ Whale Tracker aktif"], awal(m))
    cek("jumlah posisi awal", "1 posisi di atas $10 juta yang sudah ada" in m[0]["teks"], m[0]["teks"])
    m = await putaran()
    cek("tidak ada pesan kalau tidak ada gerakan", m == [], awal(m))
    m = await putaran(BNB=710)                                               # nilai posisi 'hanyut' naik ke $10,04 juta tanpa menambah
    cek("harga naik saja bukan 'membuka posisi'", m == [], awal(m))

    print("2. Sinyal biasa, lalu whale keluar bertahap")
    b.trade(W["biasa"], "BTC", 150, pecah=6)
    b.trade(W["biasa"], "ARB", 4.5e6, 1.0)
    m = await putaran(BTC=100_600)
    cek("satu sinyal", awal(m) == ["🐋 WHALE LONG BTC, $15,1 juta"], awal(m))
    s1 = m[0]
    if s1:
        t = s1["teks"]
        cek("gambar terkirim", s1["cara"] == "sendPhoto" and s1["foto"][:4] == b"\x89PNG")
        cek("tanpa suara karena CUKUP", not s1["suara"] and "CUKUP | ARAH JELAS" in t, t)
        cek("statistik benar", "Win rate: 58% (21 dari 36 trade)" in t and "EV: +1,08% per trade | sisa untukmu: +0,48%" in t and "Average size: $8,2 juta" in t, t)
        cek("jarak", "BTC sudah NAIK 0,6% dari entry whale → MASIH DEKAT" in t)
        cek("nilai wallet", "Nilai A: untung 30 hari +$1 juta, total +$5 juta, posisi 2,3x saldo" in t, t)
        cek("lama hold", "biasanya 2 hari (SWING PENDEK), sekarang baru 5 menit" in t, t)
        cek("averaging down historis", "Averaging down: 2 dari 36 trade" in t, t)
        cek("tautan HypurrScan", f'href="https://hypurrscan.io/address/{W["biasa"]}"' in s1["html"])
    m = await putaran()
    cek("tidak dikirim dua kali", m == [], awal(m))
    b.trade(W["biasa"], "BTC", -20)
    m = await putaran(BTC=101_000)
    cek("berkurang 13%: diam", m == [], awal(m))
    b.harga("BTC", 101_800)
    b.trade(W["biasa"], "BTC", -20)
    m = await putaran()
    cek("mulai mengurangi", len(m) == 1 and m[0]["teks"] == "🔻 WHALE MULAI MENGURANGI: LONG BTC\nSisa 110 dari 150 BTC (berkurang 27%)\nHarga 101.800, +1,8% dari entry → AMBIL UNTUNG", m and m[0]["teks"])
    cek("membalas sinyal awal dan berbunyi", m[0]["balas"] == s1["no"] and m[0]["suara"] and m[0]["cara"] == "sendMessage")
    b.harga("BTC", 103_900)
    b.trade(W["biasa"], "BTC", -75, 103_900)
    m = await putaran()
    cek("turun dua tingkat sekaligus: hanya yang terdalam", awal(m) == ["🔻 WHALE HAMPIR KELUAR: LONG BTC"] and "Sisa 35 dari 150" in m[0]["teks"], awal(m))
    b.harga("BTC", 104_200)
    b.trade(W["biasa"], "BTC", -35)
    m = await putaran(menit=30)
    cek("sudah keluar", awal(m) == ["🔻 WHALE SUDAH KELUAR: LONG BTC"], awal(m))
    t = m[0]["teks"]
    hasil = 20 * 0 + 20 * 1800 + 75 * 3900 + 35 * 4200 + 20 * 600
    cek("isi pesan keluar", "Posisi 150 BTC sudah ditutup semua" in t and "Harga terakhir 104.200, +4,2% dari entry → AMBIL UNTUNG" in t and "Ditahan: " in t, t)
    cek("hasil whale", "Hasil whale: +$4" in t and "dari nilai posisi)" in t, (t, hasil))
    m = await putaran()
    cek("setelah keluar tidak ada pesan lagi", m == [], awal(m))
    b.harga("BTC", 100_000)

    print("3. Sinyal KUAT short, lalu balik arah")
    b.trade(W["kuat"], "ETH", -24e6 / 3500)
    b.trade(W["kuat"], "ARB", -7e6, 1.0)
    m = await putaran(ETH=3486)
    cek("sinyal kuat berbunyi", len(m) == 1 and m[0]["suara"] and "KUAT | ARAH JELAS" in m[0]["teks"] and "ETH sudah TURUN 0,4% dari entry whale → MASIH DEKAT" in m[0]["teks"], m and m[0]["teks"])
    s2 = m[0]
    b.kini += 3600
    b.harga("ETH", 3395)
    b.trade(W["kuat"], "ETH", 24e6 / 3500 + 12e6 / 3395)
    m = await putaran()
    cek("balik arah: balasan lalu sinyal baru", awal(m) == ["🔄 WHALE BALIK ARAH: SHORT → LONG ETH", "🐋 WHALE LONG ETH, $12 juta"], awal(m))
    if len(m) == 2:
        t = m[0]["teks"]
        cek("isi balik arah", "SHORT $24 juta ditutup di 3.395, -3,0% dari entry → AMBIL UNTUNG" in t and "Hasil whale: +$720 ribu (+3,0% dari nilai posisi)" in t and "Ditahan: 1 jam 5 menit" in t
            and "Sekarang LONG $12 juta, entry 3.395\nSinyal lengkap untuk LONG-nya dikirim terpisah dengan gambar." in t, t)
        cek("balik arah berbunyi dan membalas", m[0]["suara"] and m[0]["balas"] == s2["no"] and m[1]["balas"] is None and m[1]["foto"])

    print("4. Sudah telat, harga kembali, lalu cut loss")
    b.trade(W["telat"], "SOL", 55_000)
    m = await putaran(SOL=205.2)
    cek("telat", len(m) == 1 and "SOL sudah NAIK 2,6% dari entry whale → SUDAH TELAT, JANGAN KEJAR" in m[0]["teks"], m and m[0]["teks"])
    t = m[0]["teks"]
    cek("nilai B dan batas 74", "Nilai B: rugi 30 hari -$0,3 juta, tapi total masih +$5,1 juta" in t and "Baru 14 trade, jadi skor maksimal 74" in t and "EV ini hanya berlaku kalau ditahan lama" in t, t)
    s3 = m[0]
    m = await putaran(SOL=202)
    cek("belum kembali", m == [], awal(m))
    m = await putaran(SOL=200.6)
    cek("kembali ke entry", awal(m) == ["🐋 SOL KEMBALI KE ENTRY WHALE"], awal(m))
    t = m[0]["teks"]
    cek("isi kembali", "Harga sekarang 200,60, hanya +0,3% dari entry whale (200,00) → MASIH DEKAT\nSaat sinyal pertama: +2,6%, SUDAH TELAT\n\nWhale masih memegang posisi penuh: 55.000 SOL" in t
        and "→ +2,70%" in t, t)
    cek("kembali membalas, tanpa suara", m[0]["balas"] == s3["no"] and not m[0]["suara"])
    m = await putaran(SOL=200.1)
    cek("kembali hanya sekali", m == [], awal(m))
    b.harga("SOL", 193)
    b.trade(W["telat"], "SOL", -55_000)
    m = await putaran()
    cek("cut loss", awal(m) == ["🔻 WHALE SUDAH KELUAR: LONG SOL"] and "Harga terakhir 193,00, -3,5% dari entry → CUT LOSS" in m[0]["teks"] and "Hasil whale: -$385 ribu (-3,5% dari nilai posisi)" in m[0]["teks"], m and m[0]["teks"])

    print("5. HEDGE, PAIR TRADE, DATA KURANG, MARKET MAKER, saldo kurang")
    b.harga("BTC", 100_200)
    b.trade(W["hedge"], "BTC", -150)
    m = await putaran(BTC=100_600)
    t = m[0]["teks"] if m else ""
    cek("hedge", len(m) == 1 and "HEDGE: JANGAN DIIKUTI | tanpa skor" in t and "Dia juga pegang spot BTC $12,1 juta, jadi 80% short ini cuma pelindung. Taruhan bersihnya hanya $3 juta." in t and "Score" not in t and not m[0]["suara"], t)
    cek("hedge: lebih mahal dari whale", "LEBIH MAHAL DARI WHALE" in t)
    b.harga("ETH", 3500)
    b.trade(W["pair"], "BTC", -90)
    m = await putaran()
    cek("kaki pertama pair di bawah $10 juta: diam", m == [], awal(m))
    b.trade(W["pair"], "ETH", 10.5e6 / 3500)
    m = await putaran(ETH=3521)
    t = m[0]["teks"] if m else ""
    cek("pair trade", len(m) == 1 and "| PAIR TRADE" in t and "Pasangannya SHORT BTC $9,1 juta. Dia bertaruh ETH lebih kuat dari BTC, bukan bahwa pasar akan naik." in t, t)
    b.trade(W["kurang"], "HYPE", 10.4e6 / 40)
    m = await putaran(HYPE=40.56)
    t = m[0]["teks"] if m else ""
    cek("data kurang, nilai C", len(m) == 1 and "EV: DATA KURANG (di bawah 10 trade)" in t and "PERINGATAN: nilai wallet C" in t and "HATI-HATI" in t and "Win rate: 86% (6 dari 7 trade)" in t and "risiko tinggi" in t, t)
    for i, c in enumerate(("BTC", "SOL", "XRP", "DOGE", "AVAX", "LINK", "SUI", "NEAR", "LTC", "ADA", "APT", "OP")):
        b.trade(W["mm"], c, (12e6 if i < 2 else 3.2e6) * (1 if i % 2 else -1) / b.px[c])
    m = await putaran()
    cek("market maker tidak dikirim", m == [], awal(m))
    b.trade(W["hlpanak"], "BTC", 300)
    m = await putaran()
    cek("vault market maker Hyperliquid tidak dikirim", m == [], awal(m))
    b.trade(W["miskin"], "BTC", 110)
    b.trade(W["sampah"], "BTC", 110)
    m = await putaran()
    cek("saldo di bawah $2 juta tidak dikirim", m == [], awal(m))
    b.trade(W["staker"], "HYPE", -11e6 / 40.56)
    m = await putaran()
    cek("HYPE yang di-staking dihitung sebagai hedge", len(m) == 1 and "HEDGE: JANGAN DIIKUTI" in m[0]["teks"] and "(spot + staking)" in m[0]["teks"], m and m[0]["teks"])

    print("6. SUPER dan WHALE TERBELAH")
    for i, (w, q) in enumerate((("xrp0", 5.1e6), ("xrp1", 4.2e6))):
        b.trade(W[w], "XRP", q / 2.5)
        m = await putaran(menit=60)
        cek(f"whale ke-{i + 1}: belum SUPER", m == [], awal(m))
    b.trade(W["xrplawan"], "XRP", -8.1e6 / 2.5)
    m = await putaran(menit=60)
    cek("whale lawan: diam", m == [], awal(m))
    b.trade(W["xrp2"], "XRP", 3.6e6 / 2.5)
    m = await putaran(menit=65, XRP=2.513)
    t = m[0]["teks"] if m else ""
    cek("SUPER", len(m) == 1 and t.startswith("🐋🐋🐋 SUPER: 3 WHALE LONG XRP\nTotal $13 juta dalam 3 jam 5 menit") and m[0]["suara"] and m[0]["foto"], t)
    cek("WHALE TERBELAH", "WHALE TERBELAH: ada 1 whale SHORT XRP $8,1 juta di arah sebaliknya" in t, t)
    cek("isi SUPER", "di antara ketiganya." in t and "XRP sudah NAIK 0,5% dari entry rata-rata → MASIH DEKAT" in t and "Nilai A" in t and "(17 dari 33 trade)" in t, t)
    b.trade(W["biasa"], "XRP", 3.5e6 / 2.513)
    m = await putaran()
    cek("SUPER tidak diulang untuk whale ke-4", m == [], awal(m))
    for w in ("satu1", "satu2", "satu3"):
        b.trade(W[w], "SUI", 1e6)
    m = await putaran()
    cek("dua wallet milik orang yang sama (pernah transfer): bukan SUPER", m == [], awal(m))
    b.trade(W["biasa"], "SUI", 0.9e6)
    m = await putaran()
    cek("setelah ada pemilik ketiga yang berbeda: SUPER", awal(m) == ["🐋🐋🐋 SUPER: 3 WHALE LONG SUI"], awal(m))

    print("7. Averaging down")
    b.harga("BTC", 100_000)
    b.trade(W["tambah"], "BTC", 150)
    b.trade(W["tambah"], "ARB", 4.5e6, 1.0)
    m = await putaran()
    cek("sinyal", awal(m) == ["🐋 WHALE LONG BTC, $15 juta"] and "BTC masih SAMA dengan entry whale → MASIH DEKAT" in m[0]["teks"], m and m[0]["teks"])
    s4 = m[0]
    b.harga("BTC", 97_000)
    b.trade(W["tambah"], "BTC", 40)
    m = await putaran(menit=120)
    t = m[0]["teks"] if m else ""
    cek("averaging down pertama", len(m) == 1 and "⚠️ AVERAGING DOWN: LONG BTC\nWhale menambah 40 BTC di 97.000, saat harga 3,0% di bawah entry rata-ratanya\nPosisi: 150 → 190 BTC\nEntry rata-rata: 100.000 → 99.368\n\n"
        "Jarak dari entry awal: BTC sudah TURUN 3,0% → WHALE SEDANG RUGI" in t and "Poin menambah posisi dan poin jarak jadi 0." in t and "averaging down di 2 dari 36 trade sebelumnya" in t, t)
    cek("averaging down tanpa suara, membalas", m[0]["balas"] == s4["no"] and not m[0]["suara"])
    b.harga("BTC", 95_500)
    b.trade(W["tambah"], "BTC", 60)
    m = await putaran(menit=120)
    t = m[0]["teks"] if m else ""
    cek("averaging down kedua", len(m) == 1 and "AVERAGING DOWN 2x" in t and "Entry rata-rata: 99.368 → 98.440" in t and "Skor maksimal 59 selama label ini masih ada." in t and "Rugi mengambang" in t and "LEMAH" in t, t)
    m = await putaran(BTC=100_300)
    cek("harga pulih: label dicabut diam-diam", m == [], awal(m))
    st = json.load(open(f"{KERJA}/data/state.json"))
    s = next(s for s in st["sinyal"].values() if s["w"] == W["tambah"])
    cek("label tercatat dicabut", s["ad"] == 0 and s["e0"] is None and s["puncak"] == 250, s)

    print("8. Posisi lama, harga hanyut, sub-akun, unified, wallet baru dari arus transaksi")
    b.trade(W["lama"], "BTC", 5)
    m = await putaran()
    cek("posisi yang sudah ada sejak awal ditambah: diam", m == [], awal(m))
    b.trade(W["lama"], "BTC", -75)
    await putaran()
    b.trade(W["lama"], "BTC", 40)
    m = await putaran()
    cek("turun ke bawah $9 juta lalu melewati $10 juta lagi: dikirim", awal(m) == ["🐋 WHALE LONG BTC, $12 juta"], awal(m))
    b.trade(W["hanyut"], "BNB", 200)
    m = await putaran()
    cek("posisi hanyut yang akhirnya ditambah: dikirim", awal(m) == ["🐋 WHALE LONG BNB, $10,2 juta"], awal(m))
    b.trade(W["induk"], "AVAX", 6e6 / 30)
    b.trade(W["anak"], "AVAX", 5.5e6 / 30)
    m = await putaran()
    t = m[0]["teks"] if m else ""
    cek("posisi dipecah ke sub-akun tetap tertangkap", awal(m) == ["🐋 WHALE LONG AVAX, $11,5 juta"] and "(+1 sub-akun)" in t and "dari 46 trade" in t, t)
    s5 = m[0] if m else None
    b.trade(W["anak"], "AVAX", -5.5e6 / 30)
    m = await putaran()
    cek("satu sub-akun keluar = berkurang 48%", awal(m) == ["🔻 WHALE MULAI MENGURANGI: LONG AVAX"] and m[0]["balas"] == s5["no"] and "berkurang 48%" in m[0]["teks"], m and m[0]["teks"])
    b.trade(W["unified"], "LINK", 12e6 / 20)
    m = await putaran()
    t = m[0]["teks"] if m else ""
    cek("akun unified: saldo dibaca dari sisi spot", len(m) == 1 and "posisi 2,4x saldo $5 juta" in t, t)
    b.trade(W["rahasia"], "SOL", 11e6 / b.px["SOL"])
    b.siar = [{"coin": "SOL", "side": "B", "px": str(b.px["SOL"]), "sz": str(11e6 / b.px["SOL"]), "time": 1, "hash": "0x", "tid": 1, "users": [W["rahasia"].upper().replace("0X", "0x"), "0x" + "9" * 40]}]
    m = await putaran()
    cek("wallet di luar leaderboard ketemu dari transaksinya", awal(m) == ["🐋 WHALE LONG SOL, $11 juta"], awal(m))
    b.siar = []

    print("9. Ditutup lalu dibuka lagi di antara dua pengecekan")
    b.trade(W["bolak"], "LTC", 120_000)
    m = await putaran()
    cek("sinyal", awal(m) == ["🐋 WHALE LONG LTC, $12 juta"], awal(m))
    b.trade(W["bolak"], "LTC", -120_000, 101, t=b.kini + 60)
    b.trade(W["bolak"], "LTC", 120_000, 100.5, t=b.kini + 120)
    m = await putaran()
    cek("keluar lalu sinyal baru", awal(m) == ["🔻 WHALE SUDAH KELUAR: LONG LTC", "🐋 WHALE LONG LTC, $12 juta"], awal(m))

    print("10. Gangguan: Hyperliquid, Telegram, dan leaderboard")
    b.rusak_wallet = {W["bolak"]}
    m = await putaran()
    cek("wallet tidak terbaca: tidak dianggap keluar", m == [], awal(m))
    b.rusak_wallet = set()
    b.rusak = {"clearinghouseState"}
    m = await putaran()
    cek("semua posisi tidak terbaca: diam", m == [], awal(m))
    b.rusak = {"userFillsByTime"}
    b.trade(W["bolak"], "LTC", -120_000, 103)
    m = await putaran(LTC=103)
    cek("riwayat tidak terbaca: ditunda", m == [], awal(m))
    b.rusak = {"papan"}
    m = await putaran()
    cek("putaran berikutnya terkirim, leaderboard rusak pun jalan", awal(m) == ["🔻 WHALE SUDAH KELUAR: LONG LTC"], awal(m))
    b.rusak = set()
    b.telegram_mati = True
    b.trade(W["dibalik"], "DOGE", 60e6)
    m = await putaran()
    cek("Telegram mati: belum terkirim", m == [], awal(m))
    b.telegram_mati = False
    m = await putaran()
    cek("Telegram hidup lagi: sinyal tertunda dikirim lengkap dengan gambar", awal(m) == ["🐋 WHALE LONG DOGE, $12 juta"] and m[0]["foto"], awal(m))
    s6 = m[0] if m else None
    b.trade(W["dibalik"], "DOGE", -60e6)
    m = await putaran()
    cek("balasannya tetap menempel ke sinyal itu", awal(m) == ["🔻 WHALE SUDAH KELUAR: LONG DOGE"] and m[0]["balas"] == s6["no"], awal(m))

    print("11. Bot mati 9 jam")
    b.trade(W["dibalik"], "ADA", 15e6, t=b.kini + 3600)                      # dibuka 8 jam sebelum bot hidup lagi
    b.trade(W["dibalik"], "NEAR", 2.4e6, t=b.kini + 8 * 3600)                # dibuka 1 jam sebelum bot hidup lagi
    b.trade(W["unified"], "LINK", -12e6 / 20, t=b.kini + 2 * 3600)
    m = await putaran(menit=9 * 60)
    cek("posisi yang sudah basi hanya dicatat, yang baru dan yang keluar tetap dikabari",
        sorted(awal(m)) == sorted(["🐋 WHALE LONG NEAR, $12 juta", "🔻 WHALE SUDAH KELUAR: LONG LINK"]), awal(m))
    t = cari(m, "NEAR")
    cek("lama hold setelah bot mati", t and "sekarang baru 1 jam" in t["teks"], t and t["teks"])

    print("12. Short: averaging down, menambah melewati puncak, tingkat keluar, balik arah kecil")
    baru("pendek", 12e6)
    baru("empat1", 5e6)
    baru("empat2", 5e6)
    baru("empat3", 5e6)
    baru("empat4", 5e6)
    baru("rewel", 5e6)
    baru("panjang", 6e6)
    baru("sudahad", 8e6)
    b.trade(W["sudahad"], "ETH", 4e6 / 3500, 3500)
    m = await putaran()
    cek("wallet baru di leaderboard: diam", m == [], awal(m))
    b.trade(W["pendek"], "AVAX", -400_000)
    m = await putaran()
    cek("short AVAX", awal(m) == ["🐋 WHALE SHORT AVAX, $12 juta"], awal(m))
    s7 = m[0]
    b.harga("AVAX", 30.6)
    b.trade(W["pendek"], "AVAX", -100_000)
    m = await putaran(menit=90)
    t = m[0]["teks"] if m else ""
    cek("short averaging down", "⚠️ AVERAGING DOWN: SHORT AVAX\nWhale menambah 100.000 AVAX di 30,60, saat harga 2,0% di atas entry rata-ratanya\nPosisi: 400.000 → 500.000 AVAX" in t
        and "AVAX sudah NAIK 2,0% → LEBIH MAHAL DARI WHALE" in t and m[0]["balas"] == s7["no"], t)
    b.harga("AVAX", 29)
    b.trade(W["pendek"], "AVAX", 130_000)
    m = await putaran()
    cek("berkurang 26% dari puncak baru", awal(m) == ["🔻 WHALE MULAI MENGURANGI: SHORT AVAX"] and "Sisa 370.000 dari 500.000 AVAX (berkurang 26%)" in m[0]["teks"] and "-3,7% dari entry → AMBIL UNTUNG" in m[0]["teks"], m and m[0]["teks"])
    b.trade(W["pendek"], "AVAX", -230_000)
    m = await putaran()
    cek("menambah lagi melewati puncak: diam", m == [], awal(m))
    b.trade(W["pendek"], "AVAX", 180_000)
    m = await putaran()
    cek("tiap tingkat hanya sekali", m == [], awal(m))
    b.trade(W["pendek"], "AVAX", 130_000)
    m = await putaran()
    cek("keluar separuh dari puncak 600.000", awal(m) == ["🔻 WHALE KELUAR SEPARUH: SHORT AVAX"] and "dari 600.000 AVAX" in m[0]["teks"], m and m[0]["teks"])
    b.trade(W["pendek"], "AVAX", 290_000 + 40_000)
    m = await putaran()
    t = m[0]["teks"] if m else ""
    cek("balik arah ke posisi kecil: tanpa janji sinyal baru", awal(m) == ["🔄 WHALE BALIK ARAH: SHORT → LONG AVAX"] and "Sekarang LONG $1,2 juta, entry 29,00" in t and "Sinyal lengkap" not in t, t)

    print("13. Empat whale sekaligus, dan data yang terus gagal dibaca")
    for i in range(1, 5):
        b.trade(W[f"empat{i}"], "TIA", (3 + i * .5) * 1e6 / 5)
    m = await putaran()
    t = m[0]["teks"] if m else ""
    cek("SUPER 4 whale", awal(m) == ["🐋🐋🐋 SUPER: 4 WHALE LONG TIA"] and "di antara keempatnya." in t and "dalam 5 menit" in t and "WHALE TERBELAH" not in t, t)
    b.rusak = {"portfolio"}
    b.trade(W["rewel"], "OP", 6e6)
    hasil = [awal(await putaran()) for _ in range(3)]
    cek("untung/rugi terus gagal dibaca: tetap dikirim di percobaan ke-3", hasil == [[], [], ["🐋 WHALE LONG OP, $12 juta"]], hasil)
    b.rusak = {"candleSnapshot"}
    b.trade(W["panjang"], "kPEPE", 11e6 / .0123)
    m = await putaran()
    cek("candle gagal dibaca: gambar tetap ada", awal(m) == ["🐋 WHALE LONG kPEPE, $11 juta"] and m[0]["foto"] and "Entry whale 0,01230" in m[0]["teks"], m and m[0]["teks"])
    b.rusak = set()

    print("13b. Posisi dipindah antar sub-akun, dan SUPER yang datanya gagal dibaca")
    baru("kakak", 6e6)
    baru("adik", 6e6, induk=W["kakak"])
    for i in range(3):
        baru(f"tiga{i}", 5e6)
    b.trade(W["adik"], "NEAR", 9e6 / b.px["NEAR"])
    m = await putaran()
    cek("wallet baru dengan posisi $9 juta: diam", m == [], awal(m))
    st = json.load(open(f"{KERJA}/data/state.json"))
    cek("sub-akun sudah dikenali", st["akun"][W["adik"]].get("m") == W["kakak"], st["akun"][W["adik"]])
    b.trade(W["adik"], "NEAR", -9e6 / b.px["NEAR"])
    b.trade(W["kakak"], "NEAR", 9e6 / b.px["NEAR"])
    b.rusak_wallet = {W["adik"]}
    hasil = [awal(await putaran()) for _ in range(4)]
    cek("dipindah antar akun sendiri, satu akun tidak terbaca 4 putaran: tidak ada notif palsu", hasil == [[], [], [], []], hasil)
    b.rusak_wallet = set()
    m = await putaran()
    cek("setelah terbaca lagi tetap diam", m == [], awal(m))
    b.trade(W["kakak"], "NEAR", 2e6 / b.px["NEAR"])
    m = await putaran()
    cek("baru dikirim saat benar-benar melewati $10 juta", awal(m) == ["🐋 WHALE LONG NEAR, $11 juta"], awal(m))
    b.trade(W["kakak"], "NEAR", -5.5e6 / b.px["NEAR"])
    b.trade(W["adik"], "NEAR", 5.5e6 / b.px["NEAR"])
    b.rusak_wallet = {W["adik"]}
    m = await putaran()
    b.rusak_wallet = set()
    m += await putaran()
    cek("separuh dipindah ke sub-akun: tidak dianggap mengurangi", m == [], awal(m))
    b.rusak = {"portfolio"}
    for i in range(3):
        b.trade(W[f"tiga{i}"], "APT", 4e6 / b.px["APT"])
    b.trade(W["rewel"], "LINK", 12e6 / b.px["LINK"])
    hasil = [awal(await putaran()) for _ in range(3)]
    cek("SUPER dengan untung/rugi yang terus gagal dibaca: tetap dikirim di percobaan ke-3",
        hasil[:2] == [[], []] and sorted(hasil[2]) == ["🐋 WHALE LONG LINK, $12 juta", "🐋🐋🐋 SUPER: 3 WHALE LONG APT"], hasil)
    b.rusak = set()

    print("14. Averaging down yang terjadi sebelum sinyal pertama, dan gambar gagal dibuat")
    import gambar
    b.kini += 2 * 3600
    b.harga("ETH", 3400)
    b.trade(W["sudahad"], "ETH", 7e6 / 3400)
    asli, gambar.buat = gambar.buat, lambda *a, **k: 1 / 0
    m = await putaran()
    gambar.buat = asli
    t = m[0]["teks"] if m else ""
    cek("label averaging down di sinyal pertama", len(m) == 1 and "| ARAH JELAS | AVERAGING DOWN" in t and "AVERAGING DOWN: whale menambah 2.059 ETH di 3.400, saat harga 2,9% di bawah entry rata-ratanya" in t
        and "Jarak: ETH sudah TURUN 2,9% dari entry awal → WHALE SEDANG RUGI" in t, t)
    cek("gambar gagal: teksnya tetap dikirim", m and m[0]["cara"] == "sendMessage" and not m[0]["foto"])

    print("15. Token Telegram salah")
    os.environ["TELEGRAM_BOT_TOKEN"] = "SALAH"
    b.trade(W["sudahad"], "ETH", -b.w[W["sudahad"]]["pos"]["ETH"]["s"])
    b.kini += 300
    kode = await bot.sekali()
    cek("token salah: putaran ditandai merah", kode == 1, kode)
    os.environ["TELEGRAM_BOT_TOKEN"] = "TOKEN"

    print("16. Catatan hasil")
    await putaran(menit=24 * 60)
    import catatan
    h = {x["id"]: x for x in catatan.baca_hasil()}
    sinyal = [x for x in h.values() if x["jenis"] == "SINYAL"]
    cek("semua sinyal dan SUPER tercatat", len(h) == sum(1 for x in b.pesan if x["cara"] == "sendPhoto") + 1, len(h))
    satu = next(x for x in sinyal if x["koin"] == "BTC" and x["wallet"] == W["biasa"])
    cek("harga 4 jam, 24 jam, dan saat tutup terisi", all(satu[k] for k in ("harga_4j", "harga_24j", "harga_tutup", "terburuk_24j_persen", "waktu_tutup")), satu)
    cek("hasil saat whale tutup", abs(float(satu["hasil_tutup_persen"]) - (104_200 / 100_600 - 1) * 100) < .02, satu["hasil_tutup_persen"])
    cek("dinilai sesuai gayanya", satu["dinilai_saat"] == "24 jam" and satu["hasil_penilaian_persen"] == satu["hasil_24j_persen"])
    panjang = next(x for x in sinyal if x["wallet"] == W["telat"])
    cek("SWING PANJANG dinilai saat whale tutup", panjang["dinilai_saat"] == "whale menutup posisi" and panjang["hasil_penilaian_persen"] == panjang["hasil_tutup_persen"] != "", panjang)

    st = json.load(open(f"{KERJA}/data/state.json"))
    print(f"\ncatatan {os.path.getsize(f'{KERJA}/data/state.json') / 1024:.0f} KB untuk {len(st['akun'])} wallet, {len(b.pesan)} pesan, permintaan: {b.hitung}")
    if LIHAT:
        shutil.rmtree("/tmp/whale-sim", ignore_errors=True)
        os.makedirs("/tmp/whale-sim")
        for x in b.pesan:
            print(f"\n----- #{x['no']} {'BERBUNYI' if x['suara'] else 'tanpa suara'}{' balas #' + str(x['balas']) if x['balas'] else ''}{' +gambar' if x['foto'] else ''}\n{x['teks']}")
            if x["foto"]:
                open(f"/tmp/whale-sim/{x['no']:02d}.png", "wb").write(x["foto"])
        shutil.copy(f"{KERJA}/data/hasil.csv", "/tmp/whale-sim/")
    await jalan.cleanup()


asyncio.run(main())
shutil.rmtree(KERJA, ignore_errors=True)
print(f"\n{lulus} pemeriksaan lulus, {salah} gagal")
sys.exit(1 if salah else 0)
