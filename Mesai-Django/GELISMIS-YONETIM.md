# Uygulama içi çalışan yönetimi — 4 Kasım 2026

Çalışan yönetimindeki bütün düzenlemeler artık ana uygulamanın kendi pencerelerinde yapılır. Mesai ekle/düzenle/iptal et, ceza veya düzeltme kaydı ekle/düzenle, giriş/çıkış oluştur/düzelt ve çalışılan süreyi onayla işlemleri buradadır. Telafi programı ve önceki/iptal edilmiş mesai kayıtları aynı arayüzde açılır. Talepler mevcut uygulama içi onay/red ekranını, hesap ve haklar da uygulama içi çalışan formunu kullanır.

Osman ve temsilci aynı yönetim yetkileriyle erişir. Çalışan ve QR hesapları kayıt düzenleme işlemi yapamaz; temsilci çalışma modunda bu müdahale işlemini yapamaz. Değişiklikler satır kilidi altında kaydedilir. Açılan kayıt başka bir yönetici tarafından değiştirilmişse eski form kaydı ezmez; yeniden açılması istenir. Önce/sonra değerleri denetim kaydına girer, çalışana ve yöneticilere otomatik ayrıntılı bildirim gider.

Giriş kaydı bulunan mesainin programı değiştirilemez; fiilî giriş/çıkış düzenlenir. Çakışma, ekip kapasitesi, tatiller, ceza/telafi bakiyesi ve geçmiş giriş doğrulaması korunur. Ceza/telafi için onaylanan çalışma süresi yeniden hesaplanır. Kayıtlar kalıcı olarak silinmez; mesai iptal durumuna alınabilir.

## Ortak yönetici ana sayfası
Osman ve temsilci yönetici modunda ortak programa açılır. Bugün çalışanlar seçeneği günün onaylı mesailerini kişi ve saatleriyle listeler; tarih değiştirilebilir. Haftalık program seçeneği ortak beş günlük tabloyu açar. Yönetici modunda Kendi programım seçeneği gösterilmez. Temsilci kendi programı için ana sayfadaki Çalışma modu seçeneğini kullanır.

Haftalık PDF indir, seçilen haftanın onaylı programını Türkçe karakterlerle indirir. Normal/ceza/telafi renk ve yazıyla ayrılır. Uzun listeler sayfalara bölünür. İptal ve bekleyen programlar PDF'ye girmez. PDF bağlantısı giriş gerektirir; çalışan için mevcut haftalık program erişim kuralı geçerlidir.

Doğrulama: 183 PostgreSQL testi ve 13 arayüz senaryosu başarılı. İlave tam dakikalık telafi müdahale kontrolü başarılı. Gerçek tarayıcıda Osman/temsilci gün-hafta açılışı, uygulama içi formlar, geçersiz saatlerin reddi, 390 piksel mobil form ölçüleri ve PDF indirmesi doğrulandı. Gerçek program kayıtları test için değiştirilmedi. Dört çalışanlı indirilen PDF ve 20 kişilik çok sayfalı örnekte Türkçe karakter/paginasyon ve görsel düzen kontrol edildi.


## Çalışan yönetimi — sade bölüm düzeni
Önce çalışanı seçin. Üstte bu haftanın hedefi, normal programı ve ceza/telafi borçları görünür. Hesabı ve hakları düzenle düğmesi ad, kullanıcı adı, şifre, ekip ve kişisel kuralları açar.

İşlemler dört bölümde toplanır: Çalışma programı (hafta seçimi, renk açıklamaları, mesai ekleme/düzenleme), Giriş / çıkış (fiili saatler ve çalışma onayı), Ceza ve telafi (borç ekleme/düzeltme ve ayrı çalışma planı), Talepler (seçilen çalışanın talepleri ve kararlar). Yalnız seçilen bölümün içeriği gösterilir; çalışan ve borç özeti görünür kalır. Borç eklemek ile borç için çalışma saati ayırmak farklı düğmelerle yapılır.

Doğrulama: 13 arayüz regresyon dosyası başarılı. Bölüm ayrımı, seçilen kişiye ait talepler, yetki ve isim kaçış kontrolleri güncellendi. Gerçek tarayıcıda dört bölüm ve mesai penceresi doğrulandı; 304 ve 1280 piksel görünümlerinde yatay taşma görülmedi. Bu düzenleme gerçek çalışan kayıtlarını değiştirmedi.
