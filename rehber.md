# Müzik Yapısı Analiz Rehberi

Bu rehber, bir parçayı (özellikle elektronik / dans / pop / hip-hop) dinlerken ve sinyal işleme ile analiz ederken **neye, hangi sırayla bakılacağını** anlatır. Her başlıkta önce **müzikal kavram** (kulakla ne duyulur), sonra **teknik yöntem** (bilgisayar bunu nasıl yakalar) var.

Aynı klasördeki `analiz.py` bu adımların hepsini bir MP3 üzerinde otomatik yapar.

---

## 0. Analiz sırası (özet)

1. **Tempo (BPM)** bul → saniyeyi vuruşa çevirmek için şart.
2. **Vuruşları (beat)** ve **ölçü başlarını (downbeat, "1")** bul.
3. Parçayı **ölçülere (bar)** böl, ölçüleri **4'lük / 8'lik / 16'lık bloklara** grupla.
4. Her ölçü için **enerji ve frekans bantlarını** ölç (sub, bas, orta, tiz).
5. **Davulları ayır**: kick, snare/clap, hi-hat nerede çalıyor, nerede yok.
6. **Bas ve lead/melodiyi** ayır; var mı yok mu, ne zaman giriyor.
7. Değişim noktalarını bul → **bölümleri etiketle**: intro, verse, build-up, drop, breakdown, outro.
8. Sonucu insan kulağıyla **kontrol et** (algoritmalar özellikle downbeat ve bölüm isimlerinde yanılabilir).

Altın kural: **Elektronik müzikte neredeyse her şey 8 veya 16 ölçülük bloklarla değişir.** Bir değişim 8'in katına denk gelmiyorsa ya downbeat yanlış bulunmuştur ya da parçada bilerek yapılmış bir "kırık" vardır.

---

## 1. Ritim, tempo (BPM) ve vuruş

### Müzikal kavram
- **Beat (vuruş):** Ayakla tempo tuttuğun nokta. 4/4 ölçüde bir ölçüde 4 vuruş var: **1 – 2 – 3 – 4**.
- **BPM:** Dakikadaki vuruş sayısı. Türlere göre tipik aralıklar:
  | Tür | BPM |
  |---|---|
  | Hip-hop / trap | 70–100 (trap çoğu zaman 140 yazılır ama yarım hisseder) |
  | Deep house / house | 118–126 |
  | Tech house / techno | 124–135 |
  | Trance | 132–140 |
  | Dubstep | 140 (yarım tempo hissi 70) |
  | Drum & bass | 170–176 |
- **Yarım / çift tempo hatası:** Algoritmalar 140'ı 70, 87'yi 174 olarak bulabilir. Kick'in sayısına bak: four-on-the-floor (her vuruşta kick) house'ta kick aralığı = 1 beat.
- **Downbeat ("bir"):** Ölçünün ilk vuruşu. Genelde en güçlü kick + crash + bas notası değişimi buraya düşer.

