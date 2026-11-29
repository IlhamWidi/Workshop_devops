# Laporan Praktikum Bab 6 — Centralized Logging dengan Fluent Bit dan PostgreSQL

| | |
|---|---|
| **Nama** | Ilham Widi Mahendra |
| **NRP** | 3126640023 |
| **Kelas** | D4 RPL-LJ IT B |
| **Institusi** | Politeknik Elektronika Negeri Surabaya |
| **Lingkungan** | VM VirtualBox Debian 13 (trixie), Docker Engine 26.1.5, Docker Compose 2.26.1, Fluent Bit 4.2.8, PostgreSQL 16 |
| **Tanggal eksekusi** | 24 November 2026 (demo kasus); 29 November 2026 (query soal evaluasi 5) |
| **Kasus (Paket B)** | Poin 6 — Galat permission pada schema/table |
| **Modul** | [bab-06.md](https://github.com/ferryas-pens/devsecops/blob/main/bab-06.md) dan [cheatsheet Bab 6](https://github.com/ferryas-pens/devsecops/blob/main/cheatsheets/bab-06-cs.md) |

> Bukti bagian 1–3 adalah tangkapan layar terminal VM dari rekaman demo 24 November 2026 (jam pada top bar = WIB; jam pada log Fluent Bit = UTC). Klik gambar untuk melihat ukuran penuh.

## 1. Arsitektur dan Stack Bab 6

Alur log: tiga container generator (`api`, `auth`, `worker`) → Docker logging driver `fluentd` (`fluentd-async: "true"`) → Fluent Bit input `forward` :24224 dengan buffer `filesystem` → output `pgsql` → tabel `logs.fluentbit` (`tag`, `time`, `data` JSONB) di PostgreSQL. Fluent Bit menulis sebagai role `fluentbit_user`; admin database adalah `labadmin`. Output `pgsql` memakai `Retry_Limit no_limits` dan `storage.total_limit_size 256M`.

Perintah yang dijalankan:

```bash
docker compose ps --format 'table {{.Service}}\t{{.Image}}\t{{.Status}}'
grep -nE '^ +(Name|User|Table|Retry_Limit|storage\.type|storage\.total_limit_size) ' fluent-bit/fluent-bit.conf
```

![Stack Bab 6 berjalan dan potongan konfigurasi Fluent Bit](img/01-stack-dan-konfigurasi.png)

Hasil: `fluent-bit` (image `fluent/fluent-bit:4.2.8`) dan `postgres-db` (`postgres:16-alpine`, *healthy*) berjalan.

## 2. Pengujian Pipeline Log (Baseline)

Sebelum kasus dipicu, hak role ingest diperiksa dan tiga generator dijalankan (20 event per service, setiap event membawa `request_id` berawalan `RUN_ID`). Jumlah event per service dihitung dengan query berikut (`queries/kasus6-hitung.sql`):

```sql
-- Kasus poin 6: jumlah event per service untuk satu RUN_ID (prefix request_id).
-- Pemakaian: ./scripts/psql.sh -v prefix=normal < queries/kasus6-hitung.sql
SELECT substring(data->>'log' FROM '"service":"([a-z]+)"') AS service,
       count(*)                                             AS event
FROM logs.fluentbit
WHERE data->>'log' LIKE '%"request_id":"' || :'prefix' || '-%'
GROUP BY 1
ORDER BY 1;
```

```bash
./scripts/psql.sh -c '\dp logs.fluentbit'
RUN_ID=normal ./scripts/generate-logs.sh
./scripts/psql.sh -v prefix=normal < queries/kasus6-hitung.sql
```

![Hak tabel awal, generator, dan hitungan event baseline](img/02-baseline.png)

Hasil: `fluentbit_user=ar/labadmin` (a = INSERT, r = SELECT), generator melaporkan `[PASS] Tiga generator dijalankan: 60 event dalam sekitar 25 detik.`, dan setelah 30 detik tabel berisi **20 event untuk `api`, `auth`, dan `worker`**.

## 3. Studi Kasus Poin 6 — Galat Permission pada Schema/Table

| Gejala | Diagnosis yang mungkin | Pemeriksaan | Tindakan korektif |
|---|---|---|---|
| Galat permission pada schema/table | Hak bootstrap atau ingest belum diberikan | `\dn+ logs`; `\dp logs.fluentbit` | Jalankan ulang dari volume kosong atau perbaiki GRANT sebagai admin |

Baris di atas dikutip dari tabel *Troubleshooting dan Analisis Hasil* pada cheatsheet Bab 6. Tindakan yang dipilih adalah memperbaiki `GRANT` sebagai admin, karena menjalankan ulang dari volume kosong akan menghapus log yang sudah tersimpan.

### 3.1 Memicu gejala

Simulasi salah konfigurasi: sebuah migrasi/hardening mencabut hak `INSERT` milik role ingest, lalu generator mengirim 60 event baru (`RUN_ID=izin`).

```bash
./scripts/psql.sh -c 'REVOKE INSERT ON logs.fluentbit FROM fluentbit_user;'
RUN_ID=izin ./scripts/generate-logs.sh
./scripts/psql.sh -v prefix=izin < queries/kasus6-hitung.sql
```

![REVOKE INSERT dan event run izin tidak ada di database](img/03-revoke-insert.png)

Hasil: `REVOKE` berhasil, generator selesai mengirim 60 event, tetapi query menghasilkan **`(0 rows)`**: log tidak sampai ke database.

### 3.2 Pemeriksaan

```bash
docker compose logs --no-log-prefix --since 2m fluent-bit 2>&1 | grep -E '\[ *(error|warn)\]' | tail -n 4
curl -s http://127.0.0.1:2020/api/v1/metrics | jq '.output["pgsql.0"]'
./scripts/psql.sh -c '\dn+ logs'
./scripts/psql.sh -c '\dp logs.fluentbit'
```

![Log Fluent Bit, metrik output pgsql, hak schema, dan hak tabel](img/04-diagnosis.png)

Temuan:

1. Log Fluent Bit berisi `[error] [output:pgsql:pgsql.0] ERROR:  permission denied for table fluentbit` dan `[ warn] [engine] failed to flush chunk ... retry in 12/13 seconds`. Fluent Bit tetap menerima log, tetapi `INSERT` ditolak dan chunk dijadwalkan ulang.
2. Metrik output `pgsql.0`: `proc_records: 60`, `retries: 402`, `retried_records: 402`, `retries_failed: 0`, `dropped_records: 0`. Data belum hilang; masih tertahan di buffer filesystem.
3. `\dn+ logs`: `fluentbit_user=UC/labadmin`, artinya hak `USAGE` dan `CREATE` pada schema masih ada.
4. `\dp logs.fluentbit`: `fluentbit_user=r/labadmin`. **Akar masalah:** role ingest tinggal punya `SELECT`; hak `INSERT` pada tabel hilang.

### 3.3 Tindakan korektif dan verifikasi

```bash
./scripts/psql.sh -c 'GRANT INSERT ON logs.fluentbit TO fluentbit_user;'
./scripts/psql.sh -c '\dp logs.fluentbit'
docker compose logs --no-log-prefix --since 3m fluent-bit 2>&1 | grep -E 'succeeded at retry' | tail -n 4
./scripts/psql.sh -v prefix=izin < queries/kasus6-hitung.sql
./scripts/psql.sh -v prefix=izin < queries/duplicates.sql
```

![GRANT, chunk berhasil dikirim ulang, 60 event tersimpan, tanpa duplikat](img/05-grant-dan-verifikasi.png)

Hasil: hak kembali `fluentbit_user=ar/labadmin`; Fluent Bit mencatat `flush chunk ... succeeded at retry 10–13`; event run `izin` tersimpan **20/20/20 (60 event)**; `queries/duplicates.sql` menghasilkan **`(0 rows)`**. Kombinasi buffer filesystem dan `Retry_Limit no_limits` mencegah kehilangan log selama hak dicabut. Pengiriman ulang bersifat *at-least-once*, sehingga pemeriksaan duplikat tetap diperlukan.

## 4. Jawaban Evaluasi dan Latihan Mandiri

| Pertanyaan Evaluasi | Jawaban Analisis |
|---|---|
| 1. Apa risiko kehilangan log ketika Fluent Bit tidak tersedia? | Log driver `fluentd` di Docker menghentikan container yang tidak dapat terhubung ke collector, kecuali opsi `fluentd-async` dipakai. Lab ini memakai `fluentd-async: "true"`, sehingga container tetap berjalan dan pesan ditahan di memori daemon Docker sampai koneksi pulih. Buffer itu dibatasi `fluentd-buffer-limit` dan hilang bila daemon Docker atau host restart, sehingga log yang dibuat selama Fluent Bit mati dapat hilang tanpa galat di aplikasi. Setelah log diterima Fluent Bit, buffer `filesystem` dan `Retry_Limit no_limits` melindunginya dari gangguan di sisi PostgreSQL (seperti pada kasus di atas), dengan batas `storage.total_limit_size 256M`. Mitigasinya: Fluent Bit dengan restart policy dan health check, lebih dari satu collector, serta alert untuk koneksi dan buffer. |
| 2. Mengapa structured logging lebih mudah dianalisis dibanding plain text logging? | Event terstruktur (JSON) membawa field bernama seperti `service`, `severity`, `event`, dan `request_id`, sehingga dapat difilter, dihitung, dan dikorelasikan dengan query tanpa menebak pola teks. Di lab ini log disimpan sebagai JSONB, dan satu `request_id` dapat ditelusuri lintas service dengan query yang sama. Log teks bebas harus di-parse dengan regex yang rapuh: perubahan format kecil merusak analisis, dan field yang sama bisa ditulis berbeda antar aplikasi. |
| 3. Kapan PostgreSQL tidak lagi cocok sebagai log storage utama? | Saat laju tulis sangat tinggi (ribuan event per detik), retensi panjang membuat tabel dan indeks membengkak (VACUUM dan `DELETE` massal mahal, perlu partisi), pencarian teks bebas dan agregasi atas JSONB besar menjadi lambat, indeks GIN memperberat penulisan, atau dibutuhkan skala horizontal dan replikasi multi-node. Pada kondisi itu, backend khusus log/time-series seperti Loki, OpenSearch/Elasticsearch, atau ClickHouse lebih tepat. PostgreSQL tetap cocok untuk volume kecil sampai menengah dan untuk belajar query, indeks, role, dan retensi. |
| 4. Apa perbedaan log untuk observability dan log untuk forensik? | Log observability dipakai untuk memahami perilaku sistem saat ini: volumenya besar, boleh disampling atau diringkas, retensinya pendek, dan yang penting cepat dicari saat troubleshooting. Log forensik dipakai sebagai bukti setelah insiden: harus lengkap, utuh, dan tidak dapat diubah (append-only/WORM, hash atau tanda tangan), memiliki waktu tersinkron (NTP) dan identitas aktor yang jelas, aksesnya dibatasi dan diaudit (*chain of custody*), serta disimpan sesuai kebijakan retensi atau regulasi. Log yang sama bisa berguna untuk keduanya, tetapi penyimpanan forensik harus terpisah dan terlindungi dari pihak yang sedang diselidiki. |
| 5. Buat query SQL untuk menampilkan jumlah log per menit dalam 10 menit terakhir. | Query dan hasil eksekusinya ada di bawah tabel. Kolom `time` bertipe `TIMESTAMP WITHOUT TIME ZONE` berisi waktu UTC, sehingga batas waktunya memakai `now() AT TIME ZONE 'UTC'`. `generate_series` memastikan menit tanpa log tetap tampil dengan nilai 0. |

Eksekusi soal 5 (29 November 2026, setelah generator mengirim 60 event):

```console
ilhamwidi@3123510601:~/bab-6$ RUN_ID=menit ./scripts/generate-logs.sh
 Container bab-6-postgres-db-1  Running
 Container bab-6-fluent-bit-1  Running
 Container bab-6-postgres-db-1  Waiting
 Container bab-6-postgres-db-1  Healthy
 Container bab-6-postgres-db-1  Running
 Container bab-6-fluent-bit-1  Running
 Container bab-6-generator-worker-1  Creating
 Container bab-6-generator-auth-1  Creating
 Container bab-6-generator-api-1  Creating
 Container bab-6-generator-auth-1  Created
 Container bab-6-generator-api-1  Created
 Container bab-6-generator-worker-1  Created
 Container bab-6-postgres-db-1  Waiting
 Container bab-6-postgres-db-1  Healthy
 Container bab-6-generator-worker-1  Starting
 Container bab-6-generator-auth-1  Starting
 Container bab-6-generator-api-1  Starting
 Container bab-6-generator-worker-1  Started
 Container bab-6-generator-auth-1  Started
 Container bab-6-generator-api-1  Started
[PASS] Tiga generator dijalankan: 60 event dalam sekitar 25 detik.
[INFO] Pantau dengan: docker compose ps --all
ilhamwidi@3123510601:~/bab-6$ sleep 45
ilhamwidi@3123510601:~/bab-6$ cat queries/log-per-menit.sql
-- Jumlah log per menit dalam 10 menit terakhir.
-- Kolom time bertipe TIMESTAMP WITHOUT TIME ZONE dan berisi waktu UTC dari Fluent Bit,
-- sehingga batasnya dihitung dari now() AT TIME ZONE 'UTC'. Menit tanpa log tetap tampil (0).
SELECT to_char(m.menit, 'YYYY-MM-DD HH24:MI') AS menit_utc,
       count(l.tag) AS jumlah_log
FROM generate_series(
         date_trunc('minute', now() AT TIME ZONE 'UTC') - interval '9 minutes',
         date_trunc('minute', now() AT TIME ZONE 'UTC'),
         interval '1 minute') AS m(menit)
LEFT JOIN logs.fluentbit AS l
       ON l.time >= m.menit
      AND l.time <  m.menit + interval '1 minute'
GROUP BY m.menit
ORDER BY m.menit;
ilhamwidi@3123510601:~/bab-6$ ./scripts/psql.sh < queries/log-per-menit.sql
    menit_utc     | jumlah_log
------------------+------------
 2026-11-29 12:56 |          0
 2026-11-29 12:57 |          0
 2026-11-29 12:58 |          0
 2026-11-29 12:59 |          0
 2026-11-29 13:00 |          0
 2026-11-29 13:01 |          0
 2026-11-29 13:02 |          0
 2026-11-29 13:03 |          0
 2026-11-29 13:04 |         54
 2026-11-29 13:05 |          6
(10 rows)
```

## 5. Laporan Analisis Wajib

- **Masalah & Diagnosis:** Masalah yang dianalisis adalah kasus poin 6 yang ditugaskan: hak `INSERT` role ingest `fluentbit_user` dicabut, sehingga generator tetap berjalan normal tetapi event baru tidak pernah muncul di `logs.fluentbit` (`(0 rows)`). Diagnosis dilakukan berurutan: (1) log Fluent Bit memperlihatkan `permission denied for table fluentbit` dan jadwal retry; (2) metrik `/api/v1/metrics` memperlihatkan `retries` naik dengan `dropped_records 0`, artinya data masih tertahan di buffer; (3) `\dn+ logs` menunjukkan hak schema masih ada (`UC`); (4) `\dp logs.fluentbit` menunjukkan hak tabel tinggal `r`. Perbaikannya `GRANT INSERT` sebagai admin, tanpa menghapus volume. Fluent Bit lalu mengirim ulang backlog (`succeeded at retry`), 60 event tersimpan, dan tidak ada duplikat.
- **Risiko Keamanan/Operasional:** Perubahan hak akses database dapat menghentikan pencatatan log secara diam-diam karena aplikasi tidak menerima galat apa pun. Selama itu log menumpuk di buffer Fluent Bit; bila batas `storage.total_limit_size` tercapai, chunk lama dibuang dan log hilang permanen. Pengiriman ulang bersifat at-least-once sehingga data ganda mungkin terjadi. Endpoint monitoring Fluent Bit (`:2020`) dan kredensial di `.env` juga perlu dilindungi.
- **Rekomendasi Production:**
  - Kelola `GRANT` sebagai kode (skrip init/migrasi yang direview) dan pisahkan role writer (ingest) dari role reader (analis).
  - Pantau metrik Fluent Bit (`retries`, `errors`, `dropped_records`, pemakaian buffer) dan beri alert, misalnya dengan menjadikan Fluent Bit target Prometheus pada Bab 7.
  - Tambahkan kunci unik per event (misalnya `event_id`) agar duplikasi dapat dicegah, bukan hanya dideteksi.
  - Aktifkan TLS pada input `forward`, terapkan retensi dan partisi tabel log, dan simpan kredensial di secret manager.
