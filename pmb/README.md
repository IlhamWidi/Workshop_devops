# Laporan Praktikum PMB DevSecOps Lab — Skenario 22: Timeout Dependency

| | |
|---|---|
| **Nama** | Ilham Widi Mahendra |
| **NRP** | 3126640023 |
| **Kelas** | D4 RPL-LJ IT B |
| **Institusi** | Politeknik Elektronika Negeri Surabaya |
| **Lingkungan** | VM VirtualBox Debian 13 (trixie), Docker Engine 26.1.5, Docker Compose 2.26.1, Fluent Bit 4.2.8, PostgreSQL 16 |
| **Paket lab** | PMB DevSecOps Laboratory v1.0.0 (aplikasi lab Bab 6 — Centralized Logging dengan Fluent Bit dan PostgreSQL) |
| **Tanggal eksekusi** | 24 November 2026 |
| **Kasus (Paket B)** | Skenario 22 — Timeout dependency (Skenario 2 pada README lab, Tahap B *failure injection*), dengan Tahap A sebagai baseline dan Tahap C sebagai recovery |

> Blok keluaran adalah isi asli berkas evidence dari run 24 November 2026 (`reports/`), hanya spasi di akhir baris yang dibuang; baris yang dilewati ditandai. Waktu pada database dan log dalam UTC (jam VM = WIB, UTC+7). Akun dan data pendaftar bersifat sintetis; `.env` dan kredensial tidak disertakan.

## 1. Narasi dan Arsitektur

Portal PMB menerima keluhan bahwa sebagian pendaftaran tidak pernah selesai diverifikasi, padahal seluruh container hidup. Sebagai tim operasi dan keamanan, sumber gangguan (autentikasi, API, database transaksi, atau worker) harus dibuktikan dari event pada centralized logging dan status transaksi, bukan dari status container.

| Service | Fungsi | Akses host |
|---|---|---|
| `registration-api` | UI, sesi, validasi, dan pendaftaran | `127.0.0.1:8080` |
| `auth-service` | Autentikasi internal akun lab | Tidak dipublikasikan |
| `verification-worker` | Verifikasi asinkron dan simulasi retry | Tidak dipublikasikan |
| `app-db` | Data transaksi pendaftaran | Tidak dipublikasikan |
| `fluent-bit` | Collector, buffer, dan routing log | `127.0.0.1:24224`, `127.0.0.1:2020` |
| `log-db` | Penyimpanan log `tag`, `time`, dan `data` JSONB | Tidak dipublikasikan |

Ketiga service aplikasi menulis event JSON ke `stdout`. Docker logging driver `fluentd` (`fluentd-async: "true"`, tag `pmb.<nama container>`) meneruskannya ke Fluent Bit, lalu Fluent Bit menyimpannya ke tabel `logs.fluentbit` di `log-db`. Setiap request membawa `request_id` (header `X-Request-ID`) yang juga disimpan pada transaksi di `app-db`, sehingga satu transaksi dapat ditelusuri lintas service.

## 2. Status Layanan dan Checksum Konfigurasi

```bash
docker compose ps --format 'table {{.Service}}\t{{.Image}}\t{{.Status}}'
```

Status saat evidence dikumpulkan (`compose-ps.txt`). Semua container dibuat dan berjalan sejak 4 menit sebelumnya, jadi tidak ada yang restart selama Tahap A–C. Empat service *healthy*; `fluent-bit` dan `verification-worker` tidak memiliki healthcheck sehingga hanya berstatus `Up`.

