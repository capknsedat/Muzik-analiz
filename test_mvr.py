import io
import math
import zipfile

import mvr


def gdtf_yap(ad, ozellik, isin=20.0, pan=(-270, 270), tilt=(-135, 135)):
    ch = "".join(
        f'<DMXChannel Geometry="Head"><LogicalChannel Attribute="{a}">'
        + (f'<ChannelFunction PhysicalFrom="{pan[0] if a == "Pan" else tilt[0]}" PhysicalTo="{pan[1] if a == "Pan" else tilt[1]}"/>' if a in ("Pan", "Tilt") else "")
        + "</LogicalChannel></DMXChannel>" for a in ozellik)
    x = (f'<?xml version="1.0"?><GDTF DataVersion="1.2"><FixtureType Name="{ad}" Manufacturer="Test">'
         f'<Geometries><Geometry Name="Base"><Axis Name="Yoke"><Axis Name="Head"><Beam Name="Beam" BeamAngle="{isin}"/></Axis></Axis></Geometry></Geometries>'
         f'<DMXModes><DMXMode Name="Std"><DMXChannels>{ch}</DMXChannels></DMXMode></DMXModes></FixtureType></GDTF>')
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("description.xml", x)
    return b.getvalue()


def _m(x, y, z, R=((1, 0, 0), (0, 1, 0), (0, 0, 1))):
    return "".join("{" + ",".join(str(v) for v in r) + "}" for r in R) + "{" + f"{x},{y},{z}" + "}"


def mvr_yap(fikstur, gruplar=None, katman="Rig"):
    """fikstur: [(fid, ad, gdtf_dosya, x_mm, y_mm, z_mm)], gruplar: {ad: [fid..]}."""
    gruplar = gruplar or {}
    ic = []
    grupta = {f for v in gruplar.values() for f in v}

    def fx(f):
        fid, ad, g, x, y, z = f[:6]
        R = f[6] if len(f) > 6 else ((1, 0, 0), (0, 1, 0), (0, 0, 1))
        return (f'<Fixture name="{ad}" uuid="u{fid}"><Matrix>{_m(x, y, z, R)}</Matrix><GDTFSpec>{g}</GDTFSpec><GDTFMode>Std</GDTFMode>'
                f'<FixtureID>{fid}</FixtureID><Addresses><Address break="0">{fid}</Address></Addresses></Fixture>')
    for ad, fids in gruplar.items():
        ic.append(f'<GroupObject name="{ad}" uuid="g{ad}"><Matrix>{_m(0, 0, 0)}</Matrix><ChildList>'
                  + "".join(fx(f) for f in fikstur if f[0] in fids) + "</ChildList></GroupObject>")
    ic += [fx(f) for f in fikstur if f[0] not in grupta]
    x = (f'<?xml version="1.0"?><GeneralSceneDescription verMajor="1" verMinor="6"><Scene><Layers>'
         f'<Layer name="{katman}" uuid="L1"><ChildList>{"".join(ic)}</ChildList></Layer></Layers></Scene></GeneralSceneDescription>')
    return x


def mvr_zip(fikstur, gdtfler, gruplar=None):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("GeneralSceneDescription.xml", mvr_yap(fikstur, gruplar))
        for ad, veri in gdtfler.items():
            z.writestr(ad, veri)
    return b.getvalue()


def test_mvr_oku():
    spot = gdtf_yap("Robe MegaPointe", ["Dimmer", "Pan", "Tilt", "ColorRGB_R", "ColorRGB_G", "ColorRGB_B", "Gobo1"], 4, (-270, 270), (-130, 130))
    wash = gdtf_yap("Ayrton Perseo", ["Dimmer", "Pan", "Tilt", "ColorAdd_R", "ColorAdd_G", "ColorAdd_B", "ColorAdd_W", "Zoom"], 30)
    fx = [(str(101 + i), f"Spot {i + 1}", "MegaPointe.gdtf", -3500 + i * 1000, 2000, 6000) for i in range(8)]
    fx += [(str(201 + i), f"Wash {i + 1}", "Perseo.gdtf", -2500 + i * 1000, -1000, 5500) for i in range(6)]
    veri = mvr_zip(fx, {"MegaPointe.gdtf": spot, "Perseo.gdtf": wash}, {"SPOTS": [str(101 + i) for i in range(8)]})
    r = mvr.oku(veri)
    assert len(r["fikstur"]) == 14
    f = r["fikstur"][0]
    assert f["fid"] == "101" and f["konum"] == [-3.5, 2.0, 6.0] and f["tip"] == "Robe MegaPointe" and f["adres"] == "1.101"
    assert f["yon"] == [0.0, 0.0, -1.0] and f["isin_aci"] == 4 and f["tilt"] == [-130, 130]
    adlar = [g["ad"] for g in r["gruplar"]]
    assert adlar[0] == "SPOTS" and "Tüm Ayrton Perseo" in adlar and "Tüm Robe MegaPointe" in adlar
    sp = r["gruplar"][0]["fikstur"]
    assert [x["x"] for x in sp] == list(range(8)) and all(x["y"] == 0 for x in sp)
    assert "Pan" in r["tipler"]["Robe MegaPointe"]["ozellik"] and r["tipler"]["Ayrton Perseo"]["isin_aci"] == 30


