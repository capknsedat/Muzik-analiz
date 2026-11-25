"""Şeritleri Reaper projesine (.RPP) yazar ve Reaper'da düzenlenmiş projeyi geri okur.

Proje düzeni (TCHelper ekranındaki gibi):
  1. track  : şarkının kendisi (mp3)
  2.+ track : her şerit bir track, adı "ANA [go]", "KICK [flash]" ... (köşeli parantezdeki tür geri okumada kullanılır)
  item'lar  : go / gop olayları kısa item (yalnız başlangıcı önemli), flash / temp olayları aralık kadar uzun item
  region'lar: bölümler (intro 1, drop 1 ...); tempo şarkının BPM'i, ızgara ölçü başına oturur.
Item adı = olay adı; ANA şeridinde fade varsa adın sonuna " [f2.0]" eklenir.
Reaper'da item taşıyıp uzatıp silip ekleyebilirsin; dosyayı kaydedip uygulamada "Reaper'dan al" deyince
şeritler güncellenir.
"""
import os
import re
import shutil

import serit

TUR_RE = re.compile(r"^(.*?)\s*\[(go|gop|flash|temp|swap|cuecue|goto|go\+)\]\s*$", re.I)
TUR_AD = {"goto": "go", "go+": "gop"}  # MArkers tarzı token adları da kabul edilir: [Goto] [Go+] [Flash] [Temp]
FADE_RE = re.compile(r"\s*\[f([0-9.]+)\]\s*$")
# MArkers tarzı fade: "<giriş/çıkış>" ya da "<giriş>" (ör. "drop 1 <2/0.5>")
FADE2_RE = re.compile(r"\s*<\s*([0-9.]+)\s*(?:/\s*([0-9.]+))?\s*>")
# Elle cue numarası: "Q12 ad" ya da "#12 ad" -> cue 12 (aynı numara tekrar = o cue'ya geri dön; sıra dışı akış)
CUE_RE = re.compile(r"^\s*(?:Q|#)(\d+)\b\s*")
# TimecodeMate tarzı ad: "5 Chorus {Lights} 2/0.5" = cue 5, ad Chorus, şerit Lights, fade 2 sn, delay 0.5 sn
NO_RE = re.compile(r"^\s*(\d+)\s+(?=\S)")
SERIT_RE = re.compile(r"\s*\{([^}]+)\}\s*")
FD_RE = re.compile(r"\s+([0-9]+(?:\.[0-9]+)?)\s*/\s*([0-9]+(?:\.[0-9]+)?)\s*$")
KOMUT_RE = re.compile(r"\s*\[(?!f[0-9.]+\])([^\]]*)\]\s*")


def _col(hexcol):
    """#rrggbb -> Reaper'ın RPP içindeki renk sayısı (Windows biçimi: 0x01BBGGRR)."""
    h = hexcol.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return r | (g << 8) | (b << 16) | 0x1000000


def _kaynak_tur(dosya):
    return {".wav": "WAVE", ".flac": "FLAC", ".ogg": "VORBIS"}.get(os.path.splitext(dosya)[1].lower(), "MP3")


def _q(s):
    s = str(s).replace('"', "'").replace("\n", " ")
    return f'"{s}"'


