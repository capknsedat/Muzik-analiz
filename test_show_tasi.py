import show_tasi as st

ICERIK = {"5": {"ad": "Intro", "cueler": {
    "1": {"ad": "Giris", "recipe": 0, "deger": {"101": {"Dimmer": [100.0]}, "102": {"Dimmer": [100.0]}}},
    "2": {"ad": "Dalga", "recipe": 0, "deger": {f: {"Tilt": [10.0, 90.0]} for f in ("101", "102", "103")},
          "faz": {"101": {"Tilt": 0.0}, "102": {"Tilt": 120.0}, "103": {"Tilt": 240.0}}},
    "3": {"ad": "Hazir", "recipe": 2, "deger": {"101": {"Dimmer": [50.0]}}},
}}}
GRUP = [{"no": 3, "ad": "Spot", "fikstur": [{"fid": "101"}, {"fid": "102"}]}]


def test_grup_bul():
    assert st.grup_bul(["101", "102"], GRUP) == (["3"], [])
    assert st.grup_bul(["101", "102", "103"], GRUP) == (["3"], ["103"])


def test_plan_ve_komut():
    p = st.plan(ICERIK, GRUP, dolu_preset=[201])
    d = {x["cue"]: x for x in p}
    assert d["1"]["durum"] == "tasinir" and d["1"]["gruplar"] == ["3"] and d["1"]["preset"] == "21.202"
    assert d["2"]["phaser"] and d["2"]["yeni_grup"]["fidler"] == ["103"] and d["2"]["yayilma"] == {"Tilt": [0.0, 240.0]}
    assert any("Pozisyon" in u for u in d["2"]["uyari"])
    assert d["3"]["durum"] == "recipe"
    k = st.komutlar(p)
    assert "Store Group 900 /o /nc" in k and "Store Preset 21.202 /o /nc" in k
    assert "At Sequence 5 Cue 2" in k and 'Set Sequence 5 Cue 2 Part 0.1 Property "PhaseTo" 240' in k
    assert not any("Cue 3" in x for x in k)
    assert st.komutlar(p, secili={"5.1"}) and not any("Cue 2" in x for x in st.komutlar(p, secili={"5.1"}))


def test_esitle():
    h = st.hafiza_guncelle({}, ICERIK)
    assert st.esitle(h, ICERIK)["ayni"].__len__() == 3
    import copy
    k2 = copy.deepcopy(ICERIK)
    k2["5"]["cueler"]["1"]["deger"]["101"]["Dimmer"] = [50.0]
    del k2["5"]["cueler"]["3"]
    k2["5"]["cueler"]["4"] = {"ad": "Yeni", "recipe": 0, "deger": {"101": {"Dimmer": [10.0]}}}
    h["5.2"]["exe"] = True
    k2["5"]["cueler"]["2"]["faz"]["103"]["Tilt"] = 200.0
    e = st.esitle(h, k2)
    assert [x["anahtar"] for x in e["degisen"]] == ["5.1"]
    assert [x["anahtar"] for x in e["silinen"]] == ["5.3"]
    assert [x["anahtar"] for x in e["eklenen"]] == ["5.4"]
    assert [x["anahtar"] for x in e["catisma"]] == ["5.2"]
    h2 = st.hafiza_guncelle(h, k2, {"5.2": "exe"})
    assert "5.3" not in h2 and "5.4" in h2 and h2["5.2"]["exe"]
    h["9.1"] = {"iz": "x"}
    assert "9.1" not in [x["anahtar"] for x in st.esitle(h, k2)["silinen"]]
