"""Gambar sinyal, sama dengan contoh yang sudah di-ACC. Digambar dengan HTML lalu difoto oleh Chrome."""
import base64
import functools
import io
import os
import re
import shutil
import subprocess
import tempfile

from PIL import Image, ImageFont

import pengaturan as P
import pesan as T
import waktu
from aturan import bulat, jarak

SINI = os.path.dirname(os.path.abspath(__file__))
HIJAU, KUNING, MERAH, BIRU = "#0aac23", "#fbb315", "#dc3c3d", "#3987e5"
LEBAR, TINGGI, KANAN = 984, 456, 806      # area chart; KANAN = batas area candle, sisanya label harga
SKALA = 1.5                               # 1080 px x 1,5 supaya tulisan tetap tajam di Telegram
MAKS_TINGGI = 2600


# ------------------------------------------------------------------ font dan ukuran tulisan
BERAT = {400: "Regular", 600: "SemiBold", 700: "Bold", 800: "ExtraBold"}


@functools.lru_cache(None)
def _font_css():
    b = []
    for w, nama in BERAT.items():
        with open(os.path.join(SINI, "font", f"Inter-{nama}.otf"), "rb") as f:
            d = base64.b64encode(f.read()).decode()
        b.append(f"@font-face{{font-family:InterBot;font-weight:{w};src:url(data:font/otf;base64,{d}) format('opentype')}}")
    return "".join(b)


@functools.lru_cache(512)
def ukur(teks, px, berat=400):
    return ImageFont.truetype(os.path.join(SINI, "font", f"Inter-{BERAT[berat]}.otf"), px).getlength(teks)


def muat(teks, px, berat, maks):
    """Ukuran huruf terbesar (maksimal px) supaya teks muat di lebar maks."""
    w = ukur(teks, px, berat)
    return px if w <= maks else max(28, int(px * maks / w))


CSS = """*{box-sizing:border-box;margin:0}html{background:#ff00ff}body{width:1080px;background:#191919;color:#efefef;font-family:InterBot,Inter,sans-serif;padding:44px 48px 40px}
.top{display:flex;justify-content:space-between;align-items:center;font-size:28px;color:#9c9c9c}.top b{color:#efefef;font-weight:700}.tag{color:#0b0b0b;background:#fbb315;font-weight:700;padding:5px 14px;border-radius:6px;font-size:26px}
.hero{display:flex;justify-content:space-between;align-items:flex-end;margin-top:26px}.dir{font-size:84px;font-weight:800;line-height:.95;letter-spacing:-.02em;display:flex;align-items:center;gap:18px;white-space:nowrap}
.arr{border-left:27px solid transparent;border-right:27px solid transparent;border-bottom:46px solid #0aac23}.arr.s{border-bottom:0;border-top:46px solid #dc3c3d}
.size{font-size:40px;margin-top:16px;font-weight:600;white-space:nowrap}.size span{color:#9c9c9c;font-weight:400}
.score{text-align:right;white-space:nowrap}.score b{font-size:112px;font-weight:800;line-height:.85;letter-spacing:-.03em}.score b.t{font-size:72px;letter-spacing:-.01em}.score i{font-style:normal;font-size:38px;color:#9c9c9c}.score div{margin-top:18px;font-size:32px;font-weight:700}
.dot{display:inline-block;width:20px;height:20px;border-radius:5px;margin-right:12px}
.pita{margin:30px -48px 0;padding:24px 48px;background:#2b2b2b;font-size:31px;line-height:1.4}.pita+.pita{margin-top:0}.pita.r{background:#dc3c3d;color:#fff}.pita.y{background:#fbb315;color:#0b0b0b}
.head{margin:32px 0 18px;font-size:38px;font-weight:700;line-height:1.2}.head small{display:block;font-size:26px;font-weight:400;color:#9c9c9c;margin-top:6px}
svg{display:block}svg text{font-variant-numeric:tabular-nums}.ax{font-size:27px;fill:#9c9c9c}.pe{font-size:31px;font-weight:700;fill:#efefef}.ps{font-size:25px;fill:#9c9c9c}.pn{font-size:31px;font-weight:800}
.zl{font-size:24px;font-weight:600;fill:#b9b9b9}.zr{font-size:23px;fill:#9c9c9c}.zl.on{fill:#fff;font-weight:800;font-size:27px}.zr.on{fill:#efefef}
.grade{display:flex;gap:28px;align-items:center;margin-top:28px;padding-bottom:28px;border-bottom:2px solid #303030}.g{font-size:92px;font-weight:800;line-height:.8}.grade p{font-size:31px;line-height:1.38}.grade small{font-size:27px;color:#9c9c9c;display:block;margin-bottom:2px}
.stats{display:grid;grid-template-columns:repeat(3,1fr);gap:30px 32px;margin-top:28px}.k{font-size:27px;color:#9c9c9c}.v{font-size:48px;font-weight:700;margin-top:4px;letter-spacing:-.01em;line-height:1.1;white-space:nowrap}.n{font-size:26px;color:#9c9c9c;margin-top:6px;white-space:nowrap}
.bar{height:10px;border-radius:5px;background:#383838;margin-top:16px}.bar i{display:block;height:10px;border-radius:5px;background:#efefef}
.w{display:grid;grid-template-columns:70px 1fr 1fr 1fr;gap:0 28px;align-items:center;padding:24px 0;border-bottom:2px solid #303030}.w .g{font-size:62px}.w .v{font-size:40px;margin:0}.w .n{margin-top:4px}
.foot{margin-top:32px;padding-top:24px;border-top:2px solid #303030;display:flex;justify-content:space-between;font-size:27px;color:#9c9c9c}.foot b{color:#efefef;font-weight:600}"""


