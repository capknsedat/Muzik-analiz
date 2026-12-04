"""Show hafızası: konsolda elle yazılmış cue'ları taşınabilir yapmak (hard value -> preset + recipe) ve exe hafızası ile
konsolu eşitlemek (eklenen / değişen / silinen cue'lar).

Girdi: ma3_canli.cue_icerik_oku çıktısı {seq: {ad, cueler: {cue: {ad, recipe, deger: {fid: {ozellik: [adımlar]}}, faz}}}}
Hafıza (show.json içinde "cue_iz"): {"seq.cue": {"iz": parmak izi, "ad": ..., "exe": exe'de değiştirildi mi}}
"""
import hashlib
import json

import efekt

POZ = {"Pan", "Tilt"}


def iz(cue):
    """Cue içeriğinin parmak izi (değerler + phaser fazları; ad hariç): içerik değişmedikçe aynı kalır."""
    d = {"d": cue.get("deger") or {}, "f": cue.get("faz") or {}, "r": int(cue.get("recipe") or 0)}
    return hashlib.sha1(json.dumps(d, sort_keys=True).encode()).hexdigest()[:10]


def _sira(f):
    try:
        return [int(x) for x in str(f).split(".")]
    except ValueError:
        return [10 ** 9]


def grup_bul(fidler, gruplar):
    """Cue'daki fikstürleri mevcut group'larla örter: tam eşleşen group varsa o, yoksa içi tamamen cue'da olan en büyük
    group'lardan açgözlü seçim. Dönüş (group no listesi, kalan fid'ler)."""
    hedef = {str(f) for f in fidler}
    gs = []
    for g in gruplar or []:
        fs = {str(x.get("fid")) for x in g.get("fikstur") or [] if x.get("fid") not in (None, "")}
        if fs:
            gs.append((str(g.get("no")), fs))
    for no, fs in gs:
        if fs == hedef:
            return [no], []
    secilen, kalan = [], set(hedef)
    for no, fs in sorted(gs, key=lambda x: -len(x[1])):
        if fs <= hedef and fs & kalan:
            secilen.append(no)
            kalan -= fs
        if not kalan:
            break
    return secilen, sorted(kalan, key=_sira)


def faz_yayilma(cue, fid_sira):
    """Phaser'ın fikstürler arası faz farkı (yayılma, derece): grup sırasında ilk ve son fikstürün fazı.
    Faz okunamadıysa None."""
    faz = cue.get("faz") or {}
    if not faz:
        return None
    out = {}
    for oz in {o for f in faz.values() for o in f}:
        dz = [faz.get(f, {}).get(oz) for f in fid_sira]
        dz = [x for x in dz if x is not None]
        if len(dz) >= 2 and max(dz) != min(dz):
            out[oz] = [dz[0], dz[-1]]
    return out or None


def _bos_numara(dolu, ilk):
    n = int(ilk)
    while n in dolu:
        n += 1
    dolu.add(n)
    return n


def plan(icerik, gruplar, havuz=21, dolu_preset=(), ilk_preset=201, ilk_grup=900):
    """Her cue için ne yapılacağı: {seq, cue, ad, durum, gruplar, yeni_grup (fid listesi), preset, phaser, yayilma, uyari}.
    durum: tasinir (preset + recipe yazılacak), recipe (zaten recipe'li, dokunulmaz), bos (değer yok)."""
    out = []
    dp = {int(x) for x in dolu_preset}
    dg = set()
    for g in gruplar or []:
        try:
            dg.add(int(float(g.get("no"))))
        except (TypeError, ValueError):
            pass
    for s, q in sorted(((k, v) for k, v in (icerik or {}).items() if not k.startswith("_")), key=lambda x: int(x[0])):
        for c, cu in sorted((q.get("cueler") or {}).items(), key=lambda x: float(x[0])):
            d = cu.get("deger") or {}
            satir = {"seq": int(s), "cue": c, "ad": cu.get("ad") or "", "iz": iz(cu), "gruplar": [], "yeni_grup": None,
                     "preset": None, "phaser": False, "yayilma": None, "uyari": []}
            if int(cu.get("recipe") or 0) > 0:
                satir["durum"] = "recipe"
            elif not d:
                satir["durum"] = "bos"
            else:
                satir["durum"] = "tasinir"
                fidler = sorted(d, key=_sira)
                gr, kalan = grup_bul(fidler, gruplar)
                if kalan:
                    no = _bos_numara(dg, ilk_grup)
                    satir["yeni_grup"] = {"no": no, "fidler": kalan}
                    gr = gr + [str(no)]
                satir["gruplar"] = gr
                satir["preset"] = f"{int(havuz)}.{_bos_numara(dp, ilk_preset)}"
                ozler = {o for v in d.values() for o in v}
                satir["phaser"] = any(len(a) > 1 for v in d.values() for a in v.values())
                satir["yayilma"] = faz_yayilma(cu, fidler)
                if satir["phaser"] and ozler & POZ:
                    satir["uyari"].append("Pozisyon phaser'ı: başka tip cihaza taşınırsa açıyı kontrol et")
                if kalan:
                    satir["uyari"].append(f"Group'ta olmayan {len(kalan)} fikstür: yeni Group {satir['yeni_grup']['no']} açılacak")
            out.append(satir)
    return out


