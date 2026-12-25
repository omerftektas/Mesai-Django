# Temsilci modları ve sadeleştirme

- Temsilci hesabında Yönetici modu / Çalışma modu seçimi vardır. Yönetici modu ortak yönetim bilgilerini, çalışma modu kendi program/talep/bildirimlerini gösterir. Mod değişimi hesabın yönetim yetkisini silmez; çalışma modundan yönetici moduna dönülebilir. Osman daima sade yönetici görünümündedir.
- Günlük ekip raporu oluşturma ve ilgili arayüzler kaldırılmıştır. Eski raporlar veritabanından silinmez.
- QR görüntüsü yalnız QR hesabı oturumunda /kiosk/ ve /api/kiosk üzerinden açılır. Yönetici/temsilci ekranındaki QR kutuları kaldırılmıştır; eski anahtarlı bağlantılar oturumsuz erişim sağlamaz. Çalışanların kamera ile QR okutma özelliği devam eder.
- Ceza/telafi hareket geçmişi bağlantısı arayüzden kaldırılmıştır. Borç kayıtları ve hesaplama geçmişi korunur.
- Doğrulama: PostgreSQL üzerinde 160 test başarılı. Modlar arasında özel veri filtresi, değişen senkronizasyon anahtarı, QR hesabı yetkisi ve günlük raporun devre dışı olması doğrulandı. Mod düğmeleri ve Osman'ın yönetici görünümü için tarayıcıdan bağımsız arayüz kontrolü geçti. Görsel tarayıcı denemesi yapılmadı.
