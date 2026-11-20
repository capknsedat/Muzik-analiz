"""grandMA3'e ağdan canlı komut gönderme (OSC).

MA3'te: Menü > In & Out > OSC: bir satır ekle, bu bilgisayarın ağındaki arayüzü seç, Receive ve
"Receive Command" açık, Port (ör. 8000) ve Prefix (ör. gma3). Program "/<prefix>/cmd" adresine komut yazısı yollar,
MA3 bunu komut satırına yazılmış gibi çalıştırır. Bu kısım henüz gerçek konsolda denenmedi: test düğmesi
her adımın sonucunu MA3'ün komut satırı geri bildirimine (System Monitor) yazar.
"""
import socket
import struct
import time


def _pad(b):
    return b + b"\x00" * (4 - len(b) % 4)


def osc(adres, *args):
    tip, veri = ",", b""
    for a in args:
        if isinstance(a, bool) or isinstance(a, int):
            tip += "i"
            veri += struct.pack(">i", int(a))
        elif isinstance(a, float):
            tip += "f"
            veri += struct.pack(">f", a)
        else:
            tip += "s"
            veri += _pad(str(a).encode("utf-8"))
    return _pad(adres.encode()) + _pad(tip.encode()) + veri


def osc_coz(p):
    """Test için: (adres, [argümanlar])."""
    def oku_s(i):
        j = p.index(b"\x00", i)
        return p[i:j].decode("utf-8"), (j // 4 + 1) * 4
    adres, i = oku_s(0)
    tip, i = oku_s(i)
    out = []
    for t in tip[1:]:
        if t == "s":
            s, i = oku_s(i)
            out.append(s)
        elif t == "i":
            out.append(struct.unpack(">i", p[i:i + 4])[0]); i += 4
        elif t == "f":
            out.append(struct.unpack(">f", p[i:i + 4])[0]); i += 4
    return adres, out


class Baglanti:
    def __init__(self, ip, port=8000, prefix="gma3"):
        self.hedef = (ip, int(port))
        p = (prefix or "").strip("/")
        self.adres = f"/{p}/cmd" if p else "/cmd"
        self.s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

    def komut(self, k):
        self.s.sendto(osc(self.adres, k), self.hedef)

    def komutlar(self, liste, ara=0.06, log=None):
        for k in liste:
            self.komut(k)
            if log:
                log(k)
            time.sleep(ara)  # konsol komutları sırayla işlesin
        return len(liste)


def _lua(kod):
    """MA3 'Lua' komutu: kod çift tırnak içinde gider, bu yüzden kodda yalnız tek tırnak kullanılır."""
    assert '"' not in kod
    return f'Lua "{kod}"'


def test_komutlari(seq=999, tc=999):
    """Üç adım: (1) OSC + Lua çalışıyor mu, (2) sequence / cue kurulabiliyor mu, (3) timecode + marker uzaktan kurulabiliyor mu."""
    return [
        _lua("Printf('MuzikAnaliz test 1: OSC ve Lua tamam')"),
        f"Store Sequence {seq} Cue 1 Thru 2 /m",
        f'Label Sequence {seq} "MUZIK TEST"',
        f'Label Sequence {seq} Cue 1 "Intro"',
        f'Label Sequence {seq} Cue 2 "Drop"',
        _lua(f"local s=DataPool().Sequences[{seq}] Printf('MuzikAnaliz test 2 (sequence): '..(s and 'tamam' or 'kurulamadi'))"),
        _lua("local ok,e=pcall(function() "
             f"Cmd('Delete Timecode {tc} /nc') Cmd('Store Timecode {tc} /nc') "
             f"local t=DataPool().Timecodes[{tc}] t:Set('Name','MUZIK TEST') t:Set('Duration','60') "
             "local g=t:Append('TrackGroup') g:Set('Name','Test') "
             "local mt=g:Append('MarkerTrack') local m=mt:Append('Marker') "
             "m:Set('Name','Drop') m:Set('Time','10') m:Set('Duration','8') "
             f"local tr=g:Append('Track') tr:Set('Target',DataPool().Sequences[{seq}]) "
             "local ev=tr:Append('TimeRange'):Append('CmdSubTrack'):Append('CmdEvent') ev:Set('Time','10') ev:Set('Token','Go+') "
             "end) Printf('MuzikAnaliz test 3 (timecode + marker + olay): '..(ok and 'tamam' or tostring(e)))"),
    ]


def sarki_komutlari(outdir):
    """Seçili şarkının sequence / cue yapısı (USB'deki makroyla aynı satırlar, timecode içe alma hariç)."""
    import os
    import ma3
    import serit
    data = serit.yukle(os.path.join(outdir, "seritler.json"))
    spec = serit.ma3_spec(data)
    return [k for k in ma3.macro_lines(spec, []) if k != "ClearAll"], spec
