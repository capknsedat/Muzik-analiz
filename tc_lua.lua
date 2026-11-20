-- ===================== TIMECODE'U KONSOLUN İÇİNDE KURMA =====================
-- XML içe alma yerine timecode, track ve olaylar Lua nesne API'siyle tek tek oluşturulur.
-- Her adım korumalı; bir özellik bu sürümde yoksa not düşülür, kurulamazsa XML içe almaya dönülür.
local TCLOG = {}

local function korumali(ad, f)
  local ok, r = pcall(f)
  if not ok then TCLOG[#TCLOG + 1] = ad .. ": " .. tostring(r) end
  if ok then return r end
  return nil
end

local function cocukEkle(h, sinif)
  local c = korumali("Append " .. sinif, function() return h:Append(sinif) end)
  if c == nil then c = korumali("Acquire " .. sinif, function() return h:Acquire(sinif) end) end
  return c
end

local function ayarla(h, ozellik, deger)
  if h == nil then return false end
  return korumali("Set " .. ozellik, function() h:Set(ozellik, deger) return true end) == true
end

local function cueBul(seq, no)
  if seq == nil then return nil end
  local cs = korumali("cue listesi", function() return seq:Children() end) or {}
  for _, c in ipairs(cs) do
    local n = tonumber(korumali("cue no", function() return c.no end))
    if n == no or n == no * 1000 then return c end
  end
  return nil
end

local function tcApiKur(no, ad, seq0)
  TCLOG = {}
  Cmd(string.format("Delete Timecode %d /nc", no))
  Cmd(string.format('Store Timecode %d "%s" /nc', no, ad))
  local tc = korumali("timecode", function() return DataPool().Timecodes[no] end)
  if tc == nil then return 0 end
  ayarla(tc, "Duration", string.format("%.3f", (SARKI.sure or 0) + 2))  -- şarkıdan 2 sn uzun (Auto Stop payı)
  -- Şarkı bitince timecode'un başlattığı tüm playback'ler kapansın (MA kılavuzu: Switch Off = Playbacks Off).
  -- Sessiz deneme: değer adı sürüme göre farklıysa hiçbir şey bozulmaz, KURULUM.txt elle ayarı anlatır.
  pcall(function() tc:Set("SwitchOff", "Playbacks Off") end)
  local grp = cocukEkle(tc, "TrackGroup")
  if grp == nil then return 0 end
  ayarla(grp, "Name", "Seritler")
  local olay = 0
  for i, s in ipairs(SARKI.seqler) do
    local seq = korumali("sequence", function() return DataPool().Sequences[seq0 + i - 1] end)
    local trk = cocukEkle(grp, "Track")
    if trk ~= nil and seq ~= nil then
      ayarla(trk, "Name", s.satir or s.ad)
      if not ayarla(trk, "Target", seq) then trk.target = seq end
      local rng = cocukEkle(trk, "TimeRange")
      local sub = rng and cocukEkle(rng, "CmdSubTrack")
      if sub ~= nil then
        for _, e in ipairs(s.ev or {}) do
          local ev = cocukEkle(sub, "CmdEvent")
          if ev ~= nil then
            ayarla(ev, "Time", string.format("%.3f", math.max(0, e[1] + (OFSET or 0))))
            ayarla(ev, "Token", e[2])
            if e[2] == "Goto" then
              local c = cueBul(seq, e[3])
              if c ~= nil then ayarla(ev, "CueDestination", c) end
            end
            olay = olay + 1
          end
        end
      end
    end
  end
  -- Bölümler: timecode marker'ı olarak (MA'daki "Song 1" satırı gibi). Sürüme göre sınıf adı farklı olabilir;
  -- hiçbiri olmazsa sessizce geçilir, timecode yine çalışır.
  pcall(function()
    local mt = nil
    for _, sinif in ipairs({"MarkerTrack", "Markers"}) do
      mt = select(2, pcall(function() return grp:Append(sinif) end))
      if mt ~= nil and type(mt) ~= "string" then break end
      mt = nil
    end
    if mt == nil then return end
    ayarla(mt, "Name", "Bolumler")
    local markerApp, markerSay = {}, 0
    for _, b in ipairs(SARKI.bolumler or {}) do
      local m = select(2, pcall(function() return mt:Append("Marker") end))
      if m ~= nil and type(m) ~= "string" then
        ayarla(m, "Name", b[1])
        ayarla(m, "Time", string.format("%.3f", math.max(0, b[2] + (OFSET or 0))))
        ayarla(m, "Duration", string.format("%.3f", b[3] - b[2]))
        -- Marker rengi: MA3'te marker ve TimeRange'lerin kendi Appearance'ı olabilir (yatay renk).
        -- Aynı renkteki bölümler aynı görünümü paylaşır (havuzda APP0 + 80'den sonrası).
        local hex = b[4] or ""
        if #hex == 7 then
          local an = markerApp[hex]
          if an == nil then
            markerSay = markerSay + 1
            an = APP0 + 80 + markerSay
            markerApp[hex] = an
            for _, k in ipairs(gorunumKomutlari(an, hex, "Bolum " .. b[1])) do Cmd(k) end
          end
          local ok = pcall(function() m:Set("Appearance", ShowData().Appearances[an]) end)
          if not ok then Cmd(string.format("Assign Appearance %d At %s", an, m:ToAddr())) end
        end
      end
    end
  end)
  return olay
end

-- Ses: önce havuza kendisi almayı dener, olmazsa kullanıcıya üç dokunuşluk yolu gösterir.
local function sesKur(tcNo)
  if not SARKI.ses or SARKI.ses == "" then return "" end
  local havuz = korumali("Sounds havuzu", function() return Root().ShowData.MediaPools.Sounds end)
  local var = false
  if havuz ~= nil then
    for _, s in ipairs(korumali("ses listesi", function() return havuz:Children() end) or {}) do
      local fn = tostring(korumali("dosya", function() return s:Get("FileName") end) or "")
      if fn == SARKI.ses or s.name == SARKI.ses then var = true end
    end
  end
  if not var then
    for _, k in ipairs({
      string.format('Import Sound "%s" /nc', SARKI.ses),
      string.format('Import "%s" At Sound /nc', SARKI.ses),
    }) do
      if tamam(Cmd(k)) then var = true; break end
    end
  end
  if not var then
    MessageBox({title = BASLIK, message = "Şarkının sesini konsola alalım:\n" ..
      "Sounds havuzunda boş bir kutuya Edit > Import > '" .. SARKI.ses .. "' seçin, pencereyi kapatın.\n" ..
      "(Dosya USB'de gma3_library/media/sounds içinde.) Bitince Tamam'a basın.",
      commands = {{value = 1, name = "Tamam"}}})
  end
  Cmd(string.format('Assign Sound "%s" At Timecode %d', SARKI.ses, tcNo))
  return var and "" or "Ses elle alındı."
end
-- =================== TIMECODE SONU ===================
