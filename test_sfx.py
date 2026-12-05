import pytest
import sfx


def cfg(**d):
    c = {"tur": "flame", "sira": [101, 102, 103, 104], "es": {"Safety": "safety", "Fire": "ates"}, "profil": "genel",
         "arm": [102, 153], "exe_safety": True, "guv": {"uzun": 1, "ara": 0.2, "donus": 360},
         "desen": {"dagilim": "faz", "desen": "soldan", "zaman": "vurus", "sure": 0.2}}
    c["desen"].update(d)
    return c


def test_rol_tahmin():
    assert sfx.rol_tahmin("Safety") == "safety"
    assert sfx.rol_tahmin("Flame") == "ates"
    assert sfx.rol_tahmin("Duration") == "sure"
    assert sfx.rol_tahmin("Pan") == "aci"
    assert sfx.rol_tahmin("Dimmer") == "yok"


def test_dagilim_ve_desen():
    assert sfx.slotlar(4, {"dagilim": "hepsi"}) == [[0, 1, 2, 3]]
    assert sfx.slotlar(4, {"dagilim": "faz", "desen": "soldan"}) == [[0], [1], [2], [3]]
    assert sfx.slotlar(4, {"dagilim": "faz", "desen": "sagdan"}) == [[3], [2], [1], [0]]
    assert sfx.slotlar(4, {"dagilim": "faz", "desen": "orta"}) == [[1, 2], [0, 3]]
    assert sfx.slotlar(4, {"dagilim": "faz", "desen": "dis"}) == [[0, 3], [1, 2]]
    assert sfx.slotlar(4, {"dagilim": "faz", "desen": "tekcift"}) == [[0, 2], [1, 3]]
    assert sfx.slotlar(4, {"dagilim": "faz", "faz1": 720}) == [[0, 2], [1, 3]]
    assert sfx.slotlar(4, {"dagilim": "faz", "wings": 2}) == [[0, 3], [1, 2]]
    assert sfx.slotlar(4, {"dagilim": "tek", "tek": [2, 0], "tek_sira": True}) == [[0], [2]]


def test_guvenlik_atis_arasi_yavaslatir():
    c = cfg(dagilim="hepsi")
    c["guv"]["ara"] = 2.0
    P = sfx.plan(c, 120)
    assert P["slot"] >= 2.2 - 1e-6 and P["uyari"]


def test_co2_en_uzun_atis():
    c = cfg(sure=10)
    c["profil"] = "co2"
    c["guv"]["uzun"] = 10
    assert sfx.plan(c, 120)["atis"] <= 3.0


def test_programmer_phaser_ve_safety():
    kl, oz = sfx.programmer_komutlari(cfg(), 120)
    assert kl[0] == "ClearAll" and kl[-1] == "Step 1"
    assert sum(1 for x in kl if x.startswith("Step ")) == 8 + 1
    assert any("'Safety',128" in x for x in kl)  # aralığın ortası
    c = cfg()
    c["exe_safety"] = False
    kl, oz = sfx.programmer_komutlari(c, 120)
    assert not any("'Safety'" in x for x in kl)


def test_ates_kanali_yoksa_hata():
    c = cfg()
    c["es"] = {"Safety": "safety"}
    with pytest.raises(ValueError):
        sfx.programmer_komutlari(c, 120)


def test_flamaniac_aci_kanallari():
    c = cfg(acilar=[-45, 45])
    c["profil"] = "flamaniac6"
    c["es"] = {"Safety": "safety", "L45": "ates:-45", "R45": "ates:45"}
    P = sfx.plan(c, 120)
    d = sfx._degerler(c, P, 0, True)
    assert d["101"]["L45"] == 255 and d["101"]["R45"] == 0
    d = sfx._degerler(c, P, 1, True)
    assert d["102"]["R45"] == 255


def test_preset_ve_arm():
    kl, _ = sfx.preset_komutlari(cfg(), 120, 5, "Flame 1")
    assert any("Store Preset 21." in x for x in kl)
    a = sfx.arm_komutlari(cfg(), True)
    assert any("'Safety',128" in x for x in a) and any("'Fire',0" in x for x in a)
    d = sfx.arm_komutlari(cfg(), False)
    assert any("'Safety',0" in x for x in d)
