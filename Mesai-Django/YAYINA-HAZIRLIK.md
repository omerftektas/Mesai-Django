# Yayın, yedekleme ve bakım

Bu paket Django, PostgreSQL ve Caddy ile 20 kişilik kullanım için hazırlanmıştır. Canlı sunucu ve alan adı bağlanmadan HTTPS/telefon kamerası doğrulaması yapılmış sayılmaz.

## İlk kurulum
README içindeki Linux/Docker kurulumunu uygulayın; Ubuntu 24.04 veya 22.04 kullanılabilir. A kaydı sunucu IPv4 adresine yönlendirilmeli, 80/443 açık olmalı. Kaynak arşivi mevcut kişisel kayıtları içermez; yerel kayıtlardan alınan tam yedeği boş sunucuya restore_backup ile taşıyın. Eski var klasörünü silmeyin.

Demo kayıtları taşındıktan sonra `docker compose exec web python manage.py prepare_live` çalıştırın. 1234 kullanan aktif hesaplar ilk girişte şifresini değiştirecek; 10 karakter zorunluluğu eklenmez. Yeni bir şifre uydurulup kullanıcılar kilitlenmez.

## Günlük yedek ve doğrulama
`sh deploy/backup.sh` JSON ve fotoğrafları yedekler, ayrı geçici veritabanına geri yükleyip kayıtları karşılaştırır. Başarısızsa doğrulanmış yedek işareti güncellenmez. Sunucuda 30 günlük yedek tutulur. Yerel işaret saati, sunucu dışı kopyanın başarıyla alındığı anlamına gelmez.

Cron örnekleri:
```
15 2 * * * cd /opt/mesai && sh deploy/backup.sh >> /var/log/mesai-backup.log 2>&1
*/5 * * * * cd /opt/mesai && sh deploy/monitor.sh >> /var/log/mesai-monitor.log 2>&1
```
Windows bilgisayarında SSH anahtarıyla bağlantıyı hazırlayıp Görev Zamanlayıcıya günlük `powershell -File deploy/pull-backup.ps1 -Server kullanici@SUNUCU_IP -Destination D:/MesaiYedekleri` ekleyin. İlk SSH bağlantısında sunucu parmak izini doğrulayın. Betik son doğrulanmış yedeği indirir ve SHA256 karşılaştırır. Bilgisayar kapalıysa görev çalışmaz; sonraki açılışta çalıştır ayarını açın. Gerçek sunucu ve yedek dizini verilmeden görev kurulmaz.

## Hata ve kesinti takibi
Üretimde beklenmedik uygulama hatası yönetici bildirimine ve teknik loga düşer; aynı açık sorun tekrar bildirilmez. `monitor_system` HTTPS erişimini ve yedek yaşını denetler. 30 saati geçen yedek için uyarır. İsteğe bağlı e-posta için SMTP_HOST/SMTP_PORT/SMTP_USER/SMTP_PASSWORD/SMTP_FROM/MONITOR_EMAIL_TO değişkenleri gerekir; bu değerler kaynakta bulunmaz ve e-posta kurulumu şu an etkin değildir. Gerekirse Compose web environment bölümüne bu değişkenleri ekleyin.

Sunucu tamamen kapandığında kendi kendine uyarı gönderemez. Ayrı açık bilgisayarda `python deploy/watch-site.py --url https://ALAN_ADI --state guvenli-dizin/monitor.json` komutunu 5 dakikada bir çalıştırın. Aynı SMTP değişkenleriyle sadece kesinti/iyileşme anında e-posta gönderir. Alıcı ve alan adı belirlenmeden dış bildirim etkin değildir. Uygulama hatası giderildiğinde systemIssues.application kaydı teknik yönetim tarafından kapatılmalıdır.

## Güncelleme ve geri dönüş
Mevcut kaynak dizininde `sh deploy/update.sh`: yeni imajı oluşturur; arayüz ve PostgreSQL testlerini ayrı geçici ortamda çalıştırır. Testler geçerse doğrulanmış yedek alır ve yeni sürümü başlatır. Test başarısızsa çalışan sürüme geçiş yapılmaz. `sh deploy/rollback.sh`: önceki uygulama imajını başlatır, kayıtları geri sarmaz. Normal Docker komutlarında yayın sonrasında `-f compose.yaml -f compose.release.yaml` kullanın. Volume silme/prune komutu çalıştırmayın. Yeni veritabanı şeması eski kodla uyumlu değilse imaj geri dönüşünden önce ayrıca bir veri taşıma planı gerekir; betik bunu otomatik geri almaz.

## Canlı kabul denemesi
1. Osman/temsilci/çalışan girişleri, geçici şifre değişimi.
2. Android Chrome ve iPhone Safari: QR kamera izni, gerçek giriş/çıkış. Fotoğraftan QR yükleme yoktur.
3. Haftalık program, telafi ve ceza: ekle/kaldır, yönetici onayı/red, borç hareket geçmişi.
4. 360/390 piksel ekranlarda başlık/düğmeler ve kaydırılabilir haftalık tablo; klavye açıkken form.
5. Gerçek yedeği boş deneme kurulumuna yükleme; sunucu dışı kopyanın SHA256 doğrulaması.
6. Uygulama yeniden başlatıldığında kayıtların kalması, HTTPS /health/ ve dış kesinti kontrolü.

Bu maddelerin gerçek sunucu ve fiziksel telefon kontrolleri bekliyor. Yerel tarayıcı görünümü fiziksel kamera denemesinin yerine geçmez.


Son test incelemesi: [TEST-INCELEME-SONUCU.md](TEST-INCELEME-SONUCU.md). Onaylanan kalan dakika düzenlemesinde normal mesai adımı korunur; artık telafi ve ceza bakiyesi kalan tam dakikasıyla programa eklenebilir.


## Otomatik yayın kontrolü — 3 Kasım 2026
`sh deploy/update.sh` artık `deploy/test.sh` kontrolünü atlamadan çalıştırır. Arayüz sözdizimi, tekrar eden etkin işlevler, arayüz senaryoları, eksik şema değişiklikleri ve bütün Django testleri denetlenir. Başarısız test, yedekleme/yayın değişimi başlamadan işlemi durdurur. Test kaynaklarının temizlenememesi de güncellemeyi durdurur.

Testler, her çalıştırmada ayrı adla oluşturulan geçici PostgreSQL ve Node konteynerlerini kullanır. Üretim veritabanı, fotoğraf alanı veya .env dosyası testlere bağlanmaz. Test veritabanının RAM alanı geçicidir; test sonrasında yalnız bu çalıştırmanın `mesai-check-*` kaynakları temizlenir. Konteyner imajları diskte kalabilir.

İlk kurulumdan önce veya yayınlamadan kontrol için:
```sh
docker build -t mesai:check .
sh deploy/test.sh mesai:check
```
Yerel arayüz testi: `node tests/frontend/run.cjs`. Veritabanı testleri: `python manage.py test tracking.tests --noinput`; eşzamanlı kullanım testlerinin çalışması için ayrı PostgreSQL test ortamı gerekir. `deploy/check_release.py` üretim veritabanında çalışmayı reddeder; yalnız test konteynerindeki `test-db/mesai_checks` adresini kabul eder.

Bu bilgisayarda Docker bulunmadığından gerçek konteyner kurulumu henüz denenmedi. Yayın sırası, test başarısızlığında durdurma ve geçici kaynak temizliği Docker komutları taklit edilerek denendi; gerçek sunucuda ilk kullanımda ayrıca doğrulanmalı.
