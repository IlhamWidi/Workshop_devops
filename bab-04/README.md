# Laporan Praktikum Bab 4 — Web Service Container: Apache, Nginx, Reverse Proxy, dan TLS

| | |
|---|---|
| **Nama** | Ilham Widi Mahendra |
| **NRP** | 3126640023 |
| **Kelas** | D4 RPL-LJ IT B |
| **Institusi** | Politeknik Elektronika Negeri Surabaya |
| **Lingkungan** | VM VirtualBox Debian 13 (trixie), Docker Engine 26.1.5, Docker Compose 2.26.1 |
| **Tanggal eksekusi** | 29 November 2026 |
| **Modul** | [bab-04.md](https://github.com/ferryas-pens/devsecops/blob/main/bab-04.md) dan [cheatsheet Bab 4](https://github.com/ferryas-pens/devsecops/blob/main/cheatsheets/bab-04-cs.md) |

> Seluruh output adalah transkrip asli terminal VM. Baris progres unduhan/build, progres pembangkitan kunci RSA, dan meter progres `curl` dipangkas agar mudah dibaca; setiap pemangkasan progres ditandai.

## 1. Persiapan Direktori dan Pembuatan Sertifikat TLS

Praktikum ini menyiapkan direktori untuk komponen proxy, backend, dan aplikasi. Sertifikat TLS *self-signed* dibuat untuk keperluan HTTPS di mesin lokal; kunci privat diberi izin `600`.

```console
ilhamwidi@3123510601:~$ mkdir -p ~/docker-lab/bab-4/{apache/sites,nginx/conf,certs,logs/nginx,app}
ilhamwidi@3123510601:~$ cd ~/docker-lab/bab-4
ilhamwidi@3123510601:~/docker-lab/bab-4$ openssl req -x509 -nodes -days 365 -newkey rsa:2048 -keyout certs/lab.key -out certs/lab.crt -subj "/CN=localhost/O=DevSecOps Docker Lab" -addext "subjectAltName=DNS:localhost,IP:127.0.0.1"
… [2 baris progres dipangkas] …
-----
ilhamwidi@3123510601:~/docker-lab/bab-4$ chmod 600 certs/lab.key && chmod 644 certs/lab.crt
ilhamwidi@3123510601:~/docker-lab/bab-4$ ls -l certs
total 8
-rw-r--r-- 1 ilhamwidi ilhamwidi 1237 Nov 29 19:57 lab.crt
-rw------- 1 ilhamwidi ilhamwidi 1704 Nov 29 19:57 lab.key
ilhamwidi@3123510601:~/docker-lab/bab-4$ openssl x509 -in certs/lab.crt -noout -subject -enddate -ext subjectAltName
subject=CN=localhost, O=DevSecOps Docker Lab
notAfter=Nov 29 12:57:42 2027 GMT
X509v3 Subject Alternative Name:
    DNS:localhost, IP Address:127.0.0.1
```

## 2. Validasi Konfigurasi dan Eksekusi Compose Stack

Seluruh berkas konfigurasi (`compose.yaml`, `nginx/conf/default.conf`, aplikasi Flask, halaman Apache) dibuat sesuai cheatsheet, lalu stack divalidasi dan dijalankan. `proxy` baru dijalankan setelah `flask-app` lolos healthcheck.

```console
ilhamwidi@3123510601:~/docker-lab/bab-4$ find . -maxdepth 3 -type f | sort
./apache/sites/index.html
./app/app.py
./app/Dockerfile
./app/requirements.txt
./certs/lab.crt
./certs/lab.key
./compose.yaml
./nginx/conf/default.conf
ilhamwidi@3123510601:~/docker-lab/bab-4$ docker compose config --services
apache-web
flask-app
proxy
ilhamwidi@3123510601:~/docker-lab/bab-4$ docker compose up -d --build
 apache-web Pulling
… [91 baris progres dipangkas] …
 apache-web Pulled
#0 building with "default" instance using docker driver

#1 [flask-app internal] load build definition from Dockerfile
#1 transferring dockerfile: 324B done
#1 DONE 0.0s

#2 [flask-app internal] load metadata for docker.io/library/python:3.12-slim
#2 DONE 0.0s

#3 [flask-app internal] load .dockerignore
#3 transferring context: 2B done
#3 DONE 0.0s

#4 [flask-app 1/6] FROM docker.io/library/python:3.12-slim
#4 DONE 0.0s

#5 [flask-app internal] load build context
#5 transferring context: 484B done
#5 DONE 0.0s

#6 [flask-app 2/6] WORKDIR /app
#6 CACHED

#7 [flask-app 3/6] COPY requirements.txt .
#7 DONE 0.6s

#8 [flask-app 4/6] RUN pip install --no-cache-dir -r requirements.txt
… [27 baris progres dipangkas] …
#8 3.311 Installing collected packages: packaging, markupsafe, itsdangerous, click, blinker, werkzeug, jinja2, gunicorn, Flask
#8 3.871 Successfully installed Flask-3.1.2 blinker-1.9.0 click-8.5.1 gunicorn-23.0.0 itsdangerous-2.2.0 jinja2-3.1.6 markupsafe-3.0.4 packaging-26.4 werkzeug-3.1.9
#8 3.872 WARNING: Running pip as the 'root' user can result in broken permissions and conflicting behaviour with the system package manager, possibly rendering your system unusable. It is recommended to use a virtual environment instead: https://pip.pypa.io/warnings/venv. Use the --root-user-action option if you know what you are doing and want to suppress this warning.
#8 4.055
#8 4.055 [notice] A new release of pip is available: 25.0.1 -> 26.3
#8 4.055 [notice] To update, run: pip install --upgrade pip
#8 DONE 4.2s

#9 [flask-app 5/6] COPY app.py .
#9 DONE 0.1s

#10 [flask-app 6/6] RUN useradd --system --uid 10001 --no-create-home appuser
#10 0.298 useradd warning: appuser's uid 10001 is greater than SYS_UID_MAX 999
#10 DONE 0.4s

#11 [flask-app] exporting to image
#11 exporting layers
#11 exporting layers 0.2s done
#11 writing image sha256:21edce9781cf813723b522034ed9956515f9b90c6254efc214c4775b2b0b0f5f done
#11 naming to docker.io/library/bab-4-flask-app done
#11 DONE 0.2s
 Network bab-4_web-net  Creating
 Network bab-4_web-net  Created
 Container bab-4-apache-web-1  Creating
 Container bab-4-flask-app-1  Creating
 Container bab-4-apache-web-1  Created
 Container bab-4-flask-app-1  Created
 Container bab-4-proxy-1  Creating
 Container bab-4-proxy-1  Created
 Container bab-4-flask-app-1  Starting
 Container bab-4-apache-web-1  Starting
 Container bab-4-flask-app-1  Started
 Container bab-4-apache-web-1  Started
 Container bab-4-flask-app-1  Waiting
 Container bab-4-flask-app-1  Healthy
 Container bab-4-proxy-1  Starting
 Container bab-4-proxy-1  Started
ilhamwidi@3123510601:~/docker-lab/bab-4$ docker compose ps
NAME                 IMAGE              COMMAND                  SERVICE      CREATED          STATUS                   PORTS
bab-4-apache-web-1   httpd:2.4-alpine   "httpd-foreground"       apache-web   10 seconds ago   Up 9 seconds             80/tcp
bab-4-flask-app-1    bab-4-flask-app    "gunicorn --bind 0.0…"   flask-app    10 seconds ago   Up 9 seconds (healthy)   5000/tcp
bab-4-proxy-1        nginx:alpine       "/docker-entrypoint.…"   proxy        10 seconds ago   Up 3 seconds             127.0.0.1:8080->80/tcp, 127.0.0.1:8443->443/tcp
```

## 3. Pengujian Reverse Proxy, Redirect, TLS, dan Isolasi

Pengujian memverifikasi redirect HTTP ke HTTPS (301), halaman Apache dan API Flask melalui HTTPS, serta negosiasi TLS. Flag `-k` hanya dipakai karena sertifikat lab *self-signed*.

```console
ilhamwidi@3123510601:~/docker-lab/bab-4$ curl -I http://localhost:8080/
HTTP/1.1 301 Moved Permanently
Server: nginx/1.31.10
Date: Sun, 29 Nov 2026 12:58:11 GMT
Content-Type: text/html
Content-Length: 170
Connection: keep-alive
Location: https://localhost:8443/

ilhamwidi@3123510601:~/docker-lab/bab-4$ curl -k -i https://localhost:8443/
HTTP/1.1 200 OK
Server: nginx/1.31.10
Date: Sun, 29 Nov 2026 12:58:11 GMT
Content-Type: text/html
Content-Length: 282
Connection: keep-alive
Last-Modified: Sun, 29 Nov 2026 12:57:42 GMT
ETag: "11a-66169d6b8a62e"
Accept-Ranges: bytes
X-Content-Type-Options: nosniff
X-Frame-Options: DENY
Referrer-Policy: no-referrer

<!DOCTYPE html>
<html lang="id">
<head>
    <meta charset="UTF-8">
    <title>DevSecOps Bab 4</title>
</head>
<body>
    <h1>Apache di Belakang Nginx</h1>
    <p>Halaman Bab 4 berhasil dilayani melalui reverse proxy.</p>
    <p><a href="/api/">Uji Flask API</a></p>
</body>
</html>
ilhamwidi@3123510601:~/docker-lab/bab-4$ curl -k -s https://localhost:8443/api/
{"forwarded_proto":"https","message":"API Bab 4 berhasil diakses melalui Nginx","service":"flask-app","status":"ok"}
ilhamwidi@3123510601:~/docker-lab/bab-4$ curl -k -i https://localhost:8443/api/health
HTTP/1.1 200 OK
Server: nginx/1.31.10
Date: Sun, 29 Nov 2026 12:58:11 GMT
Content-Type: application/json
Content-Length: 21
Connection: keep-alive
X-Content-Type-Options: nosniff
X-Frame-Options: DENY
Referrer-Policy: no-referrer

{"status":"healthy"}
ilhamwidi@3123510601:~/docker-lab/bab-4$ openssl s_client -connect localhost:8443 -servername localhost -brief </dev/null
Connecting to 127.0.0.1
depth=0 CN=localhost, O=DevSecOps Docker Lab
verify error:num=18:self-signed certificate
CONNECTION ESTABLISHED
Protocol version: TLSv1.3
Ciphersuite: TLS_AES_256_GCM_SHA384
Peer certificate: CN=localhost, O=DevSecOps Docker Lab
Hash used: SHA256
Signature type: rsa_pss_rsae_sha256
Verification error: self-signed certificate
Negotiated TLS1.3 group: X25519MLKEM768
DONE
```

Hanya `proxy` yang mem-publish port; backend hanya dapat dijangkau dari dalam network `web-net`. Request tercatat pada access log Nginx di direktori host:

```console
ilhamwidi@3123510601:~/docker-lab/bab-4$ docker compose ps --format "table {{.Service}}\t{{.Status}}\t{{.Ports}}"
SERVICE      STATUS                    PORTS
apache-web   Up 10 seconds             80/tcp
flask-app    Up 10 seconds (healthy)   5000/tcp
proxy        Up 3 seconds              127.0.0.1:8080->80/tcp, 127.0.0.1:8443->443/tcp
ilhamwidi@3123510601:~/docker-lab/bab-4$ docker compose exec -T proxy wget -qO- http://flask-app:5000/health
{"status":"healthy"}
ilhamwidi@3123510601:~/docker-lab/bab-4$ tail -n 4 logs/nginx/access.log
172.20.0.1 - - [29/Nov/2026:12:58:11 +0000] "HEAD / HTTP/1.1" 301 0 "-" "curl/8.14.1" "-"
172.20.0.1 - - [29/Nov/2026:12:58:11 +0000] "GET / HTTP/1.1" 200 282 "-" "curl/8.14.1" "-"
172.20.0.1 - - [29/Nov/2026:12:58:11 +0000] "GET /api/ HTTP/1.1" 200 117 "-" "curl/8.14.1" "-"
172.20.0.1 - - [29/Nov/2026:12:58:11 +0000] "GET /api/health HTTP/1.1" 200 21 "-" "curl/8.14.1" "-"
```

## 4. Jawaban Evaluasi dan Latihan Mandiri

| Pertanyaan Evaluasi | Jawaban Analisis |
|---|---|
| 1. Mengapa reverse proxy tidak seharusnya menjalankan semua logic aplikasi? | Reverse proxy adalah titik masuk bersama untuk semua backend, sehingga tugasnya sebaiknya terbatas pada urusan lintas layanan: terminasi TLS, routing, header keamanan, dan pencatatan akses. Jika logic bisnis ditaruh di proxy, setiap perubahan fitur menyentuh komponen yang melayani semua aplikasi. Risikonya ikut membesar, proxy sulit diuji, dan tidak dapat di-scale terpisah dari aplikasi. Pada lab ini, Nginx hanya me-route `/` ke Apache dan `/api/` ke Flask; logika API tetap berada di Flask. |
| 2. Apa perbedaan TLS termination dan end-to-end TLS? | Pada TLS termination, koneksi terenkripsi berakhir di proxy, lalu proxy meneruskan request ke backend lewat HTTP biasa. Pada lab ini TLSv1.3 berakhir di Nginx, sedangkan Nginx ke Flask memakai HTTP; karena itu Flask menerima header `X-Forwarded-Proto: https` untuk mengetahui skema asli. Pada end-to-end TLS, koneksi proxy ke backend juga dienkripsi (re-encrypt atau TLS passthrough), sehingga trafik di jaringan internal tidak terbaca walaupun jaringan tersebut disusupi. Konsekuensinya, backend harus mengelola sertifikat sendiri dan ada tambahan beban kriptografi. |
| 3. Bagaimana cara mengisolasi backend agar tidak langsung diakses dari host? | Prinsipnya *least exposure*. Backend (`apache-web` dan `flask-app`) tidak diberi `ports:` sehingga hanya terjangkau dari network internal `web-net`. Hanya service proxy Nginx yang bertugas sebagai pintu gerbang (ingress) untuk menerima dan merutekan trafik masuk, sehingga TLS dan kontrol akses terpusat di satu titik. Bukti lab: `docker compose ps` menunjukkan hanya `proxy` yang memiliki published port (`127.0.0.1:8080` dan `127.0.0.1:8443`), sedangkan `flask-app` hanya dapat dicapai dari dalam container `proxy`. Isolasi dapat diperketat dengan network `internal: true` untuk segmen backend. |
| 4. Apa konsekuensi menyimpan private key TLS di bind mount? | Kunci privat tersimpan sebagai berkas biasa di disk host (`certs/lab.key`), sehingga keamanannya bergantung pada izin berkas host, cadangan (backup), dan siapa saja yang bisa membaca direktori proyek. Kunci juga berisiko ikut ter-commit ke Git atau tersalin ke image bila tidak dikecualikan. Mount secara `:ro` membuat container Nginx hanya bisa membaca sertifikat dan kunci privat untuk terminasi TLS; bila container terkompromi, penyerang tidak bisa menimpa, mengubah, atau menghapus berkasnya dari host, tetapi masih bisa membaca dan mencuri kunci tersebut. Karena itu izin kunci dibatasi (`600`), direktori `certs/` dikeluarkan dari Git, dan untuk produksi kunci sebaiknya disimpan di secret manager, Docker secrets, atau diterbitkan otomatis (misalnya ACME/Let's Encrypt) dengan rotasi berkala. |
| 5. Bandingkan log Nginx dan log Apache dari sisi format dan kegunaan debugging. | Nginx pada lab ini mencatat format *combined* ke `logs/nginx/access.log` di host: IP klien, waktu, request, status, ukuran, referer, user-agent, dan `X-Forwarded-For`. Galat upstream tercatat terpisah di `error.log`, misalnya `upstream timed out` pada bagian 5. Apache (image `httpd`) menulis format *common* ke stdout container (dibaca dengan `docker compose logs apache-web`) tanpa referer dan user-agent. IP yang tercatat adalah IP container Nginx (`172.23.0.4`), bukan IP klien. Untuk debugging, log Nginx menjawab apa yang dilihat klien dan apakah backend bermasalah; log Apache menjawab apa yang diterima backend. Agar keduanya dapat dikorelasikan, Apache perlu mencatat `X-Forwarded-For`/`X-Real-IP`, dan sebaiknya ditambahkan request ID yang sama di kedua log. Lihat contoh log di bawah tabel. |

Contoh log asli untuk soal 5 (request yang sama terlihat di Nginx dan Apache; `/api/` tidak melewati Apache):

```console
ilhamwidi@3123510601:~/docker-lab/bab-4$ curl -k -s -o /dev/null -w "%{http_code}\n" https://localhost:8443/
200
ilhamwidi@3123510601:~/docker-lab/bab-4$ curl -k -s -o /dev/null -w "%{http_code}\n" https://localhost:8443/tidak-ada.html
404
ilhamwidi@3123510601:~/docker-lab/bab-4$ curl -k -s -o /dev/null -w "%{http_code}\n" https://localhost:8443/api/
200
ilhamwidi@3123510601:~/docker-lab/bab-4$ tail -n 3 logs/nginx/access.log
172.23.0.1 - - [29/Nov/2026:13:02:55 +0000] "GET / HTTP/1.1" 200 282 "-" "curl/8.14.1" "-"
172.23.0.1 - - [29/Nov/2026:13:02:55 +0000] "GET /tidak-ada.html HTTP/1.1" 404 236 "-" "curl/8.14.1" "-"
172.23.0.1 - - [29/Nov/2026:13:02:55 +0000] "GET /api/ HTTP/1.1" 200 117 "-" "curl/8.14.1" "-"
ilhamwidi@3123510601:~/docker-lab/bab-4$ docker compose logs --no-log-prefix apache-web 2>&1 | tail -n 2
172.23.0.4 - - [29/Nov/2026:13:02:55 +0000] "GET / HTTP/1.1" 200 282
172.23.0.4 - - [29/Nov/2026:13:02:55 +0000] "GET /tidak-ada.html HTTP/1.1" 404 236
```

## 5. Laporan Analisis Wajib

- **Masalah & Diagnosis:** Saat backend `flask-app` dihentikan untuk menguji kegagalan, request ke `https://localhost:8443/api/` tidak langsung gagal, tetapi menunggu lalu berakhir dengan **504 Gateway Timeout**. `error.log` Nginx mencatat `upstream timed out (110: Operation timed out) while connecting to upstream ... upstream: "http://172.20.0.2:5000/"`. Penyebabnya: Nginx me-resolve nama `flask-app` saat start dan terus memakai IP lama, sehingga koneksi ke container yang sudah berhenti menunggu sampai batas `proxy_connect_timeout` (bawaan 60 detik). Diagnosis memakai `docker compose ps` dan `logs/nginx/error.log`. Setelah `flask-app` dijalankan kembali dan *healthy*, request yang sama kembali **200**.

```console
ilhamwidi@3123510601:~/docker-lab/bab-4$ docker compose stop flask-app
 Container bab-4-flask-app-1  Stopping
 Container bab-4-flask-app-1  Stopped
ilhamwidi@3123510601:~/docker-lab/bab-4$ curl -k -s -o /dev/null -w "%{http_code}\n" https://localhost:8443/api/
504
ilhamwidi@3123510601:~/docker-lab/bab-4$ tail -n 1 logs/nginx/error.log
2026/11/29 12:59:13 [error] 23#23: *9 upstream timed out (110: Operation timed out) while connecting to upstream, client: 172.20.0.1, server: localhost, request: "GET /api/ HTTP/1.1", upstream: "http://172.20.0.2:5000/", host: "localhost:8443"
ilhamwidi@3123510601:~/docker-lab/bab-4$ docker compose start flask-app
 Container bab-4-flask-app-1  Starting
 Container bab-4-flask-app-1  Started
ilhamwidi@3123510601:~/docker-lab/bab-4$ docker compose ps flask-app
NAME                IMAGE             COMMAND                  SERVICE     CREATED              STATUS                   PORTS
bab-4-flask-app-1   bab-4-flask-app   "gunicorn --bind 0.0…"   flask-app   About a minute ago   Up 7 seconds (healthy)   5000/tcp
ilhamwidi@3123510601:~/docker-lab/bab-4$ curl -k -s -o /dev/null -w "%{http_code}\n" https://localhost:8443/api/
200
```

- **Risiko Keamanan/Operasional:** Penggunaan sertifikat tipe *self-signed* (dibuat manual melalui `openssl` lokal) menyebabkan *browser* modern dan *client* API menolak koneksi secara default (memicu *security warning* `NET::ERR_CERT_AUTHORITY_INVALID`); `openssl s_client` di atas juga melaporkan `Verification error: self-signed certificate`. Di lingkungan dev, ini perlu di-*bypass* menggunakan flag `-k` pada curl.
- **Rekomendasi Production:** Jika arsitektur proxy *multi-container* ini dibawa ke level *production*:
  - Implementasikan *Certificate Authority* yang valid (misalnya Let's Encrypt / Certbot) yang terotomatisasi perpanjangannya, bukan *self-signed*.
  - Pada blok ports Compose, konfigurasi `127.0.0.1:8080:80` harus diubah (misal dihapus bagian IP `127.0.0.1`) karena *binding* tersebut hanya merespons trafik dari localhost mesin itu sendiri, bukan trafik eksternal/internet.
  - Tambahkan proteksi *Web Application Firewall (WAF)* pada level *reverse proxy* Nginx.
  - Perkecil `proxy_connect_timeout` dan aktifkan pemantauan kesehatan upstream agar backend yang mati cepat terdeteksi (gagal cepat), bukan menggantung 60 detik.