```text
NAME                            IMAGE                         COMMAND                  SERVICE               CREATED         STATUS                   PORTS
pmb-lab-app-db-1                postgres:16-alpine            "docker-entrypoint.s…"   app-db                4 minutes ago   Up 4 minutes (healthy)
pmb-lab-auth-service-1          pmb-lab-auth-service          "gunicorn --bind 0.0…"   auth-service          4 minutes ago   Up 4 minutes (healthy)
pmb-lab-fluent-bit-1            fluent/fluent-bit:4.2.8       "/fluent-bit/bin/flu…"   fluent-bit            4 minutes ago   Up 4 minutes             127.0.0.1:2020->2020/tcp, 127.0.0.1:24224->24224/tcp
pmb-lab-log-db-1                postgres:16-alpine            "docker-entrypoint.s…"   log-db                4 minutes ago   Up 4 minutes (healthy)
pmb-lab-registration-api-1      pmb-lab-registration-api      "gunicorn --bind 0.0…"   registration-api      4 minutes ago   Up 4 minutes (healthy)   127.0.0.1:8080->8080/tcp, 8081/tcp
pmb-lab-verification-worker-1   pmb-lab-verification-worker   "python worker.py"       verification-worker   4 minutes ago   Up 4 minutes
```

Checksum konfigurasi yang dipakai saat run (`config-sha256.txt`):

```text
38970c85fb7ea7de3d23d5c8b89f4a37c72b7ddba2f6760d0b2946f3cae5dfc8  compose.yaml
3208265779fedcc782027c70fcad910910f4aa8f77774e12852f8464aa053929  app/auth_service.py
6a8ebd2bfecb43939564724c0a5493f55d263039f4e2622bd7761515edb0a554  app/common.py
1286e2bd630279fb7d16876520e5ceda84220649c9e076097f201608711f129c  app/registration_api.py
f202d1ff1dc32e69b6a857692326b38d4f3f44c9ab2636ea65a190f185dc3dde  app/worker.py
c18a8d93144e96a1bda9804c552a5f8b0ab0e7adcca7d80e42803c0d977506f9  app/requirements.txt
ce90c4aeff7f0a928866cc957e00e051e056d155f542c9f84a53c418fdcda3f8  fluent-bit/fluent-bit.conf
182c9557c055da6321080ba54940829331febd6e130045aae2ff7b1ac1fe93c1  init-app/01-init-app.sh
4614c85f4a4eae7e4bfa9ad1b0c019a17465dd206d6908f8036bc50c9bb28221  init-log/01-init-log.sh
7f9e74db96a60cfafa82ff58d77142015347398405f5d1255a057adc6312bf21  queries/incident-analysis.sql
```

Run memakai salinan kerja paket lab. Dari 34 berkas pada `MANIFEST.sha256`, 32 identik dengan paket asli, termasuk `app/*.py`, skrip init, dan `queries/incident-analysis.sql` di atas. Dua berkas sengaja diubah:

| Berkas | Perubahan | Alasan |
|---|---|---|
| `compose.yaml` | Jaringan `edge-net` hanya untuk `registration-api` dan `fluent-bit` | Dua service ini mem-publish port ke host, sedangkan jaringan aslinya `internal: true` |
| `fluent-bit/fluent-bit.conf` | `Health_Check On` dan `storage.metrics on` | `/api/v1/health` dipakai README dan `verify.sh`; `/api/v1/storage` menampilkan pemakaian buffer |
| `fluent-bit/fluent-bit.conf` | `Retry_Limit no_limits`, `scheduler.base 3`, `scheduler.cap 15` | Bawaan `Retry_Limit` 1 membuang chunk setelah satu retry gagal |

Dua skrip bantu ditambahkan tanpa mengubah data aplikasi maupun log: `scripts/trace.sh` (kronologi satu request ID) dan `scripts/alat-demo.sh` (fungsi `rid_dari`, `papp`, `warn_pertama`, `durasi`, dan `bukti`; hanya `bukti` yang menulis berkas, yaitu ke `reports/`).

## 3. Tahap A — Baseline (mode `none`)

```bash
./scripts/demo-normal.sh | tee reports/demo-A.txt
RID_A=$(rid_dari reports/demo-A.txt); echo "RID_A=$RID_A"
./scripts/trace.sh "$RID_A"
```

```text
[PASS] Portal PMB siap
[INFO] Request ID: REQ-e67070f70fb24fdba1f458666fdaac88
              public_id               |  status  | attempt | failure_code |              request_id
--------------------------------------+----------+---------+--------------+--------------------------------------
 02df0781-ec03-4a67-ad5c-6c5e1d34a5fc | VERIFIED |       1 |              | REQ-e67070f70fb24fdba1f458666fdaac88
(1 row)

[PASS] Demo normal selesai. Status yang diharapkan: VERIFIED.
```

