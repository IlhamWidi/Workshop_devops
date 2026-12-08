# Laporan Praktikum Bab 9 — Identity and Access Management dengan Keycloak di Docker

| | |
|---|---|
| **Nama** | Ilham Widi Mahendra |
| **NRP** | 3126640023 |
| **Kelas** | D4 RPL-LJ IT B |
| **Institusi** | Politeknik Elektronika Negeri Surabaya |
| **Lingkungan** | VM VirtualBox Debian 13 (trixie), Docker Engine 26.1.5, Docker Compose 2.26.1, Keycloak 26.7.2, PostgreSQL 17.11, Flask 3.1.3, Authlib 1.7.2, gunicorn 26.1.0, requests 2.34.2, Python 3.11.16 |
| **Tanggal eksekusi** | 8 Desember 2026 |
| **Modul** | [bab-09.md](https://github.com/ferryas-pens/devsecops/blob/main/bab-09.md) dan [cheatsheet Bab 9](https://github.com/ferryas-pens/devsecops/blob/main/cheatsheets/bab-09-cs.md) |

> Blok `console` berisi transkrip asli terminal VM; baris progres unduhan dan build dipangkas dan setiap pemangkasan ditandai (`… [N baris … dipangkas] …`). Password, client secret, dan session secret dibuat oleh `generate-env.sh`, tidak pernah ditampilkan, dan tidak ada di repositori ini. Waktu pada `ls -l` memakai zona waktu VM (WIB, UTC+7), sedangkan log container memakai UTC. Tangkapan layar diambil dari Firefox dan terminal grafis di VM yang sama, dari eksekusi ulang perintah yang bersangkutan, sehingga waktu dan umur container berbeda dari transkrip, dan sebagian perintah memakai cakupan atau penyaringan yang lebih sempit (dicatat pada bagian terkait); kolom password pada form login tersamar oleh browser. Klik gambar untuk melihat ukuran penuh.

## Ringkasan

Lab ini menjalankan Keycloak 26.7.2 (mode `start-dev`) dengan PostgreSQL 17.11 dan aplikasi Flask yang login lewat OpenID Connect (Authorization Code + PKCE S256) dengan RBAC dua role (`viewer`, `admin`). Hasil akhirnya: 14 kontrol pada tabel verifikasi cheatsheet berstatus PASS (bagian 12), dua di antaranya dengan catatan (IAM-05: bentuk penolakan tanpa PKCE berupa HTTP 302, bukan 400; IAM-07: validasi `nonce` tidak diuji saat runtime), uji alur OIDC otomatis dan uji negatif tanpa kegagalan, dan evidence tanpa token maupun secret.

Hasil itu baru tercapai setelah tiga cacat pada berkas cheatsheet diperbaiki: dependensi `requests` yang tidak terpasang (aplikasi *crash loop*), jaringan `internal: true` yang membuat port loopback tidak terpublikasi, dan ID token yang tidak membawa role (semua endpoint ditolak). Satu asersi uji negatif juga terlalu sempit dan diperluas. Semua perubahan, termasuk kegagalannya, dicatat apa adanya (bagian 4, 7, 8, dan 14). Bagian 5 mencatat satu langkah keliru yang sudah dikembalikan: entri `/etc/hosts` yang ternyata tidak diperlukan.

## 1. Persiapan Direktori, Berkas, dan Environment

Direktori kerja `~/docker-lab/bab-09` dibuat dan dua belas berkas lab disalin dari cheatsheet Bab 9 tanpa perubahan pada tahap ini: aplikasi Flask (`app/`), `compose.yaml`, JSON realm, empat script, serta `.env.example`, `.gitignore`, dan `.dockerignore`. `scripts/generate-env.sh` membuat `.env` berizin `600` berisi password dan secret acak. Isi `.env` hanya ditampilkan dalam bentuk nama variabel (nilai disamarkan `<REDACTED>` oleh `sed`).

```console
ilhamwidi@3123510601:~$ mkdir -p ~/docker-lab/bab-09/{app,realm,scripts,reports}
ilhamwidi@3123510601:~$ cd ~/docker-lab/bab-09
ilhamwidi@3123510601:~/docker-lab/bab-09$ pwd
/home/ilhamwidi/docker-lab/bab-09
ilhamwidi@3123510601:~/docker-lab/bab-09$ find . -type f | sort
./app/app.py
./app/Dockerfile
./app/requirements.txt
./compose.yaml
./.dockerignore
./.env.example
./.gitignore
./realm/devsecops-lab-realm.json
./scripts/collect-evidence.sh
./scripts/generate-env.sh
./scripts/negative-tests.sh
./scripts/validate-lab.sh
ilhamwidi@3123510601:~/docker-lab/bab-09$ chmod +x scripts/*.sh
ilhamwidi@3123510601:~/docker-lab/bab-09$ ./scripts/generate-env.sh
PASS: .env dibuat. Simpan kredensial di password manager; jangan commit file ini.
ilhamwidi@3123510601:~/docker-lab/bab-09$ ls -l .env
-rw------- 1 ilhamwidi ilhamwidi 527 Dec  8 20:37 .env
ilhamwidi@3123510601:~/docker-lab/bab-09$ sed -n 's/^\([^=]*\)=.*/\1=<REDACTED>/p' .env
POSTGRES_DB=<REDACTED>
POSTGRES_USER=<REDACTED>
POSTGRES_PASSWORD=<REDACTED>
KC_BOOTSTRAP_ADMIN_USERNAME=<REDACTED>
KC_BOOTSTRAP_ADMIN_PASSWORD=<REDACTED>
FLASK_CLIENT_ID=<REDACTED>
FLASK_CLIENT_SECRET=<REDACTED>
FLASK_SESSION_SECRET=<REDACTED>
MAHASISWA_PASSWORD=<REDACTED>
ADMINLAB_PASSWORD=<REDACTED>
```

## 2. Validasi Statis

`validate-lab.sh` memeriksa kebijakan realm langsung dari JSON: client *confidential*, hanya Authorization Code, Direct Access Grant dan service account mati, `fullScopeAllowed=false`, redirect URI eksak tanpa wildcard, PKCE `S256`, secret client berupa placeholder `${FLASK_CLIENT_SECRET}`, serta dua role dan dua user. Script yang sama mengompilasi `app.py`, memastikan Dockerfile memakai `USER 10001:10001` dan `compose.yaml` memuat `read_only` serta `cap_drop`, lalu memvalidasi Compose. Konfigurasi efektif memuat tiga service dengan image yang versinya dipin.

```console
ilhamwidi@3123510601:~/docker-lab/bab-09$ ./scripts/validate-lab.sh
PASS: JSON realm dan kebijakan OIDC/RBAC valid.
PASS: validasi statis selesai.
ilhamwidi@3123510601:~/docker-lab/bab-09$ docker compose config --services
db
keycloak
app
ilhamwidi@3123510601:~/docker-lab/bab-09$ docker compose config --images
postgres:17.11-alpine3.24
quay.io/keycloak/keycloak:26.7.2
devsecops-bab09-flask:1.0
```

## 3. Pull dan Build Image

`docker compose pull` pertama gagal dengan `TLS handshake timeout` ke `quay.io`. Gangguan itu sementara: `docker compose up -d` pada bagian 4 menarik image Keycloak dan PostgreSQL tanpa galat. Image `app` tidak ada di registry mana pun dan dibangun lokal.

```console
ilhamwidi@3123510601:~/docker-lab/bab-09$ docker compose pull
 db Pulling
 keycloak Pulling
 app Pulling
 keycloak Error Get "https://quay.io/v2/": net/http: TLS handshake timeout
 db Error Get "https://quay.io/v2/": net/http: TLS handshake timeout
 app Warning Get "https://quay.io/v2/": net/http: TLS handshake timeout
WARNING: Some service image(s) must be built from source by running:
    docker compose build app
Error response from daemon: Get "https://quay.io/v2/": net/http: TLS handshake timeout
```

Build bersifat *multi-stage*: stage `builder` memasang dependensi ke virtualenv, stage `runtime` menyalin virtualenv dan `app.py` untuk dijalankan sebagai UID 10001. Langkah `pip install` memakan 230,2 detik, sedangkan build ulang pada bagian 6 (dengan paket lebih banyak) hanya 11,8 detik; lambatnya build pertama kemungkinan karena kecepatan unduhan saat itu dan tidak diselidiki lebih jauh. Daftar paket terpasang di bawah tidak memuat `requests`; hal ini menjadi penyebab masalah pada bagian 4.2.

```console
ilhamwidi@3123510601:~/docker-lab/bab-09$ docker compose build --pull app
… [19 baris dipangkas] …
#5 [app internal] load metadata for docker.io/library/python:3.11.16-slim
#5 DONE 6.7s
… [9 baris dipangkas] …
#8 [app builder 1/5] FROM docker.io/library/python:3.11.16-slim@sha256:e41613d42d4891e4930f79523f93f81bbc7632584ec65e36ab055f41a800b41e
#8 resolve docker.io/library/python:3.11.16-slim@sha256:e41613d42d4891e4930f79523f93f81bbc7632584ec65e36ab055f41a800b41e 0.0s done
… [39 baris progres dipangkas] …
#8 DONE 11.7s
… [22 baris dipangkas] …
#14 [app builder 5/5] RUN pip install --no-cache-dir --requirement requirements.txt
… [49 baris progres dipangkas] …
#14 228.8 Installing collected packages: pycparser, markupsafe, itsdangerous, gunicorn, click, blinker, werkzeug, jinja2, cffi, Flask, cryptography, joserfc, Authlib
#14 229.9 Successfully installed Authlib-1.7.2 Flask-3.1.3 blinker-1.9.0 cffi-2.1.1 click-8.5.1 cryptography-51.0.1 gunicorn-26.1.0 itsdangerous-2.2.0 jinja2-3.1.6 joserfc-1.8.0 markupsafe-3.0.4 pycparser-3.12 werkzeug-3.1.9
#14 DONE 230.2s
… [7 baris dipangkas] …
#17 [app] exporting to image
#17 exporting layers
#17 exporting layers 0.4s done
#17 writing image sha256:c9f596a3f17fdb5f2ca358eb6891e65dd03b52a7f76138a2c67bb72584192592 done
#17 naming to docker.io/library/devsecops-bab09-flask:1.0 done
#17 DONE 0.5s
```

## 4. Menjalankan Stack dan Dua Masalah Awal

### 4.1 Start pertama

`docker compose up -d` membuat jaringan `iam-net`, volume `keycloak-db-data`, lalu menyalakan `db`, `keycloak`, dan `app` sesuai `depends_on`. Log Keycloak menunjukkan realm `devsecops-lab` berhasil diimpor dari JSON (strategi `IGNORE_EXISTING`: impor hanya terjadi bila realm belum ada di database), server berjalan dalam mode `start-dev` (peringatan "DO NOT use this configuration in production" tercatat), dan akun admin sementara dibuat dari variabel `.env`.

```console
ilhamwidi@3123510601:~/docker-lab/bab-09$ docker compose up -d
 keycloak Pulling
 db Pulling
… [363 baris progres dipangkas] …
 db Pulled
… [311 baris progres dipangkas] …
 keycloak Pulled
 Network devsecops-bab09_iam-net  Creating
 Network devsecops-bab09_iam-net  Created
 Volume "devsecops-bab09_keycloak-db-data"  Creating
 Volume "devsecops-bab09_keycloak-db-data"  Created
 Container devsecops-bab09-db-1  Creating
 Container devsecops-bab09-db-1  Created
 Container devsecops-bab09-keycloak-1  Creating
 Container devsecops-bab09-keycloak-1  Created
 Container devsecops-bab09-app-1  Creating
 Container devsecops-bab09-app-1  Created
 Container devsecops-bab09-db-1  Starting
 Container devsecops-bab09-db-1  Started
 Container devsecops-bab09-db-1  Waiting
 Container devsecops-bab09-db-1  Healthy
 Container devsecops-bab09-keycloak-1  Starting
 Container devsecops-bab09-keycloak-1  Started
 Container devsecops-bab09-app-1  Starting
 Container devsecops-bab09-app-1  Started
```

```console
ilhamwidi@3123510601:~/docker-lab/bab-09$ docker compose logs --tail 100 keycloak
… [3 baris dipangkas] …
keycloak-1  | Running the server in development mode. DO NOT use this configuration in production.
… [9 baris dipangkas] …
keycloak-1  | 2026-12-08 13:45:43,966 INFO  [org.keycloak.exportimport.dir.DirImportProvider] (main) Importing from directory /opt/keycloak/bin/../data/import
keycloak-1  | 2026-12-08 13:45:44,057 INFO  [org.keycloak.services] (main) KC-SERVICES0050: Initializing master realm
keycloak-1  | 2026-12-08 13:45:45,752 INFO  [org.keycloak.services] (main) KC-SERVICES0030: Full model import requested. Strategy: IGNORE_EXISTING
keycloak-1  | 2026-12-08 13:45:49,425 INFO  [org.keycloak.exportimport.util.ImportUtils] (main) Realm 'devsecops-lab' imported
keycloak-1  | 2026-12-08 13:45:49,434 INFO  [org.keycloak.services] (main) KC-SERVICES0032: Import finished successfully
keycloak-1  | 2026-12-08 13:45:49,579 INFO  [org.keycloak.services] (main) KC-SERVICES0077: Created temporary admin user with username kcadmin
keycloak-1  | 2026-12-08 13:45:49,806 INFO  [org.keycloak.services.resources.KeycloakApplication] (main) Bootstrap completed in 26.062000 seconds
keycloak-1  | 2026-12-08 13:45:49,939 INFO  [io.quarkus] (main) Keycloak 26.7.2 on JVM (powered by Quarkus 3.33.3.1) started in 35.148s. Listening on: http://0.0.0.0:8080. Management interface listening on http://0.0.0.0:9000.
keycloak-1  | 2026-12-08 13:45:49,939 INFO  [io.quarkus] (main) Profile dev activated.
… [1 baris dipangkas] …
```

Namun satu menit kemudian container `app` berstatus `Restarting (1)`; aplikasi tidak pernah mencapai status sehat.

```console
ilhamwidi@3123510601:~/docker-lab/bab-09$ docker compose ps
NAME                         IMAGE                              COMMAND                  SERVICE    CREATED         STATUS                                     PORTS
devsecops-bab09-app-1        devsecops-bab09-flask:1.0          "gunicorn --bind=0.0…"   app        7 seconds ago   Up Less than a second (health: starting)
devsecops-bab09-db-1         postgres:17.11-alpine3.24          "docker-entrypoint.s…"   db         8 seconds ago   Up 6 seconds (healthy)
devsecops-bab09-keycloak-1   quay.io/keycloak/keycloak:26.7.2   "/opt/keycloak/bin/k…"   keycloak   7 seconds ago   Up Less than a second
ilhamwidi@3123510601:~/docker-lab/bab-09$ docker compose ps
NAME                         IMAGE                              COMMAND                  SERVICE    CREATED              STATUS                          PORTS
devsecops-bab09-app-1        devsecops-bab09-flask:1.0          "gunicorn --bind=0.0…"   app        About a minute ago   Restarting (1) 14 seconds ago
devsecops-bab09-db-1         postgres:17.11-alpine3.24          "docker-entrypoint.s…"   db         About a minute ago   Up About a minute (healthy)
devsecops-bab09-keycloak-1   quay.io/keycloak/keycloak:26.7.2   "/opt/keycloak/bin/k…"   keycloak   About a minute ago   Up About a minute
```

### 4.2 Masalah 1 — aplikasi *crash loop* (`ModuleNotFoundError`)

`docker compose ps -a` mengonfirmasi restart berulang:

```console
ilhamwidi@3123510601:~/docker-lab/bab-09$ docker compose ps -a
NAME                         IMAGE                              COMMAND                  SERVICE    CREATED              STATUS                          PORTS
devsecops-bab09-app-1        devsecops-bab09-flask:1.0          "gunicorn --bind=0.0…"   app        About a minute ago   Restarting (1) 23 seconds ago
devsecops-bab09-db-1         postgres:17.11-alpine3.24          "docker-entrypoint.s…"   db         About a minute ago   Up About a minute (healthy)
devsecops-bab09-keycloak-1   quay.io/keycloak/keycloak:26.7.2   "/opt/keycloak/bin/k…"   keycloak   About a minute ago   Up About a minute
```

Log aplikasi (traceback pertama, diambil dengan `grep -B14 -m1`) menunjukkan aplikasi gagal dimuat saat `import`; baris sebabnya ada di akhir traceback:

```console
ilhamwidi@3123510601:~/docker-lab/bab-09$ docker compose logs --no-log-prefix --tail 400 app 2>&1 | grep -B14 -m1 "ModuleNotFoundError\|ImportError\|KeyError"
  File "<frozen importlib._bootstrap>", line 1147, in _find_and_load_unlocked
  File "<frozen importlib._bootstrap>", line 690, in _load_unlocked
  File "<frozen importlib._bootstrap_external>", line 940, in exec_module
  File "<frozen importlib._bootstrap>", line 241, in _call_with_frames_removed
  File "/app/app.py", line 4, in <module>
    from authlib.integrations.flask_client import OAuth
  File "/opt/venv/lib/python3.11/site-packages/authlib/integrations/flask_client/__init__.py", line 5, in <module>
    from .apps import FlaskOAuth1App
  File "/opt/venv/lib/python3.11/site-packages/authlib/integrations/flask_client/apps.py", line 11, in <module>
    from ..requests_client import OAuth1Session
  File "/opt/venv/lib/python3.11/site-packages/authlib/integrations/requests_client/__init__.py", line 9, in <module>
    from .assertion_session import AssertionSession
  File "/opt/venv/lib/python3.11/site-packages/authlib/integrations/requests_client/assertion_session.py", line 1, in <module>
    from requests import Session
ModuleNotFoundError: No module named 'requests'
```

`authlib.integrations.flask_client` mengimpor `requests` (lewat `requests_client`), tetapi `requests` tidak ada di `requirements.txt` dan tidak ikut terpasang sebagai dependensi Authlib 1.7.2. Daftar paket pada image dan uji impor di luar Compose mereproduksi galat yang sama:

```console
ilhamwidi@3123510601:~/docker-lab/bab-09$ docker run --rm --entrypoint python devsecops-bab09-flask:1.0 -m pip list --format=freeze
WARNING: The directory '/home/appuser/.cache/pip' or its parent directory is not owned or is not writable by the current user. The cache has been disabled. Check the permissions and owner of that directory. If executing pip with sudo, you should use sudo's -H flag.
Authlib==1.7.2
blinker==1.9.0
cffi==2.1.1
click==8.5.1
cryptography==51.0.1
Flask==3.1.3
gunicorn==26.1.0
itsdangerous==2.2.0
Jinja2==3.1.6
joserfc==1.8.0
MarkupSafe==3.0.4
pip==24.0
pycparser==3.12
setuptools==79.0.1
Werkzeug==3.1.9

[notice] A new release of pip is available: 24.0 -> 26.3
[notice] To update, run: pip install --upgrade pip
ilhamwidi@3123510601:~/docker-lab/bab-09$ docker run --rm --entrypoint python devsecops-bab09-flask:1.0 -c "import authlib.integrations.flask_client"
Traceback (most recent call last):
  File "<string>", line 1, in <module>
  File "/opt/venv/lib/python3.11/site-packages/authlib/integrations/flask_client/__init__.py", line 5, in <module>
    from .apps import FlaskOAuth1App
  File "/opt/venv/lib/python3.11/site-packages/authlib/integrations/flask_client/apps.py", line 11, in <module>
    from ..requests_client import OAuth1Session
  File "/opt/venv/lib/python3.11/site-packages/authlib/integrations/requests_client/__init__.py", line 9, in <module>
    from .assertion_session import AssertionSession
  File "/opt/venv/lib/python3.11/site-packages/authlib/integrations/requests_client/assertion_session.py", line 1, in <module>
    from requests import Session
ModuleNotFoundError: No module named 'requests'
```

Image `app` dibangun lokal sehingga `docker compose pull` hanya mengeluh tentang image itu (`pull access denied`). Keluhan itu wajar, dan opsi `--ignore-buildable` melewatinya:

```console
ilhamwidi@3123510601:~/docker-lab/bab-09$ docker compose pull
 app Pulling
 keycloak Pulling
 db Pulling
 db Pulled
 app Warning pull access denied for devsecops-bab09-flask, repository does not exist or may require 'docker login': denied: requested access to the resource is denied
 keycloak Pulled
WARNING: Some service image(s) must be built from source by running:
    docker compose build app
1 error occurred:
	* Error response from daemon: pull access denied for devsecops-bab09-flask, repository does not exist or may require 'docker login': denied: requested access to the resource is denied
```

```console
ilhamwidi@3123510601:~/docker-lab/bab-09$ docker compose pull --ignore-buildable; echo "exit=$?"
 app Skipped - Image can be built
 keycloak Pulling
 db Pulling
 db Pulled
 keycloak Pulled
exit=0
```

### 4.3 Masalah 2 — port tidak terpublikasi

Pemeriksaan kesiapan Keycloak memperlihatkan masalah kedua: `curl` ke `localhost:9000` dan `localhost:5000` gagal (`curl: (7)`) dan tidak ada listener di host, padahal Keycloak berstatus `Up`. Jaringan `iam-net` berstatus `Internal=true`; Docker menyimpan `PortBindings` pada konfigurasi container, tetapi `NetworkSettings.Ports` kosong sehingga port tidak benar-benar dipublikasikan.

```console
ilhamwidi@3123510601:~/docker-lab/bab-09$ curl -sS -m 5 -o /dev/null -w "%{http_code}\n" http://localhost:9000/health/ready
curl: (7) Failed to connect to localhost port 9000 after 0 ms: Could not connect to server
000
ilhamwidi@3123510601:~/docker-lab/bab-09$ curl -sS -m 5 -o /dev/null -w "%{http_code}\n" http://localhost:5000/healthz
curl: (7) Failed to connect to localhost port 5000 after 0 ms: Could not connect to server
000
ilhamwidi@3123510601:~/docker-lab/bab-09$ ss -ltn | grep -E ':(8080|9000|5000)\b' || echo 'tidak ada listener 5000/8080/9000 di host'
tidak ada listener 5000/8080/9000 di host
ilhamwidi@3123510601:~/docker-lab/bab-09$ docker network inspect devsecops-bab09_iam-net --format 'Internal={{.Internal}} Driver={{.Driver}}'
Internal=true Driver=bridge
ilhamwidi@3123510601:~/docker-lab/bab-09$ docker inspect devsecops-bab09-keycloak-1 --format 'PortBindings={{json .HostConfig.PortBindings}}'
PortBindings={"8080/tcp":[{"HostIp":"127.0.0.1","HostPort":"8080"}],"9000/tcp":[{"HostIp":"127.0.0.1","HostPort":"9000"}]}
ilhamwidi@3123510601:~/docker-lab/bab-09$ docker inspect devsecops-bab09-keycloak-1 --format 'NetworkSettings.Ports={{json .NetworkSettings.Ports}}'
NetworkSettings.Ports={}
```

```console
ilhamwidi@3123510601:~/docker-lab/bab-09$ docker version --format "Engine {{.Server.Version}}"
Engine 26.1.5+dfsg1
ilhamwidi@3123510601:~/docker-lab/bab-09$ docker compose version
Docker Compose version 2.26.1-4
```

Docker Engine 26.1.5 diam-diam tidak memasang publish port untuk container yang hanya terhubung ke jaringan `internal: true`. Perilaku yang sama dicatat pada Revisi November 2026 di cheatsheet Bab 8 (yang mencantumkan moby/moby#36174 sebagai rujukan; isi isu itu tidak diperiksa pada pengerjaan ini), tetapi cheatsheet Bab 9 belum memuat revisi serupa dan masih memakai `internal: true` untuk `iam-net`. **This needs verification.** Perilaku ini hanya diamati pada Docker Engine 26.1.5 dengan Compose 2.26.1; Docker Desktop dan versi Engine lain tidak diuji.

### 4.4 Perbaikan berkas

Dua perubahan minimal pada berkas lab, masing-masing diperlihatkan sebagai `diff` terhadap salinan asli cheatsheet:

1. `app/requirements.txt`: menambahkan `requests==2.34.2` (dipin seperti dependensi lain).
2. `compose.yaml`: menambahkan jaringan non-internal `edge-net` yang hanya dipakai `keycloak` dan `app`, agar port loopback dapat dipublikasikan. Service `db` tetap hanya berada di `iam-net`.

```console
ilhamwidi@3123510601:~/docker-lab/bab-09$ diff -u --label requirements.txt.asli --label requirements.txt /mnt/lab-b89/bab-9/app/requirements.txt app/requirements.txt
--- requirements.txt.asli
+++ requirements.txt
@@ -1,3 +1,4 @@
 Flask==3.1.3
 Authlib==1.7.2
 gunicorn==26.1.0
+requests==2.34.2
ilhamwidi@3123510601:~/docker-lab/bab-09$ diff -u --label compose.yaml.asli --label compose.yaml /mnt/lab-b89/bab-9/compose.yaml compose.yaml
--- compose.yaml.asli
+++ compose.yaml
@@ -62,6 +62,7 @@
       iam-net:
         aliases:
           - keycloak.localhost
+      edge-net: {}
     security_opt:
       - no-new-privileges:true
     pids_limit: 400
@@ -83,6 +84,7 @@
       - keycloak
     networks:
       - iam-net
+      - edge-net
     read_only: true
     tmpfs:
       - /tmp:rw,noexec,nosuid,size=32m
@@ -96,6 +98,9 @@
 networks:
   iam-net:
     internal: true
+  # Jaringan non-internal: syarat agar port 127.0.0.1 dapat dipublikasikan.
+  # Service db sengaja tidak dihubungkan ke jaringan ini.
+  edge-net: {}

 volumes:
   keycloak-db-data:
ilhamwidi@3123510601:~/docker-lab/bab-09$ ./scripts/validate-lab.sh
PASS: JSON realm dan kebijakan OIDC/RBAC valid.
PASS: validasi statis selesai.
```

`edge-net` bukan jaringan `internal`, sehingga `keycloak` dan `app` kini memiliki rute keluar ke luar Docker (egress) yang sebelumnya diblokir oleh `internal: true`. Ini kompromi yang disengaja dan dibahas sebagai risiko pada bagian 16.

## 5. Koreksi: Entri `/etc/hosts` yang Tidak Diperlukan

Entri `127.0.0.1 keycloak.localhost` ditambahkan ke `/etc/hosts` (blok pertama di bawah) karena pemeriksaan resolusi nama sebelumnya menyimpulkan bahwa `keycloak.localhost` tidak dapat diselesaikan. Pemeriksaan itu dijalankan pada shell yang bukan VM praktikum, sehingga kesimpulannya tidak berlaku untuk VM. Baris pertama tabel troubleshooting cheatsheet memang menyarankan entri hosts bila resolver tidak menangani `.localhost`; pada VM ini resolvernya menanganinya.

```console
ilhamwidi@3123510601:~/docker-lab/bab-09$ echo '127.0.0.1 keycloak.localhost' | sudo tee -a /etc/hosts
127.0.0.1 keycloak.localhost
ilhamwidi@3123510601:~/docker-lab/bab-09$ getent hosts keycloak.localhost
::1             localhost
```

Pemeriksaan ulang di VM: `/etc/nsswitch.conf` memuat `myhostname`, yang menyelesaikan seluruh nama `*.localhost` ke loopback (`getent` menampilkan `::1 localhost` baik saat entri masih ada, pada blok pertama di atas, maupun setelah entri dihapus, sehingga entri itu tidak mengubah hasil resolusi). Entri dihapus (jumlah baris `keycloak` di `/etc/hosts` kembali 0) dan `curl` ke `keycloak.localhost:8080` tetap menghasilkan HTTP 200 tanpa entri. Seluruh pengujian berikutnya berjalan tanpa entri hosts.

```console
ilhamwidi@3123510601:~/docker-lab/bab-09$ grep -E "^hosts:" /etc/nsswitch.conf
hosts:          files myhostname mdns4_minimal [NOTFOUND=return] dns
ilhamwidi@3123510601:~/docker-lab/bab-09$ grep -n keycloak /etc/hosts
8:127.0.0.1 keycloak.localhost
ilhamwidi@3123510601:~/docker-lab/bab-09$ sudo sed -i '/^127\.0\.0\.1 keycloak\.localhost$/d' /etc/hosts
ilhamwidi@3123510601:~/docker-lab/bab-09$ grep -c keycloak /etc/hosts || true
0
ilhamwidi@3123510601:~/docker-lab/bab-09$ getent hosts keycloak.localhost
::1             localhost
ilhamwidi@3123510601:~/docker-lab/bab-09$ curl --fail --silent --output /dev/null --write-out '%{http_code}\n' http://keycloak.localhost:8080/realms/devsecops-lab/.well-known/openid-configuration
200
ilhamwidi@3123510601:~/docker-lab/bab-09$ ss -ltn | grep -E ':(8080|9000|5000)\b'
LISTEN 0      4096       127.0.0.1:8080       0.0.0.0:*
LISTEN 0      4096       127.0.0.1:9000       0.0.0.0:*
LISTEN 0      4096       127.0.0.1:5000       0.0.0.0:*
```

## 6. Build Ulang dan Start Bersih

Setelah kedua perbaikan, stack dihapus beserta volume (`down --volumes`; belum ada data yang perlu dipertahankan), image dibangun ulang, dan stack dinyalakan lagi. Port kini terpublikasi hanya pada `127.0.0.1`. Kesiapan Keycloak (port manajemen 9000), health aplikasi, dan discovery OIDC diperiksa.

```console
ilhamwidi@3123510601:~/docker-lab/bab-09$ docker compose down --volumes --remove-orphans
 Container devsecops-bab09-app-1  Stopping
 Container devsecops-bab09-app-1  Stopped
 Container devsecops-bab09-app-1  Removing
 Container devsecops-bab09-app-1  Removed
 Container devsecops-bab09-keycloak-1  Stopping
 Container devsecops-bab09-keycloak-1  Stopped
 Container devsecops-bab09-keycloak-1  Removing
 Container devsecops-bab09-keycloak-1  Removed
 Container devsecops-bab09-db-1  Stopping
 Container devsecops-bab09-db-1  Stopped
 Container devsecops-bab09-db-1  Removing
 Container devsecops-bab09-db-1  Removed
 Volume devsecops-bab09_keycloak-db-data  Removing
 Network devsecops-bab09_iam-net  Removing
 Volume devsecops-bab09_keycloak-db-data  Removed
 Network devsecops-bab09_iam-net  Removed
```

```console
ilhamwidi@3123510601:~/docker-lab/bab-09$ docker compose build --pull app
… [42 baris dipangkas] …
#12 [app builder 5/5] RUN pip install --no-cache-dir --requirement requirements.txt
… [70 baris progres dipangkas] …
#12 10.08 Installing collected packages: urllib3, pycparser, markupsafe, itsdangerous, idna, gunicorn, click, charset_normalizer, certifi, blinker, werkzeug, requests, jinja2, cffi, Flask, cryptography, joserfc, Authlib
#12 11.38 Successfully installed Authlib-1.7.2 Flask-3.1.3 blinker-1.9.0 certifi-2026.11.20 cffi-2.1.1 charset_normalizer-3.5.3 click-8.5.1 cryptography-51.0.1 gunicorn-26.1.0 idna-3.21 itsdangerous-2.2.0 jinja2-3.1.6 joserfc-1.8.0 markupsafe-3.0.4 pycparser-3.12 requests-2.34.2 urllib3-2.8.0 werkzeug-3.1.9
#12 DONE 11.8s
… [13 baris dipangkas] …
#17 [app] exporting to image
#17 exporting layers
#17 exporting layers 0.4s done
#17 writing image sha256:867ae6307c1f87375527be74698f6a4be143f275c15bc60e612bf60b8e330a6f done
#17 naming to docker.io/library/devsecops-bab09-flask:1.0 done
#17 DONE 0.4s
```

```console
ilhamwidi@3123510601:~/docker-lab/bab-09$ docker compose up -d
 Network devsecops-bab09_edge-net  Creating
 Network devsecops-bab09_edge-net  Created
 Network devsecops-bab09_iam-net  Creating
 Network devsecops-bab09_iam-net  Created
 Volume "devsecops-bab09_keycloak-db-data"  Creating
 Volume "devsecops-bab09_keycloak-db-data"  Created
 Container devsecops-bab09-db-1  Creating
 Container devsecops-bab09-db-1  Created
 Container devsecops-bab09-keycloak-1  Creating
 Container devsecops-bab09-keycloak-1  Created
 Container devsecops-bab09-app-1  Creating
 Container devsecops-bab09-app-1  Created
 Container devsecops-bab09-db-1  Starting
 Container devsecops-bab09-db-1  Started
 Container devsecops-bab09-db-1  Waiting
 Container devsecops-bab09-db-1  Healthy
 Container devsecops-bab09-keycloak-1  Starting
 Container devsecops-bab09-keycloak-1  Started
 Container devsecops-bab09-app-1  Starting
 Container devsecops-bab09-app-1  Started
```

```console
ilhamwidi@3123510601:~/docker-lab/bab-09$ timeout 300 bash -c 'until curl --fail --silent http://localhost:9000/health/ready >/dev/null; do sleep 3; done'; echo "readiness exit=$?"
readiness exit=0
ilhamwidi@3123510601:~/docker-lab/bab-09$ curl --fail http://localhost:9000/health/ready
{
    "status": "UP",
    "checks": [
        {
            "name": "Graceful Shutdown",
            "status": "UP"
        },
        {
            "name": "Keycloak database connections async health check",
            "status": "UP"
        },
        {
            "name": "Keycloak Initialized",
            "status": "UP"
        }
    ]
}ilhamwidi@3123510601:~/docker-lab/bab-09$ curl --fail http://localhost:5000/healthz
{"status":"UP"}
```

Dua perintah `curl` di atas dijalankan berurutan; keluaran JSON readiness tidak diakhiri baris baru sehingga prompt berikutnya tampak menempel pada `}`. Tampilan ini apa adanya.

```console
ilhamwidi@3123510601:~/docker-lab/bab-09$ curl --fail http://keycloak.localhost:8080/realms/devsecops-lab/.well-known/openid-configuration | python3 -m json.tool | sed -n '1,30p'
{
    "issuer": "http://keycloak.localhost:8080/realms/devsecops-lab",
    "authorization_endpoint": "http://keycloak.localhost:8080/realms/devsecops-lab/protocol/openid-connect/auth",
    "token_endpoint": "http://keycloak.localhost:8080/realms/devsecops-lab/protocol/openid-connect/token",
    "introspection_endpoint": "http://keycloak.localhost:8080/realms/devsecops-lab/protocol/openid-connect/token/introspect",
    "userinfo_endpoint": "http://keycloak.localhost:8080/realms/devsecops-lab/protocol/openid-connect/userinfo",
    "end_session_endpoint": "http://keycloak.localhost:8080/realms/devsecops-lab/protocol/openid-connect/logout",
    "frontchannel_logout_session_supported": true,
    "frontchannel_logout_supported": true,
    "jwks_uri": "http://keycloak.localhost:8080/realms/devsecops-lab/protocol/openid-connect/certs",
    "check_session_iframe": "http://keycloak.localhost:8080/realms/devsecops-lab/protocol/openid-connect/login-status-iframe.html",
… [19 baris dipangkas] …
```

```console
ilhamwidi@3123510601:~/docker-lab/bab-09$ docker compose ps
NAME                         IMAGE                              COMMAND                  SERVICE    CREATED          STATUS                    PORTS
devsecops-bab09-app-1        devsecops-bab09-flask:1.0          "gunicorn --bind=0.0…"   app        46 seconds ago   Up 39 seconds (healthy)   127.0.0.1:5000->5000/tcp
devsecops-bab09-db-1         postgres:17.11-alpine3.24          "docker-entrypoint.s…"   db         47 seconds ago   Up 46 seconds (healthy)
devsecops-bab09-keycloak-1   quay.io/keycloak/keycloak:26.7.2   "/opt/keycloak/bin/k…"   keycloak   47 seconds ago   Up 40 seconds             127.0.0.1:8080->8080/tcp, 127.0.0.1:9000->9000/tcp, 8443/tcp
```

![compose ps (app dan db healthy; Keycloak tanpa healthcheck; port hanya di 127.0.0.1), readiness dan healthz UP, discovery OIDC dengan issuer dan metode PKCE plain,S256](img/01-compose-ps.png)

## 7. Uji Alur OIDC dan RBAC

### 7.1 Skrip uji

`extra/uji-oidc.py` ([Lampiran](lampiran/uji-oidc.py)) adalah skrip tambahan di luar cheatsheet. Skrip ini menjalankan alur Authorization Code + PKCE tanpa browser melalui HTTP: membuka `/login` aplikasi, mengikuti redirect ke Keycloak, mengirim form login, mengikuti callback, lalu memanggil `/viewer` dan `/admin`. Skrip juga menguji callback dengan `state` acak dan perbedaan logout lokal dengan logout SSO. Password dibaca dari `.env`; kode otorisasi, token, dan cookie tidak dicetak (jejak redirect hanya memuat host dan path).

### 7.2 Uji pertama: role kosong, RBAC menolak semua

Pada realm hasil impor awal, login berhasil tetapi daftar role pada sesi kosong. Akibatnya `/viewer` ditolak (HTTP 403) untuk kedua akun dan `/admin` ditolak untuk `adminlab`. Aplikasi bersifat *fail-closed*: tanpa role, semua endpoint dilindungi menolak.

```console
ilhamwidi@3123510601:~/docker-lab/bab-09$ python3 extra/uji-oidc.py

# Login mahasiswa1 lalu uji endpoint terlindungi
  jejak: 302 localhost:5000/login > 200 keycloak.localhost:8080/realms/devsecops-lab/protocol/openid-connect/auth > 302 POST keycloak.localhost:8080/realms/devsecops-lab/login-actions/authenticate > 302 localhost:5000/callback > 200 localhost:5000/
PASS: mahasiswa1 berhasil login lewat Keycloak
  role pada sesi aplikasi: []
FAIL: mahasiswa1 GET /viewer menghasilkan HTTP 403 (diharapkan 200) -> {"error":"forbidden","required_role":"viewer"}
PASS: mahasiswa1 GET /admin menghasilkan HTTP 403 (diharapkan 403) -> {"error":"forbidden","required_role":"admin"}

# Login adminlab lalu uji endpoint terlindungi
  jejak: 302 localhost:5000/login > 200 keycloak.localhost:8080/realms/devsecops-lab/protocol/openid-connect/auth > 302 POST keycloak.localhost:8080/realms/devsecops-lab/login-actions/authenticate > 302 localhost:5000/callback > 200 localhost:5000/
PASS: adminlab berhasil login lewat Keycloak
  role pada sesi aplikasi: []
FAIL: adminlab GET /viewer menghasilkan HTTP 403 (diharapkan 200) -> {"error":"forbidden","required_role":"viewer"}
FAIL: adminlab GET /admin menghasilkan HTTP 403 (diharapkan 200) -> {"error":"forbidden","required_role":"admin"}
… [18 baris dipangkas] …
Jumlah kegagalan: 3
```

### 7.3 Diagnosis

Fungsi `callback()` pada aplikasi membaca role dari klaim ID token (`token["userinfo"]`, klaim `realm_access.roles`). Untuk melihat isi token tanpa menampilkan token sungguhan, Admin API Keycloak (`evaluate-scopes`) dipakai agar menghasilkan token contoh bagi `mahasiswa1`. Token admin diambil dengan klien `admin-cli` dan hanya panjangnya yang dicetak (`admin-cli` adalah klien bawaan realm `master` yang mengizinkan password grant; pembatasan Direct Access Grant pada lab berlaku untuk client `flask-app`).

```console
ilhamwidi@3123510601:~/docker-lab/bab-09$ set -a; source .env; set +a
TOKEN=$(curl -s --data-urlencode grant_type=password --data-urlencode client_id=admin-cli --data-urlencode "username=$KC_BOOTSTRAP_ADMIN_USERNAME" --data-urlencode "password=$KC_BOOTSTRAP_ADMIN_PASSWORD" http://keycloak.localhost:8080/realms/master/protocol/openid-connect/token | jq -r .access_token)
echo "panjang token admin: ${#TOKEN} karakter (nilai tidak ditampilkan)"
panjang token admin: 762 karakter (nilai tidak ditampilkan)
ilhamwidi@3123510601:~/docker-lab/bab-09$ API=http://keycloak.localhost:8080/admin/realms/devsecops-lab
CID=$(curl -s -H "Authorization: Bearer $TOKEN" "$API/clients?clientId=$FLASK_CLIENT_ID" | jq -r '.[0].id')
USER_ID=$(curl -s -H "Authorization: Bearer $TOKEN" "$API/users?username=mahasiswa1&exact=true" | jq -r '.[0].id')
echo "panjang UUID client dan user: ${#CID} dan ${#USER_ID}"
panjang UUID client dan user: 36 dan 36
ilhamwidi@3123510601:~/docker-lab/bab-09$ for jenis in id-token access-token userinfo; do
  printf '%s: ' "$jenis"
  curl -s -H "Authorization: Bearer $TOKEN" "$API/clients/$CID/evaluate-scopes/generate-example-$jenis?scope=openid%20profile%20email%20roles&userId=$USER_ID" | jq -c '{preferred_username, realm_access}'
done
id-token: {"preferred_username":"mahasiswa1","realm_access":null}
access-token: {"preferred_username":"mahasiswa1","realm_access":{"roles":["viewer"]}}
userinfo: {"preferred_username":"mahasiswa1","realm_access":null}
ilhamwidi@3123510601:~/docker-lab/bab-09$ SID=$(curl -s -H "Authorization: Bearer $TOKEN" "$API/client-scopes" | jq -r '.[] | select(.name=="roles") | .id')
curl -s -H "Authorization: Bearer $TOKEN" "$API/client-scopes/$SID/protocol-mappers/models" | jq -c '.[] | {name, claim: .config["claim.name"], id_token: .config["id.token.claim"], access_token: .config["access.token.claim"], userinfo: .config["userinfo.token.claim"]}'
{"name":"realm roles","claim":"realm_access.roles","id_token":null,"access_token":"true","userinfo":null}
{"name":"client roles","claim":"resource_access.${client_id}.roles","id_token":null,"access_token":"true","userinfo":null}
{"name":"audience resolve","claim":null,"id_token":null,"access_token":"true","userinfo":null}
ilhamwidi@3123510601:~/docker-lab/bab-09$ curl -s -H "Authorization: Bearer $TOKEN" "$API/clients/$CID/protocol-mappers/models" | jq -c 'length'
0
```

Temuannya: access token memuat `realm_access.roles = ["viewer"]`, tetapi ID token dan userinfo tidak memuat `realm_access`. Mapper `realm roles` pada scope bawaan `roles` hanya mengaktifkan klaim untuk access token, dan client `flask-app` tidak memiliki mapper sendiri (jumlahnya 0), sehingga ID token yang dibaca aplikasi tidak membawa role.

### 7.4 Perbaikan

Perbaikan minimal pada JSON realm: mapper tingkat client `realm-roles-di-id-token` yang menulis `realm_access.roles` ke ID token saja (access token dan userinfo tidak diubah). Karena impor hanya berjalan pada database kosong (`IGNORE_EXISTING`, terlihat pada log bagian 4.1), perubahan JSON tidak berlaku pada realm yang sudah ada. Realm perlu diimpor ulang dari database kosong dengan `down --volumes`, dan ini dapat diterima karena data lab hanya berisi realm hasil impor (sejalan dengan baris "Realm tidak berubah setelah JSON diedit" pada tabel troubleshooting cheatsheet).

```console
ilhamwidi@3123510601:~/docker-lab/bab-09$ diff -u --label devsecops-lab-realm.json.asli --label devsecops-lab-realm.json /mnt/lab-b89/bab-9/realm/devsecops-lab-realm.json realm/devsecops-lab-realm.json
--- devsecops-lab-realm.json.asli
+++ devsecops-lab-realm.json
@@ -55,6 +55,22 @@
         "profile",
         "basic",
         "email"
+      ],
+      "protocolMappers": [
+        {
+          "name": "realm-roles-di-id-token",
+          "protocol": "openid-connect",
+          "protocolMapper": "oidc-usermodel-realm-role-mapper",
+          "consentRequired": false,
+          "config": {
+            "claim.name": "realm_access.roles",
+            "jsonType.label": "String",
+            "multivalued": "true",
+            "id.token.claim": "true",
+            "access.token.claim": "false",
+            "userinfo.token.claim": "false"
+          }
+        }
       ]
     }
   ],
ilhamwidi@3123510601:~/docker-lab/bab-09$ ./scripts/validate-lab.sh
PASS: JSON realm dan kebijakan OIDC/RBAC valid.
PASS: validasi statis selesai.
```

```console
ilhamwidi@3123510601:~/docker-lab/bab-09$ docker compose down --volumes --remove-orphans
 Container devsecops-bab09-app-1  Stopping
 Container devsecops-bab09-app-1  Stopped
 Container devsecops-bab09-app-1  Removing
 Container devsecops-bab09-app-1  Removed
 Container devsecops-bab09-keycloak-1  Stopping
 Container devsecops-bab09-keycloak-1  Stopped
 Container devsecops-bab09-keycloak-1  Removing
 Container devsecops-bab09-keycloak-1  Removed
 Container devsecops-bab09-db-1  Stopping
 Container devsecops-bab09-db-1  Stopped
 Container devsecops-bab09-db-1  Removing
 Container devsecops-bab09-db-1  Removed
 Volume devsecops-bab09_keycloak-db-data  Removing
 Network devsecops-bab09_edge-net  Removing
 Network devsecops-bab09_iam-net  Removing
 Volume devsecops-bab09_keycloak-db-data  Removed
 Network devsecops-bab09_edge-net  Removed
 Network devsecops-bab09_iam-net  Removed
ilhamwidi@3123510601:~/docker-lab/bab-09$ docker compose up -d
 Network devsecops-bab09_iam-net  Creating
 Network devsecops-bab09_iam-net  Created
 Network devsecops-bab09_edge-net  Creating
 Network devsecops-bab09_edge-net  Created
 Volume "devsecops-bab09_keycloak-db-data"  Creating
 Volume "devsecops-bab09_keycloak-db-data"  Created
 Container devsecops-bab09-db-1  Creating
 Container devsecops-bab09-db-1  Created
 Container devsecops-bab09-keycloak-1  Creating
 Container devsecops-bab09-keycloak-1  Created
 Container devsecops-bab09-app-1  Creating
 Container devsecops-bab09-app-1  Created
 Container devsecops-bab09-db-1  Starting
 Container devsecops-bab09-db-1  Started
 Container devsecops-bab09-db-1  Waiting
 Container devsecops-bab09-db-1  Healthy
 Container devsecops-bab09-keycloak-1  Starting
 Container devsecops-bab09-keycloak-1  Started
 Container devsecops-bab09-app-1  Starting
 Container devsecops-bab09-app-1  Started
ilhamwidi@3123510601:~/docker-lab/bab-09$ timeout 300 bash -c 'until curl --fail --silent http://localhost:9000/health/ready >/dev/null; do sleep 3; done'; echo "readiness exit=$?"
readiness exit=0
```

```console
ilhamwidi@3123510601:~/docker-lab/bab-09$ docker compose logs --no-log-prefix keycloak 2>&1 | grep -E "Realm .* imported|KC-SERVICES0032|started in"
2026-12-08 13:58:23,854 INFO  [org.keycloak.exportimport.util.ImportUtils] (main) Realm 'devsecops-lab' imported
2026-12-08 13:58:23,862 INFO  [org.keycloak.services] (main) KC-SERVICES0032: Import finished successfully
2026-12-08 13:58:24,389 INFO  [io.quarkus] (main) Keycloak 26.7.2 on JVM (powered by Quarkus 3.33.3.1) started in 25.525s. Listening on: http://0.0.0.0:8080. Management interface listening on http://0.0.0.0:9000.
ilhamwidi@3123510601:~/docker-lab/bab-09$ docker compose ps
NAME                         IMAGE                              COMMAND                  SERVICE    CREATED          STATUS                    PORTS
devsecops-bab09-app-1        devsecops-bab09-flask:1.0          "gunicorn --bind=0.0…"   app        49 seconds ago   Up 41 seconds (healthy)   127.0.0.1:5000->5000/tcp
devsecops-bab09-db-1         postgres:17.11-alpine3.24          "docker-entrypoint.s…"   db         49 seconds ago   Up 48 seconds (healthy)
devsecops-bab09-keycloak-1   quay.io/keycloak/keycloak:26.7.2   "/opt/keycloak/bin/k…"   keycloak   49 seconds ago   Up 42 seconds             127.0.0.1:8080->8080/tcp, 127.0.0.1:9000->9000/tcp, 8443/tcp
```

### 7.5 Uji ulang

Seluruh asersi lulus. Role pada sesi `mahasiswa1` adalah `['viewer']` dan pada `adminlab` `['admin', 'viewer']`. Callback dengan `state` acak maupun tanpa sesi login ditolak dengan HTTP 400, dan perbedaan logout lokal dengan logout SSO terbukti (dibahas pada bagian 12, IAM-14).

```console
ilhamwidi@3123510601:~/docker-lab/bab-09$ python3 extra/uji-oidc.py

# Login mahasiswa1 lalu uji endpoint terlindungi
  jejak: 302 localhost:5000/login > 200 keycloak.localhost:8080/realms/devsecops-lab/protocol/openid-connect/auth > 302 POST keycloak.localhost:8080/realms/devsecops-lab/login-actions/authenticate > 302 localhost:5000/callback > 200 localhost:5000/
PASS: mahasiswa1 berhasil login lewat Keycloak
  role pada sesi aplikasi: ['viewer']
PASS: mahasiswa1 GET /viewer menghasilkan HTTP 200 (diharapkan 200) -> {"message":"Role viewer diterima.","result":"PASS","user":"mahasiswa1"}
PASS: mahasiswa1 GET /admin menghasilkan HTTP 403 (diharapkan 403) -> {"error":"forbidden","required_role":"admin"}

# Login adminlab lalu uji endpoint terlindungi
  jejak: 302 localhost:5000/login > 200 keycloak.localhost:8080/realms/devsecops-lab/protocol/openid-connect/auth > 302 POST keycloak.localhost:8080/realms/devsecops-lab/login-actions/authenticate > 302 localhost:5000/callback > 200 localhost:5000/
PASS: adminlab berhasil login lewat Keycloak
  role pada sesi aplikasi: ['admin', 'viewer']
PASS: adminlab GET /viewer menghasilkan HTTP 200 (diharapkan 200) -> {"message":"Role viewer diterima.","result":"PASS","user":"adminlab"}
PASS: adminlab GET /admin menghasilkan HTTP 200 (diharapkan 200) -> {"message":"Role admin diterima.","result":"PASS","user":"adminlab"}

# IAM-07: callback dengan state yang tidak cocok
PASS: callback dengan state acak (sesi login ada) ditolak HTTP 400 -> {"error":"oidc_request_rejected"}
PASS: setelah callback palsu, /viewer tetap meminta login (HTTP 302)
PASS: callback tanpa sesi login ditolak HTTP 400 -> {"error":"oidc_request_rejected"}

# IAM-14: logout lokal dibandingkan logout SSO
PASS: mahasiswa1 login awal berhasil
PASS: GET /logout (lokal) mengalihkan ke halaman utama (HTTP 302)
PASS: setelah logout lokal, /viewer meminta login lagi (HTTP 302)
  jejak login ulang: 302 localhost:5000/login > 302 keycloak.localhost:8080/realms/devsecops-lab/protocol/openid-connect/auth > 302 localhost:5000/callback > 200 localhost:5000/
PASS: login ulang setelah logout lokal berjalan otomatis tanpa form kredensial (sesi SSO Keycloak masih aktif)
  jejak /logout-sso: 302 localhost:5000/logout-sso > 200 keycloak.localhost:8080/realms/devsecops-lab/protocol/openid-connect/logout (halaman akhir HTTP 200)
  jejak konfirmasi logout: 302 POST keycloak.localhost:8080/realms/devsecops-lab/protocol/openid-connect/logout/logout-confirm > 302 localhost:5000/logged-out > 200 localhost:5000/ (halaman akhir HTTP 200)
PASS: logout SSO selesai dan kembali ke aplikasi (HTTP 200)
  jejak login setelah logout SSO: 302 localhost:5000/login > 200 keycloak.localhost:8080/realms/devsecops-lab/protocol/openid-connect/auth
PASS: setelah logout SSO, login meminta kredensial lagi (form Keycloak tampil)

Jumlah kegagalan: 0
```

## 8. Pengujian Negatif

`scripts/negative-tests.sh` dari cheatsheet menguji lima penolakan: akses tanpa sesi ke `/viewer` dan `/admin`, redirect URI penyerang, permintaan tanpa PKCE, dan Direct Access Grant. Pada run pertama satu asersi gagal: permintaan tanpa PKCE menghasilkan HTTP 302, sedangkan script mengharapkan 400.

```console
ilhamwidi@3123510601:~/docker-lab/bab-09$ ./scripts/negative-tests.sh | tee reports/negative-tests.txt
PASS: viewer tanpa sesi menghasilkan HTTP 302
PASS: admin tanpa sesi menghasilkan HTTP 302
PASS: redirect URI tidak terdaftar ditolak dengan HTTP 400.
FAIL: permintaan tanpa PKCE menghasilkan HTTP 302.
PASS: Direct Access Grant dinonaktifkan dan permintaan ditolak.
Jumlah kegagalan: 1
```

Perilaku Keycloak diperiksa langsung (nilai `state`, `iss`, dan parameter sesi pada URL disamarkan oleh `sed` agar ringkas; permintaan belum memuat kredensial). Tanpa `code_challenge`, Keycloak mengalihkan ke redirect URI terdaftar dengan `error=invalid_request` dan pesan `Missing parameter: code_challenge_method`. Metode `plain` ditolak dengan pesan metode tidak sesuai konfigurasi, sedangkan `S256` diterima (HTTP 200, halaman login). Jadi PKCE benar-benar diwajibkan; yang berbeda hanyalah bentuk penolakannya.

```console
ilhamwidi@3123510601:~/docker-lab/bab-09$ set -a; source .env; set +a
AUTH=http://keycloak.localhost:8080/realms/devsecops-lab/protocol/openid-connect/auth
uji() { curl -s -o /dev/null -D - --get "$AUTH" --data-urlencode "client_id=$FLASK_CLIENT_ID" --data-urlencode response_type=code --data-urlencode scope=openid --data-urlencode redirect_uri=http://localhost:5000/callback "$@" | tr -d '\r' | grep -iE '^(HTTP/|location:)' | sed -E 's/(state|iss|session_state|client_data|tab_id|execution|session_code)=[^&]*/\1=<...>/g'; }
echo "== tanpa code_challenge"; uji
echo "== code_challenge_method=plain"; uji --data-urlencode code_challenge=AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA --data-urlencode code_challenge_method=plain
echo "== code_challenge_method=S256"; uji --data-urlencode code_challenge=AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA --data-urlencode code_challenge_method=S256
== tanpa code_challenge
HTTP/1.1 302 Found
Location: http://localhost:5000/callback?error=invalid_request&error_description=Missing+parameter%3A+code_challenge_method&iss=<...>
== code_challenge_method=plain
HTTP/1.1 302 Found
Location: http://localhost:5000/callback?error=invalid_request&error_description=Invalid+parameter%3A+code+challenge+method+is+not+matching+the+configured+one&iss=<...>
== code_challenge_method=S256
HTTP/1.1 200 OK
```

Bentuk itu sah menurut OAuth 2.0: kesalahan permintaan otorisasi selain masalah `redirect_uri` atau `client_id` dikembalikan ke redirect URI sebagai parameter `error` (RFC 6749 §4.1.2.1), sedangkan `redirect_uri` yang tidak terdaftar tidak dialihkan sama sekali dan menghasilkan HTTP 400 (terbukti oleh asersi redirect URI penyerang). RFC 7636 §4.4.1 mengatur respons galat otorisasi untuk `code_challenge` yang tidak dikirim. Asersi cheatsheet mengasumsikan HTTP 400, sehingga diperluas minimal: cabang 400 dipertahankan dan ditambah cabang HTTP 302 yang `Location`-nya memuat `error=invalid_request`.

```console
ilhamwidi@3123510601:~/docker-lab/bab-09$ diff -u --label negative-tests.sh.asli --label negative-tests.sh /mnt/lab-b89/bab-9/scripts/negative-tests.sh scripts/negative-tests.sh
--- negative-tests.sh.asli
+++ negative-tests.sh
@@ -45,16 +45,21 @@
   failures=$((failures + 1))
 fi

-missing_pkce_status="$(curl --silent --output reports/missing-pkce.html \
-  --write-out '%{http_code}' \
+missing_pkce_result="$(curl --silent --output reports/missing-pkce.html \
+  --write-out '%{http_code} %{redirect_url}' \
   --get 'http://keycloak.localhost:8080/realms/devsecops-lab/protocol/openid-connect/auth' \
   --data-urlencode "client_id=${FLASK_CLIENT_ID}" \
   --data-urlencode 'response_type=code' \
   --data-urlencode 'scope=openid' \
   --data-urlencode 'redirect_uri=http://localhost:5000/callback')"

+missing_pkce_status="${missing_pkce_result%% *}"
+missing_pkce_location="${missing_pkce_result#* }"
+
 if [[ "$missing_pkce_status" == "400" ]]; then
   echo "PASS: permintaan tanpa PKCE ditolak dengan HTTP 400."
+elif [[ "$missing_pkce_status" == "302" && "$missing_pkce_location" == *"error=invalid_request"* ]]; then
+  echo "PASS: permintaan tanpa PKCE ditolak (HTTP 302 dengan error=invalid_request pada redirect)."
 else
   echo "FAIL: permintaan tanpa PKCE menghasilkan HTTP ${missing_pkce_status}." >&2
   failures=$((failures + 1))
ilhamwidi@3123510601:~/docker-lab/bab-09$ bash -n scripts/negative-tests.sh && echo "sintaks bash valid"
sintaks bash valid
ilhamwidi@3123510601:~/docker-lab/bab-09$ ./scripts/validate-lab.sh
PASS: JSON realm dan kebijakan OIDC/RBAC valid.
PASS: validasi statis selesai.
```

Asersi hasil perubahan lebih longgar daripada pemeriksaan manual di atas, karena hanya memeriksa `error=invalid_request` dan bukan `error_description`; alasan spesifiknya dibuktikan oleh pemeriksaan manual. Setelah perubahan, kelima uji lulus:

```console
ilhamwidi@3123510601:~/docker-lab/bab-09$ ./scripts/negative-tests.sh | tee reports/negative-tests.txt
PASS: viewer tanpa sesi menghasilkan HTTP 302
PASS: admin tanpa sesi menghasilkan HTTP 302
PASS: redirect URI tidak terdaftar ditolak dengan HTTP 400.
PASS: permintaan tanpa PKCE ditolak (HTTP 302 dengan error=invalid_request pada redirect).
PASS: Direct Access Grant dinonaktifkan dan permintaan ditolak.
Jumlah kegagalan: 0
```

![Uji negatif (5 PASS, 0 gagal) dan uji alur OIDC (seluruh asersi PASS)](img/07-uji-otomatis.png)

Pada tangkapan layar, keluaran `uji-oidc.py` disaring dengan `grep` ke baris `PASS`, `FAIL`, judul bagian, dan jumlah kegagalan; isi lengkapnya ada pada transkrip bagian 7.5.

## 9. Pengujian di Browser (Firefox)

Alur yang sama diuji secara manual di Firefox pada VM. Tautan **Login** pada `http://localhost:5000/` mengalihkan ke Keycloak di `keycloak.localhost:8080` (parameter `client_id=flask-app` dan `redirect_uri=http://localhost:5000/callback` terlihat pada URL; kolom password tersamar).

![Halaman login Keycloak untuk realm devsecops-lab, pengguna mahasiswa1](img/02-login-keycloak.png)

Setelah login, aplikasi menampilkan identitas tervalidasi `mahasiswa1` dengan role `viewer`.

![Identitas tervalidasi mahasiswa1 dengan role viewer](img/03-identitas-mahasiswa1.png)

`/viewer` menghasilkan HTTP 200 untuk `mahasiswa1` (panel Network). Baris `favicon.ico` berstatus `NS_BINDING_ABORTED` adalah permintaan ikon tab otomatis dari browser dan tidak terkait pengujian.

![/viewer untuk mahasiswa1: HTTP 200, Role viewer diterima](img/04-viewer-200.png)

`/admin` untuk `mahasiswa1` ditolak dengan HTTP 403 dan `required_role: admin`.

![/admin untuk mahasiswa1: HTTP 403 forbidden](img/05-admin-403.png)

Pada sesi terpisah, `adminlab` (role `viewer` dan `admin`) mengakses `/admin` dengan HTTP 200.

![/admin untuk adminlab: HTTP 200, Role admin diterima](img/06-admin-adminlab-200.png)

## 10. Hardening Runtime dan Persistensi

Kontrol hardening pada container aplikasi diperiksa dari dalam dan dari konfigurasi Docker: UID non-root, root filesystem *read-only* dengan `/tmp` tmpfs yang masih dapat ditulis, seluruh capability dibuang (`CapEff` nol), `no-new-privileges` aktif, serta batas proses dan memori. Database memuat dua realm (`master` dan `devsecops-lab`).

```console
ilhamwidi@3123510601:~/docker-lab/bab-09$ docker compose exec app id
uid=10001(appuser) gid=10001(appgroup) groups=10001(appgroup)
ilhamwidi@3123510601:~/docker-lab/bab-09$ docker inspect devsecops-bab09-app-1 --format 'ReadOnly={{.HostConfig.ReadonlyRootfs}} CapDrop={{json .HostConfig.CapDrop}} Pids={{.HostConfig.PidsLimit}} Memory={{.HostConfig.Memory}}'
ReadOnly=true CapDrop=["ALL"] Pids=100 Memory=268435456
ilhamwidi@3123510601:~/docker-lab/bab-09$ docker compose exec app sh -c 'touch /should-fail'
touch: cannot touch '/should-fail': Read-only file system
ilhamwidi@3123510601:~/docker-lab/bab-09$ docker compose exec app sh -c 'touch /tmp/allowed && test -f /tmp/allowed'; echo "exit=$?"
exit=0
ilhamwidi@3123510601:~/docker-lab/bab-09$ docker compose exec app sh -c 'grep -E "^(Uid|CapEff|NoNewPrivs)" /proc/self/status'
Uid:	10001	10001	10001	10001
CapEff:	0000000000000000
NoNewPrivs:	1
ilhamwidi@3123510601:~/docker-lab/bab-09$ docker compose exec db psql -U keycloak -d keycloak -c 'SELECT COUNT(*) AS realm_count FROM realm;'
 realm_count
-------------
           2
(1 row)
```

![Hardening aplikasi: uid 10001, ReadOnly, CapDrop ALL, batas pids dan memori, CapEff nol, NoNewPrivs 1, realm_count 2](img/08-hardening.png)

Persistensi diuji dengan `restart keycloak`. `curl` yang dijalankan segera setelah restart gagal dengan `(56) Connection reset by peer` karena Keycloak belum siap, sehingga ditambahkan penantian readiness. Setelah siap, realm `devsecops-lab` tersedia dan jumlah realm di database tetap 2, artinya state tersimpan pada volume database dan tidak bergantung pada impor ulang.

```console
ilhamwidi@3123510601:~/docker-lab/bab-09$ docker compose restart keycloak
 Container devsecops-bab09-keycloak-1  Restarting
 Container devsecops-bab09-keycloak-1  Started
ilhamwidi@3123510601:~/docker-lab/bab-09$ curl --fail http://keycloak.localhost:8080/realms/devsecops-lab/.well-known/openid-configuration >/dev/null
curl: (56) Recv failure: Connection reset by peer
ilhamwidi@3123510601:~/docker-lab/bab-09$ timeout 300 bash -c 'until curl --fail --silent http://localhost:9000/health/ready >/dev/null; do sleep 3; done'; echo "readiness exit=$?"
readiness exit=0
ilhamwidi@3123510601:~/docker-lab/bab-09$ curl --fail --silent http://keycloak.localhost:8080/realms/devsecops-lab/.well-known/openid-configuration >/dev/null && echo "realm devsecops-lab tersedia setelah restart"
realm devsecops-lab tersedia setelah restart
ilhamwidi@3123510601:~/docker-lab/bab-09$ docker compose exec db psql -U keycloak -d keycloak -c 'SELECT COUNT(*) AS realm_count FROM realm;'
 realm_count
-------------
           2
(1 row)
```

## 11. Evidence, Konfigurasi Efektif, dan Jaringan

`collect-evidence.sh` menyimpan 12 berkas ke `reports/` dan manifest SHA-256-nya diverifikasi. Evidence kemudian dipindai: nilai keenam password/secret dari `.env` tidak ditemukan di berkas mana pun, dan pola JWT (`eyJ...`) juga tidak ada.

```console
ilhamwidi@3123510601:~/docker-lab/bab-09$ ./scripts/collect-evidence.sh
PASS: evidence tersimpan pada reports/. Tinjau ulang sebelum dibagikan.
ilhamwidi@3123510601:~/docker-lab/bab-09$ find reports -maxdepth 1 -type f -printf '%f\n' 2>/dev/null | sort
app-health.json
compose-images.txt
compose-no-interpolate.yaml
compose-ps.txt
direct-grant.json
invalid-redirect.html
keycloak-readiness.json
missing-pkce.html
negative-tests.txt
openid-configuration.json
service-logs.txt
source-sha256.txt
ilhamwidi@3123510601:~/docker-lab/bab-09$ sha256sum reports/* > reports-manifest-sha256.txt
ilhamwidi@3123510601:~/docker-lab/bab-09$ sha256sum --check --quiet reports-manifest-sha256.txt && echo "manifest cocok: $(wc -l < reports-manifest-sha256.txt) berkas"
manifest cocok: 12 berkas
ilhamwidi@3123510601:~/docker-lab/bab-09$ set -a; source .env; set +a
for k in POSTGRES_PASSWORD KC_BOOTSTRAP_ADMIN_PASSWORD FLASK_CLIENT_SECRET FLASK_SESSION_SECRET MAHASISWA_PASSWORD ADMINLAB_PASSWORD; do
  echo "$k: $(grep -rlF -- "${!k}" reports reports-manifest-sha256.txt | wc -l) berkas memuat nilai ini"
done
echo "pola JWT (eyJ...): $(grep -rlE 'eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}' reports | wc -l) berkas"
POSTGRES_PASSWORD: 0 berkas memuat nilai ini
KC_BOOTSTRAP_ADMIN_PASSWORD: 0 berkas memuat nilai ini
FLASK_CLIENT_SECRET: 0 berkas memuat nilai ini
FLASK_SESSION_SECRET: 0 berkas memuat nilai ini
MAHASISWA_PASSWORD: 0 berkas memuat nilai ini
ADMINLAB_PASSWORD: 0 berkas memuat nilai ini
pola JWT (eyJ...): 0 berkas
ilhamwidi@3123510601:~/docker-lab/bab-09$ cat reports/openid-configuration.json | jq -r "[.issuer, (.code_challenge_methods_supported | join(\",\"))] | @tsv"
http://keycloak.localhost:8080/realms/devsecops-lab	plain,S256
```

![Evidence: 12 berkas, manifest cocok, 0 berkas memuat nilai secret, 0 pola JWT](img/09-evidence.png)

Tangkapan layar adalah eksekusi ulang pemeriksaan yang sama di terminal grafis; pada eksekusi itu pemindaian secret hanya mencakup direktori `reports` (transkrip di atas juga memindai berkas manifest). Hasilnya sama, yaitu 0 berkas untuk setiap nilai.

Konfigurasi efektif dan jaringan: hanya `keycloak` (8080, 9000) dan `app` (5000) yang memiliki port host, semuanya pada `127.0.0.1`; `db` tidak memiliki port. Konfigurasi Compose tanpa interpolasi hanya memuat referensi `${VAR}`, bukan nilai. `db` hanya terhubung ke `iam-net` (internal), sedangkan `edge-net` (non-internal) dipakai `keycloak` dan `app`.

```console
ilhamwidi@3123510601:~/docker-lab/bab-09$ docker compose config --format json | jq -c '.services | to_entries[] | {layanan: .key, port: [.value.ports[]? | {host_ip, published, target}]}'
{"layanan":"app","port":[{"host_ip":"127.0.0.1","published":"5000","target":5000}]}
{"layanan":"db","port":[]}
{"layanan":"keycloak","port":[{"host_ip":"127.0.0.1","published":"8080","target":8080},{"host_ip":"127.0.0.1","published":"9000","target":9000}]}
ilhamwidi@3123510601:~/docker-lab/bab-09$ docker compose ps
NAME                         IMAGE                              COMMAND                  SERVICE    CREATED         STATUS                   PORTS
devsecops-bab09-app-1        devsecops-bab09-flask:1.0          "gunicorn --bind=0.0…"   app        3 minutes ago   Up 3 minutes (healthy)   127.0.0.1:5000->5000/tcp
devsecops-bab09-db-1         postgres:17.11-alpine3.24          "docker-entrypoint.s…"   db         3 minutes ago   Up 3 minutes (healthy)
devsecops-bab09-keycloak-1   quay.io/keycloak/keycloak:26.7.2   "/opt/keycloak/bin/k…"   keycloak   3 minutes ago   Up 14 seconds            127.0.0.1:8080->8080/tcp, 127.0.0.1:9000->9000/tcp, 8443/tcp
ilhamwidi@3123510601:~/docker-lab/bab-09$ ss -ltn | grep -E ':(8080|9000|5000|5432)\b'
LISTEN 0      4096       127.0.0.1:8080       0.0.0.0:*
LISTEN 0      4096       127.0.0.1:9000       0.0.0.0:*
LISTEN 0      4096       127.0.0.1:5000       0.0.0.0:*
ilhamwidi@3123510601:~/docker-lab/bab-09$ docker compose config --no-interpolate | grep -nE "SECRET|PASSWORD"
20:      FLASK_SESSION_SECRET: ${FLASK_SESSION_SECRET}
22:      OIDC_CLIENT_SECRET: ${FLASK_CLIENT_SECRET}
53:      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD:?POSTGRES_PASSWORD wajib diisi}
84:      ADMINLAB_PASSWORD: ${ADMINLAB_PASSWORD}
86:      FLASK_CLIENT_SECRET: ${FLASK_CLIENT_SECRET}
87:      KC_BOOTSTRAP_ADMIN_PASSWORD: ${KC_BOOTSTRAP_ADMIN_PASSWORD}
90:      KC_DB_PASSWORD: ${POSTGRES_PASSWORD}
96:      MAHASISWA_PASSWORD: ${MAHASISWA_PASSWORD}
ilhamwidi@3123510601:~/docker-lab/bab-09$ docker volume ls --filter name=devsecops-bab09
DRIVER    VOLUME NAME
local     devsecops-bab09_keycloak-db-data
ilhamwidi@3123510601:~/docker-lab/bab-09$ docker network ls --filter name=devsecops-bab09
NETWORK ID     NAME                       DRIVER    SCOPE
d21f559f9a46   devsecops-bab09_edge-net   bridge    local
36d9eed327b1   devsecops-bab09_iam-net    bridge    local
ilhamwidi@3123510601:~/docker-lab/bab-09$ docker network inspect devsecops-bab09_iam-net devsecops-bab09_edge-net --format '{{.Name}}: Internal={{.Internal}}'
devsecops-bab09_iam-net: Internal=true
devsecops-bab09_edge-net: Internal=false
ilhamwidi@3123510601:~/docker-lab/bab-09$ docker inspect devsecops-bab09-db-1 --format 'db terhubung ke: {{range $k, $v := .NetworkSettings.Networks}}{{$k}} {{end}}'
db terhubung ke: devsecops-bab09_iam-net
```

Konfigurasi di sisi Keycloak dibaca kembali lewat Admin API (nilai secret tidak dicetak; hanya keberadaannya). Hasilnya konsisten dengan JSON realm: client *confidential* dengan Authorization Code saja, Direct Access Grant mati, redirect URI eksak, PKCE `S256`, role `viewer` dan `admin`, serta kebijakan *brute-force detection* dan masa berlaku token.

```console
ilhamwidi@3123510601:~/docker-lab/bab-09$ set -a; source .env; set +a
TOKEN=$(curl -s --data-urlencode grant_type=password --data-urlencode client_id=admin-cli --data-urlencode "username=$KC_BOOTSTRAP_ADMIN_USERNAME" --data-urlencode "password=$KC_BOOTSTRAP_ADMIN_PASSWORD" http://keycloak.localhost:8080/realms/master/protocol/openid-connect/token | jq -r .access_token)
API=http://keycloak.localhost:8080/admin/realms/devsecops-lab
echo "panjang token admin: ${#TOKEN} karakter (nilai tidak ditampilkan)"
panjang token admin: 762 karakter (nilai tidak ditampilkan)
ilhamwidi@3123510601:~/docker-lab/bab-09$ curl -s -H "Authorization: Bearer $TOKEN" "$API/clients?clientId=$FLASK_CLIENT_ID" | jq '.[0] | {clientId, publicClient, standardFlowEnabled, implicitFlowEnabled, directAccessGrantsEnabled, serviceAccountsEnabled, fullScopeAllowed, redirectUris, pkce: .attributes["pkce.code.challenge.method"], secret_dikembalikan: has("secret")}'
{
  "clientId": "flask-app",
  "publicClient": false,
  "standardFlowEnabled": true,
  "implicitFlowEnabled": false,
  "directAccessGrantsEnabled": false,
  "serviceAccountsEnabled": false,
  "fullScopeAllowed": false,
  "redirectUris": [
    "http://localhost:5000/callback"
  ],
  "pkce": "S256",
  "secret_dikembalikan": true
}
ilhamwidi@3123510601:~/docker-lab/bab-09$ curl -s -H "Authorization: Bearer $TOKEN" "$API/roles" | jq -c 'map(.name) | sort'
["admin","default-roles-devsecops-lab","offline_access","uma_authorization","viewer"]
ilhamwidi@3123510601:~/docker-lab/bab-09$ for u in mahasiswa1 adminlab; do
  id=$(curl -s -H "Authorization: Bearer $TOKEN" "$API/users?username=$u&exact=true" | jq -r '.[0].id')
  printf '%s -> ' "$u"; curl -s -H "Authorization: Bearer $TOKEN" "$API/users/$id/role-mappings/realm" | jq -c 'map(.name) | sort'
done
mahasiswa1 -> ["viewer"]
adminlab -> ["admin","viewer"]
ilhamwidi@3123510601:~/docker-lab/bab-09$ curl -s -H "Authorization: Bearer $TOKEN" "$API" | jq '{realm, bruteForceProtected, accessTokenLifespan, ssoSessionIdleTimeout, ssoSessionMaxLifespan, registrationAllowed}'
{
  "realm": "devsecops-lab",
  "bruteForceProtected": true,
  "accessTokenLifespan": 300,
  "ssoSessionIdleTimeout": 900,
  "ssoSessionMaxLifespan": 28800,
  "registrationAllowed": false
}
ilhamwidi@3123510601:~/docker-lab/bab-09$ docker compose exec db postgres --version
postgres (PostgreSQL) 17.11
ilhamwidi@3123510601:~/docker-lab/bab-09$ docker compose exec app python -c "import flask, authlib, requests; print(\"Flask\", flask.__version__, \"| Authlib\", authlib.__version__, \"| requests\", requests.__version__)"
<string>:1: DeprecationWarning: The '__version__' attribute is deprecated and will be removed in Flask 3.2. Use feature detection or 'importlib.metadata.version("flask")' instead.
Flask 3.1.3 | Authlib 1.7.2 | requests 2.34.2
```

Penolakan Direct Access Grant terlihat dari isi `reports/direct-grant.json`, yaitu jawaban token endpoint atas permintaan password grant dengan user yang tidak ada:

```console
ilhamwidi@3123510601:~/docker-lab/bab-09$ cat reports/direct-grant.json; echo
{"error":"unauthorized_client","error_description":"Client not allowed for direct access grants"}
```

## 12. Tabel Verifikasi PASS/FAIL

Tabel mengikuti 14 kontrol (IAM-01 sampai IAM-14) pada cheatsheet Bab 9. Seluruh hasil berasal dari run bersih setelah perbaikan; run yang gagal didokumentasikan pada bagian 4, 7, dan 8.

| ID | Kontrol | Hasil | Bukti |
|---|---|---|---|
| IAM-01 | PostgreSQL tidak memiliki port host | PASS | `db` tanpa port pada konfigurasi efektif; tidak ada listener 5432; `db` hanya di `iam-net` (bagian 11) |
| IAM-02 | Keycloak dan app hanya pada loopback | PASS | Host IP `127.0.0.1` untuk 5000, 8080, 9000; `ss` menampilkan listener `127.0.0.1` saja (bagian 6 dan 11) |
| IAM-03 | Realm dapat direproduksi (teks cheatsheet: "direlingkungan produksi", dibaca sebagai "direproduksi"; ini tafsiran) | PASS | Realm `devsecops-lab` diimpor dari JSON pada database kosong setiap kali volume dihapus (log impor pada bagian 4.1 dan 7.4); `realm_count` 2 (bagian 10) |
| IAM-04 | Redirect URI eksak | PASS | `redirect_uri` penyerang ditolak HTTP 400; satu redirect URI terdaftar tanpa wildcard (bagian 8 dan 11) |
| IAM-05 | PKCE S256 diwajibkan | PASS (catatan) | Tanpa challenge dan metode `plain` ditolak, `S256` diterima; atribut client `S256`. Bentuk penolakan HTTP 302 dengan `error=invalid_request`, bukan 400 (bagian 8) |
| IAM-06 | Direct Access Grant dimatikan | PASS | `directAccessGrantsEnabled=false`; permintaan password grant ditolak `unauthorized_client` (bagian 8 dan 11) |
| IAM-07 | State/nonce diverifikasi | PASS (state); nonce tidak diuji saat runtime | Callback dengan `state` acak dan tanpa sesi ditolak HTTP 400 dan `/viewer` tetap meminta login (bagian 7.5). Nonce dibuat dan divalidasi oleh Authlib berdasarkan pembacaan kode; **This needs verification.** secara runtime |
| IAM-08 | Viewer berhak membaca | PASS | `mahasiswa1` `/viewer` HTTP 200 (bagian 7.5 dan 9) |
| IAM-09 | Viewer tidak menjadi admin | PASS | `mahasiswa1` `/admin` HTTP 403 (bagian 7.5 dan 9) |
| IAM-10 | Admin aplikasi memperoleh akses minimum | PASS | `adminlab` `/viewer` dan `/admin` HTTP 200 (bagian 7.5 dan 9) |
| IAM-11 | Token tidak menjadi evidence | PASS | 0 berkas evidence memuat nilai keenam secret atau pola JWT; script uji tidak mencetak token, kode, atau cookie (bagian 7.1 dan 11) |
| IAM-12 | Aplikasi diperkeras | PASS | UID 10001, `ReadOnly=true`, `CapDrop=["ALL"]`, `Pids=100`, memori 256 MiB, tulis ke `/` ditolak, `CapEff` nol, `NoNewPrivs` 1 (bagian 10) |
| IAM-13 | State persisten | PASS | Setelah `restart keycloak`, realm tersedia dan `realm_count` tetap 2 (bagian 10) |
| IAM-14 | Logout dipahami secara tepat | PASS | Logout lokal menghapus sesi aplikasi, tetapi login ulang berjalan otomatis tanpa form (sesi SSO Keycloak masih aktif); logout SSO mengakhiri sesi Keycloak sehingga form login muncul lagi (bagian 7.5) |

Daftar periksa pada modul (`bab-09.md`):

- [x] Keycloak dan PostgreSQL berjalan dengan volume persisten (bagian 6, 10, 11).
- [x] Realm, client, user, dan role berhasil dibuat lewat impor realm (bagian 4.1, 7.4, 11).
- [x] Aplikasi dapat redirect ke Keycloak dan menerima callback (bagian 7 dan 9).
- [x] JWT divalidasi dan role dapat dibaca. Validasi ID token dilakukan oleh Authlib pada saat callback; login yang berhasil membuktikan token lolos validasi. Uji token yang dimodifikasi (Latihan Mandiri 5) tidak dilakukan.
- [x] Endpoint admin ditolak untuk user tanpa role admin (bagian 7.5 dan 9).

## 13. Cleanup

Cleanup penuh menghapus container, jaringan, volume (termasuk realm yang diimpor), dan image aplikasi lokal. Berkas `.env` berisi kredensial lab dan tidak diikutsertakan dalam repositori (`.gitignore` mengabaikannya). Berkas itu masih ada di VM praktikum karena `docker compose down` tidak menghapusnya; berkas ini perlu dihapus, atau VM dimusnahkan, setelah laporan selesai.

```console
ilhamwidi@3123510601:~/docker-lab/bab-09$ docker compose down --volumes --remove-orphans
 Container devsecops-bab09-app-1  Stopping
 Container devsecops-bab09-app-1  Stopped
 Container devsecops-bab09-app-1  Removing
 Container devsecops-bab09-app-1  Removed
 Container devsecops-bab09-keycloak-1  Stopping
 Container devsecops-bab09-keycloak-1  Stopped
 Container devsecops-bab09-keycloak-1  Removing
 Container devsecops-bab09-keycloak-1  Removed
 Container devsecops-bab09-db-1  Stopping
 Container devsecops-bab09-db-1  Stopped
 Container devsecops-bab09-db-1  Removing
 Container devsecops-bab09-db-1  Removed
 Volume devsecops-bab09_keycloak-db-data  Removing
 Network devsecops-bab09_edge-net  Removing
 Network devsecops-bab09_iam-net  Removing
 Volume devsecops-bab09_keycloak-db-data  Removed
 Network devsecops-bab09_edge-net  Removed
 Network devsecops-bab09_iam-net  Removed
ilhamwidi@3123510601:~/docker-lab/bab-09$ docker image rm devsecops-bab09-flask:1.0
Untagged: devsecops-bab09-flask:1.0
Deleted: sha256:867ae6307c1f87375527be74698f6a4be143f275c15bc60e612bf60b8e330a6f
ilhamwidi@3123510601:~/docker-lab/bab-09$ docker compose ps --all
NAME      IMAGE     COMMAND   SERVICE   CREATED   STATUS    PORTS
ilhamwidi@3123510601:~/docker-lab/bab-09$ docker volume ls --filter name=devsecops-bab09
DRIVER    VOLUME NAME
ilhamwidi@3123510601:~/docker-lab/bab-09$ docker network ls --filter name=devsecops-bab09
NETWORK ID   NAME      DRIVER    SCOPE
ilhamwidi@3123510601:~/docker-lab/bab-09$ docker image ls --filter reference="devsecops-bab09*"
REPOSITORY   TAG       IMAGE ID   CREATED   SIZE
ilhamwidi@3123510601:~/docker-lab/bab-09$ docker system df
TYPE            TOTAL     ACTIVE    SIZE      RECLAIMABLE
Images          29        1         4.346GB   4.346GB (99%)
Containers      1         0         0B        0B
Local Volumes   9         0         376MB     376MB (100%)
Build Cache     69        0         171.8MB   171.8MB
```

## 14. Perubahan terhadap Cheatsheet dan Hal yang Perlu Diverifikasi

### 14.1 Perubahan berkas

Perbandingan seluruh direktori lab dengan salinan asli cheatsheet menunjukkan hanya empat berkas yang berbeda; sisanya adalah berkas hasil proses (`.env`, `reports/`, `extra/`, manifest evidence); `__pycache__` hasil `py_compile` dikecualikan. Isi masing-masing perubahan diperlihatkan sebagai `diff` pada bagian yang tertera.

```console
ilhamwidi@3123510601:~/docker-lab/bab-09$ diff -rq /mnt/lab-b89/bab-9 . --exclude=__pycache__
Files /mnt/lab-b89/bab-9/app/requirements.txt and ./app/requirements.txt differ
Files /mnt/lab-b89/bab-9/compose.yaml and ./compose.yaml differ
Only in .: .env
Only in .: extra
Files /mnt/lab-b89/bab-9/realm/devsecops-lab-realm.json and ./realm/devsecops-lab-realm.json differ
Only in .: reports
Only in .: reports-manifest-sha256.txt
Files /mnt/lab-b89/bab-9/scripts/negative-tests.sh and ./scripts/negative-tests.sh differ
```

| Kode | Berkas | Perubahan | Alasan dan bukti |
|---|---|---|---|
| D1 | `app/requirements.txt` | Menambahkan `requests==2.34.2` | Authlib 1.7.2 mengimpor `requests` tetapi tidak menariknya; aplikasi *crash loop* (bagian 4.2) |
| D2 | `compose.yaml` | Menambahkan jaringan non-internal `edge-net` untuk `keycloak` dan `app` | Docker Engine 26.1.5 tidak memasang publish port pada jaringan `internal: true` (bagian 4.3 dan 4.4) |
| D3 | `realm/devsecops-lab-realm.json` | Menambahkan mapper client `realm-roles-di-id-token` | ID token tidak membawa `realm_access` sehingga RBAC menolak semua (bagian 7.3 dan 7.4) |
| D4 | `scripts/negative-tests.sh` | Asersi PKCE menerima HTTP 302 dengan `error=invalid_request` | Keycloak menolak lewat redirect, bukan HTTP 400 (bagian 8) |
| D5 | (tanpa perubahan berkas) | `docker compose pull --ignore-buildable` | Image `app` dibangun lokal sehingga `pull` biasa mengeluh (bagian 4.2) |

Tambahan di luar cheatsheet: skrip `extra/uji-oidc.py` (Lampiran), dan satu entri `/etc/hosts` yang ditambahkan lalu dihapus (bagian 5). Hash SHA-256 skrip pada VM adalah `f3936ff934153fb5b2e4ef2b41d3038a9c0b8e6f01a06138c8403cc68d56dce4`, sama dengan berkas pada Lampiran.

```console
ilhamwidi@3123510601:~/docker-lab/bab-09$ sha256sum extra/uji-oidc.py
f3936ff934153fb5b2e4ef2b41d3038a9c0b8e6f01a06138c8403cc68d56dce4  extra/uji-oidc.py
```

Temuan untuk perbaikan cheatsheet: D1–D4 di atas, ditambah teks IAM-03 yang janggal ("direlingkungan produksi").

### 14.2 Hal yang perlu diverifikasi

- **This needs verification.** Versi dan perilaku yang diamati berlaku untuk snapshot 8 Desember 2026 (Keycloak 26.7.2, Authlib 1.7.2, Docker Engine 26.1.5, Compose 2.26.1). Versi dan tag image dapat berubah; periksa ulang sebelum dipakai pada tanggal lain.
- **This needs verification.** Perilaku publish port pada jaringan `internal: true` hanya diamati pada Docker Engine 26.1.5. Docker Desktop atau versi Engine lain belum diuji.
- **This needs verification.** Pemetaan role ke ID token lewat mapper tingkat client hanya diuji pada Keycloak 26.7.2; perilaku scope bawaan `roles` pada versi lain tidak diperiksa.
- **This needs verification.** Validasi `nonce` oleh Authlib hanya berdasarkan pembacaan kode, tidak diuji pada runtime; validasi `state` sudah diuji (HTTP 400).
- Resolusi `*.localhost` pada VM ini bergantung pada `nss-myhostname`. Pada Windows atau macOS entri hosts seperti pada cheatsheet mungkin diperlukan; **This needs verification.**
- Image `postgres`, `keycloak`, dan image aplikasi tidak dipindai Trivy pada bab ini, sehingga status CVE-nya tidak diketahui.

## 15. Jawaban Evaluasi dan Latihan Mandiri

| Pertanyaan Evaluasi | Jawaban Analisis |
|---|---|
| 1. Apa perbedaan autentikasi dan otorisasi? | Autentikasi membuktikan identitas ("siapa"); otorisasi menentukan hak akses ("boleh apa"). Pada lab, login `mahasiswa1` di Keycloak adalah autentikasi (ID token tervalidasi), sedangkan `require_role` pada `/viewer` dan `/admin` adalah otorisasi. Keduanya terpisah: `mahasiswa1` sukses login tetapi `/admin` HTTP 403, sedangkan `adminlab` HTTP 200. Kegagalan awal (bagian 7.2) membuktikannya: login berhasil, role kosong, semua endpoint ditolak. |
| 2. Mengapa Authorization Code Flow lebih aman daripada meminta password langsung ke aplikasi? | Password hanya diketik di halaman Keycloak. Aplikasi menerima kode sekali pakai lewat redirect ke URI terdaftar, lalu menukarnya di back channel dengan autentikasi client (`client_secret_basic`) dan PKCE `S256`. Aplikasi yang bocor tidak membocorkan password, kebijakan password, deteksi brute-force (`bruteForceProtected`), dan MFA terpusat di IdP, dan kode yang dicegat tidak berguna tanpa `code_verifier`. Password grant dimatikan pada lab (`unauthorized_client`, bagian 11), sejalan dengan RFC 9700 yang melarang penggunaannya. |
| 3. Apa yang harus dicek ketika memvalidasi JWT? | (1) Signature dengan kunci publik dari JWKS issuer dan algoritma yang diizinkan (bukan `none`); (2) `iss` sama dengan issuer tepercaya (di lab `http://keycloak.localhost:8080/realms/devsecops-lab`, karena itu `KC_HOSTNAME` dan `OIDC_ISSUER` harus konsisten); (3) `aud`/`azp` memuat client ID aplikasi; (4) `exp` dan `nbf`/`iat` dengan toleransi selisih jam; (5) `nonce` (ID token) dan `state` (callback). Keputusan akses hanya memakai klaim dari token yang lolos semua pemeriksaan itu, bukan hasil dekode saja. Pada lab, Authlib memvalidasi ID token saat callback dan callback dengan `state` acak ditolak HTTP 400. |
| 4. Bagaimana SSO mengurangi beban user tetapi juga menambah risiko konsentrasi identitas? | User cukup login sekali untuk banyak aplikasi (sesi SSO idle 900 detik, maksimum 28800 detik); pada lab, setelah logout lokal, login ulang berjalan otomatis tanpa form. Risikonya, IdP menjadi titik kegagalan tunggal (Keycloak mati berarti tidak ada yang bisa login) dan titik kompromi tunggal (satu akun admin realm atau satu sesi yang dicuri membuka banyak aplikasi). Mitigasi: MFA, brute-force protection (aktif pada lab), masa sesi pendek, minimal dua instance, backup yang teruji, hak admin realm minimal, dan audit log. Lab ini satu instance `start-dev`. |
| 5. Apa strategi logout yang benar pada aplikasi berbasis token? | Logout punya tiga lapisan: sesi aplikasi (`session.clear()`), sesi SSO di IdP, dan token yang sudah terbit (access token tetap berlaku sampai `exp` bila tidak ada introspection atau revocation). Strategi: logout aplikasi digabung dengan RP-Initiated Logout ke IdP (`id_token_hint` dan `post_logout_redirect_uri` terdaftar; pada lab tanpa `id_token_hint` Keycloak menampilkan halaman konfirmasi), access token berumur pendek (300 detik), refresh token dicabut saat logout, dan introspection atau daftar revocation untuk API sensitif. Pada lab, logout lokal tidak mengakhiri sesi SSO, dan hanya `/logout-sso` yang memunculkan form login lagi (IAM-14). Back-channel logout untuk banyak aplikasi tidak diuji. |

## 16. Laporan Analisis Wajib

- **Masalah & Diagnosis:** Masalah utama adalah RBAC menolak semua permintaan walaupun login berhasil. Uji otomatis pertama menunjukkan role pada sesi kosong dan `/viewer` ditolak (HTTP 403) untuk kedua akun. Diagnosis dilakukan bertahap untuk memisahkan penyebab: (1) kode aplikasi membaca role dari klaim ID token; (2) Admin API (`evaluate-scopes`) memperlihatkan `realm_access` hanya ada di access token dan bernilai `null` pada ID token dan userinfo; (3) mapper `realm roles` pada scope `roles` hanya mengaktifkan klaim access token, dan client tidak memiliki mapper sendiri. Perbaikannya berupa mapper tingkat client untuk ID token pada JSON realm, lalu impor ulang dari database kosong (impor hanya berjalan sekali), dan uji ulang menghasilkan seluruh asersi PASS. Dua masalah lain didiagnosis dengan cara serupa (membaca log, lalu mereproduksi di luar Compose): `ModuleNotFoundError: requests` pada aplikasi dan port yang tidak terpublikasi pada jaringan `internal: true` (bagian 4).
- **Risiko Keamanan/Operasional:**
  - `start-dev` dan HTTP: token, cookie sesi, dan kredensial lewat HTTP tanpa TLS (hanya pada loopback), `SESSION_COOKIE_SECURE=False`, dan Keycloak sendiri memperingatkan mode ini tidak untuk produksi.
  - Konsentrasi identitas: satu instance Keycloak dan satu database pada satu host menjadi titik kegagalan dan titik kompromi tunggal untuk semua aplikasi.
  - `edge-net` memberi `keycloak` dan `app` jalur keluar ke luar Docker, yang sebelumnya diblokir oleh `internal: true`; ini membuka kemungkinan eksfiltrasi data atau SSRF dari container yang terkompromi. Pembatasan egress memerlukan kontrol di host atau platform.
  - Daftar role disalin ke sesi Flask saat callback dan tidak diperiksa ulang, sehingga pencabutan role di Keycloak baru berlaku setelah login berikutnya (dari pembacaan kode, tidak diuji).
  - RBAC memakai klaim ID token di sisi aplikasi web. Bila ada API atau resource server terpisah, server itu wajib memvalidasi access token sendiri (signature, issuer, audience, expiry).
  - Logout SSO tanpa `id_token_hint` memunculkan halaman konfirmasi, dan logout lokal tidak mencabut sesi SSO maupun token yang sudah terbit.
  - Port 8080 dan 9000 Keycloak dapat dijangkau semua proses lokal di host, termasuk Admin Console; akun admin sementara hasil bootstrap masih aktif.
  - Image dasar tidak dipindai dan dependensi tidak dikunci dengan hash.
- **Rekomendasi Production:**
  - Jalankan Keycloak dengan `start` (bukan `start-dev`) di belakang reverse proxy TLS dengan hostname tetap, cookie `Secure`, dan HSTS; aktifkan TLS ke database.
  - Pindahkan secret ke secret manager dan rotasi berkala; buat admin permanen ber-MFA lalu nonaktifkan akun bootstrap.
  - Jalankan minimal dua instance Keycloak dengan database yang tersedia tinggi, backup terenkripsi, dan uji restore yang kompatibel versi (impor realm bukan pengganti backup); pantau metrik dan health.
  - Pakai token berumur pendek dengan rotasi refresh token, introspection atau revocation untuk API sensitif, serta RP-Initiated Logout dengan `id_token_hint` dan back-channel logout untuk banyak aplikasi.
  - Ganti `edge-net` dengan reverse proxy atau ingress dan batasi egress `app` dan Keycloak ke tujuan yang diperlukan saja.
  - Pin image dengan digest, pindai dengan Trivy dan simpan SBOM (Bab 8), serta kunci dependensi dengan hash; deklarasikan `requests` secara eksplisit.
  - Jadikan `uji-oidc.py` dan `negative-tests.sh` bagian CI pada setiap perubahan realm, dan perketat asersi PKCE agar memeriksa `error_description`.
  - Bila ada resource server terpisah, terapkan RBAC di sana dengan validasi access token, dan petakan role lewat group agar mudah diaudit.

## Lampiran

[`lampiran/uji-oidc.py`](lampiran/uji-oidc.py) — skrip tambahan (bukan dari cheatsheet) yang menjalankan alur OIDC, RBAC, `state`, dan logout tanpa browser. Berkas ini identik dengan skrip yang dijalankan pada VM (hash pada bagian 14.1). Password dibaca dari `.env` pada saat dijalankan dan tidak ada di dalam berkas.
