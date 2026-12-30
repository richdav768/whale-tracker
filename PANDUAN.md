# Whale Tracker: panduan pasang

Caranya sama seperti bot kamu yang lain. Bedanya: repository-nya **Public**, dan jadwalnya tiap **5 menit**.
Kerjakan berurutan. Setiap langkah ada tanda **Berhasil kalau** supaya kamu tahu boleh lanjut.

---

# Baca dulu: risiko memakai GitHub

Aturan GitHub menyebut server gratisnya hanya untuk membuat, menguji, dan merilis software. Bot yang jalan terus sebenarnya di luar aturan itu, termasuk bot-bot kamu yang sekarang. Whale Tracker lebih mencolok karena memakai server sekitar 4 menit dari setiap 5 menit.

GitHub berhak menghentikan putarannya, menonaktifkan repository, dan dalam kasus tertentu membekukan akun. Kalau akunnya dibekukan, bot kamu yang lain ikut berhenti.

Pilihan yang aman adalah server sewaan (VPS), sekitar $5 per bulan. Kodenya sama persis, hanya cara pasangnya yang berbeda. Kalau mau lewat situ, minta panduannya di chat sebelum mengerjakan Tahap 2.

---

# TAHAP 1. Bot Telegram baru

1. Di Telegram, buka **@BotFather**, kirim `/newbot`.
2. Nama: `Whale Tracker`. Username bebas asal berakhiran `bot`, misalnya `whaletracker_richdav_bot`.
3. Salin tokennya (bentuknya `8123456789:AAH...`).
4. Buka bot barumu, lalu tekan **Start**. Jangan dilewati, karena bot tidak bisa mengirim pesan ke orang yang belum menekan Start.

**Chat ID** sama dengan bot kamu yang lain, jadi tidak perlu dicari lagi.

---

# TAHAP 2. GitHub

### 2.1 Buat repository
Di github.com klik **+** di kanan atas → **New repository**. Nama: `whale-tracker`, pilih **Public**, lalu **Create repository**.

Public dipilih karena bot jalan 288 kali sehari, dan itu hanya gratis di repository public. Token kamu tetap aman karena disimpan di Secrets, bukan di file. Yang bisa dilihat orang lain adalah kode, aturan skor, dan catatan sinyalnya.

### 2.2 Unggah file
1. Ekstrak `whale-tracker.zip`, lalu buka foldernya sampai terlihat `bot.py`.
2. Di halaman repository, klik **uploading an existing file**.
3. Di folder tadi tekan **Ctrl+A**, lalu **seret** semuanya ke halaman GitHub. Semua isinya boleh diunggah, tidak ada yang perlu dikecualikan.
4. Tunggu sampai semua selesai, lalu klik **Commit changes**.

**Berhasil kalau:** di halaman repository terlihat folder `font`, folder `uji`, dan `bot.py`.

### 2.3 Buat file jadwal
1. Klik **Add file** → **Create new file**.
2. Di kotak nama, ketik persis: `.github/workflows/whale-tracker.yml`
3. Buka `ISI-FILE-GITHUB.txt` dengan Notepad, tekan **Ctrl+A** lalu **Ctrl+C**.
4. Tempel di kotak besar GitHub, lalu klik **Commit changes**.

### 2.4 Masukkan token
**Settings** (milik repository, bukan akun) → **Secrets and variables** → **Actions** → **New repository secret**. Buat dua:

| Name | Secret |
|---|---|
| `TELEGRAM_BOT_TOKEN` | token bot baru dari @BotFather |
| `TELEGRAM_CHAT_ID` | angka Chat ID kamu |

### 2.5 Tes tiga kali
Buka tab **Actions** → **Whale Tracker** → **Run workflow**. Jalankan satu per satu, tunggu centang hijau sebelum lanjut.

| Pilihan | Berhasil kalau |
|---|---|
| `cek` | Klik hasilnya → **bot** → **Jalankan bot**. Baris terakhirnya `Semua sumber wajib berfungsi. Bot siap dijalankan.` |
| `telegram-test` | Tiga pesan contoh masuk ke Telegram: satu berbunyi, satu tanpa suara, dan satu balasan |
| `sekali` | Setelah sekitar 4 menit, masuk pesan **Whale Tracker aktif** |

Kalau `cek` merah, kirim screenshot bagian yang ada tulisan `GAGAL`.

