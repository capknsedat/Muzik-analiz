"""İkinci set test şarkısı (30-60 sn): house, rock, drum & bass, ballad. Cevap anahtarı ornek_uret.py ile aynı biçimde.

    python ornek_uret2.py <çıktı klasörü>
"""
import sys

from ornek_uret import (Sarki, bas, clap, crash, gitar, hat, kick, lead, pad, piyano, pluck, riser, snare,
                        vokal, yayli)


def house():
    s = Sarki("ornek4_house_124", 124, 30, seed=4)
    r = s.rng
    s.bolum("intro", 1, 8); s.bolum("groove", 9, 16); s.bolum("breakdown", 17, 20); s.bolum("drop", 21, 30)
    akor = [57, 60, 55, 53]  # Am C G F
    for b in range(1, 31):
        sec = "intro" if b <= 8 else "groove" if b <= 16 else "break" if b <= 20 else "drop"
        ak = akor[(b - 1) % 4]
        if sec != "break":
            for k in range(4):
                s.ekle(kick(), s.t(b, k)); s.vurus("kick", s.t(b, k))
                s.ekle(hat(r, True) * 0.8, s.t(b, k + 0.5), 0.3); s.vurus("openhat", s.t(b, k + 0.5))
        if sec in ("groove", "drop"):
            for k in (1, 3):
                s.ekle(clap(r), s.t(b, k), -0.1); s.vurus("clap", s.t(b, k))
            for be, m in [(0.5, ak - 24), (1.5, ak - 24), (2.5, ak - 17), (3.5, ak - 24)]:  # offbeat bas
                s.ekle(bas(m, s.beat * 0.4), s.t(b, be))
            for be in (0.5, 1.75, 3):  # piyano stab
                for d in (0, 3, 7):
                    s.ekle(piyano(ak + 12 + d, s.beat * 0.3) * 0.7, s.t(b, be), -0.2)
        if sec == "break":
            s.ekle(pad(ak, s.bar * 0.98), s.t(b))
            if b == 17:
                s.ekle(riser(4 * s.bar - s.beat), s.t(17))
        if sec == "drop" and (b - 21) % 2 == 0:
            for i, (be, m, du) in enumerate([(0, 69, 0.5), (0.75, 72, 0.5), (1.5, 69, 0.5), (2.5, 76, 1)]):
                s.ekle(vokal(m - 12, du * s.beat, "aoe"[i % 3]), s.t(b, be), 0.05)
        if b == 21:
            s.ekle(crash(r), s.t(b)); s.vurus("crash", s.t(b))
    for a, b0, b1 in [("kick", 1, 16), ("kick", 21, 30), ("hat", 1, 16), ("hat", 21, 30), ("clap", 9, 16),
                      ("clap", 21, 30), ("bas", 9, 16), ("bas", 21, 30), ("piyano", 9, 16), ("piyano", 21, 30),
                      ("pad", 17, 20), ("vokal", 21, 30)]:
        s.enstruman(a, b0, b1)
    s.riff("bass", "Offbeat bas", 9, 30, 1, "A-A-E-A")
    s.riff("piano", "Piyano stab", 9, 30, 1, "Am-C-G-F")
    s.riff("_kick", "Four on the floor", 1, 30, 1, "1, 2, 3, 4")
    return s


def rock():
    s = Sarki("ornek5_rock_140", 140, 32, seed=5)
    r = s.rng
    s.bolum("intro", 1, 4); s.bolum("verse", 5, 12); s.bolum("nakarat", 13, 20); s.bolum("verse", 21, 24)
    s.bolum("nakarat", 25, 32)
    riff = [(0, 40), (0.5, 40), (1, 43), (1.5, 45), (2.5, 40), (3, 47), (3.5, 45)]  # E-G-A riff
    akor = [40, 48, 43, 45]  # E C G A (power chord kökleri)
    for b in range(1, 33):
        sec = "intro" if b <= 4 else "verse" if b <= 12 or 21 <= b <= 24 else "chorus"
        if sec in ("intro", "verse"):
            for be, m in riff:
                s.ekle(gitar(m, s.beat * 0.45), s.t(b, be), -0.4)
        if sec != "intro":
            for k in ((0, 2.5) if sec == "verse" else (0, 1.5, 2, 2.5)):
                s.ekle(kick(), s.t(b, k)); s.vurus("kick", s.t(b, k))
            for k in (1, 3):
                s.ekle(snare(r), s.t(b, k)); s.vurus("snare", s.t(b, k))
            for k in range(8):
                s.ekle(hat(r) * 0.7, s.t(b, k / 2), 0.35); s.vurus("hat", s.t(b, k / 2))
            for k in range(8):
                s.ekle(bas(akor[(b - 1) % 4] - 12 if sec == "chorus" else 28, s.beat * 0.45), s.t(b, k / 2))
        if sec == "chorus":
            ak = akor[(b - 1) % 4]
            s.ekle(gitar(ak, s.bar * 0.97), s.t(b), -0.4)
            s.ekle(gitar(ak + 7, s.bar * 0.97), s.t(b), 0.4)
            if (b - 13) % 2 == 0:
                for be, m, du in [(0, 64, 1), (1, 67, 1), (2, 69, 2), (4, 71, 1), (5, 69, 1), (6, 67, 2)]:
                    s.ekle(vokal(m - 12, du * s.beat * 0.95, "aoe"[int(be) % 3]), s.t(b, be))
        if b in (13, 25):
            s.ekle(crash(r), s.t(b)); s.vurus("crash", s.t(b))
    for a, b0, b1 in [("gitar", 1, 32), ("kick", 5, 32), ("snare", 5, 32), ("hat", 5, 32), ("bas", 5, 32),
                      ("vokal", 13, 20), ("vokal", 25, 32)]:
        s.enstruman(a, b0, b1)
    s.riff("other", "Gitar riff", 1, 12, 1, "E-E-G-A-E-B-A")
    s.riff("bass", "Bas sekizlik", 5, 32, 1, "E x8")
    s.riff("lead", "Vokal nakarat", 13, 32, 2, "E-G-A-B-A-G")
    return s


