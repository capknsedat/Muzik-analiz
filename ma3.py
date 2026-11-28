"""grandMA3 dışa aktarımı: timecode XML + kurulum macrosu + kurulum notu.

Üretilen klasör (analiz çıktısının içinde):
  grandma3/
    gma3_library/datapools/macros/<parca>_kurulum.xml    sequence'ları ve cue'ları açan macro
    gma3_library/datapools/timecodes/<parca>_tc.xml      cue'ları müziğe bağlayan timecode
    KURULUM.txt                                          konsola alma adımları

Sequence düzeni (numaralar --ma3-seq ile kayar, varsayılan 101'den başlar):
  101  <parca> ANA        bölüm / fraz / boşluk / riser cue'ları   (timecode: Goto cue)
  102+ <parca> KICK ...   vuruşa kilitli katmanlar, yalnızca olayı olanlar
       flaş katmanları: Cue 1 VURUS, Cue 2 SONUS (follow)       (timecode: Goto VURUS)
       adım katmanları: Cue 1-4 ADIM                            (timecode: Go+)

Cue'lar boş açılır: ışık görünümünü (renk, pozisyon, dimmer) kullanıcı kendi patch'ine göre
kaydeder; macro Store'u /merge ile yaptığı için tekrar çalıştırmak kayıtlı görünümü silmez.

XML biçimi grandMA3'ün kendi timecode dışa aktarımına göre (hedefler isimle:
ShowData.DataPools.Default.Sequences.<ad>). Henüz gerçek konsolda / onPC'de denenmedi.
"""
import os
import re
import unicodedata
import uuid
import xml.etree.ElementTree as ET

DATA_VERSION = "2.5.1.0"
SEQ_PATH = "ShowData.DataPools.Default.Sequences"

# katman -> (sequence adı, tür)  tür: "flas" (Goto VURUS) | "adim" (Go+)
LAYERS = [
    ("KICK_PULSE", "KICK", "flas"),
    ("SNARE_HIT", "SNARE", "flas"),
    ("IMPACT_FLASH", "IMPACT", "flas"),
    ("CRASH_FLASH", "CRASH", "flas"),
    ("OPENHAT_SWELL", "OPENHAT", "flas"),
    ("BASS_WASH", "BAS", "flas"),
    ("HAT_SPARKLE", "HAT", "adim"),
    ("TOM_CHASE", "TOM", "adim"),
    ("LEAD_CHASE", "LEAD", "adim"),
]
STEP_CUES = 4
MIN_GAP = {"flas": 0.06, "adim": 0.04}  # aynı katmanda bundan yakın olaylar tek olay sayılır

_TR = str.maketrans("çğıöşüÇĞİÖŞÜâîûÂÎÛ", "cgiosuCGIOSUaiuAIU")


def komut_temiz(s, maxlen=80):
    """cue komutu: kullanıcının yazdığı MA komutu; tırnak ve satır sonu atılır, ASCII'ye indirgenir"""
    s = unicodedata.normalize("NFKD", (s or "").translate(_TR)).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", re.sub(r'["\r\n;]', " ", s)).strip()[:maxlen]


