"""Galeriye eklenen kendi efektlerimiz (sedat madde 35: Dimmer ~100, Hareket ~50, Renk ~50, Beam 30-40, Mix ~100).
FX Pack'teki yapının aynısı: ad, kat, m (döngü, vuruş), a (attribute'lar), s (adımlar: attribute başına [değer, genişlik %, geçiş %]).
Biçimden (şekil) ve hızdan türetilir; paketteki bir efektle adım + döngüsü aynı olan atlanır."""

# Tek kanallı şekiller: [(değer, genişlik, geçiş)] (geçiş 100 = yumuşak, 0 = sert)
SEKIL = {
    "Sine": [(100, 50, 100), (0, 50, 100)],
    "Saw Up": [(0, 90, 100), (100, 10, 0)],
    "Saw Down": [(100, 90, 100), (0, 10, 0)],
    "Square": [(100, 50, 0), (0, 50, 0)],
    "Pulse": [(100, 15, 0), (0, 85, 0)],
    "Pulse Wide": [(100, 85, 0), (0, 15, 0)],
    "Spike": [(100, 5, 0), (0, 95, 0)],
    "Gate 2/3": [(100, 66, 0), (0, 34, 0)],
    "Double": [(100, 12, 0), (0, 12, 0), (100, 12, 0), (0, 64, 0)],
    "Triple": [(100, 9, 0), (0, 9, 0), (100, 9, 0), (0, 9, 0), (100, 9, 0), (0, 55, 0)],
    "Quad": [(100, 7, 0), (0, 7, 0), (100, 7, 0), (0, 7, 0), (100, 7, 0), (0, 7, 0), (100, 7, 0), (0, 51, 0)],
    "Heartbeat": [(100, 8, 0), (0, 8, 0), (70, 8, 0), (0, 76, 0)],
    "Decay": [(100, 10, 0), (0, 90, 100)],
    "Swell": [(0, 80, 100), (100, 20, 100)],
    "Ramp Hold": [(0, 40, 100), (100, 40, 0), (100, 20, 0)],
    "Step Up 4": [(25, 25, 0), (50, 25, 0), (75, 25, 0), (100, 25, 0)],
    "Step Down 4": [(100, 25, 0), (75, 25, 0), (50, 25, 0), (25, 25, 0)],
    "Pyramid": [(0, 25, 0), (50, 25, 0), (100, 25, 0), (50, 25, 0)],
    "Half Sine": [(100, 50, 100), (50, 50, 100)],
    "Low Pulse": [(40, 20, 0), (0, 80, 0)],
    "Stutter": [(100, 10, 0), (0, 10, 0), (100, 10, 0), (0, 10, 0), (100, 10, 0), (0, 10, 0), (100, 10, 0), (0, 30, 0)],
    "Sparkle": [(100, 6, 0), (0, 30, 0), (60, 6, 0), (0, 58, 0)],
    "Random A": [(100, 12, 0), (20, 18, 0), (80, 10, 0), (0, 22, 0), (60, 14, 0), (0, 24, 0)],
    "Random B": [(40, 15, 0), (100, 10, 0), (0, 25, 0), (90, 10, 0), (30, 20, 0), (0, 20, 0)],
    "Wave Hold": [(100, 30, 100), (100, 20, 0), (0, 30, 100), (0, 20, 0)],
}
HIZ = {0.5: "1/2", 1.0: "", 2.0: "2", 4.0: "4", 8.0: "8"}
# dimmer: hangi şekil hangi hızlarda
DIM = {
    "Sine": [2, 4, 8], "Saw Up": [0.5, 2, 8], "Saw Down": [0.5, 2, 4, 8], "Square": [0.5, 4], "Pulse": [0.5, 2, 4],
    "Pulse Wide": [2, 4], "Spike": [0.5, 1, 2, 4], "Gate 2/3": [1, 2], "Double": [2, 4], "Triple": [2, 4], "Quad": [1, 2, 4],
    "Heartbeat": [1, 2], "Decay": [0.5, 1, 2, 4], "Swell": [1, 2, 4, 8], "Ramp Hold": [2, 4], "Step Up 4": [1, 2, 4],
    "Step Down 4": [1, 2, 4], "Pyramid": [1, 2, 4], "Half Sine": [1, 2, 4], "Low Pulse": [1, 2], "Stutter": [1, 2],
    "Sparkle": [0.5, 1, 2], "Random A": [1, 2, 4], "Random B": [1, 2, 4], "Wave Hold": [2, 4, 8],
}
# chase: N fikstürden biri (genişlik 100/N, döngü N/2) ve K of N
CHASE = [(1, 2), (1, 5), (1, 7), (1, 10), (1, 12), (1, 16), (2, 6), (2, 8), (3, 8), (3, 12)]
BEAM_ATTR = {"Zoom": "Zoom", "Iris": "Iris", "Focus1": "Focus", "Frost1": "Frost"}
BEAM = {"Sine": 2, "Square": 2, "Pulse": 2, "Saw Down": 2, "Double": 2, "Decay": 1, "Swell": 4}
BEAM_VAR = {"Zoom Pulse", "Zoom Breathe", "Zoom Saw", "Zoom Step", "Iris Pulse", "Iris Breathe", "Focus Breathe", "Focus Snap", "Frost Pulse", "Frost Breathe"}


