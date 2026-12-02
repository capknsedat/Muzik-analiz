# Müzik Analiz

**Şarkıyı analiz eder, grandMA3'e ışık şovu hazırlar ve canlıda çalar.**

MP3'ü sürükleyip bırakırsın. Program BPM'i, vuruşları, ölçüleri, bölümleri (intro, build-up, drop, breakdown) ve enstrümanları (kick, snare, bas, vokal…) bulur. Bunlardan şeritler ve cue'lar çıkarır. Düzenleyicide efektleri (comet, dolup boşalma, bounce, VU, color shift…) gruplarına göre kurarsın. Hepsini grandMA3'e sequence, timecode ve preset olarak gönderirsin. Canlı modda setlisti çalar, timecode'u (LTC / Art-Net / MTC) gönderir ve MA3'ü OSC ile yönetir.

Müzik Analiz bağımsız bir araçtır. MA Lighting'in yaptığı, ortak olduğu ya da desteklediği bir ürün değildir.

## Gereksinimler

- Windows 10 / 11, 64 bit
- **GPU sürümü:** NVIDIA ekran kartı (CUDA 12.6). Ekran kartı yoksa analiz işlemcide yapılır ve daha yavaştır.
- grandMA3 onPC ya da konsol (2.x, 2.5.1 ile denendi)
- İnternet: yalnız ilk analizde modeller inerken (yaklaşık 1,4 GB)
- İsteğe bağlı: ses kartı (LTC), MIDI arayüzü (MTC, pad kontrolü), rtpMIDI (ağdan MIDI)

## Kurulum

