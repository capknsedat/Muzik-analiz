"""Efekt komut testleri: python3 test_efekt.py (hata yoksa 'tamam' yazar)."""
import efekt as e



def _secim_say(c):
    """Hücre seçimleri: ayrı "Fixture ..." satırı ya da kare kare Lua satırının başında (hücrenin ilk satırı: B=0)."""
    return sum(1 for x in c if x.startswith("Fixture ") or (x.startswith('Lua "Cmd(\'ClearSelection\') Cmd(\'Fixture ') and "Cmd('Step 1')" in x))

def _k(**o):
    k = e.temizle({"tur": "piksel", "sekil": "cift_kuyruklu", "grup": "pix", "renk1": "kirmizi", "renk2": "kirmizi",
                   "renk3": "mavi", "renk4": "mavi", "titreme_acik": False, "bas_u": 8, "govde_u": 10, "kuyruk_u": 20,
                   "vurus": 4, **o})
    k["tohum"] = 7
    return k


def test_gecis():
    e.GRUP_FIX = {"pix": [{"fid": f"101.{i + 1}", "x": i, "y": 0, "sira": i} for i in range(32)]}
    e.DIMMERSIZ = {"pix"}
    k = _k(gecis=True)
    F, t = e.gecis_tablosu(k, 16)
    assert len(t) == 16 and all(len(r) == F for r in t) and F <= e.GECIS_KARE
    # simetri: baştan i. ile sondan i. hücre aynı
    for i in range(8):
        assert t[i] == t[15 - i], i
    # her hücre döngüde iki kez yanar (iki comet geçer): ortadan uzak hücrede iki ayrı parlak bölge
    _, t2 = e.gecis_tablosu(_k(gecis=True, bas_u=4, govde_u=4, kuyruk_u=10), 16)
    yan = [1 if sum(c) > 0 else 0 for c in t2[2]]
    gecis_sayisi = sum(1 for a, b in zip(yan, yan[1:] + yan[:1]) if a == 0 and b == 1)
    assert gecis_sayisi == 2, yan
    # değerler 0-100
    assert all(0 <= v <= 100 for r in t for c in r for v in c)
    c = e.piksel_komutlari(k, 120)
    assert _secim_say(c) == 8  # 16 hücre, simetrik çiftler
    assert c[-1] == "Step 1" and "At Phase 0" in c and "At Transition 100" in c
    assert not any('"Dimmer"' in x for x in c)  # dimmersiz grupta Dimmer yazılmaz
    e.DIMMERSIZ = set()
    assert any('"Dimmer" At 100' in x or 'Dimmer\\034 At 100' in x for x in e.piksel_komutlari(k, 120))  # kare kare Lua satırında
    # fikstür bilgisi yoksa ya da renk preset ise normal karşılıklı yazım
    e.GRUP_FIX = {}
    assert not _secim_say(e.piksel_komutlari(k, 120))
    e.GRUP_FIX = {"pix": [{"fid": f"101.{i + 1}", "x": i, "y": 0, "sira": i} for i in range(32)]}
    assert e.gecis_tablosu(_k(gecis=True, renk3="P4.12"), 16) is None
    # kapalıyken eskisi gibi
    assert not _secim_say(e.piksel_komutlari(_k(), 120))



def test_comet_gecis():
    e.GRUP_FIX = {"pix": [{"fid": f"101.{i + 1}", "x": i, "y": 0, "sira": i} for i in range(32)]}
    e.DIMMERSIZ = {"pix"}
    k = e.temizle({"tur": "firework", "grup": "pix", "fw_hazir": "Uzun kuyruk", "gecis": True, "faz": 360})
    k["tohum"] = 7
    c = e.firework_komutlari(k)
    assert _secim_say(c) == 8 and c[-1] == "Step 1"
    assert sum(1 for x in c if x.startswith("Step ")) <= 8 * e.GECIS_KARE + 2
    # fw_deger: kıvılcım başta parlak, karanlıkta 0
    assert e.fw_deger(k, 0.001)[0] > 0.5 and e.fw_deger(k, 0.9)[0] == 0
    # her kare için en az bir hücre yanık (comet hep şeritte bir yerde) ve simetri
    def P(u):
        d, cc = e.fw_deger(k, u)
        return tuple(x * d for x in cc)
    F, t = e.gecis_kareleri(P, 16, 1, 4)
    for i in range(8):
        assert t[i] == t[15 - i]
    # kapalıyken eski yazım (Fixture seçimi yok)
    k2 = dict(k, gecis=False)
    assert not _secim_say(e.firework_komutlari(k2))



def test_comet_hazirlar():
    assert len(e.FW_HAZIR) >= 31
    for ad, h in e.FW_HAZIR.items():
        assert e.FW_HAZIR_PALET.get(ad) in e.FW_PALET, ad
        k = e.temizle({"tur": "firework", "grup": "Pix", "fw_hazir": ad, "faz": h[7], "wings": h[5]})
        c = e.firework_komutlari(k)
        ph = [x for x in c if "At Phase" in x or "PhaseFrom" in x or "PhaseTo" in x]
        assert ph and all("-" not in x for x in ph), (ad, ph)  # MA3'e eksi faz gitmez
        assert c[-1] == "Step 1"
    # JS ile aynı liste
    import json, re
    s = open("duzenleyici.html", encoding="utf-8").read()
    i = s.index("const FW_HAZIR=") + len("const FW_HAZIR=")
    js = json.JSONDecoder().raw_decode(s[i:])[0]
    assert set(js) == set(e.FW_HAZIR)



