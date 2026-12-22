"""Sentetik Türkçe eğitim veri seti.

Gerçek vatandaş verisi DEĞİLDİR; demo amaçlı elle yazılmış örnek cümlelerdir.
6 birim x 22 örnek = 132 dengeli örnek. Her örnek (metin, birim kodu, öncelik) içerir.
Bazı örnekler bilerek "kafa karıştırıcı" seçildi (ör. "parktaki kablosuz internet" ->
BILGI_ISLEM, "parktaki çeşme" -> PARK_BAHCE) ki model yalnızca tek kelimeye bakmasın.
"""

from __future__ import annotations

from typing import NamedTuple


class TrainingSample(NamedTuple):
    text: str
    department: str
    priority: str


_RAW: dict[str, list[tuple[str, str]]] = {
    "KOSKI": [
        ("Sokağımızda ana su borusu patladı, cadde göle döndü", "URGENT"),
        ("İki gündür mahallemizde su kesik, hiçbir açıklama yapılmadı", "HIGH"),
        ("Musluktan gelen su bulanık ve kötü kokuyor", "HIGH"),
        ("Kanalizasyon taştı, pis su evlerin önüne akıyor", "URGENT"),
        ("Rögar kapağı yerinden çıkmış, sokakta açık bir çukur var", "URGENT"),
        ("Su sayacım hatalı okunuyor, fatura çok yüksek geldi", "LOW"),
        ("Su faturasındaki tüketim miktarına itiraz etmek istiyorum", "LOW"),
        ("Yağmur suyu ızgarası tıkalı, her yağmurda yol su altında kalıyor", "MEDIUM"),
        ("Binamızda su basıncı çok düşük, üst katlara su çıkmıyor", "MEDIUM"),
        ("Kaldırımın altından sürekli temiz su sızıyor, israf oluyor", "MEDIUM"),
        ("Bodrum katımızı kanalizasyon suyu bastı", "URGENT"),
        ("Su aboneliği işlemleri için hangi belgeler gerekli", "LOW"),
        ("Şebeke suyunda klor kokusu çok fazla", "MEDIUM"),
        ("Kanal hattı tıkandı, tuvaletler geri tepiyor", "HIGH"),
        ("Su kesintisi ne zaman bitecek, planlı kesinti duyurusu yapılmamış", "MEDIUM"),
        ("Mahallede içme suyu hattı arızalı, evlere su gelmiyor", "HIGH"),
        ("Su sayacı soğuktan dondu ve çatladı, değiştirilmesi gerekiyor", "MEDIUM"),
        ("Atık su arıtma tesisinden yoğun koku geliyor", "MEDIUM"),
        ("Yol çalışması sırasında su borusu kırıldı, su fışkırıyor", "URGENT"),
        ("Su vanası kapağı kırılmış, yayaların ayağı takılıyor", "MEDIUM"),
        ("Yeni taşındığım eve su aboneliği açtırmak istiyorum", "LOW"),
        ("Foseptik çukuru doldu, vidanjör talep ediyorum", "MEDIUM"),
    ],
    "ULASIM": [
        ("Otobüs her sabah yirmi dakika gecikiyor, işe geç kalıyoruz", "MEDIUM"),
        ("Durakta bekleyen yolcuları almadan geçen otobüs şoförünü şikayet ediyorum", "MEDIUM"),
        ("Kavşaktaki trafik lambası arızalı, sürekli kırmızı yanıyor", "HIGH"),
        ("Trafik ışıkları tamamen söndü, kavşakta kaza riski var", "URGENT"),
        ("Tramvay seferleri akşam saatlerinde çok seyrek", "LOW"),
        ("Okul önüne yaya geçidi ve hız kesici yapılmasını istiyoruz", "MEDIUM"),
        ("Otobüs durağının camı kırılmış, durak kullanılamıyor", "MEDIUM"),
        ("Toplu taşıma kartıma yüklediğim bakiye görünmüyor", "LOW"),
        ("Mahallemize yeni bir otobüs hattı açılması talebimiz var", "LOW"),
        ("Ana caddede büyük bir çukur var, araçlar zarar görüyor", "HIGH"),
        ("Asfalt bozuk, yolda derin çatlaklar oluştu", "MEDIUM"),
        ("Otobüs klimaları çalışmıyor, yolculuk çok sıcak geçiyor", "LOW"),
        ("Kavşakta trafik kazası oldu, yaralılar var ve yol kapandı", "URGENT"),
        ("Bisiklet yolunun üzerine araçlar park ediyor", "LOW"),
        ("Duraktaki elektronik bilgi ekranı otobüs saatlerini yanlış gösteriyor", "LOW"),
        ("Şoför otobüsü çok hızlı ve tehlikeli kullanıyor", "HIGH"),
        ("Tramvay hattında arıza nedeniyle seferler durdu", "HIGH"),
        ("Engelli rampası olmayan otobüsler hatta çalışıyor", "MEDIUM"),
        ("Otopark ücretleri çok yüksek, abonman seçeneği istiyoruz", "LOW"),
        ("Yön gösteren trafik levhası devrilmiş", "MEDIUM"),
        ("Servis araçları yolu kapatarak duruyor, trafik kilitleniyor", "MEDIUM"),
        ("Otobüs aktarma süresi çok kısa, ikinci otobüse yetişemiyoruz", "LOW"),
    ],
    "ZABITA": [
        ("Fırın ekmeği gramajın altında satıyor", "MEDIUM"),
        ("Kaldırımı işgal eden seyyar satıcılar yayaların geçişini engelliyor", "LOW"),
        ("Restoranın mutfağı çok kirli, hijyen denetimi istiyorum", "HIGH"),
        ("Market son kullanma tarihi geçmiş ürün satıyor", "HIGH"),
        ("Gece yarısı inşaatta çalışma yapılıyor, gürültüden uyuyamıyoruz", "MEDIUM"),
        ("Esnaf fiyat etiketi koymadan ürün satıyor", "LOW"),
        ("Ruhsatsız bir iş yeri mahallede faaliyet gösteriyor", "MEDIUM"),
        ("Dükkan önüne konan masalar kaldırımı tamamen kapatmış", "LOW"),
        ("Kaçak yapı inşa ediliyor, kontrol edilmesini rica ediyorum", "MEDIUM"),
        ("Dilenciler kavşakta araçların arasında dolaşıyor", "LOW"),
        ("Kasap etleri soğutucu dışında güneş altında satıyor", "HIGH"),
        ("Eğlence mekanından gece boyunca yüksek sesli müzik geliyor", "MEDIUM"),
        ("Taksici taksimetre açmadan fahiş ücret aldı", "MEDIUM"),
        ("Pazar yerinde tartılar hileli, eksik tartıyorlar", "MEDIUM"),
        ("Metruk binaya madde bağımlıları giriyor, çocuklar için tehlikeli", "HIGH"),
        ("İş yerinin tabelası yola taşmış ve düşmek üzere", "HIGH"),
        ("Apartman girişine izinsiz reklam panosu asıldı", "LOW"),
        ("Lokantada fiyat listesi asılı değil, hesapta fazla ücret istendi", "LOW"),
        ("Bayat ve küflü ürün satan bakkal hakkında şikayet", "HIGH"),
        ("Dükkan sahibi kaldırıma mal yığarak yolu daraltıyor", "LOW"),
        ("İnşaat alanının etrafında güvenlik bariyeri yok, yayalar tehlikede", "URGENT"),
        ("Metruk binanın duvarı yıkılmak üzere, can güvenliği riski var", "URGENT"),
    ],
    "CEVRE": [
        ("Çöpler üç gündür toplanmadı, sokak kokudan geçilmiyor", "HIGH"),
        ("Çöp konteynerleri taşmış, çöpler yerlere saçılmış", "MEDIUM"),
        ("Boş arsaya moloz ve hafriyat dökülüyor", "MEDIUM"),
        ("Fabrika bacasından yoğun siyah duman çıkıyor", "HIGH"),
        ("Sokakta ölü bir köpek var, kaldırılmasını istiyoruz", "HIGH"),
        ("Mahallemize geri dönüşüm kutusu konulmasını talep ediyoruz", "LOW"),
        ("Cadde süpürülmüyor, toz ve yaprak birikmiş", "LOW"),
        ("Dereye kimyasal atık boşaltıldığını gördüm", "URGENT"),
        ("Haşere ve sivrisinek ilaçlaması yapılmasını rica ediyoruz", "MEDIUM"),
        ("Çöp kamyonu sabaha karşı çok gürültülü çalışıyor", "LOW"),
        ("Mahallede fareler çoğaldı, ilaçlama gerekli", "MEDIUM"),
        ("Eski eşyaların alınması için hurda toplama talebi", "LOW"),
        ("Pazar yeri kurulduktan sonra çöpler temizlenmedi", "MEDIUM"),
        ("Atık yağ toplama noktası nerede bilgi almak istiyorum", "LOW"),
        ("Sokak hayvanları için mama ve su kabı konulmasını istiyoruz", "LOW"),
        ("Çöp konteynerinden alev çıkıyor, yangın büyüyebilir", "URGENT"),
        ("Tıbbi atıklar sokağa atılmış, yerde enjektörler var", "URGENT"),
        ("Hava kirliliği çok arttı, kömür sobası denetimi istiyoruz", "MEDIUM"),
        ("Çöp konteyneri kırık, kapağı kapanmıyor", "LOW"),
        ("Yaralı bir sokak köpeği kaldırımda yatıyor", "HIGH"),
        ("Kaldırımlara dökülen inşaat atıkları temizlenmedi", "MEDIUM"),
        ("Sokağımıza yeni çöp konteyneri konulmasını talep ediyoruz", "LOW"),
    ],
    "PARK_BAHCE": [
        ("Parktaki salıncak kırık, çocuklar yaralanabilir", "HIGH"),
        ("Fırtınada ağaç devrildi, yolu ve araçları kapattı", "URGENT"),
        ("Park çimleri uzun süredir biçilmedi", "LOW"),
        ("Ağaç dalları elektrik tellerine değiyor", "HIGH"),
        ("Parktaki aydınlatma çalışmıyor, akşamları zifiri karanlık", "MEDIUM"),
        ("Mahallemize yeni bir çocuk oyun parkı yapılmasını istiyoruz", "LOW"),
        ("Parktaki banklar kırılmış, oturulamıyor", "LOW"),
        ("Kurumuş ağaç her an çatıya düşebilir, budanmalı", "HIGH"),
        ("Refüjdeki çiçekler kurudu, sulama yapılmıyor", "LOW"),
        ("Parktaki spor aletlerinin vidaları çıkmış", "MEDIUM"),
        ("Mesire alanında piknik masaları yetersiz", "LOW"),
        ("Parktaki süs havuzu çok kirli ve yosun tutmuş", "MEDIUM"),
        ("Ağaç kökleri kaldırımı kaldırmış, yürümek zor", "MEDIUM"),
        ("Parkın etrafındaki çit yıkıldı, çocuklar yola çıkabiliyor", "HIGH"),
        ("Yeşil alana araçlar park ediyor, çimler zarar görüyor", "LOW"),
        ("Ağaçlarda tırtıl istilası var, ilaçlama gerekiyor", "MEDIUM"),
        ("Parktaki kaydırak kırıldı, sivri parçaları açıkta", "HIGH"),
        ("Park tuvaletleri kilitli, kullanılamıyor", "LOW"),
        ("Sokağımıza fidan dikilmesini istiyoruz", "LOW"),
        ("Rüzgarda kopan büyük dal yürüyüş yoluna düştü, biri yaralandı", "URGENT"),
        ("Parktaki çeşme bozuk, çocuklar su içemiyor", "LOW"),
        ("Budama sonrası kesilen dallar parktan toplanmadı", "LOW"),
    ],
    "BILGI_ISLEM": [
        ("Belediyenin web sitesi açılmıyor, online işlem yapamıyorum", "HIGH"),
        ("Mobil uygulamaya giriş yaparken sürekli hata veriyor", "MEDIUM"),
        ("E-belediye üzerinden borç ödeme sayfası çöktü", "HIGH"),
        ("Parktaki ücretsiz kablosuz internet çalışmıyor", "MEDIUM"),
        ("Online ödeme yaptım ama borcum hala sistemde görünüyor", "MEDIUM"),
        ("Şifremi unuttum, e-belediye hesabıma giremiyorum", "LOW"),
        ("Kişisel bilgilerimin web sitesinde herkese açık göründüğünü fark ettim", "URGENT"),
        ("Belediyeden geldiğini iddia eden sahte bir mesaj ve link aldım", "HIGH"),
        ("Mobil uygulamada talep takibi ekranı boş geliyor", "LOW"),
        ("Kent bilgi sistemindeki harita güncel değil", "LOW"),
        ("Belediye internet sitesindeki ihale duyuruları yüklenmiyor", "MEDIUM"),
        ("Online ödeme sırasında kredi kartımdan iki kez çekim yapıldı", "HIGH"),
        ("Uygulama güncellemesinden sonra bildirimler gelmiyor", "LOW"),
        ("Halk kütüphanesindeki bilgisayarlar çok yavaş ve virüslü", "MEDIUM"),
        ("E-posta ile gönderdiğim başvuruma sistemden yanıt gelmedi", "LOW"),
        ("Web sitesinde engelliler için erişilebilirlik seçenekleri yok", "LOW"),
        ("Online randevu sistemi saat seçimine izin vermiyor", "MEDIUM"),
        ("Sistemde siber saldırı olduğuna dair uyarı ekranı görüyorum", "URGENT"),
        ("Belediye hizmet binasındaki internet bağlantısı sürekli kopuyor", "MEDIUM"),
        ("E-imza ile giriş yapılamıyor, sertifika hatası alıyorum", "MEDIUM"),
        ("Kent kartı başvurusunu internet sitesinden tamamlayamıyorum", "LOW"),
        ("Mobil uygulama konum iznini kapatınca sürekli kapanıyor", "LOW"),
    ],
}

TRAINING_SAMPLES: list[TrainingSample] = [
    TrainingSample(text, department, priority)
    for department, rows in _RAW.items()
    for text, priority in rows
]

DEPARTMENT_CODES: list[str] = list(_RAW.keys())
