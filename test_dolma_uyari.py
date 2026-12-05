import efekt as e
import ma3_canli as m


def test_fid_yoksa_uyari_var_varsa_yok():
    e.GRUP_FIX = {"rgb px": [{"fid": "", "x": i, "y": 0, "sira": i} for i in range(24)]}
    e.komutlar([{"tur": "piksel", "sekil": "dolma", "grup": "rgb px", "blok": 4}], 120)
    assert e.UYARI and "FID" in e.UYARI[0]
    e.GRUP_FIX = {"rgb px": [{"fid": str(101 + i), "x": i, "y": 0, "sira": i} for i in range(24)]}
    o = e.komutlar([{"tur": "piksel", "sekil": "dolma", "grup": "rgb px", "blok": 4}], 120)
    assert not e.UYARI and any(x.startswith("Fixture") or "Cmd('Fixture " in x for x in o)
    e.GRUP_FIX = {}


def test_rig_lua_satir_siniri():
    assert len(m.hucre_fid_lua()) < 1800 and len(m.rig_oku_lua()) < 1900
    assert "MZF" in m.rig_oku_lua()


def test_hucre_grubunda_tilt_ana_cihaza():
    e.GRUP_FIX = {"bar": [{"fid": f"{301 + i // 4}.{i % 4 + 1}", "x": i, "y": 0, "sira": i, "tip": "Bar"} for i in range(8)]}
    e.TIP_OZ = {"Bar": {"hucre_oz": ["ColorRGB_R", "ColorRGB_G", "ColorRGB_B"], "ana_oz": ["Dimmer", "Tilt"], "hucre": 4}}
    o = e.komutlar([{"tur": "pozisyon", "sekil": "dalga", "grup": "bar"}], 120)
    assert "Fixture 301 + 302" in o and not any(x.startswith('Group "bar"') for x in o)
    e.TIP_OZ = {"Bar": {"hucre_oz": ["ColorRGB_R", "Tilt"], "ana_oz": ["Dimmer"], "hucre": 4}}
    o = e.komutlar([{"tur": "pozisyon", "sekil": "dalga", "grup": "bar"}], 120)
    assert 'Group "bar"' in o
    e.GRUP_FIX, e.TIP_OZ = {}, {}


def test_layouttan_simetri_ve_satir():
    import sahne_kur as sk
    lay = {"no": 3, "ad": "Sahne", "eleman": [{"fid": str(100 + i + 10 * r), "x": i * 10, "y": r * 50} for r in range(2) for i in range(6)]}
    g = sk.layout_grup(lay)
    v = dict(sk.varyantlar(g, {"simetri", "satir"}))
    assert v["Sahne Simetri 1"] in (["100", "105"], ["110", "115"])
    assert len([a for a in v if "Simetri" in a]) == 6
    assert len([a for a in v if "Satir" in a]) == 2


def test_show_tasi_komutlari():
    o = e.grup_guncelle_komutlari([{"eski": "5", "yeni": "21"}, {"eski": "6", "yeni": ["301", "302"]}, {"eski": "7", "yeni": None}])
    assert o == ["ClearAll", "Group 21", "Store Group 5 /o /nc", "ClearAll", "Fixture 301 + 302", "Store Group 6 /o /nc", "ClearAll"]
    k = [{"preset": 3, "havuz": 22, "ad": "Drop", "katmanlar": [{"tur": "dimmer", "sekil": "chase", "grup": "5"}]}, {"ad": "presetsiz", "katmanlar": []}]
    o = e.show_preset_komutlari(k, 120) + e.show_cook_komutlari([103, 101, 103])
    assert "Store Preset 22.3 /o /nc" in o and o[-2:] == ["Cook Sequence 101 /Overwrite", "Cook Sequence 103 /Overwrite"]