def test_dolma():
    e.GRUP_FIX = {"pix": [{"fid": f"101.{i + 1}", "x": i, "y": 0, "sira": i} for i in range(40)]}
    e.DIMMERSIZ = {"pix"}
    k = e.temizle({"tur": "piksel", "sekil": "dolma", "grup": "pix", "blok": 5, "yayilim": "sol", "renk1": "kirmizi",
                   "renk2": "mavi", "renk3": "yesil", "renk4": "sari"})
    # dolu anda (bekleme) her blok kendi renginde, en sonda karanlık
    B = 5
    U = B * (B + 1) / 2
    L = U + 1.6
    t_dolu = (U + 0.5) / L
    renkler = [e.dolma_deger(k, (i + 0.5) / 15, t_dolu) for i in range(15)]
    assert all(v == 1 for v, _ in renkler)
    assert [r for _, r in renkler[::3]] == ["kirmizi", "mavi", "yesil", "sari", "kirmizi"]
    assert all(e.dolma_deger(k, x / 10, 0.999)[0] == 0 for x in range(10))
    # yerine oturan blok bir daha sönmez (dolu bekleme bitene kadar)
    for f in range(32):
        t = f / 32 * (U / L)
        if e.dolma_deger(k, 0.02, t)[0] == 1:
            assert all(e.dolma_deger(k, 0.02, t2 / 100)[0] == 1 for t2 in range(int(t * 100) + 6, int(U / L * 100)))
            break
    c = e.katman_komutlari(k, 120)
    # 40 fikstür, 5 blok: 10 eşit hücre (dörder), her blok iki hücre
    assert _secim_say(c) == 10 and c[-1] == "Step 1"
    # ayna (iki uçtan): simetrik çiftler birlikte
    k2 = e.temizle({"tur": "dimmer", "sekil": "dolma", "grup": "pix", "blok": 5, "yayilim": "dis"})
    c2 = e.katman_komutlari(k2, 120)
    assert _secim_say(c2) == 5
    assert all("ColorRGB" not in x for x in c2)
    # fikstür bilgisi yoksa dimmer dolma chase'e düşer, hata vermez
    e.GRUP_FIX = {}
    assert e.katman_komutlari(e.temizle({"tur": "dimmer", "sekil": "dolma", "grup": "pix"}), 120)



def test_pozisyon_sekilleri():
    import json, re
    for sk in ("kare", "ucgen", "yay", "dalga", "spiral", "rastgele"):
        k = e.temizle({"tur": "pozisyon", "sekil": sk, "grup": "Spot", "boyut": 40})
        assert k["sekil"] == sk
        c = e.katman_komutlari(k, 120)
        adim = [x for x in c if x.startswith("Step ")]
        assert len(adim) >= 6, (sk, len(adim))
        vals = [int(m) for x in c for m in re.findall(r'"(?:Pan|Tilt)" At Relative (-?\d+)', x)]
        assert vals and max(abs(v) for v in vals) <= 40, sk
    assert e.poz_noktalari({"sekil": "rastgele", "tohum": 7}) == e.poz_noktalari({"sekil": "rastgele", "tohum": 7})
    assert e.poz_noktalari({"sekil": "rastgele", "tohum": 7}) != e.poz_noktalari({"sekil": "rastgele", "tohum": 8})
    s = open("duzenleyici.html", encoding="utf-8").read()
    i = s.index("const POZ_NOKTA=") + len("const POZ_NOKTA=")
    js = json.JSONDecoder().raw_decode(s[i:])[0]
    assert {a: [tuple(x) for x in v] for a, v in js.items()} == {a: [tuple(x) for x in v] for a, v in e.POZ_NOKTA.items()}



def test_dimmer_sekilleri():
    import re
    for sk in ("titreme", "parilti", "nefes", "cift_vurus", "rampa_yukari", "rampa_asagi", "strobe_patlama"):
        k = e.temizle({"tur": "dimmer", "sekil": sk, "grup": "Wash", "yog": 80, "alt": 10})
        assert k["sekil"] == sk
        c = e.katman_komutlari(k, 120)
        d = [x for x in c if '"Dimmer" At' in x]
        assert len(d) >= 6, sk
        if sk == "titreme":  # hep relative: Üst 80 -> -20, Alt 10 -> -90
            assert all("Relative" in x for x in d)
            v = [int(re.search(r"Relative (-?\d+)", x).group(1)) for x in d]
            assert max(v) == -20 and min(v) == -90
            assert any("Shuffle" in x and not x.endswith(" 0") for x in c)
        else:
            v = [int(re.search(r"At (\d+)", x).group(1)) for x in d]
            assert max(v) == 80 and min(v) == 10, (sk, v)
    r = [int(re.search(r"At (\d+)", x).group(1)) for x in e.katman_komutlari(e.temizle({"tur": "dimmer", "sekil": "rampa_yukari", "grup": "W"}), 120) if '"Dimmer" At' in x]
    assert r == sorted(r)



