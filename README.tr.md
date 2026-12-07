# Davar

DaVinci Resolve için kurgu öncesi yardımcı. Konuşma videolarında elle yapılan sıkıcı işleri üstlenir: ses eşleme, sessizlikleri ve "ııı / eee" duraksamalarını kesme, yazıya dökme, KJ ve dikey klip üretme.

*English: [README.md](README.md)*

> **Durum: erken sürüm.** Henüz tek bir kullanıcının birkaç videosuyla denendi. Kesimleri yayınlamadan önce mutlaka izle; hata bulursan konu (issue) aç.

Adı iki yere selam veriyor: **Da**Vinci **R**esolve'a ve bu işin Türkiye'deki öncüsü, İlker Canikligil'in **Katır**'ına.

![Davar penceresi](docs/screenshot.png)

## İş akışları

On iş akışının hepsi çalışıyor. Menünün en üstündeki **Tam Süreç** onları sırayla çalıştırır.

| No | İş akışı | Durum | Ne yapar |
|---|---|---|---|
| 01 | Ses | çalışıyor | Ayrı kaydedilmiş sesleri videodaki yerine oturtur, ses düzeyini YouTube'a göre ayarlar |
| 02 | Görüntü | çalışıyor | Videoyu 16:9 kadraja getirir ve sehpa çekimini sabitler; arka plan yerinden oynamaz |
| 03 | İlk Analiz | çalışıyor | Konuşmayı bir kez, kelime zamanlarıyla yazıya döker ve kaydeder; altyazı (`.srt`) ve metin (`.txt`) üretir |
| 04 | Kaba Kurgu | çalışıyor | Sessizlikleri, "ııı / eee" duraksamalarını ve dolgu kelimelerini bulur; adayları onayına sunar; Resolve çizelgesi (`.fcpxml`) yazar |
| 05 | Çok Kamera Kurgusu | çalışıyor | Kim konuşuyorsa onun kamerasına geçer: öteki kameraların sesleriyle eşlenen dosyaları Kaba Kurgu çizelgesinde |
| 06 | İçerik Analizi | çalışıyor | YouTube metinlerini Claude Code'a, Codex'e ya da seçtiğin bir yapay zekâ sohbetine yazdırır: başlıklar, bölüm zamanlı açıklama, etiketler, sosyal klip adayları |
| 07 | Yazılar | çalışıyor | Konuşmacı adı ve unvanı, bir de konuşulan gündem için saydam zeminli, yumuşak giriş-çıkışlı KJ (alt bant) videoları üretir ve zaman çizelgesine yerleştirir |
| 08 | Görsel Malzeme | çalışıyor | Konuşmada adı geçip görselle gösterilebilecekleri listeler; görsellerini tam ekran, yavaş yakınlaştırmayla çizelgeye yerleştirir |
| 09 | Sosyal Klipler | çalışıyor | Seçilen aralığı başlık, altyazı ve kapakla dikey Reels / Shorts olarak keser |
| 10 | Yayın | çalışıyor | YouTube kapak görselini iyi bir kareye çizer ve yükleme sayfasını yazar: başlık, bölümleriyle açıklama, etiketler, altyazı dosyası |

Orijinal videoya hiçbir iş akışı dokunmaz. Resolve'un **ücretsiz sürümüyle** çalışır: Davar Resolve'u dışarıdan yönetmez, Resolve'un içe aktardığı dosyalar üretir.

Arayüz Türkçe ve İngilizce; dili pencerenin sol üstünden seçersin.

## Kurulum

Gerekenler:

- **Python 3.10** ya da daha yenisi
- **ffmpeg** (`ffmpeg` ve `ffprobe` komutları PATH'te olmalı)
- **numpy** ve **Pillow**
- **faster-whisper** (İlk Analiz ve otomatik altyazı için)
- **OpenCV** (`opencv-python`, Görüntü'de kadrajı sabitlemek için)
- **PySide6** (pencere, Qt ile)

```bash
pip install -r requirements.txt
```

Windows'ta ffmpeg kurmanın kolay yolu:

```bash
winget install Gyan.FFmpeg
```

## Kullanım

### Pencereyle

`Davar.bat` dosyasına çift tıkla. Üstten videoyu (istersen çıktı klasörünü) seç, soldan iş akışını seç, ayarları işaretle, **Başlat**'a bas. İlerleme ve sonuçlar alttaki kayıt bölümünde görünür. Bir videoyu `Davar.bat`'ın üstüne sürükleyip bırakırsan pencere o video seçili açılır.

Pencere Qt (PySide6) ile yapılmıştır. Tk ile yapılan önceki pencere bir süre daha duruyor: `Davar-Tk.bat` onu aynı ayarlarla açar.

**Ayarlar hatırlanır.** Hiçbir şeyi iki kez girmen gerekmez; kaydedilecek ya da açılacak bir dosya da yoktur:

- Genel ayarlar (eşikler, paylar, dolgu kelimeleri, işaretli seçenekler, konuşmacı adları) her videoda son bıraktığın gibi gelir.
- Tek bir videoya ait ayarlar (kırpma zamanları, sosyal klibin aralığı, ayrı kaydedilmiş ses dosyaları, çıktı klasörü) o videoyla birlikte saklanır ve videoyu yeniden seçtiğinde geri gelir. Yeni bir videoda bu kutular boş başlar.
- Davar, son çalıştığın video ve sayfa ile açılır.
- Davar'ın başka bir videodan ürettiği video (`konusma.mp4`'ten `konusma_picture.mp4`), kaynağının ayarlarıyla başlar.
- Her sayfadaki **Varsayılanlara dön** düğmesi genel ayarları Davar'ın ilk hâline getirir.

Ayarlar kullanıcı klasöründeki `.davar/settings.json` dosyasında, yalnızca bu bilgisayarda tutulur; adı ya da yeri değişen video baştan başlar.

### Komut satırından

Her iş akışı aynı zamanda bir betiktir:

```bash
python audio.py "video.mp4" --audio "yaka_mikrofonu.wav"
```

```bash
python picture.py "video.mp4" --position 100
```

```bash
python transcript.py "video.mp4" --srt --text
```

```bash
python roughcut.py "video.mp4" --from 0:07 --to 51:19 --remove "50:46-51:03" --fillers "yani, şey"
```

```bash
python titles.py "Halil Özen" "Gazeteci" --video "video.mp4"
python content.py "video.mp4"                     # video_prompt.txt yazar
python content.py "video.mp4" --answer cevap.txt  # video_youtube.txt yazar
```

```bash
python clips.py "video.mp4" 13:06 13:56 --headline "TUZLA'DA TRAFİK" --subtitles --cover
```

Bütün seçenekler için herhangi birini `--help` ile çalıştır.

### Resolve'a aktarma

1. Resolve'da bir proje aç.
2. **File → Import → Timeline…** ile videonun yanında oluşan `<video>_cut.fcpxml` dosyasını seç.
3. Videonun iki ses kanalına iki ayrı mikrofon kaydedildiyse, çıkan pencerede **Import multi-channel audio tracks as linked groups** kutusunu işaretle. Her mikrofon kendi kanalına (A1, A2) gelir, görüntüyle birlikte kesilmiş ve ona bağlı olur, seviyeleri ayrı ayarlanır.
4. **OK** de. Edit sayfasında kesilmiş zaman çizelgesi açılır.

## 01 Ses

Ayrı kaydedilmiş sesleri (yaka mikrofonu, ses kayıt cihazı, sonradan kaydedilmiş bölümler) videodaki yerine oturtur. Yeri kendisi bulur: iki kayıttaki konuşmanın ritmini karşılaştırır, sonra örnek hassasiyetinde hizalar. Uzun kayıtlarda iki cihazın saat farkından doğan kaymayı da ölçüp giderir.

- Her sesin düzeyi videonun sesine eşitlenir ve videonun o bölümdeki sesinin yerine konur.
- Videoda geçmeyen bir ses verilirse yerleştirilmez; hangi sesin reddedildiği raporda yazar.
- Bütün ses YouTube düzeyine (-14 LUFS) getirilir. İstenirse konuşmacı düzeyleri dengelenir ve dip gürültüsü azaltılır.

Görüntü yeniden kodlanmaz; sonuç `<video>_audio.mp4` olarak yazılır. Sonraki adımları bu yeni videoyla yap.

## 02 Görüntü

Telefonla çekilmiş görüntüler için. İki iş yapar; ikisi de ayrı ayrı kapatılabilir.

**16:9 kadraja getirme.** Çoğu telefon 16:9'dan geniş çeker; YouTube'da bu, görüntünün üstünde ve altında siyah bant demektir. Davar bunun yerine yanları keser. Konum, hangi yanın gideceğini söyler: 0 sol kenarı tutar, 50 iki yandan eşit alır, 100 sağ kenarı tutar (yani hepsi soldan kesilir). Yüksekliğe dokunulmaz, bu yüzden görüntü büyütülmez.

**Kadrajı sabitleme.** Sehpadaki telefon da görüntüyü oynatır. Odak ararken mercek hareket eder; görüntünün tamamı büyür, küçülür ve birkaç piksel zıplar. Uzun kayıtta kadraj ayrıca yavaş yavaş kayar. Birkaç saniyede bir kesilen videoda arka plan her kesimde sıçrar. Davar arka planı bütün video boyunca izler, her kareyi tek bir örnek kareye hizalar ve oynayan kenarlar görünmesin diye yaklaşık yüzde bir yakınlaştırır. Kameranın önünde hareket eden insanlar bunu bozmaz: arka plan tek bir konumda birleşir, gerisi dikkate alınmaz.

- Yalnızca hareket etmeyen kamera içindir. Görüntünün genişliğinin birkaç yüzdesinden fazla gezdiği videoyu Davar reddeder.
- Odağın kaçtığı andaki bulanıklık onarılamaz; yalnızca hareket giderilir.
- Sabitleme her kareyi iki kez okur ve videoyu baştan yazar. Videonun süresinin bir-iki katı kadar sürer.
- Değişken kare hızı sabit hıza çevrilir.

Ses olduğu gibi kopyalanır; sonuç `<video>_picture.mp4` olarak yazılır. Orijinal için yapılmış İlk Analiz yeni videoya taşınır, yeniden yazıya dökmek gerekmez. Sonraki adımları yeni videoyla yap.

## 03 İlk Analiz

Konuşmayı kelime kelime zamanlarıyla yazıya döker ve videonun yanına `<video>.davar.json` olarak kaydeder. Diğer iş akışları bu kaydı okur; aynı video yeniden yazıya dökülmez. İstenirse YouTube Studio'ya yüklenebilen altyazı (`.srt`) ve zaman damgalı metin (`_transcript.txt`) de yazar.

Yazıya dökme bilgisayarında, Whisper modeliyle yapılır; internete bir şey gönderilmez (model ilk kullanımda bir kez indirilir). **Doğruluk** iki seçenek sunar: `small` hızlıdır (4 çekirdekli bir işlemcide videonun süresinin yaklaşık üçte biri); `large-v3-turbo` (1,6 GB) özel adları ve Türkçe ekleri çok daha sık doğru yazar, işlemcide yaklaşık videonun süresi kadar sürer. NVIDIA ekran kartında ikisi de birkaç kat hızlı çalışır (30 dakikalık bir program 2 GB'lık Quadro P620'de `large-v3-turbo` ile 4 dakikada yazıldı); DaVinci Resolve'un aynı anda kullandığı bir kartta bellek azalır ve iş yavaşlar. İkisi de özel adlarda ve sayılarda hata yapar; yayınlamadan önce denetle. Her Whisper modeli zaman zaman söylenmemiş bir şey yazar, örneğin bir kelimeyi yüzlerce kez; Davar böyle bir döngünün yalnızca ilkini bırakır ve nerede olduğunu listeler.

**NVIDIA ekran kartında.** Davar açılırken bir NVIDIA ekran kartı arar ve ne bulduğunu kayıt penceresine yazar. Kullanılabilen bir kart varsa İlk Analiz ve Sosyal Klipler'in altyazıları varsayılan olarak onda çalışır; bunun yerine işlemciyi kullanmak için İlk Analiz sayfasında **NVIDIA ekran kartını kullan** işaretini kaldır. Kayıt penceresi işi hangisinin yaptığını yazar. Bunun için CUDA 12 kütüphaneleri gerekir; iki pip paketi olarak gelirler (yaklaşık 1 GB indirme): `pip install nvidia-cublas-cu12 nvidia-cudnn-cu12`; eksiklerse sayfa söyler. Ekranı da süren 2 GB'lık bir Quadro P620'de, Türkçe bir söyleşi programının 5 dakikası `large-v3-turbo` ile 4 çekirdekli işlemcideki 161 saniye yerine 48 saniyede, `small` ile 100 saniye yerine 30 saniyede yazıldı. Kartın belleği yetmezse işi işlemci yapar.

### Metni düzeltme ve kişisel sözlük

**Metni düzelt** penceresinde metin satır satır gelir; satırı dinleyip düzeltir, Enter ile sonrakine geçersin. Kaydedince altyazı ve metin dosyaları da yenilenir.

Tek kelimelik düzeltmeleri Davar **kişisel sözlüğe** eklemeyi önerir. Sözlük, kullanıcı klasöründeki `.davar/dictionary.txt` dosyasıdır; her satırı `yanlış = doğru` biçimindedir:

```
tuzda = Tuzla
Akbörse = Akköse
top sen = TÜPSAN
```

Sözlük her okunuşta uygulanır: bir kez öğrettiğin kelime sonraki videolarda da, daha önce analiz ettiklerinde de kendiliğinden düzelir. Kesme işaretinden sonraki ekler korunur (`Akbörse'nin` → `Akköse'nin`).

## 04 Kaba Kurgu

| Ne bulur | Nasıl |
|---|---|
| Sessizlikler | Ses seviyesinden. Eşiği kayıttaki arka plan gürültüsüne göre kendisi seçer. Doğrudan kesilir. |
| "Iıı / eee" duraksamaları | Sesin kendisinden (düz perde, sabit ses). İlk Analiz varsa metinle karşılaştırılır. |
| Dolgu kelimeleri | Senin verdiğin listeden ("yani, şey, işte"), İlk Analiz'in metninde aranır. |
| Öksürük ve diğer konuşma dışı sesler | İki sessizlik arasında duran kısa sesler. İlk Analiz varsa, karşılığında kelime yazılmamış ses konuşma dışı sayılır. |

**Kırpma.** Programın başladığı ve bittiği zamanı, bir de aradan atılacak aralıkları (tekrar çekim, yayın dışı konuşma) verebilirsin: dışında kalan her şey atılır. Zamanları seçmene yardım etmek için sayfa, metnin ilk ve son satırlarını gösterebilir. Zamanlar dakika:saniye biçiminde (`16:40.5`) ve videodaki zamanlar olarak yazılır, çizelgedeki değil; `16:40:00` gibi üç sayı saat:dakika:saniye demektir, videonun sonundan sonraki bir zaman kabul edilmez. Bir kelimenin içine düşen zaman, kelime kırpılmasın diye en yakın duraklamaya kaydırılır; duraklama zamandan 0,9 saniye öncesine ve 0,3 saniye sonrasına kadar aranır, kaç zamanın kaydığını kayıt penceresi söyler. Yakınında duraklama olmayan zaman olduğu yerde kalır.

**Kesilmiş çizelgenin altyazısı.** Videonun dökümü varsa Kaba Kurgu, kesilmiş çizelgeye uyan bir altyazı da yazar (`<video>_cut.srt`); bitmiş videoyla birlikte yüklenir. Atılan yerlerdeki sözler çıkarılır, kalanlar çizelgedeki zamanlarına kayar. Metin sonradan düzeltilirse bu dosya da yeniden yazılır. İlk Analiz'in yazdığı `.srt` kesilmemiş videoya göredir.

Duraksamalar ve dolgu kelimeleri **aday** olarak bir listede gelir: zaman, tür, güven derecesi ve çevresindeki cümle. Her adayı ve kesilmiş halini dinleyebilir, işaretini değiştirebilirsin. Emin olunanlar işaretli, şüpheliler işaretsiz gelir; dolgu kelimeleri her zaman işaretsiz gelir, çünkü hangisinin gereksiz olduğuna sen karar verirsin. Listenin üstündeki **Göster** seçimi listeyi kesilecekler, kesilmeyecekler, emin olunmayanlar ya da konuşma dışı seslerle sınırlar; **Kesilmeyecekler**'e tek tek bakınca Davar'ın emin olamadığı öksürük ya da boğaz temizleme seslerini bulursun. İşaretini değiştirdiğin satır, yeniden seçim yapana kadar listede kalır.

**Konuşana yaklaşma.** Tek kamerada her kesim konuşanları sıçratır. **Konuşana yaklaş** işaretliyken çizelge, ikinci kamerası olan bir kurgucunun yapacağı gibi kadrajlanır: uzun bir cevapta görüntü konuşana yaklaşır (varsayılan %125, oturduğu yana doğru), kısa atışmalarda herkesi gösterir. Uzun cevabın içinde kadraj yaklaşık yarım dakikada bir, en çok konuşmanın atıldığı kesimde değişir; böylece en büyük sıçramalar gizlenir, öteki kesimler kadrajını korur. Kimin konuştuğu dökümden bulunur; kimin nerede oturduğu Yazılar sayfasına yazılan konuşmacılardan alınır (`Ad Soyad | Unvan | sol`). Orada yazılı değilse iki kişi varsayılır ve yakın kadraj ortada kalır. 51 dakikalık bir söyleşide kadraj 84 kez değişti. Çizelgeyi Resolve'a alırken **Use sizing information** işaretli kalsın; yoksa yakın kadrajlar kaybolur. Yazılar'ın yerleştirdiği isim bantları yerinde kalır.

### Sessizlik ve duraksama nasıl bulunuyor

**Sessizlik.** Ses 10 milisaniyelik dilimlere bölünür ve her dilimin seviyesi ölçülür. Eşik, arka plan gürültüsü ile konuşma seviyesinin arasına otomatik yerleştirilir. Eşiğin altında yeterince uzun kalan aralıklar, kelimelerin iki yanında küçük bir pay bırakılarak kesilir.

**Duraksama.** "Iıı" sesi konuşmadan üç özelliğiyle ayrılır: ötümlüdür, perdesi düz kalır ve ağız şekli değişmez. Normal konuşmada bu üçü aynı anda 0,3 saniye sabit kalmaz. Davar bu kalıba uyan yerleri arar ve ayırır:

- iki yanı sessiz, tek başına duranlar,
- sessizlikten sonra gelip doğrudan kelimeye bağlananlar ("ııı şimdi…"),
- kelimenin *sonuna* yapışık olanlar. Bunlar çoğu zaman gerçek kelimenin parçasıdır; gösterilir ama varsayılan olarak kesilmez.

"Iıı" sesi çoğu zaman birden bitmez, 0,1-0,3 saniye daha kısılarak sürer. Kesim bu kuyruğu, sonraki sesin başladığı yere kadar izler; geride artık kalmaz.

Bunun için yapay zekâ modeli ya da internet bağlantısı gerekmez; sesin kendisinden hesaplanır. Bu yüzden Kaba Kurgu, yazıya dökülmemiş videolarda da çalışır.

### Boğaz temizleme

Sessizlikler arasında duran öksürük ve boğaz temizleme sesleri yukarıdaki gibi sesten bulunur. Konuşmanın ortasındaki boğaz temizleme daha zordur: seviyesi ve perdesi bir sese benzer, döküm de çoğu zaman üstüne bir kelime yazar. **Boğaz temizlemeyi ses modeliyle bul** işaretliyken Google'ın [YAMNet](https://github.com/tensorflow/models/tree/master/research/audioset/yamnet) ses modeli (Apache 2.0, 16 MB; ilk kullanımda bir kez indirilir ve parmak izi denetlenir) sesin her anını tarif eder, Davar'la gelen küçük bir ayırıcı (`models/throat_clearing.json`) da saatte yaklaşık 25 olası yer seçer. Her biri için kesilmeye önerilen parça iki ses düşüşü arasında kalır: çıkarılınca model artık boğaz temizleme duymaz, tek başına dinletilince de boğaz temizleme duyar. Bunların en kısası önerilir; böylece çevresindeki sözler kalır. Bunlar işaretsiz olarak "boğaz temizleme? (dinle)" diye gelir; **Göster → Konuşma dışı sesler** onları listeler. Ayırıcı tek bir programla, kulakla işaretlenmiş 16 boğaz temizleme örneğiyle eğitildi; bazılarını kaçırır, başka sesleri de seçer. Neyin kesileceğine yalnızca sen karar verirsin. Bilgisayarında, faster-whisper ile gelen onnxruntime ile çalışır.

### Bitmiş bölümlerin ritmi

Her programın bir ritmi vardır: konuşan, iki cümle arasında ne kadar sessiz bırakılır, bir duraklama kesilmeden önce ne kadar sürebilir. Üç sessizlik ayarını tahmin etmek yerine **Sessizlikleri kes** altındaki **Bitmiş bölümlerin ritmini al…** onları elle ya da Davar'la kesilip kulakla denetlenmiş, yayımlanmış bölümler üzerinde ölçer. Duraklama, iki ses arasında sessizlik eşiğinin altında kalan parçadır; 0,2 saniye ve daha uzun olanlar cümle aralarına düşer. Kesilen bir duraklama bunların olağan (ortanca) uzunluğunda bırakılır; üçte ikisi sözden sonra, üçte biri sözden önce kalır. Bir duraklama ancak bitmiş bölümlerdeki duraklamaların 100'de 95'inden uzunsa kesilir. Kutular ayarlanır, kayıt penceresi her bölümün ölçümünü gösterir; ortak ritimleri için birden çok bölüm seçilebilir. Elle kesilmiş 18 dakikalık bir bölümde cümle arası 0,41 saniye çıktı, 0,77 saniyeye kadar duraklamalar bırakılmıştı; buna göre en kısa sessizlik 0,77 sn, kelimeden önce pay 0,12 sn, sonra 0,24 sn olur. Fikir [ffmpeg-skill](https://github.com/kajisho5/ffmpeg-skill) (MIT) projesinden.

### Dinlenecek birleşimler

Sessizlikte yapılan kesim hiç duyulmaz; bir kelimeye yapışık "ııı"da yapılan kesim ise bilerek sesin içinden geçer. Dinlenmeye değer birleşimler, kesimin dökümdeki bir kelimenin içinden geçtiği, kelimenin bir kısmının kalıp bir kısmının gittiği ve birleşimde ses olan yerlerdir: orada kelime kırpılmış olabilir. **Dinlenecek birleşimleri işaretle** (varsayılan olarak açık) her birine çizelgede "Davar: bu birleşimi dinle (kelime)" diye bir işaret koyar; kayıt penceresi de bunları çizelgedeki ve videodaki zamanlarıyla listeler. 50 dakikalık bir söyleşide 22 tane çıktı. Yazılar sonradan isim, gündem KJ'si ya da logo eklediğinde işaretler yerinde kalır.

Resolve, FCPXML dosyasındaki işaretleri okumaz; bu yüzden aynı işaretler çizelgenin yanına `<video>_cut_markers.edl` olarak da yazılır. Resolve'da Media Pool'daki çizelgeye sağ tıklayıp **Timelines > Import > Timeline Markers from EDL**'i seçin.

### Tekrarlanan sözler ve çekimle ilgili konuşmalar

Döküm varken **Tekrarlanan sözleri ve çekimle ilgili konuşmaları bul** (varsayılan olarak açık), kurgucunun genellikle elle çıkardığı şeyleri arar: art arda iki kez söylenen bir ya da birkaç kelime ("rahat konuşun rahat konuşun"), yarıda kesilip yeniden bütün söylenen kelime ("yayın yayından"), bir duraksama ya da "ııı"dan sonra yeniden başlanıp başka türlü biten cümle ve izleyiciye değil ekibe söylenenler ("baştan alıyorum", "bunu keseriz", "kayıttayız"). Tekrarda ilk deneme, ekibe söylenende o cümle önerilir. "Baştan alıyorum"dan sonraki sözler biraz önce de söylenmişse aradaki yarım kalan çekimin tamamı önerilir. Konuşmada bilerek yapılan tekrarlar da olur ("kaybede kaybede", "Her ikisi de …") ve döküm ikisini ayıramaz; bu yüzden işaretsiz olarak "tekrarlanan söz? (dinle)" ve "çekimle ilgili konuşma? (dinle)" diye gelirler. **Göster → Tekrarlar ve çekim konuşmaları** onları listeler.

## 05 Çok Kamera Kurgusu

Birkaç kamerayla çekilmiş programlar için. Üstte seçilen video ana kameradır, çoğunlukla genel plan: sesi programın sesidir, görüntüsü de başka bir kamera gösterilmediği her an görünür. Öteki kameraların dosyalarını ekle ve her birinin ne gösterdiğini seç (bir konuşmacı ya da herkes); birkaç dosyaya bölünmüş bir kamera birkaç dosya olarak eklenir. Sonra Başlat'a bas (önce İlk Analiz ve Kaba Kurgu):

- Her dosya, Ses iş akışının ayrı kayıt cihazını yerleştirdiği gibi, sesinden yerine oturtulur; bu yüzden kameranın kendi mikrofonu açık olmalı. Sesi eşlenemeyen dosya dışarıda kalır ve kayıt penceresi bunu söyler; geç başlayan, erken biten ya da arası kesilen bir kamerada o anlarda ana video görünür.
- Kimin ne zaman konuştuğu dökümden, her konuşmacının kendi yaka mikrofonu varsa iki mikrofondan da bulunur (o zaman bir buçuk saniyelik cevaplara kadar). Kayıt penceresi her konuşmacının ilk sözlerini yazar; kimin kim olduğu karışmışsa hemen görülür.
- Kurgu, konuşanın kamerasına o başlamadan 0,15 saniye önce geçer, ama öncekinin sözü bitmeden asla. 1,5 saniyeden kısa bir cevap kesme yaptırmaz, hiçbir plan 2,5 saniyeden kısa olmaz; ilk beş ve son üç saniyede, planlara yetmeyecek kadar hızlı bir karşılıklı konuşmada ve bir konuşmacıda yirmi saniyeden sonra dört saniye herkes gösterilir. Bu aralardan her ikisinden birinde onun yerine iki buçuk saniye dinleyenin kamerası gösterilir (genel plan yoksa her seferinde); bu kapatılabilir. Bu üç süre değiştirilebilir.

Kameralar Kaba Kurgu çizelgesine videonun hemen üstündeki ize, yalnızca görüntü olarak girer: ses ana videonundur, Resolve'da bir kameranın klibini silmek ana videoyu yeniden gösterir. Her klip Kaba Kurgu'nun bir birleşiminde biter, hiçbiri bir kesimin ötesine taşmaz. Görsel Malzeme'nin görselleri, yazılar ve logo onların üstünde kalır; Yazılar, Görsel Malzeme ya da logo yeniden çalışınca kameralar yerinde durur. Kaba Kurgu yeniden çalışırsa (kesimleri değişir) kaldırılırlar ve kayıt penceresi Çok Kamera Kurgusu'nu yeniden çalıştırmanı söyler. Kaba Kurgu'nun yakın kadrajı kaldırılır, o işi kameralar yapar. Ana videodan farklı oranda görüntüsü olan bir kamera (örneğin bir telefon) kenarlarında bant bırakır, oradan ana video görünür: her kamerada öntanımlı olarak açık olan **Kadrajı doldur**, bant kalmayana kadar onu büyütür, kenarlarından kırpar; kameranın **Büyüklük** değerini kendin ayarlamak için işareti kaldır (%100 görüntünün tamamını gösterir). Ana videoya hiç dokunulmaz. Kare hızı ana videodan farklı bir kamera kullanılır; kayıt penceresi Resolve'da dudakların sesle uyduğuna bakmanı ister.

## 06 İçerik Analizi

YouTube metinlerini bir yapay zekâ sohbetine yazdırır: beş başlık önerisi, açıklama, bölümler, etiketler, kısa bir özet ve sosyal klip için üç-beş aday aralık. Anahtar ve ücret gerekmez, çünkü soruyu sen sorarsın:

1. **Başlat** bir istem yazar (`<video>_prompt.txt`) ve kopyalar. İstemde döküm Kaba Kurgu çizelgesindeki zamanlarıyla, kimin ne dediğiyle (konuşmacılar ve unvanları Yazılar sayfasından alınır) ve verdiğin program ve kanal adıyla yer alır.
2. İstemi bir yapay zekâ sohbetine (claude.ai, gemini.google.com, chatgpt.com) yapıştırıp gönder. 45 dakikalık bir söyleşinin dökümü yaklaşık 45.000 karakterdir.
3. Cevabın tamamını kopyala, 2. kutuya yapıştır ve **Metinleri yaz**'a bas. Davar cevabı denetler ve YouTube Studio'ya kopyalanmaya hazır `<video>_youtube.txt` dosyasını yazar.

Zamanlar Kaba Kurgu çizelgesine göre olduğu için bölümler bitmiş videoyla örtüşür. YouTube'un istediği gibi Davar ilk bölümü 0:00'a koyar, birbirine on saniyeden yakın bölümleri atar. Her sosyal klip adayı için kesilmemiş videodaki zamanlar da yazılır; Sosyal Klipler bu zamanları kullanır. Döküm, onu yapıştırdığın yapay zekâ hizmetine gider.

**Doğrudan bir yapay zekâ programına sorma.** Bilgisayarda [Claude Code](https://claude.com/product/claude-code) (Anthropic'in komut satırı programı) ya da Codex (OpenAI'ınki) kuruluysa **Doğrudan sor** (varsayılan olarak açık) kopyalayıp yapıştırma adımını kaldırır: Başlat istemi programa verir, cevabı 2. kutuya yazılır ve hemen metinlere dönüştürülür. Cevabı kendi Claude ya da ChatGPT aboneliğinle verir; yani yine anahtar ve ek ücret gerekmez. Uzun bir program birkaç dakika sürer. İkisi de kuruluysa işaretin yanından birini seç; Görsel Malzeme de aynısına sorar. Önce bir kez oturum aç: Claude Code için bir terminalde `claude` yaz, sonra `/login`; Codex için `codex login`. Davar, Claude Code'u hiçbir aracı olmadan, Codex'i salt okunur korumalı alanında, ikisini de boş bir klasörde ve konuşmayı saklamadan çalıştırır; yani yalnızca istemi okuyup cevap yazabilirler. Onlara, bir sohbete yapıştıracağın istemin aynısı gönderilir. Oturum açık değilse ya da cevap gelmezse kayıt penceresi nedenini yazar ve istem eskisi gibi kopyalanır. Codex, Davar'la henüz gerçek bir cevapla denenmedi.

## 07 Yazılar

Konuşmacı adı ve unvanı için KJ (alt bant) üretir: solda vurgu şeridi, üstte ad, altta unvan. Yarım saniyede soldan açılır, sonunda solarak çıkar. Çıktı saydam zeminli bir videodur (ProRes 4444, `lowerthird_<ad>.mov`); Resolve'da videonun üstündeki şeride sürüklersin, ayrıca efekt gerekmez.

Boyut ve kare hızı seçili videodan alınır; süre ve yer (sol, orta, sağ) ayarlanabilir. **Logo ve renk** kartındaki kanal rengi isim ve gündem KJ'lerinde, Sosyal Klipler'in üst yazısıyla kapağında ve Yayın'ın kapak görselindeki bantta kullanılır.

Her satıra bir kişi yazılır: `Ad Soyad | Unvan`. Konuşmacılar farklı yanlarda oturuyorsa unvandan sonra o adın konumunu yaz; konum yazılmayan satırlar sayfada seçili yeri kullanır. Konum, izleyicinin ekranda gördüğü gibidir: görüntünün solunda oturan kişiye `sol` yazılır.

```
Ayşe Yılmaz | Gazeteci | sol
Ali Demir | Belediye Başkanı | sağ
```

### Adları zaman çizelgesine yerleştirme

**Zaman çizelgesine yerleştir** işaretliyken Davar her adı, o kişi ilk konuşmaya başladıktan birkaç saniye sonra videonun üstündeki şeride de koyar:

- Konuşmacıları **ilk konuştukları sırayla** yaz. Davar sesleri renginden ayırt eder; ilk satıra ilk duyulan sesi, ikinci satıra sonraki yeni sesi verir. Bunun için döküm gerekir.
- Adı ekranda görünmeyecek biri varsa (örneğin soruları soran), sıradaki yerine yalnızca bir tire (`-`) yaz. O kişi bir ses olarak sayılır ama ona bant yapılmaz; program soruyla başlıyorsa ad, sorunun üstüne değil cevap verenin sesine gelir:

  ```
  -
  Halil Özen | Çağdaş Tuzla Genel Yayın Yönetmeni
  ```
- Adlar, varsa videonun Kaba Kurgu çizelgesine (`<video>_cut.fcpxml`) eklenir; çizelgeyi Resolve'a yeniden al. Yoksa videonun tamamını içeren bir çizelge yazılır (`<video>_titles.fcpxml`).
- Kayıt bölümü her ad için seçilen anı ve orada söylenen sözleri gösterir; adların yer değiştirdiği böylece hemen görülür. İkisi yer değiştirmişse satırların sırasını değiştir.
- Anı kendin seçmek için videodaki zamanı satıra ekle: `Ayşe Yılmaz | Gazeteci | 0:41`. Konum ve zaman birlikte, istediğin sırayla yazılabilir: `Ali Demir | Belediye Başkanı | sağ | 0:41`.
- Kaba Kurgu yeniden çalıştırıldığında adlar yerinde kalır.

Sesler bilgisayarında, ek bir indirme olmadan ayırt edilir. Sesleri birbirinden belirgin biçimde farklı birkaç kişi için yapılmıştır; konuşma sırasının değiştiği an ancak birkaç saniye yaklaşıklıkla bilinir, ad bu yüzden konuşmacı başladıktan biraz sonra gelir.

**İki mikrofon.** İki kişinin her biri, kameranın iki kanalından birine kaydedilen bir mikrofon taktığında, konuşan kendi mikrofonunda çok daha yüksek duyulur. Davar bunu kendiliğinden fark eder ve dökümdeki her kelimeyi daha yüksek duyulduğu mikrofona verir; böylece konuşma sırasının değiştiği an birkaç saniye değil, kelime kelime bilinir. Bu hem burada, hem **Konuşana yaklaş**'ta, hem de İçerik Analizi'nde kullanılır. İki programımızda kelimelerin 100'de 98'inde seslerle aynı konuşmacıyı buldu ve konuşmacı değişimlerini yerinde gösterdi; seslerin bir değişimi beş saniye erken koyduğu yer de buna dahil. Tek mikrofonda, iki kanalda aynı ses olduğunda ya da ikiden fazla kişide eskisi gibi seslere bakılır.

### Gündem KJ'leri

Konuşulan soru ya da gündem için bir KJ: görüntünün altında beyaz bir panel, kırmızı sekmede program adı, büyük başlık, altında kırmızı bir satır (konuk için) ve sağda logonuz. İsim KJ'leri gibi soldan açılır, varsayılan olarak 8 saniye kalır.

Her satıra bir tane `zaman | başlık` yaz ya da **İçerik Analizi'nin bölümlerini al** düğmesine basarak yapay zekânın her bölüm için yazdığı ekran başlıklarıyla doldur. Zamanlar Kaba Kurgu çizelgesindeki zamanlardır; her KJ bölümünün üç saniye sonrasında açılır, ekranda isim KJ'si varsa onun bitmesini bekler. Başlığın altına o KJ'ye özel bir satır da eklenebilir: `zaman | başlık | alt satır`. KJ'ler Kaba Kurgu çizelgesine isim KJ'lerinin yanına konur; ikisinden biri yeniden üretilince öteki yerinde kalır.

### Köşedeki logo

**Logo** kartında **Baştan sona görüntünün bir köşesine koy** kutusunu işaretleyip köşeyi (sağ üst, sol üst, sağ alt, sol alt) ve logonun genişliğini seç. Davar logoyu video boyutunda saydam bir resme çizer ve onu Kaba Kurgu çizelgesinin başından sonuna, videonun ve KJ'lerin üstünde kendi şeridine koyar. Hiçbir şey yeniden kodlanmaz: Resolve'da logo yine taşınabilir, büyütülüp küçültülebilir ya da kapatılabilir. Kaba Kurgu ya da Yazılar yeniden çalıştırılınca yerinde kalır. Gündem KJ'lerinde de aynı logo dosyası kullanılır.

Gündem KJ'lerinin görünümü kullanıcı klasöründeki `.davar/brand` marka klasöründen gelir: `fonts` klasöründe Montserrat dosyaları (`Montserrat-ExtraBold.ttf`, `-Bold`, `-SemiBold`) varsa onlar, yoksa yaygın bir kalın yazı tipi kullanılır. Logo, sayfada seçtiğin herhangi bir resimdir.

## 08 Görsel Malzeme

Konuşmada gösterilebilecek bir şeyin adı geçtiğinde araya giren görseller. Dökümden iki adımda çalışır (önce İlk Analiz'i çalıştır; Kaba Kurgu çizelgesi varsa zamanlar ona göredir):

1. **Öneriler.** İlk Başlat, konuşmada adı geçen yerlerden, kişilerden, belgelerden, kurumlardan ve olaylardan hangilerinin bir görselle gösterilebileceğini Claude Code'a (ya da İçerik Analizi sayfasında seçildiyse Codex'e) sorar (ikisi de yoksa bir yapay zekâ sohbeti için istem kopyalanır, cevabı geri yapıştırılır): 8 ile 25 arası, stüdyodaki konuşmacılar hariç. Her biri adının geçtiği sözcükler ve neyin aranacağıyla gelir; zamanı da o sözcüklerin başladığı ana kaydırılır. Liste `<video>_visuals.txt` dosyasına yazılır ve görseller için `<video>_visuals` klasörü açılır.
2. **Görseller.** Bir önerinin görselini ya da video görüntüsünü o klasöre önerinin numarasıyla adlandırarak koy: `03.jpg`, `03 belediye.png` ya da `03.mp4` (jpg, png, webp, tif, bmp; mp4, mov, mkv, avi, m4v, mts, webm). Sayfadaki `zaman | görsel | konu` satırları herhangi bir görsel dosyasını da gösterebilir, elle de eklenebilir. Başlat, görseli olan her satırdan bir klip yapar ve onları zamanlarında Kaba Kurgu çizelgesine (yoksa videonun tamamından bir çizelgeye) yerleştirir; ötekiler görsellerini bekler.

Her görsel beş saniye (üç ile on iki arası) gösterilir ve yavaşça %106'ya büyür: tam ekran, doğrudan girip çıkarak; ya da **Yer** seçeneğinden, konuşan görünmeye devam etsin diye dinleyenin tarafında (kimin konuştuğundan ve kimin nerede oturduğundan bulunur, Sosyal Klipler'deki gibi) yumuşakça belirip kaybolan beyaz kenarlı bir kutuda, ya da hep sağda veya solda bir kutuda. Kutu, yazılar gibi saydam bir ProRes 4444 klibidir. Dikey bir belge ya da saydam bir logo gibi başka biçimdeki bir görsel, kendisinin bulanık ve karartılmış bir kopyası üstünde bütün olarak gösterilir. Klipler (`visual_01_….mp4`, H.264, videonun boyutunda ve kare hızında) videonun hemen üstündeki ize girer; isimler, gündem KJ'leri ve logo onların üstünde kalır. Kaba Kurgu ya da Yazılar yeniden çalışınca kalırlar, görseller yeniden yerleştirilince yalnızca onlar değişir. Video görüntüsü yeniden kodlanmaz: aynı ize olduğu gibi, başından ve sessiz, bir görselin süresince (kendisi daha kısaysa onun kadar) girer. Resim içinde resim ve PDF sayfaları henüz yapılmıyor.

## 09 Sosyal Klipler

Yatay bir videodan verdiğin zaman aralığını 1080x1920 dikey video olarak keser: bulanık arka plan üstünde konuşmacı kadrajı, üstte kısa bir yazı ve iki satıra kadar başlık. Çok Kamera Kurgusu Kaba Kurgu çizelgesine öteki kameraları yerleştirmişse, dikey kadraj onların gösterildiği anlarda o kameralardan, en büyük yüzün çevresinden alınır; yakın çekimler net kalır. İsteğe bağlı olarak altyazı ve 2,5 saniyelik bir giriş kapağı ekler: klibin en iyi karesi (net, konuşanın gözleri açık; Yayın'ın kareleri seçtiği gibi seçilir), klipte en çok konuşanın çevresinden dikey kesilir, alta doğru kanalın rengine kararır, üst yazıyla başlık da altta durur. Ses yüksekliği sosyal medya düzeyine (-14 LUFS) getirilir.

Altyazı için İlk Analiz'in metni kullanılır; analiz yoksa seçilen aralık o an yazıya dökülür. Altyazı videoya gömülür ve sonradan düzeltilemez; önce metni düzelt.

**Kaba Kurgu'yu uygulama.** Videonun Kaba Kurgu çizelgesi varsa **Kaba Kurgu kesimlerini uygula** (varsayılan olarak açık), Kaba Kurgu'nun kestiği sessizlik, duraksama ve kırpılmış kısımları klipten de çıkarır; altyazı da buna uyar. Verdiğin zamanlar videodaki zamanlar olarak kalır; İçerik Analizi her sosyal klip adayı için bu zamanları yazar. Bir söyleşinin bir dakikalık aralığında 22 kesim klibi 11 saniye kısalttı. Her birleşimde ses 8 milisaniyede kısılıp açılır; böylece bir sesin ortasındaki kesim tıkırdamaz. Verdiğin başlangıç ve bitiş de Kaba Kurgu'daki kırpma zamanları gibi en yakın duraklamaya kaydırılır; kayıt penceresi kullanılan aralığı gösterir.

**İçerik Analizi'nin adayları.** İçerik Analizi üç-beş sosyal klip önerir ve her biri için üstüne yazılacak manşeti de yazar: klipte söylenen en çarpıcı söz, tırnak içinde, büyük harfle, iki satır. **Adayları al** onları bu sayfada listeler. Yapay zekâ aralığı yaklaşık yirmi saniyelik döküm satırlarından seçtiği için aralıklar önce dökümün tam cümlelerine oturtulur: başlangıç cümlesinin başına (en çok dört saniye geri) ya da bir sonraki cümleye, bitiş cümlesinin sonuna (en çok altı saniye ileri) ya da bir önceki cümlenin sonuna kayar. Yapılacakları işaretleyip Başlat'a bas: her biri kendi manşetiyle ve bu sayfadaki üst satır, kadraj ve eklerle sırayla `Klip 1 - <manşet>.mp4` adıyla üretilir. **Doldur** ise bir adayı kutulara koyar; aralığını ya da manşetini değiştirip tek başına üretmek için.

**Konuşanı izleme.** Dikey kadraj yan yana oturan iki kişiden birini gösterir; ortadan alınırsa ikisi de yarım kalır. **Konuşanı izle** işaretliyken kadraj, ikinci bir kameranın yapacağı gibi konuşan kişiye geçer: kimin ne zaman konuştuğu dökümden (her birinin kendi mikrofonu varsa iki mikrofondan, kelime kelime), kimin nerede oturduğu görüntüden alınır; konuşan, dinleyenden daha çok kıpırdar. Geçiş, yeni konuşan söze başlamadan çeyrek saniye önce yapılır; klibin başında ya da sonunda bir buçuk saniyeden kısa kalacak çekim yapılmaz. Görüntü kimin nerede oturduğunu göstermezse kaydırıcıdaki kadraj kullanılır ve kayıt penceresi bunu söyler. Döküm gerekir; tek geniş çekimde birlikte görünen iki kişi için yapılmıştır.

## 10 Yayın

YouTube Studio'nun istediği her şey, İçerik Analizi'nin metinlerinden (önce onu çalıştır):

- **Kapak görseli** (`<video>_thumbnail.jpg`, 1280x720 ve 2 MB'den küçük). Davar, İçerik Analizi'nin kapak için seçtiği anların ve her bölümle klibin başlangıcından biraz sonrasının çevresinde, bütün yüzlerin göründüğü, net ve gözlerin açık olduğu kıpırtısız kareler arar ve en iyi altısını gösterir; başka birine tıklamazsan en iyisi alınır. Yüzler YuNet (OpenCV Zoo, MIT lisansı) ile bulunur: ilk kullanımda bir kez indirilen ve parmak iziyle denetlenen 230 KB'lik bir model; o olmazsa kareler yüzlere bakılmadan seçilir. Yazı, İçerik Analizi'nin üç önerisinden biri ya da senin yazdığın, resmin alt kısmında, büyük harfle ve hiçbir yüzü kapatmayacağı yanda (gerekirse daha dar) durur; son satırı Yazılar sayfasında ayarlanan rengin bandı üstündedir, orada seçilen logo da üst köşeye gelir.
- **Yükleme sayfası** (`<video>_publish.txt`): seçtiğin başlık, olduğu gibi yapıştırılacak tek parça hâlinde bölümleriyle açıklama, etiketler, altyazı dosyasının ve kapak görselinin yeri. Metinler Kaba Kurgu çizelgesine göreyse altyazı da onunkidir. YouTube'un sınırlarına göre denetlenir: en çok 100 karakterlik başlık, `<` ya da `>` içermeyen en çok 5000 karakterlik açıklama, toplam en çok 500 karakterlik etiketler, ilki 0:00'da en az üç bölüm.

Hiçbir şey yüklenmez: bunun için bir Google hesabının anahtarı gerekirdi. İçerik Analizi artık üç kapak yazısı da ister; daha önce yazılmış metinlerde onların yerine bölümlerin ekran yazıları önerilir.

## Tam Süreç

İşaretlediğin iş akışlarını başında beklemene gerek kalmadan sırayla çalıştırır: videoyu seç, Başlat'a bas, döndüğünde zaman çizelgesi, YouTube metinleri, yazılar ve klipler hazır olsun. Her adım kendi sayfasındaki ayarları kullanır; onları orada bir kez ayarla, Davar hatırlar. Varsayılan olarak İlk Analiz, Kaba Kurgu, Çok Kamera Kurgusu, İçerik Analizi, Görsel Malzeme, Yazılar, Sosyal Klipler ve Yayın çalışır; Ses ve Görüntü de işaretlenebilir, o zaman sonraki adımlar onların yazdığı videoyla çalışır.

Çalışırken hiçbir şey sorulmaz:

- **Kaba Kurgu** yalnızca emin olduğu adayları keser; **Adayları kesmeden önce bana göster** işaretsizmiş gibi. Emin olmadıkları kalır; sonra Kaba Kurgu sayfasını açıp onlara bakabilirsin.
- **İçerik Analizi** kuruluysa Claude Code'a ya da Codex'e sorar. İkisi de yoksa istem yalnızca kopyalanır; bu durumda Yazılar bölüm, Sosyal Klipler aday bulamaz.
- **Çok Kamera Kurgusu** bu video için sayfasında ayarlanan öteki kameraları yerleştirir; hiç yoksa atlanır.
- **Görsel Malzeme** ilk seferde önerileri Claude Code'a ya da Codex'e sorar ve klasörüne konmuş görselleri yerleştirir; ikisi de yoksa atlanır.
- **Yazılar** sayfasına yazılan isimleri üretir, İçerik Analizi'nin az önce yazdığı bölümleri gündem KJ'si olarak alır (orada **Gündem KJ'leri** işaretliyse) ve logoyu köşesine koyar.
- **Sosyal Klipler** İçerik Analizi'nin tüm adaylarını, sayfasındaki üst satır, kadraj ve eklerle üretir.
- **Yayın** kapak görselini en iyi kareye, önerilen ilk yazıyla çizer ve yükleme sayfasını önerilen ilk başlıkla yazar; sonra sayfasında başkalarını seçip Başlat'a yeniden basabilirsin.

Çalışamayan bir adım (henüz döküm yok, sayfasında bir şey ayarlanmamış) atlanır, ötekiler devam eder. Ses, Görüntü ya da İlk Analiz başarısız olursa geri kalanlar durur, çünkü onun ürettiğiyle çalışırlar. **Bu adımdan sonra dur**, süreci o an çalışan adım bitince bitirir. Her adımın durumu yanında görünür, kayıt penceresi her birinin ne yaptığını tutar ve sonunda bir özet gelir.

## Sınırlar

- Varsayılan olarak yalnızca en az 0,3 saniye süren, net duraksamalar kesilir. Daha kısaları, metin de aynı yerde duymuşsa öneri olarak gelir.
- Dolgu kelimelerinin zamanı yazıya dökmeden gelir ve yaklaşıktır; kesmeden önce "Kesilmiş halini dinle" ile denetle.
- Arka planı gürültülü kayıtlarda (sokak, rüzgâr, müzik) sessizlik ayrımı zayıflar. Davar bu durumda uyarır.
- Kare hızı değişken kayıtlarda (bazı telefon ve ekran kayıtları) Resolve'da kesim yerleri kayabilir. Davar bu durumda uyarır.
- Konuşmacıları ayırt etme, birbirinden belirgin biçimde farklı seslerde çalışır. Benzer iki ses, aynı anda konuşan kişiler ya da konuşmanın altındaki müzik bir adı yanlış yere koyabilir; kayıt bölümü her yerdeki sözleri gösterir, oradan denetleyebilirsin.
- Kesimler otomatiktir; yayınlamadan önce izlemek senin işin.

## Geliştirme

Kod ve açıklamalar İngilizcedir. Hesap kısmı ve çevirilerin eksiksizliği yapay verilerle sınanır; ffmpeg ya da video gerekmez.

```bash
python -m unittest discover tests
```

Yeni iş akışı ya da yeni dil eklemek için [README.md](README.md) içindeki "Development" bölümüne bak.

## Değişiklikler

Her sürümde nelerin değiştiği [CHANGELOG.md](CHANGELOG.md) dosyasında (İngilizce).

## Lisans

[MIT](LICENSE)