```text
== Transaksi pada app-db ==
              public_id               |  status  | attempt | failure_code |              request_id              |    submitted_at     |     updated_at
--------------------------------------+----------+---------+--------------+--------------------------------------+---------------------+---------------------
 02df0781-ec03-4a67-ad5c-6c5e1d34a5fc | VERIFIED |       1 |              | REQ-e67070f70fb24fdba1f458666fdaac88 | 2026-11-24 05:55:33 | 2026-11-24 05:55:35
(1 row)

== Kronologi event pada centralized log (log-db) ==
    waktu_record     |   waktu_event_aplikasi   |       service       |       event_name       | severity | attempt | error_code
---------------------+--------------------------+---------------------+------------------------+----------+---------+------------
 2026-11-24 05:55:32 | 2026-11-24T05:55:32.887Z | registration-api    | registration_submitted | INFO     |         |
 2026-11-24 05:55:32 | 2026-11-24T05:55:32.887Z | registration-api    | http_request           | INFO     |         |
 2026-11-24 05:55:33 | 2026-11-24T05:55:33.440Z | verification-worker | verification_started   | INFO     |         |
 2026-11-24 05:55:34 | 2026-11-24T05:55:34.550Z | verification-worker | verification_completed | INFO     | 1       |
(4 rows)
```

Baseline: transaksi `VERIFIED` pada attempt 1 dengan urutan event `registration_submitted` → `http_request` → `verification_started` → `verification_completed`. Waktu penyelesaian sekitar 1,7 detik (`05:55:32.887Z` → `05:55:34.550Z`).

## 4. Tahap B — Failure Injection (mode `timeout`)

`demo-incident.sh` mengaktifkan mode `timeout`, lalu login dan mengirim pendaftaran baru. Diagnosis hanya memakai status transaksi dan centralized log, tanpa membaca kode aplikasi.

```bash
./scripts/demo-incident.sh | tee reports/demo-B.txt
RID_B=$(rid_dari reports/demo-B.txt); echo "RID_B=$RID_B"
docker compose ps --format 'table {{.Service}}\t{{.Status}}'
papp -c 'SELECT status, count(*) AS jumlah FROM registrations GROUP BY status ORDER BY status;'
warn_pertama 5
./scripts/trace.sh "$RID_B"
durasi "$RID_B"
```

```text
[PASS] Portal PMB siap
[INFO] Request ID: REQ-2b7bf1919b5f4e9681d4f6febfa85aa5
              public_id               | status | attempt |  failure_code  |              request_id
--------------------------------------+--------+---------+----------------+--------------------------------------
 61ad40d3-aedf-4a8c-8974-61c942af9f9b | FAILED |       3 | VERIFY-TIMEOUT | REQ-2b7bf1919b5f4e9681d4f6febfa85aa5
(1 row)

[INFO] Gunakan request ID di atas pada queries/incident-analysis.sql.
[PASS] Demo insiden selesai. Status yang diharapkan: FAILED / VERIFY-TIMEOUT.
```

**Service yang menghasilkan WARN/ERROR.** Hasil query 1 dan 3 `queries/incident-analysis.sql` (`incident-analysis-B.txt`): ketiga service mengirim log ke centralized logging, tetapi hanya `verification-worker` yang mencatat `WARN` dan `ERROR`.

```text
                tag                | total_event
-----------------------------------+-------------
 pmb.pmb-lab-registration-api-1    |         137
 pmb.pmb-lab-auth-service-1        |          61
 pmb.pmb-lab-verification-worker-1 |          10
(3 rows)
```

```text
       service       | severity | total
---------------------+----------+-------
 verification-worker | WARN     |     3
 verification-worker | ERROR    |     1
(2 rows)
```

Potongan event di sekitar insiden (query 2, urut dari yang terbaru). Pada jendela yang sama, `auth-service` mencatat `login_success` dan `registration-api` hanya mencatat event `INFO`. `login_success` memakai request ID milik permintaan login, berbeda dari ID pendaftaran, karena setiap request mendapat ID sendiri:

```text
        time         |       service       | severity |       event_name       |              request_id              |           registration_id            |   error_code
---------------------+---------------------+----------+------------------------+--------------------------------------+--------------------------------------+----------------
… [baris lain dipangkas] …
 2026-11-24 05:56:19 | verification-worker | ERROR    | dependency_timeout     | REQ-2b7bf1919b5f4e9681d4f6febfa85aa5 | 61ad40d3-aedf-4a8c-8974-61c942af9f9b | VERIFY-TIMEOUT
 2026-11-24 05:56:18 | verification-worker | WARN     | verification_retry     | REQ-2b7bf1919b5f4e9681d4f6febfa85aa5 | 61ad40d3-aedf-4a8c-8974-61c942af9f9b |
 2026-11-24 05:56:18 | registration-api    | INFO     | http_request           | REQ-c1361c666efe4f188ccfab68923a97cc |                                      |
 2026-11-24 05:56:17 | verification-worker | WARN     | verification_retry     | REQ-2b7bf1919b5f4e9681d4f6febfa85aa5 | 61ad40d3-aedf-4a8c-8974-61c942af9f9b |
 2026-11-24 05:56:15 | verification-worker | WARN     | verification_retry     | REQ-2b7bf1919b5f4e9681d4f6febfa85aa5 | 61ad40d3-aedf-4a8c-8974-61c942af9f9b |
 2026-11-24 05:56:15 | verification-worker | INFO     | verification_started   | REQ-2b7bf1919b5f4e9681d4f6febfa85aa5 | 61ad40d3-aedf-4a8c-8974-61c942af9f9b |
 2026-11-24 05:56:14 | registration-api    | INFO     | http_request           | REQ-2b7bf1919b5f4e9681d4f6febfa85aa5 |                                      |
 2026-11-24 05:56:14 | registration-api    | INFO     | http_request           | REQ-5906e37f5d564ec7b8e6478e1b9dec3d |                                      |
 2026-11-24 05:56:14 | registration-api    | INFO     | http_request           | REQ-ca7f3322d92d4869bad15347cd292112 |                                      |
 2026-11-24 05:56:14 | registration-api    | INFO     | http_request           | REQ-a3164b36ff2e4d12a6fc315b96d6eaa6 |                                      |
 2026-11-24 05:56:14 | registration-api    | INFO     | http_request           | REQ-8bc7c5bd069045049f5ec6bc890c280f |                                      |
 2026-11-24 05:56:14 | registration-api    | INFO     | registration_submitted | REQ-2b7bf1919b5f4e9681d4f6febfa85aa5 | 61ad40d3-aedf-4a8c-8974-61c942af9f9b |
 2026-11-24 05:56:14 | auth-service        | INFO     | login_success          | REQ-a3164b36ff2e4d12a6fc315b96d6eaa6 |                                      |
```

**Kronologi request ID insiden** (`trace-B.txt`):

```text
== Transaksi pada app-db ==
              public_id               | status | attempt |  failure_code  |              request_id              |    submitted_at     |     updated_at
--------------------------------------+--------+---------+----------------+--------------------------------------+---------------------+---------------------
 61ad40d3-aedf-4a8c-8974-61c942af9f9b | FAILED |       3 | VERIFY-TIMEOUT | REQ-2b7bf1919b5f4e9681d4f6febfa85aa5 | 2026-11-24 05:56:15 | 2026-11-24 05:56:19
(1 row)

== Kronologi event pada centralized log (log-db) ==
    waktu_record     |   waktu_event_aplikasi   |       service       |       event_name       | severity | attempt |   error_code
---------------------+--------------------------+---------------------+------------------------+----------+---------+----------------
 2026-11-24 05:56:14 | 2026-11-24T05:56:14.603Z | registration-api    | registration_submitted | INFO     |         |
 2026-11-24 05:56:14 | 2026-11-24T05:56:14.604Z | registration-api    | http_request           | INFO     |         |
 2026-11-24 05:56:15 | 2026-11-24T05:56:15.947Z | verification-worker | verification_started   | INFO     |         |
 2026-11-24 05:56:15 | 2026-11-24T05:56:15.978Z | verification-worker | verification_retry     | WARN     | 1       |
 2026-11-24 05:56:17 | 2026-11-24T05:56:16.997Z | verification-worker | verification_retry     | WARN     | 2       |
 2026-11-24 05:56:18 | 2026-11-24T05:56:18.051Z | verification-worker | verification_retry     | WARN     | 3       |
 2026-11-24 05:56:19 | 2026-11-24T05:56:19.368Z | verification-worker | dependency_timeout     | ERROR    | 3       | VERIFY-TIMEOUT
(7 rows)
```