### Nasıl yakalanır (teknik)
1. **Onset strength (başlangıç gücü):** Spektrogramda bir kareden diğerine enerjinin ne kadar *arttığını* topla (spectral flux). Vuruşlarda tepe yapar.
2. **Tempo tahmini:** Onset eğrisinin **otokorelasyonu** veya **tempogram**'ı alınır; en güçlü tekrar periyodu = beat aralığı. `librosa.beat.beat_track`, `librosa.feature.tempo`.
3. **Beat tracking:** Dinamik programlama (Ellis 2007, librosa) veya RNN + DBN (madmom, daha isabetli) ile onset tepelerine oturan düzenli bir ızgara çizilir.
4. **Downbeat:** madmom `DBNDownBeatTrackingProcessor` doğrudan verir. librosa'da yok; pratik yol: 4 olası fazı (beat 0,1,2,3 "bir" olsun) dene, **bas/kick enerjisi ve harmonik değişimin** en çok yoğunlaştığı fazı seç. `analiz.py` bunu yapar.
5. **Kontrol:** BPM genelde tam sayıya (veya .5'e) yakındır; elektronik müzikte 127.8 bulunduysa büyük ihtimalle 128'dir.

---

## 2. Ölçüler ve "4'lükler" (phrasing)

### Müzikal kavram
- **1 ölçü (bar)** = 4 vuruş.
- **Fraz:** 4, 8, 16, 32 ölçülük bloklar. DJ dilinde "4'lük" genelde 4 ölçülük (16 vuruş) kalıp, "8'lik" 8 ölçü, "16'lık" 16 ölçü.
- Yapı neredeyse her zaman bu bloklarla kurulur:
  - Her **4 ölçüde** küçük bir değişim (fill, ses ekleme, crash).
  - Her **8 ölçüde** orta değişim (yeni enstrüman, filtre açılması).
  - Her **16/32 ölçüde** bölüm değişimi (intro → build → drop).
- Sayma: "**1**-2-3-4, **2**-2-3-4, **3**-2-3-4, **4**-2-3-4" → 4 ölçü bitti. Bunu 2 kez = 8 ölçü.
- **Fill / transition:** Bir 4'lük ya da 8'liğin son ölçüsünde davul fill, snare roll, reverse cymbal, "riser" gelir; bir sonraki bloğun **1**'inde crash ile yeni bölüm başlar.

### Nasıl yakalanır
1. Downbeat'lerden ölçü listesi çıkar (her 4 beat'te bir).
2. Her ölçü için özellik vektörü hesapla (enerji, bant enerjileri, kroma, MFCC).
3. **Ardışık ölçüler arasındaki fark** (novelty) zirvelerini bul. Gerçek bölüm sınırları 4/8/16'nın katlarına düşmeli; sınırları en yakın 4 (tercihen 8) ölçünün katına **snap** et.
4. **Öz-benzerlik matrisi (self-similarity / recurrence):** Ölçü ölçü benzerlik tablosu. Tekrarlanan bölümler (iki drop, iki nakarat) köşegene paralel çizgiler olarak görünür.

---

## 3. Bölümler: intro, build-up, drop, breakdown, outro

| Bölüm | Kulakla ne duyulur | Sinyalde nasıl görünür |
|---|---|---|
| **Intro** | Sade: genelde kick + hat, bas yok/az. DJ'in mix'lemesi için 16–32 ölçü. | Düşük-orta enerji, sub/bas bandı zayıf veya sadece kick, harmonik içerik az. |
| **Verse / Groove** | Ana ritim + bas oturmuş, vokal veya küçük melodiler. | Orta enerji, sabit. |
| **Breakdown** | Kick gider; pad, akor, vokal, melodi öne çıkar. Duygusal kısım. | **Kick bandı (40–100 Hz) çöker**, harmonik/orta bant görece güçlü, toplam enerji düşer. |
| **Build-up** | Gerilim: snare roll hızlanır (1/4 → 1/8 → 1/16), riser/white noise yükselir, filtre açılır, genelde kick yok veya hızlanıyor. Sonunda kısa bir **sessizlik/"drop öncesi boşluk"**. | Tiz enerji ve **onset yoğunluğu ölçüden ölçüye artar**, spectral centroid yükselir, sub düşük. Son ölçüde ani boşluk. |
| **Drop** | Her şey girer: kick + bas + lead. Parçanın en enerjik yeri. | **Toplam enerji ve sub/bas maksimum**, bir önceki bölüme göre büyük sıçrama, downbeat'te başlar. |
| **Outro** | Intro'nun aynası; enstrümanlar 8'er ölçüde çıkar, kick + hat kalır. | Enerji kademeli düşer, harmonik içerik azalır. |

Pop yapısında karşılıkları: intro – verse – pre-chorus (≈build) – chorus (≈drop) – bridge (≈breakdown) – outro.

