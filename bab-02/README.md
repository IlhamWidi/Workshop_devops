# Laporan Praktikum Bab 2 — Konsep Container dan Instalasi Docker

| | |
|---|---|
| **Nama** | Ilham Widi Mahendra |
| **NRP** | 3126640023 |
| **Kelas** | D4 RPL-LJ IT B |
| **Institusi** | Politeknik Elektronika Negeri Surabaya |
| **Lingkungan** | VM VirtualBox Debian 13 (trixie), Docker Engine 26.1.5, Docker Compose 2.26.1 |
| **Tanggal eksekusi** | 29 November 2026 |
| **Modul** | [bab-02.md](https://github.com/ferryas-pens/devsecops/blob/main/bab-02.md) |

> Seluruh output adalah transkrip asli terminal VM. Baris progres unduhan/build dan meter progres `curl` dipangkas agar mudah dibaca; setiap pemangkasan progres ditandai.

## 1. Instalasi Docker Engine dan Verifikasi

Modul menginstal Docker CE dari repositori resmi Docker untuk Ubuntu. VM praktikum ini memakai Debian 13, dan Docker Engine dipasang dari repositori Debian (paket `docker.io`, `docker-compose`, `docker-buildx`). Akun praktikum sudah menjadi anggota grup `docker`. Berikut verifikasi paket, grup, `docker version`, dan `docker run hello-world`:

```console
ilhamwidi@3123510601:~$ mkdir -p ~/docker-lab/bab-2 && cd ~/docker-lab/bab-2
ilhamwidi@3123510601:~/docker-lab/bab-2$ dpkg-query -W -f='${Package} ${Version}\n' docker.io docker-compose docker-buildx containerd runc
containerd 1.7.24~ds1-6+deb13u1
docker-buildx 0.13.1+ds1-3
docker-compose 2.26.1-4
docker.io 26.1.5+dfsg1-9+deb13u1+b1
runc 1.1.15+ds1-2+b4
ilhamwidi@3123510601:~/docker-lab/bab-2$ id -nG
ilhamwidi adm sudo users docker systemd-journal
ilhamwidi@3123510601:~/docker-lab/bab-2$ docker version
Client:
 Version:           26.1.5+dfsg1
 API version:       1.45
 Go version:        go1.24.4
 Git commit:        a72d7cd
 Built:             Thu Aug 13 05:35:48 2026
 OS/Arch:           linux/amd64
 Context:           default

Server:
 Engine:
  Version:          26.1.5+dfsg1
  API version:      1.45 (minimum version 1.24)
  Go version:       go1.24.4
  Git commit:       411e817
  Built:            Thu Aug 13 05:35:48 2026
  OS/Arch:          linux/amd64
  Experimental:     false
 containerd:
  Version:          1.7.24~ds1
  GitCommit:        1.7.24~ds1-6+deb13u1
 runc:
  Version:          1.1.15+ds1
  GitCommit:        1.1.15+ds1-2+b4
 docker-init:
  Version:          0.19.0
  GitCommit:
ilhamwidi@3123510601:~/docker-lab/bab-2$ docker run hello-world
Unable to find image 'hello-world:latest' locally
latest: Pulling from library/hello-world
… [4 baris progres dipangkas] …
Digest: sha256:1e4c05b897a751332ce85c7e9449da2d93514ea2dea6dbb0e2753c9e949b2bfa
Status: Downloaded newer image for hello-world:latest

Hello from Docker!
This message shows that your installation appears to be working correctly.

To generate this message, Docker took the following steps:
 1. The Docker client contacted the Docker daemon.
 2. The Docker daemon pulled the "hello-world" image from the Docker Hub.
    (amd64)
 3. The Docker daemon created a new container from that image which runs the
    executable that produces the output you are currently reading.
 4. The Docker daemon streamed that output to the Docker client, which sent it
    to your terminal.

To try something more ambitious, you can run an Ubuntu container with:
 $ docker run -it ubuntu bash

Share images, automate workflows, and more with a free Docker ID:
 https://hub.docker.com/

For more examples and ideas, visit:
 https://docs.docker.com/get-started/
```

## 2. Container Nginx dan Ubuntu Interaktif

Pengujian *port publishing* (`-p`) pada Nginx dan mode interaktif (`-it`) pada base image Ubuntu. Percobaan pertama gagal karena port 8080 masih dipakai stack lain; diagnosis dan penanganannya dibahas di bagian 5.

```console
ilhamwidi@3123510601:~/docker-lab/bab-2$ docker pull nginx:1.26
1.26: Pulling from library/nginx
… [32 baris progres dipangkas] …
Digest: sha256:41b194461e4bae16f9b25d68b0976ed4735b89ca625c89aad88e1c1c3b7e8860
Status: Downloaded newer image for nginx:1.26
docker.io/library/nginx:1.26
ilhamwidi@3123510601:~/docker-lab/bab-2$ docker run -d --name web-public -p 8080:80 nginx:1.26
93885e71a80d26cda80785812f0bac711ec8a6ea2548b20d60118d175370b5f8
docker: Error response from daemon: driver failed programming external connectivity on endpoint web-public (81b6e76b5f83203cd3f5c29ac6c456cdc0c2eaaf83cba476720eb5a7cd174f7b): Error starting userland proxy: listen tcp4 0.0.0.0:8080: bind: address already in use.
ilhamwidi@3123510601:~/docker-lab/bab-2$ docker ps --filter publish=8080 --format "table {{.Names}}\t{{.Status}}\t{{.Ports}}"
NAMES                        STATUS                   PORTS
pmb-lab-registration-api-1   Up 6 minutes (healthy)   127.0.0.1:8080->8080/tcp, 8081/tcp
ilhamwidi@3123510601:~/docker-lab/bab-2$ ss -ltn "sport = :8080"
State  Recv-Q Send-Q Local Address:Port Peer Address:Port
LISTEN 0      4096       127.0.0.1:8080      0.0.0.0:*
ilhamwidi@3123510601:~/docker-lab/bab-2$ docker rm -f web-public
web-public
ilhamwidi@3123510601:~/docker-lab/bab-2$ cd ~/pmb-kerja && docker compose down && cd ~/docker-lab/bab-2
 Container pmb-lab-verification-worker-1  Stopping
 Container pmb-lab-registration-api-1  Stopping
 Container pmb-lab-registration-api-1  Stopped
 Container pmb-lab-registration-api-1  Removing
 Container pmb-lab-registration-api-1  Removed
 Container pmb-lab-auth-service-1  Stopping
 Container pmb-lab-auth-service-1  Stopped
 Container pmb-lab-auth-service-1  Removing
 Container pmb-lab-auth-service-1  Removed
 Container pmb-lab-verification-worker-1  Stopped
 Container pmb-lab-verification-worker-1  Removing
 Container pmb-lab-verification-worker-1  Removed
 Container pmb-lab-app-db-1  Stopping
 Container pmb-lab-fluent-bit-1  Stopping
 Container pmb-lab-app-db-1  Stopped
 Container pmb-lab-app-db-1  Removing
 Container pmb-lab-app-db-1  Removed
 Container pmb-lab-fluent-bit-1  Stopped
 Container pmb-lab-fluent-bit-1  Removing
 Container pmb-lab-fluent-bit-1  Removed
 Container pmb-lab-log-db-1  Stopping
 Container pmb-lab-log-db-1  Stopped
 Container pmb-lab-log-db-1  Removing
 Container pmb-lab-log-db-1  Removed
 Network pmb-lab_edge-net  Removing
 Network pmb-lab_app-net  Removing
 Network pmb-lab_logging-net  Removing
 Network pmb-lab_app-net  Removed
 Network pmb-lab_edge-net  Removed
 Network pmb-lab_logging-net  Removed
ilhamwidi@3123510601:~/docker-lab/bab-2$ docker run -d --name web-public -p 8080:80 nginx:1.26
633a2df977db811823ad46b4ed6b1f10b6d1b0e6fae3e2bc0315a84aa6ba6016
ilhamwidi@3123510601:~/docker-lab/bab-2$ docker ps
CONTAINER ID   IMAGE        COMMAND                  CREATED                  STATUS                  PORTS                                   NAMES
633a2df977db   nginx:1.26   "/docker-entrypoint.…"   Less than a second ago   Up Less than a second   0.0.0.0:8080->80/tcp, :::8080->80/tcp   web-public
ilhamwidi@3123510601:~/docker-lab/bab-2$ docker logs --tail 20 web-public
/docker-entrypoint.sh: /docker-entrypoint.d/ is not empty, will attempt to perform configuration
/docker-entrypoint.sh: Looking for shell scripts in /docker-entrypoint.d/
/docker-entrypoint.sh: Launching /docker-entrypoint.d/10-listen-on-ipv6-by-default.sh
10-listen-on-ipv6-by-default.sh: info: Getting the checksum of /etc/nginx/conf.d/default.conf
10-listen-on-ipv6-by-default.sh: info: Enabled listen on IPv6 in /etc/nginx/conf.d/default.conf
/docker-entrypoint.sh: Sourcing /docker-entrypoint.d/15-local-resolvers.envsh
/docker-entrypoint.sh: Launching /docker-entrypoint.d/20-envsubst-on-templates.sh
/docker-entrypoint.sh: Launching /docker-entrypoint.d/30-tune-worker-processes.sh
/docker-entrypoint.sh: Configuration complete; ready for start up
2026/11/29 12:55:46 [notice] 1#1: using the "epoll" event method
2026/11/29 12:55:46 [notice] 1#1: nginx/1.26.3
2026/11/29 12:55:46 [notice] 1#1: built by gcc 12.2.0 (Debian 12.2.0-14)
2026/11/29 12:55:46 [notice] 1#1: OS: Linux 6.12.73+deb13-amd64
2026/11/29 12:55:46 [notice] 1#1: getrlimit(RLIMIT_NOFILE): 1073741816:1073741816
2026/11/29 12:55:46 [notice] 1#1: start worker processes
2026/11/29 12:55:46 [notice] 1#1: start worker process 30
2026/11/29 12:55:46 [notice] 1#1: start worker process 31
2026/11/29 12:55:46 [notice] 1#1: start worker process 32
2026/11/29 12:55:46 [notice] 1#1: start worker process 33
ilhamwidi@3123510601:~/docker-lab/bab-2$ curl http://localhost:8080
<!DOCTYPE html>
<html>
<head>
<title>Welcome to nginx!</title>
<style>
html { color-scheme: light dark; }
body { width: 35em; margin: 0 auto;
font-family: Tahoma, Verdana, Arial, sans-serif; }
</style>
</head>
<body>
<h1>Welcome to nginx!</h1>
<p>If you see this page, the nginx web server is successfully installed and
working. Further configuration is required.</p>

<p>For online documentation and support please refer to
<a href="http://nginx.org/">nginx.org</a>.<br/>
Commercial support is available at
<a href="http://nginx.com/">nginx.com</a>.</p>

<p><em>Thank you for using nginx.</em></p>
</body>
</html>
```

```console
ilhamwidi@3123510601:~/docker-lab/bab-2$ docker pull ubuntu:22.04
22.04: Pulling from library/ubuntu
… [4 baris progres dipangkas] …
Digest: sha256:b000e69a50ff940390233025e7a337fb8469b509e2334fa4d018ac30f3e18cdb
Status: Downloaded newer image for ubuntu:22.04
docker.io/library/ubuntu:22.04
ilhamwidi@3123510601:~/docker-lab/bab-2$ docker run -it --name ubuntu-test ubuntu:22.04 /bin/bash
root@28bfa9f4558e:/# cat /etc/os-release
PRETTY_NAME="Ubuntu 22.04.5 LTS"
NAME="Ubuntu"
VERSION_ID="22.04"
VERSION="22.04.5 LTS (Jammy Jellyfish)"
VERSION_CODENAME=jammy
ID=ubuntu
ID_LIKE=debian
HOME_URL="https://www.ubuntu.com/"
SUPPORT_URL="https://help.ubuntu.com/"
BUG_REPORT_URL="https://bugs.launchpad.net/ubuntu/"
PRIVACY_POLICY_URL="https://www.ubuntu.com/legal/terms-and-policies/privacy-policy"
UBUNTU_CODENAME=jammy
root@28bfa9f4558e:/# exit
exit
ilhamwidi@3123510601:~/docker-lab/bab-2$ docker rm -f web-public ubuntu-test
web-public
ubuntu-test
```

## 3. Membangun Image Custom (Dockerfile)

Pembuatan custom image berbasis `nginx:1.26-alpine` dengan file statis kustom. Instruksi `COPY` memindahkan file lokal ke dalam *layer image* baru.

```console
ilhamwidi@3123510601:~/docker-lab/bab-2$ mkdir -p ~/docker-lab/custom-web && cd ~/docker-lab/custom-web
ilhamwidi@3123510601:~/docker-lab/custom-web$ cat index.html
<h1>Docker Lab PENS</h1>
<p>Container berhasil berjalan.</p>
ilhamwidi@3123510601:~/docker-lab/custom-web$ cat Dockerfile
FROM nginx:1.26-alpine
LABEL maintainer="admin@pens.ac.id"
COPY index.html /usr/share/nginx/html/index.html
EXPOSE 80
CMD ["nginx", "-g", "daemon off;"]
ilhamwidi@3123510601:~/docker-lab/custom-web$ docker build -t pens-web:1.0 .
#0 building with "default" instance using docker driver

#1 [internal] load build definition from Dockerfile
#1 transferring dockerfile: 192B done
#1 DONE 0.0s

#2 [internal] load metadata for docker.io/library/nginx:1.26-alpine
#2 DONE 2.9s

#3 [internal] load .dockerignore
#3 transferring context: 2B done
#3 DONE 0.0s

#4 [1/2] FROM docker.io/library/nginx:1.26-alpine@sha256:1eadbb07820339e8bbfed18c771691970baee292ec4ab2558f1453d26153e22d
#4 resolve docker.io/library/nginx:1.26-alpine@sha256:1eadbb07820339e8bbfed18c771691970baee292ec4ab2558f1453d26153e22d 0.1s done
#4 DONE 0.1s

#5 [internal] load build context
#5 transferring context: 98B done
#5 DONE 0.1s

#4 [1/2] FROM docker.io/library/nginx:1.26-alpine@sha256:1eadbb07820339e8bbfed18c771691970baee292ec4ab2558f1453d26153e22d
… [40 baris progres dipangkas] …
#4 DONE 4.7s

#6 [2/2] COPY index.html /usr/share/nginx/html/index.html
#6 DONE 0.2s

#7 exporting to image
#7 exporting layers 0.0s done
#7 writing image sha256:b47c675e430dcfcecc505b65905e0b82a97cef0ad3a340c77ceb7ba78dd91bf0 done
#7 naming to docker.io/library/pens-web:1.0 done
#7 DONE 0.1s
ilhamwidi@3123510601:~/docker-lab/custom-web$ docker run -d --name pens-app -p 9090:80 pens-web:1.0
73f59cd0cc9c66caaa1231bc8df49da6822d5e2a56be2988fed71bba00dcbeee
ilhamwidi@3123510601:~/docker-lab/custom-web$ curl http://localhost:9090
<h1>Docker Lab PENS</h1>
<p>Container berhasil berjalan.</p>
ilhamwidi@3123510601:~/docker-lab/custom-web$ docker image inspect -f "{{.RepoTags}} {{len .RootFS.Layers}} layer" nginx:1.26-alpine pens-web:1.0
[pens-web:1.0] 9 layer
Error response from daemon: No such image: nginx:1.26-alpine
ilhamwidi@3123510601:~/docker-lab/custom-web$ docker history pens-web:1.0
IMAGE          CREATED         CREATED BY                                      SIZE      COMMENT
b47c675e430d   1 second ago    CMD ["nginx" "-g" "daemon off;"]                0B        buildkit.dockerfile.v0
<missing>      1 second ago    EXPOSE map[80/tcp:{}]                           0B        buildkit.dockerfile.v0
<missing>      1 second ago    COPY index.html /usr/share/nginx/html/index.…   61B       buildkit.dockerfile.v0
<missing>      1 second ago    LABEL maintainer=admin@pens.ac.id               0B        buildkit.dockerfile.v0
<missing>      22 months ago   RUN /bin/sh -c set -x     && apkArch="$(cat …   35.4MB    buildkit.dockerfile.v0
<missing>      22 months ago   ENV NJS_RELEASE=1                               0B        buildkit.dockerfile.v0
<missing>      22 months ago   ENV NJS_VERSION=0.8.9                           0B        buildkit.dockerfile.v0
<missing>      22 months ago   CMD ["nginx" "-g" "daemon off;"]                0B        buildkit.dockerfile.v0
<missing>      22 months ago   STOPSIGNAL SIGQUIT                              0B        buildkit.dockerfile.v0
<missing>      22 months ago   EXPOSE map[80/tcp:{}]                           0B        buildkit.dockerfile.v0
<missing>      22 months ago   ENTRYPOINT ["/docker-entrypoint.sh"]            0B        buildkit.dockerfile.v0
<missing>      22 months ago   COPY 30-tune-worker-processes.sh /docker-ent…   4.62kB    buildkit.dockerfile.v0
<missing>      22 months ago   COPY 20-envsubst-on-templates.sh /docker-ent…   3.02kB    buildkit.dockerfile.v0
<missing>      22 months ago   COPY 15-local-resolvers.envsh /docker-entryp…   389B      buildkit.dockerfile.v0
<missing>      22 months ago   COPY 10-listen-on-ipv6-by-default.sh /docker…   2.12kB    buildkit.dockerfile.v0
<missing>      22 months ago   COPY docker-entrypoint.sh / # buildkit          1.62kB    buildkit.dockerfile.v0
<missing>      22 months ago   RUN /bin/sh -c set -x     && addgroup -g 101…   3.97MB    buildkit.dockerfile.v0
<missing>      22 months ago   ENV DYNPKG_RELEASE=2                            0B        buildkit.dockerfile.v0
<missing>      22 months ago   ENV PKG_RELEASE=1                               0B        buildkit.dockerfile.v0
<missing>      22 months ago   ENV NGINX_VERSION=1.26.3                        0B        buildkit.dockerfile.v0
<missing>      22 months ago   LABEL maintainer=NGINX Docker Maintainers <d…   0B        buildkit.dockerfile.v0
<missing>      22 months ago   CMD ["/bin/sh"]                                 0B        buildkit.dockerfile.v0
<missing>      22 months ago   ADD alpine-minirootfs-3.20.6-x86_64.tar.gz /…   7.8MB     buildkit.dockerfile.v0
ilhamwidi@3123510601:~/docker-lab/custom-web$ docker rm -f pens-app
pens-app
```

Perintah `docker image inspect` pada transkrip di atas gagal untuk `nginx:1.26-alpine` (`No such image`). Build memakai BuildKit, yang mengambil layer base image tetapi tidak menyimpannya sebagai image bertag. Setelah `docker pull nginx:1.26-alpine` (semua layer sudah ada di host, sehingga tidak ada yang diunduh ulang), perbandingan jumlah layer base image dan image custom:

```console
ilhamwidi@3123510601:~/docker-lab/custom-web$ docker pull nginx:1.26-alpine
1.26-alpine: Pulling from library/nginx
… [8 layer berstatus Already exists] …
Digest: sha256:1eadbb07820339e8bbfed18c771691970baee292ec4ab2558f1453d26153e22d
Status: Downloaded newer image for nginx:1.26-alpine
docker.io/library/nginx:1.26-alpine
ilhamwidi@3123510601:~/docker-lab/custom-web$ docker image inspect -f "{{.RepoTags}} {{len .RootFS.Layers}} layer" nginx:1.26-alpine pens-web:1.0
[nginx:1.26-alpine] 8 layer
[pens-web:1.0] 9 layer
```

## 4. Jawaban Evaluasi dan Latihan Mandiri

| Pertanyaan Evaluasi | Jawaban Analisis |
|---|---|
| 1. Mengapa penggunaan tag latest tidak dianjurkan untuk deployment yang harus reproducible? | Tag latest hanyalah pointer dinamis yang dapat berubah kapan saja. Penggunaannya menyebabkan hasil build tidak terprediksi dan tidak reproducible, karena isi *base image* bisa berubah drastis tanpa pemberitahuan, memicu inkompatibilitas aplikasi. Dianjurkan menggunakan tag spesifik atau *digest* SHA256. |
| 2. Jelaskan peran containerd dan runc dalam arsitektur Docker. | containerd bertugas mengelola siklus hidup (lifecycle) tingkat tinggi dari container (pull image, manajemen jaringan, storage). runc adalah low-level runtime yang berinteraksi langsung dengan kernel Linux untuk membentuk isolasi teknis (namespace dan cgroup) sesuai spesifikasi OCI (Open Container Initiative). |
| 3. Apa konsekuensi keamanan dari memasukkan user ke group docker? | Memberikan akses user ke dalam grup docker setara dengan memberikan hak akses administratif penuh (*root*) pada mesin host. User tersebut dapat mengeksekusi container yang di-mount dengan *root filesystem* host dan dengan mudah mem-bypass boundary keamanan sistem secara keseluruhan. |
| 4. Bandingkan layer image nginx:1.26-alpine dan image custom yang Anda buat. | Image nginx:1.26-alpine berisi layer-layer bawaan (OS minimalis Alpine + web server Nginx) yang bersifat *read-only*. Image custom pens-web:1.0 yang dibuat menambahkan layer baru di atas base image tersebut (melalui instruksi COPY file statis lokal) tanpa menyalin ulang atau memodifikasi base image yang ada di bawahnya. Hasil lab: `nginx:1.26-alpine` memiliki 8 layer dan `pens-web:1.0` 9 layer; `docker history` menunjukkan hanya `COPY` yang menambah isi (61 B), sedangkan `LABEL`, `EXPOSE`, dan `CMD` hanya mengubah metadata (0 B). |
| 5. Kapan sebaiknya memilih VM daripada container? | VM (Virtual Machine) dipilih ketika beban kerja memerlukan isolasi sistem yang sangat ketat (boundary hypervisor level kernel), kebutuhan menjalankan sistem operasi yang berbeda dari host, atau untuk menjalankan aplikasi *legacy* monolithic yang tidak cocok dengan skema ephemeral container. |

## 5. Laporan Analisis Wajib

- **Masalah & Diagnosis:** Perintah `docker run -d --name web-public -p 8080:80 nginx:1.26` gagal dengan pesan `Error starting userland proxy: listen tcp4 0.0.0.0:8080: bind: address already in use`. Diagnosis dilakukan dengan `docker ps --filter publish=8080`, yang menunjukkan port 8080 sudah dipakai container `pmb-lab-registration-api-1` (stack PMB yang ikut menyala saat VM boot karena *restart policy*), lalu dikonfirmasi dengan `ss -ltn "sport = :8080"` yang memperlihatkan listener `127.0.0.1:8080`. Container `web-public` yang sempat terbuat dihapus, stack PMB dihentikan dengan `docker compose down` (volume datanya tetap), lalu perintah diulang dan Nginx berhasil diakses. Alternatif lain adalah memetakan ke port host berbeda, misalnya `-p 8081:80`.
- **Risiko Keamanan/Operasional:** Risiko terbesar di lingkungan praktikum ini adalah *Docker socket* yang terbuka bebas bagi grup docker, memungkinkan *privilege escalation*. Dari sisi operasional, tidak adanya pembatasan *resource* pada cgroup berisiko menyebabkan *memory exhaustion*.
- **Rekomendasi Production:** Jika dibawa ke lingkungan *production*, direkomendasikan untuk beralih menggunakan *rootless mode* untuk mengurangi dampak eksploitasi daemon, menambahkan limit memori dan CPU (`--memory` dan `--cpus`) saat menjalankan container, serta menggunakan orchestrator (seperti Kubernetes) dibandingkan menjalankan container Docker mandiri.