Worker mulai memverifikasi pada `05:56:15.947Z`, mencatat `verification_retry` (`WARN`) pada attempt 1, 2, dan 3 dengan jeda sekitar 1 detik, lalu `dependency_timeout` (`ERROR`, `VERIFY-TIMEOUT`) pada `05:56:19.368Z`. Transaksi berakhir `FAILED` pada attempt 3, sekitar 4,8 detik setelah pendaftaran dikirim. Sepanjang waktu itu semua container tetap `Up`.

## 5. Tahap C — Recovery

```bash
./scripts/set-incident.sh none | tail -n 1
./scripts/demo-normal.sh | tee reports/demo-C.txt | tail -n 5
RID_C=$(rid_dari reports/demo-C.txt); papp -c 'SELECT status, attempt, failure_code, request_id FROM registrations ORDER BY submitted_at;'
```

```text
[PASS] Portal PMB siap
[INFO] Request ID: REQ-b241d362de9845e7acbd316bdf037a89
              public_id               |  status  | attempt | failure_code |              request_id
--------------------------------------+----------+---------+--------------+--------------------------------------
 26970699-db2c-40d2-80a4-2f2f9a6541b9 | VERIFIED |       1 |              | REQ-b241d362de9845e7acbd316bdf037a89
(1 row)

[PASS] Demo normal selesai. Status yang diharapkan: VERIFIED.
```

Status ketiga transaksi pada `app-db` (`registration-status.txt`):

```text
              public_id               |  status  | attempt |  failure_code  |              request_id              |          updated_at
--------------------------------------+----------+---------+----------------+--------------------------------------+-------------------------------
 02df0781-ec03-4a67-ad5c-6c5e1d34a5fc | VERIFIED |       1 |                | REQ-e67070f70fb24fdba1f458666fdaac88 | 2026-11-24 05:55:34.544494+00
 61ad40d3-aedf-4a8c-8974-61c942af9f9b | FAILED   |       3 | VERIFY-TIMEOUT | REQ-2b7bf1919b5f4e9681d4f6febfa85aa5 | 2026-11-24 05:56:19.361947+00
 26970699-db2c-40d2-80a4-2f2f9a6541b9 | VERIFIED |       1 |                | REQ-b241d362de9845e7acbd316bdf037a89 | 2026-11-24 05:57:51.532617+00
(3 rows)
```

Transaksi baru `VERIFIED` pada attempt 1 dalam sekitar 1,9 detik (`trace-C.txt`: `05:57:49.665Z` → `05:57:51.540Z`), dengan urutan event yang sama dengan baseline. Transaksi insiden tetap `FAILED`, karena worker hanya mengambil pendaftaran berstatus `SUBMITTED` dan README lab menyatakan pendaftaran `FAILED` sengaja tidak diproses ulang otomatis. Pemrosesan ulang otomatis tanpa kontrol juga berisiko memverifikasi ganda atau membebani dependency yang baru pulih.

Usulan penanganan transaksi yang gagal:

- **Retry terkontrol:** simpan `next_retry_at` dan jumlah percobaan, ulangi dengan backoff eksponensial + jitter sampai batas tertentu, hanya untuk kode kegagalan sementara seperti `VERIFY-TIMEOUT`, dan pakai `registration_id` sebagai kunci idempoten.
- **Dead-letter queue:** setelah batas retry, pindahkan transaksi ke antrean/tabel dead-letter beserta `request_id` dan alasan kegagalan, beri alert bila jumlahnya naik, lalu *replay* setelah dependency sehat dengan jejak audit (siapa, kapan, hasil).