**Drop'u bulmanın en güvenilir kuralı:** "Önceki 8 ölçüde sub/kick zayıf + tiz yükselen, sonra bir downbeat'te sub+toplam enerjinin aniden zirve yaptığı yer."

---

## 4. Enstrümanları tanıma

Önce kabaca **frekans haritası**:

| Bant | Aralık | İçinde ne var |
|---|---|---|
| Sub | 20–60 Hz | Kick'in gövdesi, 808, sub bas |
| Bas | 60–250 Hz | Bas hattı, kick'in "punch"ı, snare gövdesi (~150–250) |
| Alt-orta | 250–2000 Hz | Vokal, akor, pad, lead gövdesi, snare/clap gövdesi |
| Üst-orta | 2–6 kHz | Lead'in parlaklığı, clap'in "şak"ı, vokal netliği |
| Tiz / air | 6–20 kHz | Hi-hat, ride, cymbal, nefes, riser'ın parlaklığı |

### Kick
- **Duyulan:** "Gümp". House/techno'da her vuruşta (four-on-the-floor), hip-hop/trap'te serbest desende.
- **Sinyal:** 40–120 Hz bandında kısa ve güçlü onset; perdesi aşağı kayan (pitch drop) kısa bir sinüs + başta tık (2–5 kHz).
- **Tespit:** Perküsif bileşen (HPSS) → alçak geçiren filtre (<150 Hz) → onset tepeleri. Beat ızgarasıyla hizalı mı diye bak.

### Snare / Clap
- **Duyulan:** "Tak" / "şak". 4/4'te genelde **2 ve 4. vuruşta** (backbeat). Trap'te yarım tempo: sadece 3. vuruşta.
- **Sinyal:** 150–250 Hz gövde + 1–8 kHz geniş bantlı gürültü. Clap = birkaç çok yakın gürültü patlaması, gövdesiz.
- **Tespit:** Perküsif bileşen → 1–5 kHz bant onset'i, kick anlarında olmayan ve beat 2/4'e düşenler. Snare roll = aynı tepelerin 1/8, 1/16 aralıkla sıklaşması (build-up işareti).

### Hi-hat / cymbal
- **Duyulan:** "Tss / ts-ts". Kapalı hat kısa, açık hat uzun; house'ta **off-beat** (vuruş aralarında, "ve"lerde) açık hat çok tipiktir.
- **Sinyal:** Neredeyse sadece 6 kHz üstü, çok kısa.
- **Tespit:** Perküsif bileşen → yüksek geçiren (>6 kHz) onset; sayısı ve beat'e göre konumu (on-beat / off-beat / 1/16).