# ------------------------------------------------------------------ chart
def _zona(side):
    z = [(2, 999, MERAH, "SUDAH TELAT, JANGAN KEJAR", "di atas +2%"),
         (1, 2, KUNING, "HATI-HATI", "+1% s/d +2%"),
         (0, 1, HIJAU, "MASIH DEKAT", "0% s/d +1%"),
         (-2, 0, BIRU, "LEBIH MURAH DARI WHALE", "0% s/d -2%"),
         (-999, -2, MERAH, "WHALE SEDANG RUGI", "di bawah -2%")]
    if side == "LONG":
        return z
    ket = {"di atas +2%": "di bawah -2%", "di bawah -2%": "di atas +2%", "+1% s/d +2%": "-1% s/d -2%",
           "0% s/d +1%": "0% s/d -1%", "0% s/d -2%": "0% s/d +2%"}
    return [(-b, -a, c, l.replace("MURAH", "MAHAL"), ket[t]) for a, b, c, l, t in z]


def chart(side, acuan, kini, candle, teks_acuan="entry whale"):
    """acuan = garis entry; candle = [(open, high, low, close), ...] dari lama ke baru"""
    pc = lambda p: (p / acuan - 1) * 100
    kat = jarak(side, acuan, kini)[2]
    zona = _zona(side)
    n_pc = pc(kini)

    # rentang harga: minimal 3% ke atas dan ke bawah seperti contoh, melebar kalau harganya lebih jauh
    puncak = max([pc(c[1]) for c in candle] + [n_pc])
    dasar = min([pc(c[2]) for c in candle] + [n_pc])
    atas = max(3, min(puncak, 12) * 1.08, n_pc * 1.08)
    bawah = min(-3, max(dasar, -12) * 1.08, n_pc * 1.08)
    y = lambda x: (atas - x) / (atas - bawah) * TINGGI

    o = []
    for a, b, c, l, _ in zona:
        t, d = y(min(b, atas)), y(max(a, bawah))
        if d > t:
            o.append(f'<rect x="0" y="{t:.1f}" width="{KANAN}" height="{d - t:.1f}" fill="{c}" opacity="{.28 if l == kat else .09}"/>')
    for a in {z[0] for z in zona} | {z[1] for z in zona}:
        if a != 0 and bawah < a < atas:
            o.append(f'<line x1="0" x2="{KANAN}" y1="{y(a):.1f}" y2="{y(a):.1f}" stroke="#191919" stroke-width="2"/>')

    # label harga di kanan: harga sekarang, entry, lalu angka bulat yang tidak bertabrakan
    yn, ye = y(n_pc), y(0)
    yn_l = min(max(yn, 24), TINGGI - 24)
    lab = ye + 4
    lab = max(lab, yn_l + 60) if yn_l <= ye else min(lab, yn_l - 68)
    if lab > TINGGI - 32:                       # entry di dasar chart
        lab = TINGGI - 32
        yn_l = min(yn_l, lab - 60)
    if lab < 24:                                # entry di puncak chart
        lab = 24
        yn_l = max(yn_l, lab + 68)
    langkah = next(s for s in (1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 5000) if (atas - bawah) / s <= 9)
    terpakai = []
    for i in range(int(bawah // langkah), int(atas // langkah) + 1):
        x = i * langkah
        yy = y(x)
        if x == 0 or not 14 < yy < TINGGI - 14 or (langkah == 1 and abs(x) >= 3):
            continue
        if abs(yy - yn_l) < 46 or lab - 48 < yy < lab + 58 or any(abs(yy - t) < 44 for t in terpakai):
            continue
        terpakai.append(yy)
        o.append(f'<text x="{KANAN + 16}" y="{yy + 9:.1f}" class="ax">{T.harga(acuan * (1 + x / 100))}</text>')

    # tulisan zona di kiri
    tulis, isi = [], []
    for a, b, c, l, t in zona:
        ta, tb = y(min(b, atas)), y(max(a, bawah))
        h, mid = tb - ta, (ta + tb) / 2
        if h <= 0:
            continue
        nyala = l == kat
        k = " on" if nyala else ""
        px, berat = (27, 800) if nyala else (24, 600)
        if h >= 68:
            isi.append((ta, tb, ukur(l, px, berat) + 18, nyala,
                        f'<text x="18" y="{mid - 5:.1f}" class="zl{k}">{l}</text><text x="18" y="{mid + 25:.1f}" class="zr{k}">{t}</text>'))
        elif h >= 32:
            w = ukur(l, px, berat)
            isi.append((ta, tb, w + 32 + ukur(t, 23) + 18, nyala,
                        f'<text x="18" y="{mid + 9:.1f}" class="zl{k}">{l}</text><text x="{18 + w + 14:.0f}" y="{mid + 9:.1f}" class="zr{k}">{t}</text>'))
        elif nyala:                             # zona aktif terlalu tipis: beri latar supaya tetap terbaca
            w = ukur(l, px, berat)
            m = min(max(mid, 20), TINGGI - 20)
            tinta = "#0b0b0b" if c == KUNING else "#fff"
            isi.append((m - 20, m + 20, w + 36, True,
                        f'<rect x="8" y="{m - 20:.1f}" width="{w + 22:.0f}" height="40" rx="6" fill="{c}"/>'
                        f'<text x="18" y="{m + 9:.1f}" class="zl on" style="fill:{tinta}">{l}</text>'))
    aktif = [q for q in isi if q[3]]
    for q in isi:
        if q[3] or not any(q[0] < g[1] - 1 and g[0] + 1 < q[1] for g in aktif):
            tulis.append(q)

    # candle, mulai di kanan tulisan zona terlebar
    x0 = max([412] + [q[2] + 14 for q in tulis])
    x1 = KANAN - 22
    lebar = (x1 - x0) / max(1, len(candle) - 1)
    badan = min(6, max(3, lebar - 2))
    o.append(f'<clipPath id="k"><rect x="0" y="0" width="{KANAN}" height="{TINGGI}"/></clipPath><g clip-path="url(#k)">')
    for i, (a, h, l, c) in enumerate(candle):
        x = x0 + i * lebar if len(candle) > 1 else x1
        w = "#efefef" if c >= a else "#7d7d7d"
        t, d = y(pc(max(a, c))), y(pc(min(a, c)))
        o.append(f'<path d="M{x:.1f} {y(pc(h)):.1f}V{y(pc(l)):.1f}" stroke="{w}" stroke-width="2"/>'
                 f'<rect x="{x - badan / 2:.1f}" y="{t:.1f}" width="{badan:.1f}" height="{max(d - t, 2):.1f}" rx="1" fill="{w}"/>')
    o.append("</g>")
    o += [q[4] for q in tulis]

    warna = next(z[2] for z in zona if z[3] == kat)
    tinta = "#0b0b0b" if warna == KUNING else "#fff"
    teks_n, teks_e = T.harga(kini), T.harga(acuan)
    lw = max(172, ukur(teks_n, 31, 800) + 26)
    o.append(f'<line x1="0" x2="{KANAN}" y1="{ye:.1f}" y2="{ye:.1f}" stroke="#efefef" stroke-width="3" stroke-dasharray="10 7"/>')
    o.append(f'<text x="{KANAN + 16}" y="{lab:.1f}" class="pe">{teks_e}</text><text x="{KANAN + 16}" y="{lab + 30:.1f}" class="ps">{teks_acuan}</text>')
    o.append(f'<circle cx="{x1:.1f}" cy="{yn:.1f}" r="8" fill="{warna}" stroke="#191919" stroke-width="3"/>'
             f'<rect x="{KANAN + 4}" y="{yn_l - 23:.1f}" width="{min(lw, LEBAR - KANAN - 4):.0f}" height="46" rx="8" fill="{warna}"/>'
             f'<text x="{KANAN + 16}" y="{yn_l + 11:.1f}" class="pn" fill="{tinta}">{teks_n}</text>')
    return f'<svg viewBox="0 0 {LEBAR} {TINGGI}" width="{LEBAR}" height="{TINGGI}">{"".join(o)}</svg>'


# ------------------------------------------------------------------ bagian kartu
def _atas(contoh):
    kanan = '<span class="tag">CONTOH, HARGA SIMULASI</span>' if contoh else f"<span>{P.SEMBOYAN}</span>"
    return f'<div class="top"><span><b>{P.NAMA}</b></span>{kanan}</div>'


def _sel(k, v, n="", batang=None):
    px = muat(v, 48, 700, 300)
    gaya = f' style="font-size:{px}px;line-height:{52.8 / px:.3f}"' if px != 48 else ""
    bawah = f'<div class="bar"><i style="width:{batang}%"></i></div>' if batang is not None else f'<div class="n">{n}</div>'
    return f'<div><div class="k">{k}</div><div class="v"{gaya}>{v}</div>{bawah}</div>'


def _judul_chart(d, dari):
    return f'<div class="head">{T.gerak(d, dari, besar=False)}<small>Candle 15 menit: putih naik, abu-abu turun</small></div>'


def _hero(side, coin, kiri_bawah, kanan, lebar_kanan):
    """Judul mengecil sendiri kalau nama koinnya panjang."""
    teks = f"{side} {coin}"
    px = muat(teks, 84, 800, LEBAR - lebar_kanan - 72 - 30)
    gaya = f' style="font-size:{px}px;line-height:{84 * .95 / px:.3f}"' if px != 84 else ""
    s = " s" if side == "SHORT" else ""
    return (f'<div class="hero"><div><div class="dir"{gaya}><span class="arr{s}"></span>{teks}</div><div class="size">{kiri_bawah}</div></div>'
            f'<div class="score">{kanan}</div></div>')


def kartu(s, candle, contoh=False):
    """HTML kartu sinyal pertama."""
    hedge, ad = s["label"] == "HEDGE", s.get("ad", 0)
    warna = {"KUAT": HIJAU, "CUKUP": KUNING, "LEMAH": MERAH}[s["kls"]]
    if hedge:
        kanan = f'<b class="t">HEDGE</b><div><span class="dot" style="background:{MERAH}"></span>TANPA SKOR</div>'
        lebar_kanan = 290
    else:
        kanan = f'<b>{s["score"]}</b><i>/100</i><div><span class="dot" style="background:{warna}"></span>{s["kls"]}</div>'
        lebar_kanan = 250
    pita = ""
    if s.get("pita"):
        pita += f'<div class="pita{" r" if hedge else ""}">{"<b>JANGAN DIIKUTI.</b> " if hedge else ""}{s["pita"]}</div>'
    if T.pita_ad(s):
        pita += f'<div class="pita y"><b>{T.nama_ad(ad)}:</b> {T.pita_ad(s)}.</div>'
    if s["grade"] == "C":
        kenapa = "posisi terlalu besar dibanding saldonya" if s["r"] >= P.NILAI_C_MIN else "rugi di 30 hari terakhir dan total"
        pita += f'<div class="pita y"><b>PERINGATAN:</b> nilai wallet C, {kenapa}.</div>'
    n, gaya = s["n"], s["gaya"]
    st = "".join([
        _sel("EV per trade", "–", "DATA KURANG") if s["kurang"]
        else _sel("EV per trade", T.idn(s["ev"], 2, True) + "%", f"sisa untukmu {T.idn(s['sisa'], 2, True)}%"),
        _sel("Win rate", f"{bulat(s['wr'])}%", f"{s['w']} dari {n} trade") if n else _sel("Win rate", "–", "belum ada trade"),
        _sel("Whale lain searah", str(s["searah"]), f"dalam {P.SUPER_JAM} jam"),
        _sel("Conviction", str(s["conv"]), batang=s["conv"]),
        _sel("Confidence", str(s["conf"]), batang=s["conf"]),
        _sel("Biasa ditahan", T.biasa(s["holdj"]), gaya) if s["holdj"] is not None else _sel("Biasa ditahan", "–", "belum ada data"),
        _sel("Average size", T.juta(s["avg"]), "per trade") if s["avg"] else _sel("Average size", "–", "belum ada data"),
        _sel("Total size", T.juta(s["total"]), "semua posisi terbuka"),
        _sel("Averaging down", f"{s['adn']} kali", f"dari {n} trade") if n else _sel("Averaging down", "–", "belum ada trade")])
    label = "" if hedge else f' <span>· {s["label"]}</span>'
    besar = lambda t: t[0].upper() + t[1:]
    dari = "entry awal whale" if ad else "entry whale"
    return (f'{_atas(contoh)}{_hero(s["side"], s["coin"], T.juta(s["size"]) + label, kanan, lebar_kanan)}{pita}{_judul_chart(s, dari)}'
            f'{chart(s["side"], s["acuan"], s["now"], candle, "entry awal" if ad else "entry whale")}'
            f'<div class="grade"><div class="g">{s["grade"]}</div><p><small>Nilai wallet</small>{besar(T.ket_untung(s))}.<br>{besar(T.ket_rasio(s))}.</p></div>'
            f'<div class="stats">{st}</div><div class="foot"><span>Wallet <b>{T.pendek(s["wallet"])}</b>{T.baris_wallet(s).split(T.pendek(s["wallet"]), 1)[1]}</span><span>{s["jam"]}</span></div>')


MAKS_BARIS = 5


def kartu_super(d, candle, contoh=False):
    n = len(d["w"])
    tot = sum(x["size"] for x in d["w"])
    baris = ""
    for x in d["w"][:MAKS_BARIS]:
        wr = (f'{bulat(x["w"] / x["n"] * 100)}%', f'win rate, {x["w"]} dari {x["n"]}') if x["n"] else ("–", "belum ada trade")
        baris += (f'<div class="w"><div class="g">{x["grade"]}</div><div><div class="v">{T.juta(x["size"])}</div><div class="n">{T.pendek(x["wallet"])}</div></div>'
                  f'<div><div class="v">{T.harga(x["entry"])}</div><div class="n">entry</div></div><div><div class="v">{wr[0]}</div><div class="n">{wr[1]}</div></div></div>')
    if n > MAKS_BARIS:
        baris += f'<div class="n" style="padding:22px 0 0 98px">dan {n - MAKS_BARIS} whale lain</div>'
    pita = f'<div class="pita y"><b>WHALE TERBELAH:</b> {T.terbelah(d)}.</div>' if T.terbelah(d) else ""
    kanan = f'<b class="t">SUPER</b><div><span class="dot" style="background:{HIJAU}"></span>{n} WHALE SEARAH</div>'
    kiri = f'{T.juta(tot)} <span>· gabungan {n} whale</span>'
    return (f'{_atas(contoh)}{_hero(d["side"], d["coin"], kiri, kanan, 310)}{pita}{_judul_chart(d, "entry rata-rata")}'
            f'{chart(d["side"], d["entry"], d["now"], candle, "rata-rata")}<div style="margin-top:16px">{baris}</div>'
            f'<div class="foot" style="border:0;margin-top:0"><span>Masuk dalam <b>{T.rentang(d["rentang"])}</b></span><span>{d["jam"]}</span></div>')


# ------------------------------------------------------------------ foto dengan Chrome
def _chrome():
    for n in (os.environ.get("CHROME"), "google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome"):
        if n and shutil.which(n):
            return shutil.which(n)
    raise RuntimeError("Google Chrome tidak ditemukan")


def potret(isi):
    """HTML -> PNG. Latar html berwarna ungu, jadi batas bawah kartu bisa dipotong dengan pas."""
    dok = f"<!doctype html><html lang=id><meta charset=utf-8><style>{_font_css()}{CSS}</style><body>{isi}</body></html>"
    with tempfile.TemporaryDirectory() as d:
        sumber, hasil = os.path.join(d, "k.html"), os.path.join(d, "k.png")
        with open(sumber, "w", encoding="utf-8") as f:
            f.write(dok)
        perintah = [_chrome(), "--headless=new", "--no-sandbox", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
                    "--disable-extensions", "--disable-background-networking", "--disable-component-update", "--disable-sync",
                    "--disable-dev-shm-usage", f"--user-data-dir={d}/p", f"--force-device-scale-factor={SKALA}",
                    f"--window-size=1080,{MAKS_TINGGI}", "--virtual-time-budget=2000", f"--screenshot={hasil}", f"file://{sumber}"]
        r = subprocess.run(perintah, capture_output=True, timeout=60)
        if not os.path.exists(hasil):
            raise RuntimeError(f"Chrome gagal memotret: {r.stderr.decode(errors='ignore')[-300:]}")
        im = Image.open(hasil).convert("RGB")
    lebar = round(1080 * SKALA)
    kolom = im.crop((4, 0, 5, im.height)).tobytes()
    bawah = next((i for i in range(im.height) if kolom[i * 3] > 200 and kolom[i * 3 + 1] < 60 and kolom[i * 3 + 2] > 200), im.height)
    if bawah < 400:
        raise RuntimeError("Gambar kosong")
    keluar = io.BytesIO()
    im.crop((0, 0, min(lebar, im.width), bawah)).save(keluar, "PNG", optimize=True)
    return keluar.getvalue()


def buat(tipe, data, candle, contoh=False):
    return potret((kartu if tipe == "sinyal" else kartu_super)(data, candle, contoh))


def dari_candle(mentah):
    """Data candle Hyperliquid -> [(open, high, low, close)]"""
    return [(float(c["o"]), float(c["h"]), float(c["l"]), float(c["c"])) for c in mentah]


def jam(ts):
    return waktu.cap(ts)


def hapus_tag(t):
    return re.sub(r"<[^>]+>", " ", t)