def yaz(data, path):
    """data: seritler.json içeriği. mp3 projenin yanına kopyalanır (Reaper göreli yolla bulur)."""
    out_dir = os.path.dirname(os.path.abspath(path))
    period = 60.0 / data["bpm"]
    L = ['<REAPER_PROJECT 0.1 "7.0/muzik-analiz" 0']
    # İlk ölçü başı 0 değilse ızgara kaysın diye proje başında tempo işareti ölçü başına konur
    first_bar = data["olcu_baslari"][0] if data.get("olcu_baslari") else 0.0
    L.append(f"  TEMPO {data['bpm']} {data.get('olcu_basina_vurus', 4)} 4")
    L.append("  <TEMPOENVEX")
    L.append("    ACT 0 -1")
    bpb = int(data.get("olcu_basina_vurus", 4))
    fb = first_bar % (period * bpb)
    L.append(f"    PT 0.000000 {data['bpm']} 1")
    if fb > 0.001:  # ölçü işaretli tempo noktası: Reaper'ın ölçü çizgisi şarkının "1"ine oturur
        L.append(f"    PT {fb:.6f} {data['bpm']} 1 {(4 << 16) + bpb}")
    L.append("  >")
    # Region: her bölüm (intro 1, verse 1, nakarat 2 ...), bölüm rengiyle; tekrar eden bölümler aynı renk + numara
    bols = data.get("bolumler", [])
    for i, s in enumerate(bols, 1):
        rc = _col(s.get("renk") or serit.BOLUM_RENK.get(s.get("etiket", ""), "#888888"))
        L.append(f"  MARKER {i} {s['bas']:.6f} {_q(s['ad'] + ' (E' + str(s.get('enerji', '')) + ')')} 1 {rc} 1")
        L.append(f"  MARKER {i} {s['bit']:.6f} \"\" 1")
    # Marker: ANA şeridindeki her Goto cue (cue no + ad), ölçü başına oturmuş; MA3'teki cue'larla birebir
    ana = next((l for l in data["seritler"] if l["ad"] == "ANA"), None)
    if ana:
        mc = _col(ana.get("renk") or "#e9c46a")
        for j, e in enumerate(ana["olaylar"], len(bols) + 1):
            # Ad biçimi TimecodeMate kuralıyla aynı: "5 Chorus" = cue 5, adı Chorus (baştaki sayı cue numarası).
            # {Şerit} eklenmez: ANA zaten kendi track'inde, geri okurken iki kez eklenmesin.
            ad = re.sub(r"[\[\]{}]", "", e.get("ad", "")).strip()
            L.append(f"  MARKER {j} {e['bas']:.6f} {_q((str(e.get('cue', '')) + ' ' + ad).strip())} 0 {mc} 1")
    mp3 = data.get("mp3")
    if mp3 and os.path.exists(mp3):
        name = os.path.basename(mp3)
        dst = os.path.join(out_dir, name)
        if os.path.realpath(mp3) != os.path.realpath(dst):
            shutil.copy(mp3, dst)
        kan = [k for k in data.get("kanallar") or [] if os.path.exists(os.path.join(out_dir, k["dosya"]))]
        # Kanallar varsa orijinal susturulmuş gelir: kanalların toplamı şarkının kendisi, S ile tek kanal dinlenir
        L += ["  <TRACK", f"    NAME {_q('MUZIK')}"] + (["    MUTESOLO 1 0 0"] if kan else []) + [
              "    <ITEM", "      POSITION 0", f"      LENGTH {data['sure']:.6f}",
              f"      NAME {_q(name)}", f"      <SOURCE {_kaynak_tur(name)}", f"        FILE {_q(name)}", "      >", "    >", "  >"]
        if kan:
            L += ["  <TRACK", f"    NAME {_q('KANALLAR')}", "    ISBUS 1 1", f"    PEAKCOL {_col('#5c6b7a')}", "  >"]
            for i, k in enumerate(kan):
                L += ["  <TRACK", f"    NAME {_q(k['ad'])}", f"    PEAKCOL {_col(k['renk'])}",
                      f"    ISBUS {'2 -1' if i == len(kan) - 1 else '0 0'}",
                      "    <ITEM", "      POSITION 0", f"      LENGTH {data['sure']:.6f}", f"      NAME {_q(k['ad'])}",
                      f"      COLOR {_col(k['renk'])} B", "      <SOURCE MP3", f"        FILE {_q(k['dosya'])}", "      >", "    >", "  >"]
    for lane in data["seritler"]:
        col = _col(lane.get("renk") or "#888888")
        L += ["  <TRACK", f"    NAME {_q(lane['ad'] + ' [' + lane['tur'] + ']')}", f"    PEAKCOL {col}"]
        if not lane.get("acik", True):
            L.append("    MUTESOLO 1 0 0")
        for e in lane["olaylar"]:
            if lane["tur"] in ("go", "gop"):
                ln = max(0.05, period / 4)
            else:
                ln = max(0.02, e["bit"] - e["bas"])
            nm = e.get("ad", "")
            if lane["tur"] == "go" and e.get("gecikme"):
                nm = f"{nm} {e.get('fade', 0):g}/{e['gecikme']:g}"
            elif lane["tur"] == "go" and e.get("fade"):
                nm = f"{nm} [f{e['fade']:g}]"
            if lane["tur"] == "go" and e.get("komut"):
                nm = f"{nm} [{e['komut']}]"
            L += ["    <ITEM", f"      POSITION {e['bas']:.6f}", f"      LENGTH {ln:.6f}", f"      NAME {_q(nm)}",
                  f"      COLOR {col} B", f"      IGUID {{{e['id']}}}", "    >"]
        L.append("  >")
    L.append(">")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(L) + "\n")
    return path


