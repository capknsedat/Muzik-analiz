-- ===================== EFEKT: cue'ları gruplarınla doldurur =====================
-- Plugin konsoldaki grupları okur, her grup için görev ve dizilim sorar, sonra her bölüm cue'suna
-- dimmer + renk + BPM'e kilitli phaser yazar (Step / At Speed Hz / Phase). Vurgu sequence'ları da doldurulur.
local GOREV = {"Yok", "Wash", "Spot", "Beam/Mover", "Strobe", "Pixel"}
local GOREV_ROL = {nil, "wash", "spot", "mover", "strobe", "pixel"}
local DIZILIM = {"Lineer", "Ayna", "Grid"}
local RGB = {
  mavi = {0, 20, 100}, camgobegi = {0, 100, 100}, mor = {55, 0, 100}, kirmizi = {100, 0, 0},
  turuncu = {100, 45, 0}, magenta = {100, 0, 80}, amber = {100, 65, 0}, beyaz = {100, 100, 100},
  yesil = {0, 100, 20}, sari = {100, 90, 0},
}
local EHATA = {}
-- Bölüm cue'larına efekt yazımı şimdilik kapalı (kullanıcı isteği); true yapılınca açılır
local BOLUM_EFEKT = false

local function K(k)
  local r = Cmd(k)
  if not tamam(r) then EHATA[#EHATA + 1] = k .. "  ->  " .. tostring(r) end
  return tamam(r)
end

local function gruplariOku()
  local liste = {}
  local ok, havuz = pcall(function() return DataPool().Groups end)
  if not ok or havuz == nil then return liste end
  local okc, cs = pcall(function() return havuz:Children() end)
  if not okc or cs == nil then return liste end
  for _, g in ipairs(cs) do
    local okn, ad = pcall(function() return g.name end)
    if okn and ad and ad ~= "" then liste[#liste + 1] = {ad = ad} end
  end
  return liste
end

local function tahmin(ad)
  local a = string.lower(ad)
  local function var(...)
    for _, k in ipairs({...}) do if string.find(a, k, 1, true) then return true end end
    return false
  end
  if var("strobe", "atomic", "blinder", "jdc", "flash") then return 5, 1 end
  if var("pixel", "bar", "batten", "strip", "matrix", "tube", "grid") then return 6, 3 end
  if var("beam", "mover", "head", "sharpy", "moving", "hybrid", "mh") then return 4, 2 end
  if var("spot", "profile", "prof") then return 3, 2 end
  if var("wash", "par", "led", "flood", "aura", "cyc") then return 2, 1 end
  return 1, 1
end

-- Her grup için iki kutucuk: görev ve dizilim. Grup çoksa 6'şarlı sayfalar halinde sorar.
local function gorevleriSor(gruplar)
  local roller = {wash = {}, spot = {}, mover = {}, strobe = {}, pixel = {}}
  local gv, dv = {}, {}
  for i, ad in ipairs(GOREV) do gv[ad] = i end
  for i, ad in ipairs(DIZILIM) do dv[ad] = i end
  local sayfa = 6
  for bas = 1, #gruplar, sayfa do
    local secs = {}
    for i = bas, math.min(#gruplar, bas + sayfa - 1) do
      local g = gruplar[i]
      local tg, td = tahmin(g.ad)
      secs[#secs + 1] = {name = g.ad .. " : görev", selectedValue = tg, values = gv, type = 0}
      secs[#secs + 1] = {name = g.ad .. " : dizilim", selectedValue = td, values = dv, type = 0}
    end
    local r = MessageBox({
      title = BASLIK .. " - gruplar",
      message = "Her grubun görevini ve dizilimini seç (tahmin edildi, istersen değiştir).\n" ..
                "Lineer: soldan sağa dalga. Ayna: ortadan dışa. Grid: ikili gruplar halinde.",
      commands = {{value = 1, name = "Tamam"}, {value = 0, name = "Efektsiz geç"}},
      selectors = secs,
    })
    if r == nil or r.result ~= 1 then return nil end
    for i = bas, math.min(#gruplar, bas + sayfa - 1) do
      local g = gruplar[i]
      local tg, td = tahmin(g.ad)
      local gi = (r.selectors and r.selectors[g.ad .. " : görev"]) or tg
      local di = (r.selectors and r.selectors[g.ad .. " : dizilim"]) or td
      local rol = GOREV_ROL[gi]
      if rol then table.insert(roller[rol], {ad = g.ad, diz = di}) end
    end
  end
  return roller
end

local function adim(n)
  if not K("Step " .. n) and n > 1 then K("Next Step") end
end

local function sec(g)
  K("ClearSelection")
  K(string.format('Group "%s"', g.ad))
  -- "MAtricksReset" bazı sürümlerde komut değil: özellikler tek tek sıfırlanır
  for _, ax in ipairs({"X", "Y"}) do
    for _, oz in ipairs({"Group", "Block", "Wings", "Shuffle", "Shift"}) do
      K(string.format('Set Selection MAtricks "%s%s" 0', ax, oz))
    end
  end
  if g.diz == 2 then K("MAtricksWings 2") elseif g.diz == 3 then K("MAtricksGroups 2") end
end

local function renkVer(ad)
  local c = RGB[ad] or RGB.beyaz
  K(string.format('Attribute "ColorRGB_R" At %d', c[1]))
  K(string.format('Attribute "ColorRGB_G" At %d', c[2]))
  K(string.format('Attribute "ColorRGB_B" At %d', c[3]))
end

local function hiz(h, carpan)
  local hz = (SARKI.bpm or 120) / 60 * (h or 1) * (carpan or 1)
  K(string.format("At Speed Hz %.3f", hz))
end

local function renkler(ad)
  local a, b = string.match(ad or "", "^([^+]+)%+(.+)$")
  if a then return a, b end
  return ad or "beyaz", nil
end

-- Dimmer adımları: değer listesi, faz yayılımı
local function dimmerFaz(degerler, h, carpan, faz)
  for i, v in ipairs(degerler) do
    adim(i)
    K(string.format('Attribute "Dimmer" At %d', v))
  end
  hiz(h, carpan)
  if faz then K("At Phase 0 Thru " .. faz) end
end

local function konumFaz(noktalar, h, carpan, faz)
  for i, p in ipairs(noktalar) do
    adim(i)
    if p[1] then K(string.format('Attribute "Pan" At %d', p[1])) end
    if p[2] then K(string.format('Attribute "Tilt" At %d', p[2])) end
  end
  hiz(h, carpan)
  if faz then K("At Phase 0 Thru " .. faz) end
end

-- Bir grup + efekt adı + bölüm görünümü
local function efektYaz(g, ef, L)
  sec(g)
  adim(1)
  local a, b = renkler(L.renk)
  local y = L.yog or 80
  if ef == "iki_renk" then
    K(string.format('Attribute "Dimmer" At %d', y))
    renkVer(a)
    adim(2)
    renkVer(b or "beyaz")
    hiz(L.hiz, 0.5)
    K("At Phase 0 Thru 360")
    return
  end
  renkVer(a)
  if ef == "dalga" or ef == "yavas_dalga" then
    dimmerFaz({math.floor(y * 0.15), y}, L.hiz, 1, 360)
  elseif ef == "chase" then
    dimmerFaz({y, 0, 0, 0}, L.hiz, 1, 360)
  elseif ef == "nabiz" then
    dimmerFaz({y, math.floor(y * 0.3)}, L.hiz, 1, nil)
  elseif ef == "flas_vurus" then
    dimmerFaz({y, 0}, L.hiz, 2, nil)
  elseif ef == "hizlanan" then
    dimmerFaz({y, 0}, L.hiz, 2, nil)
  elseif ef == "yavas_tilt" or ef == "fan_daralan" or ef == "hizli_fan" then
    K(string.format('Attribute "Dimmer" At %d', y))
    konumFaz({{nil, -25}, {nil, 25}}, L.hiz, ef == "hizli_fan" and 1 or 0.5, 360)
  elseif ef == "sekiz" then
    K(string.format('Attribute "Dimmer" At %d', y))
    konumFaz({{-30, 15}, {0, -15}, {30, 15}, {0, -15}}, L.hiz, 0.5, 360)
  elseif ef == "genis_daire" or ef == "yavas_daire" then
    local r = ef == "genis_daire" and 35 or 20
    K(string.format('Attribute "Dimmer" At %d', y))
    konumFaz({{0, r}, {r, 0}, {0, -r}, {-r, 0}}, L.hiz, 0.5, 360)
  else
    K(string.format('Attribute "Dimmer" At %d', y))
  end
end

local function kaydet(n, cue)
  K(string.format("Store Sequence %d Cue %d /m /nc", n, cue))
  K("ClearAll")
end

local function hepsi(roller)
  local t = {}
  for _, rol in ipairs({"wash", "spot", "mover", "strobe", "pixel"}) do
    for _, g in ipairs(roller[rol]) do t[#t + 1] = g end
  end
  return t
end

local function yoksa(liste, yedek)
  if liste and #liste > 0 then return liste end
  return yedek
end

-- Vurgu sequence'ı içeriği (cue 1): şerit adına göre
local function vurguYaz(n, s, roller)
  local hep = hepsi(roller)
  local k = string.upper(s.satir or "")
  local function statik(liste, y, renk)
    for _, g in ipairs(liste) do sec(g); adim(1); renkVer(renk); K(string.format('Attribute "Dimmer" At %d', y)) end
  end
  if k == "IMPACT" then
    statik(hep, 100, "beyaz")
  elseif k == "BLACKOUT" then
    statik(hep, 0, "beyaz")
    K(string.format('Set Sequence %d Property "Priority" "High"', n))
  elseif k == "STROBE" or k == "BUILD" then
    for _, g in ipairs(yoksa(roller.strobe, hep)) do
      sec(g); adim(1); renkVer("beyaz"); dimmerFaz({100, 0}, 1, k == "STROBE" and 4 or 2, nil)
    end
  elseif k == "KICK" then
    statik(yoksa(roller.wash, hep), 100, "beyaz")
  elseif k == "SNARE" then
    statik(yoksa(roller.strobe, yoksa(roller.spot, hep)), 100, "beyaz")
  elseif k == "VOKAL" then
    statik(yoksa(roller.spot, hep), 70, "beyaz")
  elseif k == "BAS" then
    for _, g in ipairs(yoksa(roller.pixel, yoksa(roller.wash, hep))) do efektYaz(g, "nabiz", {yog = 90, renk = "kirmizi", hiz = 1}) end
  elseif k == "LEAD" then
    for _, g in ipairs(yoksa(roller.mover, hep)) do efektYaz(g, "yavas_tilt", {yog = 85, renk = "camgobegi", hiz = 1}) end
  elseif k == "BREAKDOWN" then
    statik(yoksa(roller.wash, hep), 30, "amber")
  else
    return false
  end
  kaydet(n, 1)
  return true
end

-- HAT (Go+ adımları): her adımda farklı bir grup parlar
local function adimYaz(n, s, roller)
  local hep = yoksa(roller.pixel, yoksa(roller.wash, hepsi(roller)))
  if #hep == 0 then return end
  for c = 1, #s.cues do
    local g = hep[((c - 1) % #hep) + 1]
    sec(g); adim(1); renkVer("beyaz"); K('Attribute "Dimmer" At 60')
    kaydet(n, c)
  end
end

local function cueDoldur(seq0)
  local gruplar = gruplariOku()
  if #gruplar == 0 then
    return "Konsolda grup bulunamadı; cue'lar boş bırakıldı. Grupları oluşturup plugin'i tekrar çalıştırın."
  end
  local roller = gorevleriSor(gruplar)
  if roller == nil then return "Efekt doldurma atlandı." end
  if #hepsi(roller) == 0 then return "Hiçbir gruba görev verilmedi; cue'lar boş bırakıldı." end
  local say = 0
  K("ClearAll")
  for i, s in ipairs(SARKI.seqler) do
    local n = seq0 + i - 1
    if s.tur == "ana" and not BOLUM_EFEKT then
      -- bölüm cue'ları boş kalır (ad ve renkleriyle)
    elseif s.tur == "ana" then
      for _, c in ipairs(s.cues) do
        if c.look then
          for rol, ef in pairs(c.look.ef or {}) do
            for _, g in ipairs(roller[rol] or {}) do efektYaz(g, ef, c.look) end
          end
          -- görevi olmayan ama grubu olan roller: wash efektiyle aydınlat
          if #(roller.wash) == 0 then
            for _, g in ipairs(hepsi(roller)) do efektYaz(g, (c.look.ef or {}).wash or "dalga", c.look) end
          end
          kaydet(n, c.no)
          say = say + 1
        end
      end
    elseif s.tur == "adim" then
      adimYaz(n, s, roller)
    else
      if vurguYaz(n, s, roller) then say = say + 1 end
    end
  end
  local m = say .. " cue efektle dolduruldu."
  if #EHATA > 0 then
    m = m .. "\n" .. #EHATA .. " komut kabul edilmedi (ilk: " .. EHATA[1] .. "). Sistem penceresinde liste var."
    for _, h in ipairs(EHATA) do ErrPrintf("%s efekt: %s", BASLIK, h) end
  end
  return m
end
-- =================== EFEKT SONU ===================