def dnb():
    s = Sarki("ornek6_dnb_174", 174, 24, seed=6)
    r = s.rng
    s.bolum("intro", 1, 8); s.bolum("drop", 9, 24)
    for b in range(1, 25):
        if b <= 8:
            s.ekle(pad(50 + (0, 5, 3, 7)[(b - 1) % 4], s.bar * 0.98), s.t(b))
            for k in range(8):
                s.ekle(hat(r) * 0.6, s.t(b, k / 2), 0.3); s.vurus("hat", s.t(b, k / 2))
            if b == 5:
                s.ekle(riser(4 * s.bar - s.beat), s.t(5))
        else:
            for k in (0, 2.5):  # iki adımlık kırık ritim
                s.ekle(kick(), s.t(b, k)); s.vurus("kick", s.t(b, k))
            for k in (1, 3):
                s.ekle(snare(r), s.t(b, k)); s.vurus("snare", s.t(b, k))
            for k in range(8):
                s.ekle(hat(r) * 0.6, s.t(b, k / 2), 0.3); s.vurus("hat", s.t(b, k / 2))
            for be, m in [(0, 26), (0.75, 26), (1.5, 29), (2.5, 24), (3.25, 26)]:  # reese bas
                s.ekle(bas(m, s.beat * 0.6), s.t(b, be))
            if (b - 9) % 2 == 0:
                for be, m in [(0, 74), (0.5, 77), (1, 81), (2, 79), (3, 77), (4, 74), (6, 72)]:
                    s.ekle(lead(m, s.beat * 0.45), s.t(b, be), 0.15)
            if b == 9:
                s.ekle(crash(r), s.t(b)); s.vurus("crash", s.t(b))
    for a, b0, b1 in [("pad", 1, 8), ("hat", 1, 24), ("kick", 9, 24), ("snare", 9, 24), ("bas", 9, 24),
                      ("synth lead", 9, 24)]:
        s.enstruman(a, b0, b1)
    s.riff("bass", "Reese bas", 9, 24, 1, "D-D-F-C-D")
    s.riff("other", "Synth lead", 9, 24, 2, "D-F-A-G-F-D-C")
    s.riff("_kick", "İki adım kick", 9, 24, 1, "1, 3.5")
    return s


def ballad():
    s = Sarki("ornek7_ballad_76", 76, 18, seed=7)
    r = s.rng
    s.bolum("intro", 1, 4); s.bolum("verse", 5, 10); s.bolum("nakarat", 11, 18)
    akor = [48, 55, 57, 53]  # C G Am F
    for b in range(1, 19):
        ak = akor[(b - 1) % 4]
        sec = "intro" if b <= 4 else "verse" if b <= 10 else "chorus"
        for k in range(8):
            s.ekle(piyano(ak + 12 + (0, 7, 12, 16, 12, 7, 4, 7)[k], s.beat * 0.6), s.t(b, k / 2), -0.2)
        if sec != "intro":
            for be, m, du in ([(0, 64, 1), (1, 67, 1), (2, 65, 2)] if sec == "verse" else [(0, 72, 1.5), (1.5, 71, 0.5), (2, 69, 2)]):
                s.ekle(vokal(m - 12, du * s.beat * 0.95, "aoe"[int(be) % 3]), s.t(b, be), 0.05)
        if sec == "chorus":
            s.ekle(yayli(ak, s.bar), s.t(b), 0.3)
            for k in (0, 2.5):
                s.ekle(kick() * 0.8, s.t(b, k)); s.vurus("kick", s.t(b, k))
            for k in (1, 3):
                s.ekle(snare(r) * 0.7, s.t(b, k)); s.vurus("snare", s.t(b, k))
            s.ekle(bas(ak - 12, s.bar * 0.9), s.t(b))
        if b == 11:
            s.ekle(crash(r) * 0.7, s.t(b)); s.vurus("crash", s.t(b))
    for a, b0, b1 in [("piyano", 1, 18), ("vokal", 5, 18), ("yaylı", 11, 18), ("kick", 11, 18), ("snare", 11, 18),
                      ("bas", 11, 18)]:
        s.enstruman(a, b0, b1)
    s.riff("piano", "Piyano arpej", 1, 18, 1, "C-G-C-E-C-G-E-G")
    s.riff("lead", "Vokal nakarat", 11, 18, 1, "C-B-A")
    return s


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "ornekler2"
    for f in (house, rock, dnb, ballad):
        s = f()
        print(s.yaz(out), round(s.sure, 1), "sn")
