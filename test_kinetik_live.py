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


def test_ucgen_motor_ve_isik_ayri():
    import kinetik as k
    import math
    mot, isk = [], []
    for n in range(4):  # 4 üçgen, her biri 3 motor (201..), LED 3 hücre (301.1-3)
        cx = n * 3.0
        for i in range(3):
            a = i * 2 * math.pi / 3
            mot.append({"fid": str(201 + n * 3 + i), "x": cx + 0.5 * math.cos(a), "y": 0.5 * math.sin(a)})
            isk.append({"fid": f"{301 + n}.{i + 1}", "x": cx + 0.25 * math.cos(a + 1), "y": 0.25 * math.sin(a + 1)})
    ns = k.nesne_esle(mot, isk, 3)
    assert len(ns) == 4 and all(len(o["motor"]) == 3 and len(o["isik"]) == 3 for o in ns)
    assert set(ns[0]["motor"]) == {"201", "202", "203"} and ns[0]["isik"] == ["301.1", "301.2", "301.3"]
    K = {"es": {"Height": "winch", "ColorRGB_R": "r", "ColorRGB_G": "g", "ColorRGB_B": "b"}, "nesneler": ns, "sutun": 4, "satir": 1,
         "nesne": "ucgen", "sira": []}
    d = k._degerler(K, {"sekil": "egik", "hareket": "yok", "egim": [20, 0]}, 0.0)
    assert len(d) == 24  # 12 motor + 12 çubuk
    m = [x for x in d if x[0] == "201"][0]
    assert m[1][0] is not None and m[1][1] is None  # motora yalnız yükseklik
    c = [x for x in d if x[0].startswith("301.")]
    assert all(v[0] is None and v[1] is not None for _, v, _ in c)  # çubuğa yalnız renk
    o, _ = k.programmer_komutlari(dict(K, sira=["1"], grup=""), {"sekil": "duz", "hareket": "yok"}, yaz=["yukseklik", "renk"])
    assert any("'301.1'" in x for x in o) and any("~='n'" in x for x in o)
