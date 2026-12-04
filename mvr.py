"""MVR (My Virtual Rig) okuyucu: sahnedeki fikstürler, gruplar, yerler (3D) ve GDTF'ten kanallar.

MVR = zip: GeneralSceneDescription.xml + her fikstür tipi için .gdtf (o da zip: description.xml).
Çıktı exe'nin rig biçiminde (konsoldan okunan gibi): gruplar [{no, ad, fikstur:[{fid, x, y, z, tip, ad, sira}]}], tipler {tip: {ozellik..}}
ve 3D sahne: her fikstürün dünyadaki yeri (m), dönüşü (3x3), ışın açısı, pan / tilt aralığı.
Konsol bağlı değilken de rig, gruplar ve 3D önizleme buradan gelir.
"""
import io
import math
import re
import zipfile
import xml.etree.ElementTree as ET

BIRIM = 0.001  # MVR konumları mm


def _ad(e):
    return e.tag.split("}")[-1]


def _bul(e, ad):
    for c in e:
        if _ad(c) == ad:
            return c
    return None


def _metin(e, ad, vars_=""):
    c = _bul(e, ad)
    return (c.text or "").strip() if c is not None and c.text else vars_


# ---------------- matris: p' = p·R + o (satır vektör), R satırları u, v, w ----------------

BIRIM_M = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)), (0.0, 0.0, 0.0)


def matris(txt):
    """'{u1,u2,u3}{v1,v2,v3}{w1,w2,w3}{o1,o2,o3}' -> (R, o); o metreye çevrilir."""
    if not txt:
        return BIRIM_M
    g = re.findall(r"\{([^}]*)\}", txt)
    if len(g) < 4:
        return BIRIM_M
    try:
        s = [[float(x) for x in a.split(",")] for a in g[:4]]
    except ValueError:
        return BIRIM_M
    return (tuple(s[0][:3]), tuple(s[1][:3]), tuple(s[2][:3])), tuple(x * BIRIM for x in s[3][:3])


def _carp(a, b):
    """İki 3x3 (satır vektör düzeni): önce a, sonra b."""
    return tuple(tuple(sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)) for i in range(3))


def birlestir(ebeveyn, cocuk):
    """Çocuğun dünyadaki matrisi: önce çocuk, sonra ebeveyn."""
    (Rp, op), (Rc, oc) = ebeveyn, cocuk
    R = _carp(Rc, Rp)
    o = tuple(sum(oc[k] * Rp[k][j] for k in range(3)) + op[j] for j in range(3))
    return R, o


def yon(R, v=(0.0, 0.0, -1.0)):
    """Yerel vektörün dünyadaki yönü (GDTF: ışın yerel -Z'ye çıkar, dönmemiş fikstür aşağı bakar)."""
    return tuple(sum(v[k] * R[k][j] for k in range(3)) for j in range(3))


# ---------------- GDTF ----------------


