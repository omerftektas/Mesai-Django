# Doğrulama — 30 Ekim 2026

Proje Django 5.2.18, Python 3.14 ve ayrı PostgreSQL 18 test kümesiyle doğrulandı. SQLite geliştirme veritabanında da temel testler geçti. Var olan PostgreSQL hizmeti veya yayındaki Mesai Sites uygulaması değiştirilmedi.

## Otomatik testler

Toplam 30 test PostgreSQL üzerinde başarılı; SQLite üzerinde 29 başarılı, PostgreSQL’e özel eşzamanlılık testi atlandı.

Son düzenlemede temsilcinin tam yönetim yetkisi, çalışan yükümlülüğünün korunması, temsilci değişiminde eski yetkinin kaldırılması, ortak karar geçmişi, bilgi isteme/cevaplama/Osman’a aktarım ve tek tık günlük rapor ayrıca test edildi. Yeni beş menülü temsilci paneli ve ortak iş listesi tarayıcıda kontrol edildi; ekran görüntüsü deneme kayıtları içerir.

- Haftalık 450 / 1350 dakika hedefi ve öğle arasının dışarıda kalması.
- Başvuru ile onaylı mesainin ayrılması, çakışma ve kişi sınırı.
- İlk üç kısa gecikme, dördüncü kısa gecikme, 15 dakika üzeri gecikme.
- Ceza önerisinin onaydan önce borca eklenmemesi.
- Giriş/çıkıştan sonra yönetici onayıyla fiilî çalışma süresinin hesaplanması.
- QR doğrulaması ve tekrar girişin engellenmesi.
- Ayda iki değişiklik ve takvim ayı değişince hakkın yenilenmesi.
- Ekip başı / temsilci / ana yönetici yetkileri ve konu aktarma.
- Yeni istenen fotoğrafın eski fotoğrafla karşılanmaması.
- Çalışanlar arasında özel kayıt ve fotoğraf erişiminin engellenmesi.
- Gerçek CSRF denetimiyle giriş, çerez yenilenmesi, güvenli oturum davranışı.
- Şifre değişince diğer oturumların da geçersiz olması.
- Başarısız giriş denemelerinin sınırlandırılması.
- Gerçek görüntü çözümleme, JPEG'e dönüştürme ve uygunsuz dosya reddi.
- Eski PBKDF2 şifresinin korunarak aktarılması, tekrar aktarımın mükerrer kayıt yapmaması, dolu veritabanının üzerine yazılmaması.
- Fotoğraflı tam yedek geri yükleme ve arşivde yol aşımı girişiminin reddi.
- İki ayrı PostgreSQL bağlantısının aynı son boş yere eşzamanlı onayı: biri kabul edildi, diğeri engellendi.

## Diğer kontroller

- Django sistem kontrolü ve migration tutarlılık kontrolü.
- Üretim ayarlarıyla `check --deploy --fail-level ERROR`: hata yok. `security.W005` ve `security.W021`, alan adının bütün alt alanlarını ve preload kaydını peşinen etkinleştirmemek için bilinçli olarak kalan iki uyarıdır.
- Üretim modunda static dosyaları toplama ve sıkıştırma başarılı.
- Compose YAML yapısı doğrulandı; PostgreSQL ve uygulama servisinin dışarı açılmış portu yok. Yalnız Caddy 80/443 yayımlıyor.
- Arayüz Django geliştirme sunucusunda PostgreSQL ile açıldı; Django oturumu üzerinden yönetici girişi ve yönetim düzeni ekranı görüldü. Örnek ekran görüntüsü deneme verileri kullanır.

## Sınırlar

Bu bilgisayarda Docker motoru bulunmadığından container imajı build edilip çalıştırılmadı. Linux/Gunicorn/Caddy bileşiminin ve gerçek alan adı için TLS sertifikasının son kontrolü sunucuda yapılmalıdır. Python uygulaması, gerçek PostgreSQL işlemleri ve veritabanı migration'ları ayrıca çalıştırıldı.

Gerçek sunucu/alan adı henüz verilmedi; yeni sunucuya dağıtım ve canlı kayıt aktarımı yapılmadı. Çalışanların gerçek hesapları, oturumları, şifre özetleri ve yüklenmiş fotoğrafları proje ZIP'inde yoktur. Önceki PDF program arşivi seed dosyasında korunur. Eksik eski fotoğraf dosyaları aktarım sırasında ayrıca raporlanır.

Canlı program açık tarayıcıda üç saniyelik sorgularla yenilenir; kapalı telefona push bildirimi yoktur. Bir fotoğrafın sunucuya geliş saati doğrulanır, çekim anı kesin doğrulanmaz. Büyük kullanıcı sayısı veya uzun dönemli büyük veri için ayrıca yük/kapasite testi yapılmadı.


