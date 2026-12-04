"""Sahne Kur (sedat, 4 Aralık): exe ışıkları PROGRAMLAMAZ (sequence / cue'ya pozisyon ya da efekt yazmaz).
Yalnız hazırlık yapar:
- Otomatik group: seçilen gruptan Odd / Even (soldan sağa ve aynalı), Sol / Sağ yarı, Dıştan içe / İçten dışa sıralı gruplar.
- Renk preset'leri: RGB (ve RGBW / ColorAdd) cihazlarda standart renkler; renk çarklı cihazlarda çarktaki her slot
  (konsol fikstür tipinin çarkından okunur, At ChannelSet "ad" ile).
Gruplar ve preset'ler konsolda ilk boş numaraya yazılır, var olan hiçbir şeyin üstüne yazılmaz."""

VARYANT = {
    "odd_even": "Odd / Even",
    "odd_even_ayna": "Odd / Even aynalı",
    "sol_sag": "Sol / Sağ yarı",
    "dis_ic": "Dıştan içe / İçten dışa",
    "satir": "Satır satır (ön / arka sıralar)",
    "sutun": "Sütun sütun",
    "merkez": "Merkezden dışa / Dıştan merkeze",
    "tip": "Cihaz tipine göre",
    "simetri": "Simetrik çiftler (dıştan içe)",
}


def layout_grup(lay, gruplar=()):
    """Layout'u (MA3 layout: eleman = fid, x, y) Sahne Kur'un anladığı gruba çevirir. Tip, group'lardaki aynı FID'den."""
    tip = {str(f.get("fid")): f.get("tip") for g in gruplar for f in g.get("fikstur") or []}
    fx = [{"fid": str(e["fid"]).strip(), "x": float(e.get("x") or 0), "y": -float(e.get("y") or 0), "tip": tip.get(str(e["fid"]).strip())}
          for e in lay.get("eleman") or [] if str(e.get("fid") or "").strip()]
    return {"no": "L" + str(lay.get("no")), "ad": _temiz(lay.get("ad") or f"Layout {lay.get('no')}", 20), "fikstur": fx}


def _kume(vs, tol):
    """Yakın değerleri aynı sıraya toplar: [(merkez, [indeks..])] küçükten büyüğe."""
    out = []
    for i in sorted(range(len(vs)), key=lambda i: vs[i]):
        if out and abs(vs[i] - out[-1][0]) <= tol:
            out[-1][1].append(i)
        else:
            out.append([vs[i], [i]])
    return out

# RGB renk preset'leri (ad, R, G, B, W); W yalnız ColorAdd_W'li cihazlarda kullanılır
RENKLER = (
    ("White", 100, 100, 100, 100), ("Red", 100, 0, 0, 0), ("Orange", 100, 35, 0, 0), ("Amber", 100, 55, 0, 0),
    ("Yellow", 100, 90, 0, 0), ("Lime", 60, 100, 0, 0), ("Green", 0, 100, 0, 0), ("Cyan", 0, 100, 100, 0),
    ("Light Blue", 30, 70, 100, 0), ("Blue", 0, 15, 100, 0), ("Deep Blue", 0, 0, 70, 0), ("UV", 35, 0, 100, 0),
    ("Lavender", 70, 45, 100, 0), ("Magenta", 100, 0, 100, 0), ("Pink", 100, 30, 60, 0), ("Warm White", 100, 75, 45, 60),
)


def _temiz(s, n=30):
    return str(s or "").replace('"', "").replace("'", "").replace("\\", "").strip()[:n]


def _fid_say(f):
    a, _, b = str(f).partition(".")
    try:
        return int(a), (int(b) if b else 0)
    except ValueError:
        return 10 ** 9, 0


def _sirali(g):
    """Grubun FID'li fikstürleri soldan sağa (grid x, sonra y, sonra FID)."""
    fx = [f for f in g.get("fikstur") or [] if str(f.get("fid") or "").strip()]
    return sorted(fx, key=lambda f: (float(f.get("x") or 0), float(f.get("y") or 0), _fid_say(f["fid"])))


