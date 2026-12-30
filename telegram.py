"""Pengirim Telegram: foto dengan teks, balasan ke pesan sebelumnya, dengan atau tanpa suara."""
import asyncio
import json
import os

import aiohttp

import pesan as T

API = os.environ.get("TG_API", "https://api.telegram.org")
MAKS_CAPTION, MAKS_TEKS = 1024, 4096


class GagalKirim(Exception):
    """tetap=True berarti mencoba lagi tidak akan membantu (isi pesannya yang ditolak)."""

    def __init__(self, pesan, tetap=False):
        super().__init__(pesan)
        self.tetap = tetap


class Telegram:
    def __init__(self, sesi, token, chat):
        self.sesi, self.token, self.chat = sesi, token, str(chat)

    async def _panggil(self, cara, isi, foto=None):
        """Mengirim satu permintaan. Token tidak pernah ditulis ke log."""
        salah = "tidak ada jawaban"
        for ke in range(4):
            try:
                f = aiohttp.FormData()
                for k, v in isi.items():
                    f.add_field(k, v if isinstance(v, str) else json.dumps(v))
                if foto:
                    f.add_field("photo", foto, filename="sinyal.png", content_type="image/png")
                async with self.sesi.post(f"{API}/bot{self.token}/{cara}", data=f, timeout=aiohttp.ClientTimeout(total=40)) as r:
                    d = json.loads(await r.read())
                if d.get("ok"):
                    return d["result"]
                salah = f"{d.get('error_code')} {d.get('description', '')}"
                if d.get("error_code") == 429:
                    await asyncio.sleep(min(40, (d.get("parameters") or {}).get("retry_after", 5) + 1))
                    continue
                if 400 <= int(d.get("error_code") or 0) < 500:
                    raise GagalKirim(salah, tetap=True)
            except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as e:
                salah = type(e).__name__
            await asyncio.sleep(1.5 * (ke + 1))
        raise GagalKirim(salah)

    def _dasar(self, suara, balas):
        d = {"chat_id": self.chat, "parse_mode": "HTML", "disable_notification": not suara}
        if balas:
            d["reply_parameters"] = {"message_id": balas, "allow_sending_without_reply": True}
        return d

    async def teks(self, t, suara=True, balas=None):
        """-> nomor pesan"""
        d = self._dasar(suara, balas) | {"text": T.html(t), "link_preview_options": {"is_disabled": True}}
        return (await self._panggil("sendMessage", d))["message_id"]

    async def foto(self, png, t, suara=True, balas=None):
        """Gambar dengan teks di bawahnya. Kalau gambarnya ditolak, teksnya tetap dikirim. -> nomor pesan"""
        muat = len(T.polos(t).encode("utf-16-le")) // 2 <= MAKS_CAPTION
        d = self._dasar(suara, balas)
        if muat:
            d["caption"] = T.html(t)
        try:
            no = (await self._panggil("sendPhoto", d, png))["message_id"]
        except GagalKirim as e:
            if not e.tetap:
                raise
            return await self.teks(t, suara, balas)
        if not muat:
            await self.teks(t, False, no)
        return no

    # -------------------------------------------------------------- perintah dari chat (dipakai perintah.py)
    async def pembaruan(self, nomor, tunggu=20):
        """Pesan masuk yang belum dijawab. Memakai nomor berarti semua pesan sebelum nomor itu sudah beres."""
        d = {"timeout": tunggu, "limit": 20, "allowed_updates": ["message"]}
        return await self._panggil("getUpdates", d | ({"offset": nomor} if nomor else {}))

    async def mengetik(self):
        await self._panggil("sendChatAction", {"chat_id": self.chat, "action": "typing"})

    async def pasang_menu(self, daftar):
        """Daftar perintah yang muncul saat mengetik garis miring di chat."""
        await self._panggil("setMyCommands", {"commands": [{"command": c, "description": k} for c, k in daftar]})

    async def siapa(self):
        return await self._panggil("getMe", {})
