"""Sumber waktu tunggal, supaya bisa diganti saat simulasi."""
import datetime
import time

from pengaturan import ZONA_JAM

BULAN = ("Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des")


def sekarang():
    return time.time()


def mono():
    return time.monotonic()


def wib(ts):
    zona = datetime.timezone(datetime.timedelta(hours=ZONA_JAM))
    return datetime.datetime.fromtimestamp(ts, zona)


def cap(ts):
    """30 Des 2026, 17.35 WIB"""
    d = wib(ts)
    return f"{d.day} {BULAN[d.month - 1]} {d.year}, {d:%H.%M} WIB"
