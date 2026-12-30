"""Whale Tracker. Perintah:

    python3 bot.py sekali          satu pengecekan (dijalankan cron-job.org tiap 5 menit)
    python3 bot.py cek             tes semua sumber data, tidak mengirim apa pun ke Telegram
    python3 bot.py telegram-test   kirim contoh sinyal ke Telegram
"""
import asyncio
import os
import sys
import traceback

import aiohttp

import catatan
import contoh
import gambar
import pengaturan as P
import pesan as T
import waktu
from aturan import bersuara
from hyperliquid import SEGERA, GagalAPI, Hyperliquid
from pelacak import Pelacak
from riwayat import Riwayat, statistik
from telegram import GagalKirim, Telegram


def buka_sesi():
    return aiohttp.ClientSession(connector=aiohttp.TCPConnector(limit=40), headers={"User-Agent": "whale-tracker"})


def rahasia():
    token, chat = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip(), os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat:
        kurang = " dan ".join(n for n, v in (("TELEGRAM_BOT_TOKEN", token), ("TELEGRAM_CHAT_ID", chat)) if not v)
        sys.exit(f"{kurang} belum diisi di GitHub Secrets (Settings > Secrets and variables > Actions).")
    return token, chat


# ------------------------------------------------------------------ sekali
async def sekali():
    token, chat = rahasia()
    st = catatan.baca()
    riw = {a: Riwayat.dari(d) for a, d in catatan.baca_simpanan("riwayat", {}).items()}
    papan = catatan.baca_simpanan("papan", {})
    async with buka_sesi() as sesi:
        api = Hyperliquid(sesi)
        p = Pelacak(api, Telegram(sesi, token, chat), st, riw, papan)
        try:
            await p.putaran()
        except GagalAPI as e:
            print(f"Hyperliquid sedang tidak bisa dibaca: {e}. Dicoba lagi di putaran berikutnya.")
            return 0
        print(p.laporan())
        if api.ditolak:
            print(f"Hyperliquid meminta pelan-pelan {api.ditolak} kali (sudah ditangani otomatis).")
        if p.telegram_ditolak:
            print(f"TELEGRAM MENOLAK PESAN: {p.telegram_ditolak}\nCek TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, dan pastikan kamu sudah menekan Start di bot-nya.")
            return 1
    return 0