def clean(s, maxlen=40):
    """Konsol için güvenli ad: ASCII harf, rakam, boşluk ve tire (nokta adres ayırıcıdır, kullanılmaz)."""
    s = unicodedata.normalize("NFKD", s.translate(_TR)).encode("ascii", "ignore").decode()
    s = re.sub(r"[^A-Za-z0-9 \-]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()[:maxlen].strip()


def not_temiz(s, maxlen=120):
    """Cue Note metni: tırnak içinde gittiği için ':' '.' '(' ')' '/' kalabilir; tırnak ve ters bölü çıkar."""
    s = unicodedata.normalize("NFKD", (s or "").replace("·", "/").translate(_TR)).encode("ascii", "ignore").decode()
    s = re.sub(r"[^A-Za-z0-9 \-:.()/]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()[:maxlen].strip()


def guid():
    return " ".join(f"{b:02X}" for b in uuid.uuid4().bytes)


def cue_label(c):
    ad = re.sub(r"\(ölçü (\d+)\)", r"olcu \1", c["ad"])
    return clean(f"{c['sequence']} - {ad}", 48)


def _thin(times, gap):
    out = []
    for t in sorted(times):
        if not out or t - out[-1] >= gap:
            out.append(t)
    return out


def build(an, seq_base=101, tc_no=101, exec_spec=None, name=None, rows=None):
    """Konsol nesnelerinin tarifini döndürür (yazmadan önce test edilebilsin diye ayrı)."""
    plan = an["isik"]
    song = clean(name or os.path.splitext(an["dosya"])[0], 20) or "Parca"
    labels, seen = [], set()
    for c in plan["cue_listesi"]:
        lab = cue_label(c) or f"Cue {c['cue']}"
        if lab in seen:
            lab = clean(f"{lab} {c['cue']}", 48)
        seen.add(lab)
        labels.append(lab)
    main = {"no": seq_base, "ad": f"{song} ANA", "tur": "ana",
            "cues": [{"no": c["cue"], "ad": lab, "fade": c["fade"]} for c, lab in zip(plan["cue_listesi"], labels)],
            "olaylar": [("goto", c["zaman"], c["cue"], lab) for c, lab in zip(plan["cue_listesi"], labels)]}
    seqs = [main]
    by_layer = {}
    for e in plan["timecode_olaylari"]:
        by_layer.setdefault(e["katman"], []).append(e["zaman"])
    no = seq_base + 1
    for layer, short, kind in LAYERS:
        if layer in ("BASS_WASH", "LEAD_CHASE"):
            continue  # nota başına yüzlerce olay timecode'u boğuyor; bas/lead haritadaki aralık satırlarıyla gelir
        times = _thin(by_layer.get(layer, []), MIN_GAP[kind])
        if not times:
            continue
        if kind == "flas":
            cues = [{"no": 1, "ad": "VURUS", "fade": 0.0}, {"no": 2, "ad": "SONUS", "fade": 0.0}]
            ev = [("goto", t, 1, "VURUS") for t in times]
        else:
            cues = [{"no": i, "ad": f"ADIM {i}", "fade": 0.0} for i in range(1, STEP_CUES + 1)]
            ev = [("go+", t, None, None) for t in times]
        seqs.append({"no": no, "ad": f"{song} {short}", "tur": kind, "katman": layer, "cues": cues, "olaylar": ev})
        no += 1
    n_isik = len(seqs)
    if rows:
        no = seqs[-1]["no"] + 1
        for hs in harita_sequences(rows, song):
            hs["no"] = no
            no += 1
            seqs.append(hs)
    gruplar = []
    for i in range(n_isik, len(seqs)):
        g = seqs[i]["grup"]
        if not gruplar or gruplar[-1][0] != g:
            gruplar.append((g, []))
        gruplar[-1][1].append(i)
    gruplar.append(("Işık", list(range(n_isik))))
    tcs = [{"no": tc_no, "ad": f"{song} TC", "idx": list(range(len(seqs))), "gruplar": gruplar}]
    return {"parca": song, "mp3_yol": an.get("mp3_yol"), "tc_no": tc_no, "tc_ad": f"{song} TC", "sure": an["sure"],
            "exec": exec_spec, "sequenceler": seqs, "timecodes": tcs}


def harita_sequences(rows, song):
    """Haritadaki her satır (harita.build_rows) altalta bir timecode satırı olur: kendi sequence'ına bağlı, cue'lar boş.
      hit satırı  -> her vuruşta Goto Cue 1 (VURUS)
      aralık satırı (döngü, vokal, efekt) -> aralığın başında Cue 1 (BASLA), sonunda Cue 2 (BITIS)
      Bölümler -> her bölüm kendi cue'su (cue adı = bölüm adı)"""
    out = []
    for grup, title, _col, spans, hits in rows:
        if grup == "Işık":
            continue  # bölüm / özel cue'lar zaten ana timecode'da
        short = clean(f"H {title}", 18)
        if title == "Bölümler":
            cues, ev = [], []
            for i, (t0, t1, _a, _c, txt) in enumerate(spans, 1):
                lab = clean(re.sub(r"\[.*?\]", "", txt), 40) or f"Bolum {i}"
                cues.append({"no": i, "ad": lab, "fade": 0.0})
                ev.append(("goto", float(t0), i, lab))
            kind = "bolum"
        elif hits and grup != "Enstrüman":
            times = _thin([float(t) for t in hits], MIN_GAP["flas"])
            cues = [{"no": 1, "ad": "VURUS", "fade": 0.0}]
            ev = [("goto", t, 1, "VURUS") for t in times]
            kind = "vurus"
        elif spans:
            cues = [{"no": 1, "ad": "BASLA", "fade": 0.0}, {"no": 2, "ad": "BITIS", "fade": 0.0}]
            ev = []
            for t0, t1, *_ in spans:
                ev.append(("goto", float(t0), 1, "BASLA"))
                ev.append(("goto", float(t1), 2, "BITIS"))
            kind = "aralik"
        else:
            continue
        if not ev:
            continue
        out.append({"no": 0, "ad": clean(title, 30), "tur": "harita", "katman": kind, "cues": cues, "olaylar": ev,
                    "satir": title, "grup": grup, "renk": _col})
    return out


def _ses_verisi(yol):
    """Konsola gidecek ses baytları: orijinal dosya, WAV'a ÇEVRİLMEZ. mp3'te yalnız baştaki ID3v2 etiketi
    (kapak resmi dahil) ve sondaki ID3v1 etiketi atılır; ses çerçevelerine dokunulmaz. wav / ogg aynen."""
    veri = open(yol, "rb").read()
    if os.path.splitext(yol)[1].lower() != ".mp3":
        return veri
    while veri[:3] == b"ID3" and len(veri) > 10:
        b = veri[6:10]
        boy = (b[0] & 0x7f) << 21 | (b[1] & 0x7f) << 14 | (b[2] & 0x7f) << 7 | (b[3] & 0x7f)
        boy += 10 + (10 if veri[5] & 0x10 else 0)  # başlık + varsa alt bilgi
        veri = veri[boy:]
    if len(veri) > 128 and veri[-128:-125] == b"TAG":
        veri = veri[:-128]
    return veri


SES_BLOK = 1024  # MA3 her <Block>'tan yalnız 1024 bayt alıyor (1026 yazınca her blokta 2 bayt kayıp: ses bozuluyordu)


def _ses_track(grp, yol, blok=SES_BLOK, bas=0.0):
    """Konsolun kendi dışa aktarımındaki gibi ses track'i: ses Base64 bloklar halinde gömülür, timecode
    içe alınınca Sounds havuzuna kendisi girer (konsolda dışa aktarılmış gerçek örnekten)."""
    import base64
    import ses
    yol = ses.konsol_mp3(yol)  # wav / mp4 sesi mp3 olarak gider (büyük wav konsola girmiyordu)
    ad = ses_ad(yol)
    veri = _ses_verisi(yol)
    adr = f"ShowData.MediaPools.Sounds.'{ad}'"
    tr = ET.SubElement(grp, "Track", Name=muzik_track_ad(yol), Guid=guid(), Target=f"ShowData.MediaPools.Sounds.{ad}", Play="", Rec="")
    dx = ET.SubElement(tr, "DependencyExport", Size="1")
    dep = ET.SubElement(dx, "Dependency", RelAddr=adr, RelAddrNum="14.2.6.1", Address=adr, AddressNum="14.2.6.1")
    snd = ET.SubElement(dep, "Sound", Name=ad, Guid=guid(), FileName=os.path.basename(yol), AutoStart="Yes",
                        AutoStop="Yes")
    bloklar = [veri[i:i + blok] for i in range(0, len(veri), blok)]
    fc = ET.SubElement(snd, "FileContent", Size=str(len(bloklar)))
    for b in bloklar:
        ET.SubElement(fc, "Block", Base64=base64.b64encode(b).decode())
    ek = {"Start": f"{bas:.3f}"} if bas and bas > 0 else {}  # TIME SHIFT: müzik timecode'da bu kadar geç başlar (konsolda denenecek)
    ET.SubElement(tr, "TimeRange", Guid=guid(), Duration="To End", Play="", Rec="", **ek)


def ses_ad(yol):
    """Sounds havuzundaki adı (köşeli parantez yok)."""
    return re.sub(r"[^A-Za-z0-9 _\-]", "_", os.path.splitext(os.path.basename(yol))[0])[:60]


def muzik_track_ad(yol):
    """Timecode içindeki müzik track'inin adı (boş kalırsa MA3 hedefi <...> diye gösteriyor ve kopyalar ayırt edilemiyordu)."""
    return "MUZIK " + ses_ad(yol)


def ses_tc_xml(yol, sure, path):
    """Yalnız ses track'i olan timecode: konsola içe alınınca ses Sounds havuzuna girer (canlı gönderimde kullanılır)."""
    root = ET.Element("GMA3", DataVersion=DATA_VERSION)
    tc = ET.SubElement(root, "Timecode", Name="MuzikAnaliz ses", Guid=guid(), Duration=f"{sure + TC_PAY:.3f}",
                       LoopCount="0", TCSlot="0", AutoStop="No", SwitchOff="Keep Playbacks",
                       TimeDisplayFormat="Default", FrameReadout="Default")
    grp = ET.SubElement(tc, "TrackGroup", Name="Ses", Play="", Rec="")
    _ses_track(grp, yol)
    _write(root, path)
    return ses_ad(yol)


TC_PAY = 2.0  # timecode süresi şarkıdan bu kadar uzun: son olaylar ve Auto Start/Stop sınırı kesilmesin


def timecode_xml(spec, tcinfo=None):
    """Tek timecode, haritadaki gibi gruplu satırlar. Hedefler sequence NUMARASIYLA (grandMA3'ün kendi dışa
    aktarımındaki gibi: Target ...Sequences.<no>, Object 12.12.0.5.<no>, cue adresi cue*1000)."""
    tcinfo = tcinfo or spec["timecodes"][0]
    root = ET.Element("GMA3", DataVersion=DATA_VERSION)
    tc = ET.SubElement(root, "Timecode", Name=tcinfo["ad"], Guid=guid(), Duration=f"{spec['sure'] + TC_PAY:.3f}",
                       LoopCount="0", TCSlot="0", AutoStop="No", SwitchOff="Keep Playbacks",
                       TimeDisplayFormat="Default", FrameReadout="Default")
    for gi, (gad, idx) in enumerate(tcinfo["gruplar"]):
        grp = ET.SubElement(tc, "TrackGroup", Name=gad, Play="", Rec="")
        if gi == 0:
            ET.SubElement(grp, "MarkerTrack", Name="Marker", Guid=guid())
            if spec.get("mp3_yol"):
                _ses_track(grp, spec["mp3_yol"], bas=float(spec.get("muzik_ofset") or 0))
        for s in (spec["sequenceler"][i] for i in idx):
            target = f"{SEQ_PATH}.{s['no']}"
            obj = f"12.12.0.5.{s['no']}"
            tr = ET.SubElement(grp, "Track", Name=s.get("satir") or s["ad"], Guid=guid(), Target=target,
                               Play="", Rec="")
            rng = ET.SubElement(tr, "TimeRange", Guid=guid(), Duration="To End", Play="", Rec="")
            sub = ET.SubElement(rng, "CmdSubTrack")
            for kind, t, cue_no, cue_ad, *durum in s["olaylar"]:
                status = "On"
                if kind in ("flash", "temp", "swap", "toggle"):
                    # Aralık: başta tuşa bas (On), sonda bırak. Bırakma iki biçimde yazılabilir:
                    # "durum": aynı token, RealtimeCmd Status="Off" (konsolun kaydettiği tuş bırakma)
                    # "off":   ayrı bir Off komutu (sequence'ı kapatır; Status farklı yorumlanırsa yedek)
                    tok = {"flash": "Flash", "swap": "Swap", "toggle": "Toggle"}.get(kind, "Temp")
                    if durum and durum[0] == "Off":
                        if spec.get("bitis", "off") == "off":
                            tok = "Off"
                        else:
                            status = "Off"
                    ev = ET.SubElement(sub, "CmdEvent", Name=tok, Time=f"{t:.3f}")
                    token, extra = tok, {}
                elif kind == "off":
                    ev = ET.SubElement(sub, "CmdEvent", Name="Off", Time=f"{t:.3f}")
                    token, extra = "Off", {}
                elif kind == "top":
                    ev = ET.SubElement(sub, "CmdEvent", Name="Top", Time=f"{t:.3f}")
                    token, extra = "Top", {}
                elif kind == "goto":
                    ev = ET.SubElement(sub, "CmdEvent", Name="Goto", Time=f"{t:.3f}", CueDestination=cue_ad)
                    token, extra = "Goto", {"ValCueDestination": f"{obj}.{cue_no * 1000}"}
                else:
                    ev = ET.SubElement(sub, "CmdEvent", Name="Go+", Time=f"{t:.3f}")
                    token, extra = "Go+", {}
                ET.SubElement(ev, "RealtimeCmd", Type="Key", Source="Original", UserProfile="0", User="1",
                              Status=status, IsRealtime="0", IsXFade="0", IgnoreFollow="0", IgnoreCommand="0",
                              Assert="0", IgnoreNetwork="0", FromTriggerNode="0", IgnoreExecTime="0",
                              IssuedByTimecode="0", FromLocalHardwareFader="1", IgnoreExecXFade="0",
                              IsExecXFade="0", Object=obj, ExecToken=token, **extra)
    return root


def macro_lines(spec, tc_files):
    """Önce zorunlu satırlar (cue'lar, adlar, timecode), en sonda isteğe bağlı ayarlar:
    onlardan biri konsolun sürümünde hata verse bile asıl kurulum tamamlanmış olur."""
    L = ["ClearAll"]
    for s in spec["sequenceler"]:
        n = s["no"]
        L.append(f"Store Sequence {n} Cue 1 Thru {len(s['cues'])} /m")
        for c in s["cues"]:
            L.append(f'Label Sequence {n} Cue {c["no"]} "{c["ad"]}"')
        L.append(f'Label Sequence {n} "{s["ad"]}"')
    for tci, tc_file in zip(spec["timecodes"], tc_files):
        L.append(f'Import Timecode {tci["no"]} "{tc_file}" /nc')
        L.append(f'Label Timecode {tci["no"]} "{tci["ad"]}" /nc')
    # isteğe bağlı
    main = spec["sequenceler"][0]
    for c in main["cues"]:
        if c["fade"] and c["fade"] > 0:
            L.append(f'Set Sequence {main["no"]} Cue {c["no"]} Property "CueInFade" {c["fade"]:.2f}')
        if c.get("gecikme"):
            L.append(f'Set Sequence {main["no"]} Cue {c["no"]} Property "CueInDelay" {c["gecikme"]:.2f}')
        if c.get("not"):
            L.append(f'Set Sequence {main["no"]} Cue {c["no"]} Property "Note" "{not_temiz(c["not"])}"')
        if c.get("komut"):
            L.append(f'Set Sequence {main["no"]} Cue {c["no"]} Property "Command" "{komut_temiz(c["komut"])}"')
    for s in spec["sequenceler"][1:]:
        if s["tur"] == "flas":
            L.append(f'Set Sequence {s["no"]} Cue 2 Property "TrigType" "Follow"')
        L.append(f'Set Sequence {s["no"]} Property "WrapAround" "Yes"')
        if s.get("restart") == "next":
            L.append(f'Set Sequence {s["no"]} Property "RestartMode" "Next Cue"')
    for i, s in enumerate(spec["sequenceler"], 1):
        if len(s.get("renk") or "") == 7:
            an = int(spec.get("app_base") or 901) + s.get("sira", i - 1)
            r, g, b = (int(s["renk"][k:k + 2], 16) for k in (1, 3, 5))
            L.append(f'Store Appearance {an} "{s["ad"]}" /o /nc')
            for k_, v_ in (("BackR", r), ("BackG", g), ("BackB", b), ("BackAlpha", 255)):  # özellik başına ayrı Set
                L.append(f'Set Appearance {an} Property "{k_}" {v_}')
            L.append(f"Assign Appearance {an} At Sequence {s['no']}")
    if spec["exec"]:
        page, ex = spec["exec"]
        for i, s in enumerate(spec["sequenceler"]):
            L.append(f"Assign Sequence {s['no']} At Page {page}.{ex + i}")
    return L


def macro_xml(spec, tc_files):
    root = ET.Element("GMA3", DataVersion=DATA_VERSION)
    m = ET.SubElement(root, "Macro", Name=f"{spec['parca']} kurulum", Guid=guid())
    for line in macro_lines(spec, tc_files):
        ET.SubElement(m, "MacroLine", Command=line, Wait="0.10")
    return root


def _write(root, path):
    ET.indent(root, space="    ")
    data = ET.tostring(root, encoding="unicode")
    with open(path, "w", encoding="utf-8") as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n' + data + "\n")


# --- grandMA3 plugin (Lua): macro yerine tek tıkla kurulum ---------------------------------------------
PLUGIN_DATA_VERSION = "1.9.3.3"


def lua_str(x):
    """Lua çift tırnaklı metin."""
    return '"' + str(x).replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'


LUA_TEMPLATE = r"""-- {baslik}: analiz sonucunu konsola kurar (sequence'lar, cue'lar, timecode).
-- Bu dosya analiz programı tarafından üretildi. Henüz gerçek konsolda denenmedi; ilk denemeyi onPC'de yapın.
local pluginName    = select(1, ...)
local componentName = select(2, ...)
local signalTable   = select(3, ...)
local myHandle      = select(4, ...)

local BASLIK = {baslik_lua}
local SARKI = {sarki}

-- Komut listesi: zorunlu olanlar kurulumun kendisi, isteğe bağlılar ayarlar (hata verirse kurulum yine tamamdır).
local function tamam(sonuc)
  if sonuc == nil then return true end
  local t = string.lower(tostring(sonuc))
  return t == "ok" or t == ""
end

local APP0 = 900

local function rgb(hex)
  return tonumber(hex:sub(2, 3), 16), tonumber(hex:sub(4, 5), 16), tonumber(hex:sub(6, 7), 16)
end

local function gorunumKomutlari(an, hex, ad)
  local r, g, b = rgb(hex)
  return {{
    string.format('Store Appearance %d "%s" /o /nc', an, ad),
    string.format('Set Appearance %d Property "BackR" %d', an, r),
    string.format('Set Appearance %d Property "BackG" %d', an, g),
    string.format('Set Appearance %d Property "BackB" %d', an, b),
    string.format('Set Appearance %d Property "BackAlpha" 255', an),
    string.format('Set Appearance %d Property "Color" "%.3f,%.3f,%.3f,1"', an, r / 255, g / 255, b / 255),
  }}
end

-- Timecode içindeki track'leri adlarına göre bulup şerit rengini verir (PDF'teki şerit renkleriyle aynı).
-- MA3 track'in rengini hedef sequence'ın görünümünden de alır; bu, track nesnesine ayrıca atamayı dener.
local function renkleTC(no)
  local renk = {{}}
  for i, s in ipairs(SARKI.seqler) do
    if s.renk and #s.renk == 7 then renk[s.satir or s.ad] = APP0 + i end
  end
  local okt, tcObj = pcall(function() return DataPool().Timecodes[no] end)
  if not okt or tcObj == nil then return 0 end
  local say = 0
  for _, grp in ipairs(tcObj:Children()) do
    local okc, izler = pcall(function() return grp:Children() end)
    if okc and izler then
      for _, trk in ipairs(izler) do
        local an = renk[trk.name]
        if an then
          local r = Cmd(string.format("Assign Appearance %d At %s", an, trk:ToAddr()))
          if not tamam(r) then
            pcall(function() trk:Set("Appearance", ShowData().Appearances[an]) end)
          end
          say = say + 1
        end
      end
    end
  end
  return say
end

local function komutlar(seq0, tc, sayfa, ex0)
  local z, o = {{}}, {{}}
  local bolumApp, bolumSay = {{}}, 0
  z[#z + 1] = "ClearAll"
  for i, s in ipairs(SARKI.seqler) do
    local n = seq0 + i - 1
    z[#z + 1] = string.format("Store Sequence %d Cue 1 Thru %d /m", n, #s.cues)
    for _, c in ipairs(s.cues) do
      z[#z + 1] = string.format('Label Sequence %d Cue %d "%s"', n, c.no, c.ad)
    end
    z[#z + 1] = string.format('Label Sequence %d "%s"', n, s.ad)
  end
  for i, s in ipairs(SARKI.seqler) do
    local n = seq0 + i - 1
    if i == 1 then
      for _, c in ipairs(s.cues) do
        if c.fade and c.fade > 0 then
          o[#o + 1] = string.format('Set Sequence %d Cue %d Property "CueInFade" %.2f', n, c.no, c.fade)
        end
        if c.gecikme and c.gecikme > 0 then
          o[#o + 1] = string.format('Set Sequence %d Cue %d Property "CueInDelay" %.2f', n, c.no, c.gecikme)
        end
        if c.nt and c.nt ~= "" then
          o[#o + 1] = string.format('Set Sequence %d Cue %d Property "Note" "%s"', n, c.no, c.nt)
        end
        if c.komut and c.komut ~= "" then
          o[#o + 1] = string.format('Set Sequence %d Cue %d Property "Command" "%s"', n, c.no, c.komut)
        end
      end
    else
      if s.tur == "flas" then
        o[#o + 1] = string.format('Set Sequence %d Cue 2 Property "TrigType" "Follow"', n)
      end
      o[#o + 1] = string.format('Set Sequence %d Property "WrapAround" "Yes"', n)
      if s.restart == "next" then
        o[#o + 1] = string.format('Set Sequence %d Property "RestartMode" "Next Cue"', n)
      end
    end
    -- renk: her şerit kendi rengiyle (PDF ve Reaper'daki renk). Appearance havuzunda 900+ kullanılır.
    if s.renk and #s.renk == 7 then
      local an = APP0 + i
      for _, k in ipairs(gorunumKomutlari(an, s.renk, s.ad)) do o[#o + 1] = k end
      o[#o + 1] = string.format("Assign Appearance %d At Sequence %d", an, n)
    end
    -- ANA cue'ları bölüm rengiyle (intro, build, drop ... PDF'teki bölüm şeridiyle aynı)
    for _, c in ipairs(s.cues) do
      if c.renk and #c.renk == 7 then
        local an = bolumApp[c.renk]
        if an == nil then
          bolumSay = bolumSay + 1
          an = APP0 + 50 + bolumSay
          bolumApp[c.renk] = an
          for _, k in ipairs(gorunumKomutlari(an, c.renk, "Bolum " .. (c.bolum or ""))) do o[#o + 1] = k end
        end
        o[#o + 1] = string.format("Assign Appearance %d At Sequence %d Cue %d", an, n, c.no)
      end
    end
    if sayfa and s.tur ~= "harita" then
      o[#o + 1] = string.format("Assign Sequence %d At Page %d.%d", n, sayfa, ex0 + i - 1)
    end
  end
  return z, o
end


local function calistir(liste, hatalar)
  local ok = 0
  for _, k in ipairs(liste) do
    local r = Cmd(k)
    if tamam(r) then
      ok = ok + 1
    else
      hatalar[#hatalar + 1] = k .. "  ->  " .. tostring(r)
      ErrPrintf("%s: %s -> %s", BASLIK, k, tostring(r))
    end
  end
  return ok
end

local function varOlanlar(seq0)
  local liste = {{}}
  for i = 1, #SARKI.seqler do
    local n = seq0 + i - 1
    local okuma, nesne = pcall(function() return DataPool().Sequences[n] end)
    if okuma and nesne ~= nil then liste[#liste + 1] = n end
  end
  return liste
end

{efekt}

{tcapi}

-- Canlı mod: timecode bir TC Slot'u (LTC girişi) izlesin ve o şarkının setlist saatinden başlasın
local function ltcKur(no, slot, saat)
  local tcObj = nil
  pcall(function() tcObj = DataPool().Timecodes[no] end)
  if slot ~= nil then
    local ok = tcObj ~= nil and pcall(function() tcObj.TCSlot = slot end)
    if not ok then Cmd(string.format('Set Timecode %d Property "TCSlot" %d', no, slot)) end
    Printf("%s: timecode %d -> TC Slot %d", BASLIK, no, slot)
    -- MA3 kılavuzu: dış zamanla Auto Start / Auto Stop açık ve Duration şarkı uzunluğunda olmalı; böylece
    -- her timecode yalnız kendi saat aralığında çalışır, şarkılar üst üste binmez (Duration XML'de şarkı süresi).
    for _, ad in ipairs({{"AutoStart", "AutoStop"}}) do
      local okA = tcObj ~= nil and pcall(function() tcObj[ad] = "Yes" end)
      if not okA then Cmd(string.format('Set Timecode %d Property "%s" "Yes"', no, ad)) end
    end
    -- Şarkı bitince (LTC kendi aralığından çıkınca) bu timecode'un açtığı playback'ler kapanır: bir önceki şarkının
    -- sequence'ları sonrakinin üstünde açık kalmaz. Bölüm başına ayrıca "reset" olayı gerekmez.
    local okS = tcObj ~= nil and pcall(function() tcObj.SwitchOff = "Playbacks Off" end)
    if not okS then Cmd(string.format('Set Timecode %d Property "SwitchOff" "Playbacks Off"', no)) end
  end
  if saat ~= nil then
    local hms = string.format("%02d:00:00:00", saat)
    local ok = false
    for _, v in ipairs({{hms, tostring(saat * 3600)}}) do
      if tcObj ~= nil and pcall(function() tcObj.OffsetTCSlot = v end) then ok = true; break end
      if tamam(Cmd(string.format('Set Timecode %d Property "OffsetTCSlot" "%s"', no, v))) then ok = true; break end
    end
    if ok then
      Printf("%s: timecode %d LTC başlangıcı %s", BASLIK, no, hms)
    else
      ErrPrintf("%s: timecode %d için LTC başlangıcı (Offset TC Slot) yazılamadı; timecode ayarlarından elle %s girin", BASLIK, no, hms)
    end
  end
end

local function main(displayHandle)
  local secenek = {{
    title = BASLIK,
    backColor = "Global.Focus",
    icon = "invert",
    message = SARKI.ad .. "\n" .. #SARKI.seqler .. " sequence, " .. SARKI.cue_toplam .. " cue ve " .. #SARKI.timecodeler .. " timecode kurulacak.\n" ..
              "Sequence numaraları sabit ({seq0} ve sonrası); dolu numaralara cue'lar eklenir, mevcut görünümler silinmez.\n" ..
              "Dikkat: yazdığınız timecode numarasındaki mevcut timecode silinip yeniden kurulur.",
    commands = {{ {{value = 0, name = "Vazgeç"}}, {{value = 1, name = "Kur"}} }},
    inputs = {{
      {{name = "USB yolu (ör. usb1 ya da D:/; boş = otomatik)", value = ""}},
      {{name = "Timecode no", value = tostring({tc}), whiteFilter = "0123456789"}},
      {{name = "Executor sayfası (boş = atama yok)", value = "{sayfa}", whiteFilter = "0123456789"}},
      {{name = "İlk executor no", value = "{ex0}", whiteFilter = "0123456789"}},
      {{name = "Ofset (frame, 30 fps; ör. -4 = 4 kare erken)", value = "0", whiteFilter = "-0123456789"}},
      {{name = "TC Slot (canlı mod LTC; boş = Internal)", value = "", whiteFilter = "0123456789"}},
      {{name = "LTC başlangıç saati (setlist sırası, ör. 3 = 03:00:00:00; boş = yok)", value = "", whiteFilter = "0123456789"}},
      {{name = "Timecode tuşu: sayfa.executor (ör. 1.201; boş = yok)", value = "", whiteFilter = "0123456789."}},
    }},
  }}
  local cevap = MessageBox(secenek)
  if cevap == nil or cevap.result ~= 1 then
    Printf("%s: kullanıcı vazgeçti", BASLIK)
    return
  end
  local seq0 = {seq0}  -- timecode bu numaralara bağlı üretildi; değiştirmek için analizi --ma3-seq ile yeniden çalıştırın
  local usb = cevap.inputs["USB yolu (ör. usb1 ya da D:/; boş = otomatik)"] or ""
  local tc = tonumber(cevap.inputs["Timecode no"])
  local sayfa = tonumber(cevap.inputs["Executor sayfası (boş = atama yok)"])
  local ex0 = tonumber(cevap.inputs["İlk executor no"]) or 1
  OFSET = (tonumber(cevap.inputs["Ofset (frame, 30 fps; ör. -4 = 4 kare erken)"]) or 0) / 30
  local ltcSlot = tonumber(cevap.inputs["TC Slot (canlı mod LTC; boş = Internal)"])
  local ltcSaat = tonumber(cevap.inputs["LTC başlangıç saati (setlist sırası, ör. 3 = 03:00:00:00; boş = yok)"])
  local tcTus = cevap.inputs["Timecode tuşu: sayfa.executor (ör. 1.201; boş = yok)"] or ""
  if not tcTus:match("^%d+%.%d+$") then tcTus = "" end
  if tc == nil then
    ErrPrintf("%s: timecode numarası gerekli", BASLIK)
    return
  end

  local dolu = varOlanlar(seq0)
  if #dolu > 0 then
    local ne = table.concat(dolu, ", ")
    if not Confirm(BASLIK, "Şu sequence numaraları dolu: " .. ne .. "\nYine de bunlara cue eklensin mi?") then
      return
    end
  end

  local z, o = komutlar(seq0, tc, sayfa, ex0)
  local hatalar = {{}}
  local ok = calistir(z, hatalar)

  -- timecode'lar: iki yazımı sırayla dene; ikisi de olmazsa menüden içe almak gerekir
  local tcSayisi = 0
  for k, t in ipairs(SARKI.timecodeler) do
    local no = tc + k - 1
    local tcOk = false
    -- 0) Önce konsolun içinde kendisi kurar (XML içe almaya gerek kalmaz)
    local apiOlay = 0
    local okApi, r0 = pcall(tcApiKur, no, t.ad, seq0)
    if okApi then apiOlay = r0 or 0 end
    if apiOlay > 0 then
      tcOk = true
      Printf("%s: timecode %d konsolda kuruldu (%d olay)", BASLIK, no, apiOlay)
      for _, h in ipairs(TCLOG) do ErrPrintf("%s timecode: %s", BASLIK, h) end
    end
    -- 1) Lua nesne API'si: dosyayı kullanıcı timecode klasörüne ya da plugin klasörüne bakarak içe al
    local yollar = {{}}
    if usb ~= "" then yollar[#yollar + 1] = usb end
    for _, pt in ipairs({{"UserTimecodes", "PluginLibrary", "UserMacros"}}) do
      local ok1, p = pcall(function() return GetPath(Enums.PathType[pt]) end)
      if ok1 and p then yollar[#yollar + 1] = p end
    end
    local hedefler = {{}}
    for _, f in ipairs({{
      function() return DataPool().Timecodes end,
      function() return Root().ShowData.TimecodePool end,
      function() return Root().ShowData.DataPools.Default.Timecodes end,
    }}) do
      local okh, h = pcall(f)
      if okh and h ~= nil then hedefler[#hedefler + 1] = h end
    end
    for _, h in ipairs(tcOk and {{}} or hedefler) do
      for _, yol in ipairs(yollar) do
        local oki, r = pcall(function() return Import(h, yol, t.dosya) end)
        if oki and r then tcOk = true; break end
      end
      if tcOk then break end
    end
    -- 2) komut yazımları
    local denemeler = {{
      string.format('Import "%s" At Timecode %d /nc', t.dosya, no),
      string.format('Import Timecode %d "%s" /nc', no, t.dosya),
      string.format('Import Library "%s" At Timecode %d /nc', t.dosya, no),
      string.format('Import "%s" /nc', t.dosya),
    }}
    Cmd("ChangeDestination Root")
    if usb ~= "" then
      table.insert(denemeler, 1, string.format('Import "%s/%s.xml" At Timecode %d /nc', usb, t.dosya, no))
      table.insert(denemeler, 2, string.format('Import "%s/%s.xml" /nc', usb, t.dosya))
    end
    for _, kmd in ipairs(denemeler) do
      if tcOk then break end
      local r = Cmd(kmd)
      Printf("%s: %s -> %s", BASLIK, kmd, tostring(r))
      if tamam(r) then tcOk = true end
    end
    if tcOk then
      -- ses: timecode içinde gömülü gelir; gelmediyse Sounds havuzundakini timecode'a atamayı dene
      pcall(sesKur, no)
      tcSayisi = tcSayisi + 1
      Cmd(string.format('Label Timecode %d "%s" /nc', no, t.ad))
      -- LTC'siz kullanım: timecode bir executor tuşuna atanır, tuşa basınca şarkı konsolun iç zamanıyla oynar
      if tcTus ~= "" and k == 1 then
        local r = Cmd(string.format("Assign Timecode %d At Page %s", no, tcTus))
        if tamam(r) then Printf("%s: timecode %d -> executor %s", BASLIK, no, tcTus)
        else ErrPrintf("%s: timecode %d executor %s'e atanamadı; elle: Assign Timecode %d At Page %s", BASLIK, no, tcTus, no, tcTus) end
      end
      if ltcSlot ~= nil or ltcSaat ~= nil then
        local okL, hL = pcall(ltcKur, no, ltcSlot, ltcSaat)
        if not okL then ErrPrintf("%s: LTC ayarı: %s", BASLIK, tostring(hL)) end
      end
    else
      hatalar[#hatalar + 1] = "Timecode " .. no .. " içe alınamadı. Elle alın: Menu > Show Creator > Import > Timecodes > " .. t.dosya
    end
  end
  local tcOk = tcSayisi == #SARKI.timecodeler

  local ayar = {{}}
  calistir(o, ayar)
  if tcOk then
    for k = 1, #SARKI.timecodeler do renkleTC(tc + k - 1) end
  end
  local efektNotu = ""
  -- Efekt doldurma kapalı: kullanıcı cue'ları kendi gruplarıyla programlıyor (açmak için true)
  local doldur = false
  if doldur then
    local okE, m = pcall(cueDoldur, seq0)
    efektNotu = okE and m or ("Efekt doldurmada hata: " .. tostring(m))
  end

  local ozet = SARKI.ad .. ": sequence " .. seq0 .. "-" .. (seq0 + #SARKI.seqler - 1) ..
               (tcOk and (", timecode " .. tc .. "-" .. (tc + #SARKI.timecodeler - 1)) or ", timecode ALINAMADI") .. "\n"
  if #hatalar > 0 then
    ozet = ozet .. "\nSorunlar:\n" .. table.concat(hatalar, "\n", 1, math.min(#hatalar, 6))
  end
  if #ayar > 0 then
    ozet = ozet .. "\n\n" .. #ayar .. " isteğe bağlı ayar uygulanamadı (fade/follow/executor); sistem penceresinde ayrıntı var."
  end
  if efektNotu ~= "" then ozet = ozet .. "\n\n" .. efektNotu end
  if #hatalar == 0 and #ayar == 0 and efektNotu == "" then ozet = ozet .. "\nHer şey tamam." end
  MessageBox({{title = BASLIK, message = ozet, commands = {{ {{value = 1, name = "Tamam"}} }}}})
end

return main
"""


TC_LUA = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "tc_lua.lua"), encoding="utf-8").read()
EFEKT_LUA = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "efekt_lua.lua"), encoding="utf-8").read()


