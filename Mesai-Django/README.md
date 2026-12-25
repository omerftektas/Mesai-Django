# Mesai — Django sunucu projesi

Bu paket, önceki Mesai Ortak uygulamasının Python/Django sürümüdür. Mevcut telefon uyumlu arayüz korunur; sunucuda Node.js, Sites, Cloudflare D1/R2 veya ChatGPT oturumu gerekmez. Satın alacağınız Linux sunucuda kendi alan adınızla çalıştırılabilir. Mevcut yayındaki site bu dönüşüm sırasında değiştirilmedi.

## Kullanılan yapı

- Python 3.13 / Django 5.2.18 LTS; yerelde Python 3.14 ile de doğrulandı.
- Üretimde PostgreSQL; geliştirmede SQLite seçeneği.
- Django kullanıcı, şifre, oturum ve CSRF koruması. İlk yönetici komut satırından oluşturulur; çalışanlar kendi kayıtlarını oluşturabilir. Hazır yönetici şifresi yoktur.
- Kullanıcı, ekip, mesai, giriş/çıkış, talep, ceza, konu, fotoğraf, bildirim ve geçmiş için ayrı ORM tabloları. Değişken alanlar ve eski yedek uyumu JSON metadata alanlarıyla korunur.
- Son boş yere eşzamanlı iki onay gelirse PostgreSQL satır kilidiyle yalnızca biri kabul edilir. Merkezi kilit bu büyüklükteki iş yeri uygulaması için işlemleri sıraya alır; yüksek kullanıcı sayısı için yük testi ayrıca yapılmalıdır.
- Fotoğraflar özel dosya alanında tutulur; dosya isteğinde kullanıcı ve konu yetkisi yeniden kontrol edilir. `/media/` herkese açık sunulmaz. Sunucuda da gerçek resim doğrulaması, boyut sınırı ve EXIF temizliği uygulanır.
- Gunicorn, WhiteNoise, PostgreSQL ve Caddy için Docker Compose dosyaları. Alan adı ve bağlantı koşulları sağlandığında Caddy HTTPS sertifikasını yönetir.

## Hikmet Tolunay Meslek Yüksekokulu işleyişi

Sabah 08:45–12:30, öğleden sonra 13:30–17:15; kısmi zamanlı haftada 7,5 saat, İŞKUR haftada 22,5 saat. Normal ve ceza çalışması ayrı tutulur. Ayda iki onaylı program değişikliği; ayda üç kez en fazla 15 dakikalık gecikme hakkı; ilk üç kısa gecikme hakkı sonrasında kısmi zamanlı için 20 dakika, İŞKUR için 60 dakika; 15 dakikayı aşan gecikmede de kısmi zamanlı için 20, İŞKUR için 60 dakikalık **yönetici onayını bekleyen ceza önerisi**.

Osman Şimşek ve çalışan temsilcisi aynı yönetim yetkilerine sahiptir; ikisi de mesai ve ceza onaylayabilir. Talepler ortak yönetim listesine düşer; Osman veya temsilci doğrudan onaylar ya da reddeder. İşi üstlenme ve aktarma kaldırılmıştır. Temsilcinin çalışan olarak haftalık mesai yükümlülüğü devam eder. Günlük kısa ekip raporları, dış görev bildirimleri ve özel fotoğraf istekleri korunmuştur. Fotoğrafın sunucuya geliş saati kaydedilir; gerçek çekim anı veya konum kesin doğrulanmaz.

Yönetici paneli beş ana bölümden oluşur: Özet, Ortak takvim, İşler ve talepler, Çalışanlar ve ekipler, Raporlar. Ayarlar üstteki dişli simgesindedir. İşler ve talepler bölümünde onaylar, ekip raporları, dış görevler ve fotoğraflı konular tek listede takip edilir. Talepte Onayla / Reddet en üstte, isteğe bağlı açıklama altında görünür. Program değişiklikleri önceki / istenen / durum tablosuyla gösterilir. Normal günlük rapor tek tıkla gönderilebilir; sorun varsa açıklama gerekir. Çalışanların Bugün ekranında giriş/çıkış, haftalık saatler, kalan haklar ve talep kısayolları vardır.

