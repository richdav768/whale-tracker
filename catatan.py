"""Catatan bot di antara dua putaran.

data/state.json      yang wajib diingat: posisi terakhir, sinyal yang dipantau, whale yang baru masuk
data/hasil.csv       hasil tiap sinyal setelah 4 jam, 24 jam, dan saat whale menutup posisi
simpanan/*.json.gz   riwayat trade semua wallet dan daftar wallet; besar, tapi bisa diambil ulang kalau hilang
"""
import csv
import gzip
import json
import os

DATA = os.environ.get("WT_DATA", "data")
SIMPANAN = os.environ.get("WT_SIMPANAN", "simpanan")

KOLOM = ["id", "waktu", "jenis", "koin", "arah", "label", "nilai_wallet", "skor", "kelas", "ev_persen", "winrate_persen", "jumlah_trade",
         "conviction", "confidence", "whale_searah", "kategori_jarak", "gaya", "posisi_juta", "harga_sinyal", "entry_whale", "wallet",
         "harga_4j", "hasil_4j_persen", "terburuk_4j_persen", "harga_24j", "hasil_24j_persen", "terburuk_24j_persen",
         "waktu_tutup", "harga_tutup", "hasil_tutup_persen", "terburuk_tutup_persen", "dinilai_saat", "hasil_penilaian_persen"]


def kosong():
    return {"versi": 1, "mulai": 0, "cek": 0, "aktif": False,
            "akun": {},         # alamat -> {t kapan dicek, s sidik posisi, p posisi besar, m induk, mt kapan dikenali, md mode, mdt, src}
            "sub": {},          # induk -> [alamat sub-akun]
            "dasar": {},        # posisi besar yang sudah ada sebelum bot melihatnya: "wallet|koin|arah" -> waktu
            "tolak": {},        # posisi yang tidak memenuhi syarat saldo: -> waktu, dicek lagi nanti
            "coba": {},         # pekerjaan yang datanya gagal dibaca: -> [berapa putaran berturut-turut, kapan terakhir]
            "masuk": [],        # whale yang baru masuk >= $3 juta (6 jam terakhir)
            "super": {},        # "koin|arah" -> waktu notif SUPER terakhir
            "sinyal": {},       # posisi yang sudah dikirim dan masih dipantau
            "relasi": {},       # wallet -> {t, a: [alamat yang pernah transfer langsung]}
            "vault_mm": {"t": 0, "a": []},
            "calon": {},        # wallet dari arus transaksi yang saldonya kurang -> waktu
            "nilai": [],        # sinyal yang menunggu dinilai hasilnya
            "tertunda": []}     # pesan yang gagal terkirim


def _tulis(jalur, isi):
    os.makedirs(os.path.dirname(jalur) or ".", exist_ok=True)
    with open(jalur + ".tmp", "wb") as f:
        f.write(isi)
    os.replace(jalur + ".tmp", jalur)


def baca():
    s = kosong()
    p = os.path.join(DATA, "state.json")
    if os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            s.update(json.load(f))
    return s


def simpan(s):
    _tulis(os.path.join(DATA, "state.json"), json.dumps(s, ensure_ascii=False, separators=(",", ":")).encode())


def baca_simpanan(nama, bila):
    p = os.path.join(SIMPANAN, nama + ".json.gz")
    try:
        with gzip.open(p, "rb") as f:
            return json.loads(f.read())
    except (OSError, ValueError, EOFError):
        return bila


def tulis_simpanan(nama, isi):
    _tulis(os.path.join(SIMPANAN, nama + ".json.gz"), gzip.compress(json.dumps(isi, separators=(",", ":")).encode(), 5))


# ------------------------------------------------------------------ hasil.csv
def baca_hasil():
    p = os.path.join(DATA, "hasil.csv")
    if not os.path.exists(p):
        return []
    with open(p, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def tulis_hasil(baris):
    import io
    b = io.StringIO()
    w = csv.DictWriter(b, KOLOM, extrasaction="ignore", restval="", lineterminator="\n")
    w.writeheader()
    w.writerows(baris)
    _tulis(os.path.join(DATA, "hasil.csv"), ("\ufeff" + b.getvalue()).encode("utf-8"))