def _tokens(line):
    return re.findall(r'"[^"]*"|\S+', line)


def known_ad(ad, known):
    return next((k for k in known if k.lower() == ad.lower()), ad)


def ad_coz(nm, tur):
    """olay adından (ad, cue, cue_sabit, fade, cikis, gecikme, komut) çıkarır.
    Desteklenen: "Q5 ad" / "#5 ad" / "5 ad" (go ve cuecue şeritlerinde cue no), "[f2]" ve "<2/1>" fade,
    "ad 2/0.5" sonda fade/delay (TimecodeMate), "[metin]" cue komutu."""
    fade, cikis, gecikme, komut = 0.0, None, 0.0, ""
    m = FADE_RE.search(nm)
    if m:
        fade = float(m.group(1))
        nm = FADE_RE.sub("", nm)
    m2 = FADE2_RE.search(nm)
    if m2:
        fade = float(m2.group(1))
        cikis = float(m2.group(2)) if m2.group(2) else None
        nm = FADE2_RE.sub("", nm).strip()
    m3 = FD_RE.search(nm)
    if m3:
        fade, gecikme = float(m3.group(1)), float(m3.group(2))
        nm = FD_RE.sub("", nm)
    mk = KOMUT_RE.search(nm)
    if mk:
        komut = mk.group(1).strip()
        nm = KOMUT_RE.sub(" ", nm)
    nm = nm.strip()
    cue, sabit = 1, False
    mq = CUE_RE.match(nm) or (NO_RE.match(nm) if tur in ("go", "cuecue") else None)
    if mq and tur in ("go", "cuecue"):
        cue, sabit = int(mq.group(1)), True
        nm = nm[mq.end():].strip()
    elif tur == "cuecue":  # cue cue: cue numarası adın sonundaki sayı ("Bas riff A 3")
        mc = re.search(r"(\d+)\s*$", nm)
        cue = int(mc.group(1)) if mc else 1
    return nm, cue, sabit, fade, cikis, gecikme, komut