def varyantlar(g, secim):
    """Seçilen grup için [(ad, [fid...])] (FID sırası = MA3 grubundaki seçim sırası)."""
    fx = _sirali(g)
    n = len(fx)
    if n < 2:
        return []
    ad = _temiz(g.get("ad") or f"Grup {g.get('no')}", 20)
    fid = [str(f["fid"]) for f in fx]
    out = []
    if "odd_even" in secim:
        out += [(f"{ad} Odd", fid[0::2]), (f"{ad} Even", fid[1::2])]
    if "odd_even_ayna" in secim:  # dıştan sayılır: iki uçtaki ilk ışıklar Odd, sağ yarı sağdan sayılır
        tek = [fid[i] for i in range(n) if min(i, n - 1 - i) % 2 == 0]
        cift = [fid[i] for i in range(n) if min(i, n - 1 - i) % 2 == 1]
        out += [(f"{ad} Odd Ayna", tek), (f"{ad} Even Ayna", cift)]
    if "sol_sag" in secim:
        h = n // 2
        out += [(f"{ad} Sol", fid[:h]), (f"{ad} Sag", fid[n - h:])]
    if "dis_ic" in secim:  # seçim sırası: uçlardan ortaya (phaser dıştan içe akar) ve tersi
        sira = []
        i, j = 0, n - 1
        while i <= j:
            sira.append(fid[i])
            if i != j:
                sira.append(fid[j])
            i, j = i + 1, j - 1
        out += [(f"{ad} Distan Ice", sira), (f"{ad} Icten Disa", sira[::-1])]
    if {"satir", "sutun", "merkez", "tip", "simetri"} & set(secim):
        xs, ys = [float(f.get("x") or 0) for f in fx], [float(f.get("y") or 0) for f in fx]
        gx, gy = (max(xs) - min(xs)) or 1.0, (max(ys) - min(ys)) or 1.0
        if "satir" in secim:  # ön sıra = en alttaki (y küçük); her satır soldan sağa
            k = _kume(ys, gy * 0.08)
            if 1 < len(k) <= 16:
                out += [(f"{ad} Satir {n}", [fid[i] for i in sorted(l, key=lambda i: xs[i])]) for n, (_, l) in enumerate(k, 1)]
        if "sutun" in secim:
            k = _kume(xs, gx * 0.04)
            if 1 < len(k) <= 24:
                out += [(f"{ad} Sutun {n}", [fid[i] for i in sorted(l, key=lambda i: ys[i])]) for n, (_, l) in enumerate(k, 1)]
        if "merkez" in secim:
            cx, cy = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
            sira = sorted(range(n), key=lambda i: ((xs[i] - cx) / gx) ** 2 + ((ys[i] - cy) / gy) ** 2)
            out += [(f"{ad} Merkezden Disa", [fid[i] for i in sira]), (f"{ad} Distan Merkeze", [fid[i] for i in sira[::-1]])]
        if "simetri" in secim:  # ortaya göre aynalı çiftler: aynı satırda, orta çizgiye eşit uzaklıkta sol + sağ
            cx = (max(xs) + min(xs)) / 2
            kul, ciftler = set(), []
            for i in sorted(range(n), key=lambda i: -abs(xs[i] - cx)):
                if i in kul or xs[i] - cx >= -gx * 0.02:
                    continue
                aday = [j for j in range(n) if j not in kul and j != i and xs[j] - cx > gx * 0.02
                        and abs((xs[j] - cx) + (xs[i] - cx)) <= gx * 0.05 and abs(ys[j] - ys[i]) <= gy * 0.08]
                if aday:
                    j = min(aday, key=lambda j: abs((xs[j] - cx) + (xs[i] - cx)) + abs(ys[j] - ys[i]))
                    kul |= {i, j}
                    ciftler.append((abs(xs[i] - cx), ys[i], [fid[i], fid[j]]))
            orta = [fid[i] for i in range(n) if abs(xs[i] - cx) <= gx * 0.02]
            if len(ciftler) >= 2:
                ciftler.sort(key=lambda c: (-round(c[0] / (gx * 0.05)), c[1]))
                out += [(f"{ad} Simetri {m}", l) for m, (_, _, l) in enumerate(ciftler[:24], 1)]
                if orta:
                    out.append((f"{ad} Orta", orta))
        if "tip" in secim:
            tl = {}
            for f in fx:
                if f.get("tip"):
                    tl.setdefault(f["tip"], []).append(str(f["fid"]))
            if len(tl) > 1:
                out += [(f"{ad} {_temiz(t, 14)}", l) for t, l in tl.items()]
    return [(a, l) for a, l in out if l]


def _ilk_bos_lua(havuz_ifade, no, kayit_cmd, etiket_cmd, ad):
    """Konsolda no'dan başlayıp ilk boş yere yazar (var olanın üstüne yazmaz)."""
    return ('Lua "local n=' + str(int(no)) + f" local p={havuz_ifade} while p[n] do n=n+1 end "
            f"Cmd('{kayit_cmd}'..n..' /nc') Cmd('{etiket_cmd}'..n..' \\034{ad}\\034') "
            f"Printf('MuzikAnaliz Sahne Kur: {ad} -> '..n)\"")