## 6. Evidence Akhir dan Pemeriksaan Secret

```bash
bukti "$RID_A" "$RID_B" "$RID_C" > /tmp/bukti.log 2>&1; tail -n 1 reports/verify.txt; ls reports
```

`bukti` menjalankan `collect-evidence.sh`, `trace.sh`, query dosen untuk tiap request ID, dan `verify.sh`.

Request ID yang diinvestigasi (`request-id.txt`; baris `backlog` kosong karena Tahap D tidak dijalankan):

```text
baseline=REQ-e67070f70fb24fdba1f458666fdaac88
insiden=REQ-2b7bf1919b5f4e9681d4f6febfa85aa5
recovery=REQ-b241d362de9845e7acbd316bdf037a89
backlog=
```

Hasil `verify.sh` (`verify.txt`):

```text
[PASS] Fluent Bit siap
[PASS] Portal PMB siap
[INFO] Pendaftaran: 3
[INFO] Record log: 210
[PASS] Service sehat, transaksi tersedia, log tersimpan, dan pemeriksaan secret bersih.
```

Pemeriksaan indikasi secret pada payload log (query 6) dan preview data untuk retensi (query 7):

```text
 time | tag | suspicious_message
------+-----+--------------------
(0 rows)

Time: 5.470 ms
 candidate_for_deletion
------------------------
                      0
(1 row)
```

Metrik internal Fluent Bit saat evidence dikumpulkan (`fluent-bit-metrics.json`, diformat ulang dengan indentasi):

```json
{
  "input": {
    "forward.0": {
      "records": 208,
      "bytes": 64331
    },
    "storage_backlog.1": {
      "records": 0,
      "bytes": 0
    }
  },
  "filter": {},
  "output": {
    "pgsql.0": {
      "proc_records": 205,
      "proc_bytes": 63427,
      "errors": 0,
      "retries": 0,
      "retries_failed": 0,
      "dropped_records": 0,
      "retried_records": 0
    },
    "stdout.1": {
      "proc_records": 205,
      "proc_bytes": 63427,
      "errors": 0,
      "retries": 0,
      "retries_failed": 0,
      "dropped_records": 0,
      "retried_records": 0
    }
  }
}
```

Selama run, output `pgsql.0` tidak mencatat error, retry, maupun record yang dibuang (`errors`, `retries`, dan `dropped_records` bernilai 0).

## 7. Jawaban Pertanyaan Analitis

