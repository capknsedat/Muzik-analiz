"""Efekt (phaser) yazıcı: düzenleyicideki Efekt panelinden gelen katmanları grandMA3 komutlarına çevirir.

Işık cue'lara yazılmaz. Komutlar konsolun PROGRAMMER'ına gider; kullanıcı istediği yere masadan
Store yapar ya da paneldeki "Preset'e kaydet" düğmesiyle preset havuzuna atar.

Bir katman:
  grup     konsoldaki grup adı ya da numarası ("Wash", "3"); virgülle birden fazla
  tur      dimmer | renk | pozisyon
  sekil    SEKILLER[tur] içinden
  yog/alt  dimmer üst / alt seviye (0-100)
  renk1..3 RGB tablosundaki renk adları
  boyut    pozisyon genliği (derece)
  faz      fikstürler arası faz yayılımı (0 = hepsi aynı anda, 360 = bir tam tur)
  yon      ileri | geri | ayna
  wings, blocks, groups   MAtricks (eksen: X ya da Y, konsoldaki selection grid'e göre)
  vurus    bir tam döngü kaç vuruş sürer (0.25 - 32); hız şarkının BPM'inden hesaplanır
"""
import math
import re

from efekt_hazir import HAZIR, RENK_CS

RGB = {
    "beyaz": (100, 100, 100), "kirmizi": (100, 0, 0), "turuncu": (100, 45, 0), "amber": (100, 65, 0),
    "sari": (100, 90, 0), "yesil": (0, 100, 20), "camgobegi": (0, 100, 100), "mavi": (0, 20, 100),
    "mor": (55, 0, 100), "magenta": (100, 0, 80), "pembe": (100, 30, 60), "siyah": (0, 0, 0),
}
RGB.update({k: tuple(v) for k, v in RENK_CS.items()})  # hazır paketin 60 rengi (İngilizce adlarıyla)

SEKILLER = {
    "dimmer": {
        "dalga": "Yumuşak dalga (alt ↔ üst)",
        "chase": "Chase (sırayla tek tek yanar)",
        "nabiz": "Nabız (vuruşta parlar, sönmez)",
        "flas": "Flaş (sert aç / kapa)",
        "havai": "Comet parıltısı (parlar, kuyruğu söner)",
        "kuyruk": "Uzun kuyruk (yavaş söner)",
        "sabit": "Sabit (efekt yok)",
        "dolma": "Dolma (bloklar kayıp üst üste dolar)",
        "titreme": "Titreme (relative -100 ↔ 0, ayrı sequence'a: altındaki dimmer'ı titretir)",
        "parilti": "Rastgele parıltı (fikstürler karışık sırayla parlar)",
        "nefes": "Nefes (yavaş açılır, tepede bekler, söner)",
        "cift_vurus": "Çift vuruş (iki kısa flaş, bekle)",
        "rampa_yukari": "Rampa yukarı (yavaş açılır, birden söner)",
        "rampa_asagi": "Rampa aşağı (birden yanar, yavaş söner)",
        "strobe_patlama": "Strobe patlaması (üç hızlı flaş, bekle)",
        "dolup_bosalma": "Dolup boşalma (tek tek gelip birikir, sonra çıkar)",
        "bounce": "Bounce (blok uçtan uca gider, geri seker)",
        "vu": "VU (müzik göstergesi gibi dolar, düşer)",
    },
    "renk": {
        "iki_renk": "İki renk arasında",
        "uc_renk": "Üç renk sırayla",
        "renk_chase": "Renk 1 koşar, gerisi Renk 2",
        "sabit": "Sabit renk",
    },
    "piksel": {
        "kuyruklu": "Color shift (baş, gövde, titreyen kuyruk)",
        "havai_fisek": "Color shift random (piksel line: rastgele yerlerde parlar, kıvılcımla söner)",
        "cift_kuyruklu": "Karşılıklı iki color shift (ortada buluşur ya da içinden geçer)",
        "dolma": "Dolma (bloklar kayıp üst üste dolar)",
        "gidip_donen": "Gidip dönen (comet uca gider, geri döner)",
        "bloklar": "Bloklar (renk blokları kayar)",
        "dolup_bosalma": "Dolup boşalma (birikir, sonra geri ya da ileri çıkar)",
        "gokkusagi": "Gökkuşağı akışı",
        "zemin_parilti": "Zemin + parıltı (Renk 1 zemin, Renk 2 rastgele parlar)",
        "bounce": "Bounce (renk bloğu uçtan uca gider, geri seker)",
        "vu": "VU (Renk 1 -> Renk 2 dolar, düşer, Renk 3 tepe noktası)",
    },
    "kombo": {"ozel": "Kombine (dimmer + renk + pozisyon)"},
    "firework": {"firework": "Comet (kıvılcım, ana, kuyruk)"},
    "adim": {"ozel": "Adım adım (phaser editörü gibi)"},
    "hazir": {k: v["ad"] for k, v in HAZIR.items()},
    "pozisyon": {
        "daire": "Daire",
        "sekiz": "Sekiz",
        "tilt": "Tilt (aşağı yukarı)",
        "pan": "Pan (sağa sola)",
        "fan": "Fan (açılır kapanır)",
        "kare": "Kare",
        "ucgen": "Üçgen",
        "yay": "Yay (sarkaç gibi kavis)",
        "dalga": "Dalga (sağa sola giderken iner çıkar)",
        "spiral": "Spiral (büyüyüp küçülen daire)",
        "rastgele": "Rastgele (tohuma göre noktalar)",
        "step_flyout": "Step flyout (hareket ederken yanar, durunca söner; tek / çift sırayla)",
    },
}

# Dalga şekli (adımlar arası geçiş). Her adıma ayrı yazılır: adımın Transition'ı o adımdan sonrakine geçişi belirler.
# Aynı efektin Snap ve Fade hali iki preset'e kaydedilip masada makroyla değiştirilebilir:
#   Assign Preset 4."Ad Fade" At Sequence "X" Cue 1 Part 0.*
FORMLAR = {
    "": "Şeklin kendi geçişi",
    "snap": "Snap (sert, Transition 0)",
    "fade": "Fade (doğrusal)",
    "sinus": "Sinüs (yumuşak, Accel/Decel)",
    "testere": "Testere (yavaş çıkar, sert düşer)",
}


def form_adim(form, i, n):
    """Bir adımın geçiş değerleri: [(özellik, değer)]. i: 1..n."""
    if form == "snap":
        return [("Transition", 0)]
    if form == "fade":
        return [("Transition", 100), ("Accel", 0), ("Decel", 0)]
    if form == "sinus":
        return [("Transition", 100), ("Accel", 50), ("Decel", 50)]
    if form == "testere":
        return [("Transition", 0 if i == n else 100), ("Accel", 0), ("Decel", 0)]
    return []


PRESET_HAVUZ = {"dimmer": 1, "pozisyon": 2, "renk": 4, "piksel": 1, "beam": 21, "hazir": 21}
HAZIR_HAVUZ = {"dim": 1, "mov": 2, "col": 4, "beam": 21, "mix": 21}

# Bölüme göre öneri: (bölüm anahtarı) -> katmanlar. Kullanıcı panelde değiştirir.
ONERILER = {
    "intro": [{"tur": "dimmer", "sekil": "dalga", "yog": 60, "alt": 15, "vurus": 8, "faz": 360},
              {"tur": "renk", "sekil": "sabit", "renk1": "mavi"}],
    "verse": [{"tur": "dimmer", "sekil": "dalga", "yog": 75, "alt": 25, "vurus": 4, "faz": 360},
              {"tur": "renk", "sekil": "iki_renk", "renk1": "kirmizi", "renk2": "turuncu", "vurus": 16, "faz": 180}],
    "groove": [{"tur": "dimmer", "sekil": "nabiz", "yog": 85, "alt": 35, "vurus": 1, "faz": 0},
               {"tur": "renk", "sekil": "iki_renk", "renk1": "magenta", "renk2": "turuncu", "vurus": 8, "faz": 180}],
    "build-up": [{"tur": "dimmer", "sekil": "chase", "yog": 100, "alt": 0, "vurus": 1, "faz": 360},
                 {"tur": "renk", "sekil": "sabit", "renk1": "beyaz"}],
    "drop": [{"tur": "dimmer", "sekil": "flas", "yog": 100, "alt": 0, "vurus": 0.5, "faz": 0},
             {"tur": "renk", "sekil": "renk_chase", "renk1": "beyaz", "renk2": "kirmizi", "vurus": 2, "faz": 360},
             {"tur": "pozisyon", "sekil": "fan", "boyut": 35, "vurus": 2, "faz": 180, "yon": "ayna"}],
    "nakarat": [{"tur": "dimmer", "sekil": "havai", "yog": 100, "alt": 0, "vurus": 2, "faz": 360},
                {"tur": "renk", "sekil": "iki_renk", "renk1": "magenta", "renk2": "camgobegi", "vurus": 4, "faz": 180},
                {"tur": "pozisyon", "sekil": "daire", "boyut": 30, "vurus": 4, "faz": 360}],
    "breakdown": [{"tur": "dimmer", "sekil": "kuyruk", "yog": 50, "alt": 10, "vurus": 8, "faz": 360},
                  {"tur": "renk", "sekil": "sabit", "renk1": "amber"},
                  {"tur": "pozisyon", "sekil": "daire", "boyut": 15, "vurus": 16, "faz": 360}],
    "outro": [{"tur": "dimmer", "sekil": "dalga", "yog": 40, "alt": 5, "vurus": 16, "faz": 360},
              {"tur": "renk", "sekil": "sabit", "renk1": "mavi"}],
}


def oneri(bolum_ad):
    """Bölüm adından ("drop 2 (nakarat)") öneri katmanları."""
    a = (bolum_ad or "").lower()
    for k in ("build-up", "breakdown", "drop", "nakarat", "groove", "verse", "intro", "outro"):
        if a.startswith(k) or k in a.split(" (")[0]:
            return [dict(x) for x in ONERILER[k]]
    return [dict(x) for x in ONERILER["verse"]]


def _sayi(v, vars_, lo, hi):
    try:
        v = float(v)
    except (TypeError, ValueError):
        v = vars_
    return max(lo, min(hi, v))


def _grup_komutu(g):
    g = str(g).strip().replace('"', "")
    if not g:
        return None
    if g.lower() in MVR_GRUP:
        return _fixture_komutu(MVR_GRUP[g.lower()])
    if g.replace(".", "").isdigit():
        return f"Group {g}"
    return f'Group "{g}"'


def _adim(n):
    return f"Step {n}"


