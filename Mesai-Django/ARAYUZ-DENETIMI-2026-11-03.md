# Düzeltme ve yeniden doğrulama — 3 Kasım 2026

Rapordaki 7 sorun düzeltildi:
- Telefonda haftalık gün tablosu kart içine sığıyor. 390 pikselde kart client/scroll 342/342; 360 pikselde 311/311. Gereksiz yatay taşma kalmadı.
- Masaüstü 1280 pikselde çalışma türü seçicisinin sağ kenarı 485,4; renkli kutunun sağ kenarı 498,2. Seçici kutu içinde.
- Bugünkü durum telefonda okunaklı çalışan kartlarıyla, masaüstünde tabloyla gösteriliyor. 390 ve 1280 pikselde doğru görünüm seçildiği doğrulandı.
- Gelememe başlangıç ve bitiş alanlarının üst konumu 390 pikselde eşitlendi: 346,4/346,4.
- Talep sonucunda durum ve işlemi yapan ayrı satırlarda gösteriliyor.
- Talep önizleme başlıkları 12 piksele büyütüldü. Tabloyu okunabilir tutmak için telefon önizlemesinde yatay kaydırma ve görünür açıklaması kullanıldı. Haftalık giriş tablosu ise yatay kaydırma gerektirmiyor. Program ve saat açıklamaları da büyütüldü.
- Mobil QR düğmesinin QR okut erişilebilir adı ve açıklaması eklendi.

Doğrulama: gerçek tarayıcıda çalışan/temsilci/Osman ekranları; 360/390 piksel telefon ve 1280 piksel masaüstü ölçümleri; 11 arayüz regresyon senaryosu, JavaScript sözdizimi/tekrar işlev kontrolü ve üretim statik hazırlığı başarılı. Çalışma kuralları/veritabanı kodu değiştirilmedi; bu görsel düzeltme için veritabanı testleri yeniden çalıştırılmadı. Fiziksel telefon kamerası denenmedi.

Görsel kayıtlar outputs/arayuz-kontrol/osman-mobil-sonra.jpg ve talep-mobil-sonra.jpg içinde.

---
Önceki tespit kaydı:

# Görsel arayüz denetimi — 3 Kasım 2026

Osman, Ömer (temsilci/yönetici) ve Duygu hesaplarıyla gerçek yerel uygulama tarayıcıda açıldı. Ekran görüntüleri ve DOM ölçüleri birlikte incelendi. 1366/1280 piksel masaüstü, 768 piksel tablet, 390/360 piksel telefon genişlikleri kullanıldı. Geçici ekran ölçüsü ayarları sonunda kaldırıldı.

İncelenen ekranlar: Osman ana sayfa/ortak tablo ve Bugünkü durum; temsilci ana sayfa, talepler listesi ve sonuçlanmış program talebinin ayrıntısı; çalışan ana sayfa, normal/ceza haftalık planı ve gelememe/telafi penceresi. Bu denetim fiziksel telefon veya kamera testi değildir. Mevcut bekleyen talep olmadığı için gerçek bekleyen talebin onay/red düğmelerine ait görsel durum bu turda doğrulanmadı.

## 1. Öncelikli: telefonda haftalık plan tablosu gereksiz geniş
390 piksel ekranda haftalık kart yaklaşık 343 piksel. İçindeki gün alanı en az 540 piksel genişlikte kalıyor; kartın scrollWidth değeri 568 piksele çıkıyor. Günler zaten alt alta dizildiği halde boş saat yazıları sağda kesik görünüyor, satırların sağ kısmı için yana kaydırmak gerekiyor.

Neden: static/mesai/attention.css içindeki mobil `.blue-day-grid{min-width:540px}` kuralı, blue.css içindeki alt alta mobil gün düzeniyle çakışıyor. Kartın overflow-x:auto olması veriyi kaybetmiyor ama gereksiz yatay gezinme oluşturuyor.

Öneri: alt alta telefon düzeninde minimum genişliği kaldırmak; her günün saat alanını kartın mevcut genişliğine göre esnetmek. Masaüstünün beş sütunlu düzenini korumak.

## 2. Öncelikli: masaüstünde çalışma türü seçicisi kutusundan taşıyor
1280 piksel ekranda renkli `.planner-kind-control` kutusu yaklaşık 228 piksel; içindeki label ve select 240 piksel. Seçicinin sağ kenarı 522,6; renkli kutunun sağ kenarı 498,2. Yaklaşık 24 piksel taşma var; dış çalışma kartının sınırını da yaklaşık 4 piksel aşıyor.

Neden: attention.css `.planner-kind-control label{min-width:240px}` kuralı, sonradan seçicinin taşındığı dar `.blue-entry-card` için korunmuş. Yalnız 640 piksel altındaki düzeltme, masaüstündeki dar kartı kapsamıyor.

Öneri: giriş kartı içindeki etikete min-width:0 ve width:100% uygulamak; seçiciyi aynı genişlikte tutmak.

