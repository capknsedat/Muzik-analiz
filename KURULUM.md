# Kendi bilgisayarında çalıştırma

Program Python 3.11 ister. Burada (Linux) çalışıyor; Windows ve macOS'ta henüz denenmedi.

## 1. Kurulum (bir kez)

```
cd muzik-analiz
python -m venv .venv
.venv\Scripts\activate          # macOS / Linux: source .venv/bin/activate
pip install -r requirements.txt
pip install -U setuptools wheel cython numpy
pip install --no-build-isolation git+https://github.com/CPJKU/madmom.git
```

- `madmom` derlenir; Windows'ta "Visual Studio Build Tools" (C++), macOS'ta "xcode-select --install" gerekir.
  Derleme hata verirse hata mesajını bana gönder.
- `essentia` kurulamazsa sorun değil; ton tespiti daha basit yöntemle yapılır (biraz daha az isabetli).
- İlk çalıştırmada iki model dosyası (yaklaşık 210 MB) GitHub'dan `model/` klasörüne inir.

## 2. Kullanım

Sayfayla (MP3'ü sürükle bırak):
```
python uygulama.py
```
Tarayıcıda `http://localhost:8765` açılır. Sonuçlar `sonuclar/` klasörüne yazılır.

Komut satırıyla:
```
python analiz.py parca.mp3 --cikti sonuc_klasoru
```

## 3. Süre

Enstrüman ayırma işlemcide parça süresinin yaklaşık 1-1,5 katı sürer (4 dakikalık parça için 4-6 dakika).
NVIDIA ekran kartı (CUDA'lı PyTorch) varsa kendiliğinden kullanılır ve çok daha hızlıdır.
Aynı parçayı ikinci kez çalıştırınca ayrılmış enstrümanlar önbellekten gelir (birkaç saniye).

## 4. grandMA3 dosyaları

Her sonuç klasöründe `grandma3/` ve `<parça>_grandma3.zip` olur; içindeki `KURULUM.txt` konsola alma adımlarını anlatır.
Bu dosyalar henüz gerçek konsolda denenmedi: önce grandMA3 onPC'de, boş bir show'da deneyin.
