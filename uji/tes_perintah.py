"""Uji semua perintah Telegram melawan Hyperliquid dan Telegram tiruan.   python3 uji/tes_perintah.py [lihat]"""
import asyncio
import json
import os
import shutil
import sys
import tempfile

SINI = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(SINI), SINI]
KERJA, PORT = tempfile.mkdtemp(), 18_766
os.environ.update(HL_API=f"http://127.0.0.1:{PORT}", HL_PAPAN=f"http://127.0.0.1:{PORT}/papan", HL_WS=f"ws://127.0.0.1:{PORT}/ws", TG_API=f"http://127.0.0.1:{PORT}",
                  WT_DATA=f"{KERJA}/data", WT_SIMPANAN=f"{KERJA}/simpanan", TELEGRAM_BOT_TOKEN="TOKEN", TELEGRAM_CHAT_ID="123")
import bot  # noqa: E402
import pengaturan as P  # noqa: E402
import perintah  # noqa: E402
import waktu  # noqa: E402
from aiohttp import web  # noqa: E402
from bursa import Bursa  # noqa: E402

P.DENGAR_MIN = 1.5
lulus = salah = 0


def cek(nama, benar, ket=""):
    global lulus, salah
    lulus, salah = lulus + bool(benar), salah + (not benar)
    if not benar:
        print(f"SALAH  {nama}\n{ket}")


