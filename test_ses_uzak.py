import os
import re

import ma3
import ma3_canli
import ses


def test_ses_uzak_parcalari_birlesince_xml_ayni(tmp_path, monkeypatch):
    mp3 = tmp_path / "sarki.mp3"
    mp3.write_bytes(b"x" * 10)
    xml = '<GMA3 a="1">\n' + "".join(f'<Block Base64="{"Ab+/=" * 300}{i}"/>\n' for i in range(40)) + "it's \\ son\n</GMA3>\n"
    monkeypatch.setattr(ses, "konsol_mp3_uzak", lambda y: str(mp3))
    monkeypatch.setattr(ma3_canli, "AG_SES", True)  # ağdan gönderim kapalı (sedat 5.12); kod yine doğru birleşmeli
    monkeypatch.setattr(ma3, "ses_tc_xml", lambda y, s, fp: open(fp, "w", encoding="utf-8").write(xml))
    out, notu = ma3_canli._ses_uzak(3, {"sure": 10}, str(mp3), outdir=str(tmp_path), ses_var=False)
    assert "ağdan" in notu
    assert all(k.startswith('Lua "') and '"' not in k[5:-1] for k in out)
    govde = "".join(re.search(r"f:write\('(.*)'\) f:close\(\) end\"$", k, re.S).group(1) for k in out if "f:write('" in k)
    geri = re.sub(r"\\(034|n|'|\\)", lambda m: {"034": '"', "n": "\n", "'": "'", "\\": "\\"}[m.group(1)], govde)
    assert geri == xml
    for _, g, _ in ma3_canli._onayli_paketler(out):  # ack eklenince de MA3 satır sınırının altında
        assert len(ma3_canli._lua(g + " Cmd('SendOSC '..(MZO or 2)..' \\034/muzik/ack,s,123456\\034')")) <= 1800


def test_ses_uzak_cevap_yoksa_dosya_gitmez(tmp_path, monkeypatch):
    mp3 = tmp_path / "sarki.mp3"
    mp3.write_bytes(b"x")
    monkeypatch.setattr(ses, "konsol_mp3_uzak", lambda y: str(mp3))
    for var in (None, True):
        out, _ = ma3_canli._ses_uzak(3, {}, str(mp3), outdir=str(tmp_path), ses_var=var)
        assert len(out) == 1 and "f:write" not in out[0]


def test_ses_uzak_kapaliyken_agdan_gitmez(tmp_path, monkeypatch):
    mp3 = tmp_path / "sarki.mp3"
    mp3.write_bytes(b"x" * 10)
    monkeypatch.setattr(ses, "konsol_mp3_uzak", lambda y: str(mp3))
    kl, notu = ma3_canli._ses_uzak(101, {"sure": 10}, str(mp3), str(tmp_path), ses_var=False)
    assert len(kl) == 1 and "ağdan gönderilmez" in notu