İzin/rapor, özel durum, unutulan giriş/çıkış düzeltmesi, ceza itirazı, QR giriş kodu, ekip kişi sınırı, seçim son tarihi, PDF yazdırma, CSV, bildirim merkezi ve eski PDF arşivi vardır. Canlı görünüm görünür sayfada beş saniyede bir değişiklik kontrolü yapar; WebSocket veya kapalı telefona push bildirimi kullanılmaz.

## Windows'ta deneme

Python 3.13 veya 3.14 kurulu olmalı. ZIP'i çıkarın ve **BASLAT.cmd** dosyasını açın. İlk açılışta paketler internetten indirilir, tablolar oluşturulur ve ilk yönetici adı/kullanıcı adı/şifresi size sorulur. Şifre ekranda gösterilmez. Sonraki açılışlarda hesap yeniden oluşturulmaz.

Adres: `http://127.0.0.1:8000`. Bu pencere açık kaldığı sürece yerel deneme çalışır. Yerel başlangıç veritabanında gerçek kullanıcı, hazır şifre veya test hesabı yoktur. `seed/legacy.json` temiz başlangıç için boşaltılmıştır; eski PDF arşivi deneme öncesi yedeklerde korunur.

Elle çalıştırmak isterseniz:

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe manage.py migrate
.venv\Scripts\python.exe manage.py create_admin
.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000
```

`runserver` yalnızca geliştirme içindir. Telefonlardan her yerden kullanım için aşağıdaki üretim kurulumu gerekir.

## Satın alacağınız sunucuya kurulum

Docker Engine + Compose çalıştırabilen bir Linux sunucu ve bir alan adı/alt alan adı gerekir. Alan adının A kaydını sunucuya yönlendirin. AAAA kaydı varsa o da çalışan IPv6 adresine gitmeli. 80 ve 443 portları Caddy için erişilebilir olmalı. PostgreSQL ve Gunicorn portları Compose dosyasında internete açılmaz.

1. Sunucuya Docker Engine ve Compose kurun. Ubuntu için [Docker'ın resmî kurulumunu](https://docs.docker.com/engine/install/ubuntu/) kullanın.
2. Proje klasörünü örneğin `/opt/mesai` içine koyun. SSH bağlantısında bu klasöre geçin.
3. `.env` dosyasını aşağıdaki araçla oluşturun. Alan adını sorar, rastgele uygulama anahtarı ve veritabanı şifresini dosyaya yazar; mevcut dosyayı değiştirmez.

```sh
cd /opt/mesai
python3 deploy/init_env.py
docker compose up -d --build
docker compose logs --tail=100 web caddy
docker compose exec web python manage.py check --deploy --fail-level ERROR
```

4. **Eski kullanıcılarınız/kayıtlarınız varsa önce aşağıdaki aktarımı yapın.** Temiz başlayacaksanız ana yönetici hesabını oluşturun:

```sh
docker compose exec web python manage.py create_admin
```

5. `https://alan-adiniz` adresinden uygulamaya giriş yapın. **Çalışanlar** bölümünden hesapları, **Yönetim düzeni** bölümünden temsilci/ekip başlarını, **Kurallar ve ekipler** bölümünden kişi sınırlarını belirleyin. Geçici şifreler ilk girişte değiştirilir. İlk seçim son tarihi cuma 18:00 ve ekip maksimumları geçici başlangıç değerleridir.

Ana yönetici şifresi unutulursa sunucu yöneticisi etkileşimli sıfırlayabilir:

```sh
docker compose exec web python manage.py changepassword KULLANICI_ADI
```

Kaynakta gerçek `.env` bulunmaz. `.env.example` kopyasındaki örnek değerler üretim şifresi değildir. Üretilen `.env` dosyasını koruyun ve proje arşivini paylaşırken eklemeyin. Sunucu detayları ve alan adı henüz verilmediği için bu paket satın alınmış bir sunucuya kurulmadı; Docker imajları bu bilgisayarda çalıştırılmadı. Python uygulaması ve PostgreSQL işleyişi ayrı test ortamında doğrulandı.

Üretim ayarlarında `DEBUG=False`, alan adı kontrolü, HTTPS yönlendirmesi ve güvenli çerezler açıktır. Bütün alt alan adlarına HSTS uygulama ve tarayıcı preload kaydı varsayılan olarak kapalıdır; Django bu nedenle `security.W005` ve `security.W021` uyarılarını gösterebilir. Alan adınızın tamamı için karar vermeden bu iki ayarı açmayın. Bu, uygulamanın HTTPS kullanmasını engellemez.