async def main():
    b = Bursa(1_798_600_000)
    waktu.sekarang = lambda: b.kini
    for c, p in dict(BTC=100_000, ETH=3500, SOL=200, HYPE=40, ARB=1.0, AVAX=30, OP=2, SUI=4, LINK=20, NEAR=5, APT=9, DOGE=.2, kPEPE=.0123).items():
        b.harga(c, p)
    r = web.AppRunner(b.app())
    await r.setup()
    await web.TCPSite(r, "127.0.0.1", PORT).start()

    async def putaran(*teks, menit=5, chat=123):
        """Mengetik perintah, lalu menjalankan bot. -> (semua pesan baru, hanya jawaban perintah)"""
        b.kini += menit * 60
        for t in teks:
            b.ketik(t, chat)
        n = len(b.pesan)
        cek("bot selesai tanpa galat", await bot.sekali() == 0)
        baru = b.pesan[n:]
        jawab = [x for x in baru if (x["balas"] or 0) > 9000]
        if "lihat" in sys.argv:
            for x in jawab:
                print(f"\n----- {teks}\n{x['teks']}")
        return [x for x in baru if x not in jawab], jawab

    W = {}

    def baru(nama, tunai=8e6, n=36, **k):
        W[nama] = b.wallet(nama, tunai, **k)
        if n:
            b.sejarah(W[nama], n, round(n * .6), 4, 3, 8, 48, ad=2)
    for i in range(6):
        baru(f"a{i}")
    baru("hedge", spot={"UBTC": 120})
    baru("mm", 50e6)
    baru("induk", 6e6)
    baru("anak", 5e6, n=4, induk=W["induk"], papan=False)
    baru("miskin", 9e5, n=3, papan=False)
    baru("asing", 7e6, papan=False)
    b.trade(W["a0"], "BTC", 300, 98_000)
    b.trade(W["a1"], "BTC", -200, 101_000)
    b.trade(W["a2"], "BTC", 9)                                  # $900 ribu: di bawah batas
    b.trade(W["hedge"], "BTC", -150)
    for i, c in enumerate(("BTC", "SOL", "ETH", "DOGE", "AVAX", "LINK", "SUI", "NEAR", "APT", "OP")):
        b.trade(W["mm"], c, 5e6 * (1 if i % 2 else -1) / b.px[c])

    # ------------------------------------------------ putaran pertama
    notif, j = await putaran("/start", "/koin BTC", "/status")
    cek("notif lama tidak berubah", [x["teks"].split("\n")[0] for x in notif] == ["✅ Whale Tracker aktif"], notif)
    cek("start -> daftar perintah", "Yang bisa kamu ketik" in j[0]["teks"], j)
    cek("belum aktif", "Bot baru dinyalakan" in j[1]["teks"], j[1])
    cek("status putaran pertama", "Belum ada pengecekan yang selesai" in j[2]["teks"] or "Wallet terbaca: 9" in j[2]["teks"], j[2])
    cek("jawaban tanpa suara", not any(x["suara"] for x in j))
    cek("menu terpasang", b.menu and [m["command"] for m in json.loads(b.menu)] == ["pantau", "koin", "wallet", "top", "hasil", "status"])

    # ------------------------------------------------ koin
    notif, j = await putaran("/koin BTC", "btc", "/koin pepe", "/koin TSLA", "/koin", "/koin@whale_bot BTCUSDT", "halo bot", "/pantau", "/hasil")
    cek("tidak ada notif palsu", notif == [], notif)
    cek("semua dijawab berurutan", len(j) == 9, len(j))
    t = j[0]["teks"]
    cek("jumlah dan total", "LONG: 1 whale, total $30 juta\nSHORT: 1 whale, total $20 juta\n→ Lebih banyak uang di LONG (60%)" in t, t)
    cek("hedge dan market maker dipisah", "Tidak dihitung: 1 HEDGE, $15 juta" in t and "Tidak dihitung: 1 MARKET MAKER, $5 juta" in t, t)
    cek("posisi terbesar", "1. LONG $30 juta, entry 98.000, untung 2,0%" in t and "2. SHORT $20 juta, entry 101.000, untung 1,0%" in t, t)
    cek("btc saja = /koin BTC", all(x["teks"].split("Data posisi")[0] == t.split("Data posisi")[0] for x in (j[1], j[5])))
    cek("pepe -> kPEPE, kosong", "kPEPE" in j[2]["teks"] and "Belum ada whale di koin ini" in j[2]["teks"], j[2])
    cek("saham ditolak", "TSLA tidak ada di perp utama" in j[3]["teks"], j[3])
    cek("koin kosong", "Tulis nama koinnya" in j[4]["teks"])
    cek("tidak dimengerti -> bantuan", "Yang bisa kamu ketik" in j[6]["teks"])
    cek("pantau kosong", "Belum ada." in j[7]["teks"])
    cek("hasil kosong", "Belum ada sinyal yang dikirim" in j[8]["teks"], j[8])

    # ------------------------------------------------ sinyal baru di putaran yang sama dengan perintah
    b.trade(W["a3"], "ETH", 14e6 / 3500)
    b.trade(W["a4"], "SOL", -12e6 / 200)
    b.trade(W["induk"], "AVAX", 6e6 / 30)
    b.trade(W["anak"], "AVAX", 6e6 / 30)
    notif, _ = await putaran("/wallet " + W["a3"], "/top")
    cek("sinyal tetap terkirim walau ada perintah", sorted(x["teks"].split("\n")[0] for x in notif) == sorted(["🐋 WHALE LONG ETH, $14 juta", "🐋 WHALE SHORT SOL, $12 juta", "🐋 WHALE LONG AVAX, $12 juta"]), notif)
    sinyal_a3 = next(x for x in notif if "ETH" in x["teks"])
    b.trade(W["a3"], "ETH", -4e6 / 3500)
    b.harga("ETH", 3570)
    notif, j = await putaran("/pantau", "/koin eth", "/status", "/top", menit=60)
    cek("whale keluar tetap jalan", [x["teks"].split("\n")[0] for x in notif] == ["🔻 WHALE MULAI MENGURANGI: LONG ETH"], notif)
    notif, j = await putaran("/pantau", "/koin eth", "/status", "/top")
    t = j[0]["teks"]
    cek("pantau", "WHALE YANG DIPANTAU: 3\n1 sedang untung, 0 sedang rugi" in t and "LONG ETH $10,2 juta" in t and "→ untung 2,0% (+$200 ribu)\nSisa 71% dari ukuran terbesarnya" in t and "Sinyal dikirim 1 jam 5 menit lalu" in t, t)
    cek("koin: whale baru dan sinyal", "SHORT: tidak ada\n→ Semua uang di LONG" in j[1]["teks"] and "1 whale baru masuk LONG, 0 baru masuk SHORT" in j[1]["teks"] and "Sinyal yang masih dipantau\nLONG $10,2 juta, skor" in j[1]["teks"], j[1]["teks"])
    t = j[2]["teks"]
    cek("status", "Pengecekan terakhir selesai:" in t and "(5 menit lalu)" in t and "Wallet terbaca: 10, tidak ada yang gagal" in t and "Sinyal yang masih dipantau: 3" in t, t)
    t = j[3]["teks"]
    cek("top", t.index("LONG BTC $30 juta") < t.index("SHORT BTC $20 juta") < t.index("SHORT BTC $15 juta | HEDGE") < t.index("SHORT SOL $12 juta") and "LONG AVAX $12 juta" in t, t)

    # ------------------------------------------------ wallet
    sebelum = json.load(open(f"{KERJA}/data/state.json"))["akun"]
    pendek = W["a3"][:6] + "…" + W["a3"][-4:]
    _, j = await putaran("/wallet " + W["a0"], W["anak"], "/wallet " + W["miskin"], "/wallet 0x" + "9" * 40, "/wallet 0xabc", "/wallet")
    t = j[0]["teks"]
    s = next(x["teks"] for x in b.pesan if "WHALE LONG ETH" in x["teks"])
    cek("wallet", "Nilai B: untung 30 hari +$1 juta, total +$5 juta, posisi terbesar 3,5x saldo" in t and "LONG BTC $30 juta, entry 98.000, untung 2,0% (+$600 ribu)" in t and "| ARAH JELAS" in t
        and "Win rate: 61% (22 dari 36 trade)" in t and "EV: +" in t and "Averaging down: 2 dari 36 trade" in t, t)
    ambil = lambda t, x: next(k for k in t.split("\n") if k.startswith(x)).split(" |")[0]
    cek("angkanya sama dengan di notif", all(ambil(s, x) == ambil(t, x) for x in ("Win rate:", "EV:", "Average size:", "Averaging down:")), (s, t))
    t = j[1]["teks"]
    cek("sub-akun digabung", "digabung dengan 1 akun lain" in t and "LONG AVAX $12 juta" in t and "dari 40 trade" in t, t)
    t = j[2]["teks"]
    cek("wallet kecil", "Saldonya di bawah $2 juta" in t and "DATA KURANG" in t and "Tidak ada posisi terbuka" in t, t)
    cek("wallet kosong", "Wallet ini kosong" in j[3]["teks"], j[3]["teks"])
    cek("alamat salah", "Alamatnya tidak dikenali" in j[4]["teks"] and "Tulis alamat walletnya" in j[5]["teks"])
    sesudah = json.load(open(f"{KERJA}/data/state.json"))["akun"]
    cek("wallet yang ditanya tidak ikut masuk daftar pantauan", set(sebelum) == set(sesudah), set(sesudah) - set(sebelum))
    _, j = await putaran(*["/wallet " + W[f"a{i % 6}"] for i in range(7)])
    cek("maksimal 5 /wallet per putaran", len(j) == 5, len(j))
    _, j = await putaran()
    cek("sisanya dijawab di putaran berikutnya", len(j) == 2, len(j))
    _, j = await putaran(pendek, "/status")
    cek("alamat pendek seperti di notif dikenali", len(j) == 2 and "WALLET 0x6133…0000" in j[0]["teks"], j)

    # ------------------------------------------------ keamanan dan gangguan
    _, j = await putaran("/status", chat=999)
    cek("orang lain tidak dijawab", j == [] and b.ketikan == [], (j, b.ketikan))
    b.rusak = {"portfolio"}
    b.trade(W["a5"], "ETH", 12e6 / 3570)
    b.rusak = {"spotClearinghouseState"}
    _, j = await putaran("/koin BTC", menit=70)                 # saldo spot yang tersimpan sudah lebih dari sejam
    cek("data label gagal: tidak ditebak", j and "LONG: 1 whale, total $30 juta\nSHORT: tidak ada" in j[0]["teks"] and "LABEL BELUM TERBACA" in j[0]["teks"] and "Belum bisa disimpulkan" in j[0]["teks"], j)
    b.rusak = set()
    notif, j = await putaran("/wallet **[[x|y]]<b>", "/koin <b>*", "a" * 3000)
    cek("isi aneh aman", len(j) == 3, j)
    b.telegram_mati = True
    await putaran("/status")
    b.telegram_mati = False
    _, j = await putaran()
    cek("Telegram mati: dijawab setelah hidup", len(j) == 1 and "menyala" in j[0]["teks"], j)
    cek("tiap perintah hanya dijawab sekali", (await putaran())[1] == [])

    # ------------------------------------------------ hasil
    b.harga("ETH", 3700)
    await putaran(menit=25 * 60)
    _, j = await putaran("/hasil")
    t = j[0]["teks"]
    cek("hasil", "Semua: " in t and "✅ LONG ETH" in t and "belum cukup untuk menilai" in t, t)
    baris = [dict(jenis="SINYAL", label="ARAH JELAS", kelas=k, koin="BTC", arah="LONG", waktu="30 Des 2026, 10.00 WIB", hasil_penilaian_persen=h) for k, h in (("KUAT", "2.0"), ("KUAT", -1.0), ("LEMAH", "0.0"), ("CUKUP", ""))]
    baris += [dict(baris[0], label="HEDGE", kelas="", hasil_penilaian_persen="-9"), dict(baris[0], jenis="SUPER", label=None, kelas=None, hasil_penilaian_persen=3)]
    t = perintah.rekap(baris)
    cek("rekap", "Semua: 2 benar, 2 salah (50% benar), rata-rata +1,00%" in t and "KUAT: 1 benar, 1 salah (50% benar), rata-rata +0,50%" in t and "SUPER: 1 benar, 0 salah" in t
        and "Masih menunggu dinilai: 1" in t and "HEDGE tidak dihitung: 1" in t, t)
    p = perintah.potong(["x" * 1000] * 9)
    cek("pesan panjang dipecah", len(p) == 3 and max(map(len, p)) < 4096, len(p))
    cek("sinyal lama tetap punya gambar", sinyal_a3["foto"])
    await r.cleanup()


asyncio.run(main())
shutil.rmtree(KERJA, ignore_errors=True)
print(f"\n{lulus} pemeriksaan lulus, {salah} gagal")
sys.exit(1 if salah else 0)
