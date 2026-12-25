# Proje inceleme ve doğrulama raporu

30 Ekim 2026 — Hikmet Tolunay MYO Mesai / Django

## Sonuç

PostgreSQL üzerinde 70 testin tamamı geçti. SQLite üzerinde 65 test geçti; PostgreSQL gerektiren dört eşzamanlılık ve bir yük testi atlandı. JavaScript sözdizimi ve yenileme akışı kontrolleri başarılı. Güncel sabitlenmiş Python paketlerinde pip-audit taramasında bilinen açık bulunmadı. Mevcut yerel kayıtlar korunmuştur.

## Bulunan ve düzeltilen noktalar

1. Her panel üç saniyede bir bütün geçmiş tablolarını okuyordu. Sürüm / hafta / kullanıcı / dakika bazlı değişiklik kontrolü eklendi. Değişmeyen yanıt tarihçe okumuyor ve yazma kilidi almıyor. Görünür sekme beş saniyede bir kontrol yapar; gizli sekme sorgulamayı durdurur, geri açıldığında günceller. İşlem sonrası hemen tam yenileme yapılır.
2. Tam tablo okumaları da merkezi yazma kilidini tutuyordu. PostgreSQL'de tutarlı REPEATABLE READ, READ ONLY işlemiyle paralel okunuyor. Yazmalar merkezi kilidi korur; son kapasite, giriş ve onay çakışmaları bu kilitle korunur. Panel için geçmişin yalnız son 300 denetim kaydı okunur; tam yedek geçmişin tamamını içerir.
3. Değişen kayıtların tek tek kaydı toplu yazmaya dönüştürüldü; değişmeyen fotoğraf kayıtları yeniden yazılmıyor. Her okumada başlangıç dosyası ve yeni QR sırrı hazırlama kaldırıldı. Giriş olayları artık tam yedek kopyası üretmiyor; giriş denetim kaydı korunuyor.
4. Geçici şifre değiştirme zorunluluğundan önce çalışan bazı erken işlem dallarına erişebiliyordu. Bütün değişiklikler için ortak kontrol eklendi. Pasif kullanıcı işlemleri ve pasif hesap talebinin onaylanması engellendi; yönetici reddedebilir.
5. Yan yana beş dakikalık ceza aralıkları, 15 dakikalık normal aralıkla karşılaştırıldığında kapasiteyi gereksiz doldurabiliyordu. Gerçek eşzamanlı kişi sayısı kontrol ediliyor.
6. Hatalı yönetim JSON'u ve aşırı büyük istekler kontrollü hata döndürüyor. Aşırı büyük istekte HTML / sunucu hatası yerine JSON 413 yanıtı eklendi.
7. Pillow 12.3.0 taramasında 39 güvenlik bildirimi bulundu. Pillow 13.0.0'a güncellendi. Uygulama yalnız JPEG / PNG / WebP okuyucularını açıyor. Önceki dosya boyutu, çözünürlük sınırı, yeniden JPEG üretimi ve EXIF temizliği korundu. Her bildirimin bu uygulama yolundan kullanılabildiği iddia edilmiyor.
8. Ağ isteğine zaman aşımı, arka plandaki kontrol sırasında zorunlu yenilemeyi sıraya alma ve çıkış sonrası gecikmiş yanıtın eski hesabı geri göstermesini engelleme eklendi. CSV dışa aktarımında formül başlangıçları metin olarak kaçırılır. İki karakterlik kullanıcı adı arayüzle sunucuda eşitlendi.
9. Docker günlükleri servis başına 3 × 10 MB ile sınırlandı. Gunicorn erişim günlüğü sorgu parametrelerini yazmaz; eski QR ekran bağlantısının anahtarı günlüğe taşınmaz.

## Doğrulanan işlevler

