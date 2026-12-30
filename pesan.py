"""Semua teks yang dikirim ke Telegram. Formatnya mengikuti halaman contoh yang sudah di-ACC.

Penanda di dalam teks:  **tebal**   dan   [[teks tautan|alamat]]
Diubah ke HTML Telegram oleh fungsi html().
"""
import html as _html
import math
import re

import pengaturan as P
from aturan import bulat


# ------------------------------------------------------------------ format angka Indonesia
def idn(x, d=1, tanda=False):
    """1234.5 -> 1.234,5 ; tanda=True menambah + untuk angka positif"""
    s = f"{abs(x):,.{d}f}".replace(",", "_").replace(".", ",").replace("_", ".")
    if not re.search(r"[1-9]", s):
        return ("+" if tanda else "") + s
    return ("-" if x < 0 else "+" if tanda else "") + s


def juta(m, tanda=False):
    """Nilai dalam juta dolar -> $8,2 juta / $15 juta / $40 ribu / $1,2 miliar"""
    awal = "-" if m < 0 else "+" if tanda else ""
    a = abs(m)
    if a >= 999.95:
        angka, satuan = a / 1000, "miliar"
    elif a >= 0.095 or a == 0:
        angka, satuan = a, "juta"
    elif a * 1000 >= 0.95:
        return f"{awal}${idn(a * 1000, 0)} ribu"
    else:
        return f"{awal}${idn(a * 1e6, 0)}"
    r = round(angka, 1)
    return f"{awal}${idn(r, 0 if r == int(r) else 1)} {satuan}"


def uang(usd, tanda=False):
    """Hasil whale: +$477 ribu / -$1,2 juta"""
    awal = "-" if usd < 0 else "+" if tanda else ""
    a = abs(usd)
    if a >= 999_500:
        return juta(usd / 1e6, tanda)
    if a >= 950:
        return f"{awal}${idn(a / 1000, 0)} ribu"
    return f"{awal}${idn(a, 0)}"


def harga(p):
    if p >= 1000:
        d = 0
    elif p >= 10:
        d = 2
    elif p >= 1:
        d = 3
    else:
        d = 3 - math.floor(math.log10(p)) if p > 0 else 2
    return idn(p, min(d, 10))


def jumlah(x):
    """Jumlah koin: 150 / 112,5 / 55.000"""
    a = abs(x)
    d = 0 if a >= 1000 else 1 if a >= 100 else 2 if a >= 1 else 4
    s = idn(a, d)
    return s.rstrip("0").rstrip(",") if "," in s else s