def _anahtar(ad):
    return "".join(c if c.isalnum() else "_" for c in ad.lower()).strip("_")


def _s(sekil):
    return [[[float(v), float(w), float(t)]] for v, w, t in sekil]


def _basepack(H):
    """sedat'ın gönderdiği phaser basepack (23 preset, MA3 Universal) bizim biçimde. Değerler pakettekiyle aynı
    (genişlik 100, geçiş yazılmamışsa 100). RND (shuffle) bizde yok: PWM 1/3 ile aynı adımlar olacağından alınmadı."""
    def tek(adimlar):
        return [[[float(v), float(w), float(t)]] for v, w, t in adimlar]
    for n in (2, 3, 4):
        m = n / 2.0  # her adım yarım vuruş (Chase 1 Of N gibi)
        H[f"bp_sin_1_{n}"] = {"ad": f"Sin 1/{n}", "kat": "dim", "m": m, "a": ["Dimmer"],
                              "s": tek([(100, 100, 100)] + [(0, 100, 100)] * (n - 1))}
        H[f"bp_ramp_1_{n}"] = {"ad": f"Ramp 1/{n}", "kat": "dim", "m": m, "a": ["Dimmer"],
                               "s": tek([(100, 100, 0), (0, 100, 100)] if n == 2 else [(100, 1, 0)] + [(0, 100, 100)] * (n - 1))}
        H[f"bp_pwm_1_{n}"] = {"ad": f"PWM 1/{n}", "kat": "dim", "m": m, "a": ["Dimmer"],
                              "s": tek([(100, 100, 0)] + [(0, 100, 0)] * (n - 1))}
        H[f"bp_color_1_{n}"] = {"ad": f"Color 1/{n}", "kat": "col", "m": float(n), "a": ["ColorRGB_R", "ColorRGB_G", "ColorRGB_B"],
                                "s": [[[100.0, 100.0, 100.0]] * 3] + [[[100.0, 100.0, 100.0], [0.0, 100.0, 100.0], [0.0, 100.0, 100.0]]] * (n - 1)}
    H["bp_rainbow"] = {"ad": "Rainbow", "kat": "col", "m": 6.0, "a": ["ColorRGB_R", "ColorRGB_G", "ColorRGB_B"],
                       "s": [[[100.0 if i == j else 0.0, 100.0, 100.0] for j in range(3)] for i in range(3)]}
    for ad, r in (("Circle", 30.0), ("Circle Medium", 8.6), ("Circle Small", 4.1)):
        H["bp_" + _anahtar(ad)] = {"ad": ad, "kat": "mov", "m": 8.0, "a": ["Pan", "Tilt"], "rel": 1,
                                   "s": [[[0.0, 100.0, 100.0], [r, 100.0, 100.0]], [[r, 100.0, 100.0], [0.0, 100.0, 100.0]],
                                         [[0.0, 100.0, 100.0], [-r, 100.0, 100.0]], [[-r, 100.0, 100.0], [0.0, 100.0, 100.0]]]}
    for ad, at, a, b in (("Pan", "Pan", -30, 30), ("Pan Med", "Pan", -25, 25), ("Pan Small", "Pan", -15, 15),
                         ("Tilt", "Tilt", -30, 30), ("Tilt Med", "Tilt", -25, 15), ("Tilt Small", "Tilt", -15, 10)):
        H["bp_" + _anahtar(ad)] = {"ad": ad, "kat": "mov", "m": 8.0, "a": [at], "rel": 1,
                                   "s": [[[float(a), 100.0, 100.0]], [[float(b), 100.0, 100.0]]]}


def _sedat_paketi(H, imza):
    """sedat'ın MA3 efekt paketi (sedat_paket.py, 4 Aralık). Anahtar sp_ ile başlar; galeride ayrı grup yok, kendi türünde (dim / mov / col / beam)
    diğerleri gibi sertlik (Soft / Mid / Hard), step sayısı ve vuruşa göre sıralı. Adımları birebir aynı olan tekrarlar alınmaz."""
    try:
        from sedat_paket import PAKET
    except ImportError:
        return
    for k, fx in PAKET.items():
        im = (fx["kat"], tuple(fx["a"]), str(fx["s"]), float(fx["m"]))
        if k in H or im in imza:
            continue
        imza.add(im)
        H[k] = {a: b for a, b in fx.items() if a != "kaynak"}