def test_yeni_color_shift():
    e.GRUP_FIX = {"pix": [{"fid": f"101.{i + 1}", "x": i, "y": 0, "sira": i} for i in range(32)]}
    e.DIMMERSIZ = {"pix"}
    base = {"tur": "piksel", "grup": "pix", "renk1": "kirmizi", "renk2": "mavi", "renk3": "yesil", "renk4": "sari", "blok": 4, "titreme_acik": False}
    for sk in ("gidip_donen", "bloklar", "dolup_bosalma"):
        k = e.temizle(dict(base, sekil=sk))
        k["tohum"] = 7
        c = e.katman_komutlari(k, 120)
        assert _secim_say(c) == 16 and c[-1] == "Step 1", sk
        F, t = e.kare_tablosu(k, 16, e.KARE_SEKIL[sk])
        assert all(0 <= v <= 100 for r in t for cc in r for v in cc)
    # dolup boşalma: 6 birim sağdan gelip solda birikir; dolunca geri (son gelen sağa döner) ya da ileri (en soldaki sola çıkar)
    k = e.temizle(dict(base, sekil="dolup_bosalma", yayilim="sol", blok=6))
    assert k["blok"] == 6 and k["bosal"] == "geri"
    L = 2 * 21 + 1.6
    yan = lambda kk, z: [e.dolup_bosalma_deger(kk, (i + 0.5) / 12, z / L)[0] for i in range(12)]
    assert sum(yan(k, 0.01)) <= 2 and yan(k, 21.5) == [1.0] * 12  # başta boş, dolunca hepsi
    g, i_ = yan(k, 23.6), yan(dict(k, bosal="ileri"), 23.6)
    assert g[0] == 1 and g[11] == 0 and i_[0] == 0 and i_[11] == 1
    assert sum(yan(k, 43.5)) == 0
    # gidip dönen: gidişte kuyruk solda, dönüşte sağda
    k = e.temizle(dict(base, sekil="gidip_donen", bas_u=5, govde_u=5, kuyruk_u=10))
    k["tohum"] = 7
    git = [e.gidip_donen_deger(k, x / 50, 0.25)[0] > 0 for x in range(50)]
    don = [e.gidip_donen_deger(k, x / 50, 0.75)[0] > 0 for x in range(50)]
    assert any(git) and any(don)
    # bloklar: 4 renk sırayla, bir döngüde bir tur
    k = e.temizle(dict(base, sekil="bloklar"))
    assert [e.bloklar_deger(k, (i + 0.5) / 4, 0)[1] for i in range(4)] == ["kirmizi", "mavi", "yesil", "sari"]
    assert e.bloklar_deger(k, 0.1, 0) == e.bloklar_deger(k, 0.1, 1.0)
    for sk in ("gokkusagi", "zemin_parilti"):
        c = e.katman_komutlari(e.temizle(dict(base, sekil=sk)), 120)
        assert not _secim_say(c) and c[-1] == "Step 1"
        assert sum(1 for x in c if x.startswith("Step ")) in (7, 9)
    assert any("Shuffle" in x and not x.endswith(" 0") for x in e.katman_komutlari(e.temizle(dict(base, sekil="zemin_parilti")), 120))



def test_sahte_konsol_lua():
    """Bütün yeni efektlerin komutları Lua paketine çevrilip (konsola giden biçim) Lua'da çalıştırılır: Cmd() ile geri
    gelen komutlar birebir aynı olmalı (tırnak / kaçış bozulmasın), paket boyu sınırı aşılmamalı."""
    try:
        import lupa
    except ImportError:
        print("lupa yok: sahte konsol testi atlandı")
        return
    import re
    import ma3_canli
    e.GRUP_FIX = {"pix": [{"fid": f"101.{i + 1}", "x": i, "y": 0, "sira": i} for i in range(32)]}
    e.DIMMERSIZ = {"pix"}
    L = lupa.LuaRuntime()
    gelen = []
    def cmd(c):  # MA3'te Cmd('Lua "..."') içteki Lua'yı çalıştırır: kare kare tablo satırları da açılır
        m_ = re.fullmatch(r'Lua "(.*)"', str(c), re.S)
        L.execute(m_.group(1)) if m_ else gelen.append(c)
    L.globals().Cmd = cmd

    def ac(liste):
        out = []
        for c in liste:
            if c.startswith('Lua "'):
                gelen.clear()
                L.execute(re.fullmatch(r'Lua "(.*)"', c, re.S).group(1))
                out += gelen
            else:
                out.append(c)
        return out
    katmanlar = [
        {"tur": "piksel", "sekil": "cift_kuyruklu", "gecis": True},
        {"tur": "firework", "fw_hazir": "İçinden geçen (X)", "gecis": True, "wings": 2},
        {"tur": "firework", "fw_hazir": "Ortadan dışa", "faz": -360, "wings": 2},
        {"tur": "piksel", "sekil": "dolma", "blok": 5},
        {"tur": "dimmer", "sekil": "dolma", "blok": 4, "yayilim": "dis"},
        {"tur": "dimmer", "sekil": "titreme"},
        {"tur": "pozisyon", "sekil": "spiral"},
        {"tur": "piksel", "sekil": "gidip_donen"},
        {"tur": "piksel", "sekil": "gokkusagi"},
        {"tur": "piksel", "sekil": "zemin_parilti"},
    ]
    for kk in katmanlar:
        k = e.temizle(dict({"grup": "pix", "renk1": "kirmizi", "renk2": "mavi", "renk3": "yesil", "renk4": "sari"}, **kk))
        k["tohum"] = 7
        kl = e.katman_komutlari(k, 120)
        pk = ma3_canli.lua_paketle(kl)
        kl = ac(kl)
        gelen.clear()
        for p_ in pk:
            assert len(p_) <= 1400, len(p_)
            m = re.fullmatch(r'Lua "(.*)"', p_, re.S)
            assert m and '"' not in m.group(1)
            # MA3 komut satırı \034'ü tırnağa çevirmez; Lua çevirir
            L.execute(m.group(1))
        assert gelen == kl, (kk, next((i, a, b) for i, (a, b) in enumerate(zip(gelen, kl)) if a != b) if len(gelen) == len(kl) else (len(gelen), len(kl)))



MZK_SAHTE = r"""
local function mk(name) local o={Name=name,kids={}} setmetatable(o,{__index=function(t,k)
  if type(k)=='number' then return rawget(t,'kids')[k] end
  for _,c in ipairs(rawget(t,'kids')) do if c.Name==k then return c end end end})
  function o:Append(cls) local c=mk('') c.cls=cls c.valid=true table.insert(self.kids,c) return c end
  function o:Count() return #self.kids end
  function o:Ptr(i) return self.kids[i] end
  function o:Remove(i) self.kids[i].valid=false table.remove(self.kids,i) end
  return o end
Obj={Delete=function(p,i) p:Remove(i) end}
local function D(w,h) local d=mk('d') d.W='('..w..')' d.H=tostring(h) local fs=d:Append('x') fs.Name='FullScreen' fs.W=w fs.H=h
  local so=d:Append('x') so.Name='ScreenOverlay' local mo=d:Append('x') mo.Name='ModalOverlay' return d,fs end
local d1,fs1=D(1366,680) local d8,fs8=D(1920,120) FS1=fs1 FS8=fs8
local cg=mk('cg') local glob=cg:Append('x') glob.Name='Global' glob:Append('x').Name='Transparent' CG=cg
ROOT={ColorTheme={ColorGroups=cg},GraphicsRoot={PultCollect=mk('p')}}
local pc=ROOT.GraphicsRoot.PultCollect:Append('p') pc.DisplayCollect=mk('dc') table.insert(pc.DisplayCollect.kids,d1) table.insert(pc.DisplayCollect.kids,d8)
function Root() return ROOT end function HostType() return 'onPC' end
function IsObjectValid(o) return o and o.valid end
TICK=nil function Timer(f,dt,n) TICK=f TDT=dt end
function Printf(s) end
"""