### Bas
- **Duyulan:** Notalı alçak ses; kick ile "kilitli" ya da off-beat (kick'in arasında).
- **Sinyal:** 40–250 Hz'de **sürekli/harmonik** enerji (kick kısa, bas uzun). Harmonik bileşende (HPSS) alçak bant.
- **Tespit:** Harmonik bileşenin <250 Hz enerjisi; nota değişimi için `pyin` veya alçak bant kroma.

### Lead / melodi / synth
- **Duyulan:** Akılda kalan melodi; drop'ta ana hook.
- **Sinyal:** 500 Hz–5 kHz harmonik içerik, net perde. Spectral centroid yüksek, kroma belirgin.
- **Tespit:** Harmonik bileşenin orta/üst-orta bant enerjisi + kroma netliği. En temiz yol stem ayırma (aşağıda) → "other" stem'i.

### Pad / akorlar
- Uzun, yumuşak, geniş; breakdown'da öne çıkar. Harmonik, yavaş değişen, düşük onset yoğunluğu.

### Vokal
- 200 Hz–4 kHz, formant yapısı. Stem ayırmayla (Demucs "vocals") en net bulunur.

---

## 5. Kullanılan teknikler (özet sözlük)

| Teknik | Ne işe yarar | Araç |
|---|---|---|
| **STFT / spektrogram** | Zamanda frekans içeriğini görmek | `librosa.stft` |
| **Mel spektrogram** | İnsan kulağına yakın frekans ölçeği | `librosa.feature.melspectrogram` |
| **Onset strength / spectral flux** | Notaların / vuruşların başladığı anlar | `librosa.onset.onset_strength` |
| **Tempogram / otokorelasyon** | Tempo tahmini | `librosa.feature.tempo` |
| **Beat tracking** | Vuruş zamanları | `librosa.beat.beat_track`, madmom |
| **Downbeat tracking** | Ölçü başları | madmom (RNN+DBN) |
| **HPSS** | Perküsif (davul) ve harmonik (bas, synth, vokal) ayırma | `librosa.effects.hpss` |
| **Bant enerjisi** | Kick/bas/hat varlığını kabaca görmek | Spektrogramı frekans aralıklarına göre topla |
| **RMS** | Ses yüksekliği / enerji eğrisi | `librosa.feature.rms` |
| **Spectral centroid** | Parlaklık (build-up'ta yükselir) | `librosa.feature.spectral_centroid` |
| **Kroma** | Hangi notalar/akorlar çalıyor | `librosa.feature.chroma_cqt` |
| **MFCC** | Tını (enstrüman karakteri) özeti | `librosa.feature.mfcc` |
| **Self-similarity matrisi** | Tekrar eden bölümleri bulmak | `librosa.segment.recurrence_matrix` |
| **Novelty / checkerboard kernel** | Bölüm sınırları | Foote yöntemi |
| **Stem ayırma** | Davul / bas / vokal / diğer olarak ayırma | **SCNet** (kullanılan), Demucs, Spleeter |
| **Davul transkripsiyonu** | Kick/snare/hat'i tek tek etiketleme | **DrumSep** stem'leri + bant onset'i (kullanılan), ADTLib, Omnizart |

**Not:** HPSS + bant filtreleme hızlı ve hafif, ama kick ile bas, clap ile snare kolay karışır. Bu yüzden `analiz.py` önce **SCNet** ile 4 stem'e, sonra davul stem'ini **DrumSep** ile kick / snare / zil / tom'a ayırıp her stem'i ayrı tarar (bkz. bölüm 8).

---

## 6. Dinleyerek kontrol listesi

Bir parçayı dinlerken sırayla:
1. Ayakla tempo tut, "1"i bul (crash ve bas değişimi nerede?).
2. 1'den itibaren ölçüleri say; her 8 ölçüde ne değişiyor not al.
3. Kick ne zaman var, ne zaman yok? (Kick'in gittiği yer = breakdown/build başlangıcı.)
4. Bas ilk ne zaman giriyor? (Genelde intro'nun 16. veya 32. ölçüsünden sonra ya da ilk drop'ta.)
5. Snare roll / riser hangi ölçüde başlıyor, kaç ölçü sürüyor? (Genelde 8 veya 16.)
6. Drop'un ilk ölçüsünü işaretle, kaç ölçü sürdüğünü say (genelde 16 veya 32).
7. Hat deseni: on-beat mi off-beat mi, 1/16 mı?
8. Lead/hook ne zaman giriyor, drop'ta mı breakdown'da mı tanıtılıyor?

## 7. Tipik EDM / house iskeleti (128 BPM örneği)

```
Ölçü   1–16  Intro       kick + hat (DJ intro)
Ölçü  17–32  Groove      + bas, + perküsyon
Ölçü  33–48  Breakdown   kick yok, pad + lead tanıtımı
Ölçü  49–56  Build-up    snare roll, riser, filtre açılır
Ölçü  57–72  Drop 1      kick + bas + lead, en yüksek enerji
Ölçü  73–88  Breakdown 2
Ölçü  89–96  Build-up 2
Ölçü  97–112 Drop 2
Ölçü 113–128 Outro       elemanlar 8'er ölçüde çıkar
```
128 BPM'de 1 ölçü = 1,875 sn; 8 ölçü = 15 sn; 16 ölçü = 30 sn. Bu hesap analizde çok işe yarar: `ölçü süresi = 240 / BPM` saniye.

---

## 8. `analiz.py` ne yapıyor?

```
python3 analiz.py parca.mp3 [--cikti klasor] [--ma3-seq 101] [--ma3-tc 101] [--ma3-exec 1.201]
```
1. **Tempo ve ölçü başları** (`ritim.py`): madmom sinir ağıyla vuruş ve ölçü başı; BPM, vuruş başlangıçlarına 0,01 hassasiyetle oturtulur. Tempo 16 vuruşluk pencerelerde sabit mi diye kontrol edilir; sabitse ızgara parçanın başından sonuna uzatılır.
2. **Ton** (`ton.py`): birkaç ton profili + madmom ton ağı + bas notası oylaması; Camelot kodu.
3. **Enstrüman ayırma** (`ayristir.py`): SCNet ile davul / bas / vokal / diğer, davul stem'i DrumSep ile kick / snare / zil / tom. Sonuç önbelleğe yazılır (ikinci çalıştırma hızlı).
4. **Vuruşlar** (`vurus.py`): her stem kendi frekans bandında taranır; sonra eğitilmiş süzgeçler sızıntıyı eler.
   - kick: bas notasıyla çakışan vuruşlarda perde düşüşü / tık / enerji kontrolü
   - snare / clap: gövde tonu ile gürültü oranı. Aday vuruşları Random Forest süzgeci eler (kick / hat sızıntısı atılır). Kick ile aynı anda çalan clap, snare stem'inde çok kısık kalır; bu yüzden kick anlarında 5-9 kHz'de ani yükseliş de aday sayılır. Parça boyunca aynı 16'lık konumda (ör. 2. ve 4. vuruş) en az 4 vuruş kabul edilmişse, o konumdaki düşük olasılıklı adaylar da döngünün parçası sayılıp geri alınır
   - zil: hat / açık hat / shaker / crash: eğitilmiş sınıflandırıcı (atak, sönüm, spektrum şekli; parçanın kendi medyanına göre farklarıyla). Ride ayrı sınıf değil, hat ile aynı görünür
   - tom: yalnızca tom stem'i o anda kick / snare / zil stem'lerinden en az 12 dB baskınsa (yoksa sızıntı sayılır)
   - bas notaları, synth/lead vuruşları, vokal varlığı
5. **Yapı** (`yapi.py`): ölçü tablosu, 4/8 ölçüye oturan bölüm sınırları, bölüm isimleri (intro, groove, build-up, drop, breakdown, nakarat, outro), tekrar harfleri (A/B), döngü uzunluğu ve fill ölçüleri, geçişler (riser, downlifter, impact, boşluk, snare roll).
6. **Tür tahmini** (`stil.py`): BPM + davul kalıbına göre kurallar, nedenleriyle.
7. **Işık planı** (`isik.py`) ve **grandMA3 dosyaları** (`ma3.py`): ana cue listesi + vuruşa kilitli katmanlar, timecode XML + kurulum macrosu.
8. Çıktılar: `rapor.txt`, `harita.png` (spektrum + satır satır öğeler), `grafik.png`, `cue_listesi.csv`, `timecode_olaylari.csv`, `vuruslar.mid`, Audacity etiketleri, `kontrol.wav` (müzik + tespit edilen vuruşlara tık), `sonuc.json`, `grandma3/`.

### Ölçülen doğruluk

Hepsi ±50 ms içinde eşleşme sayar. Kesinlik = bulduklarının ne kadarı gerçek; yakalama = gerçeklerin ne kadarını buldu.

**1. Gerçek şarkılar** (MDB Drums: 23 şarkı, insanların tek tek işaretlediği vuruşlar). Tüm zincir, süzgeçler öncesi (`model/tam_dogrulama.txt`):

| vuruş | F |
|---|---|
| kick | 0,90 |
| snare (ghost dahil) | 0,78 |
| hi-hat (kapalı + açık) | 0,82 |
| açık hat ayrı | 0,57 |
| crash | 0,38 |
| tom | 0,59 |

Süzgeçler (parça-dışı çapraz doğrulama, aday düzeyinde, `model/kapi_dogrulama.txt`): snare süzgeci MDB'de kesinliği 0,78'den 0,92'ye çıkarıyor, yakalama 0,94.

**2. Elektronik davul makinesi örnekleriyle üretilmiş parçalar** (gerçek 808 / Drumtraks / DX / house kit örnekleri, doğru cevaplı; süzgecin hiç görmediği parçalar). İki ayrı set: `model/kit_dogrulama.txt` (10 parça: house / techno / afro) ve `model/kit_b3_dogrulama.txt` (10 parça: dnb / trap / breakbeat / afro):

| vuruş | 1. set F | 2. set F |
|---|---|---|
| kick | 0,94 | 0,85 |
| snare + clap (aile) | 0,64 | 0,70 |
| kapalı hat | 0,75 | 0,83 |
| hat ailesi (hat + açık + shaker, kesinlik) | 0,99 | 0,99 |
| açık hat | 0,50 | 0,31 |
| shaker (kesinlik 0,97, yakalama 0,17-0,44) | 0,29 | 0,61 |
| crash | 0,07 | 0,29 |
| tom | 0,20 | 0,36 |

Vuruş şiddetine göre (2. set): normal şiddette (>0,6) kick 0,88, snare+clap 0,85, hat ailesi 0,88 yakalanıyor; çok kısık (ghost, şiddet <0,3) vuruşlarda snare+clap 0,36, kick 0,39, tom 0.

**3. Sentetik test parçası** (`test_parca_uret.py`, 128 BPM, yapısı bilinen): BPM 128,0, 6 bölümün 6'sı doğru ölçüde ve doğru isimle, kick F 1,00, hat F 0,94. Clap F 0,73 (kesinlik 1,00, yakalama 0,57): bu parçanın gürültüden yapılmış claplerinin bir kısmı davul ayırıcıda zil stem'ine kayıyor, süzgeç onları sızıntı sayıyor. Süzgeçsiz F 0,95; yani süzgeç ortalamada kazandırıyor ama bu tür temiz / sentetik parçada kaçırıyor.

### Bilinen sınırlar

- Elektronik clap ve shaker doğrulaması yalnızca davul makinesi örnekleriyle yapılmış sentetik parçalarda. Gerçek bir EDM şarkısında insan işaretli veri yok; ilk gerçek parçada kulakla kontrol edilmeli.
- Kick ile aynı anda çalan snare / clap en zor durum (4'lük house'ta 2. ve 4. vuruş hep böyle). Davul ayırıcı bu vuruşu çoğu zaman kick stem'ine yazıyor. Aday kurtarma ve döngü deseni tamamlama bunu kısmen düzeltiyor, ama bazı parçalarda (ör. 808 snare + kick) hiç yakalanamıyor.
- Çok kısık vuruşlar (ghost snare, hafif kick): ayırıcı bunları çoğu zaman hiç bir stem'e yazmıyor; adayların yalnızca %38'i oluşuyor. Eşikleri gevşetmek bunu ancak %38'den %48'e çıkarıyor. Bunun için ızgaraya bakan ayrı bir yöntem gerekir (henüz yok).
- Shaker / tef, hi-hat'ten güvenilir ayrılamıyor; çoğu hat olarak görünür (hat ailesi toplamı güvenilir).
- Crash'ler ve açık hat'lar zayıf (yakalama düşük); bölüm başlarındaki büyük vuruşlar ayrıca "impact" olarak bulunuyor.
- Ton bazen ilgili majör / minörü verebilir (ör. La minör yerine Do majör; ikisi aynı notaları kullanır). Güven düşükse raporda "emin değil" yazar.
- Elektronik olmayan şarkılarda bölüm yapısı zayıf (bir disko şarkısı tek groove olarak çıktı).