---

# TAHAP 3. cron-job.org

### 3.1 Buat kunci GitHub
Kunci bot lain tidak berlaku untuk repository ini, jadi buat yang baru.
1. Klik foto profil → **Settings** → **Developer settings** (paling bawah) → **Personal access tokens** → **Fine-grained tokens** → **Generate new token**.
2. **Token name:** `whale-tracker`. **Expiration:** pilih yang paling lama, dan catat tanggalnya.
3. **Repository access:** **Only select repositories** → pilih `whale-tracker`.
4. **Permissions** → **Add permissions** → centang **Actions** → ubah **Read-only** menjadi **Read and write**.
5. Klik **Generate token**, lalu salin kuncinya (`github_pat_...`). Kunci ini hanya muncul sekali.

### 3.2 Buat jadwal
Di cron-job.org klik **Create cronjob**.

**Tab Common**

| Kotak | Isi |
|---|---|
| Title | `Whale Tracker` |
| URL | `https://api.github.com/repos/richdav768/whale-tracker/actions/workflows/whale-tracker.yml/dispatches` |
| Execution schedule | pilih **Custom**, lalu isi crontab `1,6,11,16,21,26,31,36,41,46,51,56 * * * *` |

**Tab Advanced**

| Kotak | Isi |
|---|---|
| Header 1 | Key `Authorization` · Value `Bearer github_pat_...` (ada satu spasi setelah Bearer) |
| Header 2 | Key `Accept` · Value `application/vnd.github+json` |
| Request method | `POST` |
| Request body | `{"ref":"main"}` |

### 3.3 Tes
Klik **Test run**.

| Hasil | Artinya |
|---|---|
| **204** atau **200** | Berhasil. Klik **Create** untuk menyimpan |
| 401 | Kuncinya salah salin, atau kata `Bearer ` belum ada |
| 403 | Izin Actions belum **Read and write** |
| 404 | URL salah, atau kuncinya belum diberi akses ke `whale-tracker` |

**Berhasil kalau:** di tab **Actions** muncul putaran baru sendiri tiap 5 menit dan semuanya hijau.

---

# Setelah terpasang

**Telegram sepi itu bisa normal.** Posisi baru di atas $10 juta tidak dibuka setiap jam. Kalau ragu bot masih hidup, buka tab **Actions**: putaran terakhir harus kurang dari 10 menit lalu dan hijau.

**Jangan bisukan chat bot ini.** Suaranya sudah diatur: hanya sinyal KUAT, SUPER, dan whale keluar atau balik arah yang berbunyi.

**Setengah sampai satu hari pertama** bot masih mengumpulkan riwayat wallet-wallet aktif. Notif tetap jalan, karena wallet yang memicu notif dihitung duluan.

**Catatan hasil tiap sinyal** ada di repository `whale-tracker`: klik tulisan **main** di kiri atas → pilih **data** → buka `hasil.csv`. Isinya harga setelah 4 jam, 24 jam, dan saat whale menutup posisi, plus seberapa jauh harga sempat berlawanan. Setelah terkumpul sekitar 100 sinyal, file ini bisa dipakai untuk menguji apakah skornya memang berguna.

**Mematikan bot:** nonaktifkan cronjob `Whale Tracker` di cron-job.org. Kalau dinyalakan lagi setelah lebih dari 6 jam, posisi yang dibuka lebih dari 6 jam lalu hanya dicatat, tidak dikirim.

**Kalau tanggal kunci GitHub habis**, cronjob gagal dengan kode 401 dan bot berhenti. Buat kunci baru seperti langkah 3.1, ganti di Header 1, lalu pastikan cronjob-nya masih aktif.

---

# Perintah yang bisa diketik di Telegram

| Ketik | Isinya |
|---|---|
| `/pantau` | Whale yang sinyalnya sudah dikirim dan masih memegang posisi, dengan untung/ruginya sekarang |
| `/koin BTC` | Berapa whale yang long dan short di koin itu. Ketik `BTC` saja juga bisa |
| `/wallet 0x...` | Saldo, posisi, win rate, EV, dan nilai A/B/C satu wallet |
| `/top` | 10 posisi whale terbesar sekarang |
| `/hasil` | Rekap sinyal yang sudah lewat, berapa yang benar dan salah |
| `/status` | Kapan bot terakhir mengecek dan berapa wallet yang terbaca |

