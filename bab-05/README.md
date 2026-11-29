# Laporan Praktikum Bab 5 — Database Service di Docker: PostgreSQL

| | |
|---|---|
| **Nama** | Ilham Widi Mahendra |
| **NRP** | 3126640023 |
| **Kelas** | D4 RPL-LJ IT B |
| **Institusi** | Politeknik Elektronika Negeri Surabaya |
| **Lingkungan** | VM VirtualBox Debian 13 (trixie), Docker Engine 26.1.5, Docker Compose 2.26.1 |
| **Tanggal eksekusi** | 29 November 2026 |
| **Modul** | [bab-05.md](https://github.com/ferryas-pens/devsecops/blob/main/bab-05.md) dan [cheatsheet Bab 5](https://github.com/ferryas-pens/devsecops/blob/main/cheatsheets/bab-05-cs.md) |

> Seluruh output adalah transkrip asli terminal VM. Baris progres unduhan dipangkas agar mudah dibaca; setiap pemangkasan ditandai. Password pada laporan ini adalah kredensial sintetis laboratorium dari cheatsheet.

## 1. Persiapan Direktori, Environment, dan Validasi File

Penyiapan direktori kerja, pembuatan `.env` dari `.env.example` (izin `600`), serta pemberian hak eksekusi pada script backup dan restore. Isi berkas mengikuti cheatsheet Bab 5.

```console
ilhamwidi@3123510601:~$ mkdir -p ~/docker-lab/bab-5/{init,backup,pgadmin,scripts}
ilhamwidi@3123510601:~$ cd ~/docker-lab/bab-5
ilhamwidi@3123510601:~/docker-lab/bab-5$ cp .env.example .env && chmod 600 .env
ilhamwidi@3123510601:~/docker-lab/bab-5$ chmod +x scripts/backup.sh scripts/restore-test.sh
ilhamwidi@3123510601:~/docker-lab/bab-5$ find . -maxdepth 3 -type f | sort
./compose.yaml
./.env
./.env.example
./.gitignore
./init/01-schema.sql
./pgadmin/servers.json
./scripts/backup.sh
./scripts/restore-test.sh
ilhamwidi@3123510601:~/docker-lab/bab-5$ docker compose config --services
postgres-db
pgadmin
```

## 2. Eksekusi Stack dan Pengujian Skema Awal

Stack dijalankan, PostgreSQL berstatus *healthy*, lalu data awal dari init script diverifikasi. Pada tahap ini `pgadmin` berstatus `Restarting (1)`; masalah ini dibahas di bagian 7.

```console
ilhamwidi@3123510601:~/docker-lab/bab-5$ docker compose up -d
 pgadmin Pulling
… [486 baris progres dipangkas] …
 pgadmin Pulled
 Network bab-5_data-net  Creating
 Network bab-5_data-net  Created
 Volume "bab-5_pg-data"  Creating
 Volume "bab-5_pg-data"  Created
 Volume "bab-5_pgadmin-data"  Creating
 Volume "bab-5_pgadmin-data"  Created
 Container bab-5-postgres-db-1  Creating
 Container bab-5-postgres-db-1  Created
 Container bab-5-pgadmin-1  Creating
 Container bab-5-pgadmin-1  Created
 Container bab-5-postgres-db-1  Starting
 Container bab-5-postgres-db-1  Started
 Container bab-5-postgres-db-1  Waiting
 Container bab-5-postgres-db-1  Healthy
 Container bab-5-pgadmin-1  Starting
 Container bab-5-pgadmin-1  Started
ilhamwidi@3123510601:~/docker-lab/bab-5$ docker compose ps
NAME                  IMAGE                   COMMAND                  SERVICE       CREATED          STATUS                        PORTS
bab-5-pgadmin-1       dpage/pgadmin4:latest   "/entrypoint.sh"         pgadmin       17 seconds ago   Restarting (1) 1 second ago
bab-5-postgres-db-1   postgres:16-alpine      "docker-entrypoint.s…"   postgres-db   18 seconds ago   Up 16 seconds (healthy)       127.0.0.1:5432->5432/tcp
ilhamwidi@3123510601:~/docker-lab/bab-5$ docker compose exec -T postgres-db psql -U labuser -d labdb -c "\dt"
          List of relations
 Schema |   Name   | Type  |  Owner
--------+----------+-------+---------
 public | students | table | labuser
(1 row)

ilhamwidi@3123510601:~/docker-lab/bab-5$ docker compose exec -T postgres-db psql -U labuser -d labdb -c "SELECT id, nrp, name, created_at FROM students ORDER BY id;"
 id |   nrp    |      name      |          created_at
----+----------+----------------+-------------------------------
  1 | 31230001 | Mahasiswa Satu | 2026-11-29 13:00:13.743091+00
  2 | 31230002 | Mahasiswa Dua  | 2026-11-29 13:00:13.743091+00
(2 rows)
```

## 3. Pengujian Persistensi Volume (Down/Up)

Record baru ditambahkan, seluruh container dihentikan (`down` tanpa `-v`), lalu dinyalakan kembali untuk memverifikasi data pada named volume tidak hilang.

```console
ilhamwidi@3123510601:~/docker-lab/bab-5$ docker compose exec -T postgres-db psql -U labuser -d labdb -c "INSERT INTO students(nrp, name) VALUES ('31230003', 'Mahasiswa Tiga') ON CONFLICT DO NOTHING;"
INSERT 0 1
ilhamwidi@3123510601:~/docker-lab/bab-5$ docker compose down
 Container bab-5-pgadmin-1  Stopping
 Container bab-5-pgadmin-1  Stopped
 Container bab-5-pgadmin-1  Removing
 Container bab-5-pgadmin-1  Removed
 Container bab-5-postgres-db-1  Stopping
 Container bab-5-postgres-db-1  Stopped
 Container bab-5-postgres-db-1  Removing
 Container bab-5-postgres-db-1  Removed
 Network bab-5_data-net  Removing
 Network bab-5_data-net  Removed
ilhamwidi@3123510601:~/docker-lab/bab-5$ docker compose up -d
 Network bab-5_data-net  Creating
 Network bab-5_data-net  Created
 Container bab-5-postgres-db-1  Creating
 Container bab-5-postgres-db-1  Created
 Container bab-5-pgadmin-1  Creating
 Container bab-5-pgadmin-1  Created
 Container bab-5-postgres-db-1  Starting
 Container bab-5-postgres-db-1  Started
 Container bab-5-postgres-db-1  Waiting
 Container bab-5-postgres-db-1  Healthy
 Container bab-5-pgadmin-1  Starting
 Container bab-5-pgadmin-1  Started
ilhamwidi@3123510601:~/docker-lab/bab-5$ docker compose exec -T postgres-db psql -U labuser -d labdb -c "SELECT nrp, name FROM students ORDER BY nrp;"
   nrp    |      name
----------+----------------
 31230001 | Mahasiswa Satu
 31230002 | Mahasiswa Dua
 31230003 | Mahasiswa Tiga
(3 rows)
```

## 4. Eksekusi Backup dan Restore Test

Backup logical (`pg_dump` format custom), checksum SHA-256, lalu restore ke database terpisah (`labdb_restore_test`) untuk membuktikan backup benar-benar dapat dipulihkan.

```console
ilhamwidi@3123510601:~/docker-lab/bab-5$ ./scripts/backup.sh
[PASS] Backup: backup/labdb-20261129T130037Z.dump
[PASS] Checksum: backup/labdb-20261129T130037Z.dump.sha256
ilhamwidi@3123510601:~/docker-lab/bab-5$ ls -lh backup/
total 8.0K
-rw-rw-r-- 1 ilhamwidi ilhamwidi 3.4K Nov 29 20:00 labdb-20261129T130037Z.dump
-rw-rw-r-- 1 ilhamwidi ilhamwidi  101 Nov 29 20:00 labdb-20261129T130037Z.dump.sha256
ilhamwidi@3123510601:~/docker-lab/bab-5$ sha256sum --check backup/*.dump.sha256
backup/labdb-20261129T130037Z.dump: OK
ilhamwidi@3123510601:~/docker-lab/bab-5$ latest_dump="$(find backup -maxdepth 1 -name "*.dump" -type f | sort | tail -n 1)"
ilhamwidi@3123510601:~/docker-lab/bab-5$ ./scripts/restore-test.sh "$latest_dump"
backup/labdb-20261129T130037Z.dump: OK
NOTICE:  database "labdb_restore_test" does not exist, skipping
 total_students
----------------
              3
(1 row)

[PASS] Restore berhasil ke database: labdb_restore_test
ilhamwidi@3123510601:~/docker-lab/bab-5$ docker compose exec -T postgres-db psql -U labuser -d labdb_restore_test -c "SELECT nrp, name FROM students ORDER BY nrp;"
   nrp    |      name
----------+----------------
 31230001 | Mahasiswa Satu
 31230002 | Mahasiswa Dua
 31230003 | Mahasiswa Tiga
(3 rows)
```

## 5. Observasi dan Monitoring Dasar

Pengecekan kesiapan koneksi, versi instance, dan pemakaian disk volume. pgAdmin belum dapat diakses (`HTTP 000`) karena masih restart; konektivitas jaringan `pgadmin` → `postgres-db` sendiri sudah berhasil.

```console
ilhamwidi@3123510601:~/docker-lab/bab-5$ docker compose ps
NAME                  IMAGE                   COMMAND                  SERVICE       CREATED          STATUS                                  PORTS
bab-5-pgadmin-1       dpage/pgadmin4:latest   "/entrypoint.sh"         pgadmin       10 seconds ago   Restarting (1) Less than a second ago
bab-5-postgres-db-1   postgres:16-alpine      "docker-entrypoint.s…"   postgres-db   10 seconds ago   Up 9 seconds (healthy)                  127.0.0.1:5432->5432/tcp
ilhamwidi@3123510601:~/docker-lab/bab-5$ docker compose exec -T postgres-db pg_isready -U labuser -d labdb
/run/postgresql:5432 - accepting connections
ilhamwidi@3123510601:~/docker-lab/bab-5$ docker compose exec -T postgres-db psql -U labuser -d labdb -c "SELECT version();"
                                         version
------------------------------------------------------------------------------------------
 PostgreSQL 16.16 on x86_64-pc-linux-musl, compiled by gcc (Alpine 15.2.0) 15.2.0, 64-bit
(1 row)

ilhamwidi@3123510601:~/docker-lab/bab-5$ docker system df -v | grep -E "VOLUME NAME|bab-5"
100a9d6f74c6   dpage/pgadmin4:latest   "/entrypoint.sh"         1               398B      11 seconds ago   Restarting (1) Less than a second ago   bab-5-pgadmin-1
167ae5943342   postgres:16-alpine      "docker-entrypoint.s…"   1               59B       11 seconds ago   Up 10 seconds (healthy)                 bab-5-postgres-db-1
VOLUME NAME                 LINKS     SIZE
bab-5_pg-data               1         56.21MB
bab-5_pgadmin-data          1         0B
ilhamwidi@3123510601:~/docker-lab/bab-5$ curl -s -o /dev/null -w "pgAdmin HTTP %{http_code} -> %{redirect_url}\n" http://127.0.0.1:5050/
pgAdmin HTTP 000 ->
ilhamwidi@3123510601:~/docker-lab/bab-5$ docker compose exec -T pgadmin python3 -c "import socket; s=socket.create_connection((\"postgres-db\", 5432), 3); print(\"pgadmin -> postgres-db:5432 terhubung\")"
pgadmin -> postgres-db:5432 terhubung
```

## 6. Jawaban Evaluasi dan Latihan Mandiri

| Pertanyaan Evaluasi | Jawaban Analisis |
|---|---|
| 1. Mengapa init script tidak dijalankan ulang saat volume lama masih ada? | Image PostgreSQL resmi mendesain agar file di direktori `/docker-entrypoint-initdb.d` HANYA dieksekusi saat proses inisialisasi awal (yakni saat volume penyimpanan data database masih kosong/baru dibuat). Hal ini dilakukan demi keamanan agar tidak terjadi penimpaan (overwrite) data atau skema yang sudah beroperasi. |
| 2. Apa risiko menaruh password database pada docker-compose.yml? | Menuliskan password secara hardcode (plaintext) dalam berkas Compose menyebabkan kredensial rentan bocor bila file tersebut disimpan ke dalam version control system (seperti Git). Kredensial ini juga akan terlihat melalui inspeksi daemon, sehingga melanggar prinsip kerahasiaan. |
| 3. Bagaimana cara membuktikan backup dapat dipulihkan? | Bukti validasi tidak boleh hanya diasumsikan dari keberadaan file `.dump` atau ukurannya yang lebih besar dari nol. Pembuktian nyata mengharuskan kita mengecek checksum SHA256 terlebih dahulu, memulihkan (restore) file backup tersebut ke dalam instance / database terpisah (misal `labdb_restore_test`), lalu melakukan validasi hitungan logis (seperti mengecek total baris dengan `SELECT COUNT`). |
| 4. Apa bedanya logical backup pg_dump dan backup filesystem volume mentah? | Logical backup (`pg_dump`) mengekstrak susunan instruksi SQL (skema dan data) secara konsisten yang aman untuk dipindahkan antar OS atau versi Postgres mayor; pada lab ini dump disimpan dalam format custom dan dipulihkan dengan `pg_restore`. Backup filesystem mentah menyalin disk storage secara biner, yang sangat rentan menyebabkan data korup jika dieksekusi saat transaksi database sedang berlangsung (kecuali menggunakan snapshot tingkat blok/WAL). |
| 5. Apa dampak docker compose down -v terhadap database? | Flag `-v` (volumes) merupakan operasi yang sangat destruktif. Ia tidak hanya menghentikan container, tetapi secara paksa akan melenyapkan semua named volume terkait stack. Ini berarti seluruh data database PostgreSQL beserta konfigurasi pgAdmin akan hancur dan hilang tanpa bisa dipulihkan. |

## 7. Laporan Analisis Wajib

- **Masalah & Diagnosis:** Sejak stack pertama kali dijalankan, container `pgadmin` terus berstatus `Restarting (1)` dan port `5050` tidak dapat diakses. `docker compose logs pgadmin` menunjukkan penyebabnya: nilai `PGADMIN_DEFAULT_EMAIL=admin@example.local` dari `.env.example` ditolak karena domain `.local` adalah *special-use/reserved name*. Penanganannya mengganti email menjadi `admin@example.com` pada `.env.example` dan `.env`, lalu membuat ulang container `pgadmin`. Hasilnya `pgadmin` berstatus `Up` dan `http://127.0.0.1:5050/` mengarah ke halaman login (HTTP 302).

```console
ilhamwidi@3123510601:~/docker-lab/bab-4$ cd ~/docker-lab/bab-5
ilhamwidi@3123510601:~/docker-lab/bab-5$ docker compose up -d
 Network bab-5_data-net  Creating
 Network bab-5_data-net  Created
 Container bab-5-postgres-db-1  Creating
 Container bab-5-postgres-db-1  Created
 Container bab-5-pgadmin-1  Creating
 Container bab-5-pgadmin-1  Created
 Container bab-5-postgres-db-1  Starting
 Container bab-5-postgres-db-1  Started
 Container bab-5-postgres-db-1  Waiting
 Container bab-5-postgres-db-1  Healthy
 Container bab-5-pgadmin-1  Starting
 Container bab-5-pgadmin-1  Started
ilhamwidi@3123510601:~/docker-lab/bab-5$ docker compose ps
NAME                  IMAGE                   COMMAND                  SERVICE       CREATED          STATUS                        PORTS
bab-5-pgadmin-1       dpage/pgadmin4:latest   "/entrypoint.sh"         pgadmin       28 seconds ago   Restarting (1) 1 second ago
bab-5-postgres-db-1   postgres:16-alpine      "docker-entrypoint.s…"   postgres-db   28 seconds ago   Up 26 seconds (healthy)       127.0.0.1:5432->5432/tcp
ilhamwidi@3123510601:~/docker-lab/bab-5$ docker compose logs --no-log-prefix pgadmin 2>&1 | tail -n 3
'admin@example.local' does not appear to be a valid email address. Please reset the PGADMIN_DEFAULT_EMAIL environment variable and try again.
Validation output: The part after the @-sign is a special-use or reserved name that cannot be used with email.
False
ilhamwidi@3123510601:~/docker-lab/bab-5$ grep PGADMIN_DEFAULT_EMAIL .env.example
PGADMIN_DEFAULT_EMAIL=admin@example.local
ilhamwidi@3123510601:~/docker-lab/bab-5$ sed -i 's/^PGADMIN_DEFAULT_EMAIL=.*/PGADMIN_DEFAULT_EMAIL=admin@example.com/' .env.example .env
ilhamwidi@3123510601:~/docker-lab/bab-5$ docker compose up -d pgadmin
 Container bab-5-postgres-db-1  Running
 Container bab-5-pgadmin-1  Recreate
 Container bab-5-pgadmin-1  Recreated
 Container bab-5-postgres-db-1  Waiting
 Container bab-5-postgres-db-1  Healthy
 Container bab-5-pgadmin-1  Starting
 Container bab-5-pgadmin-1  Started
ilhamwidi@3123510601:~/docker-lab/bab-5$ docker compose ps pgadmin
NAME              IMAGE                   COMMAND            SERVICE   CREATED          STATUS          PORTS
bab-5-pgadmin-1   dpage/pgadmin4:latest   "/entrypoint.sh"   pgadmin   46 seconds ago   Up 44 seconds   443/tcp, 127.0.0.1:5050->80/tcp
ilhamwidi@3123510601:~/docker-lab/bab-5$ curl -s -o /dev/null -w "pgAdmin HTTP %{http_code} -> %{redirect_url}\n" http://127.0.0.1:5050/
pgAdmin HTTP 302 -> http://127.0.0.1:5050/login?next=/
```

- **Temuan tambahan — perubahan password di `.env` tidak berlaku:** Setelah `POSTGRES_PASSWORD` di `.env` diubah dan container dibuat ulang, uji dari dalam container lewat `127.0.0.1` justru lolos dengan password lama maupun baru. Penyebabnya, `pg_hba.conf` image resmi mempercayai (*trust*) koneksi dari loopback, sehingga uji itu tidak membuktikan apa pun.

```console
ilhamwidi@3123510601:~/docker-lab/bab-5$ sed -i 's/^POSTGRES_PASSWORD=.*/POSTGRES_PASSWORD=labpass456/' .env
ilhamwidi@3123510601:~/docker-lab/bab-5$ docker compose up -d postgres-db
 Container bab-5-postgres-db-1  Recreate
 Container bab-5-postgres-db-1  Recreated
 Container bab-5-postgres-db-1  Starting
 Container bab-5-postgres-db-1  Started
ilhamwidi@3123510601:~/docker-lab/bab-5$ docker compose exec -T -e PGPASSWORD=labpass456 postgres-db psql -h 127.0.0.1 -U labuser -d labdb -c "SELECT 1;"
 ?column?
----------
        1
(1 row)

ilhamwidi@3123510601:~/docker-lab/bab-5$ docker compose exec -T -e PGPASSWORD=labpass123 postgres-db psql -h 127.0.0.1 -U labuser -d labdb -c "SELECT 1;"
 ?column?
----------
        1
(1 row)

ilhamwidi@3123510601:~/docker-lab/bab-5$ docker compose exec -T postgres-db psql -U labuser -d labdb -c "ALTER USER labuser WITH PASSWORD 'labpass456';"
ALTER ROLE
ilhamwidi@3123510601:~/docker-lab/bab-5$ docker compose exec -T -e PGPASSWORD=labpass456 postgres-db psql -h 127.0.0.1 -U labuser -d labdb -c "SELECT 1;"
 ?column?
----------
        1
(1 row)
```

  Uji yang benar dilakukan lewat jaringan Docker (host `postgres-db`): password baru di `.env` ditolak, password yang tersimpan di database diterima, dan baru berlaku setelah `ALTER USER`. Ini membuktikan variabel `POSTGRES_PASSWORD` hanya dipakai saat inisialisasi volume.

```console
ilhamwidi@3123510601:~/docker-lab/bab-5$ sed -i 's/^POSTGRES_PASSWORD=.*/POSTGRES_PASSWORD=labpass789/' .env
ilhamwidi@3123510601:~/docker-lab/bab-5$ docker compose up -d postgres-db
 Container bab-5-postgres-db-1  Recreate
 Container bab-5-postgres-db-1  Recreated
 Container bab-5-postgres-db-1  Starting
 Container bab-5-postgres-db-1  Started
ilhamwidi@3123510601:~/docker-lab/bab-5$ docker run --rm --network bab-5_data-net -e PGPASSWORD=labpass789 postgres:16-alpine psql -h postgres-db -U labuser -d labdb -c "SELECT 1;"
psql: error: connection to server at "postgres-db" (172.24.0.2), port 5432 failed: FATAL:  password authentication failed for user "labuser"
ilhamwidi@3123510601:~/docker-lab/bab-5$ docker run --rm --network bab-5_data-net -e PGPASSWORD=labpass456 postgres:16-alpine psql -h postgres-db -U labuser -d labdb -c "SELECT 1;"
 ?column?
----------
        1
(1 row)

ilhamwidi@3123510601:~/docker-lab/bab-5$ docker compose exec -T postgres-db psql -U labuser -d labdb -c "ALTER USER labuser WITH PASSWORD 'labpass789';"
ALTER ROLE
ilhamwidi@3123510601:~/docker-lab/bab-5$ docker run --rm --network bab-5_data-net -e PGPASSWORD=labpass789 postgres:16-alpine psql -h postgres-db -U labuser -d labdb -c "SELECT 1;"
 ?column?
----------
        1
(1 row)

ilhamwidi@3123510601:~/docker-lab/bab-5$ docker compose down
 Container bab-5-pgadmin-1  Stopping
 Container bab-5-pgadmin-1  Stopped
 Container bab-5-pgadmin-1  Removing
 Container bab-5-pgadmin-1  Removed
 Container bab-5-postgres-db-1  Stopping
 Container bab-5-postgres-db-1  Stopped
 Container bab-5-postgres-db-1  Removing
 Container bab-5-postgres-db-1  Removed
 Network bab-5_data-net  Removing
 Network bab-5_data-net  Removed
```

- **Risiko Keamanan/Operasional:** Risiko ketersediaan (Availability) akibat Single Point of Failure (SPoF). Meskipun backup (`.dump`) sudah dibuat, lokasinya masih diam menetap (reside) di mesin host yang sama dengan server database berjalan (yakni di direktori `backup/` lokal). Apabila disk server host mengalami kerusakan korup fisik, seluruh aplikasi beserta aset cadangannya akan hangus sekaligus.
- **Rekomendasi Production:** Bila lab ini akan diangkat ke level Production:
  - Modifikasi arsitektur script backup (`backup.sh`) untuk secara otomatis mentransfer file kompresi backup dan SHA256-nya ke Cloud Object Storage eksternal (seperti AWS S3 atau Google Cloud Storage) yang terpisah secara fisik.
  - Kredensial database (`.env`) wajib dialihkan pada sistem Secret Manager yang terenkripsi dan dinamis, seperti HashiCorp Vault atau sekurang-kurangnya Docker Swarm Secrets.
  - Hapus port mapping `127.0.0.1:5432:5432`. Database sama sekali tidak boleh dipublikasikan (exposed) ke sisi Host/luar. Serahkan interaksi komunikasi secara internal network `data-net` ke Service aplikasi yang berada satu virtual bridge.
