"""SFX: Flame / CO2 / Spark / Confetti (sedat 5.12, onaylı taslak efekt_makineleri_taslak2.png).

Kinetik gibi: group + fixture tipi seçilir, kanal rolleri tipten tahmin edilir (elle değişir), desen exe'de hesaplanır,
LIVE ile MA3 programmer'ına phaser olarak gider, beğenilince All preset'e kaydedilir.

Değerler cihazın kendi DMX değeridir (Attribute "x" At Absolute Decimal8 n): eşikler kılavuzlardan (kaynak/sfx_cihazlar_arastirma.md).
Safety / arm: profilde aralık (alt-üst). Şimdilik "exe yazsın (deneme)" açıkken aralığın ortası yazılır; release'te kapalı gelir.
Güvenlik: en uzun atış, iki atış arası en az süre, dönüş hızı exe'de; sınırı aşan desen yavaşlatılır ve uyarı verir.
"""
import math
import random
import re

TURLER = ("flame", "co2", "spark", "confetti")

# rol: safety (arm), ates (atış), sure (açılma süresi), aci (dönüş), hiz (dönüş hızı), yukseklik (spark), basinc, mod, yok
PROFILLER = {
    "genel": {"ad": "Genel (bilinmeyen cihaz)", "arm": [102, 153], "ates": 255, "kapali": 0},
    "explo_wave": {"ad": "Explo X2 Wave Flamer", "arm": [50, 200], "ates": 255, "sure": "x10ms", "aci": [-105, 105], "donus": 700, "en_az_ara": 0.2},
    "explo_power": {"ad": "Explo X2 Power Flame", "arm": [50, 200], "ates": 255, "sure": "power", "mod": 128, "en_az_ara": 1.0},
    "explo_gx2": {"ad": "Explo GX2 Gasprojector", "arm": None, "ates": 255, "sure": "gx2"},
    "gflame": {"ad": "Galaxis / Le Maitre G-Flame", "arm": [153, 204], "ates": 240, "kapali": 0, "sira": True, "en_uzun": 25.0},
    "flamaniac6": {"ad": "MagicFX Flamaniac (6 kanal)", "arm": [102, 153], "ates": 255, "aci_kanal": [-45, -22, 0, 22, 45], "en_az_ara": 0.3},
    "flamaniac2": {"ad": "MagicFX Flamaniac (2 kanal)", "arm": [102, 153],
                   "aci_deger": [(-45, 45), (-22, 90), (0, 141), (22, 192), (45, 236)], "en_az_ara": 0.3},
    "stageflame": {"ad": "MagicFX Stage Flame", "arm": [102, 153], "ates": 255},
    "flameblazer": {"ad": "MagicFX Flameblazer", "arm": [100, 154], "ates": 255, "en_uzun": 5.0},
    "circle": {"ad": "Dönerli flame (Circle / Çin tipi)", "arm": None, "ates": 255, "basinc": 255, "aci": [-105, 105], "donus": 600},
    "xf3600": {"ad": "X-F3600 dönerli (yarım tur)", "arm": [50, 200], "ates": 255, "sure": "x10ms", "aci": [-105, 105], "donus": 600, "en_uzun": 10.0},
    "psyco2": {"ad": "MagicFX PSYCO2JET", "arm": [100, 155], "ates": 255, "aci": [-90, 90], "donus": 300},
    "co2": {"ad": "CO2 jet (tek kanal)", "arm": None, "ates": 255, "en_uzun": 3.0, "en_az_ara": 5.0},
    "cryo_led": {"ad": "CryoFX CO2 LED Jet", "arm": None, "ates": 255, "en_uzun": 3.0, "en_az_ara": 5.0},
    "sparkular": {"ad": "Showven Sparkular", "arm": [240, 255], "yukseklik": True, "en_uzun": 30.0},
    "shotbase": {"ad": "MagicFX Shotbase (confetti)", "arm": [102, 153], "ates": 255, "tek_atim": True},
    "confetti": {"ad": "Confetti (tek kanal)", "arm": None, "ates": 255, "tek_atim": True},
}
TUR_PROFIL = {"flame": ["genel", "explo_wave", "explo_power", "explo_gx2", "gflame", "flamaniac6", "flamaniac2", "stageflame",
                        "flameblazer", "circle", "xf3600"],
              "co2": ["co2", "psyco2", "cryo_led", "genel"], "spark": ["sparkular", "genel"], "confetti": ["shotbase", "confetti", "genel"]}