def _look_lua(L):
    if not L:
        return ""
    ef = ", ".join("%s = %s" % (k, lua_str(v)) for k, v in (L.get("efektler") or {}).items())
    return ", look = {yog = %d, renk = %s, hiz = %s, ef = {%s}}" % (int(L.get("yogunluk", 80)), lua_str(L.get("renk", "beyaz")),
                                                                 float(L.get("hiz", 1.0)), ef)


def _ev_lua(s, bitis):
    out = []
    for kind, t, cue_no, cue_ad, *durum in s["olaylar"]:
        if kind == "goto":
            out.append('{%.3f,"Goto",%d}' % (t, cue_no))
        elif kind == "off":
            out.append('{%.3f,"Off",1}' % t)
        elif kind == "top":
            out.append('{%.3f,"Top",1}' % t)
        elif kind in ("flash", "temp", "swap", "toggle"):
            tok = {"flash": "Flash", "swap": "Swap", "toggle": "Toggle"}.get(kind, "Temp")
            if durum and durum[0] == "Off":
                tok = "Off" if bitis == "off" else tok
            out.append('{%.3f,"%s",1}' % (t, tok))
        else:
            out.append('{%.3f,"Go+",0}' % t)
    return ",".join(out)


def plugin_files(spec, tc_files, slug):
    """Plugin için (xml_metni, lua_metni). Numaralar konsolda kutuda değiştirilebilir."""
    seqler = []
    for s in spec["sequenceler"]:
        cues = ", ".join("{no = %d, ad = %s, fade = %.2f, gecikme = %.2f, komut = %s, renk = %s, bolum = %s, nt = %s%s}"
                         % (c["no"], lua_str(c["ad"]), c["fade"] or 0, c.get("gecikme") or 0,
                            lua_str(komut_temiz(c.get("komut"))), lua_str(c.get("renk", "")),
                            lua_str(c.get("bolum", "")), lua_str(not_temiz(c.get("not"))), _look_lua(c.get("look")))
                         for c in s["cues"])
        seqler.append("    {ad = %s, satir = %s, tur = %s, renk = %s, restart = %s, cues = {%s},\n     ev = {%s}}"
                      % (lua_str(s["ad"]), lua_str(s.get("satir") or s["ad"]), lua_str(s["tur"]),
                         lua_str(s.get("renk", "")), lua_str(s.get("restart") or ""), cues, _ev_lua(s, spec.get("bitis", "off"))))
    tcs = ", ".join("{dosya = %s, ad = %s}" % (lua_str(f), lua_str(t["ad"])) for t, f in zip(spec["timecodes"], tc_files))
    sarki = ("{\n  ad = %s, sure = %.3f, bpm = %s, ses = %s, timecodeler = {%s},\n  cue_toplam = %d,\n  bolumler = {%s},\n  seqler = {\n%s\n  }\n}"
             % (lua_str(spec["parca"]), spec["sure"], spec.get("bpm") or 120, lua_str(os.path.basename(spec.get("mp3_yol") or "")), tcs,
                sum(len(s["cues"]) for s in spec["sequenceler"]),
                ", ".join("{%s, %.3f, %.3f, %s}" % (lua_str(clean(b["ad"], 30)), b["bas"], b["bit"], lua_str(b.get("renk") or ""))
                          for b in spec.get("bolumler", [])),
                ",\n".join(seqler)))
    sayfa, ex0 = spec["exec"] if spec["exec"] else ("", 1)
    lua = LUA_TEMPLATE.format(
        baslik=f"Muzik Isik {spec['parca']}", baslik_lua=lua_str(f"Müzik Işık: {spec['parca']}"), sarki=sarki,
        seq0=spec["sequenceler"][0]["no"], tc=spec["tc_no"], sayfa=sayfa, ex0=ex0, efekt=EFEKT_LUA, tcapi=TC_LUA)
    name = f"MuzikIsik_{slug}"
    root = ET.Element("GMA3", DataVersion=PLUGIN_DATA_VERSION)
    up = ET.SubElement(root, "UserPlugin", Name=name, Guid=guid(), Author="muzik-analiz", Version="0.0.0.1",
                       Path=f"/{name}")
    ET.SubElement(up, "ComponentLua", Name=name, Guid=guid(), FileName=f"{name}.lua")
    ET.indent(root, space="    ")
    xml = '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(root, encoding="unicode") + "\n"
    return name, xml, lua


