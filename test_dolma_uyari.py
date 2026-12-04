import efekt as e
import ma3_canli as m


def test_fid_yoksa_uyari_var_varsa_yok():
    e.GRUP_FIX = {"rgb px": [{"fid": "", "x": i, "y": 0, "sira": i} for i in range(24)]}
    e.komutlar([{"tur": "piksel", "sekil": "dolma", "grup": "rgb px", "blok": 4}], 120)
    assert e.UYARI and "FID" in e.UYARI[0]
    e.GRUP_FIX = {"rgb px": [{"fid": str(101 + i), "x": i, "y": 0, "sira": i} for i in range(24)]}
    o = e.komutlar([{"tur": "piksel", "sekil": "dolma", "grup": "rgb px", "blok": 4}], 120)
    assert not e.UYARI and any(x.startswith("Fixture") for x in o)
    e.GRUP_FIX = {}


def test_rig_lua_satir_siniri():
    assert len(m.hucre_fid_lua()) < 1800 and len(m.rig_oku_lua()) < 1900
    assert "MZF" in m.rig_oku_lua()