def test_matris_birlestir():
    # ebeveyn 90° döner (z ekseni) ve kayar; çocuğun x'i ebeveynin y'sine gider
    Rp = ((0, 1, 0), (-1, 0, 0), (0, 0, 1))
    M = mvr.birlestir((Rp, (1.0, 0.0, 0.0)), (((1, 0, 0), (0, 1, 0), (0, 0, 1)), (2.0, 0.0, 0.0)))
    assert M[1] == (1.0, 2.0, 0.0)
    # yukarı bakan fikstür (zeminde, x ekseninde 180°): ışın yukarı
    R = ((1, 0, 0), (0, -1, 0), (0, 0, -1))
    assert mvr.yon(R) == (0, 0, 1)


def test_mvr_grubu_fikstur_listesiyle_secilir():
    import efekt
    eski = dict(efekt.MVR_GRUP)
    try:
        efekt.MVR_GRUP = {"spots": [{"fid": "101"}, {"fid": "102"}]}
        assert efekt._grup_komutu("SPOTS") == "Fixture 101 + 102"
        assert efekt._grup_komutu("WASH") == 'Group "WASH"'
    finally:
        efekt.MVR_GRUP = eski


def test_pixel_bar_hucre_yerleri_ve_layout():
    pix = "".join(f'<GeometryReference Name="Pixel {i}" Geometry="Px" Position="{{1,0,0,{-450 + i * 100}}}{{0,1,0,0}}{{0,0,1,0}}{{0,0,0,1}}"/>' for i in range(10))
    x = ('<?xml version="1.0"?><GDTF><FixtureType Name="Bar10" Manufacturer="T"><Geometries><Geometry Name="Px"/>'
         f'<Geometry Name="Body">{pix}</Geometry></Geometries><DMXModes><DMXMode Name="Std"><DMXChannels>'
         '<DMXChannel Geometry="Px"><LogicalChannel Attribute="ColorRGB_R"/></DMXChannel></DMXChannels></DMXMode></DMXModes></FixtureType></GDTF>')
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("description.xml", x)
    fx = [(str(301 + i), f"Bar {i}", "Bar10.gdtf", -2000 + i * 2000, 0, 4000 + i * 500) for i in range(3)]
    r = mvr.oku(mvr_zip(fx, {"Bar10.gdtf": b.getvalue()}))
    f0 = r["fikstur"][0]
    assert len(f0["hucreler"]) == 10 and f0["hucreler"][0]["fid"] == "301.1"
    assert abs(f0["hucreler"][9]["konum"][0] - f0["hucreler"][0]["konum"][0] - 0.9) < 1e-6
    L = mvr.layoutlar(r["fikstur"])
    assert len(L) == 2 and len(L[0]["eleman"]) == 30


def test_patch_mvr_disari_ve_geri_oku():
    import ma3_canli as m
    pl = m.patch_coz([f"{101 + i};Spot {i};MegaPointe;Std;1.{1 + i * 30:03d};{i * 1.5};2;6;0;0;0;;Stage 1" for i in range(4)] +
                     ["101.1;Px;MegaPointe;Std;;0;0;0;0;0;0;101;Stage 1"])
    assert len(pl) == 5 and pl[-1]["ust"] == "101"
    r = mvr.oku(mvr.yaz(pl))
    assert [f["fid"] for f in r["fikstur"]] == ["101", "102", "103", "104"]
    assert abs(r["fikstur"][2]["konum"][0] - 3.0) < 1e-3 and r["fikstur"][0]["adres"] == "1.001"