def oku(path, data):
    """Reaper projesindeki şerit track'lerini okuyup data['seritler']'i günceller (diğer alanlar korunur).
    Track adında [tür] yoksa ve adı bilinen bir şeritse onun türü kullanılır; bilinmeyen track atlanır."""
    known = {ad: (tur, renk, acik) for ad, tur, renk, acik in serit.SERITLER}
    old = {L["ad"]: L for L in data["seritler"]}
    lanes, cur, item, depth, markers = [], None, None, 0, []
    with open(path, encoding="utf-8", errors="replace") as f:
        for raw in f:
            line = raw.strip()
            if line.startswith("<"):
                depth += 1
                tag = line[1:].split()[0]
                if tag == "TRACK":
                    cur = {"ad": None, "tur": None, "olaylar": [], "acik": True}
                elif tag == "ITEM" and cur is not None:
                    item = {}
                continue
            if line == ">":
                depth -= 1
                if item is not None and depth == 2:
                    if "POSITION" in item:
                        cur["olaylar"].append(item)
                    item = None
                elif cur is not None and depth == 1:
                    if cur["tur"]:
                        lanes.append(cur)
                    cur = None
                continue
            tk = _tokens(line)
            if not tk:
                continue
            if depth == 1 and tk[0] == "MARKER" and len(tk) >= 4:
                try:
                    if len(tk) < 5 or not (int(tk[4]) & 1):  # bölge değil, düz marker
                        markers.append({"POSITION": float(tk[2]), "NAME": tk[3].strip('"')})
                except ValueError:
                    pass
                continue
            if item is not None and depth == 3:
                if tk[0] in ("POSITION", "LENGTH"):
                    item[tk[0]] = float(tk[1])
                elif tk[0] == "NAME":
                    item["NAME"] = " ".join(tk[1:]).strip('"')
            elif cur is not None and depth == 2:
                if tk[0] == "NAME":
                    nm = " ".join(tk[1:]).strip('"')
                    m = TUR_RE.match(nm)
                    if m:
                        t = m.group(2).lower()
                        cur["ad"], cur["tur"] = m.group(1).strip(), TUR_AD.get(t, t)
                    elif nm in known:
                        cur["ad"], cur["tur"] = nm, known[nm][0]
                elif tk[0] == "MUTESOLO":
                    cur["acik"] = tk[1] == "0"
    # Reaper marker'ları: adında {Şerit} olan marker o şeride olay olur (TimecodeMate kuralı)
    for mk in markers:
        ms = SERIT_RE.search(mk["NAME"])
        if not ms:
            continue
        ad = ms.group(1).strip()
        hedef = next((c for c in lanes if c["ad"].lower() == ad.lower()), None)
        if hedef is None:
            hedef = {"ad": known_ad(ad, known), "tur": known.get(known_ad(ad, known), ("go",))[0], "olaylar": [], "acik": True}
            lanes.append(hedef)
        hedef["olaylar"].append({"POSITION": mk["POSITION"], "LENGTH": 0.0, "NAME": SERIT_RE.sub(" ", mk["NAME"]).strip()})
    new = []
    for c in lanes:
        prev = old.get(c["ad"], {})
        ev = []
        for it in sorted(c["olaylar"], key=lambda x: x["POSITION"]):
            nm, cue, sabit, fade, cikis, gecikme, komut = ad_coz(it.get("NAME", ""), c["tur"])
            bas = it["POSITION"]
            bit = bas if c["tur"] in ("go", "gop") else bas + it.get("LENGTH", 0.0)
            if c["tur"] in ("flash", "temp", "swap", "cuecue") and bit - bas < 0.01:
                bit = bas + 0.1
            e = serit.olay(bas, bit, nm, cue=cue, fade=fade)
            if sabit and c["tur"] == "go":
                e["cue_sabit"] = True
            if cikis is not None:
                e["cikis"] = cikis
            if gecikme:
                e["gecikme"] = gecikme
            if komut:
                e["komut"] = komut
            ev.append(e)
        k = known.get(c["ad"], (c["tur"], "#888888", ""))
        new.append({"id": prev.get("id") or serit._id(), "ad": c["ad"], "tur": c["tur"],
                    "renk": prev.get("renk") or k[1], "aciklama": prev.get("aciklama") or k[2],
                    "acik": c["acik"], "olaylar": ev, **{k: prev[k] for k in ("aday", "cue_sayisi", "restart", "blok_serit") if prev.get(k)}})
    data["seritler"] = new
    return serit.normalize(data)


# ---------------------------------------------------------------------------
# Hazır Reaper projesini açma: müzik item'ları, region / marker'lar (renkleriyle), proje başlangıç saati
# ---------------------------------------------------------------------------
SES_EXT = (".wav", ".mp3", ".flac", ".ogg", ".aif", ".aiff", ".m4a", ".mp4", ".mov", ".mkv", ".m4v", ".webm", ".wma", ".opus")


def _renk(v):
    """RPP renk sayısı (0x01BBGGRR, Windows) -> '#rrggbb'; 0 ya da bayraksız = Reaper'ın varsayılan rengi (None)."""
    try:
        c = int(v)
    except (TypeError, ValueError):
        return None
    if not c & 0x1000000:
        return None
    return "#%02x%02x%02x" % (c & 255, (c >> 8) & 255, (c >> 16) & 255)


