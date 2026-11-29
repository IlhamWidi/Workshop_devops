# Laporan Praktikum Bab 7 — Monitoring Resource dengan Prometheus, cAdvisor, Node Exporter, dan Grafana

| | |
|---|---|
| **Nama** | Ilham Widi Mahendra |
| **NRP** | 3126640023 |
| **Kelas** | D4 RPL-LJ IT B |
| **Institusi** | Politeknik Elektronika Negeri Surabaya |
| **Lingkungan** | VM VirtualBox Debian 13 (trixie), Docker Engine 26.1.5, Prometheus 3.14.0, Grafana 13.1.4, cAdvisor 0.60.5, Node Exporter 1.12.1 |
| **Tanggal eksekusi** | 24 November 2026 |
| **Kasus (Paket B)** | Poin 16 — Grafana menampilkan "No data" |
| **Modul** | [bab-07.md](https://github.com/ferryas-pens/devsecops/blob/main/bab-07.md) dan [cheatsheet Bab 7](https://github.com/ferryas-pens/devsecops/blob/main/cheatsheets/bab-07-cs.md) |

> Bukti berupa tangkapan layar terminal dan Firefox di VM dari rekaman demo 24 November 2026. Klik gambar untuk melihat ukuran penuh.

## 1. Stack Monitoring dan Kesehatan Prometheus

Prometheus mengambil metrik (`scrape_interval: 15s`) dari tiga target: `prometheus`, `node-exporter` (metrik host), dan `cadvisor` (metrik container). Recording rule menghitung lebih dahulu query yang dipakai panel, misalnya `container:cpu_usage_cores:rate1m` dan `container:memory_working_set_bytes:sum`, dan lima alert rule dievaluasi tiap 15 detik. Grafana membaca Prometheus melalui datasource yang diprovisi.

```bash
docker compose ps --format 'table {{.Service}}\t{{.Image}}\t{{.Status}}'
curl -s http://127.0.0.1:9090/api/v1/targets | jq -r '.data.activeTargets[] | [.labels.job, .health] | @tsv'
curl -s 'http://127.0.0.1:9090/api/v1/query?query=container:cpu_usage_cores:rate1m' | jq '.data.result | length'
```

![Empat service berjalan, tiga target up, recording rule berisi data](img/01-prometheus-sehat.png)

Hasil: `cadvisor`, `grafana`, `node-exporter`, dan `prometheus` berstatus Up; ketiga target `up`; recording rule `container:cpu_usage_cores:rate1m` berisi 4 deret.

## 2. Studi Kasus Poin 16 — Grafana Menampilkan "No data"

| Gejala | Diagnosis yang mungkin | Pemeriksaan | Tindakan korektif |
|---|---|---|---|
| Grafana menampilkan `No data` | UID datasource, rule, atau rentang waktu salah | Grafana Explore; log Grafana; Prometheus Rules | Verifikasi datasource `prometheus-bab7`, rule sehat, dan rentang waktu dashboard |

Baris di atas dikutip dari tabel *Troubleshooting dan Analisis Hasil* pada cheatsheet Bab 7. Dashboard `Kasus 16 — Grafana No data` diprovisi dari berkas `grafana/dashboards/kasus-16.json`. Ketiga panelnya menampilkan "No data" walaupun Prometheus sehat.

### 2.1 Pemeriksaan di browser

**a. Rentang waktu.** Dashboard memakai rentang `now-3d` s.d. `now-2d` (tiga sampai dua hari sebelum demo). Pada rentang itu Prometheus belum memiliki sampel; panel `up` yang query dan datasource-nya benar pun kosong.

![Dashboard No data dengan rentang now-3d s.d. now-2d](img/02-dashboard-no-data.png)

![Time picker: From now-3d, To now-2d](img/03-time-picker.png)

**b. Setelah rentang diganti ke Last 15 minutes**, panel `up` berisi data, artinya Prometheus dan datasource bekerja; panel 2 dan 3 tetap No data.

![Last 15 minutes: panel up berisi data, panel 2 dan 3 tetap No data](img/04-last-15-minutes.png)

**c. Datasource panel 3.** Ikon galat panel 3 menampilkan `Datasource prometheus-bab7-lama was not found`.

![Galat datasource prometheus-bab7-lama was not found](img/05-uid-tidak-ditemukan.png)

Datasource yang tersedia hanya `Prometheus Bab 7` dan `PostgreSQL Logs Bab 6`; UID yang benar `prometheus-bab7` (terlihat di URL). Datasource diprovisi sehingga tidak dapat diubah dari UI.

![Daftar data sources](img/06-data-sources.png)

![Halaman datasource Prometheus Bab 7 dengan UID di URL](img/07-uid-datasource.png)

**d. Query panel 2 di Explore.** Panel 2 memakai `topk(5, container:cpu_usage_cores:rate5m)` dan hasilnya No data.

![Explore: query rate5m menghasilkan No data](img/08-explore-rate5m.png)

**e. Halaman Rules Prometheus.** Recording rule yang ada adalah `container:cpu_usage_cores:rate1m`, bukan `container:cpu_usage_cores:rate5m`.

![Prometheus Rules: tersedia container:cpu_usage_cores:rate1m](img/09-rules-rate1m.png)

### 2.2 Bukti dari sisi server

```bash
docker compose logs --no-log-prefix grafana 2>&1 | grep 'inserting datasource' | grep -o 'name=.*'
curl -s http://127.0.0.1:9090/api/v1/rules | jq -r '.data.groups[].rules[].name' | grep '^container:'
grep -nE '"(uid|expr|from|to)"' grafana/dashboards/kasus-16.json
```

![Log provisioning Grafana, daftar rule, dan isi kasus-16.json](img/10-bukti-server.png)

Hasil: Grafana memprovisi datasource `uid=prometheus-bab7` dan `uid=postgres-logs-bab6`; Prometheus hanya memiliki rule `container:cpu_usage_cores:rate1m` dan `container:memory_working_set_bytes:sum`. Berkas dashboard mengandung tiga kesalahan: rentang `now-3d` s.d. `now-2d` (baris 155–156), rule `...:rate5m` (baris 77), dan UID `prometheus-bab7-lama` (baris 112 dan 119).

### 2.3 Tindakan korektif: perbaiki dashboard sebagai kode

Dashboard diprovisi dengan `allowUiUpdates: false`, sehingga perbaikan permanen dilakukan di berkas JSON. Provider memeriksa berkas tiap 30 detik (`updateIntervalSeconds: 30`); agar perubahan langsung berlaku, provisioning dimuat ulang melalui API admin Grafana (kredensial dibaca dari `.env`, tidak ditampilkan).

```bash
cp grafana/dashboards/kasus-16.json /tmp/kasus-16.sebelum.json
sed -i -e 's/prometheus-bab7-lama/prometheus-bab7/g' -e 's/:rate5m/:rate1m/' -e 's/now-3d/now-15m/' -e 's/"now-2d"/"now"/' grafana/dashboards/kasus-16.json
diff -u /tmp/kasus-16.sebelum.json grafana/dashboards/kasus-16.json | grep -E '^[-+] '
set -a; source .env; set +a
curl -s -X POST -u "$GRAFANA_ADMIN_USER:$GRAFANA_ADMIN_PASSWORD" http://127.0.0.1:3000/api/admin/provisioning/dashboards/reload; echo
```

Perubahan pada `kasus-16.json`:

```diff
-          "expr": "topk(5, container:cpu_usage_cores:rate5m)",
+          "expr": "topk(5, container:cpu_usage_cores:rate1m)",
-        "uid": "prometheus-bab7-lama"
+        "uid": "prometheus-bab7"
-            "uid": "prometheus-bab7-lama"
+            "uid": "prometheus-bab7"
-    "from": "now-3d",
-    "to": "now-2d"
+    "from": "now-15m",
+    "to": "now"
```

![sed, diff, dan reload provisioning dashboard](img/11-perbaikan-json.png)

Grafana menjawab `{"message":"Dashboards config reloaded"}`. Setelah dashboard dimuat ulang, ketiga panel berisi data:

![Dashboard setelah perbaikan: ketiga panel berisi data](img/12-dashboard-pulih.png)

## 3. Jawaban Evaluasi dan Latihan Mandiri

| Pertanyaan Evaluasi | Jawaban Analisis |
|---|---|
| 1. Mengapa Prometheus menggunakan scrape model dan bukan hanya push model? | Dengan scrape (pull), Prometheus menentukan sendiri jadwal dan laju pengambilan sehingga beban tetap terkendali, dan setiap target cukup menyediakan endpoint `/metrics`. Kegagalan scrape langsung terlihat sebagai metrik `up == 0`; pada model push, target yang mati hanya "diam" dan sulit dibedakan dari sistem yang memang sepi. Daftar target juga terpusat di `prometheus.yml` atau service discovery, sehingga mudah diaudit. Push tetap berguna untuk job berumur pendek (misalnya batch) melalui Pushgateway. Pada lab ini kesehatan tiga target terlihat di `/api/v1/targets`, dipakai panel `up`, dan dijaga alert `TargetDown` (`up == 0` selama 1 menit). |
| 2. Apa dampak scrape_interval terlalu kecil terhadap storage dan network? | Jumlah sampel per detik sebanding dengan jumlah deret dibagi interval. Interval 1 detik menghasilkan 15 kali lebih banyak sampel dibanding 15 detik (nilai di lab ini), sehingga ukuran TSDB di disk, memori *head block*, dan CPU untuk kompresi serta query ikut naik. Trafik jaringan dan beban target juga naik karena setiap scrape mengirim seluruh eksposisi metrik; cAdvisor menghasilkan banyak deret per container sehingga dampaknya besar. Selain itu `scrape_timeout` tidak boleh melebihi `scrape_interval`, sehingga interval yang terlalu kecil membuat target yang lambat merespons gagal di-scrape dan muncul sebagai `up == 0`. |
| 3. Mengapa rate diperlukan untuk counter seperti node_cpu_seconds_total? | Counter hanya bertambah: `node_cpu_seconds_total` adalah total detik CPU sejak host menyala, dan kembali ke nol saat restart. Nilai mentahnya tidak menunjukkan kondisi saat ini. `rate()` menghitung kenaikan per detik dalam jendela waktu dan menangani reset counter, sehingga menghasilkan pemakaian CPU sesungguhnya. Pada lab ini recording rule `instance:node_cpu_utilisation:ratio_rate5m` memakai `rate(node_cpu_seconds_total{mode="idle"}[5m])`, dan `container:cpu_usage_cores:rate1m` memakai `rate(container_cpu_usage_seconds_total[1m])`. Jendela rate harus memuat minimal dua sampel; praktik umumnya minimal 4× `scrape_interval`, sehingga dengan interval 15 detik `[1m]` sudah memadai. |
| 4. Apa indikator awal container mengalami memory pressure? | Indikator awalnya: `container_memory_working_set_bytes` terus naik mendekati batas memori container (`container_spec_memory_limit_bytes`); page cache menyusut karena kernel mulai me-reclaim; laju *major page fault* naik (`rate(container_memory_failures_total{failure_type="pgmajfault"}[5m])`); dan waktu tunggu akibat kekurangan memori (PSI) mulai muncul (`rate(container_pressure_memory_waiting_seconds_total[5m])` > 0). Tanda lanjutnya: kejadian OOM (`container_oom_events_total`), container restart, dan latensi aplikasi naik. Semua metrik tersebut tersedia di cAdvisor v0.60.5 pada lab ini (diperiksa lewat API Prometheus pada 29 November 2026). Di tingkat host, `node_memory_MemAvailable_bytes` yang turun dipantau oleh alert `HostLowAvailableMemory` pada lab ini. Panel Top 5 memori container memakai rule `container:memory_working_set_bytes:sum`. |
| 5. Bagaimana menghubungkan alert metrics dengan pencarian log? | Pakai identitas dan rentang waktu yang sama. Alert membawa label dan waktu mulai, misalnya `name` pada `ContainerHighCPU` atau `instance`/`job` pada `TargetDown`; label container dicocokkan dengan nama container pada log Bab 6 (`data->>'container_name'`) dalam jendela waktu yang sama (perhatikan zona waktu: log disimpan dalam UTC). Lab ini menyediakan `scripts/mark-load-window.sh`, yang menjalankan beban CPU lalu mencetak jendela waktunya dalam UTC, dan `queries/correlate-logs.sql` untuk menghitung log dan jumlah ERROR/CRITICAL per menit per container. Datasource `PostgreSQL Logs Bab 6` juga tersedia di Grafana, sehingga panel metrik dan panel log dapat ditaruh di dashboard yang sama. Korelasi paling kuat dicapai bila aplikasi menyertakan `request_id`/`trace_id` di log dan anotasi alert berisi tautan ke pencarian log. |

## 4. Laporan Analisis Wajib

- **Masalah & Diagnosis:** Masalah yang dianalisis adalah kasus poin 16 yang ditugaskan: dashboard `Kasus 16` menampilkan "No data" pada semua panel walaupun stack monitoring sehat. Pemeriksaan dilakukan bertahap untuk memisahkan penyebab. (1) Rentang waktu: dengan `Last 15 minutes`, panel `up` berisi data, membuktikan rentang `now-3d` s.d. `now-2d` salah dan datasource utama bekerja. (2) Datasource: panel 3 menunjuk UID `prometheus-bab7-lama` yang tidak ada; log provisioning Grafana dan halaman datasource menunjukkan UID yang benar `prometheus-bab7`. (3) Query: Explore memperlihatkan panel 2 memakai `container:cpu_usage_cores:rate5m`, sedangkan halaman Rules dan API Prometheus hanya memiliki `...:rate1m`. Ketiga kesalahan diperbaiki di `kasus-16.json`, provisioning dimuat ulang, dan semua panel kembali berisi data.
- **Risiko Keamanan/Operasional:** Panel "No data" mudah disalahartikan sebagai "tidak ada masalah", padahal pemantauan sedang buta. Dashboard yang salah tidak memicu alert apa pun, sehingga insiden dapat terlewat. Perubahan nama datasource atau recording rule tanpa memperbarui dashboard juga memutus panel secara diam-diam. Dari sisi keamanan, API admin Grafana dan kredensial admin di `.env` harus dibatasi. Prometheus tidak mengaktifkan autentikasi secara bawaan (perlu web config TLS/basic auth atau reverse proxy), sehingga lab ini hanya mempublikasikannya (dan Grafana) ke `127.0.0.1`; cAdvisor dan Node Exporter tidak dipublikasikan sama sekali dan hanya dapat dijangkau di jaringan `bab7-monitoring-net`. cAdvisor berjalan `privileged: true` dengan mount filesystem host, sehingga kompromi pada container itu setara dengan akses luas ke host.
- **Rekomendasi Production:**
  - Kelola dashboard, datasource, dan rule sebagai kode yang direview, dengan UID datasource tetap; validasi dashboard di CI terhadap daftar datasource dan nama rule yang ada.
  - Uji recording rule dan alert dengan `promtool test rules` (lab ini sudah memiliki berkas `prometheus/tests/`).
  - Tambahkan alert untuk kondisi "tidak ada data", misalnya `absent()` pada metrik kunci, serta pantau `prometheus_rule_evaluation_failures_total`.
  - Lindungi Grafana dengan SSO/role, ganti kredensial admin bawaan, dan letakkan Prometheus/cAdvisor di balik reverse proxy dengan autentikasi bila diakses dari luar host.