| Pertanyaan | Jawaban |
|---|---|
| 1. Mengapa status container `Up` tidak membuktikan fungsi bisnis sehat? | `Up`/`healthy` hanya membuktikan proses hidup dan endpoint health menjawab. Pada Tahap B keenam container tetap `Up` (empat *healthy*), tetapi transaksi insiden berakhir `FAILED / VERIFY-TIMEOUT`. Kegagalan ada pada dependency yang dipanggil worker dan hanya terlihat dari event aplikasi (`verification_retry`, `dependency_timeout`) serta status transaksi. Karena itu kesehatan layanan perlu diukur juga dengan indikator bisnis, misalnya rasio transaksi `FAILED` per menit. |
| 2. Apa perbedaan event time, waktu penerimaan collector, dan waktu penyimpanan database? | Ketiganya waktu yang berbeda. *Event time* adalah `timestamp` di JSON yang dibuat aplikasi saat event terjadi (presisi milidetik, kolom `waktu_event_aplikasi`). Kolom `time` pada `logs.fluentbit` adalah timestamp yang ditetapkan Docker logging driver saat membaca baris `stdout`; Fluent Bit meneruskannya apa adanya, sehingga waktu penerimaan oleh collector sendiri tidak tercatat. Karena opsi `fluentd-sub-second-precision` tidak diaktifkan (bawaan `false`), `time` hanya sampai detik: pada `trace-B`, `verification_retry` attempt 2 ber-*event time* `05:56:16.997Z`, tetapi `time`-nya `05:56:17`. Waktu penyimpanan ke database (saat `INSERT`) juga tidak dicatat, sehingga keterlambatan pengiriman, misalnya saat backlog, tidak terlihat. Kronologi karena itu disusun dari *event time* dan `request_id`; untuk mengukur latensi pipeline perlu kolom tambahan seperti `ingested_at DEFAULT now()`. |
| 3. Mengapa nama dan email tidak dimasukkan ke structured log? | Prinsip minimisasi data. Log disalin ke banyak tempat (collector, buffer disk, database log, cadangan) dengan hak akses dan retensi yang berbeda dari database transaksi, sehingga data pribadi di log memperluas risiko kebocoran dan sulit dihapus. Untuk korelasi cukup pengenal buram seperti `request_id` dan `registration_id`. Evidence status transaksi juga dikumpulkan tanpa nama dan email, dan pemeriksaan secret menghasilkan 0 temuan. |
| 4. Apa risiko penggunaan `request_id` dari client tanpa validasi? | Tanpa validasi, client dapat menyisipkan karakter yang merusak format log (*log injection*), mengirim ID sangat panjang yang membebani penyimpanan, atau memakai ulang ID transaksi lain sehingga kronologi tercampur dan penyelidikan tersesat. Aplikasi lab hanya menerima ID dengan pola terbatas (8–128 karakter alfanumerik dan `._:-`); di luar itu ID dibuat baru oleh server. Meski lolos validasi, ID dari client tetap bukan bukti identitas dan dapat ditiru, sehingga korelasi penting sebaiknya memakai ID buatan server. |
| 5. Apa yang terjadi bila buffer Fluent Bit mencapai batas 256 MB? | Menurut dokumentasi Fluent Bit, bila `storage.total_limit_size` (256M pada output `pgsql`) tercapai, chunk terlama pada antrean output itu dibuang, sehingga log hilang tanpa galat di aplikasi. Hal ini lebih mungkin terjadi karena `Retry_Limit no_limits`: chunk yang terus ditolak database akan menumpuk. Di sisi Docker, `fluentd-buffer-limit: "4096"` membatasi event yang ditahan di memori saat Fluent Bit tidak terjangkau; bila penuh, penulisan log gagal dan event hilang. Batas ini tidak diuji sampai penuh, sehingga pemakaian buffer (`/api/v1/storage`) dan jumlah retry perlu diberi alert. |
| 6. Bagaimana mendeteksi duplikasi record setelah retry? | Kelompokkan baris yang isinya identik, misalnya `tag`, `time`, dan `data->>'log'`, lalu tampilkan yang `HAVING count(*) > 1` (seperti `queries/duplicates.sql` pada Bab 6). Untuk event aplikasi dapat juga dikelompokkan per `request_id`, `event_name`, `attempt`, dan *event time*. Pencegahannya membutuhkan `event_id` unik per event dan indeks unik di penyimpanan (`INSERT ... ON CONFLICT DO NOTHING`), karena pengiriman Fluent Bit bersifat *at-least-once*. |
| 7. Kapan PostgreSQL tidak lagi sesuai sebagai backend log utama? | Saat laju tulis sangat tinggi, retensi panjang membuat tabel dan indeks membengkak, pencarian teks bebas dan agregasi atas JSONB besar menjadi lambat, atau dibutuhkan ketersediaan tinggi dan skala horizontal. Pada kondisi itu backend khusus seperti Loki, OpenSearch, atau ClickHouse lebih tepat. PostgreSQL tetap cocok untuk volume kecil sampai menengah dan untuk korelasi dengan data transaksi seperti pada lab ini. |
| 8. Kontrol apa yang harus ditambahkan sebelum arsitektur serupa dipakai pada produksi? | TLS/mTLS antara driver, Fluent Bit, dan database; kredensial di secret manager (pada lab, kredensial lewat environment Compose terlihat melalui `docker inspect`); HTTPS dan *secure cookie*; alert untuk pipeline log (retry, record dibuang, pemakaian buffer) dan untuk rasio transaksi gagal; retensi, partisi, dan backup database log; role baca-saja untuk analis; sinkronisasi waktu (NTP); rate limiting; log audit *append-only*; serta *egress filtering* untuk service yang terhubung ke `edge-net`. |

