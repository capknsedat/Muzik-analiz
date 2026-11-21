"""Ton (key) tespiti: essentia KeyExtractor (birkaç profil oylaması) + librosa yedeği.

DJ'ler için Camelot kodu da verilir (8A = La minör vb.).
"""
import numpy as np

NOTES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
FLAT = {"Db": "C#", "Eb": "D#", "Gb": "F#", "Ab": "G#", "Bb": "A#"}
NOTES_TR = {"C": "Do", "C#": "Do#", "D": "Re", "D#": "Re#", "E": "Mi", "F": "Fa", "F#": "Fa#",
            "G": "Sol", "G#": "Sol#", "A": "La", "A#": "La#", "B": "Si"}
CAMELOT_MIN = {"G#": "1A", "D#": "2A", "A#": "3A", "F": "4A", "C": "5A", "G": "6A", "D": "7A",
               "A": "8A", "E": "9A", "B": "10A", "F#": "11A", "C#": "12A"}
CAMELOT_MAJ = {"B": "1B", "F#": "2B", "C#": "3B", "G#": "4B", "D#": "5B", "A#": "6B", "F": "7B",
               "C": "8B", "G": "9B", "D": "10B", "A": "11B", "E": "12B"}

# Krumhansl-Kessler profilleri (yedek yöntem)
KK_MAJ = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
KK_MIN = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])


def _norm(k):
    return FLAT.get(k, k)


def camelot(key, scale):
    return (CAMELOT_MIN if scale == "minor" else CAMELOT_MAJ).get(key, "?")


def _librosa_key(y, sr):
    import librosa
    yh = librosa.effects.harmonic(y)
    chroma = librosa.feature.chroma_cqt(y=yh, sr=sr).mean(axis=1)
    best = []
    for i in range(12):
        for scale, prof in (("major", KK_MAJ), ("minor", KK_MIN)):
            r = np.corrcoef(np.roll(prof, i), chroma)[0, 1]
            best.append((r, NOTES[i], scale))
    best.sort(reverse=True)
    return best


def _bass_chroma(y, sr):
    """Bas bölgesindeki (C1-B3) nota dağılımı, en büyüğü 1."""
    import librosa
    yh = librosa.effects.harmonic(y)
    C = librosa.feature.chroma_cqt(y=yh, sr=sr, fmin=librosa.note_to_hz("C1"), n_octaves=3,
                                   hop_length=1024)
    v = C.mean(axis=1)
    return v / (v.max() + 1e-9)


def _madmom_key(audio):
    """madmom CNN ton modeli (Korzeniowski 2018): 24 tonun olasılıkları {(key, scale): p}."""
    from madmom.audio.signal import Signal
    from madmom.features.key import KEY_LABELS, CNNKeyRecognitionProcessor
    p = CNNKeyRecognitionProcessor()(Signal(audio, sample_rate=44100, num_channels=1))[0]
    out = {}
    for lab, v in zip(KEY_LABELS, p):
        k, sc = lab.split()
        out[(_norm(k), sc)] = float(v)
    return out


def detect_key(y, sr):
    """Dönüş: {key, scale, strength, camelot, ad, alternatifler, yontem}

    Her yöntem bağımsız: madmom CNN (Windows exe'de de var), essentia (isteğe bağlı), librosa profili.
    """
    votes = {}
    yontem = []
    audio = y.astype(np.float32)
    if sr != 44100:
        import librosa
        audio = librosa.resample(y, orig_sr=sr, target_sr=44100).astype(np.float32)
    try:
        import essentia
        import essentia.standard as es
        essentia.log.infoActive = False
        for prof, w in (("edma", 1.2), ("bgate", 1.0), ("temperley", 0.8), ("krumhansl", 0.8)):
            k, s, st = es.KeyExtractor(profileType=prof, sampleRate=44100)(audio)
            key = (_norm(k), s)
            votes[key] = votes.get(key, 0) + w * float(st)
        yontem.append("essentia")
    except Exception:
        pass
    mm = {}
    try:
        mm = _madmom_key(audio)
        for key, v in mm.items():
            votes[key] = votes.get(key, 0) + 2.5 * v
        yontem.append("madmom")
    except Exception:
        pass
    # Krumhansl profili her zaman küçük bir oy verir (CNN iki ton arasında kararsızsa bozar)
    w = 0.6 if yontem else 1.0
    for r, k, s in _librosa_key(y, sr)[:3]:
        votes[(k, s)] = votes.get((k, s), 0) + w * max(0.0, float(r))
    yontem.append("librosa")
    method = " + ".join(yontem)
    # Beşli (dominant) karışıklığını çözmek için bas notalarına bak: tonik genelde basta en çok
    # çalınan notadır. Bas kromasının farkları küçük olduğundan, CNN güvenliyse etkisi azaltılır.
    bass = _bass_chroma(y, sr)
    bass = (bass - bass.min()) / (bass.max() - bass.min() + 1e-9)
    bw = 0.25 if mm and max(mm.values()) >= 0.5 else 0.6
    total = sum(votes.values()) or 1.0
    rescored = {}
    for (k, s), v in votes.items():
        rescored[(k, s)] = v / total + bw * bass[NOTES.index(k)]
    # Göreli majör/minör ve beşli adayları da değerlendirmeye kat
    for (k, s), v in list(votes.items()):
        i = NOTES.index(k)
        for j in ((i + 7) % 12, (i + 5) % 12):
            cand = (NOTES[j], s)
            if cand not in rescored:
                rescored[cand] = 0.5 * v / total + bw * bass[j]
    ranked = sorted(rescored.items(), key=lambda kv: -kv[1])
    (key, scale), score = ranked[0]
    total = sum(v for _, v in ranked)
    tr = NOTES_TR[key] + (" minör" if scale == "minor" else " majör")
    return {
        "key": key, "scale": scale, "camelot": camelot(key, scale), "ad": tr,
        "guven": round(score / total, 2) if total else 0.0,
        "alternatifler": [f"{k} {s} ({camelot(k, s)})" for (k, s), _ in ranked[1:3]],
        "yontem": method,
    }
