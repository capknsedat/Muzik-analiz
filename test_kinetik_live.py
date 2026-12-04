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
