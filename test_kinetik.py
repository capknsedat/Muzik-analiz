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
                        "sira": [str(501 + i) for i in range(16)], "vmax": 0.8, "amax": 0.5, "sinir": True,
                        "bolum": {"Intro": {"sekil": "duz", "hareket": "yok", "gecis": 0}, "Drop": {"sekil": "kus", "hareket": "kanat", "tempo": 4, "genlik": 0.5, "gecis": 1}}}}
    kl, ozet = k.ma3_komutlari(data, 101)
    import re
    ev = [(float(a), b, float(c)) for x in kl if "Append('CmdEvent')" in x for a, b, c in re.findall(r"\{([\d.]+),'([^']+)',([\d.]+)\}", x)]
    assert ev[0] == (0.0, "Goto", 101.0) and (8.0, "Goto", 201.0) in ev
    # Drop: düzden kuşa 1 sn yetmez -> süre uzatılır, sonra her çeyrek turda (2 sn / 4 = 0.5 sn) faz cue'ları döner
    assert any("Drop: geçiş" in o for o in ozet)
    drop = [e for e in ev if e[0] > 8.0]
    assert drop and all(e[2] in (202, 203, 204, 205) for e in drop)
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


def test_nesne_tipleri_ve_yuzey_egimi():
    for n, w in (("top", 1), ("cubuk", 2), ("ucgen", 3), ("ayna", 3), ("halka", 3)):
        kr = k.kurulum(6, 6, nesne=n)
        assert len(k.nesne_winch(0.5, 10, 0, kr)) == w
    kr = k.kurulum(8, 8, aralik=0.5, alt=6, nesne="cubuk", ayna_r=0.25)
    sol, sag = k.nesne_winch(0.5, 20, 0, kr)
    assert sag > 0.5 > sol and abs((sag - 0.5) * 6 - 0.25 * math.tan(math.radians(20))) < 1e-9
    # eğim sınırı: 80° istense de 35° uygulanır
    a = k.nesne_winch(0.5, 80, 0, kr)
    assert abs((a[1] - 0.5) * 6 - 0.25 * math.tan(math.radians(35))) < 1e-9
    # düz yüzeyde eğim yok, dalgada var ve paneller yüzeyi takip eder
    hm = k.harita(kr, "duz")
    assert all(abs(x) < 1e-9 and abs(y) < 1e-9 for x, y in k.egimler(hm, kr))
    hm = k.harita(kr, "dalga", t=0.2, hareket="dalga")
    eg = k.egimler(hm, kr)
    assert max(abs(x) for x, _ in eg) > 1
    d = k.kare(kr, [{"rol": "winch", "bit": 8}, {"rol": "winch2", "bit": 8}, {"rol": "r", "bit": 8}], "dalga", t=0.2, hareket="dalga")
    assert len(d) == 64 * 3


def test_ucgen_dizilim():
    kr = k.kurulum(9, 4, aralik=1.0, nesne="ucgen", dizilim="ucgen")
    yl = k.yerlesim(kr)
    assert yl[0][2] == 0 and yl[1][2] == 180 and yl[9][2] == 180  # komşular ters
    assert abs((yl[1][0] - yl[0][0]) - 0.5) < 1e-9 and abs((yl[0][1] - yl[9][1]) - math.sqrt(3) / 2) < 1e-9
    up = k.aski_noktalari("ucgen", 0.3, 0)
    dn = k.aski_noktalari("ucgen", 0.3, 180)
    assert abs(up[0][1] - 0.3) < 1e-9 and abs(dn[0][1] + 0.3) < 1e-9
    d = k.kare(kr, [{"rol": "winch", "bit": 8}, {"rol": "winch2", "bit": 8}, {"rol": "winch3", "bit": 8}], "dalga", t=0.3, hareket="dalga")
    assert len(d) == 36 * 3



def test_papyon_baklava_dizilim():
    kr = k.kurulum(4, 2, aralik=2.0, nesne="ucgen", ayna_r=0.4, dizilim="papyon")
    yl = k.yerlesim(kr)
    # papyon: sol üçgenin ucu (0°) ile sağ üçgenin ucu (180°) çiftin ortasında buluşur
    (xa, _, ra), (xb, _, rb) = yl[0], yl[1]
    uca = xa + k.aski_noktalari("ucgen", 0.4, ra)[0][0]
    ucb = xb + k.aski_noktalari("ucgen", 0.4, rb)[0][0]
    assert abs(uca - ucb) < 1e-9 and abs(uca + 1.0) < 1e-9
    kr = k.kurulum(4, 2, aralik=2.0, nesne="ucgen", ayna_r=0.4, dizilim="baklava")
    (xa, _, ra), (xb, _, rb) = k.yerlesim(kr)[:2]
    # baklava: tabanlar ortada (iç yarıçap r/2)
    assert abs(max(p[0] for p in k.aski_noktalari("ucgen", 0.4, ra)) + xa - (-1.0)) < 1e-9
    assert abs(min(p[0] for p in k.aski_noktalari("ucgen", 0.4, rb)) + xb - (-1.0)) < 1e-9