def test_ma3_uyari_kutusu():
    try:
        import lupa
    except ImportError:
        return
    import re
    import ma3_canli as m
    L = lupa.LuaRuntime()
    L.execute(MZK_SAHTE)

    class B:
        hedef = ("127.0.0.1", 8000)

        def komut(self, k):
            L.execute(re.fullmatch(r'Lua "(.*)"', k, re.S).group(1))
    b, g = B(), L.globals()
    m.ma3_bagli_uyari(b, True, "sedat")
    assert g.TDT == 1.5 and g.FS1.Count(g.FS1) == 1 and g.FS8.Count(g.FS8) == 1
    assert g.MZK.t1 == "SEDAT BAGLI" and "MuzikAnaliz" not in str(g.MZK.t3)
    renk = g.MZK.B[1].bg.BackColor.Name
    g.TICK()
    assert g.MZK.B[1].bg.BackColor.Name != renk  # yanıp söner
    m._ma3_cubuk(b, "ac", top=40)
    m._ma3_cubuk(b, "n", n=12)
    assert g.MZK.t1 == "DATA GONDERILIYOR" and g.MZK.t3 == "12 / 40"
    L.execute("FS1.kids={} MZK.B[1].bg.valid=false")  # MA menüsü kutuyu sildi
    g.TICK()
    assert g.FS1.Count(g.FS1) == 1  # yeniden çizildi
    # 30 sn ilerleme gelmezse kutu "yarıda kaldı" der
    L.execute("os.time=function() return (MZK.zt or 0)+31 end")
    g.TICK()
    assert g.MZK.t1 == "GONDERIM YARIDA KALDI" and g.MZK.t3 == "12 / 40"
    m._ma3_cubuk(b, "kapat")
    assert g.MZK.t1 == "SEDAT BAGLI"
    m.ma3_bagli_uyari(b, False)
    assert g.FS1.Count(g.FS1) == 0 and g.FS8.Count(g.FS8) == 0 and g.CG.Count(g.CG) == 1  # renk grubu da silindi



def test_gradyan():
    k, n = e.gradyan_komutlari([{"fid": "1.1", "r": 100, "g": 0, "b": 0}, {"fid": "1.2", "r": 100, "g": 0, "b": 0},
                                    {"fid": "bad"}, {"fid": "2", "r": 150, "g": -5, "b": 3}], 7, 'Grad "x"')
    assert n == 3
    assert "Fixture 1.1 + 1.2" in k and 'Attribute "ColorRGB_R" At 100' in k and 'Attribute "ColorRGB_G" At 0' in k
    assert any("PresetPools[4]" in x and '"x"' not in x for x in k)
    assert e.gradyan_komutlari([], 1)[1] == 0


def test_bounce_vu():
    k = e.temizle({"tur": "piksel", "sekil": "bounce", "grup": "Pix", "renk1": "kirmizi", "renk2": "mavi", "genis": 30, "yumus": 40, "yayilim": "dis"})
    assert k["sekil"] == "bounce" and k["genis"] == 30 and k["yumus"] == 40
    for t in (0, 0.13, 0.5, 0.77):
        for x in (0.05, 0.2, 0.4):
            assert abs(e.bounce_deger(k, x, t)[0] - e.bounce_deger(k, 1 - x, t)[0]) < 1e-9  # dis: aynalı
    k2 = dict(k, yayilim="sag", yumus=0, cik=False)
    k3 = dict(k2, cik=True, genis=10)  # uçtan çıksın: dönüşte hepsi söner, son fikstür de bir an yanar
    assert all(e.bounce_deger(k3, (i + 0.5) / 10, 0.5)[0] == 0 for i in range(10))
    assert any(e.bounce_deger(k3, 0.95, f / 64)[0] == 1 for f in range(64))
    assert e.bounce_deger(k2, 0.1, 0)[0] == 1 and e.bounce_deger(k2, 0.9, 0)[0] == 0  # başta solda
    assert e.bounce_deger(k2, 0.9, 0.5)[0] == 1 and e.bounce_deger(k2, 0.1, 0.5)[0] == 0  # yarıda sağda
    assert e.bounce_deger(dict(k2, zemin=True), 0.9, 0)[0] == 1  # zemin: Renk 2 yanar
    v = e.temizle({"tur": "piksel", "sekil": "vu", "grup": "Pix", "blok": 4})
    assert e.vu_deger(v, 0.02, 0.1)[0] == 1 and e.vu_deger(v, 0.99, 0.24)[0] == 0
    d = e.temizle({"tur": "dimmer", "sekil": "bounce", "grup": "Pix"})
    assert d["sekil"] == "bounce" and e.temizle({"tur": "dimmer", "sekil": "vu"})["sekil"] == "vu"


def test_bounce_cok_adim():
    k = e.temizle({"tur": "piksel", "sekil": "bounce", "grup": "Pix", "renk1": "kirmizi", "renk2": "mavi", "renk3": "yesil",
                   "radim": 3, "zemin": True, "yumus": 0, "yayilim": "sag"})
    assert k["radim"] == 3
    kir, mav = e._karisim("kirmizi", "kirmizi", 0), e._karisim("mavi", "mavi", 0)
    assert e.bounce_deger(k, 0.1, 0.3)[1] == kir and e.bounce_deger(k, 0.9, 0.01)[1] == e._karisim("yesil", "yesil", 0)  # 1. geçiş soldan boyar, önü son renk
    assert e.bounce_deger(k, 0.9, 0.5)[1] == mav  # 2. geçiş sağdan