## 8. Laporan Analisis Wajib

- **Masalah & Diagnosis:** Pada mode `timeout`, semua container tetap `Up`, tetapi pendaftaran baru tidak pernah `VERIFIED`. Diagnosis dilakukan dari data, bukan kode: (1) `app-db` menunjukkan transaksi `REQ-2b7bf191…` berstatus `FAILED`, attempt 3, `VERIFY-TIMEOUT`; (2) query 1 membuktikan ketiga service mengirim log, jadi pipeline log tidak buta; (3) query 3 menunjukkan satu-satunya sumber `WARN`/`ERROR` adalah `verification-worker` (3 `WARN`, 1 `ERROR`); (4) kronologi `request_id` merekonstruksi `verification_started` → `verification_retry` ×3 → `dependency_timeout`; (5) `auth-service` mencatat `login_success`, `registration-api` hanya `INFO`, dan `app-db` menyimpan serta memperbarui transaksi. Kesimpulan: sumber gangguan adalah dependency verifikasi yang dipanggil worker (timeout setelah 3 retry); autentikasi, API, dan database transaksi sehat. Setelah mode dikembalikan ke `none`, transaksi baru `VERIFIED`, sedangkan transaksi `FAILED` tetap gagal.
- **Risiko Keamanan/Operasional:** Kegagalan bisnis terjadi diam-diam karena semua indikator container hijau, sehingga calon mahasiswa yang pendaftarannya `FAILED` tidak terlayani tanpa ada yang tahu. Retry yang terus memanggil dependency bermasalah dapat memperparah beban. Pengiriman log bersifat *at-least-once* sehingga duplikat mungkin terjadi, dan log dapat hilang bila buffer penuh. `request_id` dari client dapat ditiru, kredensial database terlihat melalui `docker inspect`, dan dua service di `edge-net` memiliki rute keluar.
- **Rekomendasi Production:**
  - Buat alert dari data bisnis dan log, misalnya rasio `FAILED`/`VERIFY-TIMEOUT` dan jumlah `WARN`/`ERROR` per service per menit.
  - Lengkapi pemanggilan dependency dengan timeout, retry dengan backoff + jitter, dan *circuit breaker*; tangani transaksi gagal dengan retry terkontrol atau dead-letter queue beraudit.
  - Tambahkan *readiness check* yang memeriksa dependency penting, terpisah dari *liveness check*, agar gangguan dependency terlihat tanpa membuat container di-restart.
  - Terapkan tracing terdistribusi (misalnya OpenTelemetry) dengan `request_id`/`trace_id` buatan server, simpan kredensial di secret manager, dan aktifkan TLS pada jalur log.

## 9. Keterbatasan Pengujian

- Tahap D (resilience logging saat `log-db` dihentikan) tidak dijalankan pada run ini, sehingga pengiriman backlog PMB setelah database log pulih belum dibuktikan. Mekanisme serupa (buffer filesystem dan `Retry_Limit no_limits`) dibuktikan pada laporan Bab 6.
- Setiap tahap hanya memakai satu transaksi; tidak ada uji beban, dan batas buffer 256 MB tidak diuji sampai penuh.
- Pengiriman log bersifat *at-least-once*, bukan *exactly-once*; pemeriksaan duplikat tidak termasuk evidence run ini.
- Kolom `time` hanya berpresisi detik dan tabel log tidak menyimpan waktu `INSERT`, sehingga urutan dalam detik yang sama memakai *event time* aplikasi dan latensi pipeline tidak terukur.
- Pemeriksaan secret berbasis pola (query 6). Hasil 0 temuan berarti pola yang dicari tidak ditemukan, bukan jaminan log bebas data sensitif.
- Mode `timeout` adalah simulasi dependency di dalam lab, bukan layanan eksternal sungguhan. Kredensial database diteruskan lewat environment Compose; ini batasan desain lab, bukan praktik produksi.
