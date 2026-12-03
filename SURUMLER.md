# MuzikAnaliz sürüm notları

Her sürümde neyin eklendiğini, neyin çıktığını ve neyin bozulduğunu burada tutuyoruz.

| Sürüm | Commit | Release |
|---|---|---|
| v3 (stabil) | `154a77f` | [surum-20261121-1957-154a77f](https://github.com/capknsedat/Muzik-analiz/releases/tag/surum-20261121-1957-154a77f) |
| v4 | `5137645` | [v4-gpu-20261123-2308-5137645](https://github.com/capknsedat/Muzik-analiz/releases/tag/v4-gpu-20261123-2308-5137645) |
| v5 | `e74ac77` | [v5-gpu-20261124-2150-e74ac77](https://github.com/capknsedat/Muzik-analiz/releases/tag/v5-gpu-20261124-2150-e74ac77) |
| v5.1 | `3e8fcea` | derlenmedi (GitHub Actions faturalama limiti) |
| v6 | `b7b17f5` | v6-gpu-20261128-1730-b7b17f5 (stabil değil) |
| v6.1 | `f1c0af3` | v6.1-gpu-20261128-2022-f1c0af3 (takılıyor) |
| v6.2 | `c383975` | v6.2-gpu-20261128-2318-c383975 (v3 çalma motoru) |
| v6.3 | `6ca6dae` | GPU derlemesi: yeni menü, aileler, Update |
| v6.4 | `2c4deaa` | v6.4-gpu-20261129-0050-2c4deaa |
| v6.5 | `2c4deaa`+ | GPU derlemesi: setlist Auto play, cue başına mod, kat sırası, analiz çökmesi düzeltmesi |
| v6.6 | `d7d097a` | [v6.6-gpu-20261129-2219-d7d097a](https://github.com/capknsedat/Muzik-analiz/releases/tag/v6.6-gpu-20261129-2219-d7d097a): MA3 müzik içe alma, MA3'ten TC al, yeniden analiz, kılavuz (G), dimmer 60 BPM, comet faz başı/sonu |
| v7.0 | `a41c2de` | [v7.0-gpu-20261201-1819-a41c2de](https://github.com/capknsedat/Muzik-analiz/releases/tag/v7.0-gpu-20261201-1819-a41c2de) |
| v7.0 iki | `274e3c2` | [v7.0-gpu-20261202-0356-274e3c2](https://github.com/capknsedat/Muzik-analiz/releases/tag/v7.0-gpu-20261202-0356-274e3c2): MIDI Map, cihaz tanıma + Store Default, Magic color, dolup boşalma strobe, kare grup/wings/Y faz, galeri varyasyonları |

## İstek ve hata takibi (sedat'ın bildirdikleri, sürüm sürüm)

Her bildirilen hata ve istek burada: hangi sürümde görüldü, hangi sürümde çözüldü. Yeni sürüm derlenmeden önce bu liste gözden geçirilir.

| Bildirilen | Görüldüğü sürüm | Durum |
|---|---|---|
| Setlist geçişi 4-5 sn, takılma | v6.1 | ✓ v6.2 (v3 motoru, 1 ms – 0.3 sn) |
| Analiz listesinde sürükle bırak sıralama çalışmıyor | v6.4 | ✓ v6.5 (sedat onayladı: dokunma) |
| Efektlerde dimmerlar MA3'e sabit 60 BPM gitsin (isteyen masada değiştirir) | v6.5 | v6.6: elle dimmer, piksel ve hazır paketlerin Dim efektleri (mix'lerin dimmer parçası dahil) 60 BPM'den hız alır (paketteki ölçü oranı korunur: m=1 → 1 Hz). Renk / pozisyon / beam şarkının BPM'iyle. Speed master seçiliyse masterdan. Önizleme de 60 BPM |
| Efekt: tiki kapalı katman gönderilmiyor, tik zorunlu olmasın | v6.5 | v6.6: tiki kapalı katmanda bir ayar değişince katman kendiliğinden açılır ve gider; tik yalnız elle kapatmak için. Ek: boş bölüme ilk "+ Phaser" eklenince katman kutusu görünmüyordu, düzeldi |
| Efekt önizlemesi gerçekten hızlı | v6.5 | v6.6: dimmer / comet / hazır Dim efektleri önizlemede de 60 BPM (konsola giden hızla aynı) |
| Comet'e faz başı / sonu (0 thru 360 gibi) | v6.5 | v6.6: comet'te "Faz başı°" ve "Faz sonu°" (Phase baş Thru son; 720 = iki tur, 360 thru 0 = ters). Boşsa eskisi gibi 360 x Kaç tane |
| Sağ üstteki (saatin yanı) Ekrana bas gereksiz, sağ alttaki Video penceresinde zaten var | v6.6 | v6.7: üst çubuktan kaldırıldı (derlenmedi) |
| v6.6 testi (sedat): eski proje açılıyor, Auto play yenilemeden yeşil, analiz listesi ve katlar sürükle bırak, ok imleci, mp4 çalarken mp3 analizi kasmıyor, video oynatma | v6.6 | ✓ |
| MA3'e gidenlerden şerit silince Update yeşil yanmıyor, "değişiklik yok" diyor | v6.6 | v6.7: silinen (ya da tiki kapatılan) şerit Update'te sayılır, penceresinde "silindi: track timecode'dan kalkar" yazar, gönderince konsoldaki track'i timecode'dan silinir (sequence pool'da kalır). Playwright + sahte konsolla denendi (derlenmedi) |
| Setlistte çalan parçanın sarı dolan çubuğu sürüklenemiyor, yalnız tıklanıyor | v6.6 | v6.7: tutup sürüklenir, sürüklerken çubuk ve süre elle gösterilir, bırakınca o yere atlar (1366×680 denendi, derlenmedi) |
| Chase: gelen MIDI timecode (rtpMIDI) sekiyor, çalan şarkı ve giden TC takılıyor | v6.6 | v6.7: MTC her çeyrek karede (sn de 120 kez) okunur, gelen saat ağ sarsıntısına karşı yumuşatılır (PLL), şarkı ve giden TC bu düz saate kilitlenir. Benzetimde 25 ms sarsıntı 4 ms ye indi (derlenmedi) |
| Üst çubukta dışarıdan gelen (chase) timecode görünmüyor | v6.6 | v6.7: yeşil saatin sağında kırmızı gelen saat (kaynak + fps ile, ör. "MTC 30"); yalnız chase açıkken sinyal gelirken görünür, 24 saat üstü (25:00:00:00) de yazılır. Art-Net ile 1366×680 denendi (derlenmedi) |
| Setlistte In TC / Out TC yazarken iki nokta konmuyor, "0000000" gibi oluyor | v6.6 | v6.7: yalnız rakam yazılır, iki noktayı kendisi koyar (23 → 23:00:00:00, 230105 → 23:01:05:00); kutuya tıklayınca hepsi seçilir, yeni saat doğrudan yazılır. Playwright ile denendi (derlenmedi) |
| Galeride efektler karma karışık; soft / mid / hard gibi keskinliğe göre ayrılsın. Phaser basepack (XML) eklensin | v6.6 | v6.7: Dimmer, Renk ve Beam'de Hepsi / Soft / Mid / Hard sekmeleri (adım geçişlerine göre); Basepack sekmesinde 22 efekt: Sin, Ramp, PWM (1/2, 1/3, 1/4), Color 1/2-1/4, Rainbow, Circle, Pan, Tilt (büyük, orta, küçük). RND (shuffle) alınmadı. 1366×680 denendi |
| v6.7 açınca sağ üstte Ekrana bas hâlâ var | v6.7 | Sebep: arkada v6.6 açıktı, ikinci kopya kendini kapatıp eskisinin sayfasını gösteriyordu. Sonraki derlemede: açık olan başka sürümse "önce açık olanı kapatın" uyarısı çıkar, eskisinin sayfası açılmaz (denendi) |
| MA3'ten alınan sequence'te cue'lar arasına vuruş eklenince Update timecode'a event ekliyor ama sequence'e cue eklemiyor | v6.7 | Sebep: MA3'ten gelen şeride eklenen vuruş var olan cue'ya (cue 1) gidiyordu. Düzeltme: yeni vuruş iki cue arasında yeni cue olur (1 ile 2 arası 1.5, sonra 1.6), Update konsolda sequence'e o cue'yu ekler; Go+ şeritlerde de sonraki Go+ 2'ye devam eder. Playwright + spec ile denendi (derlenmedi) |
| MA3'ten alınan sequence'te var olan vuruşu Go+'tan Temp'e çevirince Update yeni cue açıyor (bölüm renginde), eski cue kullanılmıyor | v6.7 | Düzeltme: MA3'ten gelen şeritte mod değişince olay kendi cue'sunda kalır (cue 5 ise Temp cue 5), yeni cue açılmaz. Go+ şeritte sonraki Go+'lar açık Goto olur ki Temp bitip geri dönünce sıra kaymasın (5'ten sonra yine 6). Playwright + spec ile denendi (derlenmedi) |
| Exe'nin MA3'ten gelen sequence'e açtığı cue'lar (28, 29), exe'de silinince konsolda kalıyor | v6.7 | Düzeltme: exe açtığı cue'ları kaydeder; exe'de artık yoksa Update konsoldan da siler. MA3'ten gelen kendi cue'larına dokunulmaz. v6.7'de açılmış olanlar kayıtta olmadığı için elle silinir (denendi, derlenmedi) |
| MA3'ten gelen Go+ şeridinde (konsolda 27 cue, TC'de 2 olay) vuruş kopyalanıp çoğaltılınca exe 1, 2, 1, 2 diye gösteriyor | v6.7 | Düzeltme: MA3'ten gelen Go+ şeritte numaralar başa sarmaz (1, 2, 3 … konsoldaki sıra). Sona eklenen vuruş düz Go+ kalır, sıradaki konsol cue'suna geçer; yalnız iki vuruş arasına eklenen ara cue olur (1.5). Exe yalnız ara numaralı cue'ları silebilir, konsoldaki ADIM 3 gibi cue'lara dokunmaz (denendi, derlenmedi) |
| MA3'ten gelen Go+ şeridinde ilk vuruş 10 kez kopyalanınca Update sonrası konsolda bütün cue'lar kaydı, müzikte başka yerlerde vurmaya başladı | v6.7 | Düzeltme: MA3'ten gelen şeride kopyalanan (Ctrl sürükle, Ctrl+C/V) her vuruş araya düşüyorsa kendi ara cue'su olur: 1.1, 1.2, 1.3 … Konsolda kaynak cue'nun kopyası olarak açılır (Copy … Cue 1 At … Cue 1.1), görünüşü de onunki. Sonraki cue'lar (ADIM 2 …) yerinde kalır. Sona düşen kopya düz Go+. Tek eklemede de 1.1 (eskiden 1.5). Playwright + spec ile denendi (derlenmedi) |
| Comet'te Color shift'teki gibi renk çubuğu yok, boyu kısaltılıp uzatılamıyor; 3 renk arası geçiş şekli (snap / sine) seçilemiyor. Color shift çubuğundaki sarı çizgiler efekt gibi görünüyor | v6.7 | Comet'e çubuk: kıvılcım, ana, kuyruk, karanlık; birleşme yerlerini sürükleyince Genişlik % kutuları da değişir. Her renge Geçiş şekli: Snap (Transition 0), Lineer, Sine (Accel/Decel -100); çubukta ve önizlemede görünür. İki çubukta da tutamaç ince siyah çizgi, efekte gitmez (1366×680 denendi, derlenmedi) |
| Color shift kuyruğunun ucundaki renk (kırmızı) sönük, neredeyse görünmüyor | v6.6 | v6.7: kuyruk boyunca parlaklık %95'ten ~%60'a iner (eskiden ucu %2'ye düşüyordu); titreme aynı. Önizleme ve MA3 komutu aynı hesap (1366×680 denendi, derlenmedi) |
| Color shift: her rengin (baş, gövde, kuyruk başı, kuyruk ucu) kendi titremesi ve geçişi olsun; çubukta renklerin arasına kalın siyah tutma çizgisi | v6.7 | v6.7: 4 renk kartı, her birinde Titreme % (0 düz, 100 strob gibi) ve Geçiş (Snap / Lineer / Sine). Çubukta siyah çizgiler yalnız renk sınırlarında (beyaz|yeşil, yeşil|sarı, sarı|kırmızı, kuyruk sonu), sürüklenir, efekte gitmez; titreyen renkte ⚡ etiketi. Titreyen renk en az 3 adım olur (tek adım titreyemez). Eski tek Titreme kutusu kalktı, eski kayıtlar aynı görünür. Taslak onaylı, 1366×680 denendi (derlenmedi) |
| Comet hazırlarına geçince kıvılcım / ana / kuyruk eski değerlerle devam ediyor; isimler firework eklentisindeki gibi İngilizce | v6.7 | v6.7: hazır seçince bütün ayarlar, geçiş şekilleri ve renkler paket gibi gelir. Hazır ve palet adları Türkçe (Klasik kıvılcım, Uzun kuyruk, Ateş fırtınası…); eski adlı kayıtlar açılınca Türkçesine çevrilir. Playwright ile denendi (derlenmedi) |
| Efektte "Programmer'ı temizle" deyince exe'deki önizleme de temizlenmeli | v6.7 | v6.7: temizle deyince önizleme kararır, "Programmer temizlendi" yazar; gönderince ya da bir şey değiştirince yeniden oynar. Playwright ile denendi (derlenmedi) |
| Presetler de MA3'ten çekilsin (Dimmer, Position, Gobo, Color, Beam), soldaki grupların yanında dursun; preseti tutup efektte rengin üstüne (ör. kuyruk başı) bırakınca efekt o presetle çalışsın | v6.7 | v6.7: MA3'ten al 5 havuzu okur; solda PRESETLER sekmeleri; preset renk kartına ya da renk kutusuna sürüklenince o renk preset olur. Preset renkte Lineer / Sine geçişte ara rengi konsol karıştırır (rengin ilk adımında Transition). Position / Gobo / Beam presetlerini katmana taban yapmak masada denenmeden eklenmedi. Taslak onaylı, Playwright ile denendi (derlenmedi) |
| Efekt ekranında çerçevelerde bazı ayarlar (MAtricks vb.) görünmüyor | v6.7 | v6.7: galeri altta tek satıra iner ("▸ Galeriyi aç" ile açılır, seçim hatırlanır), ayar çerçevesi aşağı uzar; Bölüm tek satır. Taslak onaylı, 1366×680 denendi (derlenmedi) |
| Pozisyon efektlerinde pan / tilt mirror olsun (MA3 phaser / MAtricks gibi) | v6.7 | v6.7: pozisyon katmanında Mirror kutusu: Pan ters, Tilt ters, ayna ekseni (sol / sağ, ön / arka, tek / çift). Exe grubu fikstürlerin grid yerinden iki yarıya ayırır, her yarıyı ortadan dışa sıralı seçer (Fixture a + b …), ters yarıya Pan / Tilt eksi yazılır; faz iki yanda simetrik. Önizlemede de ayna. MA3'ten al ile fikstür bilgisi yoksa normal gider. Taslak onaylı, 1366×680 + komut testi (derlenmedi, masada denenmedi) |
| Kuyruk ucu sönük mü sönmez mi seçilebilsin (kuyruk ucunun dimmeri gibi) | v6.7 | v6.8: Kuyruk ucu kartında "Uç parlaklığı %" (0 sönük … 95 sönmez, 60 eskisi gibi); önizleme ve MA3 aynı. 1366×680 denendi (derlenmedi) |
| Sürüm adı | — | Bu derleme v6.8 (karışmasın diye; v6.7 sonrası bütün düzeltmeler bunda) |
| MA3 gidenlerde tıkla + C ile cue koyma (Reaper marker gibi) | v6.8 | C basılıyken boş yere tık = oraya cue; ya da önce tık, sonra C'ye kısa bas = oraya cue (yer yoksa çalma çizgisine). C basılı sürükleme kopyası eskisi gibi. 1366×680 denendi |
| MA3'e gönder penceresinde şerit başına ayar + Cue eşleştir (MArkers gibi) | v6.8 | Her şerit: Sequence no, Ofset (kare) + Global ofset, Başlangıç cue (Go+ ilk vuruş Goto), Tuş (Go+/Temp/Flash/Swap/Toggle), Off gecikme. Cue eşleştir: konsoldaki cue'ları okur, ada göre / sırayla eşleştirir, yeşil/kırmızı/mavi durum; Uygula ile numara + konsol adı alınır. 1366×680 denendi; konsoldan okuma masada denenmedi |
| Cue adında kısa yazım (MArkers gibi) | v6.8 | Olay / cue adında: (100) cue no, [Temp] tuş, <5> fade sn, <4B> vuruş, <4/2> giriş/çıkış, <TimeToNext>, {komut} cue komutu. Ad temizlenip gider; fade'ler artık canlı gönderimde de kuruluyor. v6.9: MA3'e gönder penceresinde aç/kapa kutuları (şarkıya kaydedilir) |
| Efekt sayısı artsın | v6.8 | Comet hazırları 11 → 23 (her biri kendi paletiyle), Color shift şablonları 14 → 22, Kombine şablonlar 6 → 14. Hepsi önizleme + MA3 komutu hatasız üretiyor (60 deneme) |
| Auto position (gruplar üstte, 14 aile × ayarlar, hepsi aynalı) | v6.8 | v6.9: Efekt ekranında "📐 Auto position": grup çipleri, 7 referans preset (sürükle), 14 aile, Genişlik/Tilt/Odak/Kademe/Yön, Varyasyon A/B/C, aynalı önizleme; Programmer'a / preset yaz (2.N'den ilk boş, üstüne yazmaz) / 42'lik paket. 1366×680 denendi; masada denenmedi (göreli At + / At - komutları) |
| Layoutları masadan çekip önizlemede gösterme | v6.8 | v6.9: MA3'ten al layoutları da çeker (ayrı Lua satırı); önizlemede Grid / Layout seçimi, gruptakiler renkli, diğerleri sönük. 1366×680 denendi; masadan okuma denenmedi |
| Tek sequence'te Goto + Temp/Flash karışınca görünsün | v6.9 | MA3'e giden şeritte Flash parlak kutu, Temp dolu kutu, sonunda Off; karışık şeritte "⚠ karışık" düğmesi: açıklama + "Temp/Flash'ları ayrı şeride al" (yeni şerit = ayrı sequence, cue'lar 1'den) ya da "Bu şeritte kalsın". 1366×680 denendi |
| Sürüm adı | — | v6.9: tıkla+C, MA3'e gönder şerit ayarları, Cue eşleştir, kısa yazım (+kutular), yeni efektler, karışık şerit, auto position, layout önizleme |
| Sürüm adı | — | v7.0: Auto position Random, MA3'e gönder ilk komut ClearAll, comet boyu sabit (4. karanlık adım), Color shift boy / titreme / renk başına yön okları, yeni katman grup 1'i seçmez, galeri büyür ve sertlik + step sıralı, Auto play TC düzeltmesi |
| v6.9 testi: setlistte Auto play'de parça değişince MA3'te timecode seçilmiyor | v6.9 | Düzeltildi (sonraki derleme): Auto play timecode no'yu şarkının bütün MA3 tarifinden okuyordu; v6.9'daki yeni cue adı / şerit ayarı kodu bir şarkıda hata verirse no okunamıyor, Select Timecode hiç gitmiyordu (hata da gizleniyordu). Artık yalnız timecode no okunuyor (MA3'e gönderirken kullanılanla aynı), okunamazsa Çalan panelinde hata yazar. Testte Off Timecode 2 + Select Timecode 11 gitti |
| MA3'e gönder: İlk sequence no değişince şerit tablosu eski numarada kalıyor (1–8 görünüyor, 1301 yazıldı) | v6.9 | Düzeltildi (sonraki derleme): eskiden Gönder'de o eski numaralar elle yazılmış sayılıp o sequence'lara gidiyordu. Artık elle yazılmamış satırlar İlk sequence no'yu izler; kutu boşaltılırsa otomatiğe döner. 1366×680 denendi (1,2,3 → 1301,1302,1303) |
| MA3: Illegal property: Set Sequence 1 Cue 2 Property "CueInFade" 4.17 (her fade'li cue için) | v6.9 | Düzeltildi (sonraki derleme): fade artık anahtar kelimeyle gidiyor: Sequence N Cue C CueInFade 4.17 / CueOutFade (MA3 kılavuzundaki yazım). sedat masada denedi: CueInFade hatasız; CueOutFade 0/3 oldu (doğru); Set ... Property "Command" çalışıyor. Numara kayması yok (sedat elle değiştirmişti). ✓ v7.0 masada geçti: rampa 4.17, verse 1, breakdown 3, vuruş 0, bölüm renkleri doğru |
| Çalan çubuğunda sağ-sol ok imleci yerine normal fare imleci | v6.9 | Yapıldı (sonraki derleme): sürükleme aynı, imleç normal ok |
| Cue eşleştir: hepsi "adı tutmuyor" (0/26) | v6.9 | Düzeltildi (sonraki derleme): masadan okuma çalışıyordu; konsola ad Türkçe harfsiz/parantezsiz gidiyor, aynı adlılara cue no ekleniyor ("rampa 3"). Karşılaştırma artık bunları aynı sayıyor; Ada göre eşleştir aynı adlılarda cue no'ya bakıyor; Uygula Türkçe adı bozmuyor. 1366×680 denendi: 26/26 tutuyor |
| MA3'e gönder'de gönderilmiş şeritler de "yeni sequence" yazıyordu | v6.9 | Düzeltildi (sonraki derleme): yazı yalnızdı, gönderim zaten aynı sequence'in üstüne yazıyordu. Artık gönderim kaydına bakıp "gönderildi · güncellenir" ya da "yeni sequence" yazıyor. 1366×680 denendi |
| Yeni şerit ekleyip Update deyince bölümler (marker'lar) da yeniden gidiyor | v6.9 | Düzeltildi (sonraki derleme): marker'lar her gönderimde tazeleniyordu. Artık Update / Live'da yalnız bölümler değiştiyse gider; MA3'e gönder (hepsi) yine gönderir |
| Efekt adı Konsol olsun (masaya canlı bağlı) | v6.9 | Yapıldı (sonraki derleme): sekme "✦ Konsol", pencere başlığı "Konsol · masaya canlı bağlı" |
| Konsol önizlemesi daha büyük olsun | v6.9 | Yapıldı (sonraki derleme): "⤢ Büyüt" (ya da çift tık) önizlemeyi bütün pencereye açar, fikstürler büyük çizilir; Küçült ile geri. Layout masadan doğru geldi (Layout 5 Grid 5×2). 1366×680 denendi |
| Auto position masada yanlış yöne gidiyor (Çapraz X dışa açıldı, önizleme farklı) | v6.9 | Düzeltildi (sonraki derleme): Center boşken değerler mutlak gidiyordu, Mythos'ta Pan 0 seyirciye bakmadığı için şekil kaydı. Artık Center yoksa Downstage, o da yoksa Upstage baz alınır (göreli); hiç referans yoksa uyarı. Önizleme her ışını kendi fikstüründen çizer (eskiden hepsi ortadan). "Masada ters: Pan / Tilt" kutuları (asılı fikstür için). Masada denenecek |
| Auto position sahnenin arkasına / truss'un tepesine bakmasın | v6.9 | Yapıldı (sonraki derleme): Pan en çok ±80°, Tilt -25…+75° (seyirci tarafında kalır); Tilt kaydırıcısı -20…60, Odak -20…30. 14 aile × A/B/C denendi, hiçbiri sınırı aşmıyor |
| Auto position: Yön (Dışa/İçe) ve Kademe fark etmiyor, RandomPOSv2 daha iyi | v6.9 | Yapıldı (sonraki derleme, PNG onayı bekliyor): Yön yalnız Genişlik üzerinden çalışıyordu, Genişlik 0 iken etkisizdi. Yerine "İçe ↔ Dışa" kaydırıcısı (-45…45°) her ailede kendi başına çalışır. Kademe iki yönlü (-30…30, + kenarlar yukarı, − aşağı) ve tam güç (eskiden yarısıydı), artık her ailede. RandomPOSv2'den fikir (kod alınmadı): grid'deki her Y satırı (bar) kendi içinde aynalanır; "🎲 Rastgele (aynalı)" düğmesi. 1366×680 denendi |
| Auto position: aileler (V, Tünel, Çapraz X…) kalsın, yanında düz "Random" olsun, zar olmasın | v6.9 | Yapıldı (sonraki derleme, sedat PNG onayladı: surum67/apoz_random_1366.png): ailelerin başında "Random" kutusu, her ışığa rastgele pan / tilt, sağ-sol aynalı; tekrar tıklayınca yeni rastgele. 🎲 düğmesi kalktı. Paket yine 14 aile × A/B/C |
| MA3'te preset açıkken exe'den gönderince açık değer bir cue'ya yazıldı; MA3'e gönder'de ilk komut hep ClearAll olsun | v6.9 | Yapıldı (sonraki derleme): MA3'e gönder, Update, Live ve şarkı sequence gönderimi her zaman ClearAll ile başlar (USB makrosu zaten öyleydi) |
| Comet: pembeyi (Ana) uzatınca bütün comet uzuyor, Depence'te pembe bütün şeride yayılıyor | v6.9 | Sebep: MA3'te Width = adımın süresi, değer sonraki adıma kadar kalır; karanlık kuyruğun içindeydi, Ana uzayınca kuyruk ve karanlık birlikte kısalıyordu. Exe önizlemesi de MA3'ten farklı hesaplıyordu. Düzeltme (sedat PNG onayladı: surum67/comet_boy_sabit_1366.png): karanlık ayrı 4. adım (dimmer 0), çubuk = döngünün tamamı, renkler arasındaki çizgi yalnız renk payını değiştirir (comet boyu sabit), kuyruk|karanlık çizgisi comet boyunu değiştirir. Önizleme MA3 hesabıyla. Eski efektler ve hazırlar otomatik çevrilir (görünüş aynı) |
| Color shift: titreme masada görünmüyor (kuyruk ucu %100 titreme açık, Depence'te yalnız kesik çizgi) | v6.9 | Sebep: titreyen adımda bütün piksellere aynı parlaklık gidiyordu, desen comet'le birlikte kaydığı için titreme gibi görünmüyordu. Düzeltme (sonraki derleme): Rastgele açıkken titreyen adımın parlaklığı pikseller arasında "a Thru b" ile MAtricks Shuffle'la (her adım başka tohum) dağılır, her piksel her adımda başka parlaklık alır |
| Color shift'e de comet boyu mantığı | v6.9 | Çubuk zaten döngünün tamamıydı ve renk arası çizgi comet boyunu koruyordu; "Comet boyu %" yazısı eklendi (surum67/colorshift_boy_1366.png) |
| Color shift: hazır yükleyince çubuk sürükleniyor, sonra bir daha sürüklenmiyor (başka hazır yükleyince yine oluyor) | v6.9 | Sebep: Titreme / Geçiş değişince çubuk baştan çiziliyordu ve sürükleme dinleyicisi kayboluyordu. Düzeltildi (sonraki derleme): yalnız çubuğun içi yenilenir; Titreme değiştir → 3 sürükleme Playwright'ta denendi |
| İstek: Color shift'te her renge kendi hareketi (renk kendi boyu kadar ← / → kaysın ya da ↔ gidip gelsin, efekt hangi yöne akarsa aksın) | v6.9 | Yapıldı (sonraki derleme, sedat taslağı beğendi: surum67/colorshift_hareket_taslak2.png): her renk kartında yön okları (— ← → ↔). Oklu renk varsa adım tablosu 8 kare yazılır (24 adımda 192 adım), her karede renk kendi boyu kadar kayar; faz / 8, Measure x 8. Önizleme ve MA3 aynı hesap (kare kare karşılaştırıldı). Masada akıcılığı denenecek |
| İstek: efektlerde Bounce (comet uca gidip geri dönsün) | v6.9 | Sonraya: MA3'te tek faz yayılımıyla yön değiştirmek olmuyor; her pikseli ayrı yazmak gerekiyor (320 pikselde ~30 bin komut). Bu derlemede yok, kutusu kaldırıldı |
| + Phaser / Hazır efekt / Comet / Color shift'e basınca hep 1. grup seçiliyor | v6.9 | Düzeltildi (sonraki derleme): yeni katman soldan seçili (sarı çerçeveli) grupla açılır |
| Adım adım ekranı (From/To şablonu, Pan/Tilt/Preset sütunları) sıkıntılı | v6.9 | Sonra tasarlanacak (sedat: şimdi zaman harcamayalım) |
| Galeri açılınca büyüsün, efektler sertlik ve step sırasıyla dizilsin | v6.9 | Taslak: açıkken galeri alt satırda tam genişlik (Bölüm grupların altına), hazır efektler Soft → Mid → Hard, içinde 2 step → 3 step → 4 step, sonra vuruş; başlıklı bölümler. sedat onayladı, v7.0'da |
| İki bilgisayarda (exe Legion, MA3 Alienware) MA3'e gönder: LEAD sequence'inde cue oluşmadı; müzik de gitmedi | v7.0 | Cue: UDP komutları art arda gidiyordu, konsol meşgulken (müzik içe alma takıldı) paketler kayboluyordu. Düzeltme (sonraki derleme): uzak konsolda her 12 komutta bir SendOSC ile onay istenir, gelmeden devam edilmez, gelmezse grup bir kez daha gider; onay hiç yoksa (geri OSC satırı yok) yavaş gider ve uyarı yazar. Sahte konsolla denendi (2 sn meşgulde 40/40). Müzik: dosya exe'nin bilgisayarındaki kütüphaneye yazılıyor, uzak konsol göremiyor; sedat'ın çözümü: exe'nin olduğu bilgisayarda onPC konsolla aynı session'da, exe 127.0.0.1'e gönderir, session konsola eşitler (OSC ile mp3 yollama yapılmayacak). Teyit edilecek: session'da müzik konsolun Sounds havuzuna geçiyor mu |
| MA3'e gönderde exe'de gönderiliyor / tamamlandı görünsün, sonra kapansın | v7.0 | Yapıldı (sonraki derleme, sedat onayladı: gonderim_cubuk / gonderim_tamam PNG): ortada çubuk, giden (uzakta konsolun onayladığı) komut sayısıyla dolar, bitince yeşil Tamamlandı ✓ ve 1.8 sn sonra kapanır; hata kırmızı + Kapat; onaysız kısım sarı uyarı. Live'ın küçük otomatik gönderimlerinde çıkmaz |
| Bağlantı testi test sequence / timecode yazmasın, MA3'te ortada kutu çıksın | v7.0 | Yapıldı (sonraki derleme): Test düğmesi masadan cevap ister (aynı bilgisayarda dosya, uzakta SendOSC), MA3 ekranında 'MuzikAnaliz baglantisi tamam' kutusu açar; exe'de yeşil 'masa cevap verdi' ya da sarı neden yazar. Test sequence / timecode no kutuları gizlendi. Masada denenecek (MessageBox) |
| Cue eşleştir (v7.0) | v7.0 | ✓ masada geçti: ANA 26/26 adı tutuyor |
| Go+ şeridinde (LEAD) Yeni cue yap: vuruşta 'Go+ · Go+' yazdı, cue açılmadı | v7.0 | Düzeltildi (sonraki derleme): vuruş o anda Go+'ların vardığı ADIM ile sonraki arasına ara numaralı kendi cue'sunu alır (3 basıştan sonra 3.5), Goto ile gider, sonraki Go+ 4'ten devam eder; şeritte '(3.5) LEAD 3.5' yazar. Tarif ve tarayıcıda denendi |
| Hepsini eşleştir: gönderilmiş bütün sequence'lerin cue'ları masadan okunup karşılaştırılır; her satırda Cue eşleştir (ANA'da pencere, diğerlerinde sonuç yazısı) | v7.0 | ✓ v7.0 iki'de var, sedat onayladı (her satırda Cue eşleştir + altta Hepsini eşleştir, ikisi de kalıyor). Masada denenecek |
| Go+ şeridine elle eklenen vuruş Update'te (v7.0, BLACKOUT seq 202) | v7.0 | ✗ masada: 4 vuruş Go+ gitti, cue açılmadı, sıra kaydı (ADIM 1-2-3-4-1-2). Düzeltme yukarıdaki Yeni cue yap (sonraki derleme): 1.5, 1.6.. ara cue + Goto, sonraki Go+ yine ADIM 2 |
| OSC geri satırını exe kendisi yazsın | v7.0 | Yapıldı (sonraki derleme): masa yoklaması: 1. satır Send 127.0.0.1:8001, 2. satır Receive 8000 gma3 (eski varsayılan 2 yanlıştı). Uzak konsolda exe Lua ile bu bilgisayara Send açık satırı bulur, yoksa IP'sini düzeltir ya da yeni satır açar; SendOSC'ler o satıra gider (ayardaki numara yedek) |
| MA3'e gönder / Update sırasında MA3'te de 'alınıyor, dokunmayın' uyarısı | v7.0 | Yapıldı (sonraki derleme): MA3'ün tüm ekranlarında (1-10, letterbox'ta tek satır) ortada yanıp sönen kırmızı kutu (FullScreen katmanı, UIObject) 'DATA GONDERILIYOR / Lutfen konsola dokunmayin / 12 / 40', bitince kalkar. Yanıp sönmeyi konsol kendi Timer'ıyla yapar (1,5 sn), MA kutuyu silerse yeniden çizer. ClearAll başta zaten vardı (ikisinde de) |
| Auto play: şarkı bitince sıradaki TC kendiliğinden başlasın | v7.0 | Masada başlamadı; sedat: gerek yok. Dokunulmadı |
| Galeriyi kapat düğmesi çalışmıyor | v7.0 | Düzeltildi (sonraki derleme): galeri açık kaydedilmişse açılışta (şarkı yüklenmeden) çizim hata verip düğmeye tıklama bağlanmıyordu; düğme önce bağlanıyor |
| Auto position Kenar masada: bir yarı yukarı (havaya), öbür yarı yere baktı | v7.0 | Düzeltildi (sonraki derleme): aynalı truss'ta Center preset'i bir yarıyı ters tilt çözümüyle tutuyor; tilt yönü artık fikstür fikstür Center okumasından (Center'ı masadan oku gerekli). Okunmadıysa eski gibi tek yön (Masada ters) |
| Şeritlerin sırası değişince Update görmüyor | v7.0 | Düzeltildi (sonraki derleme): sıra da değişiklik sayılır ('Şerit sırası'); Update yalnız konsoldaki timecode satırlarını yeni sıraya dizer, şeritler yeniden gitmez. Yeni sequence + 2 cue + Update masada ✓ |
| Şeritte en ufak değişiklikte Update çıksın | v7.0 | Yapıldı (sonraki derleme): şeridin bütün alanları imzaya girer (exe'nin yazdığı ma3_sira / eşleştirme sonucu hariç); tanımadığı değişiklikte pencerede 'şerit ayarı değişti' |
| Şeride herhangi bir yere cue eklenince iki cue arasının numarasını alsın | v7.0 | Yapıldı (sonraki derleme): MA3'e gitmiş her şeritte (exe'nin açtığı da; önce yalnız MA3'ten alınanlarda vardı). Goto (ANA): 1 ile 2 arası 1.5, sonra 1.6; sonda sıradaki tam sayı; numaralar kaymaz. Go+: ara numaralı kendi cue'su (Goto), sonda düz Go+. Hiç gönderilmemiş şerit eskisi gibi 1,2,3 |
| MArkersPRO videoları (sedat): araya marker = ara cue 1.1 (Intro 1, Build To Verse 1.1, Verse 2); silinen marker için 'Cue 2 Verse bulunamadı, silinsin mi? Tut / Sil' sorusu, Sil'de cue + TC olayı gider; taşınan marker yalnız olayın yerini değiştirir; Master (Go+) şeritte her marker kendi cue'su | v7.0 | Ara numara 1.1 / 1.2 yapıldı (sonraki derleme, eskiden .5). Silme sorusu ve Go+'ta her vuruşa kendi cue'su: karar bekliyor |
| Update: silinen vuruşun cue'su için Tut / Sil sorusu; Go+ şeritte 'her vuruş kendi cue'su / ADIM döngüsü' sorusu (ilk gönderimde) | v7.0 | Yapıldı (sonraki derleme, sedat onayladı: update_cue_sil / gop_cue_sor PNG). Sil varsayılanı Go+'tan gelen şeritte, Tut Goto şeritte. ADIM döngüsü Goto ile gider (atlanan vuruşta sıra kaymaz). Kendi cue'su: şerit Goto'ya döner, araya eklenen 2.1, 2.2. Gönderilmiş Goto şeritte silinen cue'nun yerine sonraki kaymıyor |
| sedat: vuruş 3 silinince yalnız TC'deki olay 3 gitsin, 4. sn yine cue 4; cue 3'ü tutmak / silmek seçim | v7.0 | Yapıldı (sonraki derleme): ADIM döngüsünde de her vuruşun numarası bir kez yazılıp sabitleniyor (Goto); silinen vuruştan sonrakiler kaymıyor. Tut / Sil varsayılanı her yerde Tut. Döngüde yalnız hiçbir vuruşun kullanmadığı ADIM sorulur. Araya eklenen önceki vuruşun numarasından 2.1, 2.2 |
| Silinen vuruş sorusunda olay ve cue ayrı ayrı (sedat) | v7.0 | Yapıldı (sonraki derleme, sedat onayladı: update_cue_sil2 PNG): her silinen vuruş satırında 'Timecode olayı Tut / Sil' (varsayılan Sil) ve 'Sequence'teki cue Tut / Sil' (varsayılan Tut), üstte ikisi için 'Hepsi tut / Hepsi sil'. Olay Tut: vuruş exe'ye geri gelir. Cue'yu başka vuruş kullanıyorsa cue silinemez (soluk). Yeri değişen vuruş silinmiş sayılmaz |
| Konsol ekranında LIVE açıkken MA3'te '<kullanıcı> bağlı, dokunma' uyarısı | v7.0 | Yapıldı (sonraki derleme): Konsol ekranındaki LIVE ya da timecode ekranındaki Live açılınca MA3'ün tüm ekranlarında yanıp sönen kırmızı kutu '<KULLANICI> BAGLI / Konsola dokunmayin' (gönderim sırasında gönderim yazısı öne geçer); ikisi de kapanınca, Konsol ekranı kapanınca ya da program kapanınca kalkar. Masada görülmedi |
| Akşamki ışık karışıklığı (Legion) | v7.0 | Kod hatası değil: viz key 1 universe Art-Net out açıyordu, çakışıyordu. sedat MA3'te Art-Net out'u kapattı, yalnız in açık (exe Art-Net timecode yolluyor). Düzeldi |
| Color shift yön okları (rgb pix 320 fx): MA3 donuyor, sonra efekt gitmiyor; titreme / shutter masada görünmüyor | v7.0 | Oklar: adım sayısı 8 katına (192 adım) çıkıyordu; sınır 64 adım (sonraki derleme). Titreme: sedat önerisi, renk başına Titreme yerine Strobe / Shutter preset'i bırakılsın; karar bekliyor |
| Comet boyu (v7.0) | v7.0 | ✓ masada geçti: çubuktaki parçaları kısaltıp uzatınca efektteki yeri de değişiyor |
| İstek: MA3'ten al ile fikstürlerin 3D konumunu (MVR'den gelen X/Y/Z, dönüş) da çek, ileride MVR içe al; Center/Up/Down/Sol/Sağ noktalarından her ışığın pan/tilt'ini geometriyle hesapla, Center'ı kendi bulup hepsini oraya toplasın | v6.9 | Planlandı: önce masadan konum okunabiliyor mu denenecek |
| Auto position: Center presetle simetri bozuldu | v6.9 | İnceleme: Center (2.5) değerleri Mythos 21–30 Pan +54…−62, Tilt −28…−49. Ters çözümlü ışık yok; bu rigde seyirciye doğru Tilt EKSİ, yazılım artı veriyordu (ışınlar arkaya gidiyordu). Geçici: yeni sürümde "Masada ters: Tilt" işaretlenecek. Kalıcı: Center değerlerini masadan okuyup tilt yönünü ve her ışığın dışa yönünü kendiliğinden bulmak (GetPresetData denenecek) |
| Auto position: yön Center'dan otomatik | v6.9 | Yapıldı (sonraki derleme, PNG onayı bekliyor): Center'a preset bırakınca (ya da "Center'ı masadan oku") her ışığın Pan / Tilt değeri masadan okunur (GetProgPhaser; sedat'ın masasında komutla denendi, 10 ışık değer verdi). Seyirciye bakan tilt eksi ise tilt, soldaki ışık Center'a pan eksiyle bakıyorsa pan kendiliğinden ters çevrilir; "Masada ters" kutularına gerek kalmaz. sedat'ın değerleriyle denendi: Tilt ters, Pan düz çıktı |
| Masa testi: Temp / Flash şeridi MA3'e gönder (tuş açılıp kapanıyor mu, fazladan cue var mı) | v6.9 | ✓ sedat denedi: EK (Flash) ve YENİ SEQ zamanında açılıp kapandı, timecode'da başta olay ve bırakma (Off) var, sequence'lerde 1'er cue, fazladan cue yok |
| Setlistte TC no sütunu: MA3'e gönderde girilen no setliste yazılsın, elle de girilsin; Auto play ona göre; şarkı adı en solda, adından tutup sırala | v6.9 | Yapıldı (sonraki derleme): sıra Şarkı (adından sürükle, çift tık = ad değiştir) · TC no · Out TC. MA3'e gönderince no setliste yazılır, elle de girilir, boşsa gri şarkının kendi no'su; Auto play önce bunu seçer; dışa aktarılan setliste de girer. 1366×680 denendi: elle 1301, sürükle, ad değiştir, gönderince 77 yazıldı |
| Update konsoldaki sırayı bilmeli: araya eklenen cue 1 ile 2 arasındaysa 1.5 gibi ara numarayla gitmeli, sequence bozulmamalı | v6.6 | v6.7: elle eklenen cue önceki ve sonraki olayın cue'ları arasına numaralanır (1 ile 2 → 1.5, sonra 1.1…), sondaysa en büyüğün üstüne; Go+ da araya giren cue'ya uğrar. Konsoldan alınan ara cue'lar (1.5) da artık korunuyor (exe ve komut çıktısıyla denendi, konsolda denenmedi, derlenmedi) |
| Comet, Firework Designer eklentisindeki gibi olsun; eski comet'in adı Color shift | v6.6 | v6.7: yeni Comet tipi: 3 adım (kıvılcım / ana / kuyruk) Dimmer + RGB, adım başına Genişlik ve Geçiş a thru b, Shuffle + tohum, Measure, Phase, X / Y wings, Y faz (MAtricks). Hazırlar (Firework Original, Soft Spark, Long Tail…) ve 24 palet; galeride hazırlar. Eski comet aynen duruyor, adı Color shift (komut çıktısı + 1366×680 denendi, konsolda denenmedi, derlenmedi) |
| Efekt ekranı karışık: bölüm önerisi, tik listesi, önizlemede ayrı grup seçici gereksiz | v6.6 | v6.7: solda gruplar + bölüm; sağda önizleme, efekt tipi düğmeleri + bölümdeki efektler sekme (tık aç, sağ tık sil), altında grup düğmeleri ve ayarlar, MA3, galeri. Öner / cue ipucu / ayrı grup seçici kalktı (taslak onaylı, 1366×680 denendi, derlenmedi) |
| Galeride efektler karışık: yumuşak / orta / sert diye tiplerine göre ayrılsın | v6.6 | yapılacak (önce PNG) |
| Comet: karanlık adımlarda MA3'te başın rengi (yeşil) yanık kalıyor | v6.6 | v6.7: karanlık adımlarda renk de siyah gider (Dimmer 0 + RGB 0); dimmer'ı algılanmayan piksellerde de söner (komut çıktısıyla denendi, derlenmedi) |
| v6.6 testi: Müzik başlığı sağ tık menüsü | v6.6 | ✓ sedat: menü geliyor (yukarı taşı vb.) |
| v6.6 testi: kılavuz çizgisi | v6.6 | ✓ sedat: G ile açılıp kapanıyor, cue sürüklerken de açılıyor |
| MA3'ten alınan Go+ sequence'e exe'de cue eklenince konsolda sequence'e cue eklenmiyor, timecode'a event ekleniyor | v6.6 | v6.7: yeni cue'lar konsoldakilerin üstüne numaralanır (BAS 45 → 46, 47…) ve adıyla açılır. Sebep: yeni cue 1'den numaralanıyordu, konsolda 1–9 zaten var sanılıp eklenmiyordu, event'ler ADIM 1–9'a Goto oluyordu (denendi, derlenmedi) |
| MA3'ten aldıktan sonra Update "3 şerit hiç gönderilmemiş" diyor, hepsini yeniden göndermeye kalkıyor | v6.6 | v6.7: MA3'ten alınan şeritler gönderilmiş sayılır, Update yalnız sonradan değişeni gönderir (denendi: Go+'ya olay ekle → yalnız o şerit, uyarı yok; derlenmedi) |
| MA3'ten al (analiz kapalı): tempo yanlış (117, gerçek ~180), ızgara / ölçü kayık | v6.6 | v6.7: tempo ve ölçü başları cue adlarındaki "olcu N" numaralarından (denendi, derlenmedi) |
| MA3'ten al (analiz kapalı) yine de sıraya giriyor, önceki analizi bekliyor | v6.6 | v6.7: analizsiz MA3'ten al sıraya girmez, süren analiz varken de hemen açılır (denendi, derlenmedi) |
| MA3'ten TC al: konsoldaki timecode'u exe'ye çek | v6.5 | v6.6 yapılıyor: XML okuyucu (bölümler, sequence, cue, Goto / Go+ / Temp / Flash süreleri, içindeki mp3) ✓, yeni şarkı (analizli / analizsiz) ✓, düzenleyicide "MA3'ten al" ✓; konsoldan alınan sequence'ler adıyla bulunur, Update'te cue'ları silinmez / adları ezilmez |
| Bazı parçaların mp3'ü MA3'e gitmiyor | v6.4 | ✗ v6.5'te de gitmedi (Import Library: Object not found). Sebep bulundu: onPC kütüphane listesini yalnız açılışta okuyor, sonradan yazılan XML'i görmüyor (onPC kapatıp açınca Chemical girdi; dosyalar sağlam). → v6.6: XML dosya yoluyla doğrudan geçici timecode'a alınır (`Timecodes[n]:Import(klasör, dosya)`, konsolda denendi: Gala Sounds'a girdi); olmazsa eski Import Library. Ek: mp3 ≤9 MB, ASCII kısa ad · ✓ v6.6'da çalıştı (sedat: onPC kapatıp açmadan tek seferde mp3 içeri alındı, timecode'a bağlandı) |
| Video penceresi kendisinden büyüyüp küçülmüyor | v6.4 | ✓ v6.5 |
| Yalnız bölüm rengi / adı değişince Update "değişiklik yok" diyor | v6.4 | ✓ v6.5 |
| Kanal ailesi (Davullar…) başlığa tıklayınca açılıp kapanmıyor | v6.4 | ✓ v6.5 |
| Setlistte Auto play yok; Select Timecode gitmiyor | v6.4 | ✓ v6.5 (setlist başlığında yeşil Auto play; Off Timecode + Select Timecode, Off Sequence yok) |
| MA3'e gönder'de Auto play varsayılan açık gelmesin | v6.4 | ✓ v6.5 (sedat onayladı: bütün şeritler seçili, Auto play kapalı) |
| Bir sequence'ta cue başına farklı mod (Go+ / Temp / Flash) | v6.4 | ✓ v6.5 |
| Katları (Müzik, Kanallar, Exe, MA3'e giden) istediği sıraya dizmek | v6.4 | ✓ v6.5 |
| Analiz çöküyor (çıkış kodu 3221225477, Basic Pitch) + bölümler "'NoneType' object has no attribute 'write'" | v6.4 (Chemical Brothers, Tarkan) | ✓ v6.5 (Basic Pitch ayrı işlemde, stdout/stderr düzeltildi; v6.5 exe'de Tarkan ve Chemical Brothers analiz edildi) |
| Video penceresi kendisinden hâlâ büyümüyor; Çalan'ın üst çizgisini tutunca çizgi gitmiyor, video değişiyor (küçük ekranda sütun dolu) | v6.5 | ✓ sonraki sürüm (tutulan çizgi fareyle gider, yalnız iki yanındaki pencere değişir; derlenmedi) |
| Video oynarken başka proje açınca, şu anki analiz listesinin üstüne açılıyor (karışıyor) | v6.5 | ○ bakılacak (düzeltilmeli mi sonra karar) |
| Ekrana bas: "Sahne penceresi açıldı ama hep üstte yapılamadı ()" uyarısı (v6.4'te de vardı; sahne yine tam ekran) | v6.5 | ✓ sonraki sürüm (Windows çağrısı 64 bit tipleriyle, olmazsa odak vererek tekrar; hata kodu yazılır; uyarı artık sayfayı durdurmuyor; derlenmedi) |
| Sahne diğer ekranda exe penceresi gibi değil Chrome parçası gibi açılıyor (hep üstte tutmamasının sebebi olabilir); fare sahnede görünmüyor (iyi) | v6.5 | ✓ v7.0'da sedat: ekrana basınca Windows görev çubuğu çıkmıyor, iyi. Kapandı |
| Katlar kapalıyken Müzik'i en alta sürükleyemiyorum (tutacak yer yok) | v6.5 | ✓ sonraki sürüm ("▸ Müzik" yazısından ve kat başlıklarının yazısından da tutulur; katlı Müzik taşınınca açılır; derlenmedi) |
| Kanal aileleri (Davullar: kick, snare…) aç / kapa | v6.5 | ✓ sedat onayladı |
| Setlist'teki Auto play yeşil yanmıyor, "konsol IP'sini gir" diyor (IP Ayarlar'da girili) | v6.5 | ✓ sonraki sürüm (panel ayarları açılışta bir kez okuyordu; artık IP / Auto play değişince hemen görür; v6.5'te sayfa yenileyince çalışıyor, sedat doğruladı) |
| Katların hepsi her yere taşınabilmeli (kapalı / açık) | v6.5 | ✓ sonraki sürüm (varsayılan sırada Müzik bulunamıyordu; katlı Müzik'te bölüm şeridi başlık olarak kalır; sürüklerken sayfa kendiliğinden kayar; 24 durum test edildi) |
| Riff penceresinde Dinle / Solo dinle | v6.5 | ✓ sedat onayladı |
| Analiz listesinde sütun çizgileri yok (BPM / Süre ayrımı); setlist gibi çizgili olsun | v6.5 | ✓ sonraki sürüm (sedat taslağı onayladı; derlenmedi) |
| Auto play'de Off Sequence olmasın (elle basılan sequence'lar) | v6.5 | ✓ zaten yok: yalnız Off Timecode + Select Timecode |
| Yalnız bölüm rengi değişti, Update her şeyi yeniden gönderdi; önce değişenleri gösterip onaylatsın (MarkerPro gibi) | v6.5 | ✓ sonraki sürüm (sebep: yeni klasör / açılan projede "gönderildi" kaydı yok, hepsi ilk kez sayıldı. Update artık önce değişiklik listesini gösterir, kayıt yoksa ayrıca sorar, Gönder / Vazgeç; sedat onayladı; derlenmedi) |
| Go şeridinde (ANA) olayı Temp / Flash yapınca kuyruk kalmıyor; Update'ten sonra hepsi tekrar vuruş çizgisi oluyor, MA3'e bitiş gitmiyor | v6.5 | ✓ sonraki sürüm (kaydederken sunucu go şeridindeki her olayın bitişini siliyordu; artık Temp / Flash'a çevrilenin kuyruğu kalır, MA3'e bitişte önceki cue'ya dönüş gider. Yalnız mod değişince (Flash → Temp) de Update görür. ANA Go+ iken kuyruk bitince Off gidiyordu (ışık sönerdi): artık Go+'ların o ana kadar vardığı cue'ya Goto döner; sahte konsolda MA3'e gönder ile test edildi; sedat 'Goto + geri dönüş' yolunu seçti; derlenmedi) |
| Setlist çalarken başka şarkıyı MA3'e gönderince ses takılmasın | v6.5 | ✓ sedat denedi, takılmadı |
| Exe bazı yerlerde vuruş bulamamış (bomboş): seçili aralığı yeniden analiz | v6.5 | ✓ sonraki sürüm (Kilitli düğmesi yerine 🔍 Yeniden analiz: iki çizgi çekilir, o aralıkta kick / snare / hat / bas / vokal kanalları hassasiyetle yeniden taranır, kanal ayırma yok (~4 sn); yeniler eklenir, Geri al çalışır. Kilit cetveldeki kilitten açılır / kapanır. Taslak onaylı; test edildi; derlenmedi) |
| Kick'ler ölçüye göre çok cue: Temp gibi mi gidiyor? | v6.5 | açıklandı: her vuruş Goto cue N + vuruş bitince Off (Temp ile aynı); Next Cue + Temp sırayı kaydırabildiği için kullanılmıyor |
| Kat sırası sağ tık menüsü Müzik başlığında açılmıyor (Kanallar / Buldukları / MA3'e giden'de açılıyor) | v6.5 | ✓ sonraki sürüm (Müzik başlığına da Yukarı / Aşağı / varsayılan sıra; test edildi; derlenmedi) |
| Setlist geçişi (mp3 + mp4, hızlı hızlı) | v6.5 | ✓ sedat denedi: çalışıyor, ~0.5 sn (hedef < 1 sn) |
| Kat sırası (sağ tık / sürükle), dalga ve MA3'e giden satırlarının boyu | v6.5 | ✓ sedat onayladı |
| Cue'yu sürüklerken müziğe kadar inen çizgi (Reaper marker'ı gibi, tam yerine koymak için) | v6.5 | ✓ sonraki sürüm (sürüklerken beyaz çizgi dalgadan geçer, üstünde saniye yazar; kutunun sonunu çekerken sonun çizgisi; G tuşu: seçili cue'nun çizgisi hep açık / kapalı, hatırlanır; şeritlerde fare + yerine ok (ucu tam noktayı gösterir); test edildi; derlenmedi) |
| Blok penceresinde dinle yok; Bloklar panelinde tek dinle | v6.4 | ✓ v6.5 (Solo dinle + Dinle, döngüde; Kapat en sağda) |

## v7.1 (2 Aralık, derlenmedi)
- Konsol'da 🪽 Kinetik (sedat onayladı: kinetik taslağı): winch'e asılı RGB toplar ya da 3 winch'li aynalar. Group seçilince fikstürler sahnedeki yerinden ızgaraya dizilir, fixture type'ın kanalları winch / hız / R G B olarak kendiliğinden eşlenir (elle değiştirilebilir). Bölüm bölüm şekil (düz, dalga, küre, spiral, piramit, kuş) ve hareket (kanat çırp, dalga akar, dön, nefes), 3D / üstten canlı önizleme. MA3'e gönder: 'Kinetik <şarkı>' sequence'i (bölüm başına giriş cue'su + hareketin 4 cue'su) ve timecode'da Kinetik track'i. Motor güvenliği: en çok hız / ivme; geçiş kısa kalırsa süre uzatılır, hareket hızlıysa uyarı. Aynada 3 winch'in boyu yükseklik + eğimden hesaplanır. Kontrol / enable kanalı (Control, Enable, Safety…) tanınır ve exe ona hiçbir zaman değer yazmaz (sedat: kontrol açıkken At verilince toplar bir anda inmişti); hız kanalına ayarlanan değer (varsayılan %30) yazılır; ilk bölüme giriş de tavandan inişe göre yavaşlatılır. Önizleme iki görünüm: üstte kuşbakışı, altta seyirciden ön kamera (perspektif, zemin yansıması). Kinetik kutular: bölümün şekil + hareket + renk ayarı kutuya kaydedilir (bütün projelerde ortak), kutu bir bölüme (cue) sürüklenip bırakılır ya da Preset 21.x'e bırakılınca durağan şekil All preset'e yazılır (ilk boş numara, kontrol kanalı yazılmaz). Sahte MA3 ile denendi (gerçek konsol ve motorla denenmedi, derlenmedi)
- Kinetik nesneler: top (1 winch), çubuk (2 winch, iki uç), üçgen / ayna / halka (3 winch, 120°). Dizilim: kare ızgara, üçgen döşeme (komşu üçgenler ters), papyon (iki üçgen uç uca) ve baklava (iki üçgen taban tabana). Yüzeyi takip et: dalga / küre gibi şekillerde nesneler yüzeye göre eğilir (en çok 35°), istenirse elle eğim. Ön kamera mouse ile döner (sürükle), tekerlekle yaklaşır, çift tık sıfırlar. Profil 2 winch ise çubuk, 3 ise ayna seçilir; nesne profilden fazla winch isterse uyarı. Sahte MA3 ile denendi (derlenmedi)
- Kinetik hareket 'Step' (efektlerdeki step flyout gibi): tekler ve çiftler sırayla adım atar (tekler yukarı, çiftler aşağı), hareket eden yanar, bekleyen söner. MA3'te 4 adım cue'su: winch çeyrek tur fade'le kayar, renk / dimmer attribute'ları 'At Fade 0' ile anında yanar / söner (gerçek konsolda denenecek). Step'te yüzey eğimi kapalı. Sahte MA3 ile denendi (derlenmedi)
- Düzeltme: Step flyout'ta mirror (Pan ters / Tilt ters) MA3'e gitmiyordu, yalnız diğer pozisyon efektlerinde çalışıyordu. Artık takımlar (tek / çift) bütün gruptan seçilir, ters yarıda Pan / Tilt eksi yazılır; önizleme de aynı (eskiden önizlemede mirror açılınca takımlar bozuluyordu)
- Update, exe'nin kurduğu sequence'lerde de MA3'ten alınanlar gibi: ilk gönderimden sonra konsoldaki cue'lara yalnız değişen gider. Elle değiştirilen cue adı / fade ezilmez (exe'de o cue değişmediyse), konsolda elle eklenen cue'lar silinmez (Go+ şeritte yalnız exe'nin önceden gönderip artık kullanmadığı cue'lar, yedekle). Cue yalnız Update penceresinde Sil denirse silinir. Düzeltme: eski bir 'Sil' kaydı, aynı numara sonra yeniden kullanılıp Tut denince de cue'yu siliyordu. Sahte MA3 + %15 kayıpla 9 adım denendi (derlenmedi)
- Ağır test + düzeltmeler: uzak masaya (başka PC / gerçek konsol) gönderimde onay artık her paketin İÇİNDE (komutlar + SendOSC ack tek Lua paketi). Eskiden 12 komut ayrı, onay ayrı gidiyordu: arada kaybolan komut fark edilmiyordu (diğer PC'de eksik cue'ların sebebi). Sahte masada %15 kayıpta eski: 97 komuttan 21'i hiç ulaşmadı + 'tamam' dedi; yeni: 0 eksik. Kayıpsız gönderim 6,4 sn → 1,3 sn. İlk onay sorusu 3 kez denenir. Aynı şarkıya aynı anda gelen kayıtlar sıraya girer (10 eşzamanlı kayıtta 500 hatası ve yarım dosya vardı). Bozuk istekler 400 döner (sunucu bağlantıyı düşürmüyor).
- Pro DJ Link sekmesi + 4. dış senkron kaynağı: exe ağa sanal CDJ (5) olarak katılır, Pioneer çalarları görür (deck, master / on air, BPM, pitch, bar, beat no; CDJ-3000 / XDJ-AZ kesin konum). Parça ↔ setlist şarkısı eşleme (kaydedilir; süre + BPM tutarsa kendiliğinden), beat ofseti. Takip edilen deck'in konumu o şarkının Out TC'sine çevrilir, chase motoru LTC / MTC / Art-Net üretir; bu modda exe müzik çalmaz. BPM MA3 speed master'a, RCP açıksa Resolume'a (barın 1. vuruşunda RESYNC). Ayarlar'da Pro DJ Link bölümü (aç, ağ kartı, TC DJ'i takip etsin). Sahte CDJ paketleriyle test edildi, gerçek cihazda denenmedi.
- Pro DJ Link parça adı: exe çalarların veritabanından (dbserver, rekordbox'ın da kullandığı yol) parçanın adı, sanatçısı, süresi ve BPM'ini okur; eşleme tablosunda "Sanatçı – Ad" görünür. Setlistte adı tutan tek şarkı varsa kendiliğinden eşlenir. Eşleşmeyen parçada "🔍 Bul + analiz": dosyayı bu bilgisayarda (Müzik, Masaüstü, İndirilenler) ve takılı USB'lerde (PIONEER / Contents klasörleri) arar, seçince analiz eder, bitince setlistin sonuna ekler (TC NN:00:00:00) ve parçayla eşler. Hata olursa sayfada kırmızı yazar. Deck parça değiştirince eski parçanın süresi yenisine geçmiyor. Sahte CDJ + sahte veritabanıyla test edildi, gerçek cihazda denenmedi.
- Üst barda 🎛 Konsol kısayolu: açık şarkının Konsol'unu açar / kapatır (şarkı açık değilse listedeki ilki açılır).
- Command wing encoder'ları MA3 gibi: komut satırının altındaki encoder çubuğunda feature group seçilir (DIMMER, POSITION, GOBO, COLOR, BEAM, FOCUS), 5 encoder o grubun attribute'ları olur (ör. GOBO: Gobo 1, Gobo 1 wheel, Gobo 2, Gobo 2 wheel). Çevirince seçili fikstürlere Attribute "x" At + n gider. Encoder'ın ortası PUSH (Dimmer Full, diğerleri 0), onun dışı kaba, en dış halka ince (fine, 1/10); kaba ve fine ayrı sarı çizgiyle döner. Encoder altında yazı yok. Seçilen grup hatırlanır.
- Konsol önizleme uyarıları: bölümdeki katmanlar için sarı liste: grup seçilmemiş, grup konsolda yok, grupta o özellik yok (Pan/Tilt, Dimmer, renk), wings fikstür sayısından fazla, tek fikstürde chase, aynı grupta aynı özellik üst üste. Tıklayınca o katman açılır.
- Auto position artık ayrı pencere: katmanlar ve önizleme açık kalır; sürüklenir, köşeden büyür, yeri hatırlanır. Random, Fan / Align'ın yanında (sedat).
- ✨ Akıllı öneri penceresi (onaylı akilli_oneri.png düzeni): şarkının 8 ölçülük cümleleri × gruplar; her hücrede D / P / R efekti ve hızı. Hücreye tık: o grubun efekti o bölüme (grubun eski katmanları değişir), başlığa tık: bütün gruplar, Hepsini uygula, 🎲 Başka öneri. Vurgular (drop başı, impact, karartma) şimdilik yalnız listede.
- Cihaz listesi: Acme Super Dotline (pixel line: 10 RGBW hücre + 12 bölge şerit, tek tilt 202°).
- MA3 komut satırı: DJ Link'te takip edilen deck ya da parça değişince masaya "DJ LINK: Deck 2 · Şarkı (Sanatçı – Pioneer adı) · TC 02:00:00:00" yazılır.
- RCP sekmesi (Resolume Control Panel, exe içinde): üst barda RCP. Resolume REST API'den klip ızgarası + thumbnail'ler, tıkla tetikle (bas / bırak), sağ tık layer temizle, column başlatma, deck seçimi, layer X/B/S + M/A/V kaydırıcıları, composition X/B/GM, TAP / RESYNC / BPM yazma / ½ / ×2, 5 sahne REC/PLAY, 250 ms durum okuma (MA3'ten ya da Resolume'dan değişen de görünür). Ayarlar'da Resolume (RCP) bölümü: IP, port, bağlantı durumu. Pro DJ Link BPM + 1. vuruşta RESYNC için kanca hazır (rcp.dj_bpm / dj_vurus).
- İleride (lisans modülü): exe kendi lisans modülünü kullanacak; USB hem exe'nin PC'sinde hem MA3 konsolda takılı olmalı. RCP ve Pro DJ Link de buna bağlanacak (plugin'deki USB kontrolü exe'ye taşınmıyor).
- Setlist: Kaydet ve Aç… kaldırıldı (setlist zaten hep kayıtlı, proje açınca o da değişir); paylaşmak için Dışa aktar / İçe al kaldı. Galeri artık ayrı pencere: başlıktan sürüklenir, köşeden büyür, yeri hatırlanır; çekmece düzeni bozulmaz.
- Düzeltme: düzenleyicide RGB dalga gri kalıyordu (v6.2den beri ses 127.0.0.1 adresinden geliyor, tarayıcı çapraz adres yüzünden okumayı engelliyordu). Sunucu artık kendi iki adresine izin veriyor; RGB dalga ve kanal sesleri yine geliyor.
- Live ses sağlamlığı: sıradaki şarkı artık ayrı, düşük öncelikli süreçte çözülüp önbelleğe yazılıyor (çalan şarkının sesi takılmasın). Varsayılan ses tamponu 512 -> 1024. Stres testi (4K60 video + şarkı yükleme): takılma 11-20 -> 0, LTC 0 hata.
- Konsol yeni düzen: timeline üstte, Konsol altta büyütülüp küçültülen çekmece. Solda adım rayı: 1 Grup + Look, 2 Efekt, 3 Kutular (+ Wing). Biten adımda ✓ çıkar. Ana ekranda çekmece sadece orta sütunu kaplar; soldaki müzikler ve sağdaki video/setlist açık kalır.
- Auto position çizimi: robotlar üstte (upstage truss), ışıklar seyirciye doğru; kenardaki ışıklar çerçeveye çarpıp tek noktaya yığılmıyor (çizim sığdırılıyor). Masaya giden değerler değişmedi.
- Büyük konsol (onaylı taslak): Konsol tam ekran açılır (seçim hatırlanır) (üst bar, saat ve gelen / giden TC açık kalır). Müzik üstte, altında ▾ MA3'E GİDEN şeritleri (aç / kapat, kutuyu doğrudan bir cue'ya bırak), Kutular şeridi; Gruplar | Preset pool + Efekt tipleri | Önizleme + Programmer (→ Gönder, 📦 Kutuya, Temizle) | Command wing. LIVE ve MA3'e gönder üst barda. ⤡ Küçült: eski çekmece. Wing konsolun sağında gömülü: sol kenardan sürükle ya da − / + ile büyüt / küçült, ⧉ ile ayrı pencere (2. ekrana sürükle; pencere kapanınca konsola döner), ✕ ile kapat (önizleme ve programmer genişler). Wing'in üstünde komut ekranı: son komutlar ve MA3 cevabı (OK / hata).
- Kutular: her kutu kendiliğinden All preset 21.x'e gider (sorulmaz). Bir cue'ya bırakılınca kutunun ve preset'in adı o sequence + cue olur (Lead Cue 7); başka cue'lara da bırakılınca adın sonuna eklenir (Lead Cue 7 + Drop 2).
- Command wing: SET, UP / DOWN, HELP, X1-X16, XKEYS, LIST, MENU, LEARN artık çalışıyor. X tuşu: satır boşsa Press / Unpress Executor (X1-X8 = 291-298, X9-X16 = 191-198), satırda Store vb. varsa "Executor 291" satıra eklenir (Store + X1 = oraya kaydet). UP / DOWN masada ok tuşu gibi (Lua Keyboard). U1 / U2 pasif.
- Command wing: faderların yanındaki ◀ ok ile sol yarı açılır (10 fader 201-210, executor butonları 101-110 / 201-210 / 301-310 / 401-410, knoblar). Butonlar Press / Unpress (Store'dan sonra o executor'a kaydeder), fader sürükleyince FaderMaster Executor 2xx At v. Açınca gömülü wing kendiliğinden genişler, ▶ ile kapanır.

Eklenen: cihaza göre efekt (Strike M dahil), Efekt görevi, Reaper gibi zaman çizgisi (zoom, RGB dalga, nokta atışı, Guide), README.
Yapımda: Akıllı öneri motoru (akilli.py): bölüm + enerji + 8 ölçülük cümle + kick / vokal + grup rolüne göre grup grup dimmer + pozisyon + renk phaser önerir, build cümle cümle hızlanır, drop başı / impact vurgu, karartma. Ekrana henüz bağlı değil.
Eklenen: Efekt kutuları: Konsol → "📦 Kutuya kaydet" (istersen All preset 21.x), alttaki 📦 Kutular şeridinden timeline'da bir vuruşun üstüne sürükle → MA3'te o sequence / cue'ya yazılır (preset varsa cue preset'i çağırır).
Eklenen: Relative tabanı: relative dimmer (titreme, Dimmer relative) olan gruba önce absolute Dimmer 100 (ya da seçilen dimmer preset) verilir, efekt üstüne kurulur. Programmer, cue ve All preset'e aynı.
Eklenen: ⌨ Command wing penceresi (grandMA3 onPC sağ yarısı): tuşlarla komut satırı, Please konsola gönderir; Go, Pause, Blind, Highlight, Solo, Freeze, Preview, Page, Oops, Clear, Full hemen gider. Sürüklenir, köşeden büyür, klavye çalışır. Encoder / fader / X tuşları şimdilik görüntü.
Değişen: Konsol ekranı programmer düzeni: gruplar (Ctrl ile çoklu) | presetler satır satır (Dimmer, Position, Gobo, Color, Beam; tıkla = seçili gruplara At Preset) + önizleme | PROGRAMMER listesi (At, preset, efekt) + efekt ayarı | galeri. Kutu artık programmer'ı da saklar (efektsiz look da olur); cue / All preset'e preset + At + efekt birlikte yazılır.
Eklenen: Konsol üstünde müzik şeridi (bölümler, RGB dalga, kutulu cue'lar, çalma çizgisi; tıkla / sürükle: oraya git), Çal ve Video düğmesi. Önizleme Ctrl ile seçili grupların hepsini yan yana gösterir; programmer'daki renk preset'i ve At değeri önizlemeye yansır.
Eklenen: Konsol'da da 📦 Kutular: kutuyu üstteki müzik şeridine bırak, şerit (sequence) seçilir, en yakın vuruşun cue'su bulunur, MA3'e yaz. Preset'li kutuda grup seçimi programmer gruplarını da kapsar.
Düzeltilen: Art-Net TC eksik kare, + Phaser yanlış grup, Tornado / Strike M Wash görünmesi.
Değişen: analiz setlist çalarken en düşük öncelikte, çekirdek sınırlı (biraz yavaş).
Çıkan: yok.

## v7.0 iki (2 Aralık, `274e3c2`)

v7.0 adıyla ikinci derleme (sürüm no unutuldu). MIDI Map, cihaz tanıma + Store Default, Magic color, dolup boşalma strobe, kare grup / wings / Y faz, galeri varyasyonları, Hepsini eşleştir.

## v6.5 (29 Kasım): setlist Auto play, cue başına mod, kat sırası
- Setlist başlığında Auto play düğmesi (açıkken yeşil): açınca diğer timecode'lar Off, çalan parçanın timecode'u Select. Parça değişince önceki Off Timecode, yenisi Select Timecode. Off Sequence yok (Playbacks Off ayarı kapatıyor).
- MA3'e gönder penceresinde Auto play hep kapalı açılır, "bütün şeritler" hep seçili.
- Cue başına mod: olaylara sağ tık (çoklu seçimde hepsine) ya da olay kutusundaki Tür: Go+ / Goto / Temp / Flash / Off. Sequence tek kalır.
- Katları sıralama: Müzik, Kanallar, Exe'nin buldukları, MA3'e giden başlıktan sürüklenir; sağ tıkta yukarı / aşağı / varsayılan sıra. Kalıcı.
- Kanal aileleri başlığa tıklayınca açılır / kapanır (kalıcı).
- Analiz listesinde sürükle bırak sıralama düzeldi (seçili yazı tarayıcı sürüklemesini başlatıyordu; sürüklemeden sonraki ilk tık yutuluyordu).
- MA3'e müzik: her ses temiz 44.1 kHz stereo 320 kbps mp3'e çevrilip gider (bazı mp3'ler Sounds havuzuna girmiyordu).
- Video penceresi videonun üstünden tutulup büyütülür / küçültülür.
- Update yalnız bölüm adı / rengi değişince de çalışır (bölüm marker'larını yollar).
- Blok penceresi ve Bloklar paneli: 🎧 Solo dinle (yalnız bulan kanal) ve 🔁 Dinle (bütün parça), ikisi de döngüde; riff bitince başa döner. Blok penceresinde Kapat en sağda.
- Analiz: Basic Pitch ayrı işlemde (çökerse analiz notasız biter); çocuk işlemde stdout / stderr boş gelince All-In-One "write" hatası veriyordu; çökme yeri %TEMP%\muzikanaliz_analiz.log'a yazılır.
- Kararlılık: mp3 dönüştürme ayrı işlemde (setlist çalarken ses takılmasın); ayrı işlem açılamazsa ana programda yapılır ama ana programın önceliği düşürülmez; dönüştürülemezse mp3 eskisi gibi aynen gider.

## v6.4 (29 Kasım): Auto play parça değişince

- Canlı > Ayarlar > grandMA3: "Auto play" kutusu. Açıksa setlistte parça değişince exe MA3'e OSC ile şunları gönderir: önceki parçanın sequence'larını kapatır (`Off Sequence 101 Thru 107`; yeni parçada da olan sequence'lar kapanmaz) ve yeni parçanın timecode'unu seçer (`Select Timecode 102`). Numaralar şarkının MA3'e gönderildiği halinden okunur. Arka planda gider, MA3'e ulaşılamazsa müzik ve setlist etkilenmez.

## v6.3 (29 Kasım): yeni menü

- Üst menü yeniden düzenlendi. Üst satırda en çok kullanılanlar var: Şeritler / ✦ Efekt sekmesi, Çal, saat, Takip, 🎬, Geri al, Kaydet, yakınlık. Sağda Live, ⟳ Update ve MA3'e gönder duruyor. Alt satırda az kullanılanlar küçük düğme olarak duruyor: Bloklar, Uzunluk, Izgara, Time shift, Dosyaları üret, Reaper'dan al, ?. Menüdeki "+ Şerit" kalktı, MA3'e gidenlerin altındaki "+ Sequence" aynı işi yapıyor.
- ⟳ Update yalnız değişen şeritleri gönderir; yanında kaç şeridin değiştiği yazar. MA3'e gönder hep bütün şeritleri gönderir.
- MA3'e gönder penceresinde Auto play seçeneği var. İşaretliyse parça setlistteyse timecode setlistteki gibi ayarlanır: TC slot, offset, Auto Start / Stop, Playbacks Off. Seçim hatırlanır, Update de onu kullanır.
- Kanallar aile aile gösterilir: Davullar, Bas, Vokaller, Klavyeler, Telliler, Üflemeliler, Diğer.
- Bölüm satırları (dalga, kanallar, exe'nin buldukları, bloklar, MA3'e giden) satır adının alt kenarından sürüklenip boyutlanır. Çift tık eski boyuna döndürür, boy hatırlanır.
- Renk seçici yenilendi: hazır renkler, kod, özel renk, Tamam / Kapat. Tarayıcının kendi renk penceresi ekranda asılı kalıyordu.
- Setlistteki "TC'leri sırala" kaldırıldı; sıra sürükleyerek değişiyor.

## v6.2 (29 Kasım): v3 çalma motoru

Senin projenle (Dracula mp4 + Hadise mp3) ölçüldü. v6.1'deki takılmanın asıl sebepleri:
- Tarayıcı bir adrese en çok 6 bağlantı açıyor. Düzenleyicideki ana ses + 6 kanal (kick, snare...) + video bağlantıları açık tutunca setlist, Dur, analiz değiştirme istekleri 10-15 sn sırada bekliyordu (sunucu 1 ms'de cevaplıyordu). "Failed to fetch", Dur'un durmaması, ilerleme çubuğunun dolmaması buydu.
- Setlistte önceki şarkı bellekten atılıyordu: mp4'e geri dönünce ses her seferinde yeniden çözülüyor, bu sırada bütün program 13 sn donuyordu.

Düzeltmeler:
- Ses / video dosyaları ayrı adresten (localhost / 127.0.0.1) gelir; kanallar bir kerede indirilip bellekten çalınır. Bağlantılar hiç dolmaz.
- Çalma motoru v3'teki gibi: şarkı bir kez tamamen çözülür; bellekte önceki, çalan, sonraki şarkı durur. Akışlı / yarım açma kaldırıldı.
- mp4 şarkının sesi analizde yanına çıkarılan wav'dan okunur (saniyenin altında). Yanında wav olmayan videoların sesi setliste eklenince ayrı süreçte önbelleğe çıkarılır (program etkilenmez).
- Şarkı açma arka planda: düğme hemen döner, Dur her zaman çalışır.
- Analiz ayrı süreçte, düşük öncelikte çalışır (setlist çalarken kasmaz).
- Düzenleyicide video v3'teki gibi yalnız 🎬 düğmesiyle açılır.
- Video penceresi kendi başlığından tutulup büyütülür / küçültülür.
- MA3'e gönderde müzik her seferinde gider.
- 2 sn'den uzun istek ve 1 sn'den uzun şarkı açma konsola yazılır (teşhis için).

Ölçüm (senin projen, sandbox): setlist geçişi 4-22 ms (v6.1: 13-14 sn), analiz açma 0,25-0,45 sn (v6.1: 13,8 sn), Dur 0,1 sn. 8 şarkılık mp3 + mp4 karışık setlistte geçişler 1-280 ms.

v4-v6.1 özellikleri (TIME SHIFT, video boyutu, sütun genişlikleri, akıcı saat, MA3'E GİDEN düzenleme, satır boyutları, sürükleyerek sıralama, efekt ekranı, mp4 sesi MA3'e mp3, TC slot / offset) aynen duruyor.

## v6.1 (28 Kasım)
**Amaç:** v3 stabilliği. v6'nın bütün özellikleri yerinde.
**Düzeltilenler**
- Şarkı çalma v3'teki gibi: çalmadan önce dosyanın tamamı belleğe alınır (v6.0'daki "çalarken arkada okuma" kapalı; Ayarlar'da "Hızlı şarkı açma" ile isteğe bağlı). mp3'ler v3'teki gibi librosa ile çözülür.
  v6'da bu yüzden: analiz sürerken ya da makine meşgulken müzik 5-10 sn susuyordu, müzik bitince LTC akmaya devam ediyordu, setlist geçişi kasıyordu.
- Windows konsolunda fareyle seçim (QuickEdit) kapalı: siyah pencereye tıklanınca program tamamen donuyordu.
- Setlist çalarken düzenleyici her karede baştan çiziliyordu (bütün pencereyi kilitliyordu); artık baştan çizilmez, yalnız yeşil çizgi ayrı katmanda kayar (saniyede 20 çizimden 0'a).
- mp4'ten analiz edilen şarkının sesi MA3'e mp3 (320 kbps) olarak gider; 40-60 MB wav konsola girmiyordu.
- Şarkı setlistteyse "MA3'e gönder" timecode'a TC Slot (Ayarlar > grandMA3 > LTC TC Slot), offset (setlistteki Out TC, "1h" biçimi), Auto Start / Stop ve SwitchOff "Playbacks Off" yazar (komutlar konsolda denendi).
- Şarkı yüklenirken Dur hemen durur.
- Analiz sonuçları hazır olunca hemen "bitti"; dalga ve PDF arkada yazılır.
- Setlistten silinen şarkının "Şarkı açılamadı" hatası ekranda takılı kalmıyor.
- Video penceresi sütuna sığar; başlığından sürükleyip büyütürken tutamaç fareden kaçmıyor.
- Tarayıcı isteği yarıda kesince konsola hata yazılmıyor. Müzik kutusunda takılma sayacı (ses kartı boş kaldıysa).

## v6 (28 Kasım)
**Temel:** v5.1 (v3 kadar stabil setlist) üstüne. Setlist geçişi en çok 0,5 sn (mp3 + mp4 karışık).
**Eklenenler**
- **TIME SHIFT:** müzik ve olaylar ayrı ayrı ya da kilitli birlikte kaydırılır (cetvelde yeşil / turuncu tutamaç, kutuya sayı, "45k" = kare). LTC 00:00'dan akar, müzik ofset kadar geriden başlar; setlist, video, MA3 timecode ve canlı Lua buna uyar.
- **MA3'E GİDEN:**
  - Çoklu seçim (Ctrl+tık, Alt+kutu), seçilenleri birlikte sürükle, "+ Sequence"e ya da başka şeride bırak (Ctrl: kopya), Ctrl+C / Ctrl+V çalma çizgisine.
  - MA3 şeridinde seçim aynı sequence'ta kalır; bulgudan seçerken "Var olan şerit" seçilebilir; "Ölçüye göre cue" yapısı.
  - + Sequence: tık = Go çizgisi, sürükle = Temp kutusu (yeni cue). Olay kutusunda tür (Go / Temp / Flash / Off / Go+), cue (var olan cue seçilebilir), ad. Kutu bitince önceki cue'ya döner (seçenek Off).
  - Ctrl+sürükle kopya aynı cue'ya bağlı; ad değişince hepsi değişir; "Yeni cue yap". Aynı şeritte ad tekrarı yok.
- **Efekt ekranı:** bütün ekran; solda gruplar ("MA3'ten al"), sağında seçili grubun canlı grid önizlemesi; altında efekt tipi + katmanlar, sağında ayarlar; en altta galeri.
- **Galeri:** Dimmer 108, Hareket 56, Renk 60, Beam 35, Mix 95 (efekt_ek.py).
- **Gelişmiş MAtricks:** Speed from / to (X, Y, Z).
**Konsolda ilk denemede bakılacak:** müzik ofsetinin masada başlangıcı (TimeRange Start), Speed from / to, yeni efektler.

## v3 (21 Kasım), stabil kabul edilen sürüm
- Setlist şarkıyı seçince açar. Yalnız çalan ve sıradaki şarkı hazırlanır, öncelik ayarı yoktur.
- Sahne ("Ekrana bas") tarayıcının açılır penceresinde açılır.

## v4 (23 Kasım)
**Eklenenler**
- **Canlı / timecode:**
  - TC saati akıcı ilerliyor (kare kare, geri sekmiyor).
  - Şarkı başına In TC ve "al" tuşu. Dış senkronda giriş ofseti var.
  - Chase takılması düzeldi, ses kartı gecikmesi telafi ediliyor.
  - MTC ve Art-Net çıkışı duyulan sese hizalı.
  - Setlist .setlist olarak dışa aktarılıp içe alınabiliyor.
- **Sahne:** exe'nin kendi penceresinde açılıyor (Edge/Chrome kiosk, seçilen ekranda tam ekran, hep üstte). Varsayılan görsel konabiliyor, imleç görünmüyor.
- **MA3:**
  - Sequence adıyla bulunuyor ve kalıcı sıra numarası alıyor.
  - Bölüm marker'ları RawStart ile yazılıyor.
  - Müzik timecode'a Sound track olarak ekleniyor.
  - Silinen şeritlerin track'leri temizleniyor.
  - Appearance renkleri ayrı Set komutlarıyla yazılıyor.
- **Düzenleyici:**
  - Katlar katlanıyor.
  - Şarkı kilidi var.
  - Çok şerit seçilip silinebiliyor.
  - C + sürükle ile kopyalanıyor.
  - Satırlar sürükleyerek sıralanıyor.
  - Video penceresi ve ⧉ ile ayrı pencere var.
  - Cue listesi düzenlenebiliyor (ad, Command, basma süresi).
  - Vuruş uzunluğu görünümü var.
  - Bölüm renkleri değiştirilebiliyor.
- Reaper projesi (.rpp) içe alınabiliyor. Proje "Farklı kaydet" ile kaydediliyor.

**Bozulanlar (v5.1'de düzeltildi)**
- "Setlistin hepsini arkada belleğe al" döngüsü ve öncelik ayarları kasma yapıyordu. Öncelik ayarları şunlardı: süreç yüksek öncelikte, iş parçacıkları en yüksek / en düşük öncelikte, iş parçacığı geçişi 1 ms. Python'un GIL kilidi yüzünden şarkı geçişi dakikalar sürüyor, arayüz donuyordu.
- Yükleme sırasında vuruş uzunluğu ölçülüyordu, şarkı açılırken donma yapıyordu (v5'te düzeltildi).

## v5 (24 Kasım)
**Eklenenler**
- **Setlist ve sol liste:**
  - Sütun genişlikleri ayarlanabiliyor.
  - Çalan / Video / şarkı bilgisi panelleri kısılıp açılabiliyor, boyları değiştirilebiliyor.
  - Sol liste sürükleyerek sıralanıyor ve sıra kalıcı.
- **Düzenleyici:**
  - "MA3'e al" ve video pencereleri bütün ekranda taşınabiliyor.
  - Otomatik takip elle kaydırınca duruyor (⇥ Takip düğmesi, F tuşu).
  - Sağ tık menüleri: sil (Ctrl+Z ile geri alınır), Bulgulara geri, kanal gizle / dosyayı sil.
  - Bölüm penceresi: ad ve bölüme özel renk.
  - Kutularda MA3'teki "(cue no) ad" etiketi görünüyor.
  - Kanal sesleri sırayla yükleniyor.
- **MA3:**
  - Çok cue'lu sequence için kısa Lua kullanılıyor (389 cue tek satırda).
  - Yapı değişince eski sequence yedekleniyor.
  - Track sırası müzik başta olacak şekilde ayarlanıyor.
  - "(INTRO)" gibi ad tekrarı yok.
  - MAtricksReset yerine MAtricks özellikleri tek tek sıfırlanıyor.
  - Konsol yereldeyse SendOSC denenmiyor.
- PDF raporda dalga var (mp4 kaynakta da).
- LTC ön / son pay varsayılanı 0.
- Videoda ileri-geri sarma kasması düzeldi.
- Efekt: ayar kutularında ipuçları, adım sayısı 6–48 arasında sınırlı.

**Bozulanlar (v5.1'de düzeltildi):** setlistte geçiş kasması (v4'ten kalma). Sahne penceresi kapatılamıyordu. Ana pencere kapanınca müzik çalmaya devam ediyordu.

## v5.1 (25 Kasım, kodda hazır, derlenmedi)
- Setlist v3'teki gibi: yalnız çalan ve sıradaki şarkı hazırlanıyor, öncelik ayarları kaldırıldı. Tüm setlisti arkada yükleme ayarla açılabilir (`hepsini_hazirla`), varsayılanı kapalı.
- Aynı dosya iki kez birden çözülmüyor. Arka plan okuması şarkı değişince bırakılıyor.
- Sahne: Esc'ye iki kez basınca kapanıyor. Kendi ekranına basarken uyarı çıkıyor. Program kapanınca sahne de kapanıyor (cmd'nin X'i dahil).
- Ana pencere kapanınca müzik duruyor. Sayfa yenilenince ya da tarayıcı çökünce durmuyor.
- Program zaten açıksa ikinci kopya açılmıyor.
- Setlist sütunları panele sığıyor.
- v4–v5'in timecode, pencere ve sahne (exe kiosk) iyileştirmeleri yerinde.
| Karşılıklı color shift ve comet ortada bitmesin, içinden geçip karşı tarafa devam etsin | v7.0 | Yapıldı (sonraki derleme): color shift (Karşılıklı) ve Comet panelinde "İçinden geçsin" kutusu. Piksel başına dimmer gerekmez (Jolt Bar FX, Color STRIKE M, JDC1 plate'leri yalnız RGB): iki comet kare kare hesaplanır, şerit en çok 16 parça, en çok 32 adım; simetrik parçalar birlikte yazılır. Üst üste binen yerde renkler toplanır. Konsoldan grup çekilmiş olmalı (fikstür sırası). test_efekt.py |
| Comet: 8 yeni hazır | v7.0 | Yapıldı (sonraki derleme): İçinden geçen (X), İçinden geçen uzun kuyruk, Yavaş çift geçiş (üçü "İçinden geçsin" açık gelir), Ortadan dışa, Ortadan dışa uzun kuyruk, Sağdan sola, Üçlü kıvılcım, Dört bölüm (X). Comet fazı artık eksi olabilir (ters yön, masaya "360 Thru 0" gider) |
| Dolma efekti: bloklar bir uçtan kayıp öbür uçta üst üste dolsun (color + dimmer) | v7.0 | Yapıldı (sonraki derleme): color shift ve dimmer'da "Dolma" şekli. Blok sayısı (1-16), yön Yayılım'dan (sağdan sola, soldan sağa, dıştan içe, merkezden dışa; iki yanda her yarı kendi blok sayısıyla). Blok renkleri Renk 1-4 sırayla, dimmer'da Üst/Alt. Dolunca 1 birim bekler, söner. Kare kare (32 adım), konsoldan grup çekilmiş olmalı; yoksa dimmer'da Chase'e düşer |
| Position: 6 yeni şekil | v7.0 | Yapıldı (sonraki derleme): Kare, Üçgen, Yay (sarkaç), Dalga, Spiral, Rastgele (tohuma göre 8 nokta). Köşeli şekillerde kenar ortalarına da nokta (konsol eğriyle geçtiği için kare yuvarlaklaşmasın). Göreli (At Relative) ve mirror eskisi gibi çalışır |
| Titreme: shutter / renk yerine relative dimmer titremesi (ayrı sequence) + 6 yeni dimmer şekli | v7.0 | Yapıldı (sonraki derleme): dimmer'da "Titreme" şekli hep At Relative (Üst 100 = 0, Alt 0 = -100), fikstürler karışık sırayla; ayrı sequence'a kaydedilince altındaki comet / renk dimmer'ını titretir. Yeni: Rastgele parıltı, Nefes, Çift vuruş, Rampa yukarı, Rampa aşağı, Strobe patlaması |
| Color shift: 5 yeni şekil | v7.0 | Yapıldı (sonraki derleme): Gidip dönen (comet uca gider, kuyruğuyla geri döner), Bloklar (Renk 1-4 bloklar kayar, blok sayısı), Dolup boşalma (Renk 1 -> 2 geçişli dolar, aynı yönde boşalır), Gökkuşağı akışı, Zemin + parıltı (Renk 1 zemin, Renk 2 rastgele parlar). İlk üçü kare kare (grup çekilmiş olmalı), son ikisi normal phaser |
| Dolup boşalma: yolda strobe | v7.0 | Yapıldı (sonraki derleme): Yolda strobe Yok / Renkli / Beyaz. Gelen (ve çıkan) birim yolda yarım hücrede bir yanıp söner (renkli: kendi renginde, beyaz: beyaz flaş), yerine oturunca strobe biter, ana rengiyle sabit yanar. Strobe açıkken kare sayısı iki katı (en çok 160) |
| Kare kare efektlerde Grup / Wings / Y faz | v7.0 | Yapıldı (sonraki derleme): dolma, bounce, VU, dolup boşalma, gidip dönen, bloklar, comet bounce kare kare (her hücreye ayrı adımlar, Phase 0) yazıldığı için MA3'ün kendi Wings / Groups / phase'i işlemez; exe hesaplar: Grup (yan yana kaç hücre birlikte), Wings (kanat, komşu aynalı; comet bounce'ta kendi Wings'i), Y faz (satırlar zamanda kayar, en çok 8 satır). Varsayılan Grup 1, Wings 0, Y faz 0 = eskisiyle aynı. Ayrıca matriste hücreler sütun sütun bölünür (eskiden 3 satırlık gridde sütunlar karışıyordu) |
| Galeride varyasyon kutuları | v7.0 | Yapıldı (sonraki derleme): dolup boşalma (geri / ileri × strobe yok / renkli / beyaz, Wings 2), bounce (uçtan çıkan, sekme, zeminli, çok renk, Wings 2), VU (uçtan çıkan, tepede kalan, Wings 2), step flyout (8 varyasyon) ayrı kutu; tıklayınca ayarları da gelir. Comet galerisinin başında Comet bounce: uçtan çıkan / çıkmadan dönen (seçili hazırla) |
| Auto position: daha çok poz | v7.0 | Yapıldı (sonraki derleme): 8 yeni aile: Zikzak, Tek / çift (yukarı / aşağı), Merdiven, İki noktaya toplama, Ayna çapraz, Taç / şemsiye, Kafes, Çiçek (zemin halka). Paket artık 22 aile x 3 dizilim = 66 preset (ilk boş numaradan). 8 fikstürlük grupta hepsi Pan ±80 / Tilt -25..75 sınırında, NaN yok |
| Auto position: Fan / Align (derece) | v7.0 | Yapıldı (sonraki derleme): yeni "Fan / Align" ailesi, MA3 thru gibi derece derece. 16 pan hizalama: bütün sıra (Fan -15/-30/-45/-60/-80 thru +, ve ters 30/45/60 thru -) ve yarım fan (sol yarı a thru b, sağ yarı aynası: -45 thru 45, 45 thru -45, -30 thru 30, -60 thru 0, 0 thru -60, 0 thru 45, -20 thru 40, 60 thru -20). 6 tilt şekli: Düz, V, Ters V, Kademe, Ters kademe, Tek / çift ±15. "Fan paketi" 16 x 6 = 96 preset yazar (ad: "YFan -45 thru 45 V"). 7 ve 8 fikstürde aynalı, sınır içinde |
| Magic color (eski adı Gradient renk; Gradient++ gibi) | v7.0 | Yapıldı (sonraki derleme): Efekt penceresinde "🌈 Gradient". 2-6 renk, her iki renk arasında geçişin ortası (tune), renk uzayı OKLab / RGB / HSV, 10 yön (soldan sağa, sağdan sola, yukarı / aşağı, 4 çapraz, merkezden dışa, dıştan merkeze), aynalı. Grid X/Y’ye göre bütün seçili gruplara yayılır (matrix de olur). 10 hazır (Gün batımı, Okyanus, Gökkuşağı, Ateş, Buz, Polis...). Programmer’a ya da Color preset 4.x (ilk boş) yazar; aynı renkli fikstürler tek seçimde gider |
| Bounce ve VU (BounceMaker gibi) | v7.0 | Yapıldı (sonraki derleme): Dimmer ve Color shift’e iki yeni şekil. Bounce: Genişlik % kadar blok uçtan uca gider, uçlarda yavaşlayıp geri seker; Yumuşak (kenar sönümü), Zemin Renk 2 (Preset 1 / Preset 2 gibi iki renk), yön sağ / sol / iki uçtan ortaya / ortadan uçlara. VU: döngüde Vuruş kadar vuruş, seviye hızla tepeye çıkar (her vuruşta farklı tepe, Tohum), yavaş düşer; Renk 1 -> Renk 2 geçişli, Renk 3 tepe noktası. Kare kare yazılır (16 parça x 32 adım); dimmer’da yalnız Dimmer. Konsoldan grup çekilmiş olmalı |
| Bounce: çok adımlı renk (BounceMaker Multi-Step gibi) | v7.0 | Yapıldı (sonraki derleme): Bounce’ta "Renk adımı" 2-4: döngü o kadar geçişe bölünür, her geçiş sıradaki renkle (Renk 1-4), yön her geçişte döner. Zemin Renk 2 açıkken renk geçtiği yeri boyar (kırmızı şeridi siler, mavi boyar, yeşil boyar...). İki uçtan ortaya / ortadan uçlara yönleriyle de olur |
| Bounce / VU: uçtan çıksın | v7.0 | Yapıldı (sonraki derleme): sedat: 10 spotta 1→10 gidip 10’da sönmeden 9-8-7 diye dönüyordu. Yeni "Uçtan çıksın" (varsayılan açık): blok son fikstürden tamamen çıkar, hepsi bir an söner, sonra geri gelir. VU’da her vuruşun sonunda tamamen söner. Kapatınca eski gibi sonda seker |
| Comet bounce (gidip dönsün) | v7.0 | Yapıldı (sonraki derleme): Comet’e "Gidip dönsün (bounce)" kutusu: comet bir uçtan öbürüne gider, kuyruğuyla birlikte uçtan tamamen çıkar, sonra geri döner (döngü = git + gel). Wings 2+ ise her kanat kendi içinde gider-gelir; faz eksi ters uçtan başlar. Kare kare (64 adım) |
| Dolup boşalma yeniden | v7.0 | Yapıldı (sonraki derleme): sedat: eskisi olmamış. Yeni: Birim kadar parça tek tek gelip uçta birikir; dolunca Boşalma "Geri dönerek" (son gelen ilk çıkar, geldiği yere döner) ya da "İleri giderek" (uçtaki ilk çıkar, gittiği yönde devam eder). Dimmer’da da var (10 spot = Birim 10). Adım sayısı birim sayısına göre 48-128 |
| Step flyout (pozisyon) | v7.0 | Yapıldı (sonraki derleme): 8 varyasyon (4 ve 6 adım): Tekler yukarı çiftler aşağı, Sırayla yukarı kalkar, Pan makas, Pan sırayla aynı yöne, Çapraz X (pan + tilt), Zikzak (6), Pan zikzak (6), Köşe (6). sedat’ın tarifi: ışık yalnız hareket ederken yanar. 4 adım: tekler merkezden yukarı çıkar (yanık), durur (söner); çiftler aşağı iner (yanık), durur; tekler merkeze döner (yanık); çiftler merkeze döner (yanık). Eksen Tilt ya da Pan, dizilim Tek / çift ya da Sol yarı / sağ yarı, Boyut derece, Dimmer üst / alt. Tilt / Pan Transition 100 (adım boyunca kayar), Dimmer Transition 0 (adım başında açılır / söner). Konsoldan grup çekilmiş olmalı; yoksa Tilt şekline düşer |
| Fikstür tipini anlama (MA3'ten al) | v7.0 | Yapıldı (sonraki derleme): grupları çekerken ayrı bir Lua satırı her fikstür tipinin özelliklerini konsoldan okur (Dimmer, Pan, Tilt, RGB / RGBW / CMY, renk teker, CTO, Gobo, Zoom, Focus, Shutter/Strobe, Prizma, Frost, Iris, Efekt), hücre sayısını (alt fikstür, ör. Tornado 5 kafa) ve modunu. Grup kartında ve önizleme başlığında yetenekler yazar. Grup adı görev söylemiyorsa görev (spot / wash / strobe) bu özelliklerden tahmin edilir. rig.json'a tipler olarak kaydedilir |
| Cihaz tanıma + grid önerisi | v7.0 | Yapıldı (sonraki derleme): okunan tipten cihaz tanınır (Claypaky Volero Wave, SSP Fusion 8FX, Chauvet COLORado PXL Curve / Bar, Acme Tornado, Acme Gemini; bilinmeyen tip özelliklerinden: çok kafalı tilt, tilt + zoom, çok kafalı pan / tilt, pixel bar, hücre + strobe, hareketli, wash, strobe). Önizleme altında cihaz, mod, aile ve uygun efektler yazar. Grupta çok hücreli cihazın yalnız ana fikstürleri varsa ya da hücrelerin grid sırası karışıksa uyarır; Hücre grubu oluştur düğmesi Fixture 301.1 Thru 301.8 + ... seçip boş bir gruba yazar (grid tek satır, cihazlar yan yana). Çok hücreli cihazın görevi adı bir şey söylemiyorsa pixel olur |
| Pixel master (Store Default) | v7.0 | Yapıldı (sonraki derleme): hücreli cihazda hücrelerin özellikleri ve ana fikstürün master Dimmer / Shutter'ı ayrı okunur (grupta yalnız hücre varsa ana fikstür ayrıca seçilip denenir; okuma iki Lua satırı). Hücrede dimmer yok, anada varsa "⚠ master ana cihazda" uyarısı. "Master'ı aç (Store Default)": ana cihazların Dimmer'ı 100, gruptaki hücrelerin rengi 0, Store Default /Merge (MA3 2.x Default keyword). Geri almak: masada Store Default /Remove |
| MIDI kontrol (setlist) | v7.0 | Yapıldı (sonraki derleme), Resolume shortcut gibi: Ayarlar > MIDI kontrol: MIDI cihazı seçilir (USB ya da ağdan rtpMIDI), gelen nota / CC / kanal ekranda görünür. "Map" açılınca panelde atanabilen düğmeler (her şarkının ▶'ı, Önceki / Çal / Dur / Sonraki) mor olur; düğmeye tıkla, cihazda tuşa bas: kodu (ör. N15) düğmenin üstüne yazılır. Map kapatılır, tuş artık o düğme. Sağ tık siler, Ayarlar'daki listeden de silinir. Şarkı play'i: o şarkı çalıyorsa bir şey yapmaz (baştan başlatmaz), duraklatılmışsa kaldığı yerden, başka şarkı çalıyor / durmuşsa o şarkıya geçip baştan. Pad tekrarları 0,25 sn içinde yok sayılır. Chase MTC girişi aynı porttaysa port paylaşılır |
| Gönderim yarıda kesilirse | v7.0 | Yapıldı (sonraki derleme): uzak konsolda her 4 Lua paketi / 12 komut onaylı, onay 15 sn gelmezse grup bir kez daha gider, yine gelmezse exe "N grubun onayı gelmedi" der. Exe kapanır / ağ koparsa MA3'teki kutu 30 sn ilerleme görmeyince "GONDERIM YARIDA KALDI - tekrar gonderin" yazar. Sequence gönderimi ClearAll ile başladığı için tekrar göndermek temiz kurar |
| Cihaza göre efekt (Strike M, Volero, Tornado, Gemini...) | v7.0 iki | Yapıldı (v7.1): efekt düğmelerinin altında seçili grubun ailesine göre hazır katmanlar ("Strike için: Comet (plate), Beam dolup boşalma + strobe..."). Kategoriler: Pixel line, Wave, Strike, Hareketli, Wash. Chauvet Color STRIKE M eklendi (14 RGB plate + 28 beyaz beam) |
| Strike M ve Tornado Wash görünüyordu | v7.0 iki | Yapıldı (v7.1): yeni görev "Efekt"; tanınan efekt cihazları adına bakmadan Efekt, öneriler pixel gibi hücre efektleri |
| + Phaser hep 1. gruba ekliyordu | v7.0 iki | Düzeltildi (v7.1): soldan seçili gruba ekler |
| Zaman çizgisi Reaper gibi ince olsun | v7.0 iki | Yapıldı (v7.1, sedat onayladı: 26_zaman_cizgisi_reaper.gif): zoom 8000 px/sn, yakında gerçek ses dalgası çizgi, cetvelde kare / ms, ok tuşu 1 kare (Alt 1 ms, Shift ızgara), Shift + tekerlek dalga yüksekliği, ızgarada "kare (30 fps)" |
| RGB dalga | v7.0 iki | Yapıldı (v7.1): bas kırmızı, orta yeşil, tiz mavi (ses tarayıcıda çözülür) |
| Guide: bütün cue çizgileri müzik satırına | v7.0 iki | Yapıldı (v7.1): MA3'e giden başlığında Guide aç / kapa |
| Art-Net timecode eksik kare gidiyordu (30 fps'te ~22) | v7.0 iki | Düzeltildi (v7.1): kendi iş parçacığında saat gibi kare kare; ölçüm: yük altında 30 fps = 30 kare/sn |
| Setlist çalarken analiz takılma yapmasın | v7.0 iki | Yapıldı (v7.1): analiz çalarken Windows en düşük öncelik (Idle), yoksa normal altı; en az 2 çekirdek boş. Bedeli: analiz biraz yavaş |
| Kullanım kılavuzu | v7.0 iki | Yapıldı (v7.1): README.md (ma3-touch düzeninde) |
