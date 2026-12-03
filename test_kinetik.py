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
