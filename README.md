# Oddscope | Futbol oran analizi ve İddaa bülteni

**Bugünkü maçın oranları geçmişte hangi skorlarla sonuçlandı?** Oddscope ile bültende bir maç seçin, benzer oranları filtreleyin ve ilk yarı ile maç sonu sonuçlarını karşılaştırın.

**[Android APK indir](https://oddscope-feed.ramazanuzun1994.workers.dev/indir)** · **[Windows kurulumu](https://retronyym.github.io/oddscope-futbol/#kurulum)** · [Yıllara göre arşiv](https://retronyym.github.io/oddscope-futbol/arsiv.html) · [Analiz yöntemi](https://retronyym.github.io/oddscope-futbol/yontem.html)

## 2000–2026 futbol oran arşivi

| Dönem | Maç kaydı | Oran |
| --- | ---: | ---: |
| 28 Temmuz 2000 – 18 Aralık 2026 | **307.172** | **4.073.620** |

18 Aralık 2026 sayımında skoru ve üç maç sonucu oranı bulunan kayıtlar esas alındı. Lig ve bahis türü kapsamı yıla göre değişir. Aynı maç farklı adlarla kaydedilmiş olabilir. Ham arşiv indirilen paketlere dahil değildir. Mobil karşılaştırmalar sınırlı bir örneklem kullanır. Windows sürümünde kapsam bilgisayara yüklenen verilere bağlıdır.

### Benzer oranlı maçlarda ev sahibi ne sıklıkla kazandı?

MS 1 oranı 1,80–1,90, beraberlik 3,30–3,60 ve MS 2 oranı 3,70–4,20 aralığında olan 2.463 kaydın 1.251’inde ev sahibi kazandı (%50,8). 650 maç berabere bitti, 562 maçı deplasman takımı kazandı. Bu yüzdeler geçmiş sonuçları özetler. Yeni maçın sonucunu garanti etmez.

[Örnek filtreyi ve yıllık dağılımı inceleyin](https://retronyym.github.io/oddscope-futbol/arsiv.html#ornek)

## Ekran görüntüleri

Oddscope masaüstü uygulamasından 12 Aralık 2026 tarihinde alınan görüntüler. Tam boy görmek için görsele tıklayın.

### Futbol bülteni

Günlük maç kartları, filtreler ve seçilen maçın oranları aynı masaüstü penceresindedir.

[![Oddscope Pro masaüstü bülteni ve oran grafiği](docs/ekranlar/futbol-bulteni.png)](docs/ekranlar/futbol-bulteni.png)

### Yüksek oranlar

İY/MS 2/1 filtresiyle bülten oranını, isabet sayısını ve örnek büyüklüğünü karşılaştırabilirsiniz. Seçili Utrecht – Fortuna Sittard satırının açıklaması listenin altındadır.

[![2/1 filtresinde maçlar ve seçili maçın geçmiş oran açıklaması](docs/ekranlar/yuksek-oranlar.png)](docs/ekranlar/yuksek-oranlar.png)

### Günün kuponları

Çok yüksek risk filtresinde kuponlar üstte, seçilen kuponun maçları, oranları ve sonuç durumları altta görünür.

[![Çok yüksek riskli kuponlar ve seçilen kuponun iki maçı](docs/ekranlar/gunun-kuponlari.png)](docs/ekranlar/gunun-kuponlari.png)

## Oddscope Pro

Oddscope Pro doğrudan masaüstünde açılır. Bülten kartlarını kullanarak bugünkü maçları, canlı skorları, yarının programını ve takip listenizi açabilirsiniz. Seçilen maçın sağ panelindeki **Modeller** sekmesinden model dağılımlarına ve birlikte görülme oranlarına ulaşabilirsiniz. F11 tam ekranı açar. Esc tam ekrandan çıkar.

- Maç satırından fiyat grafiğine, arşivdeki maçlara, k-NN, Poisson ve Dixon-Coles karşılaştırmasına ulaşabilirsiniz. Poisson modeli benzer oranlı örneklerin ortalama gollerini kullanır. Dixon-Coles düşük skorlara düzeltme uygular. Wilson aralığı örnek sıklığının belirsizliğini gösterir.
- Geçmiş test seçili tarihteki son 100 uygun arşiv kaydını, her biri için önceki maçlarla değerlendirir. Arşivler arasında isim farklılıkları ve mükerrer maçlar olabilir. Fiyatların kaydedildiği anlar değişebilir.
- Kadro ve olaylar sekmesinde ESPN kapsamına göre maç istatistikleri ve kadrolar bulunur. Büro karşılaştırması BSD'nin tek maçlık açık akışını kullanır.
- AI raporlarında tarih, arşivdeki lig ve model filtreleri ile CSV ve PDF çıktısı bulunur. Veri merkezi bölümünden çevrimdışı mobil bülten ve veritabanı yedeği oluşturabilirsiniz.
- Geri yüklemek için uygulama kapalıyken `py -3 pro.py --restore "data/yedekler/YEDEK.db"` komutunda kendi yedek dosyanızı belirtin. Mevcut veritabanı önce otomatik yedeklenir.

## Çalıştırma

Windows üzerinde Python 3.10+ ve Tk gerekir.

```bat
py -3 -m pip install -r requirements.txt
py -3 main.py
```

**Futbol Bülteni** kaynağın yayımladığı tarihleri birleştirir. Takım, lig, maç kodu, tarih, market, seçim ve oran aralığıyla filtreleyebilirsiniz. Bir karşılaşma seçildiğinde sağ panelde kaynağın sunduğu açılış ve güncel oranlar görünür.

**Canlı Skor** ekranı açıkken 60 saniyede bir yenilenir. Başlama saatleri Türkiye saatidir. Oynanan maçlar üstte yer alır. Bülten açıkken beş dakikada bir yenilenir. Kaynak erişilemezse son alınan veri ve bağlantı durumu gösterilir.

**AI Raporları** maç öncesi kaydedilmiş model tahminlerini izler. MacSonuclari1 maçları için yeterli veri varsa benzer oranlı 60 geçmiş maçtan yerel k-NN tahmini üretilir. Diğer modellerin adı rapor satırında gösterilir. **Spor Toto** son programdaki tahminleri bir araya getirir. İsabet yüzdesi yalnızca kesin sonucu eşleştirilmiş maçlardan hesaplanır.

Uygulama açıkken raporlar saatlik güncellenir. Bağımsız güncellemek için `py -3 forecasts.py` kullanılabilir. Yerel SQLite kayıtları `data/oranlar.db`, gün bazındaki HTML yayınları `data/raporlar/` içindedir.


## Bülten ve analiz araçları

Bugün, Yarın ve Canlı düğmeleri görünümü değiştirir. Başlıklar tabloyu sıralar. Lig, takım ve MS oranı hücrelerine çift tıklayarak filtre uygulayabilirsiniz. İzle / bırak maçları takip listenize ekler. Veri kapsamı ekranı, akış ve lig bazında maç sayısını ve eksik MS oranlarını gösterir.

Filtrelerim ekranında bültendeki oran koşulunu ekleyin. Bir sonraki marketi seçerek koşulları birleştirebilir, isimle kaydedebilir, bugünkü bülteni tarayabilir veya arşiv sonuçlarıyla geçmiş test yapabilirsiniz. Geçmiş test, arşivdeki son oranları kullanır.

Oran analizi penceresinde seçili oranı notla kaydedebilir veya eşiğe ulaşınca uygulamadaki Oran uyarıları listesine düşen bir uyarı kurabilirsiniz. Uyarılar bülten yenilendikçe değerlendirilir. Benzer maçlar, saha formu, ikili rekabet ve zaman damgalı oran değişimleri ayrı sekmelerdedir. Oran kayıtlarım, desteklenen marketlerde sonucu ve dönem isabetini gösterir. Tabloların sağ tık menüsünden görünen satırları CSV olarak kaydedebilirsiniz.

Büro arşivi ekranında bir lig ve sezon seçip Arşivi getir düğmesine basın. Seçilen büronun ilk kayıt ve kapanış oranlarını inceleyebilirsiniz. Verisi bulunan sezon ve bürolar kaynağa bağlıdır.

AI Raporları ekranı gün, son 30 gün ve modele göre süzülebilir. Yeni yerel k-NN tahminlerinin 60 örnek maçı saklanır. Spor Toto sekmesi son programın sonuçlanan ve doğru bilinen maçlarını gösterir.

Çevrimdışı arayüz ve hesap testleri için `python -m unittest -v test_football_desk` komutunu çalıştırın.


## Günün kuponları ve tutanlar

Bültenin üstündeki **Maç filtreleri** panelinde lig, durum, gün, takım ve oran aralığı seçilebilir. **Koşul ekle** birden fazla oran şartını birleştirir.

**Günün kuponları**, aynı gün başlayacak maçları model olasılığına göre sıralar. Son bir saat içinde gözlenmiş bülten oranları ve maç öncesi tahminleri bulunan karşılaşmalardan iki maçlık ve üç maçlık ayrı kuponlar oluşturur. Yeterli maç varsa bülten ve rapor güncellemelerinde otomatik kaydedilir. Haftalık Spor Toto için ilk başlama saatinden önce 15 tahminin tamamı gerekir. Kupon seçimi, tahmin ve oran kayıt anında sabitlenir. **Tutanlar** tüm günlerdeki isabetli seçimleri kuponun kalan maçlarından bağımsız gösterir. Her maç ve seçim için tek satırda kaynakları, varsa oranı, tahmin yüzdesini ve sonucu görebilirsiniz. Yüksek oranlar ekranındaki maç öncesi adaylar ayrı etiketlenir. **Tutan kuponlar** bölümünde tüm kuponun sonucu esas alınır. Spor Toto için 15 doğru gerekir. İddaa'da iade edilen ayaklar değerlendirme dışında kalır.

**Skor ve İY/MS** seçili maçın skor ve ilk yarı/maç sonucu dağılımlarını açar. Model, marjı arındırılmış MS oranları benzer olan bitmiş maçlardan en yakın 120 örneği kullanır. Her bahis türü için en az 30 örnek gerekir. Yüzdeler geçmiş sonuç sıklığıdır. Yüksek oran filtresi, kaynağın sunduğu 3,00, 5,00 veya 10,00 ve üzeri oranları gösterir.


**Yüksek riskli kuponlar** bölümünde iki ayrı maçtan skor ikilisi, İY/MS ikilisi ve karma ikili önerilir. Her ayak için en az 3,00 oran gerekir. Uygun seçimler benzer maçlardaki görülme yüzdesine göre sıralanır. Yüzdenin yanında örnek sayısı bulunur. Günün kuponları ekranındaki Göster alanından Yüksek risk seçilebilir. Kuponlar kişisel takibe yalnızca Takibe al düğmesine basıldığında eklenir. Kesin devre skoru eksikse İY/MS sonucu beklemede kalır.


## Maç merkezi ve ligler

Seçili maçın sağ panelindeki **Maç merkezi** sekmesinde ev sahibi, deplasman takımı veya lig takip edilebilir. İzlediklerim filtresi bireysel maçları ve favorilerle eşleşen bülten maçlarını listeler. Uygulama açıkken takip edilen karşılaşmalardaki skor değişiklikleri, skor düzeltmeleri ve maç durumu geçişleri için uygulama içi bildirim gösterilir. Olay zamanı kaynağın gözlem zamanıdır. Devre skoru varsa ilk yarı ve normal sürenin ikinci yarısı ayrı gösterilir.

**Arşiv ve veriler → Takip bildirimleri** son 300 bildirimi açar. **Lig puan durumu** altı lig için ESPN tablosunu getirir ve son başarılı kaydı çevrimdışı saklar.


## Oran radarı

Sol menüdeki Oran radarı, dört ayrı görünüm sunar. **Canlı büro oranları** BSD'nin açık yayınıdır (aynı anda bir maç, market başına en fazla sekiz büro). Dakika, market, büro, seçim, oran aralığı ve ilk fiyata göre yükseliş/düşüş birlikte filtrelenebilir. En iyi oran yalnız aynı maç, market, çizgi ve seçimde karşılaştırılır. Pencere açıkken bu akış 30 saniyede bir yenilenir. **Bülten hareketleri** MacSonuclari1 maç öncesi oranlarını tarar. **Canlı maç çizgileri** TotalCorner'ın halka açık tablosundaki skor, dakika, handikap, gol ve korner çizgilerini gösterir. Çizgiler ondalık bahis fiyatı değildir. **Büro kataloğu** OranMerkezi'nin halka açık büro seçim menüsünden alınır. Kaynak saati veya son alım zamanı ekranda gösterilir.

Büro arşivinde seçilen sezon ve ligde fiyatı bulunan bürolar listelenir. Sezonun tüm liglerini getir düğmesi 12 ligin CSV dosyalarını yerel arşive alır. Kaynaklar: [BSD açık canlı yayın](https://sports.bzzoiro.com/odds-pro/live-example/), [TotalCorner](https://www.totalcorner.com/match/today), [OranMerkezi](https://www.oranmerkezi.com/index.php/giris/bookmakerorananalizi/futbol.html), [Football-Data alan açıklamaları](https://www.football-data.co.uk/notes.txt).

## Club Football 2000–2025 · Masaüstü entegrasyonu

Yeni **Club Football arşivi** sayfası ana masaüstü menüsünde yer alır. Veri
merkezinden arşivin durumunu görün, **GitHub arşivini indir / yükle** ile ilk
yüklemeyi başlatın veya aynı iki CSV'yi yerel dosya olarak seçin.
Windows'ta ilk yükleme ve ardından programı açmak için `club_arsiv_yukle.bat`
dosyasını da kullanabilirsiniz. İndirme yaklaşık 53,5 MB; sonrasında arşiv
çevrimdışı `data/club_football.db` dosyasından sorgulanır.

Doğrulanan sabit kaynak sürümünün tam aktarımı: **230.554 maç, 245.033 Elo
kaydı, 38 lig** (28.07.2000–01.06.2025); üç geçersiz maç satırı atlandı.
227.518 maçın üç Bet365 MS oranı, 175.976 maçın geçerli devre skoru vardır.

- Ana masaüstü sayfasında lig, tarih, takım/rakip, MS ve Bet365 oranıyla filtreleme;
  skor, devre, form, şut, isabetli şut, faul, kart, korner, Elo, handikap ve kaynak
  küme alanlarının tamamı maç detayında; Elo geçmişi ayrı sekmede.
- Bülten sağ panelinde **Arşiv**: son beş maç, ikili rekabet ve tarih belirtilmiş
  Elo görüntüleri. **Oran analizi → Club geçmişi** sekmesi ile aynı verilere erişim.
- **Modeller** kaynağında `Club Football 2000–2025` seçilebilir: geçmiş Bet365
  marjsız 1-X-2 vektörlerine göre en yakın 120 bitmiş maçtan k-NN, Poisson,
  Dixon-Coles, skor/İY-MS sıklığı ve diğer model istatistikleri. Mevcut veri
  kaynağı ayrı kalır; yeni kaynak otomatik İddaa tahminlerini veya kuponları değiştirmez.
- **Geçmiş test** ekranında Club Football kaynak seçimi: son 100 uygun maça
  önceki günlerden kronolojik değerlendirme. Yeni veri mevcut arşivle birleştirilmez;
  böylece aynı karşılaşmanın iki kaynaktan sayılması engellenir.
- Arşiv `data/oranlar.db` dosyasından ayrıdır. Yükleme atomiktir; geçersiz
  satırlar atlanır, eksik alanlar NULL olarak saklanır ve hata durumunda önceki arşiv korunur.
  Ham CSV'ler repoya eklenmez. Mevcut yedekleme `oranlar.db` içindir; Club Football
  arşivini tekrar indirebilir veya kendi `club_football.db` dosyanızı program kapalıyken yedekleyebilirsiniz.
  Tarihsel Elo, güncel güç puanı değildir. Takım isimleri yalnızca belirgin kaynak
  yazımı eşleştiğinde gösterilir; farklı adları tam arşivden manuel sorgulayın.

Komut satırı: `py -3 club_archive.py --download`,
`py -3 club_archive.py --csv Matches.csv EloRatings.csv`, `py -3 club_archive.py --status`.

Kaynak: [Club Football Match Data (2000–2025)](https://github.com/edreinoso/Club-Football-Match-Data-2000-2025),
sabit revizyon `576752dc48b0d81c9beb59fec27f8cf281647d24` (Git blob SHA ve dosya boyutu doğrulanır).
Gábor, A. (2025). *Club Football Match Data*,
[orijinal depo](https://github.com/xgabora/Club-Football-Match-Data-2000-2025/).
Maç ve oran verileri Football-Data.co.uk, Elo verileri ClubElo kaynaklıdır.
Kaynak [MIT lisansı](CLUB_FOOTBALL_LICENSE.txt).

Çevrimdışı yeni entegrasyon ve model testleri:
`py -3 -m unittest -v test_club_archive test_club_desktop_models`.
