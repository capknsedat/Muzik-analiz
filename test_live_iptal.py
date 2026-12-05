import threading
import time

import ma3_canli


class Sahte:
    hedef = ("127.0.0.1", 8000)

    def __init__(self):
        self.giden = []

    def komutlar(self, k, ara=0.0, log=None):
        time.sleep(0.05)
        self.giden += k

    def komut(self, k):
        self.giden.append(k)


def test_yeni_secim_eskisini_keser():
    b = Sahte()
    eski = ["Eski"] * 240
    sonuc = {}
    t = threading.Thread(target=lambda: sonuc.update(e=ma3_canli.komutlar_onayli(b, eski, iptal=ma3_canli.yeni_istek("kn"), cubuk=False)))
    t.start()
    time.sleep(0.15)
    n, _ = ma3_canli.komutlar_onayli(b, ["Yeni"] * 12, iptal=ma3_canli.yeni_istek("kn"), cubuk=False)
    t.join(5)
    assert n == 12
    assert b.giden.count("Eski") < 240 and b.giden[-1] == "Yeni"