def _hex(ad):
    return isinstance(ad, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", ad) is not None


def _preset(ad):
    """Konsoldaki preset: 'P4.12' (renk havuzu 4, preset 12)."""
    return isinstance(ad, str) and re.fullmatch(r"P\d{1,2}\.\d{1,4}", ad) is not None


def _renk_gecerli(ad):
    return ad in RGB or _hex(ad) or _preset(ad)


def renk_degeri(ad):
    """Hazır renk adı ya da renk seçiciden '#rrggbb' -> (R, G, B) 0-100."""
    if _hex(ad):
        return tuple(round(int(ad[i:i + 2], 16) / 2.55) for i in (1, 3, 5))
    return RGB.get(ad, RGB["beyaz"])


# Dimmer kanalı olmayan (sade RGB) grupların no / adları: konsoldan grup çekilince uygulama doldurur
DIMMERSIZ = set()
MVR_GRUP = {}  # MVR'den okunan rig: grup adı/no -> fikstürler (konsolda grup yok, Fixture listesiyle seçilir)


# Konsoldan çekilen grupların fikstürleri (mirror için): {grup no / ad (küçük harf): [{x, y, fid, sira}]}
GRUP_FIX = {}
UYARI = []  # son komutlar() çağrısında fikstür bilgisi olmadığı için yedek şekle düşen katmanlar (kullanıcıya gösterilir)

SEKIL_AD = {"dolma": "Dolma", "bounce": "Bounce", "vu": "VU", "dolup_bosalma": "Dolup boşalma", "bloklar": "Bloklar",
            "gidip_donen": "Gidip dönen", "fw_bounce": "Bounce", "step_flyout": "Step flyout", "cift_kuyruklu": "İçinden geçen"}


def _fid_yok(k, g, yedek):
    """Kare kare efekt grubun fikstür numaraları (FID) olmadan yazılamadı: sessizce yedeğe düşmesin, uyarı kalsın."""
    ad = SEKIL_AD.get(k.get("sekil"), str(k.get("sekil")))
    n = len(GRUP_FIX.get(str(g).strip().replace('"', "").lower(), []))
    neden = "grup MA3'ten okunmamış" if not n else "gruptaki fikstürlerin numarası (FID) okunamadı"
    m = f"{ad} \"{str(g).strip()}\" grubunda yazılamadı ({neden}), yerine {yedek} gitti. MA3'ten al ile grupları yeniden çek."
    if m not in UYARI:
        UYARI.append(m)


def ayna_yarilar(g, eksen):
    """Grubu iki yarıya ayırır: (normal, ters). Her yarı ortadan dışa doğru sıralı (faz iki yanda aynı gitsin).
    Tek sayıda fikstürde ortadaki normal yarıya girer. Fikstür bilgisi yoksa None."""
    fx = [f for f in GRUP_FIX.get(str(g).strip().replace('"', "").lower(), []) if str(f.get("fid") or "").strip()]
    if len(fx) < 2:
        return None
    if eksen == "tekcift":
        sira = sorted(fx, key=lambda f: int(f.get("sira") or 0))
        return [f for i, f in enumerate(sira) if i % 2 == 0], [f for i, f in enumerate(sira) if i % 2 == 1]
    a = "y" if eksen == "y" else "x"
    vs = [float(f.get(a) or 0) for f in fx]
    orta = (min(vs) + max(vs)) / 2
    normal = sorted([f for f in fx if float(f.get(a) or 0) >= orta], key=lambda f: float(f.get(a) or 0))
    ters = sorted([f for f in fx if float(f.get(a) or 0) < orta], key=lambda f: -float(f.get(a) or 0))
    if not ters:
        return None
    return normal, ters


# Konsoldan okunan fikstür tipleri: {tip: {"hucre_oz": [...], "ana_oz": [...], "hucre": n}} (rig okununca uygulama doldurur)
TIP_OZ = {}
POZ_OZ = {"Pan", "Tilt"}


def ana_yonlendir(g, ozler=POZ_OZ):
    """Hücre grubunda (301.1, 301.2...) istenen özellik hücrede yok, ana cihazda varsa (pan / tilt gövdede) ana cihazlar.
    Dönüş: ana fikstür listesi [{fid, x, y, sira}] (hücrelerin ortalama yerinde) ya da None (yönlendirme gerekmez)."""
    fx = [f for f in GRUP_FIX.get(str(g).strip().replace('"', "").lower(), []) if "." in str(f.get("fid") or "")]
    if not fx:
        return None
    ana = {}
    for f in fx:
        b = TIP_OZ.get(f.get("tip")) or {}
        hc, an = set(b.get("hucre_oz") or []), set(b.get("ana_oz") or [])
        if not (an & ozler) or (hc & ozler):
            return None
        a = str(f["fid"]).split(".")[0]
        ana.setdefault(a, []).append(f)
    out = []
    for i, (a, l) in enumerate(ana.items(), 1):
        out.append({"fid": a, "x": sum(float(f.get("x") or 0) for f in l) / len(l), "y": sum(float(f.get("y") or 0) for f in l) / len(l),
                    "sira": i, "tip": l[0].get("tip")})
    return out


def _fixture_komutu(fx):
    """Fixture seçimi; aynı cihazın art arda gelen hücreleri 'a.1 Thru a.32' diye kısalır (640 hücrelik satır kısalsın)."""
    ids = [str(f["fid"]).strip() for f in fx]
    out, i = [], 0
    while i < len(ids):
        a, _, b = ids[i].partition(".")
        j = i
        if b.isdigit():
            while j + 1 < len(ids):
                a2, _, b2 = ids[j + 1].partition(".")
                if a2 != a or not b2.isdigit() or int(b2) != int(ids[j].partition(".")[2]) + 1:
                    break
                j += 1
        out.append(ids[i] if j - i < 2 else f"{ids[i]} Thru {ids[j]}")
        if j - i == 1:
            out.append(ids[j])
        i = j + 1
    return "Fixture " + " + ".join(out)


def _kare_blok(fx, satir, dimmer=False, dimsiz=True):
    """Bir hücre grubunun seçimi + kare kare adımları. Seçim kısa ise her Lua satırının içine konur (ClearSelection +
    Fixture ... aynı satırda): Lua satırı konsolda öbür komutlardan ayrı paket olarak gidiyor; seçim ayrı pakette kalırsa
    sıra karışıp adımlar yanlış / hiçbir hücreye yazılmayabiliyor (sedat: bounce / içinden geçen konsolda simsiyah)."""
    sec = _fixture_komutu(fx)
    if len(sec) <= 500:
        on = "Cmd('ClearSelection') Cmd('" + sec.replace("\\", "\\\\").replace("'", "\\'").replace('"', "\\034") + "') "
        return _kare_lua(satir, dimmer=dimmer, dimsiz=dimsiz, sinir=1200 - len(on), on=on)
    return ["ClearSelection", sec] + _kare_lua(satir, dimmer=dimmer, dimsiz=dimsiz)


def _kare_lua(satir, dimmer=False, dimsiz=True, sinir=1200, on=""):
    """Bir hücrenin kare kare değerleri Lua satırlarına: her satır düz Cmd('Step n') Cmd('Attribute ... At v') dizisi
    (çalışan comet / color shift gönderimiyle aynı biçim). sedat 5.12: for döngüsü + tablo ({...}, '..') olan eski
    biçimde bounce / içinden geçen konsolda simsiyah kalıyordu; döngüsüz yazım. satir: dimmer ise [d...], değilse [(r,g,b)...]."""
    q = lambda a: "\\034" + a + "\\034"
    def adim(n, v):
        if dimmer:
            return f"Cmd('Step {n}') Cmd('Attribute {q('Dimmer')} At {v:g}')" if isinstance(v, (int, float)) else \
                f"Cmd('Step {n}') Cmd('Attribute {q('Dimmer')} At {v}')"
        return (f"Cmd('Step {n}')" + ("" if dimsiz else f" Cmd('Attribute {q('Dimmer')} At 100')")
                + "".join(f" Cmd('Attribute {q(a)} At {x:g}')" for a, x in zip(("ColorRGB_R", "ColorRGB_G", "ColorRGB_B"), v)))
    out, parca = [], []
    def yaz():
        if parca:
            out.append(f'Lua "{on}{" ".join(parca)}"')
    for n, v in enumerate(satir, 1):
        o = adim(n, v)
        if parca and len(on) + sum(len(x) + 1 for x in parca) + len(o) + 10 > sinir:
            yaz()
            parca = []
        parca.append(o)
    yaz()
    return out


def dimmersiz_mi(g):
    return str(g).strip().replace('"', "").lower() in DIMMERSIZ


def _parlak_rgb(v, ad, dimsiz):
    """Dimmer + renk. Grupta Dimmer kanalı yoksa parlaklık renge işlenir (preset rengi ölçeklenemez, Dimmer'a yazılır)."""
    if not dimsiz or _preset(ad):
        return [f'Attribute "Dimmer" At {v}'] + _rgb(ad)
    f = max(0, min(100, float(v))) / 100
    r, g, b = renk_degeri(ad)
    return [f'Attribute "ColorRGB_R" At {round(r * f)}', f'Attribute "ColorRGB_G" At {round(g * f)}',
            f'Attribute "ColorRGB_B" At {round(b * f)}']


def _parlak_aralik(alt, ust, ad, dimsiz):
    """Dimmer + renk, parlaklık seçime "alt Thru ust" dağılır (titreme). Dimmer yoksa renk ölçeklenip dağılır."""
    if not dimsiz or _preset(ad):
        return [f'Attribute "Dimmer" At {alt} Thru {ust}'] + _rgb(ad)
    r, g, b = renk_degeri(ad)
    return [f'Attribute "ColorRGB_{c}" At {round(v * alt / 100)} Thru {round(v * ust / 100)}' for c, v in zip("RGB", (r, g, b))]


def _rgb(ad):
    if _preset(ad):
        return [f"At Preset {ad[1:]}"]
    r, g, b = renk_degeri(ad)
    return [f'Attribute "ColorRGB_R" At {r}', f'Attribute "ColorRGB_G" At {g}', f'Attribute "ColorRGB_B" At {b}']


def temizle(k):
    """Panelden gelen katmanı güvenli değerlere çeker."""
    tur = k.get("tur") if k.get("tur") in SEKILLER else "dimmer"
    sekil = k.get("sekil") if k.get("sekil") in SEKILLER[tur] else next(iter(SEKILLER[tur]))
    gruplar = [x for x in (str(k.get("grup") or "").split(",")) if x.strip()][:16]
    return {
        "tur": tur, "sekil": sekil, "gruplar": gruplar,
        "yog": int(_sayi(k.get("yog"), 100, 0, 100)), "alt": int(_sayi(k.get("alt"), 0, 0, 100)),
        "renk1": k.get("renk1") if _renk_gecerli(k.get("renk1")) else "beyaz",
        "renk2": k.get("renk2") if _renk_gecerli(k.get("renk2")) else "kirmizi",
        "renk3": k.get("renk3") if _renk_gecerli(k.get("renk3")) else ("turuncu" if tur == "piksel" else "mavi"),
        "boyut": int(_sayi(k.get("boyut"), 30, 1, 90)),
        "faz": int(_sayi(k.get("faz"), 360, -1440 if k.get("tur") == "firework" else 0, 1440)),  # comet: eksi = ters yön
        "faz0": int(_sayi(k.get("faz0"), 0, -1440 if k.get("tur") == "piksel" else -720, 1440 if k.get("tur") == "piksel" else 720)),
        # comet: faz sonu (Phase faz0 Thru faz1, ör. 0 thru 360); boşsa 360 x tekrar
        "faz1": None if k.get("faz1") in (None, "") else int(_sayi(k.get("faz1"), 360, -1440, 1440)),
        "yon": k.get("yon") if k.get("yon") in ("ileri", "geri", "ayna") else "ileri",
        "yayilim": k.get("yayilim") if k.get("yayilim") in YAYILIM else
                   {"geri": "sol", "ayna": "dis"}.get(k.get("yon"), "sag"),
        "yon2d": k.get("yon2d") if k.get("yon2d") in YON2D else "",
        "wings": int(_sayi(k.get("wings"), 0, 0, 8)), "blocks": int(_sayi(k.get("blocks"), 0, 0, 8)),
        "groups": int(_sayi(k.get("groups"), 0, 0, 8)),
        "vurus": _sayi(k.get("vurus"), 1, 0.125, 32),
        "eksen": "Y" if k.get("eksen") == "Y" else "X",
        "acik": k.get("acik", True) is not False,
        # piksel efektleri
        "adim": int(_sayi(k.get("adim"), 24, 6, 48)),
        "renk4": k.get("renk4") if _renk_gecerli(k.get("renk4")) else "kirmizi",
        "uzunluk": int(_sayi(k.get("uzunluk"), 50, 10, 100)),
        "govde": int(_sayi(k.get("govde"), 20, 0, 80)),
        # Kuyruklu yıldızın parçaları, döngünün yüzdesi olarak (panelde sürüklenen çubuk). Yoksa eski uzunluk/gövde'den.
        "bas_u": _sayi(k.get("bas_u"), 5, 1, 50),
        "govde_u": _sayi(k.get("govde_u"), _sayi(k.get("uzunluk"), 50, 10, 100) * _sayi(k.get("govde"), 20, 0, 80) / 100, 0, 90),
        "kuyruk_u": _sayi(k.get("kuyruk_u"), _sayi(k.get("uzunluk"), 50, 10, 100) * (1 - _sayi(k.get("govde"), 20, 0, 80) / 100) - 5, 1, 95),
        # Titreme kutusu kapalıysa kuyruk düz söner (titreme 0)
        "titreme": int(_sayi(k.get("titreme"), 60, 0, 100)) if k.get("titreme_acik", True) is not False else 0,
        "rastgele": k.get("rastgele", True) is not False,
        # Color shift renk başına (1 baş, 2 gövde, 3 kuyruk başı, 4 kuyruk ucu) titreme % ve geçiş şekli; kuyruk_ort: kuyruğun ne kadarı renk 3
        **{f"tit{n}": _tit(k, n) for n in (1, 2, 3, 4)},
        **{f"gec{n}": k.get(f"gec{n}") if k.get(f"gec{n}") in ("snap", "lineer", "sine") else ("lineer" if n == 4 else "snap") for n in (1, 2, 3, 4)},
        "kuyruk_ort": _sayi(k.get("kuyruk_ort"), 0.5, 0.05, 0.95),
        # kuyruğun ucundaki parlaklık % (60 = eskisi gibi hafif söner; düşük = sönük uç, 95 = sönmez)
        "uc_parlak": _sayi(k.get("uc_parlak"), 60, 0, 95),
        # renk başına yön (Color shift): "" yok, sol / sag (renk kendi boyu kadar o yöne kayar), git (gidip gelir)
        **{f"yon{n}": k.get(f"yon{n}") if k.get(f"yon{n}") in ("sol", "sag", "git") else "" for n in (1, 2, 3, 4)},
        "tekrar": int(_sayi(k.get("tekrar"), 1, 1, 8)),
        # Karşılıklı color shift: iki comet ortada sönmesin, birbirinin içinden geçip karşı uca gitsin (kare kare hesaplanır)
        "gecis": k.get("gecis") is True,
        # Comet bounce: tek yöne gider, uçtan çıkar, sonra geri döner (kare kare)
        "bounce": k.get("bounce") is True,
        # Dolma efekti: şerit kaç bloğa bölünür (5 m piksel = 5 blok)
        "blok": int(_sayi(k.get("blok"), 6 if k.get("sekil") == "dolup_bosalma" else 4, 1, 16)),
        # Bounce: blok genişliği (% şerit) ve kenar yumuşaklığı; zemin: blok dışı Renk 2 (yoksa karanlık)
        "genis": int(_sayi(k.get("genis"), 25, 5, 100)),
        "yumus": int(_sayi(k.get("yumus"), 30, 0, 100)),
        "zemin": k.get("zemin") is True,
        # Bounce renk adımı: 2-4 ise döngü o kadar geçişe bölünür, her geçiş sıradaki renkle (Renk 1-4), yön her geçişte döner
        "radim": int(_sayi(k.get("radim"), 1, 1, 4)),
        # Bounce / VU: uçtan çıksın (son fikstürde tamamen söner, sonra geri döner); kapalıysa sondakinde sönmeden seker
        "cik": k.get("cik") is not False,
        # Dolup boşalma: geri (geldiği yere döner) / ileri (gittiği yönde çıkar)
        "bosal": "ileri" if k.get("bosal") == "ileri" else "geri",
        "dstrobe": k.get("dstrobe") if k.get("dstrobe") in ("renk", "beyaz") else "",  # dolup boşalma: yolda strobe
        # kare kare efektlerde (dolma, bounce, VU, dolup boşalma, gidip dönen, bloklar, comet bounce) Grup / Wings / Y faz
        "kgrup": int(_sayi(k.get("kgrup"), 1, 1, 8)), "kwings": int(_sayi(k.get("kwings"), 0, 0, 8)),
        "kyfaz": _sayi(k.get("kyfaz"), 0, -360, 360),
        # Step flyout: varyasyon (SF_VARS) ve dizilim (tek-çift / sol-sağ yarı)
        "sf_tip": k.get("sf_tip") if k.get("sf_tip") in SF_VARS else "yukari_asagi",
        "sf_dizi": "yarim" if k.get("sf_dizi") == "yarim" else "tekcift",
        "sf_grup": int(_sayi(k.get("sf_grup"), 1, 1, 8)),     # kaç fikstür birlikte (Group): 2 = 1-2 / 3-4 / 5-6 ...
        "sf_wings": int(_sayi(k.get("sf_wings"), 0, 0, 2)),   # 2: sağ yarı sol yarının aynası (1 ile 10, 2 ile 9 birlikte)
        "kayma": int(_sayi(k.get("kayma"), 0, -16, 16)),
        "adet": int(_sayi(k.get("adet"), 0, 0, 512)),
        "tohum": int(_sayi(k.get("tohum"), 7, 1, 9999)),
        # hazır efektler: hareket / beam büyüklüğü (%), dimmer'da üst-alt yog/alt ile
        "olcek": int(_sayi(k.get("olcek"), 100, 5, 300)),
        "form": k.get("form") if k.get("form") in FORMLAR else "",
        # pozisyon efektleri varsayılan göreli (At Relative): pozisyon preset'i / cue neredeyse onun etrafında döner
        "rel": k.get("rel") is not False,
        # pozisyon mirror: grubun bir yarısı ters döner (exe fikstürlerin grid yerinden ayırır)
        "ayna_pan": k.get("ayna_pan") is True, "ayna_tilt": k.get("ayna_tilt") is True,
        "ayna_eksen": k.get("ayna_eksen") if k.get("ayna_eksen") in ("x", "y", "tekcift") else "x",
        # dimmer göreli (varsayılan kapalı): Üst -> Relative (üst-100), Alt -> Relative (alt-100).
        # Üst 100 / Alt 0 = Relative 0 ... -100: efekt cue'daki (absolute) değer ile 0 arasında gider.
        "dimrel": k.get("dimrel") is True,
        **ileri_temizle(k),
        "adimlar": adimlar_temizle(k.get("adimlar")) if tur == "adim" else [],
        **(firework_temizle(k) if tur == "firework" else {}),
    }


# ---- Gelişmiş (MA3'teki gibi): MAtricks X/Y/Z ve phaser katman değerleri. Boş = otomatik (panelin kendi hesabı) ----
# MAtricks sıfırlama: "MAtricksReset" bazı MA3 sürümlerinde komut değil ("Object not found: Fixture MAtricksReset").
# Onun yerine seçimin MAtricks özellikleri tek tek sıfırlanır (seçim yapıldıktan sonra).
MX_SIFIR = [f'Set Selection MAtricks "{ax}{oz}" 0' for ax in "XY" for oz in ("Group", "Block", "Wings", "Shuffle", "Shift")]
MX_OZ = ("Group", "Block", "Wings", "Width", "Shuffle", "Shift", "PhaseFrom", "PhaseTo", "SpeedFrom", "SpeedTo")
PX_OZ = ("Accel", "Decel", "Transition", "Width")
_ILERI_ARALIK = {"Group": (0, 64), "Block": (0, 64), "Wings": (0, 64), "Width": (0, 64), "Shuffle": (0, 9999),
                 "Shift": (-64, 64), "PhaseFrom": (-3600, 3600), "PhaseTo": (-3600, 3600),
                 "SpeedFrom": (0, 3600), "SpeedTo": (0, 3600)}
_PX_ARALIK = {"Accel": (-100, 100), "Decel": (-100, 100), "Transition": (0, 100), "Width": (0, 100)}


def _bos_degil(v):
    try:
        return float(v) if v is not None and str(v).strip() != "" else None
    except (TypeError, ValueError):
        return None


def ileri_temizle(k):
    out = {}
    for ax in "XYZ":
        for oz in MX_OZ:
            v = _bos_degil(k.get(f"mx_{ax}_{oz}"))
            if v is not None:
                lo, hi = _ILERI_ARALIK[oz]
                out[f"mx_{ax}_{oz}"] = max(lo, min(hi, v))
    for oz in PX_OZ:
        v = _bos_degil(k.get(f"px_{oz}"))
        if v is not None:
            lo, hi = _PX_ARALIK[oz]
            out[f"px_{oz}"] = max(lo, min(hi, v))
    return out


ADIM_ALAN = {"dim": ("Dimmer", 0, 100), "pan": ("Pan", -540, 540), "tilt": ("Tilt", -270, 270),
             "zoom": ("Zoom", -100, 100), "tr": (None, 0, 100), "w": (None, 0, 100)}


def adimlar_temizle(L):
    """Adım tablosu: her adımda boş = o attribute bu adımda yok. En çok 32 adım."""
    out = []
    for st in (L if isinstance(L, list) else [])[:32]:
        if not isinstance(st, dict):
            continue
        d = {}
        for a, (_, lo, hi) in ADIM_ALAN.items():
            v = _bos_degil(st.get(a))
            if v is not None:
                lo2 = -100 if a == "dim" else lo  # dimmer relative: -100..0
                d[a] = max(lo2, min(hi, v))
        if _renk_gecerli(st.get("renk")):
            d["renk"] = st["renk"]
        pr = str(st.get("preset") or "").strip().upper().lstrip("P")
        if re.fullmatch(r"\d{1,2}\.\d{1,4}", pr):  # herhangi bir preset (ör. içinde Random generator olan dimmer preset'i)
            d["preset"] = pr
        out.append(d)
    return out


def _adim_tablo(k):
    """Adım adım katman -> adımlar. Transition / Width yalnız o adımdaki attribute'lara yazılır."""
    r = "Relative " if k.get("rel", True) else ""
    out = []
    for st in k["adimlar"]:
        c, ats = [], []
        if "dim" in st:
            v = st["dim"]
            c.append(f'Attribute "Dimmer" At Relative {v - 100:g}' if k.get("dimrel") else f'Attribute "Dimmer" At {max(0, v):g}')
            ats.append("Dimmer")
        for a, at in (("pan", "Pan"), ("tilt", "Tilt"), ("zoom", "Zoom")):
            if a in st:
                c.append(f'Attribute "{at}" At {r}{st[a]:g}' if (r or a != "zoom") else f'Attribute "{at}" At {max(0, st[a]):g}')
                ats.append(at)
        if "preset" in st:
            c.append(f"At Preset {st['preset']}")
        if "renk" in st:
            c += _rgb(st["renk"])
            ats += ["ColorRGB_R", "ColorRGB_G", "ColorRGB_B"] if not _preset(st["renk"]) else []
        for a, oz in (("tr", "Transition"), ("w", "Width")):
            if a in st:
                c += [f'Attribute "{at}" At {oz} {st[a]:g}' for at in ats] if ats else [f"At {oz} {st[a]:g}"]
        if c:  # tamamen boş satır atlanır
            out.append(c)
    if not out:
        out = [['Attribute "Dimmer" At 0']]
    return out, None, None


def mx_komutlari(k):
    """Gelişmiş MAtricks -> (komutlar, faz MAtricks'ten mi). Panelin kendi MAtricks satırlarından SONRA yazılır (üstüne yazar)."""
    out, faz = [], False
    for ax in "XYZ":
        for oz in MX_OZ[:6]:
            v = k.get(f"mx_{ax}_{oz}")
            if v is not None:
                out.append(f'Set Selection MAtricks "{ax}{oz}" {v:g}')
        a, b = k.get(f"mx_{ax}_PhaseFrom"), k.get(f"mx_{ax}_PhaseTo")
        if a is not None or b is not None:
            out += [f'Set Selection MAtricks "PhaseFrom{ax}" {(a or 0):g}', f'Set Selection MAtricks "PhaseTo{ax}" {(b or 0):g}']
            faz = True
        # Speed from / to (MAtricks): fikstürler arasında hız farkı; biri boşsa öbürüyle aynı
        a, b = k.get(f"mx_{ax}_SpeedFrom"), k.get(f"mx_{ax}_SpeedTo")
        if a is not None or b is not None:
            a = b if a is None else a
            b = a if b is None else b
            out += [f'Set Selection MAtricks "SpeedFrom{ax}" {a:g}', f'Set Selection MAtricks "SpeedTo{ax}" {b:g}']
    return out, faz


YAYILIM = {"sag": "Soldan sağa", "sol": "Sağdan sola", "merkez": "Merkezden dışa", "dis": "Dıştan içe",
           "rastgele": "Rastgele", "tekcift": "Tek / çift", "hepsi": "Hepsi birlikte"}
# 2D grid yönleri: (X yönü, Y yönü); MA3'te MAtricks X/Y faz (PhaseFromX/ToX, PhaseFromY/ToY) ile
YON2D = {"sag": (1, 0), "sol": (-1, 0), "asagi": (0, 1), "yukari": (0, -1),
         "sag_asagi": (1, 1), "sol_asagi": (-1, 1), "sag_yukari": (1, -1), "sol_yukari": (-1, -1)}


def _faz_aralik(a, b):
    return f"Phase {a} Thru {b}" if a != b else f"Phase {a}"


def yayilim_komutlari(k, faz, e):
    """Fikstürler arası faz dağılımı -> (MAtricks komutları, programmer faz katmanı ya da None)."""
    m = []
    if k.get("yon2d"):  # grid'e göre yön: faz MAtricks'in X / Y ekseninde
        dx, dy = YON2D[k["yon2d"]]
        pay = faz / (2 if dx and dy else 1)
        for ax, d in (("X", dx), ("Y", dy)):
            a, b = (0, pay) if d > 0 else (pay, 0) if d < 0 else (0, 0)
            m += [f'Set Selection MAtricks "PhaseFrom{ax}" {round(a)}', f'Set Selection MAtricks "PhaseTo{ax}" {round(b)}']
        return m, None
    f0 = int(k.get("faz0") or 0)  # faz başı: Phase f0 Thru f0+faz
    _fa = lambda a, b: _faz_aralik(a + f0, b + f0)
    y = k.get("yayilim", "sag")
    if not faz or y == "hepsi":
        return m, f"Phase {f0}"
    if y == "sol":
        return m, _fa(faz, 0)
    if y in ("dis", "merkez"):
        m.append(f'Set Selection MAtricks "{e}Wings" 2')
        return m, _fa(0, faz) if y == "dis" else _fa(faz, 0)
    if y == "rastgele":
        m.append(f'Set Selection MAtricks "{e}Shuffle" {k.get("tohum") or 7}')
        return m, _fa(0, faz)
    if y == "tekcift":
        m.append(f'Set Selection MAtricks "{e}Group" 2')
        return m, _fa(0, 180)
    return m, _fa(0, faz)


DIMMER_BPM = 60  # MA3'e giden dimmer (ve piksel) efektlerinin hızı: şarkıdan bağımsız sabit, isteyen masada değiştirir


def _dimmer_mi(k):
    """Dimmer efekti mi: elle dimmer katmanı ya da hazır paketlerdeki dimmer efektleri (Dim kategorisi, mix'in dimmer parçaları)."""
    return k.get("tur") == "dimmer" or (k.get("tur") == "hazir" and HAZIR.get(k.get("sekil"), {}).get("kat") == "dim")


def hz(bpm, vurus):
    """Bir tam döngü `vurus` vuruş sürsün: Hz = BPM / 60 / vurus."""
    return max(0.01, (bpm or 120) / 60.0 / vurus)


def _hazir_adimlar(k):
    """Hazır efekt -> adımlar. Width ve Transition her adımda, her attribute için ayrı (paketteki gibi)."""
    fx = HAZIR[k["sekil"]]
    y, a, o = k["yog"], k["alt"], k["olcek"] / 100
    out = []
    # beam göreli (varsayılan): değerler adımların ortası etrafında +/- (cue'daki zoom / iris'in etrafında nefes alır)
    orta = {}
    for j, at in enumerate(fx["a"]):
        vs = [st[j][0] for st in fx["s"]]
        orta[at] = (min(vs) + max(vs)) / 2
    for st in fx["s"]:
        cmds = []
        for at, (v, w, t) in zip(fx["a"], st):
            if at == "Dimmer":
                lv = round(a + (y - a) * v / 100, 1)
                val = ("Relative %g" % (lv - 100)) if k.get("dimrel") else "%g" % lv
            elif at in ("Pan", "Tilt"):
                val = ("Relative %g" if fx.get("rel") and k.get("rel", True) else "%g") % (round(v * o, 1) + 0.0)
            elif at.startswith("ColorRGB"):
                val = "%g" % v
            elif k.get("rel", True):  # beam göreli: ortanın etrafında, ölçek genliği değiştirir
                val = "Relative %g" % (round((v - orta[at]) * o, 1) + 0.0)
            else:  # beam mutlak: 0..100
                val = "%g" % round(max(0, min(100, v * o)), 1)
            cmds += [f'Attribute "{at}" At {val}', f'Attribute "{at}" At Width {w:g}', f'Attribute "{at}" At Transition {t:g}']
        out.append(cmds)
    return out, None, None


def _attrs(k):
    if k["tur"] == "adim":
        a = []
        for st in k["adimlar"]:
            a += (["Dimmer"] if "dim" in st else []) + (["Pan"] if "pan" in st else []) + (["Tilt"] if "tilt" in st else []) + \
                 (["Zoom"] if "zoom" in st else []) + (["ColorRGB_R", "ColorRGB_G", "ColorRGB_B"] if "renk" in st else [])
        return list(dict.fromkeys(a)) or ["Dimmer"]
    return HAZIR[k["sekil"]]["a"] if k["tur"] == "hazir" else ATTR[k["tur"]]


def hazir_ac(k):
    """Hazır 'mix' efekti -> parça efektleri (aynı gruplar, aynı yayılım). Parçaların döngü oranı paketteki gibi."""
    if k.get("tur") != "hazir" or HAZIR.get(k.get("sekil"), {}).get("kat") != "mix":
        return [k]
    p = [x for x in HAZIR[k["sekil"]]["p"] if x in HAZIR]
    if not p:
        return []
    m0 = HAZIR[p[0]]["m"] or 1
    try:
        v = float(k.get("vurus") or m0)
    except (TypeError, ValueError):
        v = m0
    return [dict(k, sekil=x, vurus=v * (HAZIR[x]["m"] or 1) / m0) for x in p]


def _adimlar(k):
    """Katmanın adımları: her adım bir komut listesi. Ayrıca adım geçişi (yumuşak/sert) ve genişlik."""
    t, s, y, a = k["tur"], k["sekil"], k["yog"], k["alt"]
    if t == "hazir":
        return _hazir_adimlar(k)
    if t == "adim":
        return _adim_tablo(k)
    D = (lambda v: [f'Attribute "Dimmer" At Relative {int(v) - 100}']) if k.get("dimrel") else \
        (lambda v: [f'Attribute "Dimmer" At {int(v)}'])
    if t == "dimmer":
        return {
            "dalga": ([D(a), D(y)], None, None),
            "chase": ([D(y), D(a), D(a), D(a)], 0, None),
            "nabiz": ([D(y), D(max(a, y * 0.35))], None, None),
            "flas": ([D(y), D(a)], 0, 50),
            "havai": ([D(y), D(max(a, y * 0.4)), D(a)], None, None),
            "kuyruk": ([D(y), D(a + (y - a) * 0.5), D(a + (y - a) * 0.2), D(a)], None, None),
            "sabit": ([D(y)], None, None),
            # titreme: hep relative (Üst 100 = Relative 0, Alt 0 = Relative -100); karışık sıra yayılımdan (rastgele)
            "titreme": ([D(y), D(a), D(y), D((a + y) / 2), D(a), D(y), D(a + (y - a) * 0.2), D(y)], 0, None),
            "parilti": ([D(y)] + [D(a)] * 5, 0, None),
            "nefes": ([D(a), D(a + (y - a) * 0.5), D(y), D(y), D(a + (y - a) * 0.5), D(a)], None, None),
            "cift_vurus": ([D(y), D(a), D(y), D(a), D(a), D(a), D(a), D(a)], 0, None),
            "rampa_yukari": ([D(a + (y - a) * i / 7) for i in range(8)], None, None),
            "rampa_asagi": ([D(y - (y - a) * i / 7) for i in range(8)], None, None),
            "strobe_patlama": ([D(y), D(a), D(y), D(a), D(y), D(a)] + [D(a)] * 6, 0, None),
        }[s]
    if t == "renk":
        r1, r2, r3 = _rgb(k["renk1"]), _rgb(k["renk2"]), _rgb(k["renk3"])
        return {
            "iki_renk": ([r1, r2], None, None),
            "uc_renk": ([r1, r2, r3], None, None),
            "renk_chase": ([r1, r2, r2, r2], 0, None),
            "sabit": ([r1], None, None),
        }[s]
    b = k["boyut"]
    r = "Relative " if k.get("rel", True) else ""
    sp, st = (-1 if k.get("_ters_pan") else 1), (-1 if k.get("_ters_tilt") else 1)  # mirror: ters yarı
    P = lambda p, tl: ([f'Attribute "Pan" At {r}{int(p) * sp}'] if p is not None else []) + \
                      ([f'Attribute "Tilt" At {r}{int(tl) * st}'] if tl is not None else [])
    return {
        "daire": ([P(0, b), P(b, 0), P(0, -b), P(-b, 0)], None, None),
        "sekiz": ([P(-b, b / 2), P(0, -b / 2), P(b, b / 2), P(0, -b / 2)], None, None),
        "tilt": ([P(None, -b), P(None, b)], None, None),
        "pan": ([P(-b, None), P(b, None)], None, None),
        "fan": ([P(-b, None), P(b, None)], None, None),
    }.get(s) or ([P(px * b, py * b) for px, py in poz_noktalari(k)], None, None)


# Yeni pozisyon şekilleri: (pan, tilt) noktaları, boyut (derece) ile çarpılır. Düzenleyicideki POZ_NOKTA aynı liste.
# Konsol adımlar arasından eğriyle geçer: köşeli şekillerde kenar ortalarına da nokta konur (kare yuvarlak daire olmasın).
POZ_NOKTA = {
    "kare": [(-1, 1), (-0.33, 1), (0.33, 1), (1, 1), (1, 0.33), (1, -0.33), (1, -1), (0.33, -1), (-0.33, -1), (-1, -1), (-1, -0.33), (-1, 0.33)],
    "ucgen": [(0, 1), (0.33, 0.33), (0.67, -0.33), (1, -1), (0.33, -1), (-0.33, -1), (-1, -1), (-0.67, -0.33), (-0.33, 0.33)],
    "yay": [(-1, -0.4), (-0.5, 0.3), (0, 0.5), (0.5, 0.3), (1, -0.4), (0.5, 0.3), (0, 0.5), (-0.5, 0.3)],
    "dalga": [(-1, 0), (-0.5, 0.5), (0, 0), (0.5, -0.5), (1, 0), (0.5, -0.5), (0, 0), (-0.5, 0.5)],
    "spiral": [(round(math.sin(i * math.pi / 4) * (0.25 + 0.75 * (i if i <= 8 else 16 - i) / 8), 3),
                round(math.cos(i * math.pi / 4) * (0.25 + 0.75 * (i if i <= 8 else 16 - i) / 8), 3)) for i in range(16)],
}


def poz_noktalari(k):
    """Şeklin (pan, tilt) noktaları -1..1 (rastgele: tohuma göre 8 nokta, önizlemedeki ile aynı rnd)."""
    if k["sekil"] == "rastgele":
        t = int(k.get("tohum") or 7)
        return [(round(2 * rnd(t, i, 11) - 1, 3), round(2 * rnd(t, i, 13) - 1, 3)) for i in range(8)]
    return POZ_NOKTA[k["sekil"]]


ATTR = {"dimmer": ["Dimmer"], "renk": ["ColorRGB_R", "ColorRGB_G", "ColorRGB_B"], "pozisyon": ["Pan", "Tilt"],
        "piksel": ["Dimmer", "ColorRGB_R", "ColorRGB_G", "ColorRGB_B"]}


def katman_komutlari(k, bpm, tek_attr=False):
    k = temizle(k) if "gruplar" not in k else k
    if not k["acik"] or not k["gruplar"]:
        return []
    if k["tur"] == "piksel":
        return piksel_komutlari(k, bpm)
    if k["tur"] == "firework":
        return firework_komutlari(k)
    if k["tur"] == "dimmer" and k["sekil"] == "titreme":
        k = dict(k, dimrel=True, yayilim="rastgele" if k["yayilim"] in ("sag", "sol") else k["yayilim"])
    if k["tur"] == "dimmer" and k["sekil"] == "parilti":
        k = dict(k, yayilim="rastgele", faz=k["faz"] or 360)
    if k["tur"] == "pozisyon" and k["sekil"] == "step_flyout":
        out = []
        for g in k["gruplar"]:
            out += step_flyout_komutlari(k, g) or []
        if out:
            return out
        k = dict(k, sekil="tilt")  # fikstür bilgisi yok: en yakın şekil
    if k["tur"] == "dimmer" and k["sekil"] in ("dolma", "bounce", "vu", "dolup_bosalma"):
        out = []
        for g in k["gruplar"]:
            gc = dolma_komutlari(k, g, dimmer=True)
            if not gc:
                _fid_yok(k, g, "chase")
            out += gc or []
        if out:
            return out
        k = dict(k, sekil="chase")  # fikstür bilgisi yok: en yakın şekil
    adimlar0, gecis0, genislik0 = _adimlar(k)
    out = []
    secimler = []
    for g in k["gruplar"]:
        gk = _grup_komutu(g)
        if not gk:
            continue
        if k["tur"] == "pozisyon":  # hücre grubu: pan / tilt hücrede değil ana gövdede -> ana cihazlar seçilir
            ana = ana_yonlendir(g)
            if ana:
                g = "__ana__" + str(g)
                GRUP_FIX[g.lower()] = ana
                gk = _fixture_komutu(ana)
                UYARI.append(f"{g[7:]}: pan / tilt hücrelerde yok, ana cihazlara ({len(ana)}) yazıldı")
        yari = ayna_yarilar(g, k["ayna_eksen"]) if k["tur"] == "pozisyon" and (k["ayna_pan"] or k["ayna_tilt"]) else None
        if yari:  # mirror: iki yarı ayrı seçilir, ters yarıya Pan / Tilt eksi yazılır
            secimler.append((_fixture_komutu(yari[0]), (adimlar0, gecis0, genislik0)))
            secimler.append((_fixture_komutu(yari[1]), _adimlar(dict(k, _ters_pan=k["ayna_pan"], _ters_tilt=k["ayna_tilt"]))))
        else:
            secimler.append((gk, (adimlar0, gecis0, genislik0)))
    for gk, (adimlar, gecis, genislik) in secimler:
        out += ["ClearSelection", gk] + MX_SIFIR
        e = k["eksen"]
        ym, faz_katman = yayilim_komutlari(k, k["faz"], e)
        wings = k["wings"] or (2 if k["sekil"] == "fan" and not any("Wings" in x for x in ym) else 0)
        # MA kılavuzundaki biçim: Set Selection MAtricks "<özellik>" <değer> (XWings, XBlock, XGroup; Y ekseni için Y...)
        out += ym
        if wings:
            out.append(f'Set Selection MAtricks "{e}Wings" {wings}')
        if k["blocks"]:
            out.append(f'Set Selection MAtricks "{e}Block" {k["blocks"]}')
        if k["groups"]:
            out.append(f'Set Selection MAtricks "{e}Group" {k["groups"]}')
        mx, mx_faz = mx_komutlari(k)
        out += mx
        if mx_faz:
            faz_katman = None  # faz MAtricks'ten geliyor
        px = [(oz, k[f"px_{oz}"]) for oz in PX_OZ if k.get(f"px_{oz}") is not None]
        n = len(adimlar)
        for i, cmds in enumerate(adimlar, 1):
            if n > 1 or i > 1:
                out.append(_adim(i))
            out += cmds
            if n > 1 and (k["form"] or px):
                ad_ = dict(form_adim(k["form"], i, n))
                ad_.update(px)  # elle girilen değer şeklin / dalganın değerini ezer
                for ozl, d in ad_.items():
                    if tek_attr or k.get("_sm"):
                        out += [f'Attribute "{a}" At {ozl} {d:g}' for a in _attrs(k)]
                    else:
                        out.append(f"At {ozl} {d:g}")
        if n > 1 and (k["form"] or any(o == "Transition" for o, _ in px)):
            gecis = None  # adım adım yazıldı
        if any(o == "Width" for o, _ in px):
            genislik = None
        if len(adimlar) > 1:
            sm = k.get("_sm")
            # Speed master'a bağlıysa: hız masterdan (canlı modda şarkının BPM'i), döngü uzunluğu Measure (vuruş)
            if k.get("_hizyok"):  # hız / speed master yazılmaz; kullanıcı masada bağlar. Measure döngü uzunluğu için kalır
                katman = ["Measure %g" % k["vurus"]]
            elif sm:
                katman = [f"SpeedMaster {sm}", "Measure %g" % k["vurus"]]
            else:  # dimmer efektleri sabit 60 BPM (kullanıcı masada değiştirir); diğerleri şarkının BPM'i
                katman = ["Speed Hz %.3f" % hz(DIMMER_BPM if _dimmer_mi(k) else bpm, k["vurus"])]
            tek_attr = tek_attr or bool(sm)
            if gecis is not None:
                katman.append(f"Transition {gecis}")
            if genislik is not None:
                katman.append(f"Width {genislik}")
            if faz_katman:
                katman.append(faz_katman)
            # Aynı grupta başka katman da varsa hız / faz yalnız bu katmanın attribute'larına verilir
            # (yoksa "At Speed" gruptaki diğer katmanın hızını da değiştirir). Konsolda denenecek.
            if tek_attr:
                for a in _attrs(k):
                    out += [f'Attribute "{a}" At {x}' for x in katman]
            else:
                out += [f"At {x}" for x in katman]
        out.append(_adim(1))
    return out


KOMBO_PARCA = (("dimmer", "dim_sekil", "dim_kat"), ("renk", "renk_sekil", "renk_kat"), ("pozisyon", "poz_sekil", "poz_kat"))


def kombo_ac(k):
    """Kombine katman -> aynı gruplara, aynı yayılımla dimmer / renk / pozisyon katmanları.
    Her parçanın döngüsü ortak döngünün katı (ör. renk 4 kat yavaş)."""
    if k.get("tur") != "kombo":
        return [k]
    out = []
    for tur, alan, kat in KOMBO_PARCA:
        sk = k.get(alan)
        if sk and sk in SEKILLER[tur]:
            try:
                v = float(k.get("vurus") or 1) * float(k.get(kat) or 1)
            except (TypeError, ValueError):
                v = float(k.get("vurus") or 1)
            out.append(dict(k, tur=tur, sekil=sk, vurus=v))
    return out


def komutlar(katmanlar, bpm, temiz_bas=True, speed_master=None):
    """Tüm katmanlar → programmer. Panel her değişiklikte programmer'ı baştan kurar (tek doğru kaynak exe)."""
    out = ["ClearAll"] if temiz_bas else []
    UYARI.clear()
    acik = [y for k in katmanlar[:24] for x in kombo_ac(k) for y in hazir_ac(x)]
    temiz = [temizle(k) for k in acik]
    # speed_master: 1-16 -> o mastera bağla; "yok" -> hız yazma (kullanıcı masada bağlar); boş -> BPM'den sabit Hz
    sm, yok = None, str(speed_master or "").strip().lower() == "yok"
    if not yok:
        try:
            sm = int(speed_master) if speed_master and 1 <= int(speed_master) <= 16 else None
        except (TypeError, ValueError):
            sm = None
    for k in temiz:
        k["_sm"] = sm
        k["_hizyok"] = yok
    say = {}
    for k in temiz:
        if k["acik"]:
            for g in k["gruplar"]:
                say[g.strip()] = say.get(g.strip(), 0) + 1
    for k in temiz:
        out += katman_komutlari(k, bpm, tek_attr=any(say.get(g.strip(), 0) > 1 for g in k["gruplar"]))
    out.append("ClearSelection")
    return out


def _all_havuz(h):
    """All 1-5 = preset havuzu 21-25; başka değer 21."""
    try:
        h = int(h)
    except (TypeError, ValueError):
        return 21
    return h if 21 <= h <= 25 else 21


def preset_komutlari(tur, no, ad="", havuz=None):
    """Programmer'daki o türün değerlerini preset havuzuna yazar (/o: varsa üzerine). havuz: All 1-5 (21-25) için."""
    havuz = _all_havuz(havuz) if havuz else PRESET_HAVUZ.get(tur, 1)
    no = int(no)
    out = [f"Store Preset {havuz}.{no} /o /nc"]
    ad = str(ad or "").replace('"', "").strip()[:30]
    if ad:
        out.append(f'Label Preset {havuz}.{no} "{ad}"')
    return out


def form_preset_komutlari(katmanlar, bpm, tur, no, ad="", speed_master=None, formlar=("snap", "fade")):
    """Aynı efektin Snap ve Fade halini yan yana iki preset'e yazar (no, no+1). Cue'lara dokunmaz."""
    ad = str(ad or "efekt").replace('"', "").strip()[:22] or "efekt"
    out = []
    for j, f in enumerate(formlar):
        kl = [dict(k, form=f) for k in katmanlar]
        out += komutlar(kl, bpm, speed_master=speed_master)[:-1]  # son ClearSelection: Store seçimle olsun
        out += preset_komutlari(tur, int(no) + j, f"{ad} {f.capitalize()}")
    out.append("ClearAll")
    return out


def _ad30(ad, n=30):
    return str(ad or "").replace('"', "").replace("'", "").strip()[:n]


def _rel_dimmer(k):
    return k.get("tur") == "dimmer" and (k.get("dimrel") is True or k.get("sekil") == "titreme") and k.get("acik", True) is not False


def temel_komutlari(katmanlar, temel=None):
    """Relative efektin altına absolute taban: relative dimmer tek başına bir şey yakmaz (MA3'te absolute + relative toplanır).
    temel: {"dim_preset": "1.1"} -> kutunun bütün gruplarına o preset; yoksa relative dimmer'lı gruplara Dimmer 100.
    Döner: ClearAll ile başlayan seçim + değer satırları (efekt komutları bunun üstüne ClearAll'sız eklenir) ya da []."""
    temel = temel if isinstance(temel, dict) else {}
    # Programmer'da elle verilenler (Konsol: preset satırları / Command wing): grup grup preset çağrıları + absolute dimmer
    prog = []
    for x in (temel.get("prog") or [])[:16]:
        if not isinstance(x, dict) or not _grup_komutu(x.get("grup") or ""):
            continue
        prs = [str(p).strip() for p in (x.get("presetler") or [])[:12]
               if str(p).strip().count(".") == 1 and all(y.isdigit() for y in str(p).strip().split("."))]
        at = x.get("at")
        try:
            at = None if at in (None, "") else max(0, min(100, float(at)))
        except (TypeError, ValueError):
            at = None
        if prs or at is not None:
            prog.append((str(x["grup"]).strip(), prs, at))
    elle = {g for g, prs, at in prog if at is not None or any(p.startswith("1.") for p in prs)}
    pr = str(temel.get("dim_preset") or "").strip()
    if pr and not all(x.isdigit() for x in pr.split(".")) or pr.count(".") > 1:
        pr = ""
    if pr and "." not in pr:
        pr = "1." + pr
    gr = []
    for k in katmanlar or []:
        if pr or _rel_dimmer(k):
            for g in str(k.get("grup") or "").split(","):
                if g.strip() and g.strip() not in gr and g.strip() not in elle:  # elle dimmer verildiyse o kalır
                    gr.append(g.strip())
    if not gr and not prog:
        return []
    out = ["ClearAll"]
    for g, prs, at in prog:
        out.append(_grup_komutu(g))
        out += [f"At Preset {p}" for p in prs]
        if at is not None:
            out.append(f'Attribute "Dimmer" At {at:g}')
        out.append("ClearSelection")
    for g in gr[:16]:
        out += [_grup_komutu(g), f"At Preset {pr}" if pr else 'Attribute "Dimmer" At 100', "ClearSelection"]
    return out


def _tabanli(katmanlar, bpm, temel, speed_master):
    tb = temel_komutlari(katmanlar, temel)
    return tb + komutlar(katmanlar, bpm, temiz_bas=not tb, speed_master=speed_master)


def sequence_komutlari(katmanlar, bpm, seq, cue=1, ad="", seq_ad="", speed_master=None, temel=None):
    """Efekti programmer'da kurar ve kullanıcının seçtiği sequence / cue'ya yazar (/o: o cue'nun içeriği bu efekt olur).
    Yalnız kullanıcı düğmeye basınca çalışır; analiz kendi kendine cue yazmaz."""
    seq, cue = int(seq), str(cue or "1").strip()
    if not cue.replace(".", "", 1).isdigit():
        cue = "1"
    out = _tabanli(katmanlar, bpm, temel, speed_master)[:-1]
    out.append(f"Store Sequence {seq} Cue {cue} /o /nc")
    if _ad30(ad):
        out.append(f'Label Sequence {seq} Cue {cue} "{_ad30(ad)}"')
    if _ad30(seq_ad):
        out.append(f'Label Sequence {seq} "{_ad30(seq_ad)}"')
    out.append("ClearAll")
    return out


def kutu_preset_komutlari(katmanlar, bpm, no, ad="", speed_master=None, temel=None, havuz=None):
    """Efekt kutusu -> All preset (21.no ya da All 1-5 havuzu): dimmer + pozisyon + renk phaser'ı tek preset (relative'in tabanı dahil).
    Cue'lar bu preset'i çağırır."""
    out = _tabanli(katmanlar, bpm, temel, speed_master)[:-1]
    out += preset_komutlari("hazir", int(no), _ad30(ad), havuz=havuz)
    out.append("ClearAll")
    return out


def cue_preset_komutlari(gruplar, no, seq, cue=1, ad="", havuz=21, recipe=True):
    """Kutunun preset'ini sequence / cue'ya yazar: grup(lar) seçilir, At Preset 21.no, Store /o.
    Preset sonradan değişirse onu çağıran bütün cue'lar da değişir."""
    seq, cue = int(seq), str(cue or "1").strip()
    if not cue.replace(".", "", 1).isdigit():
        cue = "1"
    sec = [x for x in (_grup_komutu(g) for g in gruplar) if x]
    # grup yoksa (masadaki preset sürüklendi): "Preset h.x" kendi fikstürlerini seçip çağırır. Havuz: All 21-25 ya da
    # masadan kutuya alınan Dimmer / Position / Gobo / Color / Beam ... (1-20)
    try:
        h = int(havuz) if 1 <= int(havuz) <= 25 else 21
    except (TypeError, ValueError):
        h = 21
    cag = f"At Preset {h}.{int(no)}" if sec else f"Preset {h}.{int(no)}"
    out = ["ClearAll"] + ([" + ".join(sec)] if sec else []) + [cag,
                                                                f"Store Sequence {seq} Cue {cue} /o /nc"]
    if _ad30(ad):
        out.append(f'Label Sequence {seq} Cue {cue} "{_ad30(ad)}"')
    out.append("ClearAll")
    if recipe and sec:
        out += recipe_komutlari(gruplar, f"{h}.{int(no)}", seq, cue)
    return out


def recipe_komutlari(gruplar, preset, seq, cue):
    """MA3 recipe: cue'ya her grup için bir recipe satırı (Selection = grup, Values = preset) yazılır ve pişirilir (Cook).
    Show başka mekâna taşınınca grupların içi değişir; Cook Sequence /Overwrite ile cue'lar yeni fikstürlerle yeniden dolar.
    Sözdizimi: Store Sequence s Cue c Part 0.n (satır açar), Assign Group / Preset At Sequence s Cue c Part 0.n, Cook."""
    out = []
    gs = [str(g).strip().replace('"', "") for g in gruplar if str(g).strip()]
    for n, g in enumerate(gs[:16], 1):
        yer = f"Sequence {int(seq)} Cue {cue} Part 0.{n}"
        gr = f"Group {g}" if g.replace(".", "").isdigit() else f'Group "{g}"'
        out += [f"Store {yer} /nc", f"Assign {gr} At {yer}", f"Assign Preset {preset} At {yer}"]
    if out:
        out.append(f"Cook Sequence {int(seq)} Cue {cue} /MergeLowPriority")
    return out


def show_cook_komutlari(seqler):
    """Show taşıma: gruplar yeni mekânda güncellendi, All preset'ler yeniden yazıldı -> bütün sequence'ler recipe'lerinden
    yeniden pişirilir (eski fikstürlerin değerleri silinir)."""
    return [f"Cook Sequence {int(s)} /Overwrite" for s in sorted({int(x) for x in seqler})]


def kutuphane_komutlari(basliklar, bpm, speed_master=None):
    """Hazır efekt kütüphanesi: her başlık (Dimmer, Hareket, Renk...) bir sequence, içindeki her efekt bir cue.
    basliklar: [{seq, ad, cueler: [{ad, katmanlar}]}]"""
    out = []
    for b in basliklar[:8]:
        seq = int(b["seq"])
        for i, c in enumerate((b.get("cueler") or [])[:99], 1):
            out += komutlar(c.get("katmanlar") or [], bpm, speed_master=speed_master)[:-1]
            out.append(f"Store Sequence {seq} Cue {i} /o /nc")
            out.append(f'Label Sequence {seq} Cue {i} "{_ad30(c.get("ad"))}"')
        out.append(f'Label Sequence {seq} "{_ad30(b.get("ad"))}"')
    out.append("ClearAll")
    return out


def form_makro_satirlari(tur, ad, seq, cue="1", formlar=("snap", "fade")):
    """Masada makroya yapıştırılacak satırlar: cue'daki recipe satırlarının preset'ini değiştirir."""
    havuz = PRESET_HAVUZ.get(tur, 1)
    ad = str(ad or "efekt").replace('"', "").strip()[:22] or "efekt"
    seq = str(seq or "").replace('"', "").strip()
    sq = f"Sequence {seq}" if seq.replace(".", "").isdigit() else f'Sequence "{seq or "Seq adı"}"'
    cue = str(cue or "1").replace('"', "").strip() or "1"
    return {f: f'Assign Preset {havuz}."{ad} {f.capitalize()}" At {sq} Cue {cue} Part 0.*' for f in formlar}


def _bolum_anahtar(bolum_ad):
    a = (bolum_ad or "").lower()
    for k in ("build-up", "breakdown", "drop", "nakarat", "groove", "verse", "intro", "outro"):
        if a.startswith(k) or k in a.split(" (")[0]:
            return k
    return "verse"


def _grid_bilgi(g):
    """Grubun grid şekli: hangi eksende dizili, kaç fikstür."""
    fx = g.get("fikstur") or []
    xs, ys = {f["x"] for f in fx}, {f["y"] for f in fx}
    eksen = "Y" if len(ys) > 1 and len(xs) == 1 else "X"
    return {"adet": len(fx), "eksen": eksen, "genislik": len(xs), "yukseklik": len(ys)}


# görev -> bölüm -> katmanlar (grup alanı sonradan doldurulur)
ROL_ONERI = {
    "wash": {
        "drop": [{"tur": "dimmer", "sekil": "nabiz", "yog": 100, "alt": 30, "vurus": 1, "faz": 0},
                 {"tur": "renk", "sekil": "renk_chase", "renk1": "beyaz", "renk2": "kirmizi", "vurus": 2, "faz": 360}],
    },
    "strobe": {
        "drop": [{"tur": "dimmer", "sekil": "flas", "yog": 100, "alt": 0, "vurus": 0.5, "faz": 0}],
        "build-up": [{"tur": "dimmer", "sekil": "flas", "yog": 80, "alt": 0, "vurus": 1, "faz": 360}],
        "nakarat": [{"tur": "dimmer", "sekil": "flas", "yog": 100, "alt": 0, "vurus": 1, "faz": 0}],
        "_": [{"tur": "dimmer", "sekil": "sabit", "yog": 0}],
    },
    "blinder": {
        "drop": [{"tur": "dimmer", "sekil": "havai", "yog": 100, "alt": 0, "vurus": 4, "faz": 0}],
        "nakarat": [{"tur": "dimmer", "sekil": "havai", "yog": 90, "alt": 0, "vurus": 4, "faz": 360}],
        "_": [{"tur": "dimmer", "sekil": "sabit", "yog": 0}],
    },
    "pixel": {
        "drop": [{"tur": "piksel", "sekil": "kuyruklu", "yog": 100, "renk1": "beyaz", "renk2": "amber", "renk3": "turuncu",
                  "renk4": "kirmizi", "uzunluk": 70, "govde": 40, "titreme": 70, "vurus": 4, "tekrar": 1, "sablon": "ates"}],
        "nakarat": [{"tur": "piksel", "sekil": "havai_fisek", "yog": 100, "renk1": "beyaz", "renk2": "sari", "renk3": "turuncu",
                     "uzunluk": 60, "govde": 10, "titreme": 80, "vurus": 4}],
        "build-up": [{"tur": "dimmer", "sekil": "chase", "yog": 100, "alt": 10, "vurus": 2, "faz": 360},
                     {"tur": "renk", "sekil": "sabit", "renk1": "beyaz"}],
        "breakdown": [{"tur": "dimmer", "sekil": "dalga", "yog": 50, "alt": 5, "vurus": 8, "faz": 720},
                      {"tur": "renk", "sekil": "iki_renk", "renk1": "amber", "renk2": "kirmizi", "vurus": 16, "faz": 360}],
    },
    "beam": {
        "drop": [{"tur": "dimmer", "sekil": "flas", "yog": 100, "alt": 0, "vurus": 1, "faz": 360},
                 {"tur": "pozisyon", "sekil": "fan", "boyut": 40, "vurus": 2, "faz": 180, "yon": "ayna"}],
        "nakarat": [{"tur": "dimmer", "sekil": "sabit", "yog": 100},
                    {"tur": "pozisyon", "sekil": "daire", "boyut": 30, "vurus": 4, "faz": 360}],
        "build-up": [{"tur": "dimmer", "sekil": "chase", "yog": 100, "alt": 0, "vurus": 1, "faz": 360},
                     {"tur": "pozisyon", "sekil": "tilt", "boyut": 25, "vurus": 2, "faz": 0}],
    },
    "spot": {
        "_": [{"tur": "dimmer", "sekil": "sabit", "yog": 80},
              {"tur": "pozisyon", "sekil": "sekiz", "boyut": 20, "vurus": 8, "faz": 360}],
        "drop": [{"tur": "dimmer", "sekil": "nabiz", "yog": 100, "alt": 40, "vurus": 1, "faz": 0},
                 {"tur": "pozisyon", "sekil": "daire", "boyut": 30, "vurus": 4, "faz": 360}],
    },
}


def oner(bolum_ad, gruplar):
    """Bölüm + konsoldan okunan gruplar (rol, grid) -> grup grup katmanlar."""
    b = _bolum_anahtar(bolum_ad)
    out = []
    for g in gruplar:
        if g.get("rol") == "diger" and len(gruplar) > 1:
            continue
        tablo = ROL_ONERI.get("pixel" if g.get("rol") == "efekt" else g.get("rol"), {})  # efekt cihazı (Tornado, Strike M...): hücre efektleri pixel gibi
        katmanlar = tablo.get(b) or tablo.get("_") or [x for x in ONERILER[b] if g.get("rol") in ("spot", "beam") or x["tur"] != "pozisyon"]
        gi = _grid_bilgi(g)
        for k in katmanlar:
            k = dict(k, grup=str(g.get("ad") or g.get("no")), eksen=gi["eksen"])
            if gi["adet"] <= 1:
                k["faz"] = 0
            elif gi["yukseklik"] > 1 and gi["genislik"] > 1 and k.get("faz"):
                k.setdefault("wings", 0)  # 2 boyutlu grid: faz X ekseninde yayılır, satırlar birlikte
            out.append(k)
    return out


# ---------------- Piksel efektleri: kuyruklu yıldız (comet) / comet random (piksel line) ----------------
# MA3 phaser'ında adımlar her fikstürde aynı sırayla döner, faz yayılımı (Phase 0 Thru 360) her pikseli
# döngüde biraz geriden başlatır. Böylece adım tablosu "zamanda" ne çiziyorsa çizgide "uzayda" o görünür:
#   adım 1        baş: tam parlak, Renk 1 (ör. beyaz)
#   sonraki birkaç gövde: parlak, Renk 2 (ör. kırmızı)
#   sonrası       kuyruk: Renk 3 (ör. turuncu), sönerek ve titreyerek (her pikselde farklı rastgele)
#   kalan adımlar karanlık
# Adımlar arası geçiş sert (Transition 0): titreme kıvılcım gibi görünür.
# Rastgele açıksa kuyruk değerleri piksel piksel yazılır (Next ile seçimde tek tek gezilir); kapalıysa
# bütün piksellerde aynı sönüp-yanan desen olur (komut sayısı az, LIVE'da hızlı).

_PM = 2147483647


def rnd(tohum, p, s):
    """Python ve önizleme (JS) aynı sayıyı üretsin: Park-Miller, tek adım."""
    x = (tohum * 1000003 + p * 7919 + s * 104729) % (_PM - 1) + 1
    for _ in range(4):  # birkaç tur: yan yana piksellerin sayıları birbirine benzemesin
        x = x * 16807 % _PM
        x = (x ^ (x >> 13)) % (_PM - 1) + 1
    return x / _PM


def _karisim(a, b, t):
    """İki rengin arası (kuyruk boyunca Renk 3 -> Renk 4) -> '#rrggbb'."""
    if _preset(a) or _preset(b):  # presetler karıştırılamaz: kuyruğun ilk yarısı Renk 3, sonrası Renk 4
        return a if t < 0.5 else b
    ca, cb = renk_degeri(a), renk_degeri(b)
    return "#" + "".join("%02x" % round((x + (y - x) * t) * 2.55) for x, y in zip(ca, cb))


def _tit(k, n):
    """Renk n'nin titremesi. Eski kayıtta yoksa: baş / gövde titremez, kuyruk eski Titreme % ile."""
    v = k.get(f"tit{n}")
    if v not in (None, ""):
        return int(_sayi(v, 0, 0, 100))
    if n < 3 or k.get("titreme_acik", True) is False:
        return 0
    return int(_sayi(k.get("titreme"), 60, 0, 100))


def tit_degeri(k, taban, tit, jg, p, s_, rastgele):
    """Titreyen adımın parlaklığı (önizlemedeki titDeger ile aynı). tit 0..1; jg titremenin gücü (kuyrukta uca doğru, baş/gövdede 1)."""
    if tit <= 0:
        return round(taban)
    if not rastgele:
        return round(taban * (1 - tit * (0.8 if s_ % 2 else 0)))
    r, r2 = rnd(k["tohum"], p, s_), rnd(k["tohum"], p, s_ + 500)
    yogunluk = 1 - tit * (0.35 + 0.55 * jg)
    return int(max(0, min(100, round(taban * (0.55 + 0.45 * r2) if r < yogunluk else taban * 0.08))))


def kuyruk_degeri(k, j, p, s_, rastgele):
    """Kuyruk adımında bir pikselin parlaklığı. j: 0 (gövdenin hemen arkası) -> 1 (kuyruğun ucu).
    Rastgele: piksel kimi adımda kıvılcım gibi parlar, kimi adımda neredeyse söner (seyreldikçe söner)."""
    y, tit = k["yog"], k["titreme"] / 100
    # kuyruk boyunca hafif söner (%95 -> ~%60): ucundaki renk (ör. kırmızı) de seçilir; eskiden ucu %2'ye düşüp sönük kalıyordu
    taban = y * (0.95 - 0.35 * j)
    if not rastgele:
        return round(taban * (1 - tit * (0.8 if s_ % 2 else 0)))
    r, r2 = rnd(k["tohum"], p, s_), rnd(k["tohum"], p, s_ + 500)
    yogunluk = 1 - tit * (0.35 + 0.55 * j)
    return int(max(0, min(100, round(taban * (0.55 + 0.45 * r2) if r < yogunluk else taban * 0.08))))


def parcalar(k):
    """(baş, gövde, kuyruk) adım sayıları; toplam adım sayısını aşmaz, en az 1 karanlık adım kalır."""
    N = k["adim"]
    # titreyen renk en az 3 adım: tek adımlık baş zamanla değişemez (hep yanık ya da hep sönük kalırdı)
    H = max(3 if k.get("tit1", 0) > 0 else 1, round(N * k["bas_u"] / 100))
    G = max(0, round(N * k["govde_u"] / 100))
    if G and k.get("tit2", 0) > 0:
        G = max(3, G)
    T = max(1, round(N * k["kuyruk_u"] / 100))
    while H + G + T > N - 1 and (G > 0 or T > 1):
        if T >= G and T > 1:
            T -= 1
        else:
            G -= 1
    return H, G, T


def piksel_tablosu(k, n=1):
    """Adım adım (parlaklık 0-100, renk). n>1 ve rastgele: kuyrukta piksel başına değerler de döner.
    Her renk (baş, gövde, kuyruk başı, kuyruk ucu) kendi titremesiyle titrer; Lineer / Sine geçişte renk başında öncekinden karışır.
    Ayrıca adım -> renk no (1-4, karanlık 0) listesi: adım geçişi (Transition) o rengin geçiş şeklinden."""
    N, y = k["adim"], k["yog"]
    H, G, T = parcalar(k)
    T3 = max(0, min(T, round(T * k.get("kuyruk_ort", 0.5))))
    R = [None, k["renk1"], k["renk2"], k["renk3"], k["renk4"]]
    rast = k["rastgele"]

    def renk(no, u):
        g = k.get(f"gec{no}", "snap")
        if no == 1 or g == "snap" or _preset(R[no]) or _preset(R[no - 1]):
            return R[no]  # preset rengi: ara rengi konsol karıştırır (rengin ilk adımında Transition)
        t = min(1.0, u / 0.6)
        if g == "sine":
            t = 0.5 - 0.5 * math.cos(math.pi * t)
        return _karisim(R[no - 1], R[no], t)

    kuyruk = list(range(H + G, H + G + T))
    temel, ozel, nolar, taban = [], {}, [], []
    for s_ in range(N):
        if s_ < H:
            temel.append((tit_degeri(k, y, k["tit1"] / 100, 1, 0, s_, rast), renk(1, (s_ + 0.5) / H)))
            nolar.append(1)
            taban.append((y, 1))
        elif s_ < H + G:
            i = s_ - H
            temel.append((tit_degeri(k, y * (0.9 - 0.1 * (i + 1) / max(1, G)), k["tit2"] / 100, 1, 0, s_, rast), renk(2, (i + 0.5) / G)))
            nolar.append(2)
            taban.append((y * (0.9 - 0.1 * (i + 1) / max(1, G)), 1))
        elif s_ < H + G + T:
            i = s_ - H - G
            j = (i + 1) / (T + 1)
            no = 3 if i < T3 else 4
            u = (i + 0.5) / T3 if no == 3 else (i - T3 + 0.5) / (T - T3)
            temel.append((tit_degeri(k, y * (0.95 - (0.95 - k["uc_parlak"] / 100) * j), k[f"tit{no}"] / 100, j, 0, s_, rast), renk(no, u)))
            nolar.append(no)
            taban.append((y * (0.95 - (0.95 - k["uc_parlak"] / 100) * j), j))
        else:
            # karanlık adım: renk de siyah. Dimmer'ı olmayan / algılanamayan piksellerde Dimmer 0 yetmiyor, başın rengi
            # (ör. yeşil) yanık kalıyordu. Baş preset rengiyse (ölçeklenemez) eskisi gibi preset kalır.
            temel.append((0, k["renk1"] if _preset(k["renk1"]) else "#000000"))
            nolar.append(0)
            taban.append((0, 0))
    if rast and n > 1:
        for p in range(n):
            for s_ in kuyruk:
                i = s_ - H - G
                no = 3 if i < T3 else 4
                if k[f"tit{no}"] > 0:
                    ozel[(p, s_)] = tit_degeri(k, y * (0.95 - (0.95 - k["uc_parlak"] / 100) * (i + 1) / (T + 1)), k[f"tit{no}"] / 100, (i + 1) / (T + 1), p, s_, True)
    k["_nolar"] = nolar
    k["_taban"] = taban
    return temel, ozel, kuyruk


# ---------------- Firework: 3 adımlı Dimmer + RGB phaser (kıvılcım / ana / kuyruk) ----------------
# Yapı, sedat'ın gönderdiği Firework Designer eklentisinin konsola verdiği komutlarla aynı (eklenti kurulmaz, kod
# kopyalanmaz; yalnız komut dizisi): adım başına Dimmer + RGB, Width, "Transition a Thru b" (Shuffle açıkken her fikstür
# kendi geçişini bu aralıktan alır: kıvılcımlar farklı söner), Measure, Phase. Y fazı varsa MAtricks PhaseFrom/To X/Y.
FW_PALET = {
    "Altın mor": ((100, 96, 87), (100, 53, 0), (67, 0, 100)), "Elektrik mavisi": ((100, 96, 87), (0, 35, 100), (67, 0, 100)),
    "Gün batımı": ((100, 83, 58), (100, 32, 5), (70, 0, 90)), "Amber turkuaz": ((100, 92, 65), (100, 48, 0), (0, 75, 72)),
    "Pembe okyanus": ((100, 84, 92), (100, 4, 42), (0, 46, 100)), "Mor altın": ((100, 90, 100), (55, 0, 100), (100, 63, 0)),
    "Mavi altın": ((90, 96, 100), (0, 24, 100), (100, 62, 0)), "Kırmızı buz": ((100, 93, 90), (100, 0, 8), (0, 85, 100)),
    "Limon mor": ((95, 100, 85), (55, 100, 0), (65, 0, 100)), "Camgöbeği mercan": ((90, 100, 100), (0, 85, 100), (100, 25, 18)),
    "Magenta limon": ((100, 88, 98), (100, 0, 72), (55, 100, 0)), "Kraliyet altını": ((96, 90, 100), (30, 0, 100), (100, 75, 0)),
    "Tropik": ((90, 100, 93), (0, 100, 50), (0, 35, 100)), "Ateş fırtınası": ((100, 95, 75), (100, 48, 0), (100, 0, 3)),
    "Şafak": ((85, 100, 95), (0, 100, 65), (34, 5, 100)), "Kiraz çiçeği": ((100, 94, 97), (100, 36, 62), (75, 4, 65)),
    "Derin okyanus": ((88, 100, 100), (0, 75, 100), (0, 12, 85)), "Zümrüt": ((90, 100, 90), (0, 100, 38), (0, 52, 50)),
    "Gül altını": ((100, 94, 82), (100, 42, 32), (80, 8, 35)), "Neon parti": ((100, 90, 100), (100, 0, 70), (0, 85, 100)),
    "Narenciye": ((100, 100, 82), (100, 65, 0), (55, 100, 0)), "Buz ateş": ((90, 100, 100), (0, 70, 100), (100, 25, 0)),
    "Yakut altın": ((100, 94, 82), (100, 3, 10), (100, 70, 0)), "Kuzey ışıkları": ((85, 100, 95), (0, 100, 65), (70, 0, 90)),
}
# hazırlar: genişlik, geçiş başı, geçiş sonu, dimmer (3 adım), shuffle, X wings, Y wings, X faz sonu, Y faz sonu
FW_HAZIR = {
    "Klasik kıvılcım": ((2, 2, 50), (0, 0, 0), (0, 50, 50), (70, 50, 0), True, 0, 0, 360, 0),
    "Yumuşak kıvılcım": ((5, 8, 75), (0, 0, 0), (0, 35, 35), (60, 40, 0), True, 0, 0, 360, 0),
    "Uzun kuyruk": ((3, 12, 100), (0, 0, 0), (0, 75, 75), (60, 40, 0), True, 0, 0, 360, 0),
    "Hızlı kıvılcım": ((1, 4, 40), (0, 0, 0), (0, 25, 25), (60, 40, 0), True, 0, 0, 360, 0),
    "Karışıksız sıra": ((1, 1, 40), (0, 10, 10), (0, 10, 10), (60, 40, 0), False, 0, 0, 360, 0),
    "İki yana (X)": ((2, 2, 50), (0, 0, 0), (0, 10, 10), (70, 50, 0), False, 2, 0, 360, 0),
    "İki yana (Y)": ((2, 2, 50), (0, 0, 0), (0, 10, 10), (70, 50, 0), False, 0, 2, 360, 360),
    "Dört yana (XY)": ((2, 2, 50), (0, 0, 0), (0, 10, 10), (70, 50, 0), False, 2, 2, 360, 360),
    "İki yana karışık (X)": ((2, 2, 50), (0, 0, 0), (0, 50, 50), (70, 50, 0), True, 2, 0, 360, 0),
    "Dört yana karışık (XY)": ((2, 2, 50), (0, 0, 0), (0, 50, 50), (70, 50, 0), True, 2, 2, 360, 360),
    "İki yana yarım tur (X)": ((2, 2, 50), (0, 0, 0), (0, 10, 10), (70, 50, 0), False, 2, 0, 180, 0),
    "Çift kıvılcım": ((2, 2, 50), (0, 0, 0), (0, 50, 50), (70, 50, 0), True, 0, 0, 720, 0),
    "Sakin parıltı": ((8, 12, 90), (0, 10, 10), (0, 40, 40), (40, 25, 0), True, 0, 0, 360, 0),
    "Kesik vuruş": ((1, 1, 20), (0, 0, 0), (0, 5, 5), (80, 60, 0), False, 0, 0, 360, 0),
    "Sönen meteor": ((2, 6, 100), (0, 0, 0), (0, 90, 90), (70, 30, 0), False, 0, 0, 360, 0),
    "Yağmur (Y)": ((1, 3, 60), (0, 0, 0), (0, 60, 60), (60, 40, 0), True, 0, 0, 0, 360),
    "Uzun kuyruk iki yana": ((3, 12, 100), (0, 0, 0), (0, 75, 75), (60, 40, 0), True, 2, 0, 360, 0),
    "Hızlı dört yana": ((1, 4, 40), (0, 0, 0), (0, 25, 25), (60, 40, 0), True, 2, 2, 360, 360),
    "Spiral (XY yarım)": ((2, 2, 50), (0, 0, 0), (0, 10, 10), (70, 50, 0), False, 2, 2, 180, 180),
    "Çift tur (X)": ((2, 2, 50), (0, 0, 0), (0, 10, 10), (70, 50, 0), False, 2, 0, 720, 0),
    "Dışa uzun kuyruk": ((3, 12, 100), (0, 0, 0), (0, 75, 75), (60, 40, 0), False, 2, 0, 360, 0),
    "Yavaş akış": ((6, 20, 100), (0, 0, 0), (0, 60, 60), (50, 35, 0), False, 0, 0, 360, 0),
    "Parti karışık": ((1, 2, 35), (0, 0, 0), (0, 40, 40), (75, 55, 0), True, 2, 2, 360, 360),
    # v7.1: içinden geçen ve ters yönlü comet'ler
    "İçinden geçen (X)": ((2, 2, 50), (0, 0, 0), (0, 50, 50), (70, 50, 0), True, 2, 0, 360, 0),
    "İçinden geçen uzun kuyruk": ((3, 12, 100), (0, 0, 0), (0, 75, 75), (60, 40, 0), True, 2, 0, 360, 0),
    "Yavaş çift geçiş": ((6, 20, 100), (0, 0, 0), (0, 60, 60), (50, 35, 0), False, 2, 0, 360, 0),
    "Ortadan dışa": ((2, 2, 50), (0, 0, 0), (0, 10, 10), (70, 50, 0), False, 2, 0, -360, 0),
    "Ortadan dışa uzun kuyruk": ((3, 12, 100), (0, 0, 0), (0, 75, 75), (60, 40, 0), True, 2, 0, -360, 0),
    "Sağdan sola": ((2, 2, 50), (0, 0, 0), (0, 50, 50), (70, 50, 0), True, 0, 0, -360, 0),
    "Üçlü kıvılcım": ((2, 2, 50), (0, 0, 0), (0, 40, 40), (70, 50, 0), True, 0, 0, 1080, 0),
    "Dört bölüm (X)": ((2, 2, 50), (0, 0, 0), (0, 10, 10), (70, 50, 0), False, 4, 0, 360, 0),
}
# hazırla birlikte gelen ek ayarlar (panel kutuları)
FW_HAZIR_EK = {"İçinden geçen (X)": {"gecis": True}, "İçinden geçen uzun kuyruk": {"gecis": True}, "Yavaş çift geçiş": {"gecis": True}}
# eski (İngilizce) adlar: kayıtlı şovlar açılınca Türkçe karşılığına çevrilir
FW_ESKI = {"Firework Original": "Klasik kıvılcım", "Soft Spark": "Yumuşak kıvılcım", "Long Tail": "Uzun kuyruk", "Fast Spark": "Hızlı kıvılcım", "Off Shuffle": "Karışıksız sıra", "X Wings 2": "İki yana (X)", "Y Wings 2": "İki yana (Y)", "XY Wings 2": "Dört yana (XY)", "X Wings 2 Shuffle": "İki yana karışık (X)", "XY Wings 2 Shuffle": "Dört yana karışık (XY)", "X Wings 2 0-180": "İki yana yarım tur (X)", "Golden Violet": "Altın mor", "Electric Blue": "Elektrik mavisi", "Sunset Sky": "Gün batımı", "Amber Teal": "Amber turkuaz", "Pink Ocean": "Pembe okyanus", "Violet Gold": "Mor altın", "Blue Gold": "Mavi altın", "Red Ice": "Kırmızı buz", "Lime Purple": "Limon mor", "Cyan Coral": "Camgöbeği mercan", "Magenta Lime": "Magenta limon", "Royal Gold": "Kraliyet altını", "Tropical": "Tropik", "Fire Storm": "Ateş fırtınası", "Aurora": "Şafak", "Cherry Blossom": "Kiraz çiçeği", "Ocean Depths": "Derin okyanus", "Emerald Glow": "Zümrüt", "Rose Gold": "Gül altını", "Neon Party": "Neon parti", "Citrus": "Narenciye", "Ice Fire": "Buz ateş", "Ruby Gold": "Yakut altın", "Northern Lights": "Kuzey ışıkları"}
# hazır seçilince renkleri de gelir (Palet sonra değiştirilebilir)
FW_HAZIR_PALET = {"Klasik kıvılcım": "Altın mor", "Yumuşak kıvılcım": "Gül altını", "Uzun kuyruk": "Ateş fırtınası", "Hızlı kıvılcım": "Elektrik mavisi", "Karışıksız sıra": "Neon parti", "İki yana (X)": "Amber turkuaz", "İki yana (Y)": "Kuzey ışıkları", "Dört yana (XY)": "Tropik", "İki yana karışık (X)": "Kırmızı buz", "Dört yana karışık (XY)": "Kraliyet altını", "İki yana yarım tur (X)": "Gün batımı", "Çift kıvılcım": "Pembe okyanus", "Sakin parıltı": "Kiraz çiçeği", "Kesik vuruş": "Buz ateş", "Sönen meteor": "Derin okyanus", "Yağmur (Y)": "Zümrüt", "Uzun kuyruk iki yana": "Yakut altın", "Hızlı dört yana": "Magenta limon", "Spiral (XY yarım)": "Şafak", "Çift tur (X)": "Narenciye", "Dışa uzun kuyruk": "Camgöbeği mercan", "Yavaş akış": "Mavi altın", "Parti karışık": "Neon parti", "İçinden geçen (X)": "Elektrik mavisi", "İçinden geçen uzun kuyruk": "Ateş fırtınası", "Yavaş çift geçiş": "Kuzey ışıkları", "Ortadan dışa": "Neon parti", "Ortadan dışa uzun kuyruk": "Gün batımı", "Sağdan sola": "Amber turkuaz", "Üçlü kıvılcım": "Altın mor", "Dört bölüm (X)": "Tropik"}
FW_ATTR = ("Dimmer", "ColorRGB_R", "ColorRGB_G", "ColorRGB_B")


def _fw_hex(rgb):
    return "#%02x%02x%02x" % tuple(round(v * 2.55) for v in rgb)


def firework_temizle(k):
    k = dict(k, fw_hazir=FW_ESKI.get(k.get("fw_hazir"), k.get("fw_hazir")), fw_palet=FW_ESKI.get(k.get("fw_palet"), k.get("fw_palet")))
    h = FW_HAZIR.get(k.get("fw_hazir")) or FW_HAZIR["Klasik kıvılcım"]
    pal = FW_PALET.get(k.get("fw_palet")) or FW_PALET["Altın mor"]
    out = {"fw_hazir": k.get("fw_hazir") if k.get("fw_hazir") in FW_HAZIR else "Klasik kıvılcım",
           "fw_palet": k.get("fw_palet") if k.get("fw_palet") in FW_PALET else "Altın mor",
           "fw_shuffle": k.get("fw_shuffle", h[4]) is not False,
           "fw_ywings": int(_sayi(k.get("fw_ywings"), h[6], 0, 8)),
           "fw_yfaz": int(_sayi(k.get("fw_yfaz"), h[8], -1440, 1440)),
           "vurus": _sayi(k.get("vurus"), 3, 0.125, 32)}
    for s_ in range(3):
        n = s_ + 1
        out[f"fw_d{n}"] = _sayi(k.get(f"fw_d{n}"), h[3][s_], 0, 100)
        out[f"fw_w{n}"] = _sayi(k.get(f"fw_w{n}"), h[0][s_], 0, 3200)
        out[f"fw_tf{n}"] = _sayi(k.get(f"fw_tf{n}"), h[1][s_], 0, 100)
        out[f"fw_tt{n}"] = _sayi(k.get(f"fw_tt{n}"), h[2][s_], 0, 100)
        out[f"fw_g{n}"] = k.get(f"fw_g{n}") if k.get(f"fw_g{n}") in ("snap", "lineer", "sine") else "lineer"  # bu renge geçiş şekli
        c = k.get(f"fw_c{n}")
        out[f"fw_c{n}"] = c if _hex(c) else _fw_hex(pal[s_])
    # Karanlık ayrı 4. adım (duzenleyici fwDuzelt ile aynı): yoksa kuyruğun sönüp 0'da beklediği süre karanlığa taşınır, görünüş aynı kalır
    w4 = k.get("fw_w4")
    if w4 is None or str(w4).strip() == "":
        w3, tf, tt = out["fw_w3"], out["fw_tf3"], out["fw_tt3"]
        ort = (tf + tt) / 200
        if out["fw_d3"] > 0 or ort <= 0 or ort >= 1 or not w3:
            out["fw_w4"] = 0
        else:
            out["fw_w4"] = round(w3 * (1 - ort), 1)
            out["fw_w3"] = round(w3 * ort, 1)
            out["fw_tf3"] = min(100, round(tf / ort))
            out["fw_tt3"] = min(100, round(tt / ort))
    else:
        out["fw_w4"] = _sayi(w4, 0, 0, 3200)
    return out


def firework_komutlari(k):
    out = []
    seed = int(k.get("tohum") or 7)
    tohumlar = (seed, seed * 7 % 32749 + 1, seed * 13 % 32749 + 1)
    for g in k["gruplar"]:
        gk = _grup_komutu(g)
        if not gk:
            continue
        if k.get("bounce"):
            gc = dolma_komutlari(dict(k, yog=100), g, fn=fw_bounce_deger)
            if gc:
                out += gc
                continue
        if k.get("gecis"):
            gc = firework_gecis_komutlari(k, g)
            if gc:
                out += gc
                continue
        out += ["ClearSelection", gk] + MX_SIFIR
        dimsiz = dimmersiz_mi(g)
        for n in (1, 2, 3):
            out.append(_adim(n))
            out += _parlak_rgb(round(k[f"fw_d{n}"], 3), k[f"fw_c{n}"], dimsiz)
            ac = -100 if k.get(f"fw_g{n}") == "sine" else 0  # Sine: yumuşak (basepack'teki Sin gibi Accel / Decel -100)
            for a in FW_ATTR:
                out += [f'Attribute "{a}" At Acceleration {ac}', f'Attribute "{a}" At Deceleration {ac}']
        if k.get("fw_w4"):  # 4. adım: karanlık (dimmer 0, kuyruk rengi; keskin)
            out.append(_adim(4))
            out += _parlak_rgb(0, k["fw_c3"], dimsiz)
        if k.get("_hizyok"):
            out += [f'Attribute "{a}" At Measure %g' % k["vurus"] for a in FW_ATTR]
        elif k.get("_sm"):
            out += [f'Attribute "{a}" At SpeedMaster {k["_sm"]}' for a in FW_ATTR] + [f'Attribute "{a}" At Measure %g' % k["vurus"] for a in FW_ATTR]
        else:  # eklentideki gibi: Measure (döngü) + Speed 60 BPM (dimmer efektleri gibi sabit)
            out += [f'Attribute "{a}" At Measure %g' % k["vurus"] for a in FW_ATTR] + [f'Attribute "{a}" At Speed BPM {DIMMER_BPM}' for a in FW_ATTR]
        for n in (1, 2, 3, 4) if k.get("fw_w4") else (1, 2, 3):
            out.append(_adim(n))
            out += [f'Attribute "{a}" At Width %g' % k[f"fw_w{n}"] for a in FW_ATTR]
        # geçişler: Shuffle açıkken "Transition a Thru b" fikstürlere karışık dağılır
        if k["fw_shuffle"]:
            out += [f'Set Selection MAtricks "{ax}Shuffle" {t}' for ax, t in zip("XYZ", tohumlar)]
        if k.get("fw_w4"):
            out.append(_adim(4))
            out += [f'Attribute "{a}" At Transition 0' for a in FW_ATTR]
        for n in (1, 2, 3):
            out.append(_adim(n))
            if k.get(f"fw_g{n}") == "snap":  # keskin: geçiş yok
                out += [f'Attribute "{a}" At Transition 0' for a in FW_ATTR]
            else:
                out += [f'Attribute "{a}" At Transition %g Thru %g' % (k[f"fw_tf{n}"], k[f"fw_tt{n}"]) for a in FW_ATTR]
        out += MX_SIFIR
        if k["wings"]:
            out.append(f'Set Selection MAtricks "XWings" {k["wings"]}')
        if k["fw_ywings"]:
            out.append(f'Set Selection MAtricks "YWings" {k["fw_ywings"]}')
        f0, f1 = int(k.get("faz0") or 0), int(k.get("faz0") or 0) + int(k.get("faz") or 0)
        if f1 < f0:  # ters yön (Sağdan sola / Ortadan dışa): MA3'e eksi faz yerine "360 Thru 0"
            f0, f1 = f0 - f1 + f0, f0
        if k["fw_yfaz"]:  # grid fazı: X ve Y ayrı (eklentideki nx·X + ny·Y), MAtricks ile
            out += [f'Set Selection MAtricks "PhaseFromX" {f0}', f'Set Selection MAtricks "PhaseToX" {f1}',
                    'Set Selection MAtricks "PhaseFromY" 0', f'Set Selection MAtricks "PhaseToY" {k["fw_yfaz"]}']
        else:
            out += [f'Attribute "{a}" At Phase {f0} Thru {f1}' for a in FW_ATTR]
        out.append(_adim(1))
    return out


def hareket_kare(k):
    """Renklerden biri yön oklu mu: kaç kare (1 = yok). Toplam adım ~64'ü geçmesin: 192 adım x 320 piksellik
    grupta (rgb pix 160x2) MA3 donuyordu, sonraki efekt de gitmiyordu."""
    if not any(k.get(f"yon{n}") for n in (1, 2, 3, 4)):
        return 1
    return max(2, min(4, 64 // max(1, int(k["adim"]))))


def hareket_genislet(k, satirlar, M):
    """Yön oklu renkler: adım tablosu M kare olarak yazılır, her karede o renk kendi boyu kadar kayar (sol / sag sürekli,
    git gidip gelir). Faz M'ye bölünür, Measure M ile çarpılır: şerit bir kareyi gösterir, zamanla sıradaki kareye geçer.
    satirlar: her adım için (değer..., renk_no) demeti listesi; renk_no son eleman. Önizlemedeki pikselKare ile aynı."""
    N = len(satirlar)
    no = [r[-1] for r in satirlar]
    karanlik = next((r for r in satirlar if r[-1] == 0), None)
    # adım sırası arttıkça comet'in arkası: soldan sağa akarken arkası sol. Sola akarken ters.
    isaret = -1 if k.get("yayilim") == "sol" else 1
    out = []
    for m in range(M):
        kare = list(satirlar)
        for n in (1, 2, 3, 4):
            y = k.get(f"yon{n}")
            ix = [i for i in range(N) if no[i] == n]
            if not y or not ix:
                continue
            a, b = ix[0], ix[-1] + 1
            L = b - a
            if y == "git":
                o = math.floor(L * ((1 - abs(2 * m / M - 1)) - 0.5) + 0.5)  # JS Math.round ile aynı
            else:
                o = math.floor(L * m / M + 0.5) * (1 if y == "sol" else -1)
            o *= isaret
            if not o:
                continue
            dolgu = satirlar[a - 1] if o > 0 and a > 0 else satirlar[b] if o < 0 and b < N else karanlik or satirlar[-1]
            for i in range(a, b):
                kare[i] = dolgu
            for i in range(a, b):
                if 0 <= i + o < N:
                    kare[i + o] = satirlar[i]
        out += kare
    return out


GECIS_HUCRE = 16   # içinden geçen color shift: şerit en çok kaç parçaya bölünür
GECIS_KARE = 32    # en çok kaç adım (64'ü geçince rgb pix'te MA3 donuyordu)


def _hiz_satirlari(k, yumusak):
    if k.get("_hizyok"):
        return ["At Measure %g" % k["vurus"]] + ([] if yumusak else ["At Transition 0"])
    if k.get("_sm"):
        out = []
        for a in ATTR["piksel"]:
            out += [f'Attribute "{a}" At SpeedMaster {k["_sm"]}', f'Attribute "{a}" At Measure %g' % k["vurus"]]
        return out + ([] if yumusak else ["At Transition 0"])
    return ["At Speed Hz %.3f" % hz(DIMMER_BPM, k["vurus"])] + ([] if yumusak else ["At Transition 0"])


def gecis_hucreleri(g, eksen):
    """Grubun fikstürleri sırayla (X ya da Y'ye göre) en çok GECIS_HUCRE parçaya: [[fikstür...], ...]. Bilgi yoksa None."""
    fx = [f for f in GRUP_FIX.get(str(g).strip().replace('"', "").lower(), []) if str(f.get("fid") or "").strip()]
    if len(fx) < 2:
        return None
    a = "y" if eksen == "Y" else "x"
    if len({float(f.get(a) or 0) for f in fx}) < 2:  # grid bilgisi yok: grup sırası
        fx = sorted(fx, key=lambda f: int(f.get("sira") or 0))
    else:
        fx = sorted(fx, key=lambda f: (float(f.get(a) or 0), int(f.get("sira") or 0)))
    return _sutun_bol(fx, a, _cihaz_K(fx, a) or _esit_K(len(fx)))


CIHAZ_EN_COK = 24  # hücreler cihaz cihaz bölünürken en çok kaç cihaz (20 Jolt Bar = 20 parça)


def _cihaz_K(fx, a):
    """Hücre grubu birden çok cihazdan geliyorsa (Jolt Bar x20, Strike M x6) parçalar cihaz sınırına oturur:
    parça sayısı = cihaz sayısı (ya da katı, GECIS_HUCRE'yi geçmeden). 640 hücre 16'ya bölününce parça 1.25 bar oluyordu.
    Cihazlar eşit değilse ya da çok fazlaysa None (eski bölme)."""
    if not any("." in str(f.get("fid") or "") for f in fx):
        return None
    sut = {}
    for f in fx:
        sut.setdefault(float(f.get(a) or 0), set()).add(str(f["fid"]).split(".")[0])
    seg = []
    for v in sorted(sut):
        if seg and seg[-1][0] == sut[v]:
            seg[-1][1] += 1
        else:
            seg.append([sut[v], 1])
    S = len(seg)
    if not 2 <= S <= CIHAZ_EN_COK or len({c for _, c in seg}) != 1 or len({frozenset(p) for p, _ in seg}) != S:
        return None
    c = seg[0][1]
    m = max(x for x in range(1, c + 1) if c % x == 0 and (S * x <= max(GECIS_HUCRE, S)))
    return S * m


def _esit_K(n, kat=1):
    """n fikstürü eşit parçalara bölen en büyük hücre sayısı (en çok GECIS_HUCRE, kat'ın katı). 24 fikstür -> 12 (ikişer),
    16'dan büyük asal sayılarda bölünemez: 16 (eşit olmayan, en yakın). Hücreler eşit olmayınca bloklar yamuk görünüyordu."""
    if n <= GECIS_HUCRE:
        return n
    for K in range(GECIS_HUCRE - GECIS_HUCRE % kat, kat - 1, -kat):
        if K >= GECIS_HUCRE // 2 and n % K == 0:
            return K
    return GECIS_HUCRE - GECIS_HUCRE % kat


def _sutun_bol(fx, a, K):
    """Sıralı fikstürleri K hücreye böler. Gridde aynı sütundaki (X'te aynı x) fikstürler hep aynı hücrede kalır
    (matriste bir sütun bölünüp yan sütunla karışmasın); sütun sayısı K'dan azsa hücre = sütun."""
    sut = {}
    for f in fx:
        sut.setdefault(float(f.get(a) or 0), []).append(f)
    if len(sut) < 2 or len(sut) == len(fx):
        return [fx[round(i * len(fx) / K):round((i + 1) * len(fx) / K)] for i in range(K)]
    S = [sut[v] for v in sorted(sut)]
    K = min(K, len(S))
    return [[f for c in S[round(i * len(S) / K):round((i + 1) * len(S) / K)] for f in c] for i in range(K)]


def gecis_kareleri(P, K, S, alt=1):
    """İçinden geçen iki comet: P(u) -> (r,g,b) 0-100 (u döngüde 0..1, comet'in bir fikstürdeki zamanı).
    Soldaki comet sağa, sağdaki sola, şeridin sonuna kadar gider (S: şeridin tamamı kaç döngü, 1 = bir döngüde
    bir uçtan öbür uca); üst üste binen yerde renkler toplanır (100'de kesilir). alt>1: her karede birkaç örnek alınıp en
    parlağı tutulur (kısa kıvılcım kareler arasında kaybolmasın). Dönen (F, [[(r,g,b) x F] x K])."""
    F = GECIS_KARE
    out = []
    for i in range(K):
        x = (i + 0.5) / K
        sat = []
        for f in range(F):
            en = None
            for a_ in range(alt):
                t = (f + a_ / alt) / F
                a, b = P(t - x * S), P(t - (1 - x) * S)
                v = tuple(min(100, round(p + q)) for p, q in zip(a, b))
                if en is None or sum(v) > sum(en):
                    en = v
            sat.append(en)
        out.append(sat)
    return F, out


def gecis_tablosu(k, K):
    """Color shift için: adım tablosundan P(u); renklerden biri preset ise None (preset karıştırılamaz)."""
    temel, _, _ = piksel_tablosu(k, 0)
    if any(_preset(r) for _, r in temel):
        return None
    N = len(temel)
    renk = [tuple(c * max(0, min(100, float(v))) / 100 for c in renk_degeri(r)) for v, r in temel]
    faz = (k["faz1"] - k["faz0"]) if k.get("faz1") is not None else 360 * k["tekrar"]
    F0, t = gecis_kareleri(lambda u: renk[int(math.floor((u % 1) * N)) % N], K, abs(faz) / 360 or 1)
    return F0, t


def fw_deger(k, cyc):
    """Comet'in bir fikstürdeki değeri (önizlemedeki fwDeger ile aynı, Shuffle'sız orta geçiş): (dimmer 0-1, (r,g,b) 0-100)."""
    W = [max(0.0, float(k.get(f"fw_w{n}") or 0)) for n in (1, 2, 3, 4)]
    T = sum(W)
    if not T:
        return 0.0, (0, 0, 0)
    u, s_ = (cyc % 1) * T, 0
    while s_ < 3 and u >= W[s_]:
        u -= W[s_]
        s_ += 1
    n = s_ + 1
    pn = s_
    while pn > 0 and not W[pn - 1]:
        pn -= 1
    if not pn:
        pn = 4
        while pn > 1 and not W[pn - 1]:
            pn -= 1
    D = lambda m: 0.0 if m == 4 else float(k.get(f"fw_d{m}") or 0) / 100
    C = lambda m: renk_degeri(k.get(f"fw_c{3 if m == 4 else m}") or "#ffffff")
    a = 0 if n == 4 else float(k.get(f"fw_tf{n}") or 0) / 100
    b = 0 if n == 4 else float(k.get(f"fw_tt{n}") or 0) / 100
    tr = a + (b - a) * 0.5
    gs = "snap" if n == 4 else k.get(f"fw_g{n}") or "lineer"
    t = u / W[s_] if W[s_] else 1
    g = t / tr if gs != "snap" and tr > 0 and t < tr else 1
    if gs == "sine" and g < 1:
        g = 0.5 - 0.5 * math.cos(math.pi * g)
    c1, c0, d1, d0 = C(n), C(pn), D(n), D(pn)
    return d0 + (d1 - d0) * g, tuple(c0[j] + (c1[j] - c0[j]) * g for j in range(3))


def _gecis_yaz(k, g, tablo_fn, faz_satiri):
    """Hücrelere kare kare RGB yazar (Phase 0). tablo_fn(K) -> (F, tablo) ya da None. Olmazsa None."""
    gk = _grup_komutu(g)
    hc = gecis_hucreleri(g, k["eksen"]) if gk else None
    if not hc:
        return None
    tb = tablo_fn(len(hc))
    if not tb:
        return None
    F, tablo = tb
    dimsiz = dimmersiz_mi(g)
    K = len(hc)
    out = ["ClearSelection", gk] + MX_SIFIR
    for i in range((K + 1) // 2):
        fx = hc[i] + (hc[K - 1 - i] if K - 1 - i != i else [])
        out += _kare_blok(fx, tablo[i], dimsiz=dimsiz)
    out += ["ClearSelection", gk] + MX_SIFIR + faz_satiri
    return out


def firework_gecis_komutlari(k, g):
    """Comet, içinden geçen: iki yandan gelen comet'ler ortada bitmez, karşı uca kadar gider (kare kare RGB)."""
    def P(u):
        d, c = fw_deger(k, u)
        return tuple(x * d for x in c)
    S = abs(int(k.get("faz") or 0)) / 360 or 1
    out = _gecis_yaz(k, g, lambda K: gecis_kareleri(P, K, S, alt=4), [f'Attribute "{a}" At Phase 0' for a in ATTR["piksel"]])
    if out is None:
        return None
    if k.get("_hizyok"):
        out += [f'Attribute "{a}" At Measure %g' % k["vurus"] for a in ATTR["piksel"]]
    elif k.get("_sm"):
        out += [f'Attribute "{a}" At SpeedMaster {k["_sm"]}' for a in ATTR["piksel"]] + [f'Attribute "{a}" At Measure %g' % k["vurus"] for a in ATTR["piksel"]]
    else:
        out += [f'Attribute "{a}" At Measure %g' % k["vurus"] for a in ATTR["piksel"]] + [f'Attribute "{a}" At Speed BPM {DIMMER_BPM}' for a in ATTR["piksel"]]
    return out + ["At Transition 100", _adim(1)]


def piksel_gecis_komutlari(k, g):
    """Karşılıklı color shift, içinden geçen: her hücreye kendi adım değerleri (Phase 0, hepsi aynı adımda).
    Baştan i. ve sondan i. hücre aynı değeri aldığı için birlikte seçilir. Olmazsa None (normal yazım)."""
    out = _gecis_yaz(k, g, lambda K: gecis_tablosu(k, K), ["At Phase 0"])
    if out is None:
        return None
    return out + _hiz_satirlari(k, True) + ["At Transition 100", _adim(1)]


def dolma_deger(k, x, t):
    """Dolma: bloklar bir uçtan kayıp öbür uçta üst üste dolar; dolunca biraz bekler, söner, baştan.
    x: fikstürün şeritteki yeri 0..1 (soldan), t: döngüde zaman 0..1. Dönen (parlaklık 0-1, renk).
    Yön (yayilim): sol = sağdan gelir sola dolar, sag = soldan gelir sağa dolar,
    dis = iki uçtan gelir ortada dolar, merkez = ortadan çıkar uçlarda dolar. Blok renkleri Renk 1-4 sırayla."""
    B = max(1, int(k.get("blok") or 4))
    y = k.get("yayilim", "sol")
    if y in ("dis", "merkez"):  # iki yarı ayna: her yarı kendi içinde dolar
        h = x * 2 if x < 0.5 else (1 - x) * 2  # 0 uç, 1 orta
        x, y = (1 - h, "sol") if y == "merkez" else (h, "sag")
        # dis: uçtan (h=0) gelir ortaya (h=1) dolar -> soldan sağa; merkez: ortadan gelir uca dolar
    if y == "sag":
        x = 1 - x
    # artık: bloklar sağdan (x=1) gelir, sola (x=0) dolar
    U = B * (B + 1) / 2  # toplam kayma (blok boyu birimiyle)
    BEK, SON = 1.0, 0.6  # dolu bekleme, karanlık
    L = U + BEK + SON
    z = (t % 1) * L
    R = [k.get("renk1"), k.get("renk2"), k.get("renk3"), k.get("renk4")]
    p = x * B  # fikstürün blok birimindeki yeri
    yer = int(min(B - 1, math.floor(p)))
    if z >= U + BEK:
        return 0.0, R[0]
    if z >= U:
        return 1.0, R[yer % 4]
    j, kalan = 0, z
    while j < B and kalan >= B - j:
        kalan -= B - j
        j += 1
    if yer < j:  # yerine oturmuş blok
        return 1.0, R[yer % 4]
    if j >= B:
        return 1.0, R[yer % 4]
    bas = B - kalan  # kayan bloğun sol kenarı (B'den j'ye iner)
    if bas <= p < bas + 1:  # fikstürün ortası kayan bloğun içinde mi
        return 1.0, R[j % 4]
    return 0.0, R[j % 4]


def gidip_donen_deger(k, x, t):
    """Gidip dönen comet: baş şeridin bir ucundan öbürüne gider, döner; kuyruk hep arkasında (yön değişince kuyruk da döner)."""
    temel, _, _ = piksel_tablosu(k, 0)
    H, G, T = parcalar(k)
    Nc = max(1, H + G + T)
    Lc = max(0.05, min(0.9, (k["bas_u"] + k["govde_u"] + k["kuyruk_u"]) / 100))
    t = t % 1
    hp, yon = (2 * t, 1) if t < 0.5 else (2 - 2 * t, -1)
    hp = -Lc * 0 + hp * (1 + Lc) - (Lc if yon < 0 else 0)  # baş uçtan tamamen çıkıp girsin
    d = (hp - x) * yon
    if d < 0 or d >= Lc:
        return 0.0, "#000000"
    v, r = temel[min(Nc - 1, int(d / Lc * Nc))]
    return v / 100, r


def bloklar_deger(k, x, t):
    """Bloklar: şerit blok sayısı kadar parçaya bölünür, bloklar Renk 1-4 sırayla, döngüde bir tur kayar (yön Yayılım)."""
    B = max(1, int(k.get("blok") or 4))
    R = [k.get("renk1"), k.get("renk2"), k.get("renk3"), k.get("renk4")]
    yon = -1 if k.get("yayilim") == "sol" else 1
    j = int(math.floor((x - yon * (t % 1)) * B)) % B
    return 1.0, R[j % 4]


def dolup_bosalma_deger(k, x, t):
    """Dolup boşalma: Blok kadar birim tek tek bir uçtan gelip öbür uçta üst üste birikir (dolma gibi); hepsi dolunca biraz
    bekler, sonra boşalır. Boşalma "geri": son gelen ilk çıkar, geldiği yere geri dönerek; "ileri": en uçtaki ilk çıkar,
    gittiği yönde devam ederek. Yön (Yayılım) dolma ile aynı; renkler Renk 1-4 sırayla, her birim rengini taşır."""
    B = max(1, int(k.get("blok") or 6))
    y = k.get("yayilim", "sol")
    if y in ("dis", "merkez"):
        h = x * 2 if x < 0.5 else (1 - x) * 2
        x, y = (1 - h, "sol") if y == "merkez" else (h, "sag")
    if y == "sag":
        x = 1 - x
    # birimler sağdan (x=1) gelir, sola (yuva 0) birikir
    U = B * (B + 1) / 2
    BEK, SON = 1.0, 0.6
    z = (t % 1) * (2 * U + BEK + SON)
    R = [k.get("renk1"), k.get("renk2"), k.get("renk3"), k.get("renk4")]
    p = x * B
    yer = int(min(B - 1, math.floor(p)))
    if z < U:  # dolma
        j, kal = 0, z
        while j < B and kal >= B - j:
            kal -= B - j
            j += 1
        if yer < j:
            return 1.0, R[yer % 4]
        if j >= B:
            return 1.0, R[yer % 4]
        bas = B - kal
        return _yolda(k, bas <= p < bas + 1, kal, R[j % 4])
    if z < U + BEK:
        return 1.0, R[yer % 4]
    z -= U + BEK
    if z >= U:
        return 0.0, R[0]
    if k.get("bosal") == "ileri":  # en uçtaki (yuva 0) ilk çıkar, sola devam eder; sonra 1, 2...
        j, kal = 0, z
        while j < B and kal >= j + 1:
            kal -= j + 1
            j += 1
        if j >= B:
            return 0.0, R[0]
        if yer > j:
            return 1.0, R[yer % 4]
        bas = j - kal  # çıkan birimin sol kenarı (j'den -1'e)
        return _yolda(k, bas <= p < bas + 1, kal, R[j % 4])
    # geri: son gelen (yuva B-1) ilk çıkar, geldiği yere (sağa) döner; sonra B-2...
    j, kal = B - 1, z
    while j >= 0 and kal >= B - j:
        kal -= B - j
        j -= 1
    if j < 0:
        return 0.0, R[0]
    if yer < j:
        return 1.0, R[yer % 4]
    bas = j + kal
    return _yolda(k, bas <= p < bas + 1, kal, R[j % 4])


def _yolda(k, icinde, kal, renk):
    """Dolup boşalmada yoldaki (gelen / çıkan) birim. Strobe açıksa yolda titrer (her yarım hücrede yanıp söner; renkli ya da
    beyaz), yerine oturunca strobe biter, kendi rengiyle sabit yanar."""
    if not icinde:
        return 0.0, renk
    st = k.get("dstrobe")
    if not st:
        return 1.0, renk
    yan = int(kal * 2) % 2 == 0
    return (1.0 if yan else 0.0), ("#ffffff" if st == "beyaz" else renk)


def _bas_yer(k, x):
    """Bounce / VU: fikstürün başlangıçtan uzaklığı 0..1. sag: soldan başlar, sol: sağdan, dis: iki uçtan ortaya, merkez: ortadan uçlara."""
    y = k.get("yayilim", "sag")
    if y in ("dis", "merkez"):
        h = x * 2 if x < 0.5 else (1 - x) * 2  # 0 uç, 1 orta
        return h if y == "dis" else 1 - h
    return 1 - x if y == "sol" else x


def bounce_deger(k, x, t):
    """Bounce: Genişlik kadar blok bir uçtan öbürüne gider, uçlarda yavaşlayıp geri seker (bir döngü = git + gel).
    Yumuşak: blok kenarı söner gibi (0 = sert). Zemin işaretliyse blok dışı Renk 2."""
    p = _bas_yer(k, x)
    W = max(0.05, min(1.0, k.get("genis", 25) / 100))
    s = max(0.0, min(1.0, k.get("yumus", 30) / 100))
    t = t % 1
    N = int(k.get("radim") or 1)
    if N > 1:  # çok adımlı renk bounce: her geçiş bir renk, yön her geçişte döner; Zemin: renk arkasında kalır (boyar)
        R = [k.get("renk1"), k.get("renk2"), k.get("renk3"), k.get("renk4")]
        z = t * N
        j, u = int(z) % N, z - int(z)
        e = (1 - math.cos(math.pi * u)) / 2
        q = p if j % 2 == 0 else 1 - p
        sk = max(0.02, W * s)
        if k.get("zemin"):  # silme: baş geçtiği yeri bu rengin boyar, önü önceki renk
            c = -sk + e * (1 + 2 * sk)
            v = 1.0 if q <= c - sk else 0.0 if q >= c + sk else (c + sk - q) / (2 * sk)
            return 1.0, _karisim(R[(j - 1) % N], R[j], v)
        c = -W / 2 + e * (1 + W)
        d, a = abs(q - c), W / 2
        ic, dis = a * (1 - s), a * (1 + s)
        v = 1.0 if d <= ic else 0.0 if d >= dis else (dis - d) / (dis - ic)
        return v, R[j]
    tri = 2 * t if t < 0.5 else 2 - 2 * t
    e = (1 - math.cos(math.pi * tri)) / 2  # uçlarda yavaşlar: sekme hissi
    if k.get("cik", True):  # blok son fikstürden tamamen çıkar (söner), sonra geri gelir
        m = W / 2 * (1 + s)
        c = -m + e * (1 + 2 * m)
    else:
        c = W / 2 + e * (1 - W)
    d, a = abs(p - c), W / 2
    ic, dis = a * (1 - s), a * (1 + s)
    v = 1.0 if d <= ic else 0.0 if d >= dis else (dis - d) / (dis - ic)
    if k.get("zemin"):
        return 1.0, _karisim(k.get("renk2"), k.get("renk1"), v)
    return v, k.get("renk1")


def vu_deger(k, x, t):
    """VU: döngüde Blok kadar vuruş; her vuruşta seviye hızla bir tepeye çıkar (tepe her vuruşta farklı, Tohum), yavaş düşer.
    Yanan kısım baştan (Renk 1) tepeye (Renk 2) renk geçişli; Renk 3 tepe noktası, yavaş düşer."""
    p = _bas_yer(k, x)
    N = max(1, int(k.get("blok") or 4))
    z = (t % 1) * N
    h, u = int(z) % N, z - int(z)
    pk = 0.4 + 0.6 * rnd(int(k.get("tohum") or 7), h, 17)
    son = 0.8 if k.get("cik", True) else 1.0  # uçtan çıksın: vuruşun sonunda tamamen söner, kısa karanlık
    L = pk * u / 0.12 if u < 0.12 else pk * max(0.0, 1 - (u - 0.12) / (son - 0.12)) ** 1.6
    if p < L:
        return 1.0, _karisim(k.get("renk1"), k.get("renk2"), p)
    tepe = pk * (1 - max(0.0, u - 0.35) / 0.65 * 0.5)
    if abs(p - tepe) < 0.04:
        return 1.0, k.get("renk3")
    return 0.0, k.get("renk1")


KARE_SEKIL = {"bounce": bounce_deger, "vu": vu_deger, "dolma": dolma_deger, "gidip_donen": gidip_donen_deger, "bloklar": bloklar_deger, "dolup_bosalma": dolup_bosalma_deger}


def fw_bounce_deger(k, x, t):
    """Comet bounce: comet şeridin bir ucundan öbürüne gider, uçtan tamamen çıkar (kuyruğu da), sonra geri döner.
    Döngü = git + gel. Kuyruk uzunsa comet kısaltılır (kuyruk döngünün en çok çeyreği). Faz eksiyse ters uçtan başlar."""
    W = [max(0.0, float(k.get(f"fw_w{n}") or 0)) for n in (1, 2, 3, 4)]
    T = sum(W)
    lf = sum(W[:3]) / T if T else 0
    if not lf:
        return 0.0, "#000000"
    D = min(1.0, 0.25 / lf)
    Hs = 0.5 - lf * D if k.get("cik", True) else 0.5  # uçtan çıksın: kuyruk da çıkınca döner; kapalı: baş son fikstürde döner
    w = int(k.get("wings") or 0)
    if w >= 2:  # wings: her kanat kendi içinde gider-gelir, komşu kanat aynası
        sg = min(w - 1, int(x * w))
        x = x * w - sg
        if sg % 2:
            x = 1 - x
    if (k.get("faz") or 0) < 0:
        x = 1 - x

    def Q(s_):
        u = s_ / D
        if u < 0 or u >= lf:
            return (0.0, 0.0, 0.0)
        d, c = fw_deger(k, u)
        return tuple(v * d for v in c)
    en = (0.0, 0.0, 0.0)
    for a_ in range(3):  # kare arası kısa kıvılcım kaybolmasın: en parlak örnek
        tt = (t % 1) + a_ / (3 * 64)
        a, b = Q((tt - x * Hs) % 1), Q((tt - 0.5 - (1 - x) * Hs) % 1)
        v = tuple(min(100.0, p + q) for p, q in zip(a, b))
        if sum(v) > sum(en):
            en = v
    return 1.0, "#" + "".join("%02x" % round(c * 2.55) for c in en)


# Step flyout: ışık yalnız hareket ederken yanar. Her varyasyon: (ad, A adımları, B adımları); adım = (pan, tilt, dimmer)
# pan / tilt Boyut çarpanı (-1..1), dimmer 1 = Üst, 0 = Alt. A = tekler / sol yarı, B = çiftler / sağ yarı. Düzenleyicide SF_JS aynı.
SF_VARS = {
    "yukari_asagi": ("Tekler yukarı, çiftler aşağı (4)",
                     [(0, 1, 1), (0, 1, 0), (0, 0, 1), (0, 0, 0)], [(0, 0, 0), (0, -1, 1), (0, -1, 0), (0, 0, 1)]),
    "hepsi_yukari": ("Sırayla yukarı kalkar (4)",
                     [(0, 1, 1), (0, 1, 0), (0, 0, 1), (0, 0, 0)], [(0, 0, 0), (0, 1, 1), (0, 1, 0), (0, 0, 1)]),
    "pan_makas": ("Pan makas: tekler sağa, çiftler sola (4)",
                  [(1, 0, 1), (1, 0, 0), (0, 0, 1), (0, 0, 0)], [(0, 0, 0), (-1, 0, 1), (-1, 0, 0), (0, 0, 1)]),
    "pan_ayni": ("Pan sırayla aynı yöne (4)",
                 [(1, 0, 1), (1, 0, 0), (0, 0, 1), (0, 0, 0)], [(0, 0, 0), (1, 0, 1), (1, 0, 0), (0, 0, 1)]),
    "capraz": ("Çapraz X: yukarı-sağ / yukarı-sol (4)",
               [(1, 1, 1), (1, 1, 0), (0, 0, 1), (0, 0, 0)], [(0, 0, 0), (-1, 1, 1), (-1, 1, 0), (0, 0, 1)]),
    "zikzak": ("Zikzak: yukarı, aşağıya geçer, ortaya (6)",
               [(0, 1, 1), (0, 1, 0), (0, -1, 1), (0, -1, 0), (0, 0, 1), (0, 0, 0)],
               [(0, 0, 0), (0, -1, 1), (0, -1, 0), (0, 1, 1), (0, 1, 0), (0, 0, 1)]),
    "pan_zikzak": ("Pan zikzak: sağ, sola geçer, ortaya (6)",
                   [(1, 0, 1), (1, 0, 0), (-1, 0, 1), (-1, 0, 0), (0, 0, 1), (0, 0, 0)],
                   [(0, 0, 0), (-1, 0, 1), (-1, 0, 0), (1, 0, 1), (1, 0, 0), (0, 0, 1)]),
    "kose": ("Köşe: yukarı, sonra yana, ortaya (6)",
             [(0, 1, 1), (0, 1, 0), (1, 1, 1), (1, 1, 0), (0, 0, 1), (0, 0, 0)],
             [(0, 0, 0), (0, 1, 1), (0, 1, 0), (-1, 1, 1), (-1, 1, 0), (0, 0, 1)]),
}


def step_flyout_gruplari(g, k):
    """Grubun fikstürleri iki seçime: tekcift (1, 3, 5... / 2, 4, 6...) ya da yarim (sol yarı / sağ yarı)."""
    hc = gecis_hucreleri(g, k.get("eksen", "X"))
    if not hc:
        return None
    fx = [f for c in hc for f in c]
    if k.get("sf_dizi") == "yarim":
        h = (len(fx) + 1) // 2
        return fx[:h], fx[h:]
    return tuple([f for i, f in enumerate(fx) if sf_takim(i, len(fx), k) == t] for t in (0, 1))


def sf_takim(i, n, k):
    """Tek / çift dizilimde fikstürün takımı (0 = A, 1 = B): Grup kadar fikstür birlikte, Wings 2 ise sağ yarı ayna."""
    j = min(i, n - 1 - i) if int(k.get("sf_wings") or 0) >= 2 else i
    return (j // max(1, int(k.get("sf_grup") or 1))) % 2


def step_flyout_komutlari(k, g):
    """Step flyout: ışık yalnız hareket ederken yanar. Tilt (ya da Pan) Transition 100 ile adım boyunca kayar, Dimmer
    adımın başında açılır / söner (Transition 0). İki seçim aynı anda değil, sırayla hareket eder."""
    gr = step_flyout_gruplari(g, k)
    if not gr or not gr[0] or not gr[1]:
        return None
    b = int(k["boyut"])
    r = "Relative " if k.get("rel", True) else ""
    _, A, B = SF_VARS.get(k.get("sf_tip"), SF_VARS["yukari_asagi"])
    pan_var = any(p for p, _, _ in A + B)
    tilt_var = any(t for _, t, _ in A + B)
    gk = _grup_komutu(g)
    # mirror: grubun ters yarısında Pan / Tilt eksi gider (öteki pozisyon efektleri gibi)
    ters = set()
    if k.get("ayna_pan") or k.get("ayna_tilt"):
        yari = ayna_yarilar(g, k.get("ayna_eksen", "x"))
        if yari:
            ters = {str(f.get("fid")) for f in yari[1]}
    sp, st = (-1 if k.get("ayna_pan") else 1), (-1 if k.get("ayna_tilt") else 1)
    out = ["ClearSelection", gk] + MX_SIFIR
    for sec0, sira in zip(gr, (A, B)):
        for sec, (ip, it) in ((sec0, (1, 1)),) if not ters else (([f for f in sec0 if str(f.get("fid")) not in ters], (1, 1)),
                                                                 ([f for f in sec0 if str(f.get("fid")) in ters], (sp, st))):
            if not sec:
                continue
            out += ["ClearSelection", _fixture_komutu(sec)] + MX_SIFIR
            for n, (p, t, d) in enumerate(sira, 1):
                out.append(_adim(n))
                if pan_var:
                    out += [f'Attribute "Pan" At {r}{p * b * ip}', 'Attribute "Pan" At Transition 100']
                if tilt_var:
                    out += [f'Attribute "Tilt" At {r}{t * b * it}', 'Attribute "Tilt" At Transition 100']
                out += [f'Attribute "Dimmer" At {k["yog"] if d else k["alt"]}', 'Attribute "Dimmer" At Transition 0']
    out += ["ClearSelection", gk] + MX_SIFIR + ["At Phase 0"] + _hiz_satirlari(k, True) + [_adim(1)]
    return out


def kare_sayisi(fn, k=None):
    """Dolup boşalma iki kat yol yapar (dolar + boşalır): her birim adımı bir kare olsun diye daha çok kare (48-128)."""
    if fn is dolup_bosalma_deger:
        B = max(1, int((k or {}).get("blok") or 6))
        n = math.ceil(B * (B + 1) + 1.6) * (2 if (k or {}).get("dstrobe") else 1)  # strobe: kare başına yarım hücre
        return max(48, min(160, n))
    if fn is fw_bounce_deger:
        return 64
    return GECIS_KARE


def kare_x(k, i, K, fn=None):
    """Kare kare efektlerde hücrenin şeritteki yeri (0..1). MA3 Groups / Wings gibi: Grup = yan yana kaç hücre birlikte
    (tek hücre gibi), Wings = şerit kaç kanada bölünür, komşu kanat aynalı (her kanat efekti kendi içinde baştan oynar)."""
    G = max(1, int(k.get("kgrup") or 1))
    n = max(1, math.ceil(K / G))
    x = ((i // G) + 0.5) / n
    w = int(k.get("kwings") or 0)
    if w >= 2 and fn is not fw_bounce_deger:  # comet bounce'un kendi Wings'i var
        sg = min(w - 1, int(x * w))
        x = x * w - sg
        if sg % 2:
            x = 1 - x
    return round(x, 9)  # aynalı kanatlarda kayan nokta farkı sınırda bir yanı yakıp öbürünü söndürmesin


def kare_tablosu(k, K, fn, xs=None, ofs=None):
    """Hücre başına kare kare (r,g,b) 0-100 (renk x parlaklık x Parlaklık %); preset renk varsa None.
    xs: hücrelerin yeri (yoksa kare_x), ofs: hücrelerin zaman kayması (Y faz)."""
    if any(_preset(k.get(f"renk{n}")) for n in (1, 2, 3, 4)):
        return None
    F = kare_sayisi(fn, k)
    y = k["yog"] / 100
    out = []
    for i in range(K):
        x = xs[i] if xs else kare_x(k, i, K, fn)
        o = ofs[i] if ofs else 0.0
        sat = []
        for f in range(F):
            v, r = fn(k, x, (f / F - o) % 1)
            sat.append(tuple(round(c * v * y) for c in renk_degeri(r)))
        out.append(sat)
    return F, out


def dolma_tablosu(k, K):
    return kare_tablosu(k, K, dolma_deger)


def dolma_hucreleri(g, k):
    """Hücreler: blok sayısının katı (her blok eşit sayıda hücre), en çok GECIS_HUCRE."""
    hc = gecis_hucreleri(g, k["eksen"])
    if not hc:
        return None
    fx = [f for c in hc for f in c]
    B = max(1, int(k.get("blok") or 4))
    a = "y" if k.get("eksen") == "Y" else "x"
    n = len({float(f.get(a) or 0) for f in fx})
    n = n if 1 < n < len(fx) else len(fx)  # matris: sütun sayısı
    K = _cihaz_blok_K(fx, a, B) or (_esit_K(n, B) if n > GECIS_HUCRE else (max(B, (n // B) * B) if n >= B else n))
    return _sutun_bol(fx, a, K)


def _cihaz_blok_K(fx, a, B):
    """Dolma / dolup boşalma birden çok cihazın hücrelerinde: parçalar hem cihaz sınırına oturur hem Blok'un katı olur
    (20 Jolt Bar, Birim 5 / 10 / 20 -> 20 parça, her parça bir bar). Oturmuyorsa None (eski bölme)."""
    S = _cihaz_K(fx, a)
    if not S:
        return None
    sut = {}
    for f in fx:
        sut.setdefault(float(f.get(a) or 0), set()).add(str(f["fid"]).split(".")[0])
    seg = len({frozenset(v) for v in sut.values()})  # cihaz (sütun grubu) sayısı
    c = len(sut) // seg
    aday = {seg * m for m in range(1, c + 1) if c % m == 0} | {d for d in range(1, seg + 1) if seg % d == 0}
    aday = [K for K in aday if K % B == 0 and B <= K <= max(GECIS_HUCRE, seg)]
    return max(aday) if aday else None


def dolma_komutlari(k, g, dimmer=False, fn=None):
    """Kare kare piksel efektleri (dolma, gidip dönen, bloklar, dolup boşalma): her hücreye kendi adım değerleri (Phase 0).
    dimmer=True: yalnız Dimmer (parlaklık, Üst / Alt), renk yok."""
    fn = fn or KARE_SEKIL.get(k["sekil"], dolma_deger)
    gk = _grup_komutu(g)
    hc = (dolma_hucreleri(g, k) if fn in (dolma_deger, bloklar_deger, dolup_bosalma_deger) else gecis_hucreleri(g, k["eksen"])) if gk else None
    if not hc:
        return None
    K = len(hc)
    F = kare_sayisi(fn, k)
    xs = [kare_x(k, i, K, fn) for i in range(K)]
    ofs = [0.0] * K
    yf = float(k.get("kyfaz") or 0) % 360
    if yf:  # Y faz: her hücre satırlarına bölünür, alttaki satırlar zamanda kayar (satır sayısı en çok 8)
        ys = sorted({float(f.get("y") or 0) for c in hc for f in c})
        if 1 < len(ys) <= 8:
            yh, yx, yo = [], [], []
            for i, c in enumerate(hc):
                for r, yy in enumerate(ys):
                    p_ = [f for f in c if float(f.get("y") or 0) == yy]
                    if p_:
                        yh.append(p_), yx.append(xs[i]), yo.append(r / len(ys) * yf / 360)
            hc, xs, ofs, K = yh, yx, yo, len(yh)
    if dimmer:
        tablo = [[round(fn(k, xs[i], (f / F - ofs[i]) % 1)[0] * (k["yog"] - k["alt"]) + k["alt"]) for f in range(F)] for i in range(K)]
    else:
        tb = kare_tablosu(k, K, fn, xs, ofs)
        if not tb:
            return None
        tablo = tb[1]
    dimsiz = dimmersiz_mi(g)
    ayna = fn in (dolma_deger, bounce_deger, vu_deger, dolup_bosalma_deger) and k.get("yayilim") in ("dis", "merkez") \
        and not k.get("kgrup", 1) > 1 and not int(k.get("kwings") or 0) >= 2 and not any(ofs)
    out = ["ClearSelection", gk] + MX_SIFIR
    for i in range((K + 1) // 2 if ayna else K):
        fx = hc[i] + (hc[K - 1 - i] if ayna and K - 1 - i != i else [])
        out += _kare_blok(fx, tablo[i][:F], dimmer=dimmer, dimsiz=dimsiz)
    gec = 100 if fn in (gidip_donen_deger, bounce_deger, fw_bounce_deger) else 0  # gidip dönen yumuşak kayar; bloklar / dolma sert
    out += ["ClearSelection", gk] + MX_SIFIR + ["At Phase 0"] + _hiz_satirlari(k, True) + [f"At Transition {gec}", _adim(1)]
    return out


def ozel_piksel_komutlari(k, g):
    """Kare gerektirmeyen yeni color shift'ler (normal phaser): gökkuşağı akışı, zemin + parıltı."""
    gk = _grup_komutu(g)
    if not gk:
        return None
    y = k["yog"] / 100
    dimsiz = dimmersiz_mi(g)
    if k["sekil"] == "gokkusagi":
        renkler = [(100, 0, 0), (100, 100, 0), (0, 100, 0), (0, 100, 100), (0, 0, 100), (100, 0, 100)]
        gec, yay = 100, k["yayilim"] if k["yayilim"] != "rastgele" else "sag"
    else:  # zemin_parilti: Renk 1 zemin (Parlaklık'ın %35'i), Renk 2 parıltı; fikstürler karışık sırayla
        z, p_ = renk_degeri(k["renk1"]), renk_degeri(k["renk2"])
        renkler = [p_] + [tuple(c * 0.35 for c in z)] * 7
        gec, yay = 0, "rastgele"
    out = ["ClearSelection", gk] + MX_SIFIR
    for i, c in enumerate(renkler, 1):
        out.append(_adim(i))
        if not dimsiz:
            out.append('Attribute "Dimmer" At 100')
        out += [f'Attribute "ColorRGB_{n}" At {round(v * y)}' for n, v in zip("RGB", c)]
    faz = 360 * k["tekrar"]
    ym, faz_katman = yayilim_komutlari(dict(k, yayilim=yay), faz, k["eksen"])
    out += ym + _hiz_satirlari(k, True) + [f"At Transition {gec}"] + ([f"At {faz_katman}"] if faz_katman else []) + [_adim(1)]
    return out


def piksel_komutlari(k, bpm):
    out = []
    temel, ozel, kuyruk = piksel_tablosu(k, 0)  # rastgelelik adımlarda; Next ile piksel piksel yazım yok
    M = hareket_kare(k)
    if M > 1:  # yön oklu renkler: M kare
        sat = hareket_genislet(k, [(t, tb, no) for t, tb, no in zip(temel, k.get("_taban") or [(0, 0)] * len(temel), k["_nolar"])], M)
        temel, k["_taban"], k["_nolar"] = [x[0] for x in sat], [x[1] for x in sat], [x[2] for x in sat]
        k = dict(k, vurus=k["vurus"] * M)
    n = 0
    for g in k["gruplar"]:
        gk = _grup_komutu(g)
        if not gk:
            continue
        if k["sekil"] in ("gokkusagi", "zemin_parilti"):
            gc = ozel_piksel_komutlari(k, g)
            if gc:
                out += gc
                continue
        if k["sekil"] in KARE_SEKIL:
            gc = dolma_komutlari(k, g)
            if gc:
                out += gc
                continue
            _fid_yok(k, g, "akan color shift")
        if k["sekil"] == "cift_kuyruklu" and k.get("gecis"):
            gc = piksel_gecis_komutlari(k, g)
            if gc:
                out += gc
                continue
            _fid_yok(k, g, "tek yönlü comet")
        out += ["ClearSelection", gk] + MX_SIFIR
        dimsiz = dimmersiz_mi(g)
        nolar = k.get("_nolar") or []
        yumusak = any(k.get(f"gec{no}") != "snap" for no in set(nolar) if no)
        tabanlar = k.get("_taban") or []
        for i, (v, r) in enumerate(temel, 1):
            out.append(_adim(i))
            no = nolar[i - 1] if i - 1 < len(nolar) else 0
            tit = k.get(f"tit{no}", 0) / 100 if no else 0
            if tit > 0 and k["rastgele"] and i - 1 < len(tabanlar):
                # Titreme: adımın parlaklığı fikstürlere "a Thru b" ile karışık dağılır (MAtricks Shuffle, her adımda başka tohum).
                # Böylece her piksel her adımda başka parlaklıkta: kıvılcım gibi titrer. Eskiden bütün piksellere aynı değer
                # gidiyordu; desen comet'le birlikte kaydığı için masada titreme görünmüyordu (yalnız kesik çizgi gibi).
                tb, jg = tabanlar[i - 1]
                alt = round(tb * max(0.0, 1 - tit * (0.6 + 0.35 * jg)))
                out.append(f'Set Selection MAtricks "XShuffle" {(k["tohum"] * 31 + i * 97) % 9973 + 1}')
                out += _parlak_aralik(alt, round(tb), r, dimsiz)
                out.append('Set Selection MAtricks "XShuffle" 0')
            else:
                out += _parlak_rgb(v, r, dimsiz)
            if yumusak:  # renk başına geçiş: Snap keskin, Lineer adım boyunca geçer, Sine yumuşak (Accel / Decel -100)
                ilk = nolar[i - 1] and (i == 1 or nolar[i - 2] != nolar[i - 1])  # geçiş yalnız rengin ilk adımında (titreme keskin kalsın)
                g = k.get(f"gec{nolar[i - 1]}", "snap") if ilk else "snap"
                out.append(f"At Transition {0 if g == 'snap' else 100}")
                if g == "sine":
                    out += ["At Acceleration -100", "At Deceleration -100"]
        if ozel:  # kuyruğu piksel piksel: Next ile seçimde tek tek
            for p in range(n):
                out.append("Next")
                for s_ in kuyruk:
                    out += [_adim(s_ + 1)] + _parlak_rgb(ozel[(p, s_)], temel[s_][1], dimsiz)
            out += ["ClearSelection", gk] + MX_SIFIR
        e = k["eksen"]
        faz = (k["faz1"] - k["faz0"]) if k.get("faz1") is not None else 360 * k["tekrar"]
        if M > 1:
            faz = faz / M
        if k["sekil"] == "cift_kuyruklu":
            k = dict(k, yayilim="dis" if k["yayilim"] != "merkez" else "merkez")
        elif k["sekil"] == "havai_fisek":
            k = dict(k, yayilim="rastgele")
        ym, faz_katman = yayilim_komutlari(k, faz, e)
        out += ym
        if k["wings"] and not any("Wings" in x for x in ym):
            out.append(f'Set Selection MAtricks "{e}Wings" {k["wings"]}')
        if k["blocks"]:
            out.append(f'Set Selection MAtricks "{e}Block" {k["blocks"]}')
        if k["kayma"]:
            out.append(f'Set Selection MAtricks "{e}Shift" {k["kayma"]}')
        mx, mx_faz = mx_komutlari(k)
        out += mx
        if mx_faz:
            faz_katman = None
        if k.get("_hizyok"):
            out += ["At Measure %g" % k["vurus"]] + ([] if yumusak else ["At Transition 0"])
        elif k.get("_sm"):
            for a in ATTR["piksel"]:
                out += [f'Attribute "{a}" At SpeedMaster {k["_sm"]}', f'Attribute "{a}" At Measure %g' % k["vurus"]]
            if not yumusak:
                out.append("At Transition 0")
        else:
            out += ["At Speed Hz %.3f" % hz(DIMMER_BPM, k["vurus"])] + ([] if yumusak else ["At Transition 0"])  # piksel = dimmer: sabit 60 BPM
        out += ([f"At {faz_katman}"] if faz_katman else []) + [_adim(1)]
    return out


# ---------------- Otomatik pozisyon ----------------
# Hesap düzenleyicide (önizlemeyle aynı formül); buraya fikstür başına sonuç gelir: {fid, baz (preset no / None), pan, tilt}.
# baz varsa: önce o Position preset'i, üstüne göreli pan / tilt (At + / At -). Yoksa mutlak derece.
def _poz_deger(v, goreli):
    v = round(float(v or 0), 1)
    if not goreli:
        return f"At {v}"
    return f"At + {v}" if v >= 0 else f"At - {abs(v)}"


def gradyan_komutlari(liste, kaydet=None, ad=""):
    """Gradient renk: liste [{fid, r, g, b}] (0-100). Aynı renkli fikstürler tek seçimde yazılır; kaydet: Color preset 4.<no>'dan ilk boş."""
    gr, fidler = {}, []
    for x in liste or []:
        fid = str(x.get("fid") or "").strip()
        if not re.fullmatch(r"\d+(\.\d+)?", fid):
            continue
        try:
            c = tuple(round(max(0.0, min(100.0, float(x.get(k) or 0))), 1) for k in "rgb")
        except (TypeError, ValueError):
            continue
        fidler.append(fid)
        gr.setdefault(c, []).append(fid)
    out = ["ClearAll"]
    for (r, g, b), fl in gr.items():
        out.append("Fixture " + " + ".join(fl))
        out += [f'Attribute "ColorRGB_R" At {r:g}', f'Attribute "ColorRGB_G" At {g:g}', f'Attribute "ColorRGB_B" At {b:g}']
        out.append("ClearSelection")
    if kaydet and fidler:
        out.append("Fixture " + " + ".join(fidler))
        a = _ad30(ad, 24)
        out.append('Lua "local n=' + str(int(kaydet)) + ' local p=DataPool().PresetPools[4] while p[n] do n=n+1 end '
                   "Cmd('Store Preset 4.'..n..' /nc') Cmd('Label Preset 4.'..n..' \\034" + a + "\\034') "
                   "Printf('MuzikAnaliz: gradient color preset 4.'..n..' " + a + "')\"")
        out.append("ClearAll")
    return out, len(fidler)


def oto_poz_komutlari(liste, kaydet=None, ad=""):
    """liste: [{fid, baz, pan, tilt}]; kaydet: preset no (2.<no>'dan başlayarak ilk boş numaraya yazılır, üstüne yazılmaz)."""
    out, fidler = ["ClearAll"], []
    for x in liste or []:
        fid = str(x.get("fid") or "").strip()
        if not re.fullmatch(r"\d+(\.\d+)?", fid):
            continue
        fidler.append(fid)
        baz = x.get("baz")
        out.append(f"Fixture {fid}")
        if x.get("pp") is not None or x.get("tp") is not None:  # kalibrasyon matrisi: masadan okunan mutlak yüzde
            for at, k in (("Pan", "pp"), ("Tilt", "tp")):
                if x.get(k) is not None:
                    out.append(f'Attribute "{at}" At Absolute Percent {round(max(0.0, min(100.0, float(x[k]))), 2):g}')
            out.append("ClearSelection")
            continue
        if baz:
            out.append(f"At Preset 2.{int(baz)}")
        out.append(f'Attribute "Pan" {_poz_deger(x.get("pan"), bool(baz))}')
        out.append(f'Attribute "Tilt" {_poz_deger(x.get("tilt"), bool(baz))}')
        out.append("ClearSelection")
    if kaydet and fidler:
        out.append("Fixture " + " + ".join(fidler))
        a = _ad30(ad, 24)
        out.append('Lua "local n=' + str(int(kaydet)) + ' local p=DataPool().PresetPools[2] while p[n] do n=n+1 end '
                   "Cmd('Store Preset 2.'..n..' /nc') Cmd('Label Preset 2.'..n..' \\034" + a + "\\034') "
                   "Printf('MuzikAnaliz: auto position preset 2.'..n..' " + a + "')\"")
        out.append("ClearAll")
    return out, len(fidler)


def grup_guncelle_komutlari(eslesme):
    """Show taşıma 1: eski show'un group numaralarına bu mekânın fikstürleri yazılır (recipe'ler aynı group'u gösterdiği için
    cue'lar değişmeden yeni fikstürlere geçer). eslesme: [{eski: group no, yeni: group no/adı ya da fid listesi}]."""
    out = []
    for e in eslesme or []:
        eg = _grup_komutu(str(e.get("eski") or "").strip())
        if not eg or not eg.startswith("Group"):
            continue
        y = e.get("yeni")
        sec = _fixture_komutu([{"fid": f} for f in y]) if isinstance(y, list) and y else _grup_komutu(y) if y else None
        if not sec or sec == eg:
            continue
        out += ["ClearAll", sec, f"Store {eg} /o /nc"]
    return out + (["ClearAll"] if out else [])


def show_preset_komutlari(kutular, bpm, speed_master=None):
    """Show taşıma 2: All preset'i olan her kutu yeni fikstürlerle yeniden yazılır (kare kare efektler dahil)."""
    out = []
    for k in kutular or []:
        if not k.get("preset") or not (k.get("katmanlar") or k.get("temel")):
            continue
        out += kutu_preset_komutlari(k.get("katmanlar") or [], bpm, int(k["preset"]), k.get("ad") or "", speed_master,
                                     k.get("temel"), havuz=k.get("havuz") or 21)
    return out


def preset_mod_komutlari(havuz, no, mod):
    """Masadaki preset'i Universal ya da Global yapar (başka fikstür / tipte de çalışsın): preset programmer'a alınır,
    /ForceUniversal ya da /ForceGlobal ile kendi üstüne yeniden kaydedilir (selective veri silinir)."""
    h, n = int(havuz), int(no)
    secenek = {"universal": "/ForceUniversal", "global": "/ForceGlobal"}.get(str(mod).lower())
    if not secenek or not (1 <= h <= 25) or n < 1:
        return []
    return ["ClearAll", f"SelFix Preset {h}.{n}", f"At Preset {h}.{n}", f"Store Preset {h}.{n} {secenek} /o /nc", "ClearAll"]


def preset_kopya_komutlari(havuz, no, hedef_havuz, hedef_no, mod="", ad=""):
    """Masadaki bir preset'i (Dimmer / Position / Color ...) All preset havuzuna kopyalar: programmer'a alınır, hedefe
    kaydedilir (mod: '' olduğu gibi, global / universal: /ForceGlobal, /ForceUniversal)."""
    h, n, hh, hn = int(havuz), int(no), _all_havuz(hedef_havuz), int(hedef_no)
    if not (1 <= h <= 25) or n < 1 or hn < 1:
        return []
    sec = {"universal": " /ForceUniversal", "global": " /ForceGlobal"}.get(str(mod or "").lower(), "")
    out = ["ClearAll", f"SelFix Preset {h}.{n}", f"At Preset {h}.{n}", f"Store Preset {hh}.{hn}{sec} /o /nc"]
    if _ad30(ad):
        out.append(f'Label Preset {hh}.{hn} "{_ad30(ad)}"')
    return out + ["ClearAll"]