TC_ACIKLAMA = ["ışık cue'ları ve vuruş katmanları", "harita: her satır altalta, tüm vuruşlar / döngüler / bölümler"]


def guide(spec, macro_name, tc_files, slug="parca"):
    seqs = spec["sequenceler"]
    first, last = seqs[0]["no"], seqs[-1]["no"]
    L = [
        "grandMA3 KURULUM",
        "=================",
        "Bu dosyalar henüz gerçek konsolda denenmedi. İlk denemeyi grandMA3 onPC'de, boş bir",
        "show'da yapın.",
        "",
        "1) Dosyaları kopyalayın",
        "   Bu klasördeki gma3_library klasörünü, konsolun / onPC'nin kütüphanesinin üstüne",
        "   kopyalayın (USB'de ise USB'nin köküne):",
        f"     gma3_library/datapools/macros/{macro_name}.xml",
        *[f"     gma3_library/datapools/timecodes/{f}.xml" for f in tc_files],
        f"     gma3_library/datapools/plugins/MuzikIsik_{slug}/   (plugin; aşağıda 2a)",
        "   onPC'de kütüphane klasörü:",
        "     Windows: C:\\ProgramData\\MALightingTechnology\\gma3_library",
        "     Mac:     ~/MALightingTechnology/gma3_library",
        "",
        "2a) PLUGIN İLE (önerilen, tek tıkla kurulum)",
        f"   gma3_library/datapools/plugins/MuzikIsik_{slug}/ klasörü de aynı yere kopyalanır.",
        "   Konsolda: Menu > Show Creator > Import > Plugins (ya da Plugin havuzunda boş bir hücre",
        f"   > Edit > Import) ile 'MuzikIsik_{slug}' seçilir, sonra plugin'e tıklanır.",
        "   Açılan pencerede sequence / timecode / executor numaraları yazılır ve 'Kur'a basılır.",
        "   Plugin ilk sürüm: hata olursa pencerede ve System Monitor'de komut ve cevabı görünür.",
        "   Plugin işe yaramazsa 2b'deki macro yolu aynı işi yapar.",
        "",
        "2b) MACRO İLE: macro'yu içe alın",
        "   Macro havuzunda boş bir macro'yu düzenleyin, Import'a basın ve",
        f"   '{macro_name}' dosyasını seçin. (USB'den alıyorsanız önce o sürücüyü seçin.)",
        "",
        "3) Macro (ya da plugin) sırasıyla şunları yapar:",
        f"   - Sequence {first}-{last} arası, adlarıyla ve cue'larıyla açılır (liste aşağıda)",
        *[f"   - Timecode {t['no']} içe alınır: '{t['ad']}' ({TC_ACIKLAMA[min(i, 1)]})"
          for i, t in enumerate(spec["timecodes"])],
        "   - Ana listedeki cue'lara fade süreleri yazılır (sakin bölümler 2 sn, riser = riser süresi)",
        "   - Flaş katmanlarında Cue 2 'Follow' yapılır (vuruştan sonra kendiliğinden söner)",
        ("   - Sequence'lar Page " + f"{spec['exec'][0]}, executor {spec['exec'][1]}'den itibaren atanır"
         if spec["exec"] else "   - Executor ataması yapılmaz (istenirse --ma3-exec ile eklenir)"),
        "   Bu numaralar doluysa analizi --ma3-seq ve --ma3-tc ile başka numaralarla",
        "   yeniden çalıştırın; macro sizin sequence'larınızı silmez ama aynı numaraya cue ekler.",
        "",
        "4) Görünümleri kaydedin",
        "   Cue'lar boş açılır. Her cue'nun adı ne olacağını söyler (ör. 'DROP - drop 1 olcu 57').",
        "   Kendi fikstürlerinizle görünümü kurup ilgili cue'ya Store /Merge ile kaydedin.",
        "   FLASH / TEMP şeritleri: tek cue (ışık görünümü). Timecode bloğun başında tuşa basar, sonunda bırakır;",
        "   yani blok uzunluğu = ışığın açık kaldığı süre. Bitiş, bloğun sonunda bir Off olayı olarak yazılır",
        "   (MArkers da Flash/Temp için böyle yapıyor). Tuş bırakma biçimi istenirse seritler.json'da ma3.bitis = \"durum\".",
        "   Adım katmanları: Cue 1-4 her vuruşta bir ilerler (chase gibi), sonra başa döner.",
        "",
        "4b) Önerilen sequence ayarları (MA kılavuzu ve forumlardan)",
        "   - Timecode ayarı: Switch Off = Playbacks Off (şarkı bitince timecode'un açtığı her şey kapanır).",
        "     Plugin bunu kendisi dener; olmadıysa Timecode ayarlarından elle seçin.",
        "   - Katman sequence'ları (KICK, SNARE, riff'ler, HAT LOOP...): Off When Overridden = On.",
        "   - ANA (bölüm) sequence'ı: Swap Protect ve Kill Protect = On.",
        "   - Cue cue sequence'ları: her vuruş kendi cue'suna Goto, sonra Off. Restart Mode ve Wrap Around'a",
        "     bağlı değil, hangi cue'nun çalacağı numarayla kesin.",
        "   - Vuruşun sönüşü cue'nun Out Fade'i ile ayarlanır (yalnız inen dimmer'a etki eder).",
        "   - HAT LOOP / phaser cue'larında Speed Master'ı şarkının BPM'ine ayarlı bir speed master'a bağlayın.",
        "   - Strobe/flaş: saniyede 3'ten fazla tam beyaz flaştan kaçının (ışığa duyarlı epilepsi sınırı).",
        "",
        "4c) Ses (MP3) duyulmuyorsa",
        "   - MP3 için grandMA3'te Third Party Software (EULA) onaylı olmalı.",
        "   - Sounds havuzu en fazla 100 MB; ses yalnız Global/Idle Master ya da Standalone istasyonda çalar.",
        "   - Sound Out master açık, onPC'de Local Settings > Sound > Audio Out Device doğru seçili olmalı.",
        "   - Timecode'un TC Slot'u Internal ise Go ile kendi saatiyle başlar, ses de birlikte çalar.",
        "",
        "5) Çalıştırma",
        "   Timecode 00:00:00:00 = MP3'ün ilk anı. Müziği çalan cihaz LTC / MIDI timecode",
        "   gönderiyorsa timecode'un kaynağını ona ayarlayın; yoksa timecode'u müzikle aynı anda",
        "   iç saatle başlatın.",
        "",
        "6) Bilinmesi iyi olanlar (MA3 kılavuzu ve forumlardan)",
        "   - LTC yalnız 24 / 25 / 30 kare; 29.97 MA3'te 30 sayılır. Müzik cihazıyla aynı kare hızını seçin.",
        "   - Birden çok şarkı: her şarkıya ayrı timecode, TC Slot'ta Offset = şarkının saati (1h, 2h...).",
        "     Auto Start / Auto Stop açık; Switch Off = Playbacks Off şarkı bitince ışıkları kapatır.",
        "   - Slot ayarları (Pre Roll / After Roll) şov dosyasına kaydedilmez, her konsolda kontrol edin.",
        "   - Look'larınıza Follow / Time tetikli cue eklerseniz timecode çalarken tetiklenmeyebilir:",
        "     Timecode ayarlarında 'Ignore Follow' açın (bu eklentinin kendi cue'ları Follow kullanmaz).",
        "   - BPM: canlı modda şarkı değişince 'Master 3.x At BPM ...' gönderilebilir; 16. speed master'ı",
        "     kullanmayın, o sesten BPM takip eder.",
        "",
        "SEQUENCE'LAR",
    ]
    for s in seqs:
        what = {"ana": "bölüm/fraz cue'ları (Goto)", "flas": "vuruşta flaş (Goto VURUS)",
                "flash": "aralık: başta Flash bas, sonda bırak", "swap": "aralık: başta Swap bas (diğer katmanlar söner), sonda bırak", "temp": "aralık: başta Temp bas, sonda bırak",
                "adim": "vuruşta bir adım (Go+)", "cuecue": "cue cue: her vuruş kendi cue'su (Goto), sonra Off",
                "harita": "harita satırı: " + s.get("satir", "")}.get(s["tur"], s["tur"])
        L.append(f"  {s['no']:<5}{s['ad']:<26}{len(s['cues']):>2} cue  {len(s['olaylar']):>5} olay  {what}")
    L += ["", f"ANA LİSTE ({seqs[0]['ad']})"]
    for c, ev in zip(seqs[0]["cues"], seqs[0]["olaylar"]):
        t = ev[1]
        L.append(f"  Cue {c['no']:<4}{int(t // 60)}:{t % 60:06.3f}  {c['ad']}" + (f"  (fade {c['fade']:.1f} sn)" if c["fade"] else ""))
    L += ["", "MACRO SATIRLARI"]
    L += ["  " + x for x in macro_lines(spec, tc_files)]
    return "\n".join(L) + "\n"