ZAMAN = {"yarim": 0.5, "vurus": 1.0, "iki": 2.0, "bar": 4.0, "iki_bar": 8.0}  # bir slot kaç vuruş


def rol_tahmin(ad):
    a = str(ad or "").lower()
    if re.search(r"safety|enable|arm|mode|lock|kilit", a):
        return "safety"
    if re.search(r"press|basin", a):
        return "basinc"
    if re.search(r"time|durat|open|sure", a):
        return "sure"
    if re.search(r"pan|angle|tilt|rot|aci", a):
        return "aci"
    if re.search(r"speed|hiz", a):
        return "hiz"
    if re.search(r"height|fountain|yuksek", a):
        return "yukseklik"
    if re.search(r"prog|sequence|preset|macro|color|red|green|blue|dim", a):
        return "yok"
    if re.search(r"fire|ignit|flame|valve|shot|output|co2|fog|spark|effect|confetti|ates|control", a):
        return "ates"
    return "yok"


def _kanal_aci(es):
    """Flamaniac 6 kanal gibi: rol 'ates:-45' -> {açı: kanal}."""
    out = {}
    for a, r in (es or {}).items():
        m = re.fullmatch(r"ates:(-?\d+(?:\.\d+)?)", str(r))
        if m:
            out[float(m.group(1))] = a
    return out


def _sira(n, desen, tohum=1):
    """Desen: her cihazın sırası (0..K-1) ve K."""
    if n <= 0:
        return [], 1
    if desen == "sagdan":
        return [n - 1 - i for i in range(n)], n
    if desen == "orta":  # ortadan dışa
        r = [abs(i - (n - 1) / 2) for i in range(n)]
        u = sorted(set(r))
        return [u.index(x) for x in r], len(u)
    if desen == "dis":  # dıştan içe
        r = [abs(i - (n - 1) / 2) for i in range(n)]
        u = sorted(set(r), reverse=True)
        return [u.index(x) for x in r], len(u)
    if desen == "tekcift":
        return [i % 2 for i in range(n)], min(2, n)
    if desen == "rastgele":
        ix = list(range(n))
        random.Random(int(tohum or 1)).shuffle(ix)
        r = [0] * n
        for k, i in enumerate(ix):
            r[i] = k
        return r, n
    return list(range(n)), n  # soldan