def gdtf_oku(veri, mod=""):
    """GDTF zip baytları -> {ad, uretici, mod, ozellik:[...], hucre, isin_aci, pan:(min,max), tilt:(min,max)}."""
    try:
        z = zipfile.ZipFile(io.BytesIO(veri))
        kok = ET.fromstring(z.read("description.xml"))
    except Exception:
        return None
    ft = kok if _ad(kok) == "FixtureType" else next((e for e in kok.iter() if _ad(e) == "FixtureType"), None)
    if ft is None:
        return None
    out = {"ad": ft.get("Name") or ft.get("LongName") or "", "uretici": ft.get("Manufacturer") or "", "mod": "", "ozellik": [],
           "hucre": 0, "isin_aci": 25.0, "pan": (-270.0, 270.0), "tilt": (-135.0, 135.0)}
    modlar = [e for e in ft.iter() if _ad(e) == "DMXMode"]
    m = next((x for x in modlar if x.get("Name") == mod), modlar[0] if modlar else None)
    if m is not None:
        out["mod"] = m.get("Name") or ""
        oz, geo = [], set()
        for ch in m.iter():
            if _ad(ch) != "DMXChannel":
                continue
            if ch.get("Geometry"):
                geo.add(ch.get("Geometry"))
            for lc in ch.iter():
                if _ad(lc) == "LogicalChannel" and lc.get("Attribute"):
                    a = lc.get("Attribute")
                    if a not in oz:
                        oz.append(a)
                    if a in ("Pan", "Tilt"):
                        for cf in lc.iter():
                            if _ad(cf) == "ChannelFunction" and cf.get("PhysicalFrom") is not None:
                                try:
                                    p0, p1 = float(cf.get("PhysicalFrom")), float(cf.get("PhysicalTo"))
                                    out["pan" if a == "Pan" else "tilt"] = (min(p0, p1), max(p0, p1))
                                except (TypeError, ValueError):
                                    pass
                                break
        out["ozellik"] = sorted(oz)
        # hücreli cihaz: aynı attribute birden çok geometride (pixel bar)
        sayac = {}
        for ch in m.iter():
            if _ad(ch) == "DMXChannel":
                for lc in ch.iter():
                    if _ad(lc) == "LogicalChannel" and lc.get("Attribute"):
                        sayac[lc.get("Attribute")] = sayac.get(lc.get("Attribute"), 0) + 1
        out["hucre"] = max([n for a, n in sayac.items() if a.startswith("Color") or a == "Dimmer"] + [0]) if len(geo) > 2 else 0
        if out["hucre"] <= 1:
            out["hucre"] = 0
    out["hucre_yer"] = gdtf_hucreler(ft, m)
    for b in ft.iter():
        if _ad(b) == "Beam" and b.get("BeamAngle"):
            try:
                out["isin_aci"] = float(b.get("BeamAngle"))
            except ValueError:
                pass
            break
    return out


def gdtf_pos(txt):
    """GDTF Position '{a,b,c,x}{d,e,f,y}{g,h,i,z}{0,0,0,1}' (sütun vektör, mm) -> (R satır vektör düzeni, o metre)."""
    g = re.findall(r"\{([^}]*)\}", txt or "")
    try:
        M = [[float(x) for x in a.split(",")] for a in g[:3]]
        R = tuple(tuple(M[i][j] for i in range(3)) for j in range(3))
        return R, tuple(M[i][3] / 1000.0 for i in range(3))
    except (ValueError, IndexError):
        return BIRIM_M


def gdtf_hucreler(ft, mod=None):
    """Cihazın hücreleri (pixel / segment) ve cihaz içindeki yerleri: [{ad, konum [x,y,z] m}] belge sırasıyla.
    GeometryReference (pixel bar'da her pixel) varsa onlar; yoksa renk / dimmer kanalı olan geometriler."""
    geos = next((e for e in ft if _ad(e) == "Geometries"), None)
    if geos is None:
        return []
    ref, hepsi = [], {}

    def gez(e, M):
        for c in e:
            t = _ad(c)
            if not t.startswith("Geometry") and t not in ("Beam", "Axis", "FilterBeam", "FilterColor", "Inventory", "Display",
                                                          "Laser", "WiringObject", "Structure", "Support", "Magnet", "MediaServerLayer",
                                                          "MediaServerCamera", "MediaServerMaster", "FilterGobo", "FilterShaper"):
                continue
            Mc = birlestir(M, gdtf_pos(c.get("Position")))
            if t == "GeometryReference":
                ref.append({"ad": c.get("Name") or f"Hücre {len(ref) + 1}", "konum": [round(x, 4) for x in Mc[1]]})
                continue
            if c.get("Name"):
                hepsi[c.get("Name")] = [round(x, 4) for x in Mc[1]]
            gez(c, Mc)
    gez(geos, BIRIM_M)
    if len(ref) > 1:
        return ref
    out, gor = [], set()
    for ch in (mod.iter() if mod is not None else []):
        if _ad(ch) != "DMXChannel" or not ch.get("Geometry") or ch.get("Geometry") in gor:
            continue
        if any(_ad(lc) == "LogicalChannel" and (lc.get("Attribute") or "").startswith(("Color", "Dimmer")) for lc in ch.iter()):
            gor.add(ch.get("Geometry"))
            if ch.get("Geometry") in hepsi:
                out.append({"ad": ch.get("Geometry"), "konum": hepsi[ch.get("Geometry")]})
    return out if len(out) > 1 else []