def test_step_flyout():
    kr = k.kurulum(4, 2, nesne="top")
    # her adımda yalnız biri (tekler ya da çiftler) hareket eder ve o yanar, bekleyen söner
    c = 60 / 120 * 2 / 4  # bpm 120, tempo 2: adım 0.25 sn
    for n in range(4):
        t0, t1 = n * c + 1e-6, (n + 1) * c
        ha0 = k.harita(kr, "duz", t=t0, hareket="step", bpm=120, tempo=2)
        ha1 = k.harita(kr, "duz", t=t1, hareket="step", bpm=120, tempo=2)
        yan = k.step_parlak("step", t1, 120, 2)
        for idx in (0, 1):
            hareket_etti = abs(ha1[idx][0] - ha0[idx][0]) > 0.05
            assert hareket_etti == yan(idx), (n, idx)
        assert yan(0) != yan(1)
    # A: tur boyunca yukarı çıkar ve geri gelir (iniş azalır), B aşağı iner
    hs = [k.harita(kr, "duz", t=(n + 1) * c, hareket="step", bpm=120, tempo=2) for n in range(4)]
    assert min(h[0][0] for h in hs) < 0.5 - 0.1 and max(h[1][0] for h in hs) > 0.5 + 0.1
    # MA3: step cue'larında renk anında (fade 0), winch fade'le
    data = {"parca": "S", "bpm": 120, "bolumler": [{"ad": "A", "bas": 0, "bit": 16}],
            "kinetik": {"sutun": 4, "satir": 2, "alt": 6, "es": {"Control": "kontrol", "Winch": "winch", "ColorRGB_R": "r", "ColorRGB_G": "g", "ColorRGB_B": "b"},
                        "sira": [str(501 + i) for i in range(8)], "vmax": 3, "amax": 3, "sinir": True,
                        "bolum": {"A": {"sekil": "duz", "hareket": "step", "tempo": 8, "genlik": 0.5, "gecis": 4}}}}
    kl, ozet = k.ma3_komutlari(data, 101)
    fz = [x for x in kl if "At Fade 0" in x]
    assert fz and all("ColorRGB_R" in x for x in fz) and not any("Control" in x for x in kl)
    assert sum(" /o /nc" in x for x in kl) == 5


def _resim_R(kareler_rgb, g=4, y=2, fps=2):
    import base64
    return {"g": g, "y": y, "fps": fps, "kareler": [base64.b64encode(bytes(b)).decode() for b in kareler_rgb]}


def test_resim_ve_video():
    # 4x2 resim: sol yarı beyaz, sağ yarı siyah-kırmızı
    W = [255, 255, 255]
    Kr = [80, 0, 0]
    img = (W + W + Kr + Kr) * 2
    R = _resim_R([img])
    h, rgb = k.resim_nokta(R, -0.9, 0, 0)
    assert rgb == (255, 255, 255) and abs(h - 0.9) < 1e-9
    h2, rgb2 = k.resim_nokta(R, 0.9, 0, 0)
    assert rgb2 == (80, 0, 0) and h2 < 0.3
    # kaydır: yarım tur sonra sol taraf sağın rengini alır
    assert k.resim_nokta(R, -0.9, 0, 0, {"_kay": 0.5})[1] == (80, 0, 0)
    # video: 2 kare, 2 fps -> 0.5 sn'de ikinci kare
    R2 = _resim_R([img, [0, 0, 255] * 8])
    assert k.resim_nokta(R2, 0, 0, 0.0)[1] != (0, 0, 255) and k.resim_nokta(R2, 0, 0, 0.5)[1] == (0, 0, 255)
    data = {"parca": "V", "bpm": 120, "bolumler": [{"ad": "A", "bas": 0, "bit": 10}],
            "kinetik": {"sutun": 4, "satir": 2, "alt": 6, "es": {"Winch": "winch", "ColorRGB_R": "r", "ColorRGB_G": "g", "ColorRGB_B": "b"},
                        "sira": [str(501 + i) for i in range(8)], "vmax": 3, "amax": 3, "sinir": True,
                        "bolum": {"A": {"sekil": "resim", "renk_mod": "resim", "resim": _resim_R([img, [0, 0, 255] * 8, img], fps=1), "gecis": 4}}}}
    kl, ozet = k.ma3_komutlari(data, 101)
    import re
    ev = [(float(a), b, float(c)) for x in kl if "Append('CmdEvent')" in x for a, b, c in re.findall(r"\{([\d.]+),'([^']+)',([\d.]+)\}", x)]
    assert sum(" /o /nc" in x for x in kl) == 1 + 3  # giriş + 3 kare
    # motor (vmax 3, amax 3, 6 m) 1 sn'de yetişemez: adım uzar, video yavaşlar; fade ve olay aralığı aynı uzun adım
    assert any("fps oynar" in o for o in ozet)
    sonra = [e for e in ev if e[0] > 0]
    assert [e[2] for e in sonra][:2] == [103.0, 104.0]
    adim = sonra[1][0] - sonra[0][0]
    assert adim > 1.0 and any(f"CueInFade {adim:.2f}" in x for x in kl)
    # renk resimden: mavi karede R=0 G=0 B=100
    assert any(",0.0,0.0,100.0}" in x for x in kl)