def komutlar(pl, secili=None):
    """Plan -> MA3 komutları. Her taşınır cue: (gerekirse yeni group) -> cue programmer'a -> All preset'e kaydet ->
    recipe satırları (group + preset) -> Cook /MergeLowPriority (cue'daki değerler değişmez, recipe'ye bağlanır).
    Faz yayılması recipe satırının MAtricks Phase'ine yazılır (preset tek tip değerleri tutar)."""
    out = []
    for p in pl:
        if p.get("durum") != "tasinir" or (secili is not None and f"{p['seq']}.{p['cue']}" not in secili):
            continue
        s, c = p["seq"], p["cue"]
        yg = p.get("yeni_grup")
        if yg:
            out += ["ClearAll", efekt._fixture_komutu([{"fid": f} for f in yg["fidler"]]), f"Store Group {yg['no']} /o /nc",
                    f'Label Group {yg["no"]} "Seq{s} Cue{c}"']
        ad = (p.get("ad") or f"Cue {c}").replace('"', "")[:24]
        out += ["ClearAll", f"SelFix Sequence {s} Cue {c}", f"At Sequence {s} Cue {c}",
                f"Store Preset {p['preset']} /o /nc", f'Label Preset {p["preset"]} "S{s}.{c} {ad}"', "ClearAll"]
        out += efekt.recipe_komutlari(p["gruplar"], p["preset"], s, c)
        yay = p.get("yayilma")
        if yay:
            a, b = next(iter(yay.values()))
            for n in range(1, len(p["gruplar"]) + 1):
                yer = f"Sequence {s} Cue {c} Part 0.{n}"
                out += [f'Set {yer} Property "PhaseFrom" {a:g}', f'Set {yer} Property "PhaseTo" {b:g}']
    return out


def esitle(hafiza, icerik):
    """Exe hafızası ile konsolu karşılaştırır. hafiza: {"s.c": {iz, ad, exe}}; icerik: konsoldan okunan.
    Dönüş {ayni, eklenen, degisen, silinen, catisma}: her biri [{anahtar, ad}]."""
    hafiza = hafiza or {}
    konsol = {}
    okunan_seq = set()
    for s, q in (icerik or {}).items():
        if s.startswith("_"):
            continue
        okunan_seq.add(str(int(s)))
        for c, cu in (q.get("cueler") or {}).items():
            konsol[f"{int(s)}.{c}"] = {"iz": iz(cu), "ad": cu.get("ad") or ""}
    out = {"ayni": [], "eklenen": [], "degisen": [], "silinen": [], "catisma": []}
    for k, v in konsol.items():
        h = hafiza.get(k)
        if h is None:
            out["eklenen"].append({"anahtar": k, "ad": v["ad"]})
        elif h.get("iz") == v["iz"]:
            out["ayni"].append({"anahtar": k, "ad": v["ad"]})
        elif h.get("exe"):
            out["catisma"].append({"anahtar": k, "ad": v["ad"]})
        else:
            out["degisen"].append({"anahtar": k, "ad": v["ad"]})
    for k, h in hafiza.items():
        if k not in konsol and k.split(".", 1)[0] in okunan_seq:  # okunmayan sequence'in cue'su silinmiş sayılmaz
            out["silinen"].append({"anahtar": k, "ad": h.get("ad") or ""})
    for v in out.values():
        v.sort(key=lambda x: [float(y) for y in x["anahtar"].split(".", 1)])
    return out


def hafiza_guncelle(hafiza, icerik, secim=None):
    """Konsoldaki hali hafızaya alır (eşitle onayı). secim: {"anahtar": "konsol"|"exe"} çatışmalar için; exe seçilenlere
    dokunulmaz. Silinenler hafızadan çıkar."""
    h = dict(hafiza or {})
    secim = secim or {}
    okunan = set()
    for s, q in (icerik or {}).items():
        if s.startswith("_"):
            continue
        okunan.add(str(int(s)))
        for c, cu in (q.get("cueler") or {}).items():
            k = f"{int(s)}.{c}"
            if secim.get(k) == "exe":
                continue
            h[k] = {"iz": iz(cu), "ad": cu.get("ad") or "", "exe": False}
    for k in list(h):
        if k.split(".", 1)[0] in okunan and not any(k == f"{int(s)}.{c}" for s, q in icerik.items() if not s.startswith("_")
                                                      for c in (q.get("cueler") or {})):
            if secim.get(k) != "exe":
                del h[k]
    return h