Okul işleyişi doğrulaması: tam haftalık hedef, iki gün şartı, öğle arası reddi, ders çakışması (başvuruda ve onayda), ders gizliliği, haftalık değişikliğin tek hak sayılması, değişmiş programa eski onayın reddi, kısmi zamanlı 20 / İŞKUR 60 dakika önerisi, dördüncü kısa gecikme, uzun gecikme, güncel kod olmadan çıkışın reddi, tam 20 dakikalık ceza planlaması ve 30 dakikalık QR döngüsü test edildi. Kiosk yanlış anahtarla reddedilir ve yalnız kod/geçerlilik döndürür. Tarayıcıda çalışan haftalık program gönderdi, temsilci onayladı; ders saatleri kaydedildi ve QR ekranı açıldı. Bunlar ayrı demo verileriyle yapıldı.

Mavi-beyaz arayüz: JavaScript sözdizimi kontrolü başarılı. Tarayıcıda iki güne tek tek saat eklenmesi, 7,5 saat toplamı, sayfalar arası taslağın korunması, onaya gönderim ve temsilcinin talebi görmesi doğrulandı. Çalışma tablosu masaüstünde ve 390 piksel telefon görünümünde incelendi; rapor ekranı açıldı. Bu kontroller ayrı demo kayıtlarıyla yapıldı.


Son doğrulama: PostgreSQL üzerinde 36 testin tamamı geçti. SQLite üzerinde 35 test başarılı, bir PostgreSQL eşzamanlılık testi atlandı. İki yöneticinin açıklamasız onay/reddi, açıklama sınırı ve saklanması, ortak bildirimlerin çalışanlardan gizlenmesi, kaldırılan üstlenme/aktarma işlemlerinin tüm roller için reddi ve fotoğraf şartının korunması test edildi. Tarayıcıda ayrı demo programı açıklamasız onaylandı, eski demo talebi açıklamasız reddedildi.


Kişisel kural güncellemesi: PostgreSQL üzerinde 43 test başarılı; SQLite üzerinde 42 başarılı ve bir PostgreSQL testi atlandı. Kullanıcıya özel hedef/gün/hak/ceza, diğer kullanıcıların etkilenmemesi, iki yöneticinin yetkisi, çalışanın kuralları değiştirememesi, bildirim ve ayar gizliliği, onayda yeniden kontrol, genel kurala dönüş, sınır denetimi, tutarların sonradan değişmemesi ve veritabanında kalıcılık doğrulandı. Tarayıcıda Osman ana ekranı sade olarak açıldı; temsilci düzeni korundu. Ayrı demo çalışanının 6 saat/4 değişiklik/30 dakika ayarları kaydedildi; diğer çalışanlar 7,5 saatte kaldı.


Temiz kurulum ve parola politikası: PostgreSQL üzerinde 45 test başarılı, SQLite üzerinde 44 başarılı / bir PostgreSQL testi atlandı. Kısa ve sayısal parolayla gerçek giriş, parolaların özet olarak tutulması ve boş parolanın reddi doğrulandı. Temiz yerel veritabanında tam dört hesap ve iki eşit yetkili yönetici var. Dört kullanıcı adıyla gerçek HTTP girişi kontrol edildi; tüm panel adreslerinin aynı kullanıcı kimliklerini ve ortak veritabanını kullandığı doğrulandı. Program, giriş/çıkış, talep ve ceza kayıtları boş. Eski veritabanları ve özel dosyalar arşivlendi; kayıt/fotoğraf yedekleri ayrıca alındı.


Talep karşılaştırma güncellemesi: PostgreSQL üzerinde 50 test başarılı, SQLite üzerinde 49 başarılı / bir PostgreSQL testi atlandı. Önceki/sonraki program kopyalarının korunması, iptal edilen eski mesainin karşılaştırmada kalması, istemcinin önceki programı uyduramaması ve eski taleplere onay sırasında kopya eklenmesi doğrulandı. JavaScript kontrolünde eklenen/kaldırılan/değişen/aynı gün sınıfları ve eksik geçmiş durumu doğrulandı. Tarayıcıda ayrı önizleme verileriyle masaüstü ve 390 piksel telefon görünümü incelendi, açıklamasız onay kaydedildi. Gerçek deneme kayıtları bu görsel kontrolde değiştirilmedi.



QR hesabı ve kamera güncellemesi: PostgreSQL üzerinde 56 testin tamamı geçti. SQLite üzerinde 55 test geçti, PostgreSQL eşzamanlılık testi atlandı. QR hesabının erişim sınırları, çalışan sayımından dışlanması, yedek aktarımı, temsilci yapılamaması, yalnız kendi onaylı mesaisine giriş/çıkış, süresi geçmiş QR reddi ve taramanın tek başına kayıt oluşturmaması doğrulandı. Gerçek üretilen QR görüntüsü yerel jsQR ile çözüldü; tarayıcıda fotoğraftan okuma akışı kontrol edildi. Fiziksel telefon kamerası ve gerçek HTTPS sunucusu üzerinde kamera henüz denenmedi. Kullanıcı deneme kayıtları sıfırlanmadı.