## Eski kayıtları kaybetmeden geçiş

Mevcut sitenin **Yedekler** bölümünden en son JSON yedeğini indirin. Yerel Node sürümünü kullanıyorsanız yedeğin yanı sıra `data/photos` klasörünü alın. Sites sürümünün JSON yedeğinde fotoğrafların yalnızca kayıtları vardır; R2'deki asıl dosyalar ayrıca alınmalıdır. Bu paketin hazırlanması canlı kayıtlara erişim veya onları otomatik taşıma işlemi değildir.

Önce boş Django kurulumuna dosyayı kopyalayın. Gerçek kullanıcıları içeren eski yedeği **create_admin çalıştırmadan önce** aktarın:

```sh
docker compose cp /guvenli/yol/eski-yedek.json web:/app/var/eski-yedek.json
docker compose exec -u root web chown mesai:mesai /app/var/eski-yedek.json
docker compose exec -u root web chmod 600 /app/var/eski-yedek.json
docker compose exec web python manage.py import_legacy /app/var/eski-yedek.json --dry-run
docker compose exec web python manage.py import_legacy /app/var/eski-yedek.json
```

Bu işlem yalnızca boş veritabanına kayıt aktarır; dolu kayıtların üzerine yazmaz. Aynı dosya tekrar verilirse mükerrer kayıt oluşturmaz. Eski PBKDF2 şifre özetleri Django biçimine çevrilir; mevcut şifreler değişmeden giriş yapılabilir. Girişte Django güncel şifre özetini kullanır. Eski oturumlar taşınmaz. Eski yedekte yönetici yoksa aktarım bittikten sonra `create_admin` çalıştırın.

Fotoğraf asılları varsa klasörü de taşıyın:

```sh
docker compose cp /guvenli/yol/fotograflar web:/app/var/aktarilacak-fotograflar
docker compose exec -u root web chown -R mesai:mesai /app/var/aktarilacak-fotograflar
docker compose exec web python manage.py import_photos /app/var/aktarilacak-fotograflar
```

İlk aktarım sırasında `import_legacy DOSYA --photos-dir KLASOR` da kullanılabilir. Dosyalar eski depo anahtarı/son dosya adı veya `FOTOGRAF_KIMLIGI.jpg` ile eşleştirilir. Eksik dosya açıkça bildirilir; fotoğraf kaydı varmış gibi resim uydurulmaz. Başka türde görüntüler veya farklı bir eski yedek şeması aktarılmadan önce doğrulanmalıdır.

Sürüm 1 program JSON'u (çalışanlar/normal mesai/ekstra çalışma) yalnızca **Eski kayıtlar** arşivine alınır. Mevcut pakette 26–30 Ekim ve 2–6 Kasım programları bu şekilde korunur. Başlangıç cezasının kesin olmadığı eski PDF toplamları yeni borçlara dönüştürülmez.

Geçişi tamamlarken eski sistemde yeni veri girişini durdurun, son yedeği aktarın, kişi/mesai/ceza/fotoğraf sayılarıyla birkaç örnek kaydı karşılaştırın; sonra yeni adresi çalışanlara verin. İki sunucu aynı anda bağımsız kayıt tutarsa veriler kendiliğinden birleşmez. Kontrol tamamlanana kadar eski sistemi ve yedeğini saklayın.

## Tam yedek ve geri yükleme

Paneldeki JSON yedekleri son 100 işlem kopyasını içerir; görüntü dosyaları JSON'a gömülmez. Tam dosya + kayıt yedeği için:

```sh
docker compose exec web python manage.py backup_data --output /app/var/backups/mesai-tam-20261030.tar.gz
docker compose cp web:/app/var/backups/mesai-tam-20261030.tar.gz /guvenli/yedekler/
```

Bu arşiv, tutarlı kayıt JSON'unu ve erişilebilen özel fotoğrafları içerir; şifre özetleri bulunduğundan yönetici dışında paylaşılmamalıdır. Arşivde oturumlar veya açık şifreler yoktur. Kaydı olup aslı eksik eski fotoğraflar uyarıyla listelenir.

Sunucuda otomatik günlük yedek için aşağıdaki örneği cron'a ekleyin. Proje yolu sizde farklıysa değiştirin:

```cron
15 2 * * * cd /opt/mesai && sh deploy/backup.sh >> /var/log/mesai-backup.log 2>&1
```

`deploy/backup.sh` çakışan iki yedeği `flock` ile engeller, dosyaları `/opt/mesai-backups` altına kopyalar ve eski yedekleri kendiliğinden silmez. Disk kullanımını takip edin; yedeklerin ve `.env` dosyasının bir kopyasını sunucudan bağımsız bir yerde tutun. Aynı diskteki kopya sunucunun kaybına karşı yeterli değildir.

Geri yükleme **yeni/boş bir kuruluma** yapılır. Araç dolu veritabanını silmez:

```sh
docker compose cp /guvenli/yol/mesai-tam.tar.gz web:/app/var/mesai-tam.tar.gz
docker compose exec -u root web chown mesai:mesai /app/var/mesai-tam.tar.gz
docker compose exec -u root web chmod 600 /app/var/mesai-tam.tar.gz
docker compose exec web python manage.py restore_backup /app/var/mesai-tam.tar.gz
```

İçe aktarma ve geri yükleme en fazla 100 MB kayıt JSON'u; tam arşiv 20 GB, 50.000 dosya; her fotoğraf 1,5 MB ile sınırlıdır. Daha büyük veri için sunucu belleği/diskine uygun geçiş planı yapılmalıdır.

## Geliştiriciye teslim

```sh
python manage.py test tracking.tests
python manage.py makemigrations --check --dry-run
python manage.py check --deploy --fail-level ERROR
```

Testleri PostgreSQL ile çalıştırmak için `DATABASE_URL` tanımlayın. SQLite'ta PostgreSQL'e özel eşzamanlılık testi atlanır. Testler geçici veri kullanır; gerçek şifre veya üretim hesabı içermez. Kaynakta `manage.py`, `config/`, `tracking/`, ilk veritabanı migration'ı, statik arayüz, seed arşivi ve kurulum/yedek araçları vardır.