1. [Releases](https://github.com/capknsedat/Muzik-analiz/releases) sayfasından en son sürümün **bütün parçalarını** indir (`MuzikAnaliz_GPU_windows.7z.001`, `.002`…). Hepsi aynı klasörde olmalı.
2. `.7z.001` dosyasını 7-Zip ile aç. Tek bir klasör çıkar.
3. Klasördeki `MuzikAnaliz.exe`'yi çalıştır. Siyah bir pencere ve tarayıcıda program açılır (`http://localhost:8765`).
4. İlk analizde modeller iner. Bu bir kez olur, sonra internet gerekmez.

**Yeni sürüme geçerken:** Önce eski exe'yi siyah pencere dahil tamamen kapat, sonra yenisini aç. Eski açıkken yenisini açarsan program "önce açık olanı kapatın" diye uyarır. İki sürümün numarası aynıysa bu uyarı çıkmaz ve yenisi eskisinin sayfasını açar.

## Sayfalar

| Sayfa | Ne için |
|---|---|
| **Ana sayfa** | Müzik ekle, analiz et, projeyi kaydet / aç, setlist kur, MA3'ten TC al |
| **Düzenleyici** | Şeritler, cue'lar, efekt katmanları, MA3'e gönder, preset / sequence / kütüphane kaydet |
| **Canlı mod** | Setlisti çal, timecode gönder / al, MA3 bağlantısı, MIDI kontrol |
| **Video** | Şarkıyla senkron video, "Ekrana bas" ile ikinci ekranda tam ekran |

## Analiz

- **Ritim:** BPM, vuruşlar, ölçüler ve 4'lükler (phrase).
- **Bölümler:** intro, build-up, drop, breakdown, outro. Bölüm renkleri düzenleyicide değiştirilebilir.
- **Enstrümanlar:** kick, snare / clap, hi-hat, bas, lead, pad, vokal ayrı şeritlere çıkar.
- Aynı şarkı ikinci kez analiz edilince ayrılmış sesler önbellekten gelir (birkaç saniye).
- Ayrıntılar: [rehber.md](rehber.md)

## Düzenleyici

- **Şeritler ve cue'lar:** sürükle, uzat, kopyala. `G` tuşu seçili cue'nun kılavuz çizgisini açar ya da kapatır.
- **Go+ şeritler:** cue başına mod (Go+ / Temp / Flash).
- **Efekt katmanları:** üstte grup seçilir, efekt o gruba yazılır. Önizleme seçili grubun gridinde oynar.
- **Galeri:** hazır efektler ve varyasyonlar kutucuk olarak görünür. Tıklayınca katmana uygulanır.
- **MA3'e gönder:** sequence, timecode, preset ve makrolar. İlk komut her zaman `ClearAll`.
- **Update:** MA3'te elle değiştirdiklerini bulur, programa geri alır.

### Efektler

| Tür | Efektler |
|---|---|
| Dimmer | Yumuşak dalga, Chase, Nabız, Flaş, Dolma, Dolup boşalma, Bounce, VU, Strobe patlaması, Nefes, Rampa… |
| Piksel (renk) | Color shift, Color shift random, Karşılıklı iki color shift, Dolma, Gidip dönen, Bloklar, Dolup boşalma, Bounce, VU, Zemin + parıltı |
| Comet | Kıvılcım / ana / kuyruk renkleri, Comet bounce (uçtan çıksın açık / kapalı), içinden geçen |
| Magic color | Renk geçişi (MA3'teki Magic color gibi) |
| Pozisyon | Auto position (Random dahil), Step flyout |

**Kare kare efektler** (Dolma, Dolup boşalma, Bounce, VU, Comet bounce) her hücreye kendi adımlarını yazar. MA3'ün kendi Wings / Groups'u bunlara etki etmez. Bunun yerine efektin kendi **Grup**, **Wings** ve **Y faz** ayarı vardır.

**Dolup boşalma:** Birimler bir uçtan gelip öbür uçta birikir, hepsi dolunca boşalır (geri dönerek ya da ileri giderek). **Yolda strobe** açıksa gelen birim yolda titrer, yerine oturunca kendi rengiyle sabit yanar.

### Cihaz tanıma

"MA3'ten oku" ile gruplar ve fikstür tipleri okunur. Program her grubun cihazını, modunu ve ailesini (pixel bar, hücre strobe, tilt'li kafa, wash…) tanır ve grid önerir. Bilinen cihazlar: Volero Wave, Fusion 8FX, COLORado PXL Curve / PXL Bar, Tornado, Gemini.

- **Hücre grubu oluştur:** piksellerden (301.1 Thru 301.8 gibi) yeni bir grup kaydeder.
- **Master'ı aç (Store Default):** Pikselli cihazlarda ana fikstürün Dimmer'ı kapalıysa pikseller yanmaz. Bu düğme ana Dimmer'ı 100'e alır ve `Store Default /Merge` ile kaydeder.

## Canlı mod

- **Setlist:** şarkıları sürükleyerek sırala. Her şarkının Out TC'si (gönderilen) ve In TC'si (dışarıdan gelecek) vardır. Kilitli satır TC sıralamada değişmez.
- **Auto play:** şarkı değişince MA3'te o şarkının timecode'unu seçer, öncekini Off yapar.
- **Timecode çıkışı:** LTC (ses kartı), Art-Net (ağ), MTC (MIDI).
- **Dış senkron (chase):** LTC, Art-Net ya da MTC dinler. Gelen zaman hangi şarkının aralığındaysa o şarkı o noktadan çalar.
- **BPM speed master:** şarkı değişince BPM, MA3'e `Master 3.x At BPM …` olarak gider. 16. speed master'ı kullanma, o MA3'te sesle BPM takip eder.

### MIDI kontrol (Map)

1. Ayarlar → **MIDI kontrol**'den cihazını seç. Tuşa basınca nota / kanal altta görünür.
2. **Map**'e bas. Atanabilen düğmeler (şarkıların ▶'ı, Önceki / Çal / Dur / Sonraki) mor olur.
3. Bir düğmeye tıkla, cihazda pad'e bas. Kodu (ör. `N15 K2`) düğmenin üstüne yazılır.
4. Bitince Map'i kapat. Sağ tık atamayı siler.

Nota, CC ve Program Change olur. Şarkının ▶'ına atanan tuş: o şarkı çalıyorsa bir şey yapmaz, duraklatılmışsa devam ettirir, başka şarkıdaysa o şarkıya geçer. Ağdan MIDI için Windows'ta rtpMIDI kur.

## grandMA3 bağlantısı (OSC)

1. **onPC:** Menü → Network'te bir session başlat (aynı bilgisayarda 127.0.0.1). Session yokken OSC portu açılmaz.
2. MA3'te Menü → In & Out → OSC: yeni satır.
   - **1. satır (komut):** Receive ve Receive Command açık, port 8000, prefix `gma3`.
   - **2. satır (geri bilgi):** Send açık, Receive kapalı, IP = bu bilgisayar (onPC aynı bilgisayardaysa 127.0.0.1), port 8001. Satır numarası, programdaki "Geri bilgi OSC satırı" ile aynı olmalı.
3. Programda Canlı mod → Ayarlar → **grandMA3 canlı bağlantı**: IP, port ve prefix'i gir, **Bağlantıyı test et**'e bas. Test, MA3'te test numaralarına bir sequence ve timecode kurar, sonucu System Monitor'e yazar.

## Sorun giderme

- **"Önce açık olanı kapatın" uyarısı:** Eski exe hâlâ açık. Siyah pencere dahil kapat, yeniden aç.
- **MA3'e komut gitmiyor:** onPC'de session açık mı? OSC satırında Receive Command açık mı? Port ve prefix programdakiyle aynı mı? "Bağlantıyı test et" ile dene.
- **Gruplar / fikstür tipleri okunmuyor:** 2. OSC satırı (Send, port 8001) eksik ya da satır numarası farklı.
- **Pikseller yanmıyor:** Ana fikstürün Dimmer'ı kapalı olabilir. Düzenleyicide **Master'ı aç (Store Default)**.
- **Chase'te şarkı başlamıyor:** Kaynak (LTC / Art-Net / MTC) ve giriş cihazı doğru mu? Şarkının In TC aralığı gelen zamanı kapsıyor mu? Denemek için Ayarlar'dan deneme LTC dosyasını indirip ses kartının girişine çal.
- **İlk analiz çok uzun:** Modeller iniyor (1,4 GB). Sonraki analizler hızlıdır.

## Bilinen sınırlar

- MA3'ün Lua komut satırı yaklaşık 1830 karakterle sınırlı. Program uzun komutları kendisi böler.
- Kare kare efektler MA3'ün Wings / Groups / Phase ayarlarını kullanmaz, kendi ayarlarıyla gelir.
- Cihaz tanıma listedeki cihazları bilir. Bilmediği cihazlar adından ve özelliklerinden tahmin edilir.
- MA3 dosyaları önce onPC'de, boş bir show'da denenmeli.

## Nasıl çalışır

- Exe, bilgisayarda küçük bir web sunucusu açar. Arayüz tarayıcıda çalışır.
- Analiz: enstrümanlar ayrılır, ritim ve bölümler ayrılmış seslerden bulunur.
- MA3'e her şey OSC üzerinden komut satırı ve Lua olarak gider. Geri bilgi (gruplar, fikstür tipleri) ikinci OSC satırından gelir.
- Timecode çıkışı programın kendi saatinden üretilir. Dış senkronda gelen zamana kilitlenir.

Sürüm notları: [SURUMLER.md](SURUMLER.md) · Kaynaktan çalıştırma: [KURULUM.md](KURULUM.md)
