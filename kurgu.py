"""Senaryo: ışığı yazmaz (renk, yoğunluk, efekt yok); şarkının hangi yerinde hangi sequence'ın,
hangi cue mantığıyla (Goto / Temp + Off / cue cue / Go+) çalıştığını bölüm bölüm anlatır.
Look'ları programcı kendisi kurar; bu yalnızca timecode iskeletinin okunur hâlidir.
"""
import re

ROL = {"intro": "açılış", "verse": "anlatım", "groove": "akış", "build-up": "gerilim", "drop": "doruk",
       "nakarat": "doruk", "breakdown": "nefes", "outro": "kapanış"}
TOKEN = {"goto": "Goto", "off": "Off", "temp": "Temp", "flash": "Flash", "swap": "Swap", "go+": "Go+"}


def _base(etiket):
    return re.sub(r"\s*\d+$", "", etiket or "")


def _mantik(s, evs):
    kinds = {e[0] for e in evs}
    cues = sorted({e[2] for e in evs if e[0] == "goto" and e[2]})
    n_hit = sum(1 for e in evs if e[0] in ("goto", "go+", "temp", "flash", "swap") and (len(e) < 5 or e[4] != "Off"))
    if s["tur"] == "ana":
        return f"Goto cue {', '.join(map(str, cues))}"
    if s["tur"] == "adim":
        return f"{n_hit} Go+ (adım adım)"
    if "goto" in kinds and "off" in kinds:
        if len(cues) > 1:
            return f"{n_hit} vuruş, cue cue {cues[0]}-{cues[-1]} (her biri Goto, sonra Off)"
        return f"{n_hit} kez Goto {cues[0]} ... Off (aralık)"
    tok = {"temp": "Temp", "swap": "Swap"}.get(s["tur"], "Flash")
    return f"{n_hit} kez {tok} bas / bırak"


def senaryo(data, spec):
    """data: seritler.json, spec: serit.ma3_spec(data). Dönüş: {"bolumler": [...], "hikaye": [str]}"""
    bs = data.get("bolumler", [])
    out, hik = [], []
    if not spec:
        import serit
        spec = serit.ma3_spec(serit.normalize(data), ofsetli=False)
    kac = {}
    for b in bs:
        rol = _base(b["etiket"])
        kac[rol] = kac.get(rol, 0) + 1
        satir = []
        for s in spec["sequenceler"]:
            evs = [e for e in s["olaylar"] if b["bas"] - 0.05 <= e[1] < b["bit"] - 0.05]
            if not any(e[0] != "off" and (len(e) < 5 or e[4] != "Off") for e in evs):
                continue  # bu bölümde yalnız bitiş (Off) var: başlangıç önceki bölümde
            satir.append((s["no"], s.get("katman") or s["ad"], _mantik(s, evs)))
        not_ = ""
        if kac[rol] >= 2:
            not_ = (f" {kac[rol]}. kez geliyor: aynı sequence'lar çalışır ama ANA'da yeni cue numarası var, "
                    "istersen look'u ilkinden farklı kurarsın.")
        out.append({"ad": b["ad"], "rol": rol, "enerji": b.get("enerji"), "seq": satir})
        hik.append(f"{b['ad']} ({ROL.get(rol, rol)}, enerji {b.get('enerji')}): "
                   + ("; ".join(f"Seq {no} {ad}: {m}" for no, ad, m in satir) or "olay yok") + "." + not_)
    return {"bolumler": out, "hikaye": hik}
