# Grafana Dashboards

Bu dizin, Circular Detector servisi için Grafana dashboard'larını içerir.

## Dashboard'lar

### 1. Circular Detector - API Metrics (`metrics-dashboard.json`)

API performans metriklerini görselleştiren dashboard:

- **Request Rate**: Saniye başına istek sayısı (endpoint bazında)
- **Total Request Rate**: Toplam istek oranı
- **Request Latency**: p50, p95, p99 gecikme metrikleri
- **Error Rate**: 4xx ve 5xx hata oranları
- **Request/Response Size**: Ortalama istek ve yanıt boyutları
- **HTTP Status Code Distribution**: HTTP durum kodlarının dağılımı
- **Request Rate by Endpoint**: Endpoint bazında istek oranları

### 2. Circular Detector - Logs (`logs-dashboard.json`)

Uygulama loglarını görselleştiren ve keşfetmeye yarayan dashboard:

- **Application Logs**: Tüm uygulama logları
- **Log Volume by Level**: Log seviyesine göre log hacmi (INFO, WARNING, ERROR)
- **Log Volume by Logger**: Logger'a göre log hacmi
- **Error Logs**: Sadece ERROR seviyesindeki loglar
- **Warning Logs**: Sadece WARNING seviyesindeki loglar
- **Error/Warning/Total Count**: Son 5 dakikadaki log sayıları
- **Triton Related Logs**: Triton ile ilgili loglar
- **Detection Related Logs**: Detection işlemleri ile ilgili loglar

## Kurulum

Dashboard'lar otomatik olarak Grafana'ya yüklenir. Grafana container'ı başlatıldığında:

1. Datasource'lar (Prometheus ve Loki) otomatik olarak yapılandırılır
2. Dashboard'lar otomatik olarak import edilir

## Kullanım

1. Grafana'yı başlatın:
   ```bash
   docker-compose up -d grafana
   ```

2. Grafana'ya giriş yapın:
   - URL: http://localhost:3000
   - Kullanıcı adı: `admin`
   - Şifre: `admin`

3. Dashboard'ları görüntüleyin:
   - Sol menüden "Dashboards" > "Browse" seçeneğine gidin
   - "Circular Detector - API Metrics" veya "Circular Detector - Logs" dashboard'ını seçin

## Dashboard'ları Güncelleme

Dashboard'ları güncelledikten sonra:

1. Grafana container'ını yeniden başlatın:
   ```bash
   docker-compose restart grafana
   ```

2. Veya Grafana UI'dan dashboard'ı düzenleyip kaydedin (değişiklikler kalıcı olacaktır)

## Veri Kaynakları

### Prometheus
- URL: `http://host.docker.internal:9090`
- Metrikler: FastAPI uygulamasından `/metrics` endpoint'i üzerinden toplanır
- Scrape interval: 15 saniye

### Loki
- URL: `http://loki:3100`
- Loglar: Promtail tarafından toplanır ve Loki'ye gönderilir
- Log format: JSON structured logs

## Özelleştirme

Dashboard'ları özelleştirmek için:

1. Grafana UI'dan dashboard'ı açın
2. Sağ üst köşedeki "Settings" butonuna tıklayın
3. "JSON Model" sekmesinden dashboard JSON'unu düzenleyin
4. Değişiklikleri kaydedin

Veya doğrudan JSON dosyalarını düzenleyip Grafana container'ını yeniden başlatın.

