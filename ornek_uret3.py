"""Üçüncü set: iki kısa (yaklaşık 30 sn) test şarkısı, EDM ve pop. Cevap anahtarı ornek_uret.py ile aynı biçimde.

    python ornek_uret3.py <çıktı klasörü>
"""
import sys

from ornek_uret import Sarki, bas, clap, crash, hat, kick, lead, piyano, riser, snare, vokal, yayli


def edm30():
    """128 BPM, Fa minör (Fm Db Ab Eb). intro 1-4, build-up 5-8, drop 9-14, outro 15-16."""
    s = Sarki("ornek8_edm_128_30sn", 128, 16, seed=8)
    r = s.rng
    s.bolum("intro", 1, 4); s.bolum("build-up", 5, 8); s.bolum("drop", 9, 14); s.bolum("outro", 15, 16)
    akor = [53, 49, 56, 51]  # F Db Ab Eb
    for b in range(1, 17):
        ak = akor[(b - 1) % 4]
        if b <= 4 or b >= 15 or 9 <= b <= 14:
            for k in range(4):
                s.ekle(kick(), s.t(b, k)); s.vurus("kick", s.t(b, k))
                s.ekle(hat(r) * 0.6, s.t(b, k + 0.5), 0.3); s.vurus("hat", s.t(b, k + 0.5))
        if 5 <= b <= 8:  # build-up: sıklaşan snare, son yarım ölçü boş
            adim = {5: 1, 6: 0.5, 7: 0.25, 8: 0.125}[b]
            k = 0.0
            while k < (2 if b == 8 else 4) - 1e-9:
                s.ekle(snare(r) * (0.4 + 0.15 * (b - 5)), s.t(b, k)); s.vurus("snare", s.t(b, k))
                k += adim
            if b == 5:
                s.ekle(riser(4 * s.bar - 2 * s.beat), s.t(5))
        if 9 <= b <= 14:
            for k in (1, 3):
                s.ekle(clap(r), s.t(b, k), -0.1); s.vurus("clap", s.t(b, k))
            for be in (0, 0.5, 1, 1.5, 2, 2.5, 3, 3.5):
                s.ekle(bas(ak - 24, s.beat * 0.4), s.t(b, be))
            if (b - 9) % 2 == 0:
                for be, m in [(0, 77), (0.5, 80), (1, 84), (2, 82), (3, 80), (4, 77), (5, 75), (6, 77)]:
                    s.ekle(lead(m, s.beat * 0.45), s.t(b, be), 0.15)
        if b == 9:
            s.ekle(crash(r), s.t(b)); s.vurus("crash", s.t(b))
    for a, b0, b1 in [("kick", 1, 4), ("kick", 9, 16), ("hat", 1, 4), ("hat", 9, 16), ("snare", 5, 8),
                      ("clap", 9, 14), ("bas", 9, 14), ("synth lead", 9, 14)]:
        s.enstruman(a, b0, b1)
    s.riff("bass", "Sekizlik bas", 9, 14, 1, "F-Db-Ab-Eb")
    s.riff("other", "Synth lead", 9, 14, 2, "F-Ab-C-Bb-Ab-F-Eb-F")
    s.riff("_kick", "Four on the floor", 1, 16, 1, "1, 2, 3, 4")
    return s


def pop30():
    """100 BPM, Sol majör (G D Em C). intro 1-2, verse 3-6, nakarat 7-12."""
    s = Sarki("ornek9_pop_100_30sn", 100, 12, seed=9)
    r = s.rng
    s.bolum("intro", 1, 2); s.bolum("verse", 3, 6); s.bolum("nakarat", 7, 12)
    akor = [55, 50, 52, 48]  # G D Em C
    for b in range(1, 13):
        ak = akor[(b - 1) % 4]
        sec = "intro" if b <= 2 else "verse" if b <= 6 else "chorus"
        for k in range(4):
            for d in ((0, 4, 7) if ak != 52 else (0, 3, 7)):
                s.ekle(piyano(ak + 12 + d, s.beat * 0.8) * 0.5, s.t(b, k), -0.2)
        if sec != "intro":
            for k in ((0, 2.5) if sec == "verse" else (0, 1.5, 2, 2.5)):
                s.ekle(kick(), s.t(b, k)); s.vurus("kick", s.t(b, k))
            for k in (1, 3):
                s.ekle(snare(r), s.t(b, k)); s.vurus("snare", s.t(b, k))
            for k in range(8):
                s.ekle(hat(r) * 0.5, s.t(b, k / 2), 0.3); s.vurus("hat", s.t(b, k / 2))
            mel = [(0, 71, 1), (1, 74, 1), (2, 71, 2)] if sec == "verse" else [(0, 79, 1.5), (1.5, 78, 0.5), (2, 76, 2)]
            for be, m, du in mel:
                s.ekle(vokal(m - 12, du * s.beat * 0.95, "aoe"[int(be) % 3]), s.t(b, be), 0.05)
        if sec == "chorus":
            s.ekle(yayli(ak, s.bar), s.t(b), 0.3)
            s.ekle(bas(ak - 12, s.bar * 0.9), s.t(b))
        if b == 7:
            s.ekle(crash(r), s.t(b)); s.vurus("crash", s.t(b))
    for a, b0, b1 in [("piyano", 1, 12), ("vokal", 3, 12), ("kick", 3, 12), ("snare", 3, 12), ("hat", 3, 12),
                      ("yaylı", 7, 12), ("bas", 7, 12)]:
        s.enstruman(a, b0, b1)
    s.riff("lead", "Vokal nakarat", 7, 12, 1, "G-F#-E")
    return s


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "ornekler3"
    for f in (edm30, pop30):
        s = f()
        print(s.yaz(out), round(s.sure, 1), "sn")