def write(an, outdir, seq_base=101, tc_no=101, exec_spec=None, rows=None):
    spec = build(an, seq_base, tc_no, exec_spec, rows=rows)
    return write_spec(spec, outdir)


def write_spec(spec, outdir):
    """Hazır bir tariften (build() ya da serit.ma3_spec()) grandMA3 klasörünü yazar."""
    import shutil as _sh
    base = os.path.join(outdir, "grandma3")
    if os.path.isdir(base):
        _sh.rmtree(base)  # eski sürümden kalan timecode / plugin dosyaları karışmasın
    base = os.path.join(outdir, "grandma3")
    mdir = os.path.join(base, "gma3_library", "datapools", "macros")
    tdir = os.path.join(base, "gma3_library", "datapools", "timecodes")
    os.makedirs(mdir, exist_ok=True)
    os.makedirs(tdir, exist_ok=True)
    slug = spec["parca"].replace(" ", "_")
    macro_name = f"{slug}_kurulum"
    if spec.get("mp3_yol") and os.path.exists(spec["mp3_yol"]):
        import shutil
        try:  # mp4 / wav kaynaklı şarkı: konsola mp3 gider
            import ses
            spec = dict(spec, mp3_yol=ses.konsol_mp3(spec["mp3_yol"]))
        except Exception as e:
            print("müzik mp3'e çevrilemedi:", e)
        sdir = os.path.join(base, "gma3_library", "media", "sounds")
        os.makedirs(sdir, exist_ok=True)
        shutil.copy(spec["mp3_yol"], os.path.join(sdir, os.path.basename(spec["mp3_yol"])))
    tc_files = [f"{slug}_tc", f"{slug}_harita_tc"][:len(spec["timecodes"])]
    for tci, f in zip(spec["timecodes"], tc_files):
        _write(timecode_xml(spec, tci), os.path.join(tdir, f + ".xml"))
    _write(macro_xml(spec, tc_files), os.path.join(mdir, macro_name + ".xml"))
    pname, pxml, plua = plugin_files(spec, tc_files, slug)
    pdir = os.path.join(base, "gma3_library", "datapools", "plugins", pname)
    os.makedirs(pdir, exist_ok=True)
    with open(os.path.join(pdir, pname + ".xml"), "w", encoding="utf-8") as f:
        f.write(pxml)
    with open(os.path.join(pdir, pname + ".lua"), "w", encoding="utf-8") as f:
        f.write(plua)
    with open(os.path.join(base, "KURULUM.txt"), "w", encoding="utf-8") as f:
        f.write(guide(spec, macro_name, tc_files, slug))
    return spec