def grup_komutlari(gruplar, secim, ilk_no=101):
    """Seçilen gruplar x varyantlar -> MA3 komutları. Dönüş (komutlar, grup sayısı)."""
    kl, say = ["ClearAll"], 0
    for g in gruplar:
        for ad, fl in varyantlar(g, secim):
            kl += ["Fixture " + " + ".join(fl),
                   _ilk_bos_lua("DataPool().Groups", ilk_no, "Store Group ", "Label Group ", _temiz(ad)), "ClearAll"]
            say += 1
    return (kl if say else []), say


def renk_komutlari(gruplar, tipler, rgb=True, teker=True, ilk_no=101):
    """Renk preset'leri (Preset 4.x). RGB'liler tek preset'te birlikte (Red = bütün RGB gruplar); renk çarklılar için
    her grup tipinin çarkındaki slotlar konsolda okunur ve her slot ayrı preset olur ("<grup> <slot>").
    Dönüş (komutlar, {rgb: grup sayısı, teker: grup sayısı})."""
    tipler = tipler or {}

    def oz(g):
        s = set(g.get("ozellik") or [])
        for f in g.get("fikstur") or []:
            s |= set((tipler.get(f.get("tip")) or {}).get("ozellik") or [])
        return s

    rgb_g = [g for g in gruplar if oz(g) & {"ColorRGB_R", "ColorAdd_R"}]
    tek_g = [g for g in gruplar if "Color1" in oz(g) and g not in rgb_g]
    kl = []
    if rgb and rgb_g:
        sec = " + ".join(f"Group {int(float(g['no']))}" for g in rgb_g if str(g.get("no") or "").replace(".", "").isdigit())
        hepsi = set().union(*(oz(g) for g in rgb_g))
        for ad, r, gg, b, w in RENKLER:
            kl += ["ClearAll", sec]
            if "ColorRGB_R" in hepsi:
                kl += [f'Attribute "ColorRGB_R" At {r}', f'Attribute "ColorRGB_G" At {gg}', f'Attribute "ColorRGB_B" At {b}']
            if "ColorAdd_R" in hepsi:
                kl += [f'Attribute "ColorAdd_R" At {r}', f'Attribute "ColorAdd_G" At {gg}', f'Attribute "ColorAdd_B" At {b}']
                if "ColorAdd_W" in hepsi:
                    kl.append(f'Attribute "ColorAdd_W" At {w}')
            kl.append(_ilk_bos_lua("DataPool().PresetPools[4]", ilk_no, "Store Preset 4.", "Label Preset 4.", ad))
        kl.append("ClearAll")
    if teker and tek_g:
        for g in tek_g:
            try:
                no = int(float(g["no"]))
            except (KeyError, TypeError, ValueError):
                continue
            gad = _temiz(g.get("ad") or f"Grup {no}", 16)
            # Çarktaki slot adları fikstür tipinden (Wheels > Color... > slotlar). Open / boş slot atlanır.
            kl.append('Lua "local P=function(f) local ok,r=pcall(f) if ok then return r end end '
                      f"Cmd('ClearAll') Cmd('Group {no}') local i=SelectionFirst() if not i then return end "
                      "local h=GetSubfixture(i) local ft=P(function() return h:Get('FixtureType') end) "
                      "local W=ft and P(function() return ft.Wheels end) local ad={} "
                      "if W then for _,w in ipairs(W:Children()) do if tostring(w.name):lower():find('colo') then "
                      "for _,s in ipairs(w:Children()) do local a=tostring(s.name or '') "
                      "if a~='' and not a:lower():find('open') then ad[#ad+1]=a end end break end end end "
                      f"local n={int(ilk_no)} local p=DataPool().PresetPools[4] local k=0 "
                      "for _,a in ipairs(ad) do Cmd('ClearAll') " + f"Cmd('Group {no}') "
                      "Cmd('Attribute \\034Color1\\034 At ChannelSet \\034'..a..'\\034') while p[n] do n=n+1 end "
                      f"Cmd('Store Preset 4.'..n..' /nc') Cmd('Label Preset 4.'..n..' \\034{gad} '..a..'\\034') k=k+1 end "
                      f"Cmd('ClearAll') Printf('MuzikAnaliz Sahne Kur: {gad} renk carki '..k..' preset')\"")
    return kl, {"rgb": len(rgb_g) if rgb else 0, "teker": len(tek_g) if teker else 0}
