import math
import kinetik as k


def test_kus_sekli_ve_kanat():
    kr = k.kurulum(12, 12)
    a = k.harita(kr, "kus", t=0.0, hareket="kanat", bpm=120)
    b = k.harita(kr, "kus", t=0.125, hareket="kanat", bpm=120)  # çeyrek vuruş: kanat en aşağıda
    ic = [i for i, (_, x) in enumerate(a) if x]
    assert 20 < len(ic) < 100
    poz = k.konumlar(kr)
    govde = [i for i in ic if abs(poz[i][0]) < 0.15]
    kanat = [i for i in ic if abs(poz[i][0]) > 0.6]
    assert govde and kanat
    assert all(abs(a[i][0] - b[i][0]) < 1e-9 for i in govde)  # gövde sabit
    assert all(b[i][0] > a[i][0] for i in kanat)  # kanatlar indi


def test_ayna_3_winch_egim():
    kr = k.kurulum(nesne="ayna", alt=6.0, ayna_r=0.3)
    assert k.ayna_winch(0.5, 0, 0, kr) == [0.5, 0.5, 0.5]
    w = k.ayna_winch(0.5, 20, 0, kr)
    assert w[0] > 0.5 and w[1] < 0.5 and abs(w[1] - w[2]) < 1e-9  # öne eğim: öndeki askı aşağı, arkadakiler yukarı
    # ortalama merkez yüksekliğini korur
    assert abs(sum(w) / 3 - 0.5) < 1e-9


def test_gecis_suresi_ve_sinirlayici():
    kr = k.kurulum(alt=6.0)
    t = k.gecis_suresi([0.0], [1.0], kr, vmax=0.8, amax=0.5)  # 6 m: 6/0.8 + 0.8/0.5 = 9.1 sn
    assert abs(t - 9.1) < 1e-6
    s = k.Sinirlayici(kr, vmax=0.8, amax=0.5)
    s.adim([0.0], 1 / 30)
    onceki, v_en = 0.0, 0.0
    for _ in range(30 * 12):
        x = s.adim([1.0], 1 / 30)[0] * 6
        v = (x - onceki) * 30
        v_en = max(v_en, v)
        onceki = x
    assert v_en <= 0.8 + 1e-9 and abs(onceki - 6.0) < 1e-6


def test_dmx_profil_ve_evren():
    b = k.dmx_nesne(k.PROFIL_TOP6, [0.5], (255, 0, 128), hiz=1.0)
    assert len(b) == 6 and b[0] * 256 + b[1] == round(0.5 * 65535) and b[2] == 255 and b[3:] == [255, 0, 128]
    kr = k.kurulum(10, 10)
    d = k.kare(kr, k.PROFIL_TOP6, "dalga", t=0.3, hareket="dalga")
    assert len(d) == 600
    ev = k.evrenlere_bol(d, k.PROFIL_TOP6)
    assert sorted(ev) == [1, 2] and ev[1][510:512] == [0, 0]  # 85 nesne = 510 kanal, 86. bölünmez


def test_profil_ozellikten():
    es, nesne, bos = k.profil_ozellikten(["Winch1", "Winch2", "Winch3", "ColorRGB_R", "ColorRGB_G", "ColorRGB_B", "Gobo1"])
    assert nesne == "ayna" and es["ColorRGB_R"] == "r" and sorted(v for v in es.values() if v.startswith("winch")) == ["winch", "winch2", "winch3"]
    assert bos == ["Gobo1"]
    es, nesne, _ = k.profil_ozellikten(["XYZ_Z", "ColorRGB_R", "ColorRGB_G", "ColorRGB_B"])
    assert nesne == "top" and es["XYZ_Z"] == "winch"


def test_izgara_konumdan():
    fx = [{"fid": str(100 + j * 4 + i), "x": i * 500, "y": j * 500} for j in range(3) for i in range(4)]
    kur, sira = k.izgara_konumdan(fx)
    assert kur == {"sutun": 4, "satir": 3, "aralik": 0.5} and sira[0] == "108"


def test_ma3_komutlari():
    data = {"parca": "Deneme", "bpm": 120, "bolumler": [{"ad": "Intro", "bas": 0, "bit": 8, "renk": "#6c757d"}, {"ad": "Drop", "bas": 8, "bit": 16, "renk": "#e63946"}],
            "kinetik": {"sutun": 4, "satir": 4, "alt": 6, "es": {"Winch": "winch", "ColorRGB_R": "r", "ColorRGB_G": "g", "ColorRGB_B": "b"},
                        "sira": [str(501 + i) for i in range(16)], "vmax": 0.8, "amax": 0.5,
                        "bolum": {"Intro": {"sekil": "duz", "hareket": "yok", "gecis": 0}, "Drop": {"sekil": "kus", "hareket": "kanat", "tempo": 4, "genlik": 0.5, "gecis": 1}}}}
    kl, ozet = k.ma3_komutlari(data, 101)
    import re
    ev = [(float(a), b, float(c)) for x in kl if "Append('CmdEvent')" in x for a, b, c in re.findall(r"\{([\d.]+),'([^']+)',([\d.]+)\}", x)]
    assert ev[0] == (0.0, "Goto", 11.0) and (8.0, "Goto", 21.0) in ev
    # Drop: düzden kuşa 1 sn yetmez -> süre uzatılır, sonra her çeyrek turda (2 sn / 4 = 0.5 sn) faz cue'ları döner
    assert any("Drop: geçiş" in o for o in ozet)
    drop = [e for e in ev if e[0] > 8.0]
    assert drop and all(e[2] in (22, 23, 24, 25) for e in drop)
    assert all(abs((b[0] - a[0]) - 0.5) < 1e-6 for a, b in zip(drop, drop[1:]))
    assert sum(" /o /nc" in x for x in kl) == 1 + 5
    assert all(len(x) < 2000 for x in kl)


def test_kontrol_kanali_asla_yazilmaz():
    es, _, _ = k.profil_ozellikten(["XYZ_Z", "Control", "WinchSpeed", "ColorRGB_R"])
    assert es["Control"] == "kontrol" and es["WinchSpeed"] == "hiz" and es["XYZ_Z"] == "winch"
    data = {"parca": "D", "bpm": 120, "bolumler": [{"ad": "A", "bas": 0, "bit": 8}],
            "kinetik": {"sutun": 2, "satir": 2, "es": es, "sira": ["1", "2", "3", "4"], "hiz_deger": 25, "bolum": {"A": {"sekil": "duz"}}}}
    kl, _ = k.ma3_komutlari(data, 101)
    at = [x for x in kl if "Attribute" in x]
    assert at and not any("Control" in x for x in kl)
    assert "'XYZ_Z','WinchSpeed','ColorRGB_R'" in at[0] and ",25.0," in at[0]
    # Art-Net: kontrol kanalı 0
    b = k.dmx_nesne([{"rol": "kontrol", "bit": 8}, {"rol": "winch", "bit": 8}], [1.0], (0, 0, 0))
    assert b == [0, 255]