# ------------------------------------------------------------------ cek
async def cek():
    gagal = []

    async def tes(nama, kerja, wajib=True):
        try:
            ket = await kerja
            print(f"OK     {nama}: {ket}")
            return True
        except Exception as e:
            print(f"GAGAL  {nama}: {type(e).__name__} {e}")
            if wajib:
                gagal.append(nama)
            return False

    async with buka_sesi() as sesi:
        api = Hyperliquid(sesi)
        d = {}

        async def pasar():
            d["perp"] = await api.pasar_perp()
            return f"{len(d['perp'])} koin, BTC {T.harga(d['perp']['BTC']['mark'])}"

        async def spot():
            d["token"] = await api.pasar_spot()
            return f"{len(d['token'])} token"

        async def papan():
            a, jumlah, _ = await api.papan()
            d["papan"] = a
            besar = sum(1 for v in a.values() if v[0] >= P.SALDO_MIN)
            return f"{T.idn(jumlah, 0)} akun, {T.idn(besar, 0)} bersaldo $2 juta ke atas"

        async def posisi():
            atas = sorted(d["papan"], key=lambda a: -d["papan"][a][1])[:60]
            isi = await asyncio.gather(*[api.posisi(a) for a in atas])
            semua = [(v[2], a, c, v) for a, n in zip(atas, isi) for c, v in n["pos"].items() if c in d["perp"]]
            d["besar"] = max(semua)
            nilai, a, c, v = d["besar"]
            return f"{len(atas)} wallet terbaca. Terbesar: {T.pendek(a)} {'LONG' if v[0] > 0 else 'SHORT'} {c} {T.juta(nilai / 1e6)}"

        async def saldo():
            p = Pelacak(api, None, catatan.kosong(), {}, {})
            p.perp, p.token = d["perp"], d["token"]
            a = d["besar"][1]
            total, per = await p.saldo_akun(a)
            return f"{T.pendek(a)} {T.juta(total / 1e6)} (mode {p.st['akun'][a]['md']}, spot searah koin perp: {len(per)})"

        async def riwayat():
            _, a, c, v = d["besar"]
            r = Riwayat()
            n = await r.perbarui(api, a, waktu.sekarang(), SEGERA)
            s = statistik([r.trade], waktu.sekarang())
            cocok = c in r.buka and abs(r.buka[c]["s"] - v[0]) <= 0.02 * abs(v[0])
            wr = f", win rate {T.bulat(s['w'] / s['n'] * 100)}%" if s["n"] else ""
            return f"{T.pendek(a)} {n} transaksi, {s['n']} trade selesai{wr}, posisi {c} {'cocok' if cocok else 'berubah saat dibaca'}"

        async def untung():
            x = await api.untung_rugi(d["besar"][1])
            return "7 hari {}, 30 hari {}, total {}".format(*[T.juta(v / 1e6, True) for v in x])

        async def pemilik():
            peran, _ = await api.peran(d["besar"][1])
            return f"{peran}, {len(await api.sub_akun(d['besar'][1]))} sub-akun, {len(await api.lawan_transfer(d['besar'][1], (waktu.sekarang() - 180 * 86400) * 1000))} lawan transfer"

        async def lilin():
            c = await api.candle("BTC", "15m", waktu.sekarang() - 52 * 900, waktu.sekarang())
            d["candle"] = gambar.dari_candle(c)
            return f"{len(c)} candle BTC 15 menit"

        async def arus():
            tampung, berhenti = {}, asyncio.Event()
            t = asyncio.create_task(api.arus(["BTC", "ETH", "SOL"], tampung, berhenti))
            await asyncio.sleep(12)
            berhenti.set()
            t.cancel()
            if not tampung:
                raise RuntimeError("tidak ada transaksi yang masuk")
            return f"{len(tampung)} wallet terlihat dalam 12 detik"

        async def foto():
            s = contoh.data()["long"]
            return f"{len(await asyncio.to_thread(gambar.buat, 'sinyal', s, contoh.candle('LONG', s['entry'], s['now'], s['biji']), True)) // 1024} KB"

        async def tele():
            token, chat = rahasia()
            return f"@{(await Telegram(sesi, token, chat).siapa())['username']}"

        if await tes("Harga koin perp", pasar()) and await tes("Harga token spot", spot()) and await tes("Daftar wallet besar", papan()):
            if await tes("Posisi wallet", posisi()):
                await tes("Saldo wallet", saldo())
                await tes("Riwayat transaksi", riwayat())
                await tes("Untung/rugi wallet", untung())
                await tes("Pemilik dan sub-akun", pemilik())
        await tes("Candle", lilin())
        await tes("Arus transaksi langsung", arus(), wajib=False)
        await tes("Gambar", foto())
        await tes("Telegram", tele())
    if gagal:
        print(f"\nBelum siap. Yang gagal: {', '.join(gagal)}")
        return 1
    print("\nSemua sumber wajib berfungsi. Bot siap dijalankan.")
    return 0


# ------------------------------------------------------------------ telegram-test
async def telegram_test():
    """Mengirim tiga contoh: sinyal KUAT (berbunyi), sinyal CUKUP (tanpa suara), dan balasan saat whale keluar (berbunyi)."""
    token, chat = rahasia()
    S = contoh.data()
    async with buka_sesi() as sesi:
        tg = Telegram(sesi, token, chat)
        try:
            for k in ("short", "long"):
                s = S[k]
                png = await asyncio.to_thread(gambar.buat, "sinyal", s, contoh.candle(s["side"], s["entry"], s["now"], s["biji"]), True)
                no = await tg.foto(png, "**CONTOH, bukan sinyal sungguhan**\n\n" + T.sinyal(s), bersuara("sinyal", s))
            await tg.teks(T.berkurang(50, "LONG", "BTC", 72, 150, 103_000, 100_000) + "\n\n(contoh)", bersuara("keluar"), no)
        except GagalKirim as e:
            print(f"Telegram menolak: {e}\nCek TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, dan pastikan kamu sudah menekan Start di bot-nya.")
            return 1
    print("Tiga pesan contoh terkirim. Cek Telegram kamu.")
    return 0


PERINTAH = {"sekali": sekali, "cek": cek, "telegram-test": telegram_test}

if __name__ == "__main__":
    nama = sys.argv[1] if len(sys.argv) > 1 else "sekali"
    if nama not in PERINTAH:
        sys.exit(f"Perintah tidak dikenal: {nama}. Pilihannya: {', '.join(PERINTAH)}")
    try:
        sys.exit(asyncio.run(PERINTAH[nama]()))
    except KeyboardInterrupt:
        pass
    except Exception:
        traceback.print_exc()
        sys.exit(1)