Son kapsamlı inceleme: 70 PostgreSQL testi başarılı; SQLite 65 başarılı / 5 atlandı. Güncel bulgular, yük ölçümleri, güvenlik güncellemesi ve kalan sınırlar INCELEME-RAPORU.md dosyasındadır. Önceki test adetleri tarihsel çalışmalardır.


## Kişiye ve haftaya özel ek seçim süresi

Aylık program değişikliği sayısı ilk programın son seçim tarihini uzatmaz. Osman veya temsilci Çalışanlar → çalışanın Kuralları → Bu hafta için ek seçim süresi ver bölümünde haftayı ve Türkiye saatine göre son zamanı seçer. Süre yalnız o kişi ve hafta için geçerlidir, kaldırılabilir; haftalık hedef, gün şartı, kapasite ve yönetici onayı devam eder. Onaya süresinde gönderilmiş program, ek süre dolduktan sonra da yönetici tarafından değerlendirilebilir. Yeni süre en fazla yedi gün ve çalışma haftası bitmeden olabilir.

Doğrulama: 76 PostgreSQL testi geçti; SQLite üzerinde 71 başarılı ve PostgreSQL gerektiren 5 test atlandı. Ek süre verme/kaldırma, bitiş, kişi/hafta kapsamı, yetki, kalıcılık, gizlilik ve saat kurallarının korunması test edildi.


## Kullanıcı kaydı ve ceza sadeleştirmesi — son güncelleme

Kullanıcı ad/soyad, kullanıcı adı/şifre, çalışma türü ve ekip ile kendi hesabını açar. Hesap hemen aktiftir; kullanıcı giriş yapmış olur. Kısmi zamanlı kayıt sabit 7,5 saat, İŞKUR varsayılan 22,5 saat ve kendi girdiği haftalık süreyle açılır. Kayıt, yönetici yetkisi veya temsilcilik vermez. İlk yönetici kurulmadan açık kayıt çalışmaz.

Haklar bitince veya kısa gecikme sınırı aşılınca tek tutar kullanılır: kısmi zamanlı 20, İŞKUR 60 dakika. Ayrı uzun gecikme cezası alanı kaldırıldı; eski ceza kayıtları yeniden hesaplanmadı. Kişisel tek ceza tutarı yönetici tarafından düzenlenebilir.

PostgreSQL üzerinde tam 84 test başarılı. Son düzenlemeden sonra kayıt / kişisel kural testleri ayrıca 15/15 başarılı; SQLite tam tur 79 başarılı, PostgreSQL gerektiren 5 test atlandı. Anında giriş, CSRF, ad/soyad doğrulama, benzersiz kullanıcı adı, kayıt hızı sınırı, yetki yükseltmenin engellenmesi, saatlerin kalıcılığı, kısmi zamanlı saatinin istemciden değiştirilememesi ve iki gecikme koşulunda aynı ceza tutarı doğrulandı. Tarayıcıda iki çalışma türünün kayıt alanları ve varsayılanları kontrol edildi; gerçek veritabanında deneme için ek kullanıcı açılmadı.


İŞKUR haftalık üst sınırı: 22,5 saat (1350 dakika). Kayıt ve yönetici kişisel kural ekranında bu değer aşılamaz. Eski içe aktarılan yüksek hedefler de yeni hesaplamalarda en fazla 1350 dakika olarak ele alınır; geçmiş mesai kayıtları yeniden yazılmaz. İlgili kayıt / kişisel kural / okul akışı 25 test başarılı.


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


## 2 Kasım 2026 — yayın ve bakım düzenlemeleri
- PostgreSQL 18: 126 test, tamamı başarılı.
- 20 eşzamanlı istemci, 160 istek, 0 hata (yerel test bilgisayarı; satın alınacak sunucu ölçümü değildir).
- Gerçek kayıt yedeği ayrı geçici veritabanına geri yüklendi ve kayıtlar karşılaştırıldı. Fotoğraflı geri yükleme ve değiştirilmiş yedeğin SHA256 ile reddi de test edildi.
- Üretim ayar kontrolü ve statik dosya hazırlığı başarılı; iki isteğe bağlı HSTS alt alan/preload uyarısı mevcut.
- Günlük doğrulanmış yedek, 30 günlük saklama, Windows dış kopya, hata/kesinti uyarısı, sürüm geri dönüş betikleri eklendi. Shell betiklerinin sözdizimi Git Bash ile kontrol edildi; Docker olmadığı için Linux/Docker üzerinde çalıştırılmadı.
- 8000/8002/8003 panelleri HTTP sağlık kontrolünden geçti; hareket geçmişi betiği servis ediliyor.
- Arayüz kontrol yardımcısı bağlantı kuramadı (native pipe unavailable). Mobil CSS ve betik sözdizimi kontrol edildi; görsel tarayıcı denemesi ve fiziksel Android/iPhone QR kontrolü yapılmadı.
- Canlı sunucu/alan adı, dış yedek konumu ve SMTP alıcısı belirlenince zamanlanmış işler etkinleştirilmeli. prepare_live komutu hazır; yerel deneme şifreleri değiştirilmedi.
