"""Update'te tek cue'nun yeri değişince bütün şerit değil, yalnız o olay konsolda yerinde düzeltilmeli."""
import copy
import ma3_canli
import serit


def _spec(t2):
    cues = [{"no": 1, "ad": "A"}, {"no": 2, "ad": "B"}, {"no": 3, "ad": "C"}]
    ol = [["goto", 1.0, 1, "A"], ["goto", t2, 2, "B"], ["goto", 5.0, 3, "C"], ["goto", 7.0, 1, "A"]]
    return {"tc_no": 5, "bitis": "off", "bolumler": [], "tc_ad": "x",
            "sequenceler": [{"ad": "LEAD", "satir": "LEAD", "no": 201, "cues": cues, "olaylar": ol, "sira": 0}]}


def _kur(monkeypatch, tmp_path, t2):
    (tmp_path / ".onbellek").mkdir(exist_ok=True)
    monkeypatch.setattr(serit, "yukle", lambda p: {"seritler": []})
    monkeypatch.setattr(serit, "ma3_sira_ata", lambda d: False)
    monkeypatch.setattr(serit, "ma3_spec", lambda d: copy.deepcopy(_spec(t2)))
    monkeypatch.setattr(ma3_canli, "ses_komutlari", lambda *a: ([], "müzik"))


def _gonder(monkeypatch, tmp_path, t2, seritler):
    _kur(monkeypatch, tmp_path, t2)
    return ma3_canli.canli_tc_komutlari(str(tmp_path), seritler, ilk_kez=seritler is None)


def test_tek_olay_yerinde_duzeltilir(monkeypatch, tmp_path):
    k1, _, _ = _gonder(monkeypatch, tmp_path, 3.0, None)  # ilk: MA3'e gönder, satır baştan
    assert any("Append('CmdEvent')" in k for k in k1)
    k2, oz, _ = _gonder(monkeypatch, tmp_path, 3.5, ["LEAD"])  # Update: 2. cue 3.0 -> 3.5
    assert not any("Append('CmdEvent')" in k for k in k2), "bütün satır yeniden yazılmamalı"
    assert not any("Delete '..c[i]" in k for k in k2), "eski olaylar silinmemeli"
    d = [k for k in k2 if "olay duzeltildi" in k]
    assert len(d) == 1 and "{2,3.500,'Goto',2}" in d[0] and "#c~=4" in d[0]
    assert "{1,1.000" not in d[0]  # değişmeyen olay gitmez
    assert any("1 olay düzeltildi" in x for x in oz)


def test_olay_sayisi_degisince_tam_yazilir(monkeypatch, tmp_path):
    _gonder(monkeypatch, tmp_path, 3.0, None)
    _kur(monkeypatch, tmp_path, 3.0)
    sp = _spec(3.0); sp["sequenceler"][0]["olaylar"].append(["goto", 9.0, 2, "B"])
    monkeypatch.setattr(serit, "ma3_spec", lambda d: copy.deepcopy(sp))
    k, _, _ = ma3_canli.canli_tc_komutlari(str(tmp_path), ["LEAD"], ilk_kez=False)
    assert any("Append('CmdEvent')" in x for x in k)


def test_ma3e_gonder_hep_tam_yazar(monkeypatch, tmp_path):
    _gonder(monkeypatch, tmp_path, 3.0, None)
    k, _, _ = _gonder(monkeypatch, tmp_path, 3.5, None)
    assert any("Append('CmdEvent')" in x for x in k)


def test_cok_olay_satir_siniri(monkeypatch, tmp_path):
    def sp(kay):
        return {"tc_no": 5, "bitis": "off", "bolumler": [], "tc_ad": "x", "sequenceler": [{"ad": "LEAD", "satir": "LEAD", "no": 201,
                "cues": [{"no": 1, "ad": "A"}], "olaylar": [["goto", i * 2.0 + (kay if i % 3 == 0 else 0), 1, "A"] for i in range(120)], "sira": 0}]}
    _kur(monkeypatch, tmp_path, 0)
    monkeypatch.setattr(serit, "ma3_spec", lambda d: sp(0))
    ma3_canli.canli_tc_komutlari(str(tmp_path), None)
    monkeypatch.setattr(serit, "ma3_spec", lambda d: sp(0.5))
    k, _, _ = ma3_canli.canli_tc_komutlari(str(tmp_path), ["LEAD"], ilk_kez=False)
    d = [x for x in k if "olay duzeltildi" in x]
    assert len(d) >= 2 and all(len(x) <= 1400 for x in d)
    assert sum(x.count("'Goto',") for x in d) == 40


def test_yapi_degisince_fazla_cueler_yedekli_silinir(monkeypatch, tmp_path):
    _gonder(monkeypatch, tmp_path, 3.0, None)  # ilk gönderim: kayıt oluşur
    k, _, _ = _gonder(monkeypatch, tmp_path, 3.0, ["LEAD"])
    yedek = ma3_canli._seq_yedek("LEAD", _spec(3.0)["sequenceler"][0]["cues"])
    assert yedek not in k  # kayıt varken Goto sequence'e dokunulmaz
    _kur(monkeypatch, tmp_path, 3.0)
    sp = _spec(3.0); sp["sequenceler"][0]["seq_sifirla"] = True
    monkeypatch.setattr(serit, "ma3_spec", lambda d: copy.deepcopy(sp))
    k, _, _ = ma3_canli.canli_tc_komutlari(str(tmp_path), ["LEAD"], ilk_kez=False)
    assert yedek in k  # Update'te "Sil" denildi: ilk gönderim gibi yedek + fazlalar silinir


def test_muzik_kutusu_kapaliysa_ses_gitmez(monkeypatch, tmp_path):
    cagri = []
    _kur(monkeypatch, tmp_path, 3.0)
    monkeypatch.setattr(ma3_canli, "ses_komutlari", lambda *a, **k: (cagri.append(1), (["SES_KOMUTU"], "müzik eklendi"))[1])
    k, oz, _ = ma3_canli.canli_tc_komutlari(str(tmp_path), None, ses=False)
    assert not cagri and "SES_KOMUTU" not in k and "müzik gönderilmedi (kutu kapalı)" in oz
    k, oz, _ = ma3_canli.canli_tc_komutlari(str(tmp_path), None)  # varsayılan: müzik gider
    assert cagri and "SES_KOMUTU" in k