def lama(detik):
    """10 menit / 4 jam 20 menit / 1 hari 20 jam"""
    m = max(1, int(detik // 60))
    if m < 60:
        return f"{m} menit"
    j, m = divmod(m, 60)
    if j < 24:
        return f"{j} jam" + (f" {m} menit" if m else "")
    h, j = divmod(j, 24)
    return f"{h} hari" + (f" {j} jam" if j else "")


def biasa(jam):
    """Lama hold yang biasa: 2 hari / 18 jam / 25 menit"""
    if jam >= 24:
        return f"{round(jam / 24)} hari"
    if jam >= 1:
        return f"{round(jam)} jam"
    return f"{max(1, round(jam * 60))} menit"


def pendek(alamat):
    return alamat if "…" in alamat else f"{alamat[:6]}…{alamat[-4:]}"


def scan(alamat):
    return f"https://hypurrscan.io/address/{alamat}"


# ------------------------------------------------------------------ potongan teks bersama
def ket_untung(s):
    """untung 30 hari +$1,1 juta, total +$8,3 juta"""
    a, b = s["p30"], s["ptot"]
    if a == 0 and b == 0:
        return "belum ada catatan untung/rugi"
    if a == 0:
        kiri = "30 hari terakhir $0"
    else:
        kiri = ("untung" if a > 0 else "rugi") + f" 30 hari {juta(a, True)}"
    if a < 0 < b or b < 0 < a:
        return f"{kiri}, tapi total masih {juta(b, True)}"
    return f"{kiri}, total {juta(b, True)}"


def ket_rasio(s):
    return f"posisi {idn(s['r'])}x saldo {juta(s['saldo'])}" + (", risiko tinggi" if s["r"] >= P.NILAI_C_MIN else "")


def gerak(s, dari="entry whale", besar=True):
    """BTC sudah NAIK 0,6% dari entry whale"""
    x = idn(abs(s["raw"]))
    if x == "0,0":
        return f"{s['coin']} masih SAMA dengan {dari}" if besar else f"{s['coin']} masih sama dengan {dari}"
    arah = "naik" if s["raw"] >= 0 else "turun"
    return f"{s['coin']} sudah {arah.upper() if besar else arah} {x}% dari {dari}"


def sejak(s):
    """sekarang baru 10 menit / sekarang sudah 3 hari"""
    if s.get("umur") is None:
        return ""
    sudah = s["holdj"] is not None and s["umur"] > s["holdj"] * 3600
    return f"sekarang {'sudah' if sudah else 'baru'} {lama(s['umur'])}"


def baris_wallet(s):
    lain = f" (+{s['sub']} sub-akun)" if s.get("sub") else ""
    return f"Wallet {pendek(s['wallet'])}{lain}"


def pita_ad(s):
    """Penjelasan averaging down yang sudah terjadi sebelum sinyal pertama."""
    k = s.get("adk")
    if not s.get("ad") or not k:
        return None
    sisi = "bawah" if s["side"] == "LONG" else "atas"
    return (f"whale menambah {jumlah(k['q'])} {s['coin']} di {harga(k['px'])}, "
            f"saat harga {idn(k['buruk'])}% di {sisi} entry rata-ratanya")


def nama_ad(n):
    return "AVERAGING DOWN" + (f" {n}x" if n >= 2 else "")


def kalimat_hedge(koin, pendek_jt, spot_jt, staking=False):
    """Dia juga pegang spot BTC $12 juta, jadi 80% short ini cuma pelindung. ..."""
    apa = f"{koin} {juta(spot_jt)} (spot + staking)" if staking else f"spot {koin} {juta(spot_jt)}"
    bersih = pendek_jt - spot_jt
    if bersih <= 0.05:
        return f"Dia juga pegang {apa}, jadi seluruh short ini cuma pelindung."
    return (f"Dia juga pegang {apa}, jadi {bulat(spot_jt / pendek_jt * 100)}% short ini cuma pelindung. "
            f"Taruhan bersihnya hanya {juta(bersih)}.")


def _gabung(x):
    return x[0] if len(x) == 1 else ", ".join(x[:-1]) + " dan " + x[-1]


def kalimat_pair(koin, side, lawan):
    """lawan = [(koin, juta), ...] di arah sebaliknya, terbesar dulu"""
    balik = "SHORT" if side == "LONG" else "LONG"
    utama = lawan[:2]
    bagian = [f"{balik} {k} {juta(v)}" for k, v in utama]
    if len(lawan) > 2:
        bagian.append(f"{len(lawan) - 2} posisi lain")
    nama = _gabung([k for k, _ in utama])
    if side == "LONG":
        return f"Pasangannya {_gabung(bagian)}. Dia bertaruh {koin} lebih kuat dari {nama}, bukan bahwa pasar akan naik."
    return f"Pasangannya {_gabung(bagian)}. Dia bertaruh {koin} lebih lemah dari {nama}, bukan bahwa pasar akan turun."


# ------------------------------------------------------------------ 1. sinyal pertama (teks di bawah gambar)
def sinyal(s):
    c, n = s["coin"], s["n"]
    ad = s.get("ad", 0)
    b = [f"🐋 **WHALE {s['side']} {c}, {juta(s['size'])}**"]
    ekor = f" | {nama_ad(ad)}" if ad else ""
    if s["label"] == "HEDGE":
        b += [f"**HEDGE: JANGAN DIIKUTI** | tanpa skor{ekor}", "", s["pita"], ""]
    else:
        b += [f"**Score: {s['score']}/100, {s['kls']}** | {s['label']}{ekor}", ""]
        if s.get("pita"):
            b += [s["pita"], ""]
    if pita_ad(s):
        b += [f"**{nama_ad(ad)}:** {pita_ad(s)}", ""]
    if s["grade"] == "C":
        b += ["**PERINGATAN:** nilai wallet C", ""]
    dari = "entry awal" if ad else "entry whale"
    b += [f"**Nilai {s['grade']}:** {ket_untung(s)}, {ket_rasio(s)}",
          f"**Jarak:** {gerak(s, dari)} → **{s['kat']}**",
          f"Entry whale {harga(s['entry'])} | sekarang {harga(s['now'])}", ""]
    b += [f"Win rate: {bulat(s['wr'])}% ({s['w']} dari {n} trade)" if n else "Win rate: belum ada trade selesai (90 hari)"]
    if s["kurang"]:
        b += [f"EV: **DATA KURANG** (di bawah {P.TRADE_MIN_EV} trade)"]
    else:
        b += [f"EV: {idn(s['ev'], 2, True)}% per trade | sisa untukmu: {idn(s['sisa'], 2, True)}%"]
        if s["gaya"] == "SWING PANJANG":
            b += ["EV ini hanya berlaku kalau ditahan lama"]
        if n < P.TRADE_MIN_KUAT and s["label"] != "HEDGE":
            b += [f"Baru {n} trade, jadi skor maksimal {P.SKOR_MAKS_TRADE_SEDIKIT}"]
    b += [f"Conviction: {s['conv']} | Confidence: {s['conf']}",
          f"Average size: {juta(s['avg']) if s['avg'] else 'belum ada data'} | Total size: {juta(s['total'])}"]
    hold = f"biasanya {biasa(s['holdj'])} ({s['gaya']})" if s["holdj"] is not None else "belum ada data"
    b += [f"Lama hold: {hold}" + (f", {sejak(s)}" if sejak(s) else "")]
    if n:
        b += [f"Averaging down: {s['adn']} dari {n} trade"]
    b += [f"Whale lain searah: {s['searah']} ({P.SUPER_JAM} jam terakhir)", "",
          baris_wallet(s), f"🔗 [[Cek di HypurrScan|{scan(s['wallet'])}]]"]
    return "\n".join(b)


# ------------------------------------------------------------------ 2. SUPER
def _antara(n):
    return {3: "ketiganya", 4: "keempatnya", 5: "kelimanya"}.get(n, "semuanya")


def terbelah(d):
    """ada 1 whale SHORT XRP $8,1 juta di arah sebaliknya"""
    if not d.get("lawan_n"):
        return None
    balik = "SHORT" if d["side"] == "LONG" else "LONG"
    return f"ada {d['lawan_n']} whale {balik} {d['coin']} {juta(d['lawan_jt'])} di arah sebaliknya"


def rentang(detik):
    return lama(detik) if detik >= P_MENIT_CEK * 60 else f"{P_MENIT_CEK} menit"


P_MENIT_CEK = 5
MAKS_BARIS_SUPER = 6


def super_(d):
    """d: side, coin, w=[{grade,wallet,size,entry,w,n}], entry, now, raw, kat, rentang (detik), lawan_n, lawan_jt"""
    n = len(d["w"])
    tot = sum(x["size"] for x in d["w"])
    b = [f"🐋🐋🐋 **SUPER: {n} WHALE {d['side']} {d['coin']}**", f"**Total {juta(tot)}** dalam {rentang(d['rentang'])}", ""]
    if terbelah(d):
        b += [f"**WHALE TERBELAH:** {terbelah(d)}", ""]
    for i, x in enumerate(d["w"][:MAKS_BARIS_SUPER], 1):
        wr = f"Win rate {bulat(x['w'] / x['n'] * 100)}% ({x['w']} dari {x['n']} trade)" if x["n"] else "Win rate: belum ada trade selesai"
        b += [f"**{i}. {juta(x['size'])} di {harga(x['entry'])}** | Nilai {x['grade']}", wr,
              f"{pendek(x['wallet'])} 🔗 [[HypurrScan|{scan(x['wallet'])}]]", ""]
    if n > MAKS_BARIS_SUPER:
        b += [f"dan {n - MAKS_BARIS_SUPER} whale lain", ""]
    b += [f"Entry rata-rata {harga(d['entry'])} | sekarang {harga(d['now'])}",
          f"**Jarak:** {gerak(d, 'entry rata-rata')} → **{d['kat']}**", "",
          f"Pemiliknya berbeda: tidak ada sub-akun atau transfer yang terdeteksi di antara {_antara(n)}."]
    return "\n".join(b)


# ------------------------------------------------------------------ 3. balasan setelah sinyal
def kembali(s, awal):
    """s = hitungan sekarang, awal = {raw, score, sisa, kurang} saat sinyal pertama; s['pegang'] dan s['puncak'] = jumlah koin"""
    c = s["coin"]
    dari = "entry awal whale" if s.get("ad") else "entry whale"
    x = idn(s["raw"], 1, True)
    x = f"hanya {x}%" if x not in ("+0,0", "0,0") else "sama"
    ujung = "dari" if x != "sama" else "dengan"
    b = [f"🐋 **{c} KEMBALI KE ENTRY WHALE**",
         f"Harga sekarang {harga(s['now'])}, {x} {ujung} {dari} ({harga(s['acuan'])}) → **{s['kat']}**",
         f"Saat sinyal pertama: {idn(awal['raw'], 1, True)}%, SUDAH TELAT", ""]
    if s["pegang"] >= s["puncak"] * 0.995:
        b += [f"Whale masih memegang posisi penuh: {jumlah(s['pegang'])} {c}"]
    else:
        b += [f"Whale masih memegang {jumlah(s['pegang'])} dari {jumlah(s['puncak'])} {c}"]
    if s["label"] != "HEDGE":
        b += [f"Score: {awal['score']} → **{s['score']}/100, {s['kls']}**"]
    if s["kurang"]:
        b += [f"EV: **DATA KURANG** (di bawah {P.TRADE_MIN_EV} trade)"]
    else:
        kiri = "" if awal.get("kurang") else f"{idn(awal['sisa'], 2, True)}% → "
        b += [f"EV sisa untukmu: {kiri}**{idn(s['sisa'], 2, True)}%**"]
        if s["gaya"] == "SWING PANJANG":
            b += ["EV ini hanya berlaku kalau ditahan lama"]
    return "\n".join(b)


NAMA_TINGKAT = {25: "MULAI MENGURANGI", 50: "KELUAR SEPARUH", 75: "HAMPIR KELUAR"}


def alasan(side, entry, px):
    """AMBIL UNTUNG atau CUT LOSS, dilihat dari entry-nya."""
    searah = (px / entry - 1) * (1 if side == "LONG" else -1)
    return "AMBIL UNTUNG" if searah >= 0 else "CUT LOSS"


def _gerak_keluar(side, entry, px):
    return f"{idn((px / entry - 1) * 100, 1, True)}% dari entry → **{alasan(side, entry, px)}**"


def berkurang(tingkat, side, coin, sisa, puncak, px, entry):
    return (f"🔻 **WHALE {NAMA_TINGKAT[tingkat]}: {side} {coin}**\n"
            f"Sisa {jumlah(sisa)} dari {jumlah(puncak)} {coin} (berkurang {bulat((1 - sisa / puncak) * 100)}%)\n"
            f"Harga {harga(px)}, {_gerak_keluar(side, entry, px)}")


def _hasil(pnl, nilai, umur):
    b = []
    if pnl is not None and nilai:
        b += [f"Hasil whale: {uang(pnl, True)} ({idn(pnl / nilai * 100, 1, True)}% dari nilai posisi)"]
    if umur is not None:
        b += [f"Ditahan: {lama(umur)}"]
    return b


def keluar(side, coin, puncak, px, entry, pnl, nilai, umur):
    b = [f"🔻 **WHALE SUDAH KELUAR: {side} {coin}**",
         f"Posisi {jumlah(puncak)} {coin} sudah ditutup semua",
         f"Harga terakhir {harga(px)}, {_gerak_keluar(side, entry, px)}"]
    h = _hasil(pnl, nilai, umur)
    return "\n".join(b + ([""] + h if h else []))


def balik(side, coin, nilai_jt, px, entry, pnl, nilai, umur, baru_jt, baru_entry, ada_sinyal):
    lain = "SHORT" if side == "LONG" else "LONG"
    b = [f"🔄 **WHALE BALIK ARAH: {side} → {lain} {coin}**",
         f"{side} {juta(nilai_jt)} ditutup di {harga(px)}, {_gerak_keluar(side, entry, px)}"]
    b += _hasil(pnl, nilai, umur)
    b += ["", f"Sekarang {lain} {juta(baru_jt)}, entry {harga(baru_entry)}"]
    if ada_sinyal:
        b += [f"Sinyal lengkap untuk {lain}-nya dikirim terpisah dengan gambar."]
    return "\n".join(b)


def averaging(s, k, skor_lama, kini_koin):
    """s = hitungan terbaru; k = kejadian averaging down {q, px, buruk, n0, e0}"""
    ke = s["ad"]
    sisi = "bawah" if s["side"] == "LONG" else "atas"
    b = [f"⚠️ **{nama_ad(ke)}: {s['side']} {s['coin']}**",
         f"Whale menambah {jumlah(k['q'])} {s['coin']} di {harga(k['px'])}, saat harga {idn(k['buruk'])}% di {sisi} entry rata-ratanya",
         f"Posisi: {jumlah(k['n0'])} → {jumlah(kini_koin)} {s['coin']}",
         f"Entry rata-rata: {harga(k['e0'])} → {harga(s['entry'])}", "",
         f"**Jarak dari entry awal:** {gerak(s, '').replace(' dari ', '').replace(' dengan ', '')} → **{s['kat']}**"]
    if s["label"] != "HEDGE":
        b += [f"Score: {skor_lama} → **{s['score']}/100, {s['kls']}**"]
    b += [""]
    if ke >= 2:
        if s["label"] != "HEDGE":
            b += [f"Skor maksimal {P.AD_SKOR_MAKS_2X} selama label ini masih ada."]
    else:
        if s["label"] != "HEDGE":
            b += ["Poin menambah posisi dan poin jarak jadi 0."]
        if s["n"]:
            b += [f"Kebiasaannya: averaging down di {s['adn']} dari {s['n']} trade sebelumnya."]
    if s["rugi_besar"]:
        b += [f"Rugi mengambang {bulat(s['rugi'] * 100)}% saldo" + ("" if s["label"] == "HEDGE" else ", jadi confidence dikurangi 20") + "."]
    return "\n".join(b).rstrip()


# ------------------------------------------------------------------ 4. sekali saja, saat bot pertama kali aktif
def aktif(wallet, posisi):
    return (f"✅ **{P.NAMA} aktif**\n"
            f"{idn(wallet, 0)} wallet dipantau tiap {P_MENIT_CEK} menit\n"
            f"{idn(posisi, 0)} posisi di atas $10 juta yang sudah ada dicatat sebagai titik awal\n\n"
            f"Mulai sekarang notif hanya dikirim untuk pergerakan baru.")


# ------------------------------------------------------------------ ubah penanda menjadi HTML Telegram
def html(t):
    t = _html.escape(t, quote=False)
    t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
    return re.sub(r"\[\[(.+?)\|(.+?)\]\]", r'<a href="\2">\1</a>', t)


def polos(t):
    """Teks yang terlihat oleh pembaca (dipakai untuk menghitung batas 1.024 huruf)."""
    return re.sub(r"\[\[(.+?)\|(.+?)\]\]", r"\1", t.replace("**", ""))
