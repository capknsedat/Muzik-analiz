"""Şarkı değiştirip yeniden MA3'e gönderince ilk gönderim sürerken ikincisi konsola karışmamalı."""
import threading
import pytest
import ma3_canli


class _B:
    hedef = ("127.0.0.1", 8000)


def test_ikinci_gonderim_reddedilir(monkeypatch):
    basladi, birak = threading.Event(), threading.Event()

    def yavas(*a, **k):
        basladi.set(); birak.wait(5); return 3, ""
    monkeypatch.setattr(ma3_canli, "_komutlar_onayli", yavas)
    monkeypatch.setattr(ma3_canli, "_ma3_cubuk", lambda *a, **k: None)
    t = threading.Thread(target=ma3_canli.komutlar_onayli, args=(_B(), ["a", "b", "c"]), kwargs={"ad": "sarki1"})
    t.start(); assert basladi.wait(5)
    assert ma3_canli.ILERLEME["bitti"] is False and ma3_canli.ILERLEME["ad"] == "sarki1"
    with pytest.raises(ma3_canli.Mesgul) as e:
        ma3_canli.komutlar_onayli(_B(), ["x"], ad="sarki2")
    assert "sarki1" in str(e.value)
    birak.set(); t.join(5)
    assert ma3_canli.ILERLEME["bitti"] is True
    assert ma3_canli.komutlar_onayli(_B(), ["x"], ad="sarki2") == (3, "")  # bitince yeniden gönderilebilir