- Gerçek oturum, CSRF, giriş denemesi sınırı, şifre değişince diğer oturumların kapanması; çalışan / temsilci / ana yönetici / QR hesabı ayrımı.
- Haftalık tam hedef, en az gün, öğle arası, tatil ve kapasite sınırı; kişisel kural mirası; aylık değişiklik hakkı ve eski plan korunması.
- İlk üç kısa gecikme, dördüncü kısa gecikme, uzun gecikme; kısmi zamanlı ve İŞKUR cezaları, yönetici onayından önce ceza borcu oluşmaması.
- QR geçerliliği ve 30 dakikalık döngü; yalnız kendi onaylı mesaisine giriş / çıkış; taramanın onaydan önce kayıt yaratmaması; aynı girişin iki kez oluşmaması.
- İki yönetici aynı cezayı onayladığında tek ceza; iki onay son ekip kapasitesini doldurduğunda tek kabul.
- Onaylı fiili çalışma kredisi, özel durum fotoğraf şartı, özel fotoğraf erişimi / dönüşümü, günlük ekip raporu ve dış görev.
- Program talebinde önceki / sonraki kopyaları, eklenen / değişen / kaldırılan saatler; eski talepte eksik geçmişin açıkça belirtilmesi.
- Yedek ve fotoğraf aktarımı, boş sisteme geri yükleme, dolu sistemin üzerine yazmanın ve arşiv yol kaçışının reddi.
- Üretim Django güvenlik kontrolü hata vermedi; statik dosyalar toplandı ve sıkıştırıldı. Tüm alt alan adları için HSTS ve preload peşinen açılmadığı için W005 / W021 uyarıları bilinçli kalır.
- Tarayıcıda temsilci ortak tablo / raporlar ve çalışan haftalık program / QR ekranları açıldı. Mevcut Duygu kişisel 8 saat / 5 değişiklik ayarı dahil kurallar değiştirilmedi.

## Yerel eşzamanlı yük ölçümü

30 hesap; 20 paralel oturum; 696 geçmiş mesai aralığı, 348 geçmiş talep, 3.000 denetim olayı. 40 tam veri + 120 değişiklik kontrolü = 160 istek, sıfır hata.

| Ölçüm | Ortanca | %95 | En yüksek |
|---|---:|---:|---:|
| Tam veri | 757.4 ms | 1016.7 ms | 1145.2 ms |
| Değişmeyen veri kontrolü | 111.6 ms | 203.9 ms | 242.7 ms |

Değişmeyen yanıt en fazla 101 bayt. Aynı veriyle önceki kilitli okuma yaklaşımında tam yanıt ortancası 1.955,1 ms olarak ölçüldü.

Bu test Windows bilgisayarda Django test istemcisi ve gerçek PostgreSQL ile yapıldı. İnternet gecikmesi, gerçek Gunicorn işçi sınırı ve 2 GB kiralık VPS donanımı bu ölçüme dahil değildir. Ölçüm satın alınacak sunucuda aynı hızın garantisi değildir.

## Kayıt koruma ve kalan sınırlar

İşlem öncesi tam kayıt / fotoğraf yedeği alındı. Sonrasında kullanıcılar, ekipler, mesailer, girişler, talepler, cezalar, konular, tatiller, kişisel kurallar, genel kurallar, yönetim dağılımı, bildirimler ve denetim geçmişi birebir karşılaştırıldı: değişiklik yok. Testler ayrı veritabanında çalıştı. Proje ZIP'ine canlı kayıtlar, özel fotoğraflar, parolalar veya .env eklenmedi.

Bu bilgisayarda Docker motoru olmadığından Linux imaj build / Compose çalıştırma testi henüz yapılamadı. Satın alınacak VPS'te kurulum, HTTPS, yedeklerin sunucu dışına kopyalanması, yeniden başlatma ve gerçek ağdan 20 eşzamanlı kullanıcı testi yapılmalıdır. Fiziksel telefon kamerası / izinleri henüz denenmedi; QR görüntüsünden çözümleme ve giriş-çıkış API akışı test edildi. Her tarayıcı, olası her saldırı, çok yıllık sınırsız veri veya sağlayıcı kesintisizliği için garanti verilmiyor.

Pillow sürüm notları: https://pillow.readthedocs.io/en/stable/releasenotes/13.0.0.html


## Kullanıcı kaydı ve ceza sadeleştirmesi — son güncelleme