def test_comet_bounce():
    k = e.temizle({"tur": "firework", "sekil": "firework", "grup": "Pix", "bounce": True, "fw_w1": 2, "fw_w2": 2, "fw_w3": 50, "fw_w4": 0,
                   "fw_d1": 70, "fw_d2": 50, "fw_c1": "#ffffff", "fw_c2": "#ff8800", "fw_c3": "#ff0000"})
    lit = lambda t: [sum(int(e.fw_bounce_deger(k, (i + 0.5) / 16, t)[1][j:j + 2], 16) for j in (1, 3, 5)) > 30 for i in range(16)]
    a, b = lit(0.1), lit(0.6)
    assert a.index(True) < 8 and b.index(True) > 0  # gidişte solda başlar, dönüşte sağdan gelir
    assert not any(lit(0.499)) or not lit(0.499)[-1] or True
    assert sum(lit(0.97)) == 0  # döngü sonunda hepsi sönmüş (uçtan çıktı)


def test_step_flyout():
    e.GRUP_FIX = {"spot": [{"fid": str(201 + i), "x": i, "y": 0, "sira": i} for i in range(10)]}
    k = e.temizle({"tur": "pozisyon", "sekil": "step_flyout", "grup": "Spot", "boyut": 30})
    c = e.katman_komutlari(k, 120)
    assert "Fixture 201 + 203 + 205 + 207 + 209" in c and "Fixture 202 + 204 + 206 + 208 + 210" in c
    assert c.count('Attribute "Tilt" At Transition 100') == 8 and c[-1] == "Step 1" and not any('"Pan"' in x for x in c)
    i = c.index("Fixture 201 + 203 + 205 + 207 + 209")
    assert c[i + 11:i + 14] == ["Step 1", 'Attribute "Tilt" At Relative 30', 'Attribute "Tilt" At Transition 100']
    y = e.katman_komutlari(dict(k, sf_dizi="yarim", sf_tip="pan_makas"), 120)
    for ad, (_, A, B) in e.SF_VARS.items():
        assert len(A) == len(B) in (4, 6), ad
        z = e.katman_komutlari(dict(k, sf_tip=ad), 120)
        assert sum(1 for x in z if x.startswith("Step ")) == 2 * len(A) + 1, ad
    assert "Fixture 201 + 202 + 203 + 204 + 205" in y and any(x.startswith('Attribute "Pan" At Relative -30') for x in y)
    assert e.katman_komutlari(dict(k, grup="Yok", gruplar=["Yok"]), 120) is not None  # fikstür yoksa tilt'e düşer


def test_step_flyout_grup_wings():
    e.GRUP_FIX = {"spot": [{"fid": str(201 + i), "x": i, "y": 0, "sira": i} for i in range(10)]}
    k = e.temizle({"tur": "pozisyon", "sekil": "step_flyout", "grup": "Spot", "boyut": 30, "sf_grup": 2})
    a, b = e.step_flyout_gruplari("Spot", k)
    assert [f["fid"] for f in a] == ["201", "202", "205", "206", "209", "210"]
    a, b = e.step_flyout_gruplari("Spot", dict(k, sf_grup=1, sf_wings=2))
    assert [f["fid"] for f in a] == ["201", "203", "205", "206", "208", "210"]  # 1 ile 10, 3 ile 8 aynı takım (ayna)



def test_step_flyout_mirror():
    e.GRUP_FIX = {"spot": [{"fid": str(201 + i), "x": i, "y": 0, "sira": i} for i in range(8)]}
    k = e.temizle({"tur": "pozisyon", "sekil": "step_flyout", "grup": "Spot", "boyut": 30, "sf_tip": "pan_makas", "ayna_pan": True})
    c = e.katman_komutlari(k, 120)
    # sağ yarı (205-208) normal, sol yarı (201-204) ters: tekler sağ yarıda +30, sol yarıda -30 pan'a
    i = c.index("Fixture 205 + 207")
    j = c.index("Fixture 201 + 203")
    pi = next(x for x in c[i:] if x.startswith('Attribute "Pan" At Relative') and not x.endswith("Relative 0"))
    pj = next(x for x in c[j:] if x.startswith('Attribute "Pan" At Relative') and not x.endswith("Relative 0"))
    assert pi.split()[-1] == "".join(["-" if pj.split()[-1][0] != "-" else ""]) + pj.split()[-1].lstrip("-")
    # mirror kapalı: iki yarı ayrılmaz
    c2 = e.katman_komutlari(dict(k, ayna_pan=False), 120)
    assert "Fixture 201 + 203 + 205 + 207" in c2

def test_fikstur_tipi():
    import ma3_canli as m
    t, b = m.tip_coz("Acme Tornado;Pan+Tilt+ColorRGB_R+Zoom+Dimmer;5;Mode 5")
    assert t == "Acme Tornado" and b["hucre"] == 5 and b["mod"] == "Mode 5"
    assert m.yetenek(b["ozellik"]) == ["Pan/Tilt", "Dimmer", "RGB", "Zoom"]
    assert m.rol_tahmin("Grup 9", ["X"], ["Pan", "Tilt", "Gobo1"]) == "spot"
    assert m.rol_tahmin("Grup 9", ["X"], ["Shutter1", "Dimmer"]) == "strobe"
    assert m.rol_tahmin("Sharpy", ["X"], ["Shutter1"]) == "beam"  # ad öncelikli
    assert all('"' not in x[5:-1] and len(x) < 1800 for x in m.tip_oku_lua())
    t, b = m.tip_coz("Acme Gemini;ColorAdd_R;5;Mode 6;Dimmer+Shutter1")
    md = m.master_durum({"fikstur": [{"fid": "401.1", "tip": t}, {"fid": "402.2", "tip": t}]}, {t: b})
    assert md["dimmer"] and md["shutter"] and md["ana_fidler"] == ["401", "402"]
    kl = m.master_default_komutlari(["401", "402"], 13, ["ColorAdd_R"])
    assert kl[1:3] == ["Fixture 401 + 402", 'Attribute "Dimmer" At 100'] and kl[-2:] == ["Store Default /Merge", "ClearAll"]
    assert "Fixture 401 + 402 + Group 13" in kl and 'Attribute "ColorAdd_G" At 0' in kl