def proje_oku(metin):
    """.rpp metnini çözer.
    Dönüş: {"offs": proje başlangıç saati (sn), "bpm", "bolgeler": [{ad,bas,bit,renk,no}], "markerlar": [{ad,t,renk,no}],
            "itemler": [{dosya, pos, uzun, soffs, hiz, track, sessiz}]}  (zamanlar Reaper timeline'ında, offs hariç)"""
    offs, bpm = 0.0, None
    bolge_acik, bolgeler, markerlar, itemler = {}, [], [], []
    yigin = []  # açık blok adları
    track, item, kaynak_dosya = None, None, None
    ltc = None  # Reaper'ın Timecode Generator item'ı: {pos, bas (STARTTIME sn), fps}
    for raw in metin.splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith("<"):
            tag = line[1:].split()[0] if len(line) > 1 else ""
            yigin.append(tag)
            if tag == "TRACK":
                track = {"ad": "", "sessiz": False}
            elif tag == "ITEM" and track is not None:
                item = {"pos": 0.0, "uzun": 0.0, "soffs": 0.0, "hiz": 1.0, "dosya": None, "track": track["ad"],
                        "sessiz": track["sessiz"]}
            continue
        if line == ">":
            tag = yigin.pop() if yigin else ""
            if tag == "ITEM" and item is not None:
                if item.get("ltc") is not None and ltc is None and not item["dosya"]:
                    ltc = {"pos": item["pos"], "bas": item["ltc"].get("bas", 0.0), "fps": item["ltc"].get("fps")}
                if item["dosya"] and track is not None:
                    item["track"], item["sessiz"] = track["ad"], item["sessiz"] or track["sessiz"]
                    itemler.append(item)
                item = None
            elif tag == "TRACK":
                track = None
            continue
        tk = _tokens(line)
        if not tk:
            continue
        k = tk[0]
        ust = yigin[-1] if yigin else ""
        try:
            if ust == "REAPER_PROJECT":
                if k == "PROJOFFS" and len(tk) > 1:
                    offs = float(tk[1])
                elif k == "TEMPO" and len(tk) > 1 and bpm is None:
                    bpm = float(tk[1])
                elif k == "MARKER" and len(tk) >= 4:
                    no, t, ad = int(tk[1]), float(tk[2]), tk[3].strip('"')
                    bay = int(tk[4]) if len(tk) > 4 else 0
                    renk = _renk(tk[5]) if len(tk) > 5 else None
                    if bay & 1:  # region: ilk satır başlangıç (adı ve rengiyle), ikinci satır bitiş
                        if no in bolge_acik:
                            b = bolge_acik.pop(no)
                            b["bit"] = t
                            bolgeler.append(b)
                        else:
                            bolge_acik[no] = {"no": no, "ad": ad, "bas": t, "bit": t, "renk": renk}
                    else:
                        markerlar.append({"no": no, "ad": ad, "t": t, "renk": renk})
            elif ust == "TRACK" and track is not None:
                if k == "NAME":
                    track["ad"] = " ".join(tk[1:]).strip('"')
                elif k == "MUTESOLO" and len(tk) > 1:
                    track["sessiz"] = tk[1] != "0"
            elif ust == "ITEM" and item is not None:
                if k == "POSITION":
                    item["pos"] = float(tk[1])
                elif k == "LENGTH":
                    item["uzun"] = float(tk[1])
                elif k == "SOFFS":
                    item["soffs"] = float(tk[1])
                elif k == "PLAYRATE":
                    item["hiz"] = float(tk[1])
                elif k == "MUTE" and len(tk) > 1:
                    item["sessiz"] = item["sessiz"] or tk[1] != "0"
            elif ust == "SOURCE" and item is not None and k in ("STARTTIME", "FRAMERATE") and len(tk) > 1:
                item.setdefault("ltc", {})["bas" if k == "STARTTIME" else "fps"] = float(tk[1])
            elif ust == "SOURCE" and item is not None and k == "FILE" and len(tk) > 1:
                f = " ".join(tk[1:]).strip('"')
                if os.path.splitext(f)[1].lower() in SES_EXT and not item["dosya"]:
                    item["dosya"] = f
        except (ValueError, IndexError):
            continue
    bolgeler.sort(key=lambda b: b["bas"])
    markerlar.sort(key=lambda m: m["t"])
    return {"offs": offs, "bpm": bpm, "bolgeler": bolgeler, "markerlar": markerlar, "itemler": itemler, "ltc": ltc}