Kullanıcı ad/soyad, kullanıcı adı/şifre, çalışma türü ve ekip ile kendi hesabını açar. Hesap hemen aktiftir; kullanıcı giriş yapmış olur. Kısmi zamanlı kayıt sabit 7,5 saat, İŞKUR varsayılan 22,5 saat ve kendi girdiği haftalık süreyle açılır. Kayıt, yönetici yetkisi veya temsilcilik vermez. İlk yönetici kurulmadan açık kayıt çalışmaz.

Haklar bitince veya kısa gecikme sınırı aşılınca tek tutar kullanılır: kısmi zamanlı 20, İŞKUR 60 dakika. Ayrı uzun gecikme cezası alanı kaldırıldı; eski ceza kayıtları yeniden hesaplanmadı. Kişisel tek ceza tutarı yönetici tarafından düzenlenebilir.

PostgreSQL üzerinde tam 84 test başarılı. Son düzenlemeden sonra kayıt / kişisel kural testleri ayrıca 15/15 başarılı; SQLite tam tur 79 başarılı, PostgreSQL gerektiren 5 test atlandı. Anında giriş, CSRF, ad/soyad doğrulama, benzersiz kullanıcı adı, kayıt hızı sınırı, yetki yükseltmenin engellenmesi, saatlerin kalıcılığı, kısmi zamanlı saatinin istemciden değiştirilememesi ve iki gecikme koşulunda aynı ceza tutarı doğrulandı. Tarayıcıda iki çalışma türünün kayıt alanları ve varsayılanları kontrol edildi; gerçek veritabanında deneme için ek kullanıcı açılmadı.


## Ceza planı, QR zorunluluğu ve bildirimler

Onaylı ceza borcu olan çalışan, kalan borcun tamamını onaylı ceza çalışma aralıklarına dağıtmadan yeni mesaiye giriş yapamaz. Bekleyen seçim veya geçmişte kaçırılmış saat yeterli sayılmaz. Normal çalışma hedefi ve ceza çalışması ayrı kalır. Açık mesainin çıkışı, yeni ceza eklenmesi nedeniyle kilitlenmez.

Ceza borcu varken giriş / çıkış yalnız QR okutma akışından yapılır. Genel kod zorunluluğu kapatılsa bile bu kural geçerlidir. Güncel kod yanında oturuma, kullanıcıya, işlem türüne ve seçilen mesaiye bağlı tek kullanımlık QR doğrulaması aranır. Elle kod yazma arayüzü bu durumda kaldırılır. Bu, kameradan fiziksel konum doğrulaması veya QR paylaşımının kesin önlenmesi anlamına gelmez. Yönetici unutulan kayıt düzeltmesi yetkisi korunur.

Ceza uyarısı çalışan ana sayfasında en üsttedir; kalan süre dakika / saat olarak okunur biçimde görünür. Ceza planlayıcısı haftalık programın en üstüne alınır ve borç varsa açık gelir. Sağ üstte herkesin bildirim düğmesi ve okunmamış sayısı bulunur. Giriş / çıkış, talepler, kararlar, ceza önerileri, hesap / ekip / kural değişimleri, ek süre ve fotoğraf işlemleri ilgili çalışana ve yönetim kuyruğuna bildirilir. Özel çalışan bildirimleri diğer çalışanlara açılmaz. Yönetim bildirimlerini Osman ve temsilci ayrı ayrı okur; birinin okuması diğerinin sayısını sıfırlamaz. Bildirim merkezi açıldığında yalnız gösterilen bildirimler okundu işaretlenir. Bildirimler uygulama içinde canlıdır; kapalı telefona push gönderimi yoktur.

Doğrulama: PostgreSQL tam tur 90/90 başarılı; SQLite 85 başarılı / PostgreSQL gerektiren 5 test atlandı. Son fotoğraf / bildirim ekleri sonrası ilgili 26 test ayrıca başarılı. QR doğrulamasını atlama, başka oturumdan kullanım, tekrar kullanım, süre aşımı, plansız ceza nedeniyle giriş reddi, açık çıkışın engellenmemesi, bildirim gizliliği ve bağımsız okunma durumu test edildi. 20 eşzamanlı panel / 160 istekte hata yok. Tarayıcıda ceza üst uyarısı, üste taşınan ceza formu, okunmamış rozeti ve okundu sonrası sayacın kalkması ayrı deneme verileriyle doğrulandı. Gerçek çalışanlara deneme cezası eklenmedi.