def slotlar(n, s):
    """Her slotta atan cihazlar (indeks listesi). dagilim: hepsi / tek / faz (0 thru 360, wings, group)."""
    d = s.get("dagilim") or "faz"
    if d == "hepsi":
        return [list(range(n))]
    if d == "tek":
        sec = sorted({int(i) for i in (s.get("tek") or []) if 0 <= int(i) < n}) or list(range(n))
        return [[i] for i in sec] if s.get("tek_sira") else [sec]
    r, K = _sira(n, s.get("desen") or "soldan", s.get("tohum"))
    wings = max(1, int(s.get("wings") or 1))
    grp = max(1, int(s.get("group") or 1))
    if wings > 1 and K > 1:  # kanatlar: her kanat aynı sırayı aynalı yapar
        w = math.ceil(K / wings)
        r = [(x % w) if (x // w) % 2 == 0 else (w - 1 - x % w) for x in r]
        K = w
    r = [x // grp for x in r]
    K = max(1, math.ceil(K / grp))
    f0, f1 = float(s.get("faz0") or 0), float(s.get("faz1") if s.get("faz1") is not None else 360)
    tur = max(1, round(abs(f1 - f0) / 360)) if abs(f1 - f0) >= 360 else 1
    S = max(1, math.ceil(K / tur))  # 0 thru 720: aynı anda iki dalga, slot sayısı yarıya iner
    out = [[] for _ in range(S)]
    for i in range(n):
        ph = (f0 + (f1 - f0) * (r[i] / K)) % 360 if K > 1 else 0.0
        out[int(round(ph / 360 * S)) % S].append(i)
    out = [L for L in out if L] or [[]]
    return [sorted(L) for L in out]


def _dmx_aci(p, aci):
    lo, hi = p.get("aci") or [-105, 105]
    aci = max(lo, min(hi, float(aci)))
    return int(round((aci - lo) / (hi - lo) * 255))


def _dmx_sure(p, sn):
    f = p.get("sure")
    if f == "x10ms":
        return max(1, min(254, int(round(sn * 100))))
    if f == "gx2":
        return max(11, min(200, int(round(sn * 50)) + 10))
    if f == "power":
        return max(0, min(255, int(round((sn - 0.5) / 2.0 * 255))))
    return None


def plan(cfg, bpm=120):
    """Desenin tek turu: slotlar, açı, süreler, uyarılar. Önizleme (pencere) ve MA3 komutları bunu kullanır."""
    p = PROFILLER.get(cfg.get("profil") or "genel", PROFILLER["genel"])
    s = cfg.get("desen") or {}
    G = cfg.get("guv") or {}
    fid = [str(x) for x in (cfg.get("sira") or [])]
    n = len(fid)
    uy = []
    if not n:
        return {"n": 0, "slotlar": [], "slot": 0, "atis": 0, "aci": [], "uyari": ["Group seç: cihazlar group'tan gelir"], "tur_sn": 0}
    S = slotlar(n, s)
    vur = 60.0 / max(30.0, float(bpm or 120))
    slot = ZAMAN.get(s.get("zaman") or "vurus", 1.0) * vur
    atis = float(s.get("sure") or 0.3)
    uzun = min(float(G.get("uzun") or 1.0), float(p.get("en_uzun") or 99))
    if atis > uzun:
        uy.append(f"atış {atis:.2f} sn yerine {uzun:.2f} sn (en uzun atış sınırı)")
        atis = uzun
    # dönerli: her slot bir açı (sırayla) ya da tarama
    acilar = [float(a) for a in (s.get("acilar") or [0])] or [0.0]
    donerli = bool(p.get("aci") or p.get("aci_kanal") or p.get("aci_deger"))
    aci = [acilar[k % len(acilar)] if donerli else 0.0 for k in range(len(S))]
    # her cihazın iki atışı arası: slot uzunluğu × (iki atışı arasındaki slot sayısı)
    ara_min = max(float(G.get("ara") or 0.5), float(p.get("en_az_ara") or 0))
    en_kisa = None
    dhiz = max(10.0, float(G.get("donus") or p.get("donus") or 360))  # °/sn
    for i in range(n):
        ks = [k for k, L in enumerate(S) if i in L]
        if not ks:
            continue
        if len(ks) == 1:
            ara_slot = len(S)
        else:
            ara_slot = min((ks[(j + 1) % len(ks)] - ks[j]) % len(S) or len(S) for j in range(len(ks)))
        if en_kisa is None or ara_slot < en_kisa:
            en_kisa = ara_slot
    gerek = slot
    if en_kisa:
        gerek = max(gerek, (ara_min + atis) / en_kisa)
    if donerli and len(set(aci)) > 1:  # bir sonraki açıya dönüş: atış bitince kalan sürede yetişmeli
        dmax = max(abs(aci[(k + 1) % len(aci)] - aci[k]) for k in range(len(aci)))
        gerek = max(gerek, atis + dmax / dhiz)
    if gerek > slot + 1e-6:
        uy.append(f"güvenlik: bir adım {slot:.2f} yerine {gerek:.2f} sn (atış arası en az {ara_min:.1f} sn" + (", dönüş" if donerli else "") + ")")
        slot = math.ceil(gerek * 100) / 100
    if atis > slot * 0.9:
        atis = round(slot * 0.9, 2)
    if p.get("tek_atim"):
        uy.append("tek atımlık: her top bir kez atar; LIVE / preset tekrar ettikçe yeniden ateşlemez, masada yeniden doldurulmalı")
    if len(S) > 24:
        uy.append(f"{len(S)} adım çok: ilk 24 adım yazılır")
        S, aci = S[:24], aci[:24]
    return {"n": n, "slotlar": S, "slot": round(slot, 3), "atis": round(atis, 3), "aci": aci, "uyari": uy,
            "tur_sn": round(slot * len(S), 3), "donerli": donerli, "profil": cfg.get("profil") or "genel"}


def _degerler(cfg, P, k, ates):
    """Slot k: atış adımı (ates=True) ya da ara adımı. Dönüş: {fid: {attribute: dmx}}."""
    p = PROFILLER.get(cfg.get("profil") or "genel", PROFILLER["genel"])
    es = cfg.get("es") or {}
    fid = [str(x) for x in cfg.get("sira") or []]
    s = cfg.get("desen") or {}
    yaz_safety = bool(cfg.get("exe_safety", True))
    arm = cfg.get("arm") or p.get("arm")
    kanal_aci = _kanal_aci(es)
    L = set(P["slotlar"][k]) if P["slotlar"] else set()
    sonraki = P["aci"][(k + 1) % len(P["aci"])] if P["aci"] else 0
    out = {}
    for i, f in enumerate(fid):
        v = {}
        atar = ates and i in L
        aci = P["aci"][k] if P["aci"] else 0.0
        for a, r in es.items():
            r = str(r)
            if r == "safety":
                if yaz_safety and arm:
                    v[a] = int(round((int(arm[0]) + int(arm[1])) / 2))
            elif r == "basinc":
                if yaz_safety:
                    v[a] = int(p.get("basinc") or 255)
            elif r == "mod":
                v[a] = int(p.get("mod") or 128)
            elif r == "hiz":
                v[a] = 255
            elif r == "sure":
                d = _dmx_sure(p, P["atis"])
                if d is not None:
                    v[a] = d
            elif r == "aci":
                # atışta o slotun açısı; arada bir sonrakine döner (yerine otursun)
                v[a] = _dmx_aci(p, aci if atar or s.get("donus_mod") == "tarama" else sonraki)
            elif r == "yukseklik":
                lv = max(1, min(10, int(s.get("yukseklik") or 5)))
                v[a] = 16 + 24 * (lv - 1) + 12 if atar else 0
            elif r == "ates":
                if p.get("aci_deger"):  # Flamaniac 2 kanal: değer açıyı seçer
                    yak = min(p["aci_deger"], key=lambda t: abs(t[0] - aci))
                    v[a] = yak[1] if atar else 0
                else:
                    v[a] = int(p.get("ates") or 255) if atar else int(p.get("kapali") or 0)
            elif r.startswith("ates:"):
                if kanal_aci:
                    yak = min(kanal_aci, key=lambda x: abs(x - aci))
                    v[a] = 255 if (atar and kanal_aci[yak] == a) else 0
        out[f] = v
    return out


def _deger_lua(deg, sinir=1400):
    """{fid: {attr: dmx}} -> Lua satırları (Attribute "x" At Absolute Decimal8 n)."""
    import ma3_canli as M
    satir = []
    for f, v in deg.items():
        if not v:
            continue
        ic = ",".join("{'" + a.replace("'", "") + "'," + str(int(x)) + "}" for a, x in v.items())
        satir.append("{'" + str(f).replace("'", "") + "',{" + ic + "}}")
    bas = "for _,x in ipairs({"
    son = ("}) do Cmd('Fixture '..x[1]) for _,y in ipairs(x[2]) do Cmd('Attribute \\034'..y[1]..'\\034 At Absolute Decimal8 '..y[2]) end "
           "Cmd('ClearSelection') end")
    out, j = [], 0
    while j < len(satir):
        n = len(satir) - j
        while n > 1 and len(bas + ",".join(satir[j:j + n]) + son) > sinir:
            n -= max(1, n // 5)
        out.append(M._lua(bas + ",".join(satir[j:j + n]) + son))
        j += n
    return out


def _secim(cfg):
    g = str(cfg.get("grup") or "").strip()
    if g.replace(".", "").isdigit():
        return f"Group {g}"
    return "Fixture " + " + ".join(str(f) for f in cfg.get("sira") or [])


def _hazir(cfg):
    if not cfg.get("sira"):
        raise ValueError("Group seç: cihazlar group'tan gelir")
    es = cfg.get("es") or {}
    if not any(str(r) == "ates" or str(r).startswith("ates:") or str(r) == "yukseklik" for r in es.values()):
        raise ValueError("Ateş kanalı eşlenmedi: Kanallar'da atış kanalını seç")


def programmer_komutlari(cfg, bpm=120, temiz=True):
    """LIVE: desen MA3 programmer'ına phaser olarak (her slot: atış adımı + ara adımı, Transition 0; Speed Hz bir tur).
    Tek slot (hepsi aynı anda) da iki adımdır: at / bekle."""
    _hazir(cfg)
    P = plan(cfg, bpm)
    s = cfg.get("desen") or {}
    out = ["ClearAll"] if temiz else ["ClearSelection"]
    sec = _secim(cfg)
    adlar = [a for a, r in (cfg.get("es") or {}).items() if str(r) != "yok"]
    if not adlar:
        raise ValueError("kanal eşlenmedi")
    adim = 0
    for k in range(len(P["slotlar"])):
        for ates in (True, False):
            adim += 1
            out.append(f"Step {adim}")
            out += _deger_lua(_degerler(cfg, P, k, ates))
    out.append(sec)
    tarama = s.get("donus_mod") == "tarama"
    for a in adlar:
        r = str((cfg.get("es") or {}).get(a))
        out.append(f'Attribute "{a}" At Transition {100 if (tarama and r == "aci") else 0}')
    # atış adımı atış süresi kadar, ara adımı slotun kalanı: Width ile (atış adımı payı)
    hz = 1.0 / max(0.05, P["tur_sn"])
    out += [f'Attribute "{a}" At Speed Hz {hz:.4f}' for a in adlar] + ["Step 1"]
    ozet = [f"programmer'da {adim} adımlı phaser · bir tur {P['tur_sn']:.2f} sn · atış {P['atis']:.2f} sn"] + P["uyari"]
    if not cfg.get("exe_safety", True):
        ozet.append("safety yazılmadı: masada arm aralığına sen getir")
    ozet.append("beğenince All preset'e kaydet ya da masada Store et")
    return out, ozet


def preset_komutlari(cfg, bpm=120, no=101, ad="", havuz=21):
    kl, ozet = programmer_komutlari(cfg, bpm)
    import ma3_canli as M
    a = M._ad_temiz(ad or ("SFX " + str(cfg.get("tur") or "")))[:30]
    kl.append(M._lua(f"local n={int(no)} local p=DataPool().PresetPools[{int(havuz)}] while p[n] do n=n+1 end "
                     f"Cmd('Store Preset {int(havuz)}.'..n..' /nc') Cmd('Label Preset {int(havuz)}.'..n..' \\034{a}\\034') "
                     f"Printf('MuzikAnaliz: SFX preset {int(havuz)}.'..n..' {a}')"))
    kl.append("ClearAll")
    return kl, ozet


def arm_komutlari(cfg, arm=True, no=None, havuz=21):
    """SFX ARM / DISARM: safety (ve basınç) kanalları; arm = aralığın ortası, disarm = 0. no verilirse All preset'e de."""
    import ma3_canli as M
    p = PROFILLER.get(cfg.get("profil") or "genel", PROFILLER["genel"])
    es = cfg.get("es") or {}
    r_ = cfg.get("arm") or p.get("arm")
    deg = {}
    for f in cfg.get("sira") or []:
        v = {}
        for a, r in es.items():
            if r == "safety":
                v[a] = int(round((int(r_[0]) + int(r_[1])) / 2)) if (arm and r_) else 0
            elif r == "basinc":
                v[a] = int(p.get("basinc") or 255) if arm else 0
            elif r == "ates" or str(r).startswith("ates:"):
                v[a] = 0  # arm/disarm anında ateş kesin kapalı (G-Flame: safety yükselirken ateş < 16 olmalı)
        if v:
            deg[str(f)] = v
    if not deg:
        raise ValueError("Safety kanalı eşlenmedi")
    out = ["ClearAll"] + _deger_lua(deg)
    if no:
        a = "SFX ARM" if arm else "SFX DISARM"
        out.append(M._lua(f"local n={int(no)} local p=DataPool().PresetPools[{int(havuz)}] while p[n] do n=n+1 end "
                          f"Cmd('Store Preset {int(havuz)}.'..n..' /nc') Cmd('Label Preset {int(havuz)}.'..n..' \\034{a}\\034')"))
        out.append("ClearAll")
    return out