def parcalar(pr):
    """Timeline'daki şarkılar: üst üste binen item'lardan (stem'ler, kopyalar) en uzun, susturulmamış olanı alınır.
    Her parça: item + o parçanın süresi içindeki region / marker'lar, şarkı zamanına çevrilmiş."""
    adaylar = sorted(pr["itemler"], key=lambda i: (i["sessiz"], -i["uzun"]))
    secilen = []
    for it in adaylar:
        a, b = it["pos"], it["pos"] + it["uzun"]
        es = next((s for s in secilen if min(b, s["pos"] + s["uzun"]) - max(a, s["pos"]) > 0.5 * min(it["uzun"], s["uzun"])), None)
        if es:  # aynı yerde başka dosya (video, mix, stem): kullanıcı hangisini sürüklerse o kullanılır
            es.setdefault("alt", []).append(it)
            continue
        secilen.append(it)
    secilen.sort(key=lambda i: i["pos"])
    out = []
    for n, it in enumerate(secilen):
        a, b = it["pos"], it["pos"] + it["uzun"]
        # tek parçalı projede item dışındaki region / marker'lar da alınır; çok parçalıda yalnız kendi aralığı
        tek = len(secilen) == 1
        cev = lambda t: (t - it["pos"]) * it["hiz"] + it["soffs"]  # timeline -> şarkı (kaynak dosya) zamanı
        bol = [{"ad": r["ad"], "renk": r["renk"], "bas": round(cev(max(r["bas"], a)), 4), "bit": round(cev(min(r["bit"], b)), 4)}
               for r in pr["bolgeler"] if tek or (r["bit"] > a + 0.05 and r["bas"] < b - 0.05)]
        bol = [r for r in bol if r["bit"] > r["bas"]]
        # şarkıdan önceki marker'lar (ör. 0'daki "1 bo") şarkının başına konur
        mk = [{"ad": m["ad"], "renk": m["renk"], "t": round(max(0.0, cev(m["t"])), 4), "once": cev(m["t"]) < -0.01}
              for m in pr["markerlar"] if (a - 0.01 <= m["t"] < b) or (tek and m["t"] < a) or (tek and m["t"] >= b)]
        lt = pr.get("ltc")
        # şarkı başının timecode'u: projede Timecode Generator varsa onun saati (MA3'e giden LTC), yoksa proje başlangıç saati
        sifir = it["pos"] - it["soffs"] / (it["hiz"] or 1)
        tc_bas = (lt["bas"] + sifir - lt["pos"]) if lt else (pr["offs"] + sifir)
        out.append({"dosya": it["dosya"], "track": it["track"], "pos": it["pos"], "uzun": it["uzun"],
                    "hiz": it["hiz"], "soffs": it["soffs"],
                    # şarkının (kaynak dosyanın) 0. saniyesinin timecode'u: MA3'teki hazır timecode'larla aynı saat
                    "tc_bas": round(tc_bas, 4), "fps": (lt or {}).get("fps"),
                    "dosyalar": [it["dosya"]] + [x["dosya"] for x in it.get("alt", [])],
                    "bolgeler": bol, "markerlar": mk, "sira": n + 1})
    return out


def proje_uygula(data, parca, rpp_ad=""):
    """Reaper'daki region / marker'ları şarkıya ekler. MA3'e giden şeritlere dokunmaz:
    marker'lar 'REAPER' adlı bulgu şeridine gelir (istersen MA3'E GİDEN'e sürüklersin)."""
    data["reaper"] = {"dosya": rpp_ad, "tc_bas": parca["tc_bas"], "fps": parca.get("fps"), "bolgeler": parca["bolgeler"],
                      "markerlar": parca["markerlar"], "track": parca.get("track", "")}
    data["seritler"] = [L for L in data.get("seritler", []) if L.get("ad") != "REAPER"]
    if parca["markerlar"]:
        ev = []
        for m in parca["markerlar"]:
            nm, cue, sabit, fade, cikis, gecikme, komut = ad_coz(m["ad"] or "marker", "go")
            e = serit.olay(m["t"], m["t"], nm or m["ad"] or "marker", cue=cue, fade=fade)
            if sabit:
                e["cue_sabit"] = True
            if m.get("renk"):
                e["renk"] = m["renk"]
            ev.append(e)
        data["seritler"].append({"id": serit._id(), "ad": "REAPER", "tur": "go", "renk": "#e05a5a",
                                 "aciklama": "Reaper projesindeki marker'lar" + (f" ({rpp_ad})" if rpp_ad else ""),
                                 "acik": True, "bulgu": True, "olaylar": ev})
    return data