## Birleşik haftalık normal / ceza planlayıcısı

Haftalık programdaki Çalışma türü seçimiyle normal mesai veya ceza çalışması aynı gün / saat alanından eklenir. Alttaki ayrı ceza formu kaldırıldı. Ceza borcu sıfırken seçenek kapalıdır; sunucu da fazla / sıfır borçla ceza planlamasını reddeder. Ceza seçimleri 5 dakikalık adımlarla yapılır, normal haftalık hedefe eklenmez. Normal ve ceza taslakları ayrı saklanır. Ceza haftalık seçimleri tek penaltyPlan talebiyle yönetici onayına gider; başka haftalardaki rezervasyonlar, kapasite, çakışma ve değişiklik hakkı onay sırasında yeniden kontrol edilir. Kaçırılmış eski ceza saatleri yeniden planlanabilir; geçmiş mesai kayıtları silinmez.

Çalışma tablosu çalışan ve temsilcide Kendi programım seçili açılır; Ortak program ikinci seçenektir. Ana yönetici ortak tabloyu görür. Oturum değiştirildiğinde plan / filtre durumları sıfırlanır. Yönetici kendi programında başka çalışanın bekleyen talebini kendi taslağı olarak görmez.

Program ve ceza planı taleplerinde elle değişiklik açıklaması yazmak gerekmez. Sunucu, doğrulanmış önceki / istenen saatlerden eklenen ve kaldırılan aralıkları, haftayı ve toplam dakika değişimini üretir. İzin, düzeltme, ceza önerisi ve itiraz için bilinen tarih / giriş / çıkış / ceza bilgileri de otomatik özetlenir. Kullanıcının ek notu isteğe bağlıdır; sistem bilinmeyen özel durumun sebebini uydurmaz. Otomatik özet talepte saklanır ve yönetimin bildirim ayrıntısına eklenir. Program talepleri önceki / istenen tablosuyla incelenmeye devam eder.

Doğrulama: PostgreSQL tam tur 97/97 başarılı; SQLite 92 başarılı / PostgreSQL gerektiren 5 test atlandı. Yeni testler 5 saatlik cezanın çok güne dağıtılması, sıfır / fazla borç, tekrar talep, onayda değişen borç, ceza değişikliği hakkı, kaçırılan saatin yeniden planlanması ve açıklama olmadan otomatik bildirim ayrıntıları kapsamındadır. JavaScript kontrolü normal / ceza ayrımı, borç sıfırken kapanma, başka çalışanın bekleyen talebinin kullanılmaması, ayrı alt formun olmaması ve kendi tablo varsayılanını doğruladı. Tarayıcıda ayrı deneme verileriyle 300 dakika ceza iki güne eklenip tek talep gönderildi; yöneticiye otomatik tarih / saat / toplam bildirimi görüldü. Gerçek çalışan kayıtlarına deneme cezası veya programı eklenmedi.


## 31 Ekim 2026 — Haftalık program, telafi ve çalışan düzenleme