## 3. Orta: telefonda Bugünkü durum tablosu sıkışıyor
Osman'ın 390 piksel görünümünde altı sütun dar alana sığıyor. Çalışan ismi, ekip ve 08:45–12:30 gibi saatler satırlara bölünüyor. Giriş/çıkış/gecikme sütunlarını birlikte okumak zorlaşıyor. Masaüstünde aynı sıkışma görülmedi.

Konum: static/mesai/management-tools.js todayManagementView; attention.css today-overview düzeni.

Öneri: telefonda çalışan bazlı kart görünümü veya yalnız tablo bölümünde yeterli minimum genişlik ve belirgin yatay kaydırma kullanmak. Sayfanın tümünü yana taşırmamak.

## 4. Orta: telafi penceresinde başlangıç/bitiş alanlarının hizası farklı
390 piksel görünümde Gelemeyeceğin başlangıç etiketi iki satıra düşüyor, bitiş etiketi tek satır kalıyor. Başlangıç saat alanının üstü 346,4 piksel, bitişin üstü 338,4 piksel: 8 piksel dikey hizasızlık var.

Konum: static/mesai/makeup.js form etiketleri ve ortak .row düzeni.

Öneri: etiket yüksekliklerini eşitlemek veya alan çiftinde alt hizalama kullanmak; dar görünümde kısa Başlangıç/Bitiş etiketlerine geçmek.

## 5. Düşük: sonuç kutusunda onay durumu ve yönetici adı bitişiyor
Temsilci taleplerinde sonuçlanmış program ayrıntısının alt kutusunda OnaylandıÖmer şeklinde bitişik metin görünüyor. DOM: `<strong>Onaylandı</strong><small>Ömer</small>`; arada boşluk, ayraç veya ayrı satır yok.

Konum: static/mesai/request-review.js openWork sonuç kutusu.

Öneri: yönetici adını ayrı satırda Onaylayan: Ömer olarak göstermek veya araya belirgin boşluk/ayraç koymak.

## 6. Orta: bazı önemli metinler fazla küçük
Telefon talep önizlemesinde sütun başlıkları 9 piksel, durum etiketleri 8 piksel ve saatler 9 piksel. Bugünkü durum masaüstü tablo başlıkları 10 piksel. Program kuralı satırı da 10 piksel ve açık renkte. Bu metinler ekran görüntülerinde küçük ve soluk görünüyor.

Konum: static/mesai/request-review.css mobil kuralları; static/mesai/blue.css; ortak tablo başlıkları.

Öneri: telefon saat ve durum metinlerini büyütmek, dar tabloyu küçülterek sığdırmak yerine uygun mobil düzen kullanmak. Açıklama metinleri için daha koyu renk seçmek.

## 7. Orta: mobil QR düğmesinin erişilebilir adı yok
360 piksel görünümde QR düğmesinin yazı span'ı display:none; svg aria-hidden=true. Düğmede aria-label veya title bulunmuyor, görünür metni boş ve erişilebilirlik ağacında adsız düğme olarak çıkıyor. Bildirim düğmesinde aynı sorunu önleyen aria-label var.

Konum: static/mesai/camera.js addCameraShortcut.

Öneri: QR düğmesine aria-label="QR okut" eklemek. Görsel simge düzenini değiştirmeden ekran okuyucular ve sesli kullanım için adını korumak.

## Ek kullanım notları
- Telefon üst menüsü bilerek yatay kaydırılıyor: temsilcide nav clientWidth 341, scrollWidth 820 piksel. Talepler/Çalışanlar gibi seçenekler ilk bakışta görünmüyor. Bu sayfanın taşması değil; kaydırma ipucu veya daha belirgin menü seçimi kullanımı kolaylaştırır.
- Gelememe/telafi penceresi telefonda yaklaşık 1893 piksel içerik barındırıyor, görünür alanı 818 piksel. Onaya gönder düğmesi ilk görünümde yaklaşık 1842 piksel aşağıda. Teknik olarak erişilebilir; iki haftalık önizlemeyi açılır bölüm yapma veya işlem düğmesini görünür tutma düşünülebilir.
- Haftalık üst etiket Duygu için Kısmi zamanlı · 11,25 sa. / hafta yazıyor. Bunun 7,5 normal + 3,75 onaylı telafi olduğu aşağıda açıklanıyor; üst etikette de iki parçayı belirtmek daha anlaşılır olur. Bu bulgu hesap hatası iddiası değildir.

## Sorun görülmeyen noktalar
Osman masaüstü ortak tablosunda ve temsilci masaüstü talepler listesinde belirgin öğe çakışması/sayfa genişliği taşması görülmedi. Onay/red durumları renk ve yazıyla ayrılıyor. İncelenen modal ekranlarında Kapat ve Geri düğmeleri görünür ve çalışır durumdaydı. 360/390 pikselde sayfa genelinde yatay taşma görülmedi; sorunlu iç alanlar yukarıda belirtildi.

Bu turda uygulama kodu değiştirilmedi; tespitler ve öneriler kaydedildi.