def layoutlar(fikstur):
    """MVR'deki 3D yerlerden iki layout (MA3 layout biçiminde: eleman fid, x, y): Önden (x, yükseklik) ve Üstten (x, derinlik).
    Hücreli cihazlarda her hücre kendi yerinde (fid 301.1, 301.2...): pixel line'lar şeritler halinde görünür."""
    on, ust = [], []
    for f in fikstur:
        if not f.get("fid"):
            continue
        for h in f.get("hucreler") or [{"fid": f["fid"], "konum": f["konum"]}]:
            x, y, z = h["konum"]
            on.append({"fid": h["fid"], "x": round(x * 100, 1), "y": round(-z * 100, 1), "w": 0, "h": 0})
            ust.append({"fid": h["fid"], "x": round(x * 100, 1), "y": round(-y * 100, 1), "w": 0, "h": 0})
    return [{"no": "MVR1", "ad": "MVR onden", "eleman": on}, {"no": "MVR2", "ad": "MVR ustten", "eleman": ust}] if on else []


# ---------------- MVR ----------------


def oku(yol_ya_da_bayt):
    """MVR dosyası (yol ya da bayt) -> {"fikstur": [...], "gruplar": [...], "tipler": {...}, "katmanlar": [...], "truss": [...]}."""
    veri = yol_ya_da_bayt if isinstance(yol_ya_da_bayt, (bytes, bytearray)) else open(yol_ya_da_bayt, "rb").read()
    z = zipfile.ZipFile(io.BytesIO(veri))
    ad_gsd = next((n for n in z.namelist() if n.lower().endswith("generalscenedescription.xml")), None)
    if not ad_gsd:
        raise ValueError("MVR içinde GeneralSceneDescription.xml yok")
    kok = ET.fromstring(z.read(ad_gsd))
    gdtf_bellek = {}

    def gdtf(dosya, mod):
        a = (dosya, mod)
        if a not in gdtf_bellek:
            ad = next((n for n in z.namelist() if n.split("/")[-1].lower() == (dosya or "").split("/")[-1].lower()), None)
            if not ad and dosya and not dosya.lower().endswith(".gdtf"):
                ad = next((n for n in z.namelist() if n.split("/")[-1].lower() == (dosya + ".gdtf").lower()), None)
            gdtf_bellek[a] = gdtf_oku(z.read(ad), mod) if ad else None
        return gdtf_bellek[a]

    fikstur, gruplar, katmanlar, truss = [], {}, [], []

    def gez(e, M, katman, grup_yolu):
        for c in e:
            t = _ad(c)
            if t == "ChildList":
                gez(c, M, katman, grup_yolu)
                continue
            if t not in ("Fixture", "GroupObject", "Truss", "SceneObject", "Support", "VideoScreen", "Projector"):
                continue
            Mc = birlestir(M, matris(_metin(c, "Matrix")))
            ad = c.get("name") or ""
            if t == "GroupObject":
                gez(c, Mc, katman, grup_yolu + [ad or "Grup"])
                continue
            if t == "Truss":
                truss.append({"ad": ad, "konum": [round(x, 3) for x in Mc[1]], "R": [list(r) for r in Mc[0]]})
            if t != "Fixture":
                if _bul(c, "ChildList") is not None:
                    gez(c, Mc, katman, grup_yolu)
                continue
            spec, mod = _metin(c, "GDTFSpec"), _metin(c, "GDTFMode")
            g = gdtf(spec, mod) or {}
            fid = _metin(c, "FixtureID") or _metin(c, "FixtureIDNumeric") or ""
            adr = ""
            a = _bul(c, "Addresses")
            if a is not None:
                for x in a:
                    if _ad(x) == "Address" and x.text:
                        v = x.text.strip()
                        if "." in v:
                            adr = v
                        elif v.isdigit():
                            n = int(v) - 1
                            adr = f"{n // 512 + 1}.{n % 512 + 1:03d}"
                        break
            R, o = Mc
            tip = g.get("ad") or re.sub(r"\.gdtf$", "", spec.split("/")[-1], flags=re.I) or "Bilinmeyen"
            fikstur.append({"fid": fid, "ad": ad, "uuid": c.get("uuid") or "", "tip": tip, "mod": g.get("mod") or mod, "adres": adr,
                            "konum": [round(x, 4) for x in o], "R": [[round(v, 6) for v in r] for r in R],
                            "yon": [round(v, 4) for v in yon(R)], "isin_aci": g.get("isin_aci", 25.0),
                            "pan": list(g.get("pan", (-270, 270))), "tilt": list(g.get("tilt", (-135, 135))),
                            "katman": katman, "gruplar": list(grup_yolu)})
            if g.get("hucre_yer") and fid:  # hücreler dünyada: cihazın matrisiyle
                fikstur[-1]["hucreler"] = [{"fid": f"{fid}.{i}", "ad": h["ad"], "konum": [round(v, 4) for v in birlestir(Mc, (BIRIM_M[0], tuple(h["konum"])))[1]]}
                                           for i, h in enumerate(g["hucre_yer"], 1)]
            for gy in grup_yolu:
                gruplar.setdefault(gy, []).append(len(fikstur) - 1)
            if _bul(c, "ChildList") is not None:
                gez(c, Mc, katman, grup_yolu)

    for L in kok.iter():
        if _ad(L) == "Layer":
            ad = L.get("name") or f"Katman {len(katmanlar) + 1}"
            katmanlar.append(ad)
            gez(L, matris(_metin(L, "Matrix")), ad, [])
    # fikstür tipleri (konsoldan okunan biçimde)
    tipler = {}
    for f in fikstur:
        if f["tip"] not in tipler:
            g = next((v for (s, m), v in gdtf_bellek.items() if v and v.get("ad") == f["tip"]), None) or {}
            oz = g.get("ozellik") or []
            tipler[f["tip"]] = {"ozellik": oz, "hucre": g.get("hucre", 0), "mod": f["mod"], "hucre_oz": oz if g.get("hucre") else [], "ana_oz": [],
                                "isin_aci": g.get("isin_aci", 25.0), "uretici": g.get("uretici", "")}
    return {"fikstur": fikstur, "gruplar": _gruplar(fikstur, gruplar, katmanlar), "tipler": tipler, "katmanlar": katmanlar, "truss": truss}


