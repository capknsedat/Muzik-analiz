import sahne_kur as sk

G = {"no": "5", "ad": "Spot", "ozellik": ["Dimmer", "Pan", "Tilt", "Color1"],
     "fikstur": [{"fid": str(100 + i), "x": i, "y": 0, "tip": "Spot"} for i in range(1, 7)]}
R = {"no": "6", "ad": "Wash", "ozellik": ["Dimmer", "ColorRGB_R"], "fikstur": [{"fid": "201", "x": 0, "y": 0, "tip": "W"}]}


def test_varyantlar():
    v = dict(sk.varyantlar(G, {"odd_even", "odd_even_ayna", "sol_sag", "dis_ic"}))
    assert v["Spot Odd"] == ["101", "103", "105"] and v["Spot Even"] == ["102", "104", "106"]
    assert v["Spot Odd Ayna"] == ["101", "103", "104", "106"] and v["Spot Even Ayna"] == ["102", "105"]
    assert v["Spot Sol"] == ["101", "102", "103"] and v["Spot Sag"] == ["104", "105", "106"]
    assert v["Spot Distan Ice"] == ["101", "106", "102", "105", "103", "104"]


def test_grup_komutlari_bos_yere():
    kl, n = sk.grup_komutlari([G], {"odd_even"}, 101)
    assert n == 2 and kl[1] == "Fixture 101 + 103 + 105" and "while p[n]" in kl[2] and "Store Group" in kl[2]


def test_renk():
    kl, n = sk.renk_komutlari([G, R], {}, True, True, 101)
    assert n == {"rgb": 1, "teker": 1}
    assert "Group 6" in kl and 'Attribute "ColorRGB_R" At 100' in kl
    assert any("ChannelSet" in k and "Group 5" in k for k in kl)
    assert all(len(k) < 1800 for k in kl)
