import kinetik


def _K():
    return {"es": {"TARGETHEIGHT": "winch", "PositionMSpeed": "hiz", "Dimmer": "dimmer", "ColorRGB_R": "r", "RESET": "kontrol"},
            "sira": [str(i) for i in range(1, 17)], "sutun": 4, "satir": 4, "grup": "12", "_bpm": 120, "vmax": 50, "amax": 50}


def test_live_hareket_phaser_adimlari_timecode_yok():
    out, ozet = kinetik.programmer_komutlari(_K(), {"sekil": "dalga", "hareket": "dalga", "tempo": 1, "genlik": 1})
    assert [k for k in out if k.startswith("Step ")] == [f"Step {i}" for i in range(1, 9)] + ["Step 1"]
    assert not any("Timecode" in k or "Store" in k or k == "ClearAll" for k in out)
    assert not any("RESET" in k for k in out)  # kontrol kanalı yazılmaz
    assert any(k.startswith('Attribute "TARGETHEIGHT" At Speed Hz') for k in out)
    assert "8 adımlı phaser" in ozet[0]


def test_live_sabit_sekil_8_ayni_adim():
    out, ozet = kinetik.programmer_komutlari(_K(), {"sekil": "kure", "hareket": "yok"})
    assert [k for k in out if k.startswith("Step ")][:8] == [f"Step {i}" for i in range(1, 9)]
    assert "durağan" in ozet[0]


def test_live_yalniz_yukseklik_dimmer_dokunulmaz():
    out, ozet = kinetik.programmer_komutlari(_K(), {"sekil": "dalga", "hareket": "dalga"}, yaz=["yukseklik"])
    lua = " ".join(out)
    assert "TARGETHEIGHT" in lua and "Dimmer" not in lua and "ColorRGB" not in lua and "PositionMSpeed" not in lua
    assert "yazılan: Yükseklik" in ozet[0]


def test_phaser_yayilma_ve_aralik():
    import kinetik as k
    kr = k.kurulum(10, 1)
    a = k.harita(kr, "duz", {"seviye": 0.5}, t=0.0, hareket="nefes", genlik=5)
    assert len({round(v, 4) for v, _ in a}) == 1  # yayılma yok: hepsi aynı
    b = k.harita(kr, "duz", {"seviye": 0.5}, t=0.0, hareket="nefes", genlik=5, ph={"yayilma": 360})
    assert len({round(v, 4) for v, _ in b}) > 5  # 360: sırayla
    c = k.harita(kr, "dalga", t=0.1, hareket="dalga", ph={"ust": 0.2, "alt": 0.4})
    assert all(0.2 - 1e-9 <= v <= 0.4 + 1e-9 for v, _ in c)
    kn = k.faz_kaymalari(kr, {"yayilma": 360, "kanat": 2})
    assert abs(kn[0] - kn[-1]) < 1e-6  # aynalı


def test_isik_katmani_ayri():
    import kinetik as k
    kr = k.kurulum(8, 1)
    s = {"sekil": "duz", "hareket": "yok", "renkler": ["#ff0000", "#0000ff"], "isik": {"mod": "dalga", "yayilma": 360, "dimmer": "chase"}}
    a = k.isik_katmani(kr, s, 0.0)
    assert len({r for r, _ in a}) > 3  # renk dalgası yayılmış
    assert {d for _, d in a} == {0.0, 1.0}  # chase: yarısı açık
