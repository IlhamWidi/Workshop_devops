# Laporan Praktikum Bab 8 — Docker Security: Hardening, Secrets, Trivy, dan Private Registry

| | |
|---|---|
| **Nama** | Ilham Widi Mahendra |
| **NRP** | 3126640023 |
| **Kelas** | D4 RPL-LJ IT B |
| **Institusi** | Politeknik Elektronika Negeri Surabaya |
| **Lingkungan** | VM VirtualBox Debian 13 (trixie), Docker Engine 26.1.5, Docker Compose 2.26.1, Trivy 0.74.0, registry 3.1.1, Flask 3.1.3, gunicorn 26.2.0, image dasar python:3.11.18-slim (Debian 13.8) |
| **Tanggal eksekusi** | 8 Desember 2026 |
| **Modul** | [bab-08.md](https://github.com/ferryas-pens/devsecops/blob/main/bab-08.md) dan [cheatsheet Bab 8](https://github.com/ferryas-pens/devsecops/blob/main/cheatsheets/bab-08-cs.md) |

> Blok `console` berisi transkrip asli terminal VM; baris progres unduhan, build, dan Trivy dipangkas dan setiap pemangkasan ditandai (`… [N baris … dipangkas] …`). Nilai secret aplikasi (`secrets/app_secret.txt`), password registry, dan isi `.env` tidak pernah ditampilkan dan tidak ada di repositori ini. Waktu pada `ls -l` memakai zona waktu VM (WIB, UTC+7), sedangkan log Trivy memakai UTC. Tangkapan layar diambil dari terminal grafis di VM yang sama setelah perbaikan pada bagian 5 selesai, dari eksekusi ulang perintah yang bersangkutan, sehingga menampilkan keadaan akhir; waktu dan umur container berbeda dari transkrip. Klik gambar untuk melihat ukuran penuh.

## Ringkasan

Lab ini membangun image `pens-web:1.0` (Flask dan gunicorn, UID 10001), menjalankannya dengan hardening runtime (rootfs read-only, `/tmp` tmpfs, `cap_drop: ALL`, `no-new-privileges`, seccomp bawaan, batas memory/CPU/PID, secret sebagai file), memindainya dengan Trivy (kerentanan, konfigurasi, secret, SBOM CycloneDX), lalu menerbitkannya ke registry private ber-TLS dan autentikasi hanya setelah security gate lulus. Seluruh 16 kontrol pada tabel verifikasi cheatsheet berstatus PASS (bagian 8), dengan catatan pada beberapa kontrol.

Dua hal tidak berjalan sesuai cheatsheet dan diperbaiki secara minimal: pemindaian pertama gagal karena tmpfs `/tmp` Trivy (64 MiB) tidak cukup untuk mengunduh database kerentanan (144,17 MiB), dan security gate pertama berstatus BLOCKED dengan 11 temuan HIGH yang sudah memiliki perbaikan. Gate lulus setelah Dockerfile diperbarui, tetapi 47 temuan HIGH tanpa perbaikan tetap ada dan hanya lolos karena kebijakan gate memakai `--ignore-unfixed`. Pengujian tambahan menunjukkan bahwa gate hanya berlaku pada script klien: registry menerima `docker push` langsung untuk image yang sama yang diblokir gate.

## 1. Persiapan Direktori dan Validasi Statis

Direktori kerja `~/docker-lab/bab-8` dibuat, direktori sensitif dibatasi ke mode `0700`, dan 12 berkas lab disalin dari cheatsheet Bab 8 tanpa perubahan pada tahap ini (aplikasi, Dockerfile, `requirements.txt`, `compose.yaml`, empat script, serta `.env.example`, `.gitignore`, `.dockerignore`, dan contoh secret); `reports/.gitkeep` dibuat dengan `touch`. `.env` dibuat dari `.env.example` dan dibatasi ke mode `600`. Seluruh script lolos pemeriksaan sintaks (`bash -n`), `app.py` lolos kompilasi, dan konfigurasi Compose valid; keluaran kosong berarti tidak ada galat.

```console
ilhamwidi@3123510601:~$ mkdir -p ~/docker-lab/bab-8/{app,secrets,registry/certs,registry/auth,scripts,reports}
ilhamwidi@3123510601:~$ cd ~/docker-lab/bab-8
ilhamwidi@3123510601:~/docker-lab/bab-8$ chmod 700 secrets registry registry/certs registry/auth
ilhamwidi@3123510601:~/docker-lab/bab-8$ touch reports/.gitkeep
ilhamwidi@3123510601:~/docker-lab/bab-8$ find . -type f | sort
./app/app.py
./app/Dockerfile
./app/requirements.txt
./compose.yaml
./.dockerignore
./.env.example
./.gitignore
./reports/.gitkeep
./scripts/generate-registry-assets.sh
./scripts/push-registry.sh
./scripts/scan-image.sh
./scripts/verify-hardening.sh
./secrets/app_secret.txt.example
```

```console
ilhamwidi@3123510601:~/docker-lab/bab-8$ cp .env.example .env && chmod 600 .env
ilhamwidi@3123510601:~/docker-lab/bab-8$ chmod +x scripts/*.sh
ilhamwidi@3123510601:~/docker-lab/bab-8$ bash -n scripts/generate-registry-assets.sh
ilhamwidi@3123510601:~/docker-lab/bab-8$ bash -n scripts/scan-image.sh
ilhamwidi@3123510601:~/docker-lab/bab-8$ bash -n scripts/push-registry.sh
ilhamwidi@3123510601:~/docker-lab/bab-8$ bash -n scripts/verify-hardening.sh
ilhamwidi@3123510601:~/docker-lab/bab-8$ python3 -m py_compile app/app.py
ilhamwidi@3123510601:~/docker-lab/bab-8$ docker compose config --quiet
```

Catatan: password registry pada `.env` berasal dari nilai contoh di `.env.example` cheatsheet (nilainya tidak ditampilkan), bukan nilai acak. Ini dapat diterima untuk registry yang hanya terikat ke loopback, tetapi menjadi kredensial yang diketahui bersama (lihat bagian 12).

## 2. Secret Aplikasi, Sertifikat TLS, dan Akun Registry

Secret aplikasi dibuat acak (`openssl rand -hex 32`) dan langsung dialihkan ke berkas, sehingga nilainya tidak pernah tampil di terminal. Direktori `secrets` berizin `0700` dan berkas secret `0444`: direktori menutup akses akun host lain, sedangkan berkas harus dapat dibaca UID 10001 di dalam container karena bind mount mempertahankan izin berkas host. Aset registry dibuat oleh `generate-registry-assets.sh`: sertifikat self-signed RSA 3072 bit (CN dan SAN `localhost` serta `127.0.0.1`, 365 hari) dan berkas `htpasswd` berisi hash bcrypt, yang dibuat dengan container `httpd:2.4-alpine` sehingga password dibaca lewat stdin dan tidak tampil pada daftar proses. Dua baris progres yang dipangkas pada keluaran adalah penanda kemajuan pembuatan kunci RSA oleh OpenSSL.

```console
ilhamwidi@3123510601:~/docker-lab/bab-8$ chmod 700 secrets
ilhamwidi@3123510601:~/docker-lab/bab-8$ openssl rand -hex 32 > secrets/app_secret.txt
ilhamwidi@3123510601:~/docker-lab/bab-8$ chmod 444 secrets/app_secret.txt
ilhamwidi@3123510601:~/docker-lab/bab-8$ ./scripts/generate-registry-assets.sh
… [2 baris progres dipangkas] …
-----
[PASS] Sertifikat dan htpasswd berhasil dibuat.
[INFO] Sertifikat berlaku 365 hari untuk localhost.
```

```console
ilhamwidi@3123510601:~/docker-lab/bab-8$ stat -c '%a %n' secrets secrets/app_secret.txt \
  registry registry/certs registry/auth \
  registry/certs/domain.crt registry/certs/domain.key registry/auth/htpasswd
700 secrets
444 secrets/app_secret.txt
700 registry
700 registry/certs
700 registry/auth
644 registry/certs/domain.crt
444 registry/certs/domain.key
444 registry/auth/htpasswd
ilhamwidi@3123510601:~/docker-lab/bab-8$ openssl x509 \
  -in registry/certs/domain.crt \
  -noout \
  -subject \
  -issuer \
  -dates \
  -ext subjectAltName
subject=CN=localhost, O=DevSecOps Lab
issuer=CN=localhost, O=DevSecOps Lab
notBefore=Dec  8 13:22:56 2026 GMT
notAfter=Dec  8 13:22:56 2027 GMT
X509v3 Subject Alternative Name:
    DNS:localhost, IP Address:127.0.0.1
ilhamwidi@3123510601:~/docker-lab/bab-8$ docker info --format '{{json .RegistryConfig.InsecureRegistryCIDRs}}'
["127.0.0.0/8"]
```

Izin `0444` pada `domain.key` dan `htpasswd` disengaja: registry berjalan dengan `cap_drop: ALL` sehingga tidak dapat membaca berkas `0600` milik akun host. Konsekuensinya, kunci privat TLS dapat dibaca oleh proses mana pun milik akun host yang berhasil menembus direktori `0700` (lihat bagian 12).

`InsecureRegistryCIDRs` bernilai `127.0.0.0/8`: Docker daemon memperlakukan registry pada alamat loopback sebagai insecure. Karena itu `docker push` ke `localhost:5000` tidak membuktikan TLS bekerja; bukti TLS diambil dengan `curl` dengan dan tanpa CA lab (bagian 6).

![Mode berkas dan direktori (secret 444 dalam direktori 700), sertifikat CN localhost dengan SAN localhost dan 127.0.0.1 berlaku 365 hari, dan InsecureRegistryCIDRs 127.0.0.0/8](img/03-aset-registry.png)

## 3. Build Image dan Menjalankan Layanan

Sebelum build, `docker image ls` menunjukkan sudah ada image lokal bernama `pens-web:1.0` (47,2 MB, berumur 9 hari). Nama dan umurnya sesuai dengan image dari praktikum Bab 2 (dijalankan ulang 29 November 2026; ID tidak dicocokkan satu per satu). Cheatsheet Bab 8 memakai tag yang sama (`APP_IMAGE=pens-web:1.0`), sehingga build ini memindahkan tag ke image baru dan image Bab 2 menjadi tidak bertag (`<none>`).

```console
ilhamwidi@3123510601:~/docker-lab/bab-8$ docker image ls pens-web
REPOSITORY   TAG       IMAGE ID       CREATED      SIZE
pens-web     1.0       b47c675e430d   9 days ago   47.2MB
```

Build bersifat multi-stage: stage `builder` memasang dependensi ke virtualenv `/opt/venv`, stage `runtime` membuat user `appuser` (UID/GID 10001, tanpa home, shell `nologin`), menyalin virtualenv dan `app.py`, lalu berpindah ke `USER 10001:10001`. Konteks build hanya 903 B karena `.dockerignore` mengecualikan `.env`, `secrets/`, `registry/`, `reports/`, `scripts/`, dan `compose.yaml`; dengan demikian secret tidak ikut terkirim ke builder.

```console
ilhamwidi@3123510601:~/docker-lab/bab-8$ docker compose build --pull app
… [21 baris dipangkas] …
#5 [app internal] load metadata for docker.io/library/python:3.11.18-slim
#5 DONE 7.5s
… [5 baris dipangkas] …
#7 [app internal] load build context
#7 transferring context: 903B done
#7 DONE 0.1s
#8 [app builder 1/4] FROM docker.io/library/python:3.11.18-slim@sha256:7032841967d07aa3353905945dc186901c89b6b319c61425f4439f677a4a8a34
#8 resolve docker.io/library/python:3.11.18-slim@sha256:7032841967d07aa3353905945dc186901c89b6b319c61425f4439f677a4a8a34 0.0s done
… [45 baris progres dipangkas] …
#8 DONE 13.5s
#9 [app runtime 2/5] RUN groupadd --gid "10001" appgroup     && useradd         --uid "10001"         --gid "10001"         --no-create-home         --shell /usr/sbin/nologin         appuser
… [17 baris dipangkas] …
#12 [app builder 4/4] RUN python -m venv /opt/venv     && /opt/venv/bin/pip install --no-cache-dir --requirement requirements.txt
… [29 baris progres dipangkas] …
#12 15.95 Installing collected packages: markupsafe, itsdangerous, gunicorn, click, blinker, werkzeug, jinja2, Flask
#12 16.54 Successfully installed Flask-3.1.3 blinker-1.9.0 click-8.5.1 gunicorn-26.2.0 itsdangerous-2.2.0 jinja2-3.1.6 markupsafe-3.0.4 werkzeug-3.1.9
#12 DONE 16.7s
#14 [app runtime 4/5] COPY --from=builder /opt/venv /opt/venv
#14 DONE 0.5s

#15 [app runtime 5/5] COPY --chown=10001:10001 app/app.py ./app.py
#15 DONE 0.1s
#16 [app] exporting to image
#16 exporting layers
#16 exporting layers 0.3s done
#16 writing image sha256:1f06e0515a43eb480ef5300b4500af67965daa24940f3d6444bc58b6c82535a5 done
#16 naming to docker.io/library/pens-web:1.0 done
#16 DONE 0.3s
```

Layanan `app` dan `registry` kemudian dijalankan. Port hanya dipublikasikan pada `127.0.0.1`. Respons aplikasi menunjukkan UID/GID 10001 dan `secret_ready: true` (secret terbaca tanpa nilainya ditampilkan).

```console
ilhamwidi@3123510601:~/docker-lab/bab-8$ docker compose up -d app registry
 registry Pulling
… [74 baris progres dipangkas] …
 registry Pulled
 Network bab-8_app-net  Creating
 Network bab-8_app-net  Created
 Network bab-8_registry-net  Creating
 Network bab-8_registry-net  Created
 Volume "bab-8_registry-data"  Creating
 Volume "bab-8_registry-data"  Created
 Container bab-8-app-1  Creating
 Container bab-8-registry-1  Creating
 Container bab-8-registry-1  Created
 Container bab-8-app-1  Created
 Container bab-8-app-1  Starting
 Container bab-8-registry-1  Starting
 Container bab-8-app-1  Started
 Container bab-8-registry-1  Started
ilhamwidi@3123510601:~/docker-lab/bab-8$ docker compose ps
NAME               IMAGE            COMMAND                  SERVICE    CREATED          STATUS                    PORTS
bab-8-app-1        pens-web:1.0     "gunicorn --bind=0.0…"   app        13 seconds ago   Up 11 seconds (healthy)   127.0.0.1:8088->8080/tcp
bab-8-registry-1   registry:3.1.1   "/entrypoint.sh /etc…"   registry   13 seconds ago   Up 11 seconds             127.0.0.1:5000->5000/tcp
ilhamwidi@3123510601:~/docker-lab/bab-8$ curl --fail --silent --show-error \
  http://127.0.0.1:8088/ \
  | python3 -m json.tool
{
    "gid": 10001,
    "secret_ready": true,
    "service": "pens-web",
    "status": "running",
    "uid": 10001
}
ilhamwidi@3123510601:~/docker-lab/bab-8$ docker image ls pens-web
REPOSITORY   TAG       IMAGE ID       CREATED          SIZE
pens-web     1.0       1f06e0515a43   39 seconds ago   156MB
```

## 4. Pengujian Hardening Runtime (Negative Test)

`verify-hardening.sh` memeriksa langsung ke container yang berjalan dan menghentikan eksekusi pada kegagalan pertama. Pemeriksaannya: (1) `id -u` adalah 10001; (2) `touch /app/app.py` ditolak dengan "Read-only file system", dan berkas itu dimiliki UID 10001, sehingga penolakan berasal dari rootfs read-only dan bukan dari izin berkas; (3) `/tmp` dapat ditulis; (4) `CapEff` pada `/proc/1/status` bernilai nol; (5) `NoNewPrivs` bernilai 1; (6) `Seccomp` bernilai 2 (mode filter); (7) secret dapat dibaca UID aplikasi; (8) tidak ada variabel lingkungan `APP_SECRET`; (9) tidak ada `docker.sock` di container; (10) `docker inspect` menunjukkan batas memory, swap yang sama dengan memory, CPU, PID, dan rootfs read-only; (11) endpoint `/health` merespons sukses; (12) registry menolak akses anonim dengan HTTP 401 (dengan CA lab); (13) klien tanpa CA lab menolak sertifikat registry (`curl` exit 60).

```console
ilhamwidi@3123510601:~/docker-lab/bab-8$ ./scripts/verify-hardening.sh
[PASS] Proses aplikasi berjalan sebagai UID 10001.
[PASS] Penulisan ke filesystem root ditolak karena rootfs read-only.
[PASS] tmpfs /tmp dapat digunakan aplikasi.
[PASS] Seluruh Linux capability efektif telah dihapus.
[PASS] NoNewPrivs aktif.
[PASS] Profil seccomp aktif (mode filter).
[PASS] Secret dapat dibaca UID aplikasi.
[PASS] Secret tidak diekspos sebagai APP_SECRET.
[PASS] Docker socket tidak tersedia di container aplikasi.
[PASS] Limit memory, swap, CPU, PID, dan read-only rootfs aktif.
[PASS] Health endpoint aplikasi merespons sukses.
[PASS] Registry menolak akses anonim dengan HTTP 401.
[PASS] Klien tanpa CA lab menolak sertifikat registry.
[PASS] Total kontrol terverifikasi: 13
```

Konfigurasi runtime dan konfigurasi image juga disimpan sebagai bukti.

```console
ilhamwidi@3123510601:~/docker-lab/bab-8$ docker inspect "$(docker compose ps -q app)" \
  --format '{{json .HostConfig}}' \
  > reports/app-hostconfig.json
ilhamwidi@3123510601:~/docker-lab/bab-8$ docker image inspect pens-web:1.0 \
  --format '{{json .Config}}' \
  > reports/app-image-config.json
ilhamwidi@3123510601:~/docker-lab/bab-8$ ls -l reports/
total 8
-rw-rw-r-- 1 ilhamwidi ilhamwidi 1807 Dec  8 20:24 app-hostconfig.json
-rw-rw-r-- 1 ilhamwidi ilhamwidi 1100 Dec  8 20:24 app-image-config.json
```

Pemeriksaan ini dijalankan lagi pada image hasil perbaikan (bagian 5.5) dengan hasil yang sama, 13 kontrol PASS.

## 5. Pemindaian Trivy, Perbaikan, dan Security Gate

### 5.1 Skrip pemindaian dan kebijakan gate

`scan-image.sh` menyimpan ID image yang dipindai, menyimpan image sebagai arsip (`docker image save`), lalu menjalankan Trivy lewat service `trivy` di Compose (profil `tools`, rootfs read-only, repositori dipasang read-only, tanpa mount `docker.sock`; Trivy membaca arsip, bukan daemon). Artefaknya: `trivy-image.json` (kerentanan dan secret pada image, serta misconfiguration dan secret pada konfigurasi image), SBOM CycloneDX, `trivy-config.txt` (Dockerfile, severity MEDIUM ke atas), `trivy-secret.txt` (pemindaian secret pada direktori `app/`), `trivy-version.txt`, dan hasil gate. Gate memakai `--severity HIGH,CRITICAL --ignore-unfixed --exit-code 1`: temuan HIGH atau CRITICAL yang sudah memiliki versi perbaikan memblokir; temuan tanpa versi perbaikan tidak. Bila gate lulus, script menulis `SHA256SUMS` untuk tujuh artefak.

### 5.2 Masalah 1 — pemindaian gagal: ruang tmpfs tidak cukup

Pemindaian pertama berhenti dengan galat fatal saat mengunduh database kerentanan. Script berhenti sebelum membuat `gate-status.txt` dan `SHA256SUMS`, sehingga tidak ada hasil gate yang dapat dipakai (perilaku fail-closed).

```console
ilhamwidi@3123510601:~/docker-lab/bab-8$ ./scripts/scan-image.sh
 Network bab-8_default  Creating
 Network bab-8_default  Created
 Volume "bab-8_trivy-cache"  Creating
 Volume "bab-8_trivy-cache"  Created
 trivy Pulling
… [106 baris progres dipangkas] …
 trivy Pulled
2026-12-08T13:25:48Z	INFO	[vulndb] Need to update DB
2026-12-08T13:25:48Z	INFO	[vulndb] Downloading vulnerability DB...
2026-12-08T13:25:48Z	INFO	[vulndb] Downloading artifact...	repo="mirror.gcr.io/aquasec/trivy-db:2"
… [1 baris progres dipangkas] …
2026-12-08T13:25:55Z	FATAL	Fatal error	run error: init error: DB error: failed to download vulnerability DB: OCI artifact error: failed to download vulnerability DB: failed to download artifact from mirror.gcr.io/aquasec/trivy-db:2: oci download error: copy error: write /tmp/trivy-3871676203/oci-download-306341791/db.tar.gz: no space left on device
```

```console
ilhamwidi@3123510601:~/docker-lab/bab-8$ cat reports/gate-status.txt
cat: reports/gate-status.txt: No such file or directory
ilhamwidi@3123510601:~/docker-lab/bab-8$ cat reports/trivy-version.txt
Version: 0.74.0
ilhamwidi@3123510601:~/docker-lab/bab-8$ cat reports/scanned-image-id.txt
sha256:1f06e0515a43eb480ef5300b4500af67965daa24940f3d6444bc58b6c82535a5
ilhamwidi@3123510601:~/docker-lab/bab-8$ sha256sum --check reports/SHA256SUMS
sha256sum: reports/SHA256SUMS: No such file or directory
```

Diagnosis. Pesan galat menyebut penulisan ke `/tmp/trivy-…/db.tar.gz` gagal dengan "no space left on device". Frame progres terakhir yang tercatat (dipangkas pada transkrip di atas) berhenti pada 64,01 MiB dari 144,17 MiB. Disk host tidak penuh (42 GB tersisa), sedangkan service `trivy` berjalan dengan `read_only: true` dan `/tmp` berupa tmpfs 64 MiB, yang lebih kecil daripada arsip database. Titik berhenti unduhan (64,01 MiB) hampir sama dengan batas tmpfs (64 MiB), dan setelah batas dinaikkan unduhan berhasil, sehingga tmpfs `/tmp` ditetapkan sebagai penyebab.

```console
ilhamwidi@3123510601:~/docker-lab/bab-8$ df -h / | tail -1
/dev/sda1        57G   12G   42G  22% /
ilhamwidi@3123510601:~/docker-lab/bab-8$ grep -n 'tmpfs' -A1 compose.yaml
10:    tmpfs:
11-      - /tmp:rw,noexec,nosuid,size=64m,mode=1777
--
50:    tmpfs:
51-      - /tmp:rw,noexec,nosuid,size=32m
--
72:    tmpfs:
73-      - /tmp:rw,noexec,nosuid,size=64m
ilhamwidi@3123510601:~/docker-lab/bab-8$ docker compose --profile tools config --format json | jq -c '.services.trivy | {read_only, tmpfs}'
{"read_only":true,"tmpfs":["/tmp:rw,noexec,nosuid,size=64m"]}
```

Perbaikan minimal: ukuran tmpfs `/tmp` hanya untuk service `trivy` dinaikkan dari 64m menjadi 512m (tmpfs memakai RAM hanya sebesar isi yang ditulis); service `app` dan `registry` tidak diubah. Ukuran minimum yang cukup tidak ditentukan.

```console
ilhamwidi@3123510601:~/docker-lab/bab-8$ sed -i '/^  trivy:/,/^secrets:/ s|size=64m$|size=512m|' compose.yaml
ilhamwidi@3123510601:~/docker-lab/bab-8$ diff -u /tmp/compose.sebelum.yaml compose.yaml
--- /tmp/compose.sebelum.yaml	2026-12-08 20:27:14.993464698 +0700
+++ compose.yaml	2026-12-08 20:27:15.009464682 +0700
@@ -70,7 +70,7 @@
       - tools
     read_only: true
     tmpfs:
-      - /tmp:rw,noexec,nosuid,size=64m
+      - /tmp:rw,noexec,nosuid,size=512m
     volumes:
       - .:/workspace:ro
       - trivy-cache:/root/.cache
ilhamwidi@3123510601:~/docker-lab/bab-8$ docker compose --profile tools config --quiet
```

### 5.3 Pemindaian ulang: gate BLOCKED

Setelah perbaikan, database terunduh dan pemindaian selesai. Trivy 0.74.0 mendeteksi Debian 13.8 dengan 87 paket OS. Gate berstatus BLOCKED. Seluruh keluaran Trivy ditulis ke terminal; blok "Notices" yang berulang (tersedia Trivy 0.77.0) dipangkas.

```console
ilhamwidi@3123510601:~/docker-lab/bab-8$ ./scripts/scan-image.sh
2026-12-08T13:27:20Z	INFO	[vulndb] Need to update DB
2026-12-08T13:27:20Z	INFO	[vulndb] Downloading vulnerability DB...
2026-12-08T13:27:20Z	INFO	[vulndb] Downloading artifact...	repo="mirror.gcr.io/aquasec/trivy-db:2"
… [1 baris progres dipangkas] …
2026-12-08T13:27:47Z	INFO	[vulndb] Artifact successfully downloaded	repo="mirror.gcr.io/aquasec/trivy-db:2"
… [10 baris dipangkas] …
2026-12-08T13:27:51Z	INFO	Detected OS	family="debian" version="13.8"
2026-12-08T13:27:51Z	INFO	[debian] Detecting vulnerabilities...	os_version="13" pkg_num=87
… [46 baris dipangkas] …
[BLOCKED] Temuan HIGH/CRITICAL yang dapat diperbaiki terdeteksi.
[INFO] Tinjau reports/trivy-gate.txt dan perbarui image.
```

```console
ilhamwidi@3123510601:~/docker-lab/bab-8$ cat reports/gate-status.txt
BLOCKED
```

Temuan dirinci dari `trivy-image.json`. Terdapat 58 temuan HIGH (tidak ada CRITICAL), 11 di antaranya sudah memiliki versi perbaikan.

```console
ilhamwidi@3123510601:~/docker-lab/bab-8$ jq -r '[.Results[]? | (.Vulnerabilities // [])[] | {sev: .Severity, fix: ((.FixedVersion // "") != "")}]
       | group_by(.sev) | .[] | "\(.[0].sev)\ttotal=\(length)\tberperbaikan=\(map(select(.fix)) | length)"' \
  reports/trivy-image.json
HIGH	total=58	berperbaikan=11
LOW	total=93	berperbaikan=21
MEDIUM	total=94	berperbaikan=30
UNKNOWN	total=12	berperbaikan=0
```

Sebelas temuan itu terdiri atas 7 temuan paket OS (OpenSSL: CVE-2026-107494 dan CVE-2026-124709 pada `libssl3t64`, `openssl`, dan `openssl-provider-legacy`; `libzstd1`: CVE-2026-124851) dan 4 temuan paket Python (CVE-2026-23949 pada `jaraco.context` 5.3.0 dan CVE-2026-24049 pada `wheel` 0.45.1, yang dibawa setuptools 79.0.1; dua CVE pada masing-masing dari dua salinan setuptools, yaitu Python sistem dan virtualenv, lihat bagian 5.5).

```console
ilhamwidi@3123510601:~/docker-lab/bab-8$ jq -r '.Results[]? | .Class as $c | (.Vulnerabilities // [])[]
       | select((.Severity == "HIGH" or .Severity == "CRITICAL") and (.FixedVersion // "") != "")
       | "\(.VulnerabilityID)\t\(.PkgName) \(.InstalledVersion) -> \(.FixedVersion)\t\($c)"' \
  reports/trivy-image.json | sort -u
CVE-2026-107494	libssl3t64 3.5.9-1~deb13u1 -> 3.5.10-1~deb13u1	os-pkgs
CVE-2026-107494	openssl 3.5.9-1~deb13u1 -> 3.5.10-1~deb13u1	os-pkgs
CVE-2026-107494	openssl-provider-legacy 3.5.9-1~deb13u1 -> 3.5.10-1~deb13u1	os-pkgs
CVE-2026-124709	libssl3t64 3.5.9-1~deb13u1 -> 3.5.10-1~deb13u1	os-pkgs
CVE-2026-124709	openssl 3.5.9-1~deb13u1 -> 3.5.10-1~deb13u1	os-pkgs
CVE-2026-124709	openssl-provider-legacy 3.5.9-1~deb13u1 -> 3.5.10-1~deb13u1	os-pkgs
CVE-2026-124851	libzstd1 1.5.7+dfsg-1 -> 1.5.7+dfsg-1+deb13u1	os-pkgs
CVE-2026-23949	jaraco.context 5.3.0 -> 6.1.0	lang-pkgs
CVE-2026-24049	wheel 0.45.1 -> 0.46.2	lang-pkgs
```

### 5.4 Triase: apakah cukup membangun ulang dengan base image terbaru?

Hipotesis pertama: base image sudah usang, sehingga `docker compose build --pull` cukup. Hipotesis ini diperiksa dan ditolak. Build pertama sudah memakai `--pull`, dan `docker pull python:3.11-slim` menghasilkan digest yang sama dengan base image yang dipakai build (`sha256:70328419…`, lihat bagian 3).

```console
ilhamwidi@3123510601:~/docker-lab/bab-8$ docker pull python:3.11-slim | tail -3
Digest: sha256:7032841967d07aa3353905945dc186901c89b6b319c61425f4439f677a4a8a34
Status: Downloaded newer image for python:3.11-slim
docker.io/library/python:3.11-slim
```

Isi base image tersebut memperlihatkan paket yang rentan: OpenSSL 3.5.9-1~deb13u1 dan libzstd1 1.5.7+dfsg-1, serta setuptools 79.0.1 yang memuat `jaraco.context` 5.3.0 dan `wheel` 0.45.1 di `_vendor`. Pemeriksaan pertama saya (di dalam `sh -c` dengan format `dpkg-query` bertanda kutip ganda) menghasilkan baris kosong karena `${Package}` diekspansi oleh shell di dalam container; pemeriksaan diulang dengan `--entrypoint dpkg-query` dan hasil di bawah berasal dari pengulangan itu (dijalankan setelah perbaikan, tetapi isi base image tidak berubah karena tidak ada `pull` baru).

```console
ilhamwidi@3123510601:~/docker-lab/bab-8$ docker run --rm --entrypoint dpkg-query python:3.11-slim -W -f='${Package} ${Version}\n' openssl libssl3t64 libzstd1
libssl3t64 3.5.9-1~deb13u1
libzstd1 1.5.7+dfsg-1
openssl 3.5.9-1~deb13u1
ilhamwidi@3123510601:~/docker-lab/bab-8$ docker run --rm --entrypoint sh python:3.11-slim -c 'python -m pip list 2>/dev/null | grep -i setuptools; ls /usr/local/lib/python3.11/site-packages/setuptools/_vendor | grep dist-info'
setuptools 79.0.1
autocommand-2.2.2.dist-info
backports.tarfile-1.2.0.dist-info
importlib_metadata-8.0.0.dist-info
inflect-7.3.1.dist-info
jaraco.collections-5.1.0.dist-info
jaraco.context-5.3.0.dist-info
jaraco.functools-4.0.1.dist-info
jaraco.text-3.12.1.dist-info
more_itertools-10.3.0.dist-info
packaging-24.2.dist-info
platformdirs-4.2.2.dist-info
tomli-2.0.1.dist-info
typeguard-4.3.0.dist-info
typing_extensions-4.12.2.dist-info
wheel-0.45.1.dist-info
zipp-3.19.2.dist-info
```

Kesimpulan triase: perbaikan harus diterapkan di atas base image, yaitu pembaruan paket OS dari repositori keamanan Debian dan pembaruan setuptools (yang membawa `jaraco.context` dan `wheel` versi baru) pada kedua lokasi Python.

### 5.5 Perbaikan Dockerfile

Perubahan pada stage `runtime` (satu langkah `RUN` baru): `apt-get update` dan `apt-get upgrade`, penghapusan daftar paket apt, lalu `pip install setuptools==84.2.1` untuk Python sistem dan virtualenv. Langkah ini berjalan sebagai root pada waktu build (sebelum `USER 10001:10001`), sehingga pip menampilkan peringatan standar "Running pip as the root user"; user runtime tidak berubah. Laporan gate yang diblokir disalin lebih dulu sebagai bukti.

```console
ilhamwidi@3123510601:~/docker-lab/bab-8$ cp reports/trivy-gate.txt reports/trivy-gate-blocked.txt
ilhamwidi@3123510601:~/docker-lab/bab-8$ diff -u /tmp/Dockerfile.sebelum app/Dockerfile
--- /tmp/Dockerfile.sebelum	2026-12-08 20:31:57.001934486 +0700
+++ app/Dockerfile	2026-12-08 20:31:57.029934568 +0700
@@ -33,6 +33,14 @@
 WORKDIR /app

 COPY --from=builder /opt/venv /opt/venv
+
+# Perbaikan hasil triage Trivy (Bab 8): terapkan pembaruan keamanan paket OS dan perbarui
+# setuptools (vendor jaraco.context dan wheel) pada interpreter sistem dan virtualenv.
+RUN apt-get update \
+    && DEBIAN_FRONTEND=noninteractive apt-get upgrade --yes \
+    && rm -rf /var/lib/apt/lists/* \
+    && /usr/local/bin/python -m pip install --disable-pip-version-check --no-cache-dir setuptools==84.2.1 \
+    && /opt/venv/bin/python -m pip install --disable-pip-version-check --no-cache-dir setuptools==84.2.1
 COPY --chown=10001:10001 app/app.py ./app.py

 USER 10001:10001
```

Build ulang meng-upgrade enam paket (`libssl3t64`, `libzstd1`, `login.defs`, `openssl`, `openssl-provider-legacy`, `passwd`) dan memasang setuptools 84.2.1 di kedua lokasi.

```console
ilhamwidi@3123510601:~/docker-lab/bab-8$ docker compose build --pull app
… [56 baris dipangkas] …
#15 [app runtime 5/6] RUN apt-get update     && DEBIAN_FRONTEND=noninteractive apt-get upgrade --yes     && rm -rf /var/lib/apt/lists/*     && /usr/local/bin/python -m pip install --disable-pip-version-check --no-cache-dir setuptools==84.2.1     && /opt/venv/bin/python -m pip install --disable-pip-version-check --no-cache-dir setuptools==84.2.1
… [12 baris dipangkas] …
#15 4.190 The following packages will be upgraded:
#15 4.192   libssl3t64 libzstd1 login.defs openssl openssl-provider-legacy passwd
#15 4.289 6 upgraded, 0 newly installed, 0 to remove and 0 not upgraded.
… [2 baris dipangkas] …
#15 4.289 Get:1 http://deb.debian.org/debian-security trixie-security/main amd64 login.defs all 1:4.17.4-2+deb13u1 [186 kB]
#15 4.374 Get:2 http://deb.debian.org/debian-security trixie-security/main amd64 passwd amd64 1:4.17.4-2+deb13u1 [1228 kB]
#15 4.485 Get:3 http://deb.debian.org/debian-security trixie-security/main amd64 openssl-provider-legacy amd64 3.5.10-1~deb13u1 [326 kB]
#15 4.512 Get:4 http://deb.debian.org/debian-security trixie-security/main amd64 libzstd1 amd64 1.5.7+dfsg-1+deb13u1 [304 kB]
#15 4.538 Get:5 http://deb.debian.org/debian-security trixie-security/main amd64 libssl3t64 amd64 3.5.10-1~deb13u1 [2472 kB]
#15 4.753 Get:6 http://deb.debian.org/debian-security trixie-security/main amd64 openssl amd64 3.5.10-1~deb13u1 [1524 kB]
… [27 baris dipangkas] …
#15 29.58 Installing collected packages: setuptools
#15 29.58   Attempting uninstall: setuptools
#15 29.58     Found existing installation: setuptools 79.0.1
#15 29.61     Uninstalling setuptools-79.0.1:
#15 29.91       Successfully uninstalled setuptools-79.0.1
#15 30.34 Successfully installed setuptools-84.2.1
… [2 baris dipangkas] …
#15 42.03 Installing collected packages: setuptools
#15 42.03   Attempting uninstall: setuptools
#15 42.03     Found existing installation: setuptools 79.0.1
#15 42.08     Uninstalling setuptools-79.0.1:
#15 42.57       Successfully uninstalled setuptools-79.0.1
#15 43.02 Successfully installed setuptools-84.2.1
#15 DONE 43.2s
… [7 baris dipangkas] …
#17 writing image sha256:20f8b35e8a6654f7ae30c32ff0031ffc02235398041479eaa7aaa3782b7fad42 done
#17 naming to docker.io/library/pens-web:1.0 done
… [1 baris dipangkas] …
```

Versi hasil perbaikan diverifikasi langsung pada image baru (ID `20f8b35e8a66…`): OpenSSL 3.5.10-1~deb13u1, libzstd1 1.5.7+dfsg-1+deb13u1, serta `setuptools-84.2.1`, `jaraco_context-6.1.0`, dan `wheel-0.46.3` pada kedua lokasi.

```console
ilhamwidi@3123510601:~/docker-lab/bab-8$ docker run --rm --entrypoint dpkg-query pens-web:1.0 -W -f='${Package} ${Version}\n' openssl libssl3t64 libzstd1
libssl3t64 3.5.10-1~deb13u1
libzstd1 1.5.7+dfsg-1+deb13u1
openssl 3.5.10-1~deb13u1
ilhamwidi@3123510601:~/docker-lab/bab-8$ docker run --rm --entrypoint sh pens-web:1.0 -c 'for d in /usr/local/lib/python3.11/site-packages /opt/venv/lib/python3.11/site-packages; do echo "== $d"; ls "$d" | grep -iE "^setuptools.*dist-info$"; ls "$d/setuptools/_vendor" 2>/dev/null | grep dist-info; done'
== /usr/local/lib/python3.11/site-packages
setuptools-84.2.1.dist-info
autocommand-2.2.2.dist-info
backports.tarfile-1.2.0.dist-info
importlib_metadata-8.7.1.dist-info
jaraco.text-4.0.0.dist-info
jaraco_context-6.1.0.dist-info
jaraco_functools-4.4.0.dist-info
more_itertools-10.8.0.dist-info
packaging-26.3.dist-info
platformdirs-4.4.0.dist-info
tomli-2.4.0.dist-info
wheel-0.46.3.dist-info
zipp-3.23.0.dist-info
== /opt/venv/lib/python3.11/site-packages
setuptools-84.2.1.dist-info
autocommand-2.2.2.dist-info
backports.tarfile-1.2.0.dist-info
importlib_metadata-8.7.1.dist-info
jaraco.text-4.0.0.dist-info
jaraco_context-6.1.0.dist-info
jaraco_functools-4.4.0.dist-info
more_itertools-10.8.0.dist-info
packaging-26.3.dist-info
platformdirs-4.4.0.dist-info
tomli-2.4.0.dist-info
wheel-0.46.3.dist-info
zipp-3.23.0.dist-info
ilhamwidi@3123510601:~/docker-lab/bab-8$ docker image inspect pens-web:1.0 --format "{{.Id}}"
sha256:20f8b35e8a6654f7ae30c32ff0031ffc02235398041479eaa7aaa3782b7fad42
```

Container `app` dibuat ulang dari image baru dan sehat. Ukuran image bertambah dari 156 MB menjadi 182 MB; penyebab rincinya tidak dianalisis.

```console
ilhamwidi@3123510601:~/docker-lab/bab-8$ docker compose up -d app
 Container bab-8-app-1  Recreate
 Container bab-8-app-1  Recreated
 Container bab-8-app-1  Starting
 Container bab-8-app-1  Started
ilhamwidi@3123510601:~/docker-lab/bab-8$ docker compose ps
NAME               IMAGE            COMMAND                  SERVICE    CREATED          STATUS                    PORTS
bab-8-app-1        pens-web:1.0     "gunicorn --bind=0.0…"   app        13 seconds ago   Up 11 seconds (healthy)   127.0.0.1:8088->8080/tcp
bab-8-registry-1   registry:3.1.1   "/entrypoint.sh /etc…"   registry   8 minutes ago    Up 8 minutes              127.0.0.1:5000->5000/tcp
ilhamwidi@3123510601:~/docker-lab/bab-8$ docker image ls pens-web
REPOSITORY   TAG       IMAGE ID       CREATED          SIZE
pens-web     1.0       20f8b35e8a66   13 seconds ago   182MB
```

Hardening diuji ulang pada image baru (regresi): 13 kontrol PASS.

```console
ilhamwidi@3123510601:~/docker-lab/bab-8$ ./scripts/verify-hardening.sh
[PASS] Proses aplikasi berjalan sebagai UID 10001.
[PASS] Penulisan ke filesystem root ditolak karena rootfs read-only.
[PASS] tmpfs /tmp dapat digunakan aplikasi.
[PASS] Seluruh Linux capability efektif telah dihapus.
[PASS] NoNewPrivs aktif.
[PASS] Profil seccomp aktif (mode filter).
[PASS] Secret dapat dibaca UID aplikasi.
[PASS] Secret tidak diekspos sebagai APP_SECRET.
[PASS] Docker socket tidak tersedia di container aplikasi.
[PASS] Limit memory, swap, CPU, PID, dan read-only rootfs aktif.
[PASS] Health endpoint aplikasi merespons sukses.
[PASS] Registry menolak akses anonim dengan HTTP 401.
[PASS] Klien tanpa CA lab menolak sertifikat registry.
[PASS] Total kontrol terverifikasi: 13
ilhamwidi@3123510601:~/docker-lab/bab-8$ docker compose ps
NAME               IMAGE            COMMAND                  SERVICE    CREATED              STATUS                        PORTS
bab-8-app-1        pens-web:1.0     "gunicorn --bind=0.0…"   app        About a minute ago   Up About a minute (healthy)   127.0.0.1:8088->8080/tcp
bab-8-registry-1   registry:3.1.1   "/entrypoint.sh /etc…"   registry   9 minutes ago        Up 9 minutes                  127.0.0.1:5000->5000/tcp
```

![Keadaan akhir: compose ps (app healthy, registry up, port hanya di 127.0.0.1), respons uid dan gid 10001 dengan secret_ready true, dan image pens-web:1.0 ID 20f8b35e8a66 berukuran 182 MB](img/01-compose-ps-runtime.png)

![verify-hardening.sh pada image hasil perbaikan: 13 kontrol PASS](img/02-verify-hardening.png)

### 5.6 Pemindaian ulang: gate PASS

Pemindaian ulang memakai database kerentanan yang sama dengan pemindaian BLOCKED (diunduh 13:27:47 UTC dan tidak diunduh ulang), sehingga perubahan hasil berasal dari perubahan image dan bukan dari pembaruan database. Gate lulus, `SHA256SUMS` dibuat, dan tujuh artefak lolos verifikasi checksum.

```console
ilhamwidi@3123510601:~/docker-lab/bab-8$ ./scripts/scan-image.sh
… [8 baris dipangkas] …
2026-12-08T13:33:21Z	INFO	Detected OS	family="debian" version="13.8"
2026-12-08T13:33:21Z	INFO	[debian] Detecting vulnerabilities...	os_version="13" pkg_num=87
… [45 baris dipangkas] …
[PASS] Security gate lulus.
[PASS] Laporan, SBOM, dan checksum berhasil dibuat.
```

```console
ilhamwidi@3123510601:~/docker-lab/bab-8$ cat reports/gate-status.txt
PASS
ilhamwidi@3123510601:~/docker-lab/bab-8$ cat reports/trivy-version.txt
Version: 0.74.0
Vulnerability DB:
  Version: 2
  UpdatedAt: 2026-12-07 13:03:22.937858219 +0000 UTC
  NextUpdate: 2026-12-08 13:03:22.937857818 +0000 UTC
  DownloadedAt: 2026-12-08 13:27:47.9396882 +0000 UTC
Check Bundle:
  Digest: sha256:b591e9190cff4aa4e385b1a25bccfd9ecf178d3c77fd194e1410b7ce7e1df058
  DownloadedAt: 2026-12-08 13:27:48.613655833 +0000 UTC
ilhamwidi@3123510601:~/docker-lab/bab-8$ cat reports/scanned-image-id.txt
sha256:20f8b35e8a6654f7ae30c32ff0031ffc02235398041479eaa7aaa3782b7fad42
ilhamwidi@3123510601:~/docker-lab/bab-8$ sha256sum --check reports/SHA256SUMS
reports/scanned-image-id.txt: OK
reports/trivy-version.txt: OK
reports/trivy-image.json: OK
reports/pens-web-1.0.cdx.json: OK
reports/trivy-config.txt: OK
reports/trivy-secret.txt: OK
reports/trivy-gate.txt: OK
```

Pemindaian konfigurasi Dockerfile tidak menemukan misconfiguration (0). Ringkasan `trivy-secret.txt` tidak memuat temuan, tetapi kolom Secrets bernilai `-` (menurut legendanya "not scanned") untuk satu-satunya target yang tercantum, `requirements.txt`, dan bukan `0`; jadi berkas ini tidak dapat dibaca sebagai penegasan "bersih" untuk `app.py`. Pemindaian secret pada image sendiri (bagian 5.7) memberikan hasil nol temuan secara eksplisit.

```console
ilhamwidi@3123510601:~/docker-lab/bab-8$ cat reports/trivy-config.txt reports/trivy-secret.txt

Report Summary

┌────────────┬────────────┬───────────────────┐
│   Target   │    Type    │ Misconfigurations │
├────────────┼────────────┼───────────────────┤
│ Dockerfile │ dockerfile │         0         │
└────────────┴────────────┴───────────────────┘
Legend:
- '-': Not scanned
- '0': Clean (no security findings detected)


Report Summary

┌──────────────────┬──────┬─────────┐
│      Target      │ Type │ Secrets │
├──────────────────┼──────┼─────────┤
│ requirements.txt │ pip  │    -    │
└──────────────────┴──────┴─────────┘
Legend:
- '-': Not scanned
- '0': Clean (no security findings detected)
```

### 5.7 Hasil akhir, SBOM, dan artefak

Setelah perbaikan, temuan HIGH turun dari 58 menjadi 47 dan tidak ada lagi yang berperbaikan (kolom `berperbaikan=0`), yang sesuai dengan gate PASS. Masih ada 10 temuan MEDIUM dan 2 temuan LOW yang berperbaikan; keduanya di bawah ambang gate (HIGH dan CRITICAL) dan tidak memblokir. Dua belas temuan berstatus UNKNOWN (tanpa severity).

```console
ilhamwidi@3123510601:~/docker-lab/bab-8$ jq -r '[.Results[]? | (.Vulnerabilities // [])[] | {sev: .Severity, fix: ((.FixedVersion // "") != "")}]
       | group_by(.sev) | .[] | "\(.[0].sev)\ttotal=\(length)\tberperbaikan=\(map(select(.fix)) | length)"' \
  reports/trivy-image.json
HIGH	total=47	berperbaikan=0
LOW	total=74	berperbaikan=2
MEDIUM	total=74	berperbaikan=10
UNKNOWN	total=12	berperbaikan=0
```

Daftar paket pemilik temuan HIGH yang tersisa (dibatasi 12 baris teratas oleh `head`, sehingga 41 dari 47 temuan tampil; enam sisanya tidak ditampilkan). Dari 41 temuan yang tampil, seluruhnya berstatus `affected` (belum ada perbaikan di database) kecuali satu pada `perl-base` yang berstatus `fix_deferred` (status Trivy untuk perbaikan yang ditunda vendor). Temuan tanpa versi perbaikan tidak diblokir gate karena `--ignore-unfixed`.

```console
ilhamwidi@3123510601:~/docker-lab/bab-8$ jq -r '.Results[]? | (.Vulnerabilities // [])[]
       | select(.Severity == "HIGH") | "\(.PkgName)\t\(.Status)"' \
  reports/trivy-image.json | sort | uniq -c | sort -rn | head -12
      4 util-linux	affected
      4 mount	affected
      4 login	affected
      4 libuuid1	affected
      4 libsmartcols1	affected
      4 libmount1	affected
      4 liblastlog2-2	affected
      4 libblkid1	affected
      4 bsdutils	affected
      3 libsqlite3-0	affected
      1 perl-base	fix_deferred
      1 ncurses-bin	affected
```

Hasil pemindaian JSON memuat tiga target (paket OS, paket Python, dan konfigurasi image) dengan 0 temuan secret dan 0 misconfiguration pada image.

```console
ilhamwidi@3123510601:~/docker-lab/bab-8$ jq -r '.Results[]? | "\(.Class)\t\(.Type)\t\(.Target)"' reports/trivy-image.json
os-pkgs	debian	/workspace/reports/pens-web-1.0.tar (debian 13.8)
lang-pkgs	python-pkg	Python
config	dockerfile	/workspace/reports/pens-web-1.0.tar
ilhamwidi@3123510601:~/docker-lab/bab-8$ jq -r '"secrets=\([.Results[]? | (.Secrets // [])[]] | length) misconfigurations=\([.Results[]? | (.Misconfigurations // [])[]] | length)"' reports/trivy-image.json
secrets=0 misconfigurations=0
```

SBOM berformat CycloneDX versi 1.7 dengan 126 komponen. Seluruh artefak berada di `reports/`; arsip image (`pens-web-1.0.tar`, 189 MB, mode `600`) dan semua isi `reports/` tidak disertakan di repositori.

```console
ilhamwidi@3123510601:~/docker-lab/bab-8$ jq -r '[.bomFormat, .specVersion] | join(" ")' reports/pens-web-1.0.cdx.json
CycloneDX 1.7
ilhamwidi@3123510601:~/docker-lab/bab-8$ jq '.components | length' reports/pens-web-1.0.cdx.json
126
ilhamwidi@3123510601:~/docker-lab/bab-8$ ls -l reports/
total 186384
-rw-rw-r-- 1 ilhamwidi ilhamwidi      1807 Dec  8 20:24 app-hostconfig.json
-rw-rw-r-- 1 ilhamwidi ilhamwidi      1100 Dec  8 20:24 app-image-config.json
-rw-rw-r-- 1 ilhamwidi ilhamwidi     65301 Dec  8 20:34 docker-history.txt
-rw-rw-r-- 1 ilhamwidi ilhamwidi         5 Dec  8 20:33 gate-status.txt
-rw-rw-r-- 1 ilhamwidi ilhamwidi    220020 Dec  8 20:33 pens-web-1.0.cdx.json
-rw------- 1 ilhamwidi ilhamwidi 189374976 Dec  8 20:33 pens-web-1.0.tar
-rw-rw-r-- 1 ilhamwidi ilhamwidi        30 Dec  8 20:34 registry-catalog.json
-rw-rw-r-- 1 ilhamwidi ilhamwidi       100 Dec  8 20:34 registry-digests.json
-rw-rw-r-- 1 ilhamwidi ilhamwidi        35 Dec  8 20:34 registry-tags.json
-rw-rw-r-- 1 ilhamwidi ilhamwidi        72 Dec  8 20:33 scanned-image-id.txt
-rw-rw-r-- 1 ilhamwidi ilhamwidi       645 Dec  8 20:33 SHA256SUMS
-rw-rw-r-- 1 ilhamwidi ilhamwidi       628 Dec  8 20:33 trivy-config.txt
-rw-rw-r-- 1 ilhamwidi ilhamwidi     41106 Dec  8 20:31 trivy-gate-blocked.txt
-rw-rw-r-- 1 ilhamwidi ilhamwidi     22212 Dec  8 20:33 trivy-gate.txt
-rw-rw-r-- 1 ilhamwidi ilhamwidi   1073167 Dec  8 20:33 trivy-image.json
-rw-rw-r-- 1 ilhamwidi ilhamwidi       518 Dec  8 20:33 trivy-secret.txt
-rw-rw-r-- 1 ilhamwidi ilhamwidi       360 Dec  8 20:33 trivy-version.txt
```

![Gate: laporan BLOCKED awal (7 temuan HIGH OS dan 4 HIGH Python), status akhir PASS, tujuh berkas checksum OK, dan tabel severity setelah perbaikan](img/04-trivy-gate.png)

## 6. Registry Private: TLS, Autentikasi, Push/Pull, dan Gate

### 6.1 Alur push dan verifikasi

Akses anonim ke `/v2/` (dengan CA lab) mendapat HTTP 401, yang membuktikan autentikasi aktif sekaligus handshake TLS berhasil dengan CA lab.

```console
ilhamwidi@3123510601:~/docker-lab/bab-8$ curl --silent \
  --output /dev/null \
  --write-out 'HTTP %{http_code}\n' \
  --cacert registry/certs/domain.crt \
  https://localhost:5000/v2/
HTTP 401
```

`push-registry.sh` hanya berjalan bila `gate-status.txt` bernilai `PASS` dan ID image saat ini sama dengan `scanned-image-id.txt`. Script kemudian login (password lewat stdin), memberi tag, melakukan push, menghapus tag lokal agar pull benar-benar mengambil dari registry, melakukan pull, memastikan ID image hasil pull sama dengan ID image yang dipindai, dan membaca katalog, tag, serta digest lewat `curl` ber-TLS dengan kredensial (password dikirim lewat stdin, tidak tampil pada daftar proses). Docker memperingatkan bahwa password disimpan tidak terenkripsi di `config.json` selama login; script memakai `trap` untuk `docker logout` saat keluar. Keluaran di bawah memuat digest manifest `sha256:2c41132f…` (identitas di registry), yang berbeda dari ID image `20f8b35e8a66…` (identitas konfigurasi image di Docker lokal).

```console
ilhamwidi@3123510601:~/docker-lab/bab-8$ ./scripts/push-registry.sh
WARNING! Your password will be stored unencrypted in /home/ilhamwidi/.docker/config.json.
Configure a credential helper to remove this warning. See
https://docs.docker.com/engine/reference/commandline/login/#credentials-store

Login Succeeded
The push refers to repository [localhost:5000/pens-web]
… [19 baris dipangkas] …
1.0: digest: sha256:2c41132fdc8bf171220d160f8296df429573a1d80260838a234402509639e7af size: 2202
1.0: Pulling from pens-web
Digest: sha256:2c41132fdc8bf171220d160f8296df429573a1d80260838a234402509639e7af
Status: Downloaded newer image for localhost:5000/pens-web:1.0
localhost:5000/pens-web:1.0
{"repositories":["pens-web"]}
{"name":"pens-web","tags":["1.0"]}
["localhost:5000/pens-web@sha256:2c41132fdc8bf171220d160f8296df429573a1d80260838a234402509639e7af"]
[PASS] Push, pull, identitas image, katalog, tag, dan digest telah diverifikasi.
```

```console
ilhamwidi@3123510601:~/docker-lab/bab-8$ docker image ls --digests "localhost:5000/pens-web"
REPOSITORY                TAG       DIGEST                                                                    IMAGE ID       CREATED              SIZE
localhost:5000/pens-web   1.0       sha256:2c41132fdc8bf171220d160f8296df429573a1d80260838a234402509639e7af   20f8b35e8a66   About a minute ago   182MB
```

![Registry: /v2/ anonim dengan CA lab mendapat HTTP 401, tanpa CA lab curl exit 60, katalog, tag, dan digest, serta docker image ls --digests](img/05-registry.png)

### 6.2 Gate pada sisi klien: uji penolakan

Uji tambahan yang tidak ada di cheatsheet. `gate-status.txt` dan `scanned-image-id.txt` diubah sementara, `push-registry.sh` dijalankan, lalu berkas dikembalikan dan checksum diperiksa ulang. Push ditolak pada kedua kasus (gate BLOCKED, dan ID image berbeda dari hasil scan) dengan exit 1, sebelum login ke registry. Setelah script berjalan, bagian `auths` pada `~/.docker/config.json` kosong, sehingga tidak ada kredensial tersisa.

```console
ilhamwidi@3123510601:~/docker-lab/bab-8$ cp reports/gate-status.txt /tmp/gate-status.asli && echo BLOCKED > reports/gate-status.txt
ilhamwidi@3123510601:~/docker-lab/bab-8$ ./scripts/push-registry.sh; echo "exit=$?"
[BLOCKED] Image belum lulus security gate.
exit=1
ilhamwidi@3123510601:~/docker-lab/bab-8$ cp /tmp/gate-status.asli reports/gate-status.txt && cat reports/gate-status.txt
PASS
ilhamwidi@3123510601:~/docker-lab/bab-8$ cp reports/scanned-image-id.txt /tmp/scanned-id.asli && printf "sha256:%064d\n" 0 > reports/scanned-image-id.txt
ilhamwidi@3123510601:~/docker-lab/bab-8$ ./scripts/push-registry.sh; echo "exit=$?"
[BLOCKED] Image berubah sejak dipindai. Jalankan ulang scan-image.sh.
exit=1
ilhamwidi@3123510601:~/docker-lab/bab-8$ cp /tmp/scanned-id.asli reports/scanned-image-id.txt && sha256sum --check reports/SHA256SUMS
reports/scanned-image-id.txt: OK
reports/trivy-version.txt: OK
reports/trivy-image.json: OK
reports/pens-web-1.0.cdx.json: OK
reports/trivy-config.txt: OK
reports/trivy-secret.txt: OK
reports/trivy-gate.txt: OK
ilhamwidi@3123510601:~/docker-lab/bab-8$ jq -c '(.auths // {}) | keys' ~/.docker/config.json
[]
```

### 6.3 Gate dapat dilewati: push langsung ke registry

Uji ini membuktikan batas kontrol. Registry dijalankan kembali, kredensial dari `.env` dimuat (perintah pemuat tidak ditampilkan dan nilai tidak dicetak), dan image pra-perbaikan yang diblokir gate (`1f06e0515a43…`, ID yang sama dengan `scanned-image-id.txt` pada pemindaian BLOCKED) di-push langsung dengan `docker push`, tanpa `push-registry.sh`. Registry menerimanya dan mencantumkan tag `diblokir-gate`. Setelah itu logout dilakukan, tag uji dihapus, dan registry beserta volumenya dibersihkan. Penghapusan tag juga menghapus image pra-perbaikan itu dari VM (`Deleted`), sehingga uji ini tidak dapat diulang tanpa membangun ulang image tersebut; laporan gate yang diblokir tetap tersimpan sebagai `reports/trivy-gate-blocked.txt`.

```console
ilhamwidi@3123510601:~/docker-lab/bab-8$ docker compose up -d registry
 Network bab-8_registry-net  Creating
 Network bab-8_registry-net  Created
 Network bab-8_app-net  Creating
 Network bab-8_app-net  Created
 Volume "bab-8_registry-data"  Creating
 Volume "bab-8_registry-data"  Created
 Container bab-8-registry-1  Creating
 Container bab-8-registry-1  Created
 Container bab-8-registry-1  Starting
 Container bab-8-registry-1  Started
ilhamwidi@3123510601:~/docker-lab/bab-8$ docker image inspect 1f06e0515a43 --format "{{.Id}}"
sha256:1f06e0515a43eb480ef5300b4500af67965daa24940f3d6444bc58b6c82535a5
ilhamwidi@3123510601:~/docker-lab/bab-8$ printf "%s\n" "$REGISTRY_PASSWORD" | docker login "$REGISTRY_HOST" --username "$REGISTRY_USER" --password-stdin
WARNING! Your password will be stored unencrypted in /home/ilhamwidi/.docker/config.json.
Configure a credential helper to remove this warning. See
https://docs.docker.com/engine/reference/commandline/login/#credentials-store

Login Succeeded
ilhamwidi@3123510601:~/docker-lab/bab-8$ docker tag 1f06e0515a43 "$REGISTRY_HOST/pens-web:diblokir-gate"
ilhamwidi@3123510601:~/docker-lab/bab-8$ docker push "$REGISTRY_HOST/pens-web:diblokir-gate"
The push refers to repository [localhost:5000/pens-web]
bf703f4d0800: Preparing
4c03a5f99581: Preparing
3491599bbb7f: Preparing
5230dcb711d0: Preparing
7d3798b9daa6: Preparing
091c10166245: Preparing
87580868fddd: Preparing
54ae9782e24f: Preparing
… [3 baris progres dipangkas] …
bf703f4d0800: Pushed
7d3798b9daa6: Pushed
3491599bbb7f: Pushed
5230dcb711d0: Pushed
87580868fddd: Pushed
4c03a5f99581: Pushed
091c10166245: Pushed
54ae9782e24f: Pushed
diblokir-gate: digest: sha256:87ac4eacb66505bbd6583586273bf0b22431276a46b5e4f72e2637462eea9a9e size: 1991
ilhamwidi@3123510601:~/docker-lab/bab-8$ printf 'user = "%s:%s"\n' "$REGISTRY_USER" "$REGISTRY_PASSWORD" | curl --config - --fail --silent --show-error --cacert registry/certs/domain.crt "https://$REGISTRY_HOST/v2/pens-web/tags/list"
{"name":"pens-web","tags":["diblokir-gate"]}
ilhamwidi@3123510601:~/docker-lab/bab-8$ docker logout "$REGISTRY_HOST"
Removing login credentials for localhost:5000
ilhamwidi@3123510601:~/docker-lab/bab-8$ jq -c '(.auths // {}) | keys' ~/.docker/config.json
[]
ilhamwidi@3123510601:~/docker-lab/bab-8$ docker image rm "$REGISTRY_HOST/pens-web:diblokir-gate"
Untagged: localhost:5000/pens-web:diblokir-gate
Untagged: localhost:5000/pens-web@sha256:87ac4eacb66505bbd6583586273bf0b22431276a46b5e4f72e2637462eea9a9e
Deleted: sha256:1f06e0515a43eb480ef5300b4500af67965daa24940f3d6444bc58b6c82535a5
ilhamwidi@3123510601:~/docker-lab/bab-8$ docker compose down --volumes --remove-orphans
 Container bab-8-registry-1  Stopping
 Container bab-8-registry-1  Stopped
 Container bab-8-registry-1  Removing
 Container bab-8-registry-1  Removed
 Volume bab-8_registry-data  Removing
 Network bab-8_registry-net  Removing
 Network bab-8_app-net  Removing
 Volume bab-8_registry-data  Removed
 Network bab-8_registry-net  Removed
 Network bab-8_app-net  Removed
```

Jadi registry:3.1.1 hanya menerapkan TLS dan autentikasi; ia tidak mengevaluasi isi image. Gate efektif hanya bagi pemakai yang menjalankan `push-registry.sh`; siapa pun yang memegang kredensial push dapat melewatinya, dan `gate-status.txt` adalah berkas teks biasa yang dapat diedit (berkas ini juga tidak termasuk dalam `SHA256SUMS`).

## 7. Pembuktian Secret Tidak Tertanam di Image

Dua pemeriksaan membandingkan nilai secret aktif (dibaca dari `secrets/app_secret.txt` tanpa ditampilkan) dengan `docker history --no-trunc` dan dengan isi `/app`, `/opt`, `/etc`, dan `/usr/local` di dalam image (container tanpa jaringan, `grep -F`). Hasilnya PASS pada keduanya, ditambah konteks build 903 B (bagian 3) dan pemindaian secret Trivy pada image dengan 0 temuan (bagian 5.7).

```console
ilhamwidi@3123510601:~/docker-lab/bab-8$ docker history --no-trunc pens-web:1.0 > reports/docker-history.txt
ilhamwidi@3123510601:~/docker-lab/bab-8$ if grep -qF -f secrets/app_secret.txt reports/docker-history.txt; then
  echo "[FAIL] Nilai secret ditemukan pada history image."
else
  echo "[PASS] Nilai secret tidak ditemukan pada history image."
fi
[PASS] Nilai secret tidak ditemukan pada history image.
ilhamwidi@3123510601:~/docker-lab/bab-8$ docker run --rm -i \
  --network none \
  --entrypoint sh \
  pens-web:1.0 \
  -c 'read -r s
      if grep -rqsF -- "$s" /app /opt /etc /usr/local; then
        echo "[FAIL] Nilai secret ditemukan pada filesystem image."; exit 1
      fi
      echo "[PASS] Nilai secret tidak ditemukan pada filesystem image."' \
  < secrets/app_secret.txt
[PASS] Nilai secret tidak ditemukan pada filesystem image.
```

![Nilai secret tidak ditemukan pada history image maupun filesystem image](img/06-secret-bukti.png)

Batas bukti: pemeriksaan filesystem berjalan sebagai UID 10001 sehingga tidak membaca berkas yang hanya dapat dibaca root, hanya mencakup empat direktori, dan tidak membuktikan bahwa seluruh riwayat build (termasuk cache stage `builder`) bebas secret. Pemindai secret dan audit konteks build tetap diperlukan sebagai pelengkap.

## 8. Tabel Verifikasi PASS/FAIL

Tabel mengikuti 16 kontrol pada cheatsheet Bab 8. Hasil berasal dari run akhir (image `20f8b35e8a66…`) kecuali disebutkan.

| No. | Kontrol | Hasil | Bukti |
|---:|---|---|---|
| 1 | User non-root | PASS | UID 10001 pada `verify-hardening.sh`; respons aplikasi `uid` dan `gid` 10001 (bagian 3 dan 4) |
| 2 | Read-only rootfs | PASS | `touch /app/app.py` (milik UID 10001) ditolak "Read-only file system"; `ReadonlyRootfs` true (bagian 4) |
| 3 | Writable path terkontrol | PASS | Penulisan dan penghapusan berkas di `/tmp` (tmpfs) berhasil (bagian 4) |
| 4 | Capability | PASS | `CapEff` 0000000000000000 (bagian 4) |
| 5 | Privilege escalation | PASS | `NoNewPrivs` 1 (bagian 4) |
| 6 | Seccomp | PASS | `Seccomp` 2 (mode filter); profil bawaan Docker, isi profil tidak diperiksa (bagian 4) |
| 7 | Secret injection | PASS | `test -r` berhasil, `secret_ready` true, tidak ada `APP_SECRET` pada environment (bagian 3 dan 4) |
| 8 | Docker socket | PASS | `/var/run/docker.sock` tidak ada di container; Trivy memindai arsip tanpa mount socket (bagian 4 dan 5.1) |
| 9 | Resource limit | PASS | Memory, CPU, PID terbatas dan swap sama dengan memory (bagian 4) |
| 10 | Healthcheck | PASS | `docker compose ps` berstatus healthy; `/health` sukses (bagian 3, 4, dan 5.5) |
| 11 | Scan lengkap | PASS (catatan) | Laporan JSON, konfigurasi (0), SBOM, versi Trivy; tujuh berkas lolos `sha256sum --check` (bagian 5.6 dan 5.7). Ringkasan secret fs bernilai `-`, bukan `0` (bagian 5.6) |
| 12 | Security gate | PASS | `gate-status.txt` PASS dan ID image sama saat push; push ditolak saat BLOCKED atau ID berbeda (bagian 5.6 dan 6.2). Efektif hanya pada sisi klien (bagian 6.3) |
| 13 | TLS registry | PASS | Dengan CA lab handshake berhasil (HTTP 401); tanpa CA lab `curl` exit 60 (bagian 4 dan 6.1) |
| 14 | Authentication | PASS | Permintaan `/v2/` anonim: HTTP 401 (bagian 4 dan 6.1) |
| 15 | Distribusi | PASS | Push, pull, ID hasil pull sama dengan ID image yang dipindai, katalog, tag, dan digest (bagian 6.1) |
| 16 | Secret tidak tertanam | PASS (terbatas) | Nilai tidak ditemukan pada history dan filesystem image; cakupan terbatas (bagian 7) |

Daftar periksa pada modul (`bab-08.md`):

- [x] Image aplikasi berjalan sebagai user non-root (bagian 3 dan 4).
- [x] Trivy dijalankan dan hasilnya dianalisis, bukan hanya dilampirkan (bagian 5.3 sampai 5.7).
- [x] Container memiliki batas CPU/memory dan filesystem read-only (bagian 4).
- [x] Registry private menerima push dan melayani pull (bagian 6.1).
- [x] Bahaya mount Docker socket dijelaskan (jawaban 5, bagian 11).

## 9. Cleanup

Cleanup dijalankan setelah pengujian utama. Pemeriksaan tambahan pada bagian 5.7 (hasil JSON), 6.2, dan 6.3 dijalankan setelah cleanup ini karena berkas lab dan image masih tersedia; uji 6.3 menghidupkan registry sementara dan membersihkannya lagi pada akhir transkripnya. Container, jaringan, dan volume (data registry dan cache Trivy) dihapus. Image Docker (aplikasi, `registry:3.1.1`, `aquasec/trivy:0.74.0`) tidak dihapus karena cheatsheet hanya menghapus layanan dan volume. Berkas `.env`, `secrets/`, aset registry (kunci privat dan `htpasswd`), dan arsip image tidak disertakan dalam repositori.

```console
ilhamwidi@3123510601:~/docker-lab/bab-8$ docker compose --profile tools down --volumes --remove-orphans
 Container bab-8-registry-1  Stopping
 Container bab-8-app-1  Stopping
 Container bab-8-registry-1  Stopped
 Container bab-8-registry-1  Removing
 Container bab-8-registry-1  Removed
 Container bab-8-app-1  Stopped
 Container bab-8-app-1  Removing
 Container bab-8-app-1  Removed
 Volume bab-8_registry-data  Removing
 Network bab-8_app-net  Removing
 Network bab-8_default  Removing
 Network bab-8_registry-net  Removing
 Volume bab-8_trivy-cache  Removing
 Volume bab-8_registry-data  Removed
 Volume bab-8_trivy-cache  Removed
 Network bab-8_app-net  Removed
 Network bab-8_default  Removed
 Network bab-8_registry-net  Removed
ilhamwidi@3123510601:~/docker-lab/bab-8$ docker compose --profile tools ps -a
NAME      IMAGE     COMMAND   SERVICE   CREATED   STATUS    PORTS
ilhamwidi@3123510601:~/docker-lab/bab-8$ docker volume ls --format '{{.Name}}' | grep -c '^bab-8_' || true
0
ilhamwidi@3123510601:~/docker-lab/bab-8$ free -m | head -2
               total        used        free      shared  buff/cache   available
Mem:            4468        1386        1728           9        1604        3081
```

## 10. Perubahan terhadap Cheatsheet dan Hal yang Perlu Diverifikasi

### 10.1 Perubahan berkas

Perbandingan seluruh direktori lab dengan salinan asli cheatsheet menunjukkan hanya dua berkas yang berbeda; sisanya adalah berkas hasil proses (`.env`, `registry/`, `reports/`, `secrets/app_secret.txt`); `__pycache__` dikecualikan.

```console
ilhamwidi@3123510601:~/docker-lab/bab-8$ diff -rq /mnt/lab-b89/bab-8 . --exclude=__pycache__
Files /mnt/lab-b89/bab-8/app/Dockerfile and ./app/Dockerfile differ
Files /mnt/lab-b89/bab-8/compose.yaml and ./compose.yaml differ
Only in .: .env
Only in .: registry
Only in .: reports
Only in ./secrets: app_secret.txt
```

| Kode | Berkas | Perubahan | Alasan dan bukti |
|---|---|---|---|
| D1 | `compose.yaml` | tmpfs `/tmp` service `trivy`: `size=64m` menjadi `size=512m` | Unduhan database Trivy (144,17 MiB) gagal "no space left on device" pada tmpfs 64 MiB (bagian 5.2) |
| D2 | `app/Dockerfile` | Stage runtime: `apt-get update` dan `apt-get upgrade`, lalu `pip install setuptools==84.2.1` untuk Python sistem dan virtualenv | Gate BLOCKED karena 11 temuan HIGH berperbaikan; base image terbaru tidak memperbaikinya (bagian 5.3 sampai 5.5) |

Tambahan di luar cheatsheet: dua uji gate pada sisi klien (bagian 6.2), uji push langsung (bagian 6.3), dan pemeriksaan hasil pemindaian JSON (bagian 5.7). Selain itu, tag `pens-web:1.0` yang sama dengan Bab 2 membuat image Bab 2 menjadi tidak bertag (bagian 3).

### 10.2 Hal yang perlu diverifikasi

- **This needs verification.** ID CVE, severity, dan versi perbaikan berasal dari database Trivy (diperbarui 7 Desember 2026 13:03 UTC, diunduh 8 Desember 2026 13:27 UTC). Hasil pemindaian dapat berubah ketika database diperbarui, bahkan untuk image yang sama.
- **This needs verification.** Log Trivy mencatat tersedianya versi 0.77.0 (dipakai 0.74.0); belum diuji apakah versi baru mengubah hasil.
- **This needs verification.** Penyebab galat tmpfs ditetapkan dari jalur penulisan, ukuran tmpfs, titik berhenti unduhan, dan keberhasilan setelah perbaikan; ukuran minimum yang cukup tidak ditentukan.
- **This needs verification.** Seluruh hasil hardening berasal dari Docker Engine 26.1.5 pada Linux (VM Debian). Perilaku batas memory pada Docker Desktop atau WSL 2, dan lokasi trust store Docker pada platform lain, tidak diuji.
- **This needs verification.** Klaim cheatsheet bahwa Docker daemon tidak memvalidasi sertifikat untuk `localhost` hanya didukung oleh `InsecureRegistryCIDRs` pada `docker info`; push dengan sertifikat yang sengaja salah tidak diuji.
- **This needs verification.** Reachability temuan HIGH yang tersisa (apakah paket seperti `util-linux` atau `libsqlite3-0` dapat dijangkau dari aplikasi) tidak dianalisis; "tidak berperbaikan" bukan berarti "tidak dapat dieksploitasi".
- Uji penolakan gate (bagian 6.2) menguji logika script, bukan penegakan di registry; penegakan di sisi server memerlukan fitur registry atau admission control yang tidak dipasang pada lab ini.

## 11. Jawaban Evaluasi dan Latihan Mandiri

| Pertanyaan Evaluasi | Jawaban Analisis |
|---|---|
| 1. Mengapa root di container tetap berbahaya meskipun bukan selalu root host? | Container berbagi kernel dengan host. UID 0 menguasai seluruh isi container (rootfs, volume dan bind mount yang dapat ditulis, port di bawah 1024) dan menjadi pijakan eskalasi bila ada celah: capability berlebih, `--privileged`, mount host atau `docker.sock`, seccomp dimatikan, atau kerentanan kernel dan runtime. Berkas yang dibuat di bind mount dimiliki root host. Pada lab aplikasi berjalan sebagai UID 10001 dengan `CapEff` nol, `NoNewPrivs` 1, seccomp mode 2, dan rootfs read-only (`touch /app/app.py` ditolak), sehingga aplikasi yang terkompromi tidak dapat mengubah kodenya atau menambah hak. |
| 2. Apa kelemahan menyimpan secret pada environment variable? | Nilainya terbaca lewat `docker inspect`, `/proc/<pid>/environ`, `env`, dan diwarisi proses anak. Mudah bocor ke log, crash dump, halaman debug, berkas Compose, riwayat shell, dan log CI; rotasi memerlukan restart; tidak ada kontrol akses per secret. Pada lab secret berupa berkas `/run/secrets/app_secret` (direktori 0700, berkas 0444), tidak ada `APP_SECRET` pada environment (PASS), dan nilainya tidak ada pada history maupun filesystem image. Batasannya: berkas terbaca oleh proses berUID sama di container dan oleh pemilik host, root, serta anggota grup docker; produksi memerlukan secret manager dan rotasi. |
| 3. Bagaimana menentukan apakah CVE harus segera diperbaiki atau dapat ditoleransi sementara? | Nilai berdasarkan: severity dan eksploitabilitas, ketersediaan perbaikan, keterpaparan dan reachability (apakah paket berada di jalur runtime dan terbuka ke jaringan), kontrol kompensasi (non-root, read-only, `cap_drop`, jaringan terbatas), dan kekritisan aset. Perbaiki segera bila severity tinggi, ada perbaikan, dan terpapar; toleransi hanya sementara dan tercatat (alasan, pemilik, tenggat, pemindaian ulang berkala). Pada lab, 11 temuan HIGH berperbaikan (OpenSSL, libzstd1, `jaraco.context`, `wheel`) diblokir dan diperbaiki; 47 HIGH tanpa perbaikan ditoleransi oleh `--ignore-unfixed` dan perlu pencatatan penerimaan risiko serta pemantauan; reachability belum dianalisis. |
| 4. Apa perbedaan registry private biasa dan registry dengan policy scanning gate? | Registry private biasa menyimpan dan melayani image dengan TLS dan autentikasi, tetapi menerima apa pun dari pemegang kredensial push. Registry dengan policy gate menolak atau menahan artefak yang tidak memenuhi kebijakan (hasil scan, tanda tangan, provenance) di sisi server atau saat deploy. Pada lab registry:3.1.1 hanya TLS dan htpasswd (anonim 401, tanpa CA lab exit 60). Gatenya hanya script klien: `push-registry.sh` menolak saat gate BLOCKED atau ID image berbeda, tetapi `docker push` langsung menerima image yang sama yang diblokir gate (bagian 6.3). |
| 5. Mengapa Docker socket setara dengan akses administratif ke Docker host? | Socket adalah API daemon yang berjalan sebagai root: pemegang akses dapat membuat container dengan `--privileged`, memasang `/` host, atau menjalankan perintah sebagai root di host, tanpa mengeksploitasi celah. Akses ke socket (termasuk keanggotaan grup `docker`) setara dengan root. Pada lab socket tidak dipasang ke aplikasi (PASS), dan Trivy memindai arsip hasil `docker image save` sehingga scanner tidak memerlukan socket. |

## 12. Laporan Analisis Wajib

- **Masalah & Diagnosis:** Masalah utama adalah security gate BLOCKED pada pemindaian pertama yang berhasil (script keluar dengan kode 1). Diagnosis dilakukan bertahap: (1) hitung temuan per severity dari `trivy-image.json` (58 HIGH, 0 CRITICAL, 11 berperbaikan); (2) daftar temuan berperbaikan (OpenSSL, libzstd1, `jaraco.context`, `wheel`); (3) uji hipotesis "base image usang" dengan menarik `python:3.11-slim`, yang ternyata digest-nya sama dengan base build dan masih memuat versi rentan, sehingga `--pull` saja tidak menyelesaikan; (4) tentukan lokasi masing-masing paket (paket OS dan setuptools di dua salinan Python); (5) perbaiki lewat `apt-get upgrade` dan setuptools 84.2.1, lalu verifikasi versi pada image baru dan pindai ulang dengan database yang sama, hasilnya PASS (HIGH berperbaikan 0). Masalah lain yang lebih awal, kegagalan unduh database karena tmpfs `/tmp` 64 MiB, didiagnosis dari pesan galat, ukuran tmpfs, dan titik berhenti unduhan, lalu diperbaiki dengan 512m (bagian 5.2).
- **Risiko Keamanan/Operasional:**
  - Gate lulus tidak berarti image bebas kerentanan HIGH: 47 temuan HIGH tanpa perbaikan tetap ada dan tersembunyi oleh `--ignore-unfixed`; tanpa daftar penerimaan risiko bertenggat dan pemindaian ulang berkala, risiko ini tidak terlihat.
  - Gate hanya di sisi klien: registry menerima push langsung untuk image yang diblokir (bagian 6.3), `gate-status.txt` dapat diedit dan tidak tercakup `SHA256SUMS`, sehingga bukti gate dapat dipalsukan oleh pemegang akses lokal.
  - Registry memakai satu akun `htpasswd` bersama dengan hak push dan pull (tanpa RBAC), password awalnya berasal dari nilai contoh cheatsheet yang diketahui bersama, dan kunci privat TLS berizin `0444`.
  - TLS self-signed dengan daftar insecure registry `127.0.0.0/8` pada Docker membuat `docker push` tidak membuktikan TLS; kebenaran TLS hanya terbukti lewat `curl`.
  - Secret berada di host dalam berkas `0444` yang dapat dibaca oleh akun host, root, dan anggota grup docker; arsip image (189 MB) dan `config.json` sementara berisi kredensial plaintext selama login.
  - Build tidak deterministik karena `apt-get upgrade` dan tag base image yang bergerak; tag mutable `pens-web:1.0` bertabrakan dengan image Bab 2.
  - Pemindaian bergantung pada unduhan database dari mirror eksternal; kegagalan unduh menghentikan pipeline (fail-closed, tetapi menjadi titik gangguan).
  - Registry satu instance dengan satu volume lokal tanpa backup, tanpa garbage collection (`delete` dimatikan), dan tanpa pemulihan teruji.
- **Rekomendasi Production:**
  - Pin base image dengan digest dan bangun ulang berkala; gunakan runtime minimal tanpa `pip`, `setuptools`, dan `wheel` (multi-stage hanya menyalin virtualenv), serta hapus paket yang tidak diperlukan agar permukaan serangan dan temuan berkurang.
  - Jalankan Trivy di CI dengan versi dan database yang dicatat, simpan SBOM, dan pindai ulang image yang sudah terbit ketika database berubah; kelola pengecualian lewat berkas dengan alasan, pemilik, dan tenggat (misalnya `.trivyignore`).
  - Tegakkan gate di sisi server atau saat deploy: registry atau admission controller yang menolak image tanpa hasil scan lulus atau tanda tangan valid (misalnya penandatanganan image dan verifikasi pada admission; **This needs verification.** untuk fitur spesifik produk yang dipilih), serta tag immutable dan digest pada deployment.
  - Registry: sertifikat dari CA internal dengan rotasi, kunci privat di secret manager, akun per pemakai atau layanan dengan hak minimum, audit log, backup, dan kebijakan retensi.
  - Secret: pakai secret manager atau secret bawaan orkestrator dengan rotasi, hindari berkas plaintext pada host dan variabel lingkungan, dan hindari kredensial default atau contoh.
  - Runtime: pertahankan non-root, rootfs read-only, `cap_drop: ALL`, `no-new-privileges`, seccomp, dan batas resource; pertimbangkan rootless Docker atau user namespace remapping, AppArmor atau SELinux, kebijakan jaringan, dan jangan pernah memasang `docker.sock` pada container aplikasi atau CI.
  - Tanda tangani manifest bukti (checksum dan status gate) dan catat commit, digest, waktu, dan pemilik, agar bukti dapat ditelusuri dan tidak mudah diubah.
