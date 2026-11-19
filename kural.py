"""Cue tekniği kuralları: analizdeki müzik olayından ışık kararına.

Kurallar cue_kurallari.json dosyasındadır (yoksa aşağıdaki VARSAYILAN yazılır). Kullanıcı bu dosyayı
değiştirerek kendi tarzını öğretir; program her analizde bu dosyayı okur.

Bir bölümün kararı ("look"):
  yogunluk   0-100 ana dimmer seviyesi (enerji seviyesine göre ölçeklenir)
  renk       palet adı (PALETLER) — fraz değişiminde paletin içinde bir sonraki renge geçilir
  efektler   grup rolü -> efekt adı  (wash, spot, mover, strobe, pixel ...)
  hiz        phaser hızı, şarkının BPM'ine göre çarpan (1 = vuruş başına bir adım, 0.5 = yarım)
  fade       cue giriş süresi (sn)
Vurgular (tek tek olaylar): drop öncesi karartma, drop impact, build sonu strobe, vokalde ön ışık.
"""
import copy
import json
import os

VARSAYILAN = {
    "aciklama": "Bölüm -> ışık kararı. hiz: BPM çarpanı. yogunluk: 0-100. Rampa için [başlangıç, bitiş].",
    "bolumler": {
        "intro":     {"yogunluk": 40, "renk": "soguk", "hiz": 0.25, "fade": 2.0,
                      "efektler": {"wash": "yavas_dalga", "mover": "yavas_tilt"}},
        "verse":     {"yogunluk": 60, "renk": "ana", "hiz": 0.5, "fade": 1.0,
                      "efektler": {"wash": "dalga", "mover": "sekiz"}},
        "groove":    {"yogunluk": 65, "renk": "ana", "hiz": 0.5, "fade": 1.0,
                      "efektler": {"wash": "dalga", "mover": "sekiz", "spot": "nabiz"}},
        "build-up":  {"yogunluk": [50, 100], "renk": "beyaz_artan", "hiz": [0.5, 2.0], "fade": 0.0,
                      "efektler": {"wash": "chase", "mover": "fan_daralan", "strobe": "hizlanan"}},
        "drop":      {"yogunluk": 100, "renk": "kontrast", "hiz": 1.0, "fade": 0.0,
                      "efektler": {"wash": "chase", "spot": "flas_vurus", "mover": "hizli_fan", "pixel": "iki_renk"}},
        "nakarat":   {"yogunluk": 95, "renk": "kontrast", "hiz": 1.0, "fade": 0.0,
                      "efektler": {"wash": "iki_renk", "mover": "genis_daire", "spot": "nabiz"}},
        "breakdown": {"yogunluk": 35, "renk": "sicak", "hiz": 0.25, "fade": 3.0,
                      "efektler": {"mover": "yavas_daire", "wash": "yavas_dalga"}},
        "outro":     {"yogunluk": 30, "renk": "soguk", "hiz": 0.25, "fade": 4.0,
                      "efektler": {"wash": "yavas_dalga"}},
    },
    "paletler": {
        "soguk": ["mavi", "camgobegi", "mor"],
        "ana": ["kirmizi", "turuncu", "magenta"],
        "sicak": ["amber", "turuncu", "kirmizi"],
        "kontrast": ["beyaz+kirmizi", "beyaz+mavi", "magenta+camgobegi"],
        "beyaz_artan": ["beyaz"],
    },
    "vurgular": {
        "drop_oncesi_karartma_vurus": 1,
        "drop_impact_vurus": 1,
        "build_sonu_strobe_olcu": 2,
        "fraz_degisiminde_renk_kaydir": True,
        "enerjiye_gore_yogunluk": True,
        "vokalde_on_isik": True,
    },
}


def yukle(path=None):
    """Kural dosyasını okur; eksik anahtarlar varsayılandan tamamlanır."""
    k = copy.deepcopy(VARSAYILAN)
    if path and os.path.isfile(path):
        try:
            user = json.load(open(path, encoding="utf-8"))
            for key in ("bolumler", "paletler", "vurgular"):
                k[key].update(user.get(key, {}))
        except (ValueError, OSError):
            pass
    elif path:
        try:
            json.dump(VARSAYILAN, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        except OSError:
            pass
    return k


def _lerp(v, f):
    if isinstance(v, (list, tuple)):
        return round(v[0] + (v[1] - v[0]) * f, 2)
    return v


def look(k, etiket, fraz_no=0, enerji=None, ilerleme=0.0):
    """Bir bölümün (ve içindeki fraz'ın) ışık kararı. ilerleme: bölüm içinde 0..1 (rampalar için)."""
    b = k["bolumler"].get(etiket) or k["bolumler"]["groove"]
    pal = k["paletler"].get(b["renk"], [b["renk"]])
    kaydir = k["vurgular"].get("fraz_degisiminde_renk_kaydir", True)
    renk = pal[(fraz_no if kaydir else 0) % len(pal)]
    yog = _lerp(b["yogunluk"], ilerleme)
    if k["vurgular"].get("enerjiye_gore_yogunluk") and enerji and not isinstance(b["yogunluk"], list):
        yog = round(yog * (0.7 + 0.03 * enerji))  # enerji 10 -> x1.0, enerji 1 -> x0.73
    return {"yogunluk": int(min(100, max(0, yog))), "renk": renk, "palet": b["renk"],
            "hiz": _lerp(b["hiz"], ilerleme), "fade": b["fade"], "efektler": dict(b.get("efektler", {}))}


def ozet(L):
    """Cue adı için kısa metin: 'Y100 beyaz+kirmizi x1'."""
    return f"Y{L['yogunluk']} {L['renk']} x{L['hiz']:g}"