def _izgara(fx):
    """Grubun fikstürlerine grid yeri: sahnedeki x (soldan sağa) ve y (arkadan öne) sırası; aynı hizadakiler aynı satır."""
    def sira(vs, adim=0.15):
        u = sorted(set(round(v / adim) for v in vs))
        return {k: i for i, k in enumerate(u)}
    xs = sira([f["konum"][0] for f in fx])
    ys = sira([-f["konum"][1] for f in fx])  # arka (y büyük) üstte
    out = []
    for i, f in enumerate(fx):
        out.append({"sira": i + 1, "x": xs[round(f["konum"][0] / 0.15)], "y": ys[round(-f["konum"][1] / 0.15)], "z": round(f["konum"][2] * 1000),
                    "fid": f["fid"], "tip": f["tip"], "ad": f["ad"], "dimmer": None})
    return out


def _gruplar(fikstur, grup_obj, katmanlar):
    """Grup sırası: MVR'deki gruplar, sonra birden çok katman varsa katmanlar, sonra her fikstür tipi ('Tüm <tip>')."""
    out, adlar = [], set()

    def ekle(ad, idx):
        fx = [fikstur[i] for i in idx if fikstur[i]["fid"]]
        if not fx or ad.lower() in adlar:
            return
        adlar.add(ad.lower())
        fx.sort(key=lambda f: (-f["konum"][1], f["konum"][0], f["konum"][2]))
        out.append({"no": str(len(out) + 1), "ad": ad, "fikstur": _izgara(fx), "kaynak": "mvr"})
    for ad, idx in grup_obj.items():
        ekle(ad, idx)
    if len(katmanlar) > 1:
        for k in katmanlar:
            ekle(k, [i for i, f in enumerate(fikstur) if f["katman"] == k])
    for t in sorted({f["tip"] for f in fikstur}):
        ekle(f"Tüm {t}", [i for i, f in enumerate(fikstur) if f["tip"] == t])
    # hücreli cihazlar: bütün hücreler 3D yerleriyle bir grupta (pixel efektleri için grid hazır)
    for t in sorted({f["tip"] for f in fikstur if f.get("hucreler")}):
        hc = [dict(h, tip=t) for f in fikstur if f["tip"] == t for h in f.get("hucreler") or []]
        if hc and f"{t} hücreler".lower() not in adlar:
            adlar.add(f"{t} hücreler".lower())
            hc.sort(key=lambda f: (-f["konum"][1], f["konum"][0], f["konum"][2]))
            out.append({"no": str(len(out) + 1), "ad": f"{t} hücreler", "fikstur": _izgara(hc), "kaynak": "mvr"})
    return out