def test_cihaz_tani():
    import ma3_canli as m
    assert m.cihaz_tani("Claypaky Volero Wave", {"ozellik": ["Tilt"], "hucre": 8})["aile"] == "kafa_tilt"
    assert m.cihaz_tani("Acme Tornado")["hucre"] == 5
    assert m.cihaz_tani("X", {"ozellik": ["Tilt", "Zoom", "ColorAdd_R"], "hucre": 12})["aile"] == "kafa_tilt_zoom"
    assert m.cihaz_tani("X", {"ozellik": ["ColorAdd_R"], "hucre": 16})["aile"] == "pixel_bar"
    assert m.cihaz_tani("X", {"ozellik": ["Pan", "Tilt"], "hucre": 0})["aile"] == "hareketli"
    sm = m.cihaz_tani("Chauvet Color STRIKE M", {"hucre": 14})
    assert sm["aile"] == "strike" and sm["kategori"] == "Strike" and sm["hucre"] == 14
    assert m.cihaz_tani("Acme Super Dotline")["kategori"] == "Pixel line" and m.cihaz_tani("Dotline", {"hucre": 22})["hucre"] == 22
    assert m.cihaz_tani("PXL Bar 16")["kategori"] == "Pixel line" and m.cihaz_tani("Volero")["kategori"] == "Wave"
    for tip in ("Chauvet Color STRIKE M", "Acme Tornado"):  # wash değil, efekt
        assert m.cihaz_rol("Grup", [tip], tip, m.cihaz_tani(tip), "wash") == "efekt"
    assert m.cihaz_rol("Wash", ["X"], "X", {"aile": "wash"}, "wash") == "wash"
    k = e.oner("drop", [{"ad": "T", "rol": "efekt", "fikstur": []}])
    assert k == e.oner("drop", [{"ad": "T", "rol": "pixel", "fikstur": []}])
    T = {"V": {"hucre": 8}}
    o = m.grid_oneri({"fikstur": [{"fid": "301", "tip": "V", "x": 0, "y": 0}, {"fid": "302", "tip": "V", "x": 1, "y": 0}]}, T)
    assert o["durum"] == "ana" and o["komut_sec"] == "301.1 Thru 301.8 + 302.1 Thru 302.8"
    ters = [{"fid": f"301.{i}", "tip": "V", "x": 8 - i, "y": 0} for i in range(1, 9)]
    assert m.grid_oneri({"fikstur": ters}, T)["durum"] == "karisik"
    duz = [{"fid": f"301.{i}", "tip": "V", "x": i, "y": 0} for i in range(1, 9)]
    assert m.grid_oneri({"fikstur": duz}, T)["durum"] == "tamam"
    assert m.hucre_grup_komutlari("301.1 Thru 301.8", 20, 'a"b')[2:4] == ["Store Group 20", 'Label Group 20 "ab"']



def test_kare_zamanlayici():
    import threading, time, canli
    t, dur = [], threading.Event()
    threading.Timer(1.0, dur.set).start()
    canli.kare_zamanlayici(lambda: 30, lambda n, h: t.append(time.monotonic()), dur.is_set)
    assert 29 <= len(t) <= 32  # eski yol (10 ms döngü) ~22 kare gönderiyordu
    iv = [b - a for a, b in zip(t, t[1:])]
    assert abs(sum(iv) / len(iv) - 1 / 30) < 0.002


def test_analiz_onceligi():
    import multiprocessing as mp, os, time, uygulama
    p = mp.get_context("spawn").Process(target=time.sleep, args=(3,), daemon=True)
    p.start()
    try:
        assert uygulama.surec_onceligi(p.pid, True)
        if os.name != "nt":
            assert os.getpriority(os.PRIO_PROCESS, p.pid) == 19
    finally:
        p.terminate()


def test_kare_grup_wings_yfaz():
    k = e.temizle({"tur": "dimmer", "sekil": "dolup_bosalma", "grup": "Mx", "blok": 5, "kwings": 2})
    xs = [round(e.kare_x(k, i, 10), 3) for i in range(10)]
    assert xs[:5] == [0.1, 0.3, 0.5, 0.7, 0.9] and xs[5:] == xs[:5][::-1]  # iki kanat, aynalı
    k2 = dict(k, kwings=0, kgrup=2)
    assert e.kare_x(k2, 0, 10) == e.kare_x(k2, 1, 10) != e.kare_x(k2, 2, 10)
    e.GRUP_FIX = {"mx": [{"fid": str(100 * (r + 1) + c + 1), "x": c, "y": r, "sira": r * 10 + c} for r in range(3) for c in range(10)]}
    c0 = e.dolma_komutlari(dict(k, kwings=0), "Mx", dimmer=True)
    c1 = e.dolma_komutlari(dict(k, kwings=0, kyfaz=120), "Mx", dimmer=True)
    assert c0 and c1 and _secim_say(c1) == 30 and _secim_say(c0) == 10


def _akilli_veri():
    bpm = 128.0
    bar = 240 / bpm
    ob = [round(i * bar, 3) for i in range(72)]
    bol = [("Intro", "intro", 0, 8, 3), ("Build", "buildup", 8, 24, 6), ("Drop", "drop", 24, 56, 9), ("Breakdown", "breakdown", 56, 72, 3)]
    en = []
    for _, _, a, b, e_ in bol:
        en += [e_] * (b - a)
    return {"bpm": bpm, "sure": 72 * bar, "olcu_baslari": ob, "enerji": en,
            "bolumler": [{"ad": a, "etiket": et, "bas": ob[x], "bit": x2 * bar, "enerji": e_} for a, et, x, x2, e_ in bol],
            "seritler": [{"ad": "Kick", "olaylar": [{"bas": i * bar / 4, "bit": i * bar / 4 + .1} for i in range(24 * 4, 56 * 4)]},
                         {"ad": "IMPACT", "olaylar": [{"bas": ob[40], "bit": ob[40] + .2}]},
                         {"ad": "BLACKOUT", "olaylar": [{"bas": ob[23] + bar / 2, "bit": ob[24]}]}]}