Test özeti ve doğrulama sınırları [DOGRULAMA.md](DOGRULAMA.md) dosyasındadır. Temel başvuru kaynakları: [Django 5.2 LTS](https://docs.djangoproject.com/en/5.2/releases/5.2/), [Django üretim ayarları](https://docs.djangoproject.com/en/5.2/howto/deployment/checklist/), [Caddy otomatik HTTPS](https://caddyserver.com/docs/automatic-https).


## Haftalık program

Çalışan gün ve saatlerini tek tek ekleyerek haftalık hedefini tamamlar. Varsayılan hedef kısmi zamanlı için 450, İŞKUR için 1350 dakika; en az iki ayrı gündür. Kişisel kurallar bu değerleri değiştirebilir. Ders programı girişi kaldırılmıştır; çalışan derslerine göre kendisi seçim yapar. Öğle arası, tatil, ekip kapasitesi, kendi mesaisiyle çakışma, tam haftalık toplam ve değişiklik hakları sunucuda kontrol edilir.

Tüm hafta tek talep olarak yönetici onayına gider. Onay sırasında koşullar yeniden kontrol edilir. Eski program onaya kadar korunur; başlamış veya giriş yapılmış mesailer değiştirilemez. Program değişikliği bir aylık hak kullanır.

Ceza önerisi otomatik oluşur ve hem Osman’a hem temsilciye uygulama içinde bildirilir. Onaydan önce borç oluşmaz. Onaylanan ceza, çalışanın kalan ceza süresine eklenir. Çalışan uygun ceza çalışma saatini ayrıca seçer ve onaya gönderir; sistem rastgele saat atamaz. 20 dakikalık ceza tam seçilebilsin diye ceza planlaması 5 dakikalık adımları destekler. Normal mesai adımı varsayılan 15 dakikadır.

## İş yerindeki QR ekranı

İş yerindeki bilgisayarda qr hesabıyla giriş yapın. Bu hesap yalnız QR ekranını gösterir; yönetici oturumunu açık tutmak gerekmez. Önceki özel ekran bağlantıları uyumluluk için desteklenir ve paylaşılmamalıdır.

QR 30 dakikalık zaman dilimlerinde değişir. Çalışan girişte ve çıkışta güncel QR’ı telefonuyla okutur, hesabında uygun işlemi onaylar. Süresi dolmuş kod kabul edilmez. Kod okutmak tek başına giriş/çıkış yazmaz; yanlışlıkla okutmayı önlemek için onay düğmesi gerekir. Unutulan kayıtlar yönetici düzeltme akışından geçirilir.

Telefon erişimi için gerçek sunucu/HTTPS alan adı kurulmalıdır. `localhost` ve `127.*` demo adresleri yalnız bu bilgisayarda çalışır. QR paylaşımı kişinin fiziksel olarak orada olduğunu kesin kanıtlamaz. Uygulama kapalı telefona push göndermiyor; bildirimler giriş yapıldığında görünür.


Arayüz sadeleştirildi: üstte kısa menü, çalışan ana sayfasında mesai ve işlem düğmeleri, yönetici ana sayfasında bekleyen işler bulunur. Kalan haklar ve ek yönetim bilgileri açılır alanlarda gösterilir. İş kuralları ve kayıtlar korunur.


Son tercih: Ders programı girişi arayüzden kaldırıldı; eski ders kayıtları korunur fakat planı engellemez. Çalışan mesaisini dersleriyle çakışmayacak şekilde kendisi seçer. Önceki ders kontrolü açıklamaları varsayılan kullanım için geçerli değildir.

Son arayüz: mavi-beyaz tema; ana sayfa, haftalık planlayıcı ve ortak tablo yeniden düzenlendi. Saat ekleme ve haftalık önizleme ayrı alanlardadır. Sabah/öğleden sonra kısayolları, canlı toplam, sayfalar arası taslak koruma, çalışan araması ve ekip filtresi bulunur. Telefonda ortak tablo günlük listelere dönüşür. İş kuralları ve kayıt biçimi korunur.


Güncel onay akışı: Talepler Osman ve temsilcinin ortak yönetim listesinde görünür. İşi üstlenme ve Osman’a aktarma kaldırılmıştır; eski bağlantılardan da kullanılamaz. Talep ayrıntısındaki Onayla / Reddet düğmeleri doğrudan karar kaydeder. Açıklama isteğe bağlıdır. Kararı veren yönetici ve işlem zamanı her durumda kaydedilir. Talep incelemesinden ek bilgi/fotoğraf isteme kontrolleri kaldırılmıştır; özel durumlarda önceden tanımlanmış fotoğraf şartı korunur.


Kişiye özel kurallar: Çalışanlar → Kuralları veya Kişiye özel çalışma kuralları bölümünden haftalık saat, en az gün, aylık değişiklik/kısa gecikme hakları, gecikme sınırı ve kısa/uzun gecikme cezaları düzenlenir. Boş alanlar güncel genel kuralı miras alır. Genel kurallara dön düğmesi kişisel istisnaları kaldırır. İşlemler hem Osman hem temsilci tarafından yapılabilir ve işlem geçmişine kaydedilir. Değişiklikler önceki ceza tutarlarını ve onaylı mesai kayıtlarını yeniden yazmaz. Çalışan kendi geçerli kurallarını Hesabım bölümünde görür. Osman hesabında sade üst menü ve doğrudan talepler; temsilcide mevcut panel korunur.



Temiz deneme (30 Ekim 2026): Bu bilgisayardaki kurulumda osman, omer, duygu ve ali hesapları vardır; QR ekranı güncellemesinde qr hesabı da eklenmiştir. Osman ana yönetici; Ömer eşit yönetim yetkili temsilcidir. Duygu ve Ali kısmi zamanlıdır (haftada 7,5 saat). Program, ceza, talep, fotoğraf, kişisel kural ve eski arşiv kayıtları temizlenmiştir; önceki durum yedeklenmiştir. Parolada minimum uzunluk, rakam/harf veya karmaşıklık şartı yoktur; boş parola kabul edilmez. Deneme hesapları ilk girişte zorunlu şifre değişikliği istemez. ZIP canlı veritabanını veya bu makinenin oturumlarını içermez; yeniden kurulumda hesaplar ayrıca oluşturulur.


Talep inceleme ekranı: Osman ve temsilci talep açtığında Onayla / Reddet en üstte, isteğe bağlı açıklama altında görünür. Ek açıklama gönderme ve bilgi/fotoğraf isteme kontrolleri yönetici talep ekranından kaldırılmıştır. Program talepleri gün / önceki / istenen / durum tablosuyla gösterilir. Eklenen, kaldırılan, değişen ve korunan saatler renk ve yazıyla belirtilir. Yeni taleplerin önceki ve istenen programları talepte saklanır; onaydan sonra eski çalışma iptal olsa da karşılaştırma kaybolmaz. Eski talepte önceki kayıt yoksa açıkça belirtilir.



## Hesap üzerinden QR ve kamera

İş yerindeki bilgisayarda `qr` hesabıyla giriş yapın; yalnız QR ekranı açılır. Bu hesabın çalışan listesine, taleplere, fotoğraflara ve yönetim işlemlerine erişimi yoktur. Yerel denemede kullanıcı adı `qr`, parola `1234` olarak ayarlanmıştır. QR 30 dakikada bir yenilenir; ekran iş günü boyunca açık tutulabilir.

Çalışan ve temsilci kendi hesabında **QR okut** düğmesine basar, kamerayı açıp iş yerindeki QR’ı okutur ve giriş/çıkışı onaylar. Kayıt zamanı sunucudan alınır. Yalnız kişinin kendi onaylı mesaisi kullanılabilir. Kamera kullanılamıyorsa QR fotoğrafını cihazda okuma veya kodu elle yazma seçeneği vardır. Fotoğraf okuma cihaz içinde yapılır; görüntü sunucuya gönderilmez.

Mevcut kurulumu güncellerken önce yedek alın, ardından `python manage.py migrate` çalıştırın. Yeni kurulumda QR hesabını `python manage.py create_qr_account` ile oluşturun; komut parola sorar. Mevcut QR hesabının parolasını değiştirmez.

Telefon kamerası için HTTPS alan adı gerekir. Yerel bilgisayardaki localhost adresi telefonun erişebileceği sunucu adresi değildir. Kamera iznini kullanıcı verir. QR çözümleyici jsQR 1.4.0 proje içinde bulunur; çalışma sırasında internetten kütüphane yüklenmez.


## 30 Ekim 2026 kod incelemesi

70 PostgreSQL testi başarılı. Değişiklik olmayan kontrol küçük bir yanıt döndürür; gizli sekmeler periyodik sorgu göndermez. Tam okuma PostgreSQL üzerinde tutarlı, salt okunur işlemle yapılır; yazma işlemleri merkezi kilitle korunur. Kayıt değişiklikleri topluca ve yalnız değişen satırlarda yazılır. İşlem sonrası zorunlu yenileme korunur.

Pillow 13.0.0 güvenlik güncellemesi uygulandı. Güncel sabitlenmiş Python paketleri taramasında bilinen açık bulunmadı. Ayrıntılar ve test sınırları INCELEME-RAPORU.md içindedir. Bu sonuç tüm olası açıkların bulunmadığı veya gerçek sunucunun kesintisiz olduğu garantisi değildir.

Güncellemede önce kayıt/fotoğraf yedeği alın. Paketleri `python -m pip install -r requirements.txt` ile güncelleyin, `python manage.py migrate` çalıştırın ve uygulamayı yeniden başlatın. Docker kurulumunda yeniden build gerekir. Mevcut var klasörünü veya sunucudaki veri volume'lerini silmeyin.


## Kişiye ve haftaya özel ek seçim süresi

Aylık program değişikliği sayısı ilk programın son seçim tarihini uzatmaz. Osman veya temsilci Çalışanlar → çalışanın Kuralları → Bu hafta için ek seçim süresi ver bölümünde haftayı ve Türkiye saatine göre son zamanı seçer. Süre yalnız o kişi ve hafta için geçerlidir, kaldırılabilir; haftalık hedef, gün şartı, kapasite ve yönetici onayı devam eder. Onaya süresinde gönderilmiş program, ek süre dolduktan sonra da yönetici tarafından değerlendirilebilir. Yeni süre en fazla yedi gün ve çalışma haftası bitmeden olabilir.

Doğrulama: 76 PostgreSQL testi geçti; SQLite üzerinde 71 başarılı ve PostgreSQL gerektiren 5 test atlandı. Ek süre verme/kaldırma, bitiş, kişi/hafta kapsamı, yetki, kalıcılık, gizlilik ve saat kurallarının korunması test edildi.


## Çalışanın kendi kaydı ve sade ceza kuralı

Giriş ekranında Kayıt ol: ad, soyad, kullanıcı adı, şifre, çalışma türü ve ekip seçilir. Kayıt tamamlandığında çalışan hesabı doğrudan açılır; yönetici onayı beklenmez, ilk girişte şifre değişikliği istenmez. Yöneticiye kayıt bildirimi gider. Kullanıcı kayıt isteğiyle yönetici/temsilci olamaz. Kısmi zamanlı kayıt her durumda 450 dakika/haftadır. İŞKUR kaydında varsayılan 1350 dakika gelir; çalışan kendi haftalık süresini girer ve bu değer kişisel haftalık hedef olarak saklanır. Yönetici daha sonra kişiye özel kurallardan düzenleyebilir.

Yeni gecikmelerde aylık haklar bittiyse veya 15 dakikalık sınır aşıldıysa aynı ceza tutarı önerilir: kısmi zamanlı 20 dakika, İŞKUR 60 dakika. Kişisel tek ceza tutarı yönetici tarafından değiştirilebilir. Ayrı uzun gecikme tutarı kaldırıldı; eski longPenalty alanı yeni cezaya uygulanmaz. Daha önce oluşturulmuş ceza önerileri ve onaylı cezalar geriye dönük yeniden hesaplanmaz. Bütün cezalar yönetici onayı bekler.

Yeni kayıt akışı son seçim tarihini kendiliğinden kaldırmaz. Süre dolmuşsa yönetici kişiye ve haftaya özel ek seçim süresi verebilir. Kayıt uç noktası CSRF, kullanıcı adı benzersizliği ve IP başına 15 dakikada 50 kayıt denemesi sınırıyla korunur.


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


## Güncel yayın ve bakım
Doğrulanmış günlük yedek, dış kopya, kesinti izleme, güncelleme ve geri dönüş için [YAYINA-HAZIRLIK.md](YAYINA-HAZIRLIK.md) dosyasını kullanın. Güncel backup.sh yedeği deneme veritabanına geri yükler ve 30 günlük kopyaları saklar.


Çalışma saati ekle kutusunda normal mesai, ceza ve telafi seçilebilir. Telafi ayrı makeupPlan talebiyle onaya gider, yeşil gösterilir; normal ve ceza aralıkları görünür kalır. Başka haftaya ayrılan, henüz başlanmamış telafi yeni haftaya taşınabilir; yönetici onaylayana kadar eski program korunur. Kısmi taşımada kalan süre eski haftada kalır; borç iki kez yazılmaz. Üst borç sayacı yalnızca onaylanan çalışmayla azalır.


## 3 Kasım — Arayüz kodları ve otomatik yayın testleri
21 kullanılmayan veya sonradan geçersiz kalan işlev kaldırıldı. Ortak ekran akışı `static/mesai/ui.js` dosyasında toplandı; aynı yönetim öğelerini iki kez hazırlama kaldırıldı. Etkin işlev adlarının tekrar tanımlanması artık arayüz testini başarısız yapar. Arayüz regresyon senaryoları projeyle birlikte `tests/frontend` içinde dağıtılır.

`sh deploy/update.sh` yeni sürümü başlatmadan önce ayrı geçici ortamda bütün testleri çalıştırır. Ayrıntılar ve yerel komutlar için YAYINA-HAZIRLIK.md dosyasındaki Otomatik yayın kontrolü bölümüne bakın.


## Çalışan yönetimi sekmesi
Osman ve temsilci menüsünde Çalışan yönetimi vardır. Çalışanı seçip haftalık program, giriş/çıkış, ceza, telafi, talepler ve hesap ayarlarını yönetebilirsiniz. Seçilen kişinin kayıtları uygulama içi pencerelerde düzenlenir; kaydettiğiniz değişiklikler doğrudan uygulanır ve bildirilir. Ayrıntılar GELISMIS-YONETIM.md dosyasındadır.


## 4 Kasım — Ortak açılış ve PDF
Osman/temsilci yönetici ana sayfası Bugün çalışanlar ve Haftalık program seçenekleriyle ortak takvimi açar. Kişisel program yalnız temsilcinin çalışma modundadır. Haftalık PDF indir düğmesi onaylı ortak programı dosya olarak indirir. Çalışan yönetimindeki program, giriş/çıkış, ceza ve telafi düzenlemeleri uygulama içi formlarla yapılır.
