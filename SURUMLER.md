# MuzikAnaliz sürüm notları

Her sürümde neyin eklendiğini, neyin çıktığını ve neyin bozulduğunu burada tutuyoruz.

| Sürüm | Commit | Release |
|---|---|---|
| v3 (stabil) | `154a77f` | [surum-20261121-1957-154a77f](https://github.com/capknsedat/Muzik-analiz/releases/tag/surum-20261121-1957-154a77f) |
| v4 | `5137645` | [v4-gpu-20261123-2308-5137645](https://github.com/capknsedat/Muzik-analiz/releases/tag/v4-gpu-20261123-2308-5137645) |
| v5 | `e74ac77` | [v5-gpu-20261124-2150-e74ac77](https://github.com/capknsedat/Muzik-analiz/releases/tag/v5-gpu-20261124-2150-e74ac77) |
| v5.1 | `3e8fcea` | derlenmedi (GitHub Actions faturalama limiti) |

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
