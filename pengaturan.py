"""Pengaturan Whale Tracker.

Semua angka di bagian "SUDAH DISEPAKATI" mengikuti spesifikasi yang di-ACC pada 30 Desember 2026.
Jangan diubah kecuali memang ingin mengganti aturannya.
"""

NAMA = "Whale Tracker"
SEMBOYAN = "Position of the Smart Money"

# ---------------------------------------------------------------- SUDAH DISEPAKATI
# Kapan notif dikirim
SALDO_MIN = 2_000_000           # saldo wallet minimal (perp + spot), dolar
POSISI_MIN = 10_000_000         # nilai posisi minimal, sudah termasuk leverage
SUPER_PEMILIK_MIN = 3           # notif SUPER: minimal 3 pemilik berbeda
SUPER_POSISI_MIN = 3_000_000    # ... masing-masing minimal $3 juta
SUPER_JAM = 6                   # ... masuk ke koin dan arah yang sama dalam 6 jam

# Label posisi
HEDGE_MIN = 0.50                # spot koin yang sama >= 50% nilai short
SEIMBANG_MAKS = 0.20            # selisih long dan short < 20%
MM_POSISI_MIN = 10              # 10 posisi atau lebih = MARKET MAKER, di bawahnya = PAIR TRADE

# Nilai wallet
NILAI_A_MAKS = 3                # A: posisi maksimal 3x saldo (dan untung 30 hari + total)
NILAI_C_MIN = 5                 # C: posisi 5x saldo ke atas (atau rugi di keduanya)

# Jarak harga dari entry whale (persen, searah posisi whale)
JARAK_HATI = 1
JARAK_TELAT = 2
JARAK_RUGI = -2
KEMBALI_PERSEN = 0.5            # "harga kembali ke entry whale" = dalam +-0,5%

# Statistik dan skor
RIWAYAT_HARI = 90               # hanya trade 90 hari terakhir
TRADE_MIN_EV = 10               # di bawah 10 trade: DATA KURANG, EV tidak diberi poin
TRADE_MIN_KUAT = 30             # di bawah 30 trade: skor dibatasi
SKOR_MAKS_TRADE_SEDIKIT = 74
TRADE_PENUH = 50                # confidence penuh di 50 trade
EV_PENUH = 2.0                  # poin EV penuh di +2% per trade
UKURAN_PENUH = 2.0              # conviction ukuran penuh di 2x rata-rata
RUGI_MENGAMBANG_MAKS = 0.10     # rugi mengambang > 10% saldo: confidence -20
BOBOT = {"ev": 35, "confidence": 25, "conviction": 20, "searah": 10, "jarak": 10}
SKOR_KUAT = 75
SKOR_CUKUP = 60

# Whale mulai keluar: berkurang dari ukuran terbesarnya
TINGKAT_KELUAR = (25, 50, 75)

# Averaging down
AD_TAMBAH_MIN = 0.10            # jumlah koin bertambah minimal 10%
AD_HARGA_MIN = 1.0              # saat harga sudah 1% lebih buruk dari entry rata-ratanya
AD_SKOR_MAKS_2X = 59            # dua kali atau lebih: skor maksimal 59 (LEMAH)

# Gaya menahan posisi (jam)
SCALP_JAM = 4
SWING_PENDEK_JAM = 72

# ---------------------------------------------------------------- ATURAN KECIL (diisi supaya bot bisa jalan)
AD_JEDA_MENIT = 60              # menambah lagi dalam 60 menit masih dihitung satu kali averaging down
AD_AWAL_MIN = 0.05              # posisi "pancingan" di bawah 5% dari ukuran sekarang tidak dihitung averaging down
NAMBAH_MENIT = 60               # "masih menambah posisi" = ada penambahan dalam 60 menit terakhir
WALLET_BARU_MENIT = 60          # wallet yang baru ketemu: posisinya dikirim kalau dibuka <= 60 menit lalu
BOT_MATI_JAM = 6                # setelah bot mati lama, posisi yang dibuka > 6 jam lalu hanya dicatat
DASAR_LEPAS = 0.90              # posisi lama dianggap "baru melewati" lagi setelah turun ke bawah $9 juta
POSISI_DEBU = 1_000             # posisi di bawah $1.000 tidak dihitung sebagai posisi
TOKEN_VOLUME_MIN = 100_000      # token spot yang hampir tidak diperdagangkan tidak dihitung ke saldo

# ---------------------------------------------------------------- TEKNIS
ZONA_JAM = 7                    # WIB
AV_PANTAU = 1_500_000           # wallet mulai dipantau sejak $1,5 juta, supaya siap saat menembus $2 juta
CATAT_POSISI_MIN = 1_000_000    # posisi di bawah ini tidak disimpan di catatan
MAKS_WALLET = 1500              # batas wallet per putaran
MAKS_TIDUR = 200                # wallet yang seminggu tidak trading dan tidak punya posisi: digilir sekian per putaran
MASA_AWAL_JAM = 2               # selama 2 jam pertama, posisi di wallet yang baru terbaca dianggap sudah ada dari dulu
COBA_MAKS = 2                   # setelah 2 putaran gagal karena data tidak lengkap, notif tetap dikirim dengan data yang ada
JATAH_API = 1100                # bobot per 60 detik (batas resmi Hyperliquid 1.200)
BATAS_LATAR = 195               # detik: pekerjaan latar berhenti setelah ini
BATAS_KERAS = 250               # detik: tidak ada pekerjaan baru setelah ini
BATAS_PUTUS = 285               # detik: putaran dihentikan paksa supaya tidak menabrak putaran berikutnya
ARUS_MIN = 250_000              # total transaksi satu wallet yang dianggap "transaksi besar"
ARUS_MAKS_CEK = 60              # wallet dari arus transaksi yang dicek per putaran
DENGAR_MIN = 90                 # detik: minimal lama mendengarkan arus transaksi tiap putaran
HLP = "0xdfc24b077bc1425ad1dea75bcb6f8158e10df303"   # vault market maker milik Hyperliquid