# ---------------- MVR dışa aktarma (MA3'ten okunan patch) ----------------


def _rot_matris(rx, ry, rz):
    """Euler (derece, X sonra Y sonra Z) -> satır vektör düzeninde 3x3."""
    import math as _m
    a, b, c = (_m.radians(v) for v in (rx, ry, rz))
    Rx = ((1, 0, 0), (0, _m.cos(a), _m.sin(a)), (0, -_m.sin(a), _m.cos(a)))
    Ry = ((_m.cos(b), 0, -_m.sin(b)), (0, 1, 0), (_m.sin(b), 0, _m.cos(b)))
    Rz = ((_m.cos(c), _m.sin(c), 0), (-_m.sin(c), _m.cos(c), 0), (0, 0, 1))
    return _carp(_carp(Rx, Ry), Rz)


def yaz(patch, ad="MA3 patch"):
    """MA3'ten okunan patch -> MVR (zip baytları). Yalnız ana fikstürler (hücreler GDTF'ten gelir); GDTF dosyası eklenmez,
    GDTFSpec tip adıdır (MVR'yi açan program kendi kütüphanesinden eşler). Konum metre -> mm."""
    import uuid as _u
    from xml.sax.saxutils import escape as _e, quoteattr as _q
    fx = []
    for f in patch:
        if f.get("ust") or not f.get("fid") or "." in str(f.get("fid")):
            continue
        R = _rot_matris(*(f.get("don") or [0, 0, 0]))
        x, y, z = (v * 1000.0 for v in f.get("konum") or [0, 0, 0])
        m = "".join("{" + ",".join(f"{v:.6f}" for v in r) + "}" for r in R) + "{" + f"{x:.1f},{y:.1f},{z:.1f}" + "}"
        adr = ""
        a = str(f.get("adres") or "")
        if "." in a:
            try:
                u_, c_ = a.split(".")[:2]
                adr = f'<Addresses><Address break="0">{(int(u_) - 1) * 512 + int(c_)}</Address></Addresses>'
            except ValueError:
                pass
        fx.append(f'<Fixture name={_q(f.get("ad") or f.get("fid"))} uuid="{_u.uuid4()}"><Matrix>{m}</Matrix>'
                  f'<GDTFSpec>{_e((f.get("tip") or "Generic") + ".gdtf")}</GDTFSpec><GDTFMode>{_e(f.get("mod") or "")}</GDTFMode>'
                  f'<FixtureID>{_e(str(f["fid"]))}</FixtureID><FixtureIDNumeric>{_e(str(f["fid"]).split(".")[0])}</FixtureIDNumeric>{adr}</Fixture>')
    xml = ('<?xml version="1.0" encoding="UTF-8"?><GeneralSceneDescription verMajor="1" verMinor="6" provider="MuzikAnaliz">'
           f'<Scene><Layers><Layer name={_q(ad)} uuid="{_u.uuid4()}"><ChildList>{"".join(fx)}</ChildList></Layer></Layers></Scene></GeneralSceneDescription>')
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("GeneralSceneDescription.xml", xml)
    return b.getvalue()
