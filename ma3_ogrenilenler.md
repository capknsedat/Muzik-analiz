# grandMA3 Lua / komut notları — eğitim plugin'lerinden öğrenilenler
# grandMA3 Lua / command notes learned from the training plugins

Kaynak / source: `claude için eğitim pluginleri.zip` (2 ve 3 numaralı zip'ler birebir aynı; ~780 dosya, 2026-10-06).
Yalnızca açık kaynak ya da okunabilir kaynak kodlu plugin'lerden **genel kalıplar** alındı; kod kopyalanmadı.

**Dokunulmayanlar / not touched:** DimmyTools (derlenmiş bytecode, lisans kurcalamayı yasaklıyor), MATools ailesi
(MArkers, BounceMAker, TimecodeExporter, SongMAnager… — bytecode `load("\x1b…")` + EULA), XML içine gömülü ticari
plugin'ler (Effect Engine Pro, Bump and Shot, RandomPOS…), şifreli dosyalar (pavyoniq, SedatLockSystem).
**Okunanlar / read:** hossimo GMA3Plugins (MIT), MAFixExecutors (MIT), attributeTimings (WTFPL), Kruckis BumpDesigner,
LXTater, Pro Plugins (TypeScriptToLua çıktısı, okunabilir; sadece API kalıpları), sedat'ın kendi macro'ları, Bounce Macros.

---

## 1. Timecode'u plugin'den içe almak (en büyük engelimiz) / importing the timecode from the plugin

Bizim plugin "Object not found" veriyordu. Örneklerdeki çalışan kalıplar iki farklı şey gösteriyor:

**a) Lua `:Import()` havuza değil, var olan hedef nesneye çağrılıyor.** Önce nesne `Store` ile oluşturuluyor,
sonra o nesnenin kendisine `obj:Import(klasör, "dosya.xml")` (Pro Plugins, plugin stub kurulumu):
```lua
Cmd('Store Timecode 101 /nc')
local tc = DataPool().Timecodes[101]
local ok = tc:Import(klasor, "parca_tc.xml")    -- klasör ve dosya adı AYRI, dosya adı .xml ile
```
Bizim kod `Import(havuz, yol, dosya)` (global fonksiyon, havuz üstünde, `.xml`'siz) deniyordu, büyük ihtimalle hata buydu.

**b) Komut satırı biçimi `/File` + `/Path` seçenekleriyle** (Pro Plugins image import'u):
```
Import Image "Images".5 /File "logo.png.xml" /Path "C:/…/images" /nc
```
Timecode için aynı kalıp (konsolda denenecek): `Import Timecode 101 /File "parca_tc.xml" /Path "<usb>/grandMA3/gma3_library/datapools/timecodes" /nc`

**c) Kütüphane içe alımı (dosya o türün varsayılan kütüphane klasöründeyse):**
```
ChangeDestination Preset          (ya da: cd Preset)
Import Library "Predefined_Phaser.xml" At Preset 21.1
ChangeDestination Root
```
Renk temaları: `Import ColorTheme Library 1 At ColorTheme /NoConfirmation`.

**USB yolu bulma / finding the USB path:**
```lua
for i, d in ipairs(Root().Temp.DriveCollect:Children()) do
  if d.DriveType == "Removeable" then  -- MA'nın yazımı: "Removeable"
    local kok = d.path                 -- sürücünün kök yolu
    local img = GetPathOverrideFor("lib_images", kok)  -- o sürücüdeki kütüphane alt klasörü
  end
end
```
Diğer: `GetPath(Enums.PathType.Temp | Library | UserPresets | UserGroups | UserSequences | CustomPluginLibrary …)`,
`GetPathSeparator()`, `HostOS()`. Hangi PathType'ların olduğunu konsolda görmek için:
`for k in pairs(Enums.PathType) do Printf(k) end` — timecode klasörünün adını böyle doğrulayacağız.
Komutla sürücü seçimi: `Select Drive <n>`; çıkarma: `Eject Drive <n>`.

## 2. Cmd() sonuç kontrolü / checking Cmd results
- `Cmd()` başarıda tam olarak `"OK"` döndürür; başka her şey hatadır. `"Not possible at the moment"` gelirse
  `coroutine.yield(0.1)` ile bekleyip tekrar denenir.
- **Bizim `tamam()` fonksiyonumuz `nil` ve `""` sonucunu da başarı sayıyor**, bu yüzden import başarısız olsa da
  "tamam" diyebilir. `== "OK"` olarak düzeltilmeli.