def ekle(H):
    _basepack(H)
    imza = {(v["kat"], tuple(v.get("a", [])), str(v.get("s")), float(v.get("m", 0))) for v in H.values() if "s" in v}
    _sedat_paketi(H, imza)

    def koy(k, fx):
        im = (fx["kat"], tuple(fx["a"]), str(fx["s"]), float(fx["m"]))
        if k in H or im in imza:
            return False
        imza.add(im)
        H[k] = fx
        return True

    # Dimmer
    for ad, hizlar in DIM.items():
        for m in hizlar:
            m = float(m)
            tam = (ad + " " + HIZ[m]).strip()
            koy("dimx_" + _anahtar(tam), {"ad": tam, "kat": "dim", "m": m, "a": ["Dimmer"], "s": _s(SEKIL[ad])})
    for k, n in CHASE:
        w = round(100.0 * k / n, 1)
        ad = f"Chase {k} Of {n}"
        koy("dimx_" + _anahtar(ad), {"ad": ad, "kat": "dim", "m": n / 2.0, "a": ["Dimmer"], "s": [[[100.0, w, 0.0]], [[0.0, round(100 - w, 1), 0.0]]]})
    # Beam: zoom / iris / focus / frost
    for at, kisa in BEAM_ATTR.items():
        for ad, m in BEAM.items():
            tam = f"{kisa} {ad}"
            if tam in BEAM_VAR:
                continue
            koy("beamx_" + _anahtar(tam), {"ad": tam, "kat": "beam", "m": float(m), "a": [at], "s": _s(SEKIL[ad])})
    # Hareket: paketteki 4 temel hareketin yarı ve iki kat hızlıları
    tem = ["mov_circle_m", "mov_figure8_m", "mov_ballyhoo_m", "mov_square_m"]
    for k in tem:
        f = H.get(k)
        if not f:
            continue
        for kat_, ek in ((2.0, "Slow"), (0.5, "Fast")):
            fx = {**f, "ad": f"{f['ad']} {ek}", "m": float(f["m"]) * kat_}
            if fx["m"] < 0.5:
                continue
            koy("movx_" + _anahtar(fx["ad"]), fx)
    # Mix: dimmer + renk, hareket + dimmer, beam + dimmer çiftleri (paketteki mix'lerle aynı biçim: p = parça efektleri)
    var = {tuple(v["p"]) for v in H.values() if v.get("kat") == "mix"}
    dims = ["dim_sine_narrow", "dim_pulse_narrow", "dim_square_narrow", "dim_saw_up_narrow", "dim_saw_down_narrow", "dim_double_narrow",
            "dim_breathe_narrow", "dim_chase_1_of_4", "dimx_decay", "dimx_swell_2", "dimx_heartbeat", "dimx_stutter", "dimx_sparkle", "dimx_random_a"]
    cols = [k for k, v in H.items() if v.get("kat") == "col"]
    movs = ["mov_circle_m", "mov_figure8_m", "mov_pan_sweep_m", "mov_tilt_sweep_m", "mov_ballyhoo_m", "mov_swing_m", "mov_fan_swing", "mov_wave_tilt"]
    beams = [k for k, v in H.items() if v.get("kat") == "beam"][:10]
    kisa = lambda k: H[k]["ad"].replace(" Step", "").replace(" Fade", "").replace(" Narrow", "")
    adlar = {v["ad"] for v in H.values() if v.get("kat") == "mix"}
    ciftler = []
    for i, d in enumerate(dims):  # her dimmer 3 farklı renkle (renkler sırayla kayar)
        for j in range(3):
            ciftler.append((d, cols[(i * 4 + j * 7) % len(cols)]))
    for i, mv in enumerate(movs):
        ciftler.append((mv, dims[(i * 3) % len(dims)]))
        ciftler.append((mv, dims[(i * 3 + 5) % len(dims)]))
    for i, b in enumerate(beams):
        ciftler.append((b, dims[(i * 5 + 1) % len(dims)]))
    for a, b in ciftler:
        if a not in H or b not in H or (a, b) in var:
            continue
        ad = f"{kisa(a)} + {kisa(b)}"
        if ad in adlar:
            continue
        adlar.add(ad)
        var.add((a, b))
        H["mixx_" + _anahtar(ad)] = {"ad": ad, "kat": "mix", "p": [a, b]}
    return H
