"""Pro DJ Link: aynı numarada başka parça yüklenince eski süre / eşleme yenisine geçmesin."""
import tempfile, time
import prodjlink


def _dj():
    d = prodjlink.DJLink(tempfile.mkdtemp())
    d.kaydet = lambda: None
    d._bilgi_iste = lambda *a, **k: None   # ağ yok
    return d


def _durum(d, no, parca, slot=3, kaynak=2):
    """Gerçek isle() yolundan durum paketi (cozumle sahte)."""
    p = {"tur": "durum", "no": no, "caliyor": True, "master": True, "onair": True, "hiz": 1.0, "parca": parca, "bpm": 128.0,
         "bar": 1, "kaynak_no": kaynak, "slot": slot, "tip": 1, "beat": 1}
    eski = prodjlink.cozumle
    prodjlink.cozumle = lambda veri, port: p
    try:
        d.isle(b"", 50002, "10.0.0.2", time.monotonic())
    finally:
        prodjlink.cozumle = eski
    return f"{kaynak}:{slot}:{parca}"


def test_ayni_numara_baska_usb():
    d = _dj()
    parcalar = [{"ad": "Sarki A", "analiz": "a", "sure": 200, "bpm": 128}, {"ad": "Sarki B", "analiz": "b", "sure": 300, "bpm": 128}]
    k = _durum(d, 1, 5)
    d.bilgi[k] = {"ad": "Sarki A", "sure": 200, "t": time.monotonic()}
    d.goruldu[k] = {"bpm": 128.0, "uzunluk": 200}
    d.esle(k, "a", "Sarki A")
    assert d.sarki_bul(k, parcalar) == 0
    _durum(d, 1, 9)                     # başka parça
    k2 = _durum(d, 1, 5)                # aynı numara, başka USB: Sarki B
    assert k2 == k and k not in d.bilgi and not d.goruldu[k].get("uzunluk")
    d.bilgi[k] = {"ad": "Sarki B", "sure": 300, "t": time.monotonic()}
    d.goruldu[k]["uzunluk"] = 300
    assert d.sarki_bul(k, parcalar) is None   # eski eşleme (A) geçersiz
    d.oto_esle(parcalar)
    assert d.sarki_bul(k, parcalar) == 1


def test_ayni_parca_eslesme_kalir():
    d = _dj()
    parcalar = [{"ad": "Sarki A", "analiz": "a", "sure": 200, "bpm": 128}]
    k = _durum(d, 1, 5)
    d.bilgi[k] = {"ad": "Sarki A", "sure": 200, "t": time.monotonic()}
    d.esle(k, "a", "Sarki A")
    _durum(d, 1, 9); _durum(d, 1, 5)
    d.bilgi[k] = {"ad": "Sarki A", "sure": 200, "t": time.monotonic()}
    assert d.sarki_bul(k, parcalar) == 0
