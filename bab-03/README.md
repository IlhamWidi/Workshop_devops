# Laporan Praktikum Bab 3 — Docker Network, Volume, Bind Mount, tmpfs, dan Compose

| | |
|---|---|
| **Nama** | Ilham Widi Mahendra |
| **NRP** | 3126640023 |
| **Kelas** | D4 RPL-LJ IT B |
| **Institusi** | Politeknik Elektronika Negeri Surabaya |
| **Lingkungan** | VM VirtualBox Debian 13 (trixie), Docker Engine 26.1.5, Docker Compose 2.26.1 |
| **Tanggal eksekusi** | 29 November 2026 |
| **Modul** | [bab-03.md](https://github.com/ferryas-pens/devsecops/blob/main/bab-03.md) dan [cheatsheet Bab 3](https://github.com/ferryas-pens/devsecops/blob/main/cheatsheets/bab-03-cs.md) |

> Seluruh output adalah transkrip asli terminal VM. Baris progres unduhan/build dan meter progres `curl` dipangkas agar mudah dibaca; setiap pemangkasan progres ditandai.

## 1. User-Defined Bridge Network

Praktikum ini membuat user-defined bridge network (`lab-net`) untuk membuktikan fitur DNS name resolution otomatis antar-container.

```console
ilhamwidi@3123510601:~$ mkdir -p ~/docker-lab/bab-3/app ~/docker-lab/bab-3/html && cd ~/docker-lab/bab-3
ilhamwidi@3123510601:~/docker-lab/bab-3$ docker network create --driver bridge --subnet 172.20.0.0/16 lab-net
c4b4a81778d6c9fce1a60d5770ab70bc491ca8ef83245de2fec6a59f010c2ade
ilhamwidi@3123510601:~/docker-lab/bab-3$ docker run -d --name server-a --network lab-net nginx:alpine
Unable to find image 'nginx:alpine' locally
alpine: Pulling from library/nginx
… [32 baris progres dipangkas] …
Digest: sha256:7fc0fb4af7bf006aeb31aea88069976060f8f0a0a86b667126742cc17f4e31ae
Status: Downloaded newer image for nginx:alpine
5b07b289014b820dae3e30a76c147a55a07434caea0476ec23f544af67a966d8
ilhamwidi@3123510601:~/docker-lab/bab-3$ docker run -d --name server-b --network lab-net nginx:alpine
4f4d57e3dc61e71bb90d9276349501380776553199001f6a003a032cc97e935c
ilhamwidi@3123510601:~/docker-lab/bab-3$ docker exec server-a ping -c 3 server-b
PING server-b (172.20.0.3): 56 data bytes
64 bytes from 172.20.0.3: seq=0 ttl=64 time=0.214 ms
64 bytes from 172.20.0.3: seq=1 ttl=64 time=0.062 ms
64 bytes from 172.20.0.3: seq=2 ttl=64 time=0.059 ms

--- server-b ping statistics ---
3 packets transmitted, 3 packets received, 0% packet loss
round-trip min/avg/max = 0.059/0.111/0.214 ms
ilhamwidi@3123510601:~/docker-lab/bab-3$ docker rm -f server-a server-b
server-a
server-b
```

Catatan: `server-a` berhasil melakukan ping ke `server-b` menggunakan nama container, memvalidasi fitur DNS resolution bawaan pada user-defined bridge.

## 2. Volume Backup, Restore, dan tmpfs

Pengujian persistensi data menggunakan named volume (`data-vol`). Data tetap aman meskipun container `writer` dihapus paksa, di-backup ke tarball `data-vol-backup.tar.gz`, lalu dipulihkan ke volume baru (`data-vol-restore`) untuk membuktikan backup dapat dipakai.

```console
ilhamwidi@3123510601:~/docker-lab/bab-3$ docker volume create data-vol
data-vol
ilhamwidi@3123510601:~/docker-lab/bab-3$ docker run -d --name writer -v data-vol:/app/data alpine:3.20 sh -c "while true; do date >> /app/data/log.txt; sleep 5; done"
c83c4819e871506eaf38663faddeb99b30a7eac6b8986648047a7c430749a618
ilhamwidi@3123510601:~/docker-lab/bab-3$ sleep 15
ilhamwidi@3123510601:~/docker-lab/bab-3$ docker rm -f writer
writer
ilhamwidi@3123510601:~/docker-lab/bab-3$ docker run --rm -v data-vol:/data alpine:3.20 cat /data/log.txt
Sun Nov 29 12:56:33 UTC 2026
Sun Nov 29 12:56:38 UTC 2026
Sun Nov 29 12:56:43 UTC 2026
Sun Nov 29 12:56:48 UTC 2026
ilhamwidi@3123510601:~/docker-lab/bab-3$ docker run --rm -v data-vol:/source:ro -v $(pwd):/backup alpine:3.20 tar czf /backup/data-vol-backup.tar.gz -C /source .
ilhamwidi@3123510601:~/docker-lab/bab-3$ ls -l data-vol-backup.tar.gz
-rw-r--r-- 1 root root 172 Nov 29 19:56 data-vol-backup.tar.gz
ilhamwidi@3123510601:~/docker-lab/bab-3$ docker volume create data-vol-restore
data-vol-restore
ilhamwidi@3123510601:~/docker-lab/bab-3$ docker run --rm -v data-vol-restore:/restore -v $(pwd):/backup:ro alpine:3.20 tar xzf /backup/data-vol-backup.tar.gz -C /restore
ilhamwidi@3123510601:~/docker-lab/bab-3$ docker run --rm -v data-vol-restore:/data alpine:3.20 cat /data/log.txt
Sun Nov 29 12:56:33 UTC 2026
Sun Nov 29 12:56:38 UTC 2026
Sun Nov 29 12:56:43 UTC 2026
Sun Nov 29 12:56:48 UTC 2026
```

Sebagai pembanding, data pada `tmpfs` hanya berada di memori dan hilang setelah container di-restart:

```console
ilhamwidi@3123510601:~/docker-lab/bab-3$ docker run -d --name tmpfs-test --tmpfs /cache alpine:3.20 sleep 600
78019729b3b552cf5983afacc815b524eed30da59b37de57066207695a86d0a2
ilhamwidi@3123510601:~/docker-lab/bab-3$ docker exec tmpfs-test sh -c "echo data-sementara > /cache/a.txt && ls -l /cache"
total 4
-rw-r--r--    1 root     root            15 Nov 29 12:56 a.txt
ilhamwidi@3123510601:~/docker-lab/bab-3$ docker restart tmpfs-test
tmpfs-test
ilhamwidi@3123510601:~/docker-lab/bab-3$ docker exec tmpfs-test ls -l /cache
total 0
ilhamwidi@3123510601:~/docker-lab/bab-3$ docker rm -f tmpfs-test
tmpfs-test
```

## 3. Docker Compose Stack (Nginx–Flask–PostgreSQL)

Stack multi-container dibuat dengan `compose.yaml` dari cheatsheet Bab 3. Layanan dipisahkan menjadi dua network (`frontend` dan `backend`), Nginx hanya dipublikasikan ke `127.0.0.1:8080`, dan pembuatan service `app` ditunda (`depends_on`) hingga database `db` dinyatakan sehat (`service_healthy`) melalui `pg_isready`.

```console
ilhamwidi@3123510601:~/docker-lab/bab-3$ find . -maxdepth 2 -type f | sort
./app/app.py
./app/Dockerfile
./app/requirements.txt
./compose.yaml
./data-vol-backup.tar.gz
./html/index.html
./nginx.conf
ilhamwidi@3123510601:~/docker-lab/bab-3$ docker compose config --services
db
app
web
ilhamwidi@3123510601:~/docker-lab/bab-3$ docker compose up -d --build
#0 building with "default" instance using docker driver

#1 [app internal] load build definition from Dockerfile
#1 transferring dockerfile: 307B done
#1 DONE 0.0s

#2 [app internal] load metadata for docker.io/library/python:3.12-slim
#2 DONE 0.0s

#3 [app internal] load .dockerignore
#3 transferring context: 2B done
#3 DONE 0.0s

#4 [app 1/6] FROM docker.io/library/python:3.12-slim
#4 CACHED

#5 [app internal] load build context
#5 transferring context: 1.40kB done
#5 DONE 0.0s

#6 [app 2/6] WORKDIR /app
#6 DONE 0.1s

#7 [app 3/6] COPY requirements.txt .
#7 DONE 0.1s

#8 [app 4/6] RUN pip install --no-cache-dir -r requirements.txt
… [37 baris progres dipangkas] …
#8 6.024 Installing collected packages: typing-extensions, psycopg-binary, packaging, markupsafe, itsdangerous, click, blinker, werkzeug, psycopg, jinja2, gunicorn, Flask
#8 6.922 Successfully installed Flask-3.1.2 blinker-1.9.0 click-8.5.1 gunicorn-23.0.0 itsdangerous-2.2.0 jinja2-3.1.6 markupsafe-3.0.4 packaging-26.4 psycopg-3.2.9 psycopg-binary-3.2.9 typing-extensions-4.16.0 werkzeug-3.1.9
#8 6.924 WARNING: Running pip as the 'root' user can result in broken permissions and conflicting behaviour with the system package manager, possibly rendering your system unusable. It is recommended to use a virtual environment instead: https://pip.pypa.io/warnings/venv. Use the --root-user-action option if you know what you are doing and want to suppress this warning.
#8 7.086
#8 7.086 [notice] A new release of pip is available: 25.0.1 -> 26.3
#8 7.086 [notice] To update, run: pip install --upgrade pip
#8 DONE 7.3s

#9 [app 5/6] COPY app.py .
#9 DONE 0.1s

#10 [app 6/6] RUN useradd --system --uid 10001 appuser
#10 0.376 useradd warning: appuser's uid 10001 is greater than SYS_UID_MAX 999
#10 DONE 0.5s

#11 [app] exporting to image
#11 exporting layers
#11 exporting layers 0.2s done
#11 writing image sha256:ca09e57a3621400a2b86e3a6d713ebe67c710039fddf658f65af7744b3d20ee1 done
#11 naming to docker.io/library/bab-3-app done
#11 DONE 0.3s
 Network bab-3_frontend  Creating
 Network bab-3_frontend  Created
 Network bab-3_backend  Creating
 Network bab-3_backend  Created
 Volume "bab-3_pg-data"  Creating
 Volume "bab-3_pg-data"  Created
 Container bab-3-db-1  Creating
 Container bab-3-db-1  Created
 Container bab-3-app-1  Creating
 Container bab-3-app-1  Created
 Container bab-3-web-1  Creating
 Container bab-3-web-1  Created
 Container bab-3-db-1  Starting
 Container bab-3-db-1  Started
 Container bab-3-db-1  Waiting
 Container bab-3-db-1  Healthy
 Container bab-3-app-1  Starting
 Container bab-3-app-1  Started
 Container bab-3-web-1  Starting
 Container bab-3-web-1  Started
ilhamwidi@3123510601:~/docker-lab/bab-3$ docker compose ps
NAME          IMAGE                COMMAND                  SERVICE   CREATED          STATUS                    PORTS
bab-3-app-1   bab-3-app            "gunicorn --bind 0.0…"   app       12 seconds ago   Up 4 seconds              5000/tcp
bab-3-db-1    postgres:16-alpine   "docker-entrypoint.s…"   db        12 seconds ago   Up 10 seconds (healthy)   5432/tcp
bab-3-web-1   nginx:alpine         "/docker-entrypoint.…"   web       11 seconds ago   Up 3 seconds              127.0.0.1:8080->80/tcp
ilhamwidi@3123510601:~/docker-lab/bab-3$ curl -s http://localhost:8080/
{"database":"PostgreSQL 16.16 on x86_64-pc-linux-musl, compiled by gcc (Alpine 15.2.0) 15.2.0, 64-bit","message":"Nginx, Flask, dan PostgreSQL berhasil terhubung","status":"ok"}
ilhamwidi@3123510601:~/docker-lab/bab-3$ curl -i http://localhost:8080/health
HTTP/1.1 200 OK
Server: nginx/1.31.10
Date: Sun, 29 Nov 2026 12:57:25 GMT
Content-Type: application/json
Content-Length: 21
Connection: keep-alive

{"status":"healthy"}
```

Halaman statis `/static.html` awalnya menghasilkan 404 (dibahas di bagian 5) dan berhasil setelah berkasnya dibuat:

```console
ilhamwidi@3123510601:~/docker-lab/bab-3$ curl -s -o /dev/null -w "%{http_code}\n" http://localhost:8080/static.html
404
ilhamwidi@3123510601:~/docker-lab/bab-3$ docker compose logs web 2>&1 | grep -m1 "static.html"
web-1  | 172.18.0.1 - - [29/Nov/2026:12:57:25 +0000] "GET /static.html HTTP/1.1" 404 154 "-" "curl/8.14.1" "-"
ilhamwidi@3123510601:~/docker-lab/bab-3$ ls html/
index.html
ilhamwidi@3123510601:~/docker-lab/bab-3$ cp html/index.html html/static.html
ilhamwidi@3123510601:~/docker-lab/bab-3$ curl -s -o /dev/null -w "%{http_code}\n" http://localhost:8080/static.html
200
ilhamwidi@3123510601:~/docker-lab/bab-3$ curl -s http://localhost:8080/static.html
<!DOCTYPE html>
<html lang="id">
<head>
    <meta charset="UTF-8">
    <title>Laboratorium Docker Compose</title>
</head>
<body>
    <h1>Docker Compose Bab 3</h1>
    <p>Bind mount Nginx berhasil digunakan.</p>
</body>
</html>
```

Bind mount `./html` terbukti: perubahan berkas di host langsung terlihat tanpa rebuild image.

```console
ilhamwidi@3123510601:~/docker-lab/bab-3$ sed -i 's#berhasil digunakan#berhasil digunakan (diubah dari host tanpa rebuild)#' html/static.html
ilhamwidi@3123510601:~/docker-lab/bab-3$ curl -s http://localhost:8080/static.html | grep "<p>"
    <p>Bind mount Nginx berhasil digunakan (diubah dari host tanpa rebuild).</p>
```

Uji kegagalan dependency saat runtime: database dihentikan, lalu dijalankan kembali.

```console
ilhamwidi@3123510601:~/docker-lab/bab-3$ docker compose stop db
 Container bab-3-db-1  Stopping
 Container bab-3-db-1  Stopped
ilhamwidi@3123510601:~/docker-lab/bab-3$ curl -s -o /dev/null -w "%{http_code}\n" http://localhost:8080/health
503
ilhamwidi@3123510601:~/docker-lab/bab-3$ curl -s http://localhost:8080/
{"detail":"[Errno -2] Name or service not known","message":"Koneksi database gagal","status":"error"}
ilhamwidi@3123510601:~/docker-lab/bab-3$ docker compose ps
NAME          IMAGE          COMMAND                  SERVICE   CREATED          STATUS         PORTS
bab-3-app-1   bab-3-app      "gunicorn --bind 0.0…"   app       15 seconds ago   Up 7 seconds   5000/tcp
bab-3-web-1   nginx:alpine   "/docker-entrypoint.…"   web       14 seconds ago   Up 6 seconds   127.0.0.1:8080->80/tcp
ilhamwidi@3123510601:~/docker-lab/bab-3$ docker compose start db
 Container bab-3-db-1  Starting
 Container bab-3-db-1  Started
ilhamwidi@3123510601:~/docker-lab/bab-3$ docker compose ps db
NAME         IMAGE                COMMAND                  SERVICE   CREATED          STATUS                   PORTS
bab-3-db-1   postgres:16-alpine   "docker-entrypoint.s…"   db        25 seconds ago   Up 9 seconds (healthy)   5432/tcp
ilhamwidi@3123510601:~/docker-lab/bab-3$ curl -s -o /dev/null -w "%{http_code}\n" http://localhost:8080/health
200
```

Cleanup (perintah `down -v` menghapus volume `pg-data` secara permanen):

```console
ilhamwidi@3123510601:~/docker-lab/bab-3$ docker compose down -v
 Container bab-3-web-1  Stopping
 Container bab-3-web-1  Stopped
 Container bab-3-web-1  Removing
 Container bab-3-web-1  Removed
 Container bab-3-app-1  Stopping
 Container bab-3-app-1  Stopped
 Container bab-3-app-1  Removing
 Container bab-3-app-1  Removed
 Container bab-3-db-1  Stopping
 Container bab-3-db-1  Stopped
 Container bab-3-db-1  Removing
 Container bab-3-db-1  Removed
 Volume bab-3_pg-data  Removing
 Network bab-3_backend  Removing
 Network bab-3_frontend  Removing
 Volume bab-3_pg-data  Removed
 Network bab-3_backend  Removed
 Network bab-3_frontend  Removed
ilhamwidi@3123510601:~/docker-lab/bab-3$ docker volume rm data-vol data-vol-restore
data-vol
data-vol-restore
ilhamwidi@3123510601:~/docker-lab/bab-3$ docker network rm lab-net
lab-net
```

## 4. Jawaban Evaluasi dan Latihan Mandiri

| Pertanyaan Evaluasi | Jawaban Analisis |
|---|---|
| 1. Mengapa user-defined bridge lebih baik daripada default bridge untuk multi-container app? | User-defined bridge secara otomatis menyediakan fitur resolusi DNS berdasarkan nama/alias container, memungkinkan antar-layanan berkomunikasi via nama (misal: `db:5432`) tanpa hardcode IP. Selain itu, ia memberikan isolasi jaringan logis yang memisahkan aplikasi satu dari aplikasi lain di host yang sama. |
| 2. Apa risiko bind mount terhadap keamanan host? | Bind mount memiliki default akses write, artinya proses dalam container berpotensi menghapus, menimpa, atau memanipulasi struktur file sistem operasi host jika path yang di-mount terlalu luas. Deployment juga sangat bergantung pada kepemilikan direktori spesifik host (UID/GID), yang bisa memicu permission escalation. |
| 3. Apa perbedaan docker compose down dan docker compose down -v? | `docker compose down` hanya menghentikan dan menghapus container beserta network proyek. Sementara penambahan flag `-v` (volumes) bersifat destruktif; ia juga akan menghapus secara permanen semua named volume yang dideklarasikan pada file compose, menghancurkan data aplikasi/database secara keseluruhan. |
| 4. Kapan depends_on dengan healthcheck lebih tepat daripada depends_on biasa? | Tepat digunakan saat suatu layanan aplikasi (misal API) mutlak membutuhkan database yang sudah berstatus ready to accept connections. `depends_on` biasa hanya memastikan container database "hidup" (up), padahal proses internalnya mungkin masih melakukan pemulihan atau migrasi skema. |
| 5. Bagaimana strategi backup volume untuk database produksi? | Named volume hanya persist, tetapi tidak terproteksi otomatis dari kehilangan data. Strategi produksi wajib mengkombinasikan dump aplikasi internal (seperti `pg_dump`) yang terenkripsi dan dijadwalkan berkala (cron), diverifikasi integritasnya, serta dipindahkan ke penyimpanan off-site (seperti S3) lengkap dengan siklus retensi dan uji restore reguler. |

## 5. Laporan Analisis Wajib

- **Masalah & Diagnosis:** Setelah stack berjalan, `http://localhost:8080/static.html` menghasilkan **404**. Log Nginx (`docker compose logs web`) mencatat `GET /static.html` dengan status 404, dan `ls html/` menunjukkan hanya ada `index.html`. Akar masalahnya ada pada pasangan konfigurasi: `nginx.conf` memetakan `location = /static.html` ke `/usr/share/nginx/html/static.html`, sedangkan langkah cheatsheet hanya membuat `html/index.html`. Penanganannya membuat `html/static.html` (alternatifnya mengubah `location` agar menunjuk ke berkas yang ada), lalu permintaan yang sama menghasilkan **200**. Uji kegagalan lain juga dilakukan: ketika `db` dihentikan, `/health` mengembalikan **503** dan `/` mengembalikan pesan `Koneksi database gagal` dengan detail `[Errno -2] Name or service not known` (menurut kode `app.py`, respons ini berstatus 500). Nama `db` tidak lagi dapat di-resolve karena container-nya berhenti. Setelah `db` dijalankan kembali dan *healthy*, `/health` kembali **200**. Ini menunjukkan `depends_on: condition: service_healthy` hanya menjaga urutan saat startup, bukan ketersediaan saat runtime.
- **Risiko Keamanan/Operasional:** Adanya konfigurasi Environment Variables berupa plaintext kredensial (`POSTGRES_PASSWORD: labpass123`) di dalam file Compose. Secara operasional, ini dapat terekspos ketika inspeksi runtime container dijalankan atau file ini masuk ke Version Control System (Git) tanpa proteksi.
- **Rekomendasi Production:** Jika aplikasi tiga-lapis (three-tier) ini akan dipromosikan ke tahap production:
  - Ganti plaintext password di variabel lingkungan dengan mekanisme Docker Secrets atau gunakan Vault.
  - Database tidak boleh di-expose ke host interface. Hindari mencantumkan mapping `ports: "5432:5432"` pada service db, cukup gunakan network backend secara murni agar hanya app yang bisa mengakses.
  - Gunakan tag versi image spesifik dengan digest checksum (SHA256), bukan sekadar tag dinamis seperti `16-alpine`.