def test_egik_kivrim_serit_duz_resim():
    kr = k.kurulum(10, 10)
    hm = k.harita(kr, "egik")
    # eğik düzlem: köşeden köşeye düzgün artar, düz yüzey (komşu farkları eşit)
    assert hm[0][0] != hm[-1][0] and abs((hm[1][0] - hm[0][0]) - (hm[2][0] - hm[1][0])) < 1e-9
    h0 = k.harita(kr, "egik", hareket="don", t=0)[0][0]
    h1 = k.harita(kr, "egik", hareket="don", t=0.25, bpm=120, tempo=1)[0][0]
    assert abs(h0 - h1) > 0.05  # dön: eğim yönü döner
    kv = k.harita(kr, "kivrim")
    assert kv[0][0] < 0.25 and kv[9][0] > 0.75  # sol tavanda, sağ aşağı kıvrık
    # bayrak: 3 şerit soldan sağa
    assert k.serit_renk(-0.9, 0, ["#ff0000", "#ffffff", "#00a000"]) == (255, 0, 0)
    assert k.serit_renk(0.9, 0, ["#ff0000", "#ffffff", "#00a000"]) == (0, 160, 0)
    # yalnız ışıkla çizim: resim düz, yükseklik sabit
    R = _resim_R([[255, 255, 255] * 4 + [0, 0, 0] * 4])
    R["duz"] = True
    assert k.resim_nokta(R, -0.9, -0.9)[0] == k.resim_nokta(R, 0.9, 0.9)[0] == 0.5
    data = {"parca": "F", "bpm": 120, "bolumler": [{"ad": "A", "bas": 0, "bit": 8}],
            "kinetik": {"sutun": 3, "satir": 1, "es": {"W": "winch", "R": "r", "G": "g", "B": "b"}, "sira": ["1", "2", "3"],
                        "bolum": {"A": {"sekil": "egik", "renk_mod": "serit", "renkler": ["#ff0000", "#ffffff", "#00a000"]}}}}
    kl, _ = k.ma3_komutlari(data, 101)
    assert any("{'1'," in x and ",100.0,0.0,0.0}" in x and ",0.0,62.7,0.0}" in x for x in kl)


def test_hiz_siniri_kapaliyken_sure_uzamaz():
    """sedat 5.12: şimdilik hız sınırı kapalı (varsayılan): adım tempoda kalır, 'Motor yetişmiyor' özeti çıkmaz."""
    import kinetik as k
    kr = k.kurulum(4, 2, 0.5, 6)
    assert k.gecis_suresi([0.0], [1.0], kr, vmax=1e6, amax=1e6) < 0.01


def test_hiz_kanali_yuzdesi_motor_hizini_belirler():
    import kinetik
    K = {"es": {"W": "winch", "S": "hiz"}, "hiz_deger": 25}
    assert kinetik.hiz_orani(K) == 0.25
    assert kinetik.hiz_orani(K, ["yukseklik"]) == 1.0
    assert kinetik.hiz_orani({"es": {"W": "winch"}}) == 1.0


def test_y_faz_ve_dimmer_preset():
    import kinetik
    k = {"sutun": 2, "satir": 2, "aralik": 1, "alt": 6, "nesne": "top"}
    kr = kinetik.kurulum(2, 2, 1, 6, "top")
    a = kinetik.faz_kaymalari(kr, {"yayilma_y": 180})
    assert len(set(round(x, 4) for x in a)) == 2
    K = {"grup": "7", "es": {"W": "winch", "Dim": "dimmer"}, "sira": ["1", "2", "3", "4"], "sutun": 2, "satir": 2, "aralik": 1, "alt": 6, "_bpm": 120}
    kl, oz = kinetik.programmer_komutlari(K, {"sekil": "duz", "hareket": "dalga", "isik": {"dimmer": "preset", "dim_pr": {"havuz": 21, "no": 3}}})
    assert "At Preset 21.3" in kl and not any("'Dim'" in x for x in kl)


def test_hazir_hayvan_yukseklik():
    """sedat 5.12: hazır hayvan R.h kanalı: şeklin içi aşağı iner, dışı yukarıda; renk RGB'den."""
    import base64
    W = H = 4
    rgb = bytes([0, 0, 255] * (W * H))
    h = bytes([255 if (i % W) >= 2 else 0 for i in range(W * H)])
    R = {"g": W, "y": H, "fps": 2, "kareler": [base64.b64encode(rgb).decode()], "h": base64.b64encode(h).decode()}
    ic = k.resim_nokta(R, 0.75, 0.0)
    dis = k.resim_nokta(R, -0.75, 0.0)
    assert abs(ic[0] - 0.9) < 1e-6 and abs(dis[0] - 0.1) < 1e-6 and ic[1] == (0, 0, 255)
    assert abs(k.resim_nokta(dict(R, ters=True), 0.75, 0.0)[0] - 0.1) < 1e-6