- `Cmd(fmt, ...)` printf gibi format alır: komutta `%` varsa argüman verin ya da `%%` yazın.
  `Cmd(komut, undo)` ile `CreateUndo("ad")` / `CloseUndo(undo)` tek geri-al adımı yapar.
- Seçenekler: `/nc` (onay sorma), `/nu` (undo'ya yazma), `/o` `/Overwrite`, `/m` `/Merge`.
- `CmdIndirect` / `CmdIndirectWait` = komutu ana iş parçacığında çalıştırır (sonuç dönmez).

## 3. Appearance ve renkler / appearances and colours
```
Store Appearance 101
Set Appearance 101 Property "Color" "1.0,0.0,0.0,1.0" "BackR" "255" "BackG" "0" "BackB" "0" "BackAlpha" "255" "Name" "KICK"
Set Appearance 101 Property Image ''
Assign Appearance 101 At Sequence 201          (makro, layout öğesi vb. için de aynı)
Set Sequence 201 Property Appearance "KICK"    (isimle de olur)
Set <adres> Property Appearance None           (kaldırmak)
```
- `Color` = görüntü/yazı rengi, 0–1 float "r,g,b,a". `BackR/BackG/BackB/BackAlpha` = arka plan, 0–255 tamsayı.
  Lua tarafındaki özellik adları: `BACKR BACKG BACKB BACKALPHA IMAGER IMAGEG IMAGEB IMAGEALPHA`, `ImageMode` ("Crop"/"Stretch").
- Toplu özellik yazma kalıbı: `Set <adres> Property 'Ad1' 'Değer1' 'Ad2' 'Değer2'`.
- XML'de: `<Appearance Name=".." Color="r,g,b,a" BackR=".." BackG=".." BackB=".." BackAlpha="255"/>`.
- Timecode track/grup rengi için örneklerde hazır bir şey yok; denenecek: `Assign Appearance 101 At Timecode 101.1`
  (grup) / `Timecode 101.1.2` (track).

## 4. Sequence / cue / zaman / cue timing
```
Store Sequence 201 Cue 1 Thru 4 Part 0.1
Label Sequence 201 "KICK" ; Label Sequence 201 Cue 1 "On"
Set Sequence 201 Cue 1 Thru 4 Property "TrigTime" "0.5"
Set Cue Property "preset2fade" 1.5      (öznitelik türüne göre fade; "preset%sdelay" de var)
Set Sequence 201 Property "WrapAround" 1
Set Sequence 201 Property "RateMaster" "SongBPM"   ("SpeedMaster", "PlaybackMaster" de aynı biçim)
Set Sequence 201 Property "offwhenoverridden" "true"
Set Sequence 201 Cue 5 Property "Command" "Go+ Macro 3"
Delete Sequence 201 Cue 1 Thru /nc
```
Lua: `DataPool().Sequences[201]`, `DataPool().Sequences:Find("ad")`, `seq:Children()` (cue'lar),
`obj:Get("prop")`, `obj:Set("prop", değer)`, `obj.name`, `obj.no`, `obj:Count()`, `obj:Addr()` / `obj:ToAddr()`.
Havuz sıraları: DataPool çocukları Groups=5, Sequences=6, Plugins=7, Macros=8, MAtricks=10, Pages=12, Layouts=13,
Timecodes=14. MediaPools: Images=3, Videos=5, Sounds=6 (`Root().ShowData.MediaPools.Sounds`) — bizim XML'deki
`14.2.6.1` (Sounds) adresiyle uyumlu. `Root().TimecodeSlots` ayrı bir havuz.

## 5. Bump / bounce / efekt cue'su kurmak / building bump & bounce cues (recipe ile)
Bounce Macros'taki kalıp (4 cue'luk dalga):
```
Store Sequence 301 Cue 1 Thru 4 Part 0.1
Label Cue 1 "On In" ; Label Cue 2 "Off In" ; Label Cue 3 "On Out" ; Label Cue 4 "Off Out"
Assign Preset 1.2 At Cue 1 + 3 Part 0.1     (yüksek preset)
Assign Preset 1.1 At Cue 2 + 4 Part 0.1     (düşük preset)
Assign Group "Front" At Cue 1 Thru 4 Part 0.1
Set Cue 1 Part 0.1 Property "DelayFromX" 0 ; Set Cue 1 Part 0.1 Property "DelayToX" 0.5
Set Cue 3 Part 0.1 Property "DelayFromX" 0.5 ; Set Cue 3 Part 0.1 Property "DelayToX" 0
Set Cue 1 Thru 4 Property "TrigTime" "0.5"
Set Sequence 301 Property "WrapAround" 1 ; Set Sequence 301 Property "RateMaster" "SongBPM"
```
Pro Plugins da aynısını yapıyor: `Store <seq> Cue n Part 0.k` → `Assign <grup|preset|MAtricks> At <seq> Cue n Part 0.k`.
MAtricks Lua'dan: `DataPool().MAtricks[i]:Set("XWings", 2)`; özellikler XWings, XGroups, XBlocks, DelayFromX/ToX, FadeFromX/ToX.
Kullanıcı değişkeniyle makro: `SetUserVariable "BounceSequ" ""` (boş = sor), sonra `$BounceSequ`.
BPM: `LearnSpeed Page 1.229`, `Master 3."n" At BPM 128` (DimmyTools notlarından).

## 6. Timecode oynatma (sedat'ın kendi makroları) / timecode playback
```
Off Timecode 1 Thru ; <<< Timecode 1 Thru      (hepsini durdur, başa sar)
Go+ Timecode 5 ; Select Timecode 5
SetGlobalVar currentsong "5" ; Page $currentsong
```

## 7. Diyalog / UI
- `MessageBox{title, message, icon, backColor, commands={{value=1,name="Tamam"},{value=0,name="İptal"}},
  inputs={{name="BPM", value="128", whiteFilter="0123456789."}}, states={{name="Wings", state=false}},
  selectors={{name="Tür", selectedValue=1, values={Bump=1, Chase=2}, type=0}}}` → `r.success`, `r.result`,
  `r.inputs["BPM"]`, `r.states["Wings"]`, `r.selectors["Tür"]`. Bu, efekt seçme diyaloğu için yeterli.
- `PopupInput{title, caller=displayHandle, items={...}, add_args={FilterSupport="Yes"}}` = listeden seçim.
- `Confirm("başlık", "metin")` → true/false. `TextInput("başlık", "varsayılan")`.
- Özel pencere: `GetFocusDisplay()`, `display.ScreenOverlay:Append("BaseInput")`, `:Append("Button")`,
  `btn.PluginComponent = myHandle; btn.Clicked = "Fonksiyon"` (signalTable üzerinden).
- Plugin girişi: `local pluginName, componentName, signalTable, myHandle = select(1, ...), …` ve
  `return Main, Cleanup, Execute`.
- Çıktı: `Printf`, `Echo`, `ErrEcho`; bekleme `coroutine.yield(saniye)`; değişken `GetVar/SetVar(GlobalVars(), …)`.

## 8. XML dosya ayrıntıları / XML details
- MA3'ün kendi dışa aktarımlarında her gömülü dosya `<FileContent Size="<blok sayısı>">` + `<Block Base64="…"/>`;
  her blok 1026 ham bayt (1368 Base64 karakter), sıkıştırma yok. **Bizim `_ses_track` çıktımız bu biçimle aynı**,
  yani ses sorunu blok biçiminden değil; büyük ihtimalle import yolundan ya da Sound nesnesi özelliklerinden.
- Plugin XML: `<UserPlugin Name Version Author Path><ComponentLua FileName="main.lua"/></UserPlugin>`; görünüm
  `Appearance="…"` + `DependencyExport` içinde Appearance/UserImage ile gömülebilir.

## Bu ne açıyor / what this unblocks
1. Plugin'den timecode alma: `Store Timecode N` + `DataPool().Timecodes[N]:Import(klasör, "x.xml")`, olmazsa
   `Import Timecode N /File … /Path …`; başarı kontrolü `== "OK"`.
2. USB'yi kullanıcıya sormadan bulmak (`DriveCollect`, `DriveType == "Removeable"`).
3. Sequence renkleri: `Store Appearance` + `Set … Property "Color"/"BackR…"` + `Assign Appearance … At Sequence`.
4. Bump/chase/bounce cue'larını recipe olarak kurmak (Part 0.1, Assign Preset/Group, DelayFromX/ToX, RateMaster).
5. Efekt seçme diyaloğu: MessageBox `inputs` + `states` + `selectors`.

Hâlâ konsolda denenmesi gerekenler: timecode track/grup rengi komutu, Sounds havuzuna komutla mp3 alma
(`Import Sound …` biçimi örneklerde yok), PathType listesinde timecode klasörünün adı.

---

## 9. Live FX (Pro Plugins) nasıl çalışıyor / how Live FX works

Okunabilir TypeScriptToLua çıktısı (77 bin satır, ~670 modül). Kod kopyalanmadı; aşağıdakiler mimari ve MA3 kullanım mantığı.

**Temel fikir: "grup × efekt" ızgarası.** Kullanıcı birkaç grup (Front, Back, Mover…) ve birkaç efekt seçiyor.
Plugin bunlardan konsolda gerçek nesneler üretiyor; çalışırken de bu nesneleri açıp kapatıyor, değerlerini değiştiriyor.
Yani efekt hesaplamıyor, MA3'ün kendi phaser motorunu kullanıyor.

**Üretim sırası (bir "instance" oluşturulunca ya da ayarı değişince, ilerleme çubuğuyla adım adım):**
1. *Value preset'leri:* ilk grup seçilip dimmer (ya da ilgili öznitelik) 0…100 aralığında değerlere getirilip
   `Store … /Overwrite` ile Universal preset olarak kaydediliyor (`SelectFixtures <grup> At Attribute dimmer Natural <değer>`).
2. *Step preset'leri:* "Step 1" = en yüksek değer, "Step 2" = en düşük değer. Boş preset kaydedilip
   `Edit <preset>` → `Integrate <değer preset>` → `Update` ile dolduruluyor.
3. *Phaser preset'leri (her efekt için bir tane):* tüm gruplar seçiliyor, `Integrate <step1>`, `Step 2`,
   `Integrate <step2>`, `Width Percent 50`, `Step 1`, `Width Percent 50` ve sonra preset'e Store (Overwrite).
   Böylece iki adımlı bir phaser (aç/kapa dalgası) oluşuyor. Position efektlerinde hazır bir "circle" preset kopyalanıyor.
4. *Hücre sequence'ları (her grup × efekt için bir sequence):* Cue 1'in ana Part'ında Recipe 1:
   Selection = grup, Values = o efektin phaser preset'i. Part `sync = Yes`, CueInFade 1 sn, Off cue fade 1 sn.
   Sequence ayarları: priority LTP, rateScale/speedScale One, tracking false, offWhenOverridden false,
   inputFilter None, masterGoMode None, cueCommand "Force Yes".
   **Cue 1 ve Off cue'nun Command alanına plugin'i geri çağıran bir komut** yazılıyor:
   `Plugin "<ad>".<bileşen no> "<kodlanmış parametreler>"`. Böylece executor'dan basılsa bile plugin durumu öğreniyor.
5. *Boyut fader'ları:* ayrı sequence'lar; hücre sequence'ına `FaderTemp` değeri veriliyor.
6. *Layout'lar:* butonlu bir ızgara (layout view). Her buton aynı `Plugin "…" "…"` komutunu çağırıyor.
   Butonların görünümü Appearance'larla (seçili/seçili değil/adım rengi) değiştiriliyor.

**Çalışma anı (runtime):**
- Bir hücreye basılınca: o grubun diğer efekt sequence'ları `Off`, seçilen `Go` + `FaderMaster 100`.
  (Diğer mod "PerGroup": grup başına tek sequence; sadece Recipe'nin Values'ı başka phaser preset'e çevriliyor.)
- Parametre değiştirmek (hız, genişlik, geçiş, faz…): programmer'da `Edit <phaser preset>`, sonra
  `Step 1 Thru N At width Percent 30`, `Step 2 At trans Percent 100`, `At speed <bpm*…>`, `At measure …`, sonra `Update`.
  Öncesinde kullanıcı profilinde `EncoderLinkPhaser = AtFilter` ve `Filter 1` ayarlanıyor, sonra eski filtreye dönülüyor.
  Adım öznitelikleri: width/trans = Percent, accel/decel/relative = Natural.
- Faz/wings/gruplar/bloklar MAtricks özellikleriyle değişiyor (XWings, XGroups, XBlocks, PhaseFromX/ToX…).
- Hız: sequence'ın `SpeedMaster` / `RateMaster` özelliği bir BPM master'a bağlanıyor.
- Durum (hangi efekt aktif, ayarlar) plugin'in kendi kullanıcı verisinde saklanıyor; konsol açılınca startup'ta
  yeniden kuruluyor, hook'larla (HookObjectChange) sequence değişiklikleri izleniyor.
- Her şey "asset" olarak takip ediliyor: plugin hangi havuz numarasını hangi amaçla kullandığını kaydediyor,
  yeniden üretimde aynı numaraları kullanıyor, silineni rapor ediyor (çakışma olmasın diye).

## 10. Bizim plugin'e uyarlama / adapting this to MuzikIsik

Aynı mantık bizim amacımıza çok iyi oturuyor:
- **Gruplar** = sedat'ın fixture grupları. **Efektler** = müzik olaylarına uygun hazır kalıplar
  (kick → bump/flash, snare/clap → kısa strobe ya da blinder, bas → yavaş dimmer dalgası, lead/vokal → renk chase,
  drop → tüm gruplar full + hızlı chase, sakin bölüm → yavaş fade).
- Plugin her grup × efekt için bir hücre sequence'ı kurar (Recipe: grup + phaser preset). Phaser'ı Live FX'teki
  gibi 2 step preset'ten üretiriz; hızı şarkının BPM'ine bağlı bir speed master'a bağlarız (`Master 3.x At BPM <bpm>`).
- **Timecode bu hücre sequence'larını tetikler:** analizden çıkan olaylar (kick zamanları, bölüm başlangıçları)
  timecode track'lerinde `Go`/`Off` olarak bu sequence'lara gider. Şu an boş cue'lu sequence'lar üretiyoruz; bunun yerine
  içi dolu efekt sequence'ları olur, sedat'ın look kaydetmesi gerekmez.
- **Diyalog:** MessageBox ile "şu bölümde ritim bulundu, hangi efekt?" diye sorup seçimi hücreye bağlarız.
  İleride Live FX gibi bir layout ızgarası da yapılabilir.
- Kullanılacak havuz numaralarını tek yerde tutup (asset kaydı) yeniden çalıştırınca aynı numaraların üzerine yazarız.

---

## 10. İkinci plugin paketi (12 zip) / second plugin batch

| Plugin | Durum | Ne öğrenildi |
| --- | --- | --- |
| MArkers 2.6, MArkersPRO 1.8, TimecodeExporter 1.5, SongMAnager 1.2, FlyoutMAker 1.4, BumpMAker (3 sürüm) | MATools: derlenmiş bytecode + EULA, **açılmadı** | Yalnız herkese açık tanıtımdan: Reaper marker/region rengi timecode'a taşınıyor, Flash/Temp sonu Off olayı. |
| Effect Engine Pro 2.5, Bump and Shot 2.5, RandomPOS v2 | XML içine gömülü ticari kod, **açılmadı** | — |
| Pro Plugins MIDI Encoders 1.3.5 | Okunabilir (TypeScriptToLua) | Appearance renk özellikleri `BACKR/BACKG/BACKB/BACKALPHA` (0–255) ve `IMAGER/G/B/ALPHA`; bir nesneye görünüm `Assign Appearance` ile bağlanıyor, kaldırmak `Set <adres> Property Appearance None`. Havuz yolu `ShowData().Appearances`. |
| GRID MOVER 2.4.2.11 | Düz Lua (Base64 içinde) | Seçim ızgarasında fixture taşıma; cue/phaser/timecode ile ilgisi yok. |
| gma3-subfixture-layout | Açık kaynak (GitHub) | Layout view çoğaltma; konumuz dışı. |

**Programa eklenen (renkler):** her şerit için Appearance 900+i (`Store Appearance N "ad" /o /nc` →
`Set Appearance N Property "BackR" r "BackG" g "BackB" b "BackAlpha" 255` → `Assign Appearance N At Sequence S`).
ANA sequence'ın cue'ları bölüm rengiyle (Appearance 951+, PDF'teki bölüm renkleri, `Assign Appearance N At Sequence S Cue C`).
Timecode içe alındıktan sonra plugin, timecode ağacında (grup → track) adı şeritle aynı olan her track'e
`Assign Appearance N At <track:ToAddr()>` dener, olmazsa `track:Set("Appearance", ShowData().Appearances[N])`.
Track sırası ve adları PDF'teki şerit çizelgesiyle birebir aynı. **Konsolda doğrulanacak:** track'e atamanın kabul edilip
edilmediği (edilmezse MA3 rengi yine hedef sequence'ın görünümünden gösterir).

## İki bilgisayar (1 Aralık 2026, sedat'ın düzeni)
MA3 onPC Alienware'de (2.0.0.11), exe ve Depence Legion'da (2.0.0.1), aralarında direkt Cat6. Çalışan ayar:
- Exe: Konsol IP 2.0.0.11, port 8000, Geri bilgi OSC satırı = MA3'te 8001'e gönderen satırın numarası (sedat'ta 1), dinleme portu 8001.
- MA3 In & Out > OSC: 8001 satırı Send açık, Destination 2.0.0.1; 8000 satırı (prefix gma3) Receive + Receive Command açık.
- Direkt kablo Windows'ta "Tanımlanmayan ağ" = Ortak profil, gelen UDP kesilir. Legion'da yönetici PowerShell:
  New-NetFirewallRule -DisplayName "MuzikAnaliz OSC 8001" -Direction Inbound -Protocol UDP -LocalPort 8001 -Action Allow -Profile Any
- Aynı bilgisayarda cevap %TEMP% dosyasından okunduğu için satır numarası hatası fark edilmiyordu; ayrı bilgisayarda SendOSC şart (2.5.1.1'de çalıştı).