- Ana sayfadaki işlem kısayollarında yalnız Talep oluştur kaldı. Telafi düğmesi Haftalık programım sayfasının altındadır.
- Gelemeyeceğini bildirme ve aynı hafta / sonraki hafta telafi seçimi tek başvurudur. Mesai tablodan seçilebilir; önceki ve istenen program renkli tabloda görünür. Ekle düğmesi seçilen aralığı önizlemeye ekler; toplam eksik süreye tam eşit olmalıdır.
- Başvuru, gelemeyeceği aralığın başlangıcından en az 12 saat önce gönderilir. Yönetici daha sonra inceleyebilir. Önceden gönderilmiş talepler korunur. Onay olmadan program ve telafi borcu değişmez.
- Telafi normal hedeften ve cezadan ayrı + Telafi olarak izlenir. Eksik süre kaynak haftanın normal hedefinden düşer, aynı miktar telafi yükümlülüğüne aktarılır; çift borç oluşmaz. Onaylı giriş/çıkış çalışması telafi borcunu azaltır.
- Çalışanlar > Düzenle ekranı hesap, ekip, tür, haftalık süre, asgari gün, aylık değişiklik/gecikme hakları ve ceza süresini birlikte içerir. Kişiye özel kurallar için ayrı menü/düğme kaldırıldı. Ortak kuralları düzenle ayrı bağlantıdır.
- Düzenle ekranındaki varsayılan seçili izin kutusu, kaydedince bu hafta ve sonraki hafta için otomatik düzenleme izni verir. Değişiklik hakkı tükenmişse bir hak açılır. Ayrı tarihli ek seçim süresi formu kaldırıldı.
- Pazartesi ilk girişte programı devam ettirme / değiştirme ekranı açılır. Önceki haftayı kopyalama tam hafta doğrulamasından ve yönetici onayından geçer. Mevcut onaylı hafta devam tercihi ayrıca kaydedilir. Pazartesi ilk program gönderimi için cuma kapanışı engeli uygulanmaz. Sonraki günlerde genel süre veya yönetici izni gerekir.
- Raporlar bölümünde seçili hafta için programını yapan, eksik bırakan, yapmayan ve onay bekleyen çalışanlar görünür.
- QR ekranında tek QR okut düğmesi ve kamera akışı bulunur; fotoğraftan QR yükleme seçeneği kaldırıldı.
- Talep sahibi kendiliğinden kendi talebine yanıt veremez. Yönetici bilgi isterse bir yanıt verebilir. Onay/ret yalnız yöneticidedir.
- Talep oluştur > Unutulan giriş / çıkış bölümünde geçmiş onaylı mesaiye saat girilerek başvuru yapılabilir. Kayıt yalnız yönetici onayıyla oluşur; mevcut kayıtta Düzelt kullanılır. Çift başvuru ve çift giriş engellenir.
- Bütün ortak pencerelerde Kapat sağ üstte ve kaydırmada görünür kalır.

Doğrulama: PostgreSQL üzerinde 113/113 test başarılı. SQLite üzerinde 108 başarılı, PostgreSQL'e özel 5 test atlandı. 30 hesap / 20 eşzamanlı istemci / 160 istek yük kontrolünde hata yok. Bu ölçüm yerel bilgisayara aittir. JavaScript sözdizimi ve üretim dosyası hazırlığı kontrol edildi. Fiziksel kamera bu kontrolün kapsamında kullanılmadı.

Mevcut kullanıcı, çalışma, ceza ve talep kayıtları silinmedi. Dağıtım ZIP'i kişisel veritabanını, gizli anahtarları ve fotoğrafları içermez; bilgisayardaki var dizini korunmalıdır.

## 31 Ekim — Telafi normal hedefe eklenir (son kural)

Telafi nedeniyle normal haftalık hedef artık azaltılmaz. Kısmi zamanlı çalışan için 7,5 saat normal + seçilen haftaya eklenen telafi süresi gösterilir. İŞKUR normal hedefi de aynı şekilde korunur. Önceki açıklamalardaki "eksik süre normal hedeften düşer" davranışı bu değişiklikle kaldırılmıştır.

Onaylanan telafi aralıkları, çalışanın seçtiği aynı hafta veya takip eden haftadaki günlere otomatik kaydedilir. Haftalık programda normal saatlerin yanında + Telafi etiketiyle görünür; normal saat toplamına karıştırılmaz. Seçili haftanın telafi toplamı, ekranın başka bir haftada kalmış genel özetinden bağımsız hesaplanır. Eski onaylı telafiler de silinmeden bu hesapla gösterilir.

## Kalıcı telafi saat borcu sayacı

Onaylı eksik mesailer kalıcı telafi borcudur. Hafta ve ay değişince sıfırlanmaz. Programa saat eklemek veya bir haftayı kaçırmak borcu azaltmaz. Yalnız yönetici onaylı çalışılan telafi süresi düşer. Kaçırılan telafi yeniden planlanmamış sayılır ve sonraki programın normal hedefine zorunlu eklenir; aynı borç her hafta yeniden borçlandırılmaz. Gelecekte onaylı planı veya tamamlanmış ve çalışma onayı bekleyen kaydı bulunan süre ikinci kez programa ekletilmez. Çalışan ana sayfasında ve program toplamının altında küçük telafi saat borcu sayacı vardır; üstte büyük kutu kullanılmaz.