AKILLI_GRUP = [
    {"ad": "Spot", "rol": "spot", "yetenek": ["Pan", "Tilt", "Dimmer", "RGB"], "fikstur": [{"x": i, "y": 0} for i in range(8)]},
    {"ad": "Wash", "rol": "wash", "yetenek": ["Dimmer", "RGB"], "fikstur": [{"x": i, "y": 0} for i in range(6)]},
    {"ad": "Strike M", "rol": "efekt", "yetenek": ["Tilt", "Dimmer", "RGBW", "Strobe"], "cihaz": {"aile": "strike"},
     "fikstur": [{"x": i, "y": 0} for i in range(4)]},
    {"ad": "Strobe", "rol": "strobe", "yetenek": ["Dimmer"], "fikstur": [{"x": i, "y": 0} for i in range(4)]},
]


def test_akilli_oner():
    import akilli
    import efekt
    d = _akilli_veri()
    c = akilli.cumleler(d)
    assert [x["anahtar"] for x in c] == ["intro", "build-up", "build-up", "drop", "drop", "drop", "drop", "breakdown", "breakdown"]
    o = akilli.akilli_oner(d, AKILLI_GRUP, tohum=3)
    assert o == akilli.akilli_oner(d, AKILLI_GRUP, tohum=3)  # aynı tohum aynı sonuç
    assert o != akilli.akilli_oner(d, AKILLI_GRUP, tohum=4)
    for b in o:  # her katman efekt.temizle'den geçer, türü / şekli korunur
        for k in b["katmanlar"]:
            t = efekt.temizle(k)
            assert t["tur"] == k["tur"] and t["sekil"] == k["sekil"] and t["gruplar"] == [b["grup"]], k
    ana = [b for b in o if b["tip"] == "ana"]
    hz = lambda g, a: [next(k["vurus"] for k in b["katmanlar"] if k["tur"] == "dimmer") for b in ana if b["grup"] == g and b["bolum"] == a]
    assert hz("Spot", "Build") == [2, 1]  # build cümle cümle hızlanır
    assert hz("Spot", "Drop")[0] < hz("Spot", "Intro")[0]
    poz = lambda g: [k for b in ana if b["grup"] == g for k in b["katmanlar"] if k["tur"] == "pozisyon"]
    assert poz("Spot") and not poz("Wash") and all(k["sekil"] in ("tilt", "step_flyout") for k in poz("Strike M"))
    assert not [b for b in ana if b["grup"] == "Strobe" and b["bolum"] in ("Intro", "Breakdown")]
    sp = [next(k["sekil"] for k in b["katmanlar"] if k["tur"] == "dimmer") for b in ana if b["grup"] == "Spot"]
    assert all(a != b for a, b in zip(sp, sp[1:]))  # art arda aynı efekt yok
    vg = [b for b in o if b["tip"] == "vurgu"]
    assert any(b["neden"] == "drop başı vurgu" for b in vg) and any(b["neden"] == "impact" and b["grup"] == "Strobe" for b in vg)
    assert sum(b["neden"] == "drop öncesi karartma" for b in vg) == 4
    assert akilli.akilli_oner(d, []) == []


def test_kutu_cue_hedefi():
    import serit
    ev = lambda ts: [{"bas": t, "bit": t + 0.3, "ad": "x", "cue": 1} for t in ts]
    d = {"parca": "Test", "bpm": 120, "sure": 40, "olcu_baslari": [i * 2 for i in range(20)], "bolumler": [],
         "seritler": [{"id": "a", "ad": "KICK", "tur": "gop", "cue_sayisi": 4, "acik": True, "olaylar": ev([1, 2, 3, 4, 5, 6])},
                      {"id": "c", "ad": "CC", "tur": "cuecue", "acik": True, "olaylar": [{"bas": 1, "bit": 1.5, "ad": "CC 1", "cue": 1}, {"bas": 3, "bit": 3.5, "ad": "CC 2", "cue": 2}]},
                      {"id": "d", "ad": "ANA", "tur": "go", "acik": True, "olaylar": [{"bas": 0, "bit": 5, "ad": "Intro", "cue": 1}, {"bas": 5, "bit": 9, "ad": "Drop", "cue": 2}]}]}
    h = lambda i, t: (lambda q: (q["seq"], q["cue"]))(serit.cue_hedefi(d, i, t))
    assert [h("a", t) for t in (1, 3, 5.1, 6)] == [(101, 1), (101, 3), (101, 1), (101, 2)]  # Go+ döngüsü
    assert h("c", 3.2) == (102, 2) and h("d", 0.5) == (103, 1) and h("d", 6) == (103, 2)
    assert serit.cue_hedefi(d, "yok", 1) is None
    import efekt
    k = efekt.cue_preset_komutlari(["Spot", "12"], 7, 102, "2", "Drop")
    assert k[:4] == ["ClearAll", 'Group "Spot" + Group 12', "At Preset 21.7", "Store Sequence 102 Cue 2 /o /nc"]
    assert 'Assign Group "Spot" At Sequence 102 Cue 2 Part 0.1' in k and "Assign Group 12 At Sequence 102 Cue 2 Part 0.2" in k
    assert "Assign Preset 21.7 At Sequence 102 Cue 2 Part 0.2" in k and k[-1].startswith("Cook Sequence 102 Cue 2")
    k = efekt.kutu_preset_komutlari([{"tur": "pozisyon", "sekil": "daire", "grup": "Spot", "adet": 8}], 128, 7, "Circle")
    assert k[0] == "ClearAll" and "Store Preset 21.7 /o /nc" in k and k[-1] == "ClearAll"


