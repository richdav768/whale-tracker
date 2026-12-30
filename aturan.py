"""Aturan Whale Tracker: label, nilai wallet, jarak, conviction, confidence, dan skor.

Semua fungsi di sini murni hitungan (tidak membaca internet), supaya mudah diuji.
Nilai uang memakai satuan JUTA dolar.
"""
import math

import pengaturan as P


def bulat(x):
    return int(math.floor(x + 0.5))


# ------------------------------------------------------------------ label posisi
def label_posisi(koin, posisi, spot):
    """posisi = {koin: nilai bertanda (dolar, + long, - short)}, spot = {koin perp: nilai spot (dolar)}"""
    besar = {k: v for k, v in posisi.items() if abs(v) >= P.POSISI_DEBU}
    nilai = posisi[koin]
    if nilai < 0 and spot.get(koin, 0) >= P.HEDGE_MIN * abs(nilai):
        return "HEDGE"
    panjang = sum(v for v in besar.values() if v > 0)
    pendek = -sum(v for v in besar.values() if v < 0)
    selisih = abs(panjang - pendek) / (panjang + pendek) if panjang + pendek else 1
    if selisih < P.SEIMBANG_MAKS:
        return "MARKET MAKER" if len(besar) >= P.MM_POSISI_MIN else "PAIR TRADE"
    return "ARAH JELAS"


# ------------------------------------------------------------------ jarak dari entry whale
def jarak(side, entry, kini):
    """(persen apa adanya, persen searah whale, kategori, poin jarak)"""
    mentah = round((kini / entry - 1) * 100, 6)
    searah = mentah if side == "LONG" else -mentah
    if searah > P.JARAK_TELAT:
        k = ("SUDAH TELAT, JANGAN KEJAR", 0)
    elif searah >= P.JARAK_HATI:
        k = ("HATI-HATI", 5)
    elif searah >= 0:
        k = ("MASIH DEKAT", 10)
    elif searah >= P.JARAK_RUGI:
        k = ("LEBIH MURAH DARI WHALE" if side == "LONG" else "LEBIH MAHAL DARI WHALE", 10)
    else:
        k = ("WHALE SEDANG RUGI", 0)
    return mentah, searah, k[0], k[1]


def nilai_wallet(p30, ptot, rasio):
    if rasio >= P.NILAI_C_MIN or (p30 < 0 and ptot < 0):
        return "C"
    if p30 > 0 and ptot > 0 and rasio <= P.NILAI_A_MAKS:
        return "A"
    return "B"


def gaya_hold(jam):
    if jam is None:
        return None
    return "SCALP" if jam < P.SCALP_JAM else "SWING PENDEK" if jam <= P.SWING_PENDEK_JAM else "SWING PANJANG"


def kelas(skor):
    return "KUAT" if skor >= P.SKOR_KUAT else "CUKUP" if skor >= P.SKOR_CUKUP else "LEMAH"


# ------------------------------------------------------------------ hitungan lengkap satu posisi
def hitung(s):
    """Melengkapi s dengan semua angka turunan. Kunci yang dibutuhkan:

    side, coin, size, entry, now, saldo, total              posisi (juta dolar) dan harga
    n, w, avgw, avgl, avg, holdj, adn                       statistik trade 90 hari
    p7, p30, ptot                                           untung/rugi 7 hari, 30 hari, total (juta)
    label, searah                                           label dan jumlah whale lain searah
    ad, e0                                                  averaging down yang masih aktif + entry awalnya
    nambah, rugi                                            masih menambah? rugi mengambang (bagian dari saldo)
    """
    n, w = s["n"], s["w"]
    ad = s.get("ad", 0)
    s["wr"] = w / n * 100 if n else 0
    s["ev"] = w / n * s["avgw"] - (1 - w / n) * s["avgl"] if n else 0
    s["kurang"] = n < P.TRADE_MIN_EV
    s["acuan"] = s["e0"] if ad and s.get("e0") else s["entry"]
    s["raw"], s["m"], s["kat"], poin_jarak = jarak(s["side"], s["acuan"], s["now"])
    s["sisa"] = s["ev"] - max(s["m"], 0)
    s["rugi_besar"] = s.get("rugi", 0) > P.RUGI_MENGAMBANG_MAKS

    conf = min(n, P.TRADE_PENUH) * 50 / P.TRADE_PENUH
    conf += 10 * sum(x > 0 for x in (s["p7"], s["p30"], s["ptot"]))
    conf += {"ARAH JELAS": 20, "PAIR TRADE": 10}.get(s["label"], 0)
    conf -= 20 if s["rugi_besar"] else 0
    s["conf"] = bulat(max(0, conf))

    conv = min(40, 40 / P.UKURAN_PENUH * s["size"] / s["avg"]) if s["avg"] else 0
    conv += 30 * min(1, s["size"] / s["total"]) if s["total"] else 0
    conv += 30 if s.get("nambah", True) and not ad else 0
    s["conv"] = bulat(conv)

    skor = 0 if s["kurang"] else max(0, min(1, s["ev"] / P.EV_PENUH)) * P.BOBOT["ev"]
    skor += s["conf"] / 100 * P.BOBOT["confidence"]
    skor += conv / 100 * P.BOBOT["conviction"]
    skor += min(P.BOBOT["searah"], 5 * s["searah"])
    skor += 0 if ad else poin_jarak
    if n < P.TRADE_MIN_KUAT:
        skor = min(skor, P.SKOR_MAKS_TRADE_SEDIKIT)
    if ad >= 2:
        skor = min(skor, P.AD_SKOR_MAKS_2X)
    s["score"] = bulat(skor)
    s["kls"] = kelas(s["score"])

    s["r"] = s["size"] / s["saldo"] if s["saldo"] else 99
    s["grade"] = nilai_wallet(s["p30"], s["ptot"], s["r"])
    s["gaya"] = gaya_hold(s["holdj"])
    return s


def tingkat_keluar(kini, puncak):
    """Tingkat terdalam yang sudah tercapai: 0, 25, 50, atau 75."""
    turun = (1 - kini / puncak) * 100 if puncak else 0
    return max([t for t in P.TINGKAT_KELUAR if turun >= t - 1e-6], default=0)


# ------------------------------------------------------------------ apakah pesan berbunyi
def bersuara(jenis, s=None):
    """KUAT, SUPER, dan whale keluar berbunyi. Sisanya tetap terkirim tanpa suara."""
    if jenis in ("super", "keluar", "balik"):
        return True
    if jenis in ("sinyal", "kembali"):
        return s["label"] != "HEDGE" and s["kls"] == "KUAT"
    return False
