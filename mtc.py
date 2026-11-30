"""MIDI Timecode (MTC): ses kartının 5 pin MIDI çıkışından / USB MIDI'den gönderme ve gelen MTC'yi okuma.

MTC bir kareyi 8 çeyrek kare (quarter frame, 0xF1) mesajıyla taşır: her karede 4 mesaj, tam zaman 2 karede bir.
Konum atlayınca (başlat, ileri sar) tam kare SysEx'i gönderilir: F0 7F 7F 01 01 hh mm ss ff F7.
Kare hızı kodu: 0 = 24, 1 = 25, 2 = 29.97 drop, 3 = 30.
"""
import threading

HIZ_KOD = {24: 0, 25: 1, 30: 3}
KOD_HIZ = {0: 24, 1: 25, 2: 30, 3: 30}


def _parca(k, fps):
    """k = gün içindeki kare sırası -> (saat, dakika, saniye, kare)."""
    k %= fps * 86400
    return (k // (fps * 3600)) % 24, (k // (fps * 60)) % 60, (k // fps) % 60, k % fps


def ceyrek(q, fps):
    """q = gün içindeki çeyrek kare sırası. Dönüş: [0xF1, veri]. 8 çeyreklik grup, grubun ilk karesini taşır."""
    n = q % 8
    h, m, s, f = _parca((q // 8) * 2, fps)
    v = [f & 15, f >> 4, s & 15, s >> 4, m & 15, m >> 4, h & 15, (h >> 4) | (HIZ_KOD.get(fps, 1) << 1)][n]
    return [0xF1, (n << 4) | v]


def tam_kare(k, fps):
    h, m, s, f = _parca(k, fps)
    return [0xF0, 0x7F, 0x7F, 0x01, 0x01, (HIZ_KOD.get(fps, 1) << 5) | h, m, s, f, 0xF7]


class Okuyucu:
    """Gelen MIDI mesajlarından timecode. besle(mesaj, zaman) -> self.son = (tc_saniye, zaman, fps).

    Tam zaman 8 çeyrekte (2 karede) bir gelir; arada her çeyrek kare zamanı 1/4 kare ilerletir.
    Böylece saat 2 karede bir değil saniyede 4*fps kez tazelenir, ağ (rtpMIDI) sarsıntısı yumuşatılabilir.
    """

    def __init__(self):
        self.p = [None] * 8
        self.beklenen = 0
        self.son = None
        self._tc = None  # (son bilinen tc, fps): sıradaki çeyrek gelince 1/4 kare ekle
        self.kilit = threading.Lock()

    def besle(self, msg, t):
        if not msg:
            return
        if msg[0] == 0xF1 and len(msg) >= 2:
            n, v = msg[1] >> 4, msg[1] & 15
            if n != self.beklenen:  # sıra bozuldu ya da geri sarılıyor: baştan topla
                self.p = [None] * 8
                self._tc = None
                if n != 0:
                    self.beklenen = 0
                    return
            self.p[n] = v
            self.beklenen = (n + 1) % 8
            if n == 7 and None not in self.p:
                p = self.p
                fps = KOD_HIZ.get((p[7] >> 1) & 3, 25)
                f, s, m, h = p[0] | (p[1] << 4), p[2] | (p[3] << 4), p[4] | (p[5] << 4), p[6] | ((p[7] & 1) << 4)
                # 7. çeyrek geldiğinde grubun ilk karesinden 1.75 kare geçmiştir
                tc = h * 3600 + m * 60 + s + (f + 1.75) / fps
                self._tc = (tc, fps)
                with self.kilit:
                    self.son = (tc, t, fps)
            elif self._tc is not None:
                tc, fps = self._tc
                tc += 0.25 / fps
                self._tc = (tc, fps)
                with self.kilit:
                    self.son = (tc, t, fps)
        elif msg[0] == 0xF0 and len(msg) >= 10 and msg[1:5] == [0x7F, 0x7F, 0x01, 0x01]:
            fps = KOD_HIZ.get((msg[5] >> 5) & 3, 25)
            h = msg[5] & 31
            self._tc = None
            with self.kilit:
                self.son = (h * 3600 + msg[6] * 60 + msg[7] + msg[8] / fps, t, fps)


class Yumusat:
    """Gelen saati düz akıt: her örnek ağ / USB sarsıntısıyla (10-50 ms) geç gelir.
    Yerel saatle tahmin yürütür, her örnekte farkın küçük bir kısmı kadar düzeltir (PLL gibi).
    Büyük fark (atlama, geri sarma) ya da uzun sessizlikte doğrudan yeni değere geçer."""

    def __init__(self, esik=0.25):
        self.b = None  # (tc, zaman)
        self.oran = 1.0
        self.esik = esik

    def ornek(self, tc, t):
        if self.b is None or t - self.b[1] > 0.5:
            self.b, self.oran = (tc, t), 1.0
            return
        tah = self.b[0] + (t - self.b[1]) * self.oran
        e = tc - tah
        if abs(e) > self.esik:
            self.b, self.oran = (tc, t), 1.0
            return
        self.b = (tah + e * 0.05, t)
        self.oran = min(1.05, max(0.95, self.oran + e * 0.01))

    def deger(self, t):
        return self.b[0] + (t - self.b[1]) * self.oran


def _duz(ad):
    """python-rtmidi Windows'ta UTF-8 port adını latin-1 diye çözüyor ("mıdı" -> "mÄ±dÄ±"); düzelt."""
    try:
        return ad.encode("latin-1").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return ad


def _kok(ad):
    """Windows MIDI port adının sonundaki sıra numarası ("loopMIDI Port 1") cihaz takılıp çıkınca değişir."""
    import re
    return re.sub(r"\s+\d+$", "", _duz(ad or "")).strip().lower()


def _bul(o, ad):
    """Port sırası: önce tam ad, sonra (düzeltilmiş) ad, sonra sondaki numara yok sayılarak."""
    ham = o.get_ports()
    duz = [_duz(a) for a in ham]
    for liste in (duz, ham):
        if ad in liste:
            return liste.index(ad)
    k = _kok(ad)
    for i, a in enumerate(duz):
        if _kok(a) == k:
            return i
    return -1


def _adlar(o):
    return [_duz(a) for a in o.get_ports()]


def portlar():
    """(çıkışlar, girişler) adları; rtmidi yoksa ya da sürücü açılamazsa boş."""
    try:
        import rtmidi
        return _adlar(rtmidi.MidiOut()), _adlar(rtmidi.MidiIn())
    except Exception:
        return [], []


def cikis_ac(ad):
    import rtmidi
    o = rtmidi.MidiOut()
    i = _bul(o, ad)
    if i < 0:
        raise RuntimeError(f"MIDI çıkışı bulunamadı: {_duz(ad)}")
    o.open_port(i)
    return o


def giris_ac(ad, cb):
    import rtmidi
    i = rtmidi.MidiIn()
    n = _bul(i, ad)
    if n < 0:
        raise RuntimeError(f"MIDI girişi bulunamadı: {_duz(ad)}")
    i.open_port(n)
    i.ignore_types(sysex=False, timing=False, active_sense=True)
    i.set_callback(lambda ev, data=None: cb(ev[0]))
    return i