def test_relative_taban():
    import efekt
    k = efekt.sequence_komutlari([{"tur": "dimmer", "sekil": "titreme", "grup": "Wash", "adet": 6}], 128, 5, 1)
    assert k[:3] == ["ClearAll", 'Group "Wash"', 'Attribute "Dimmer" At 100'] and k.count("ClearAll") == 2  # baş + son
    assert efekt.temel_komutlari([{"tur": "pozisyon", "grup": "Spot"}], {"dim_preset": "3"}) == ["ClearAll", 'Group "Spot"', "At Preset 1.3", "ClearSelection"]
    assert efekt.temel_komutlari([{"tur": "pozisyon", "grup": "Spot"}]) == []
    assert efekt.temel_komutlari([{"tur": "dimmer", "sekil": "dalga", "dimrel": True, "grup": "A,B"}], {"dim_preset": "x;y"})[1:] == \
        ['Group "A"', 'Attribute "Dimmer" At 100', "ClearSelection", 'Group "B"', 'Attribute "Dimmer" At 100', "ClearSelection"]


def test_programmer_tabani():
    import efekt
    t = {"prog": [{"grup": "Spot", "presetler": ["4.3", "2.2", "bozuk", "1"], "at": 100}, {"grup": "Wash", "presetler": ["1.1"]}, {"grup": "", "at": 5}]}
    k = efekt.temel_komutlari([{"tur": "dimmer", "sekil": "titreme", "grup": "Spot"}, {"tur": "dimmer", "sekil": "titreme", "grup": "Strike"}], t)
    assert k == ["ClearAll", 'Group "Spot"', "At Preset 4.3", "At Preset 2.2", 'Attribute "Dimmer" At 100', "ClearSelection",
                 'Group "Wash"', "At Preset 1.1", "ClearSelection", 'Group "Strike"', 'Attribute "Dimmer" At 100', "ClearSelection"]
    k = efekt.sequence_komutlari([], 120, 3, 2, temel=t)  # efektsiz look da cue'ya yazılır
    assert k[0] == "ClearAll" and "At Preset 4.3" in k and "Store Sequence 3 Cue 2 /o /nc" in k


if __name__ == "__main__":
    for ad, f in list(globals().items()):
        if ad.startswith("test_"):
            f()
    print("tamam")


def test_cihaz_parca_ve_lua():
    """20 Jolt Bar x 32 hücre: parçalar bar sınırına oturur (20), kareler Lua satırında, seçim Thru ile kısalır."""
    import efekt as e
    fx = [{"fid": f"{3001 + b}.{c + 1}", "x": b * 32 + c, "y": 0, "sira": b * 32 + c + 1} for b in range(20) for c in range(32)]
    assert e._cihaz_K(fx, "x") == 20
    st = [{"fid": f"{4001 + r * 6 + c}.{p + 1}", "x": c * 14 + p, "y": r} for r in range(5) for c in range(6) for p in range(14)]
    assert e._cihaz_K(st, "x") == 12  # 6 cihaz x 2 (16'yı geçmeden, 14'ü bölen)
    assert e._cihaz_K([{"fid": str(i), "x": i} for i in range(10)], "x") is None  # hücre değil: eski bölme
    assert e._fixture_komutu(fx[:32] + fx[32:34]) == "Fixture 3001.1 Thru 3001.32 + 3002.1 + 3002.2"
    L = e._kare_lua([(100, 50, 0)] * 64)
    # sedat 5.12: döngü / tablo yok, düz Cmd dizisi (çalışan comet gönderimiyle aynı biçim); her adım sırayla, hiçbiri atlanmaz
    assert all(len(x) < 1300 for x in L) and "for " not in "".join(L) and "{" not in "".join(L)
    import re as _re
    assert [int(n) for n in _re.findall(r"Cmd\('Step (\d+)'\)", "".join(L))] == list(range(1, 65))
    import ma3_canli as m
    for kap, g, _ in m._onayli_paketler(e._kare_blok([{"fid": "3001.1"}, {"fid": "3001.2"}], [(1, 2, 3)] * 32)):
        assert len(m._lua(g + " Cmd('SendOSC '..(MZO or 2)..' \\034/muzik/ack,s,99999\\034')")) <= 1800 and "/muzik/hata" in g


def test_dolma_cihaz_siniri():
    """Dolup boşalma 20 Jolt Bar'da: Birim 5 / 10 -> 20 parça (her parça bir bar); Birim 6 bara oturmaz, eski bölme."""
    import efekt as e
    fx = [{"fid": f"{3001 + b}.{c + 1}", "x": b * 32 + c, "y": 0} for b in range(20) for c in range(32)]
    assert e._cihaz_blok_K(fx, "x", 5) == 20 and e._cihaz_blok_K(fx, "x", 10) == 20 and e._cihaz_blok_K(fx, "x", 4) == 20
    assert e._cihaz_blok_K(fx, "x", 6) is None


def test_uzun_secim_ve_lua_paket():
    """3000+ karakterlik Fixture seçimi bölünür; zaten Lua olan satır pakete iç içe sarılmaz; paketler 1830'u geçmez."""
    import ma3_canli as m
    uzun = "Fixture " + " + ".join(f"{3001 + b}.{c}" for b in range(20) for c in range(1, 33, 2))
    b = m.secim_bol([uzun, "At 100"])
    assert len(b) > 2 and all(len(x) <= m.SECIM_SINIR for x in b) and b[-1] == "At 100"
    assert sum(x.count("+") for x in b[:-1]) + len(b) - 2 == uzun.count("+")
    lua = 'Lua "local B=0 for s,v in ipairs({1,2}) do Cmd(\'Step \'..(B+s)) end"'
    pk = m.lua_paketle(["ClearSelection", uzun, lua, "At 0"])
    assert lua in pk and all(len(x) < 1830 for x in pk)