Ketik `/` untuk memunculkan daftarnya, atau `/start` untuk penjelasannya.

- **Kecepatan balas:** bot hanya bisa membalas saat putarannya sedang berjalan, sekitar 4 dari setiap 5 menit. Kalau kebetulan sedang jeda, balasannya datang saat putaran berikutnya mulai.
- **Balasan tidak berbunyi**, supaya suara tetap khusus untuk sinyal penting.
- **Hanya kamu yang dijawab.** Orang lain yang menemukan bot ini tidak mendapat balasan.
- **Kalau bertanya terlalu banyak sekaligus**, sisanya dijawab di putaran berikutnya, supaya pengecekan whale tidak terganggu.

---

# Kalau ada masalah

| Yang terlihat | Yang dilakukan |
|---|---|
| `TELEGRAM MENOLAK PESAN: 401` | Token salah salin di Secrets |
| `TELEGRAM MENOLAK PESAN: 400 ... chat not found` atau `403` | Chat ID salah, atau kamu belum menekan **Start** di bot barunya |
| `Hyperliquid sedang tidak bisa dibaca` | Biarkan, dicoba lagi 5 menit kemudian |
| Sesekali ada putaran merah | Tidak apa-apa selama berikutnya hijau lagi |
| Merah terus-menerus | Kirim screenshot langkah yang merah |

---

# Aturan kecil yang diisi supaya bot bisa jalan

Semua aturan yang sudah disepakati ada di bagian atas `pengaturan.py`. Yang di bawah ini belum pernah dibahas, jadi diisi seperti ini:

**Posisi mana yang dikirim**
- **Posisi yang sudah ada saat bot pertama dinyalakan** tidak dikirim, hanya dicatat. Kalau posisinya turun ke bawah $9 juta lalu ditambah lagi melewati $10 juta, baru dikirim.
- **Harga naik saja bukan "membuka posisi".** Posisi $9,9 juta yang nilainya naik jadi $10,1 juta baru dikirim setelah whale-nya menambah.
- **Wallet yang baru ketemu:** posisinya dikirim kalau dibuka paling lama 60 menit sebelumnya. Yang lebih lama hanya dicatat.
- **Wallet yang seminggu tidak trading dan tidak punya posisi besar** dicek bergiliran, 200 per putaran. Begitu ada transaksi besar, langsung ikut dicek.

**Siapa pemiliknya**
- **Sub-akun digabung** dengan akun induknya, jadi posisi yang dipecah tetap tertangkap.
- **Wallet yang pernah saling transfer** dianggap satu orang untuk notif SUPER dan "whale lain searah".
- **Vault market maker milik Hyperliquid (HLP)** selalu dianggap MARKET MAKER.

**Cara menghitung**
- **Saldo:** token spot yang hampir tidak diperdagangkan (di bawah $100 ribu per hari) tidak dihitung.
- **HEDGE:** HYPE yang di-staking ikut dihitung sebagai pelindung untuk short HYPE.
- **Untung/rugi 7 hari, 30 hari, dan total** memakai hasil trading perp saja.
- **"Masih menambah posisi"** berarti ada penambahan dalam 60 menit terakhir.
- **Averaging down:** penambahan yang berjarak kurang dari 60 menit dihitung satu kali. Posisi awal yang sangat kecil (di bawah 5% dari ukuran sekarang) dianggap pancingan, jadi tidak dihitung.
- **SUPER:** posisi HEDGE dan MARKET MAKER tidak ikut dihitung. Untuk koin dan arah yang sama, paling cepat dikirim lagi setelah 6 jam.

**Perintah di Telegram**
- **`/koin` dan `/top`** menghitung posisi minimal $1 juta dari wallet yang dipantau. Di `/koin`, HEDGE dan MARKET MAKER dipisah karena bukan tebakan arah.
- **HEDGE dari staking HYPE** hanya dicek untuk short HYPE minimal $10 juta.
- **`/hasil`:** sinyal disebut benar kalau harga bergerak searah whale dari harga saat sinyal dikirim, sebelum fee. Dinilai setelah 4 jam (SCALP), 24 jam, atau saat whale keluar (SWING PANJANG). HEDGE tidak dihitung.
- **`/wallet`:** kelipatan saldo untuk nilai A/B/C memakai posisi terbesarnya.
