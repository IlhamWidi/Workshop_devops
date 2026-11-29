# Laporan Praktikum Bab 1 — Fondasi Teoretis dan Kerangka Kerja DevSecOps

| | |
|---|---|
| **Nama** | Ilham Widi Mahendra |
| **NRP** | 3126640023 |
| **Kelas** | D4 RPL-LJ IT B |
| **Institusi** | Politeknik Elektronika Negeri Surabaya |
| **Lingkungan** | VM VirtualBox Debian 13 (trixie), Docker Engine 26.1.5, Docker Compose 2.26.1 |
| **Tanggal eksekusi** | 29 November 2026 |
| **Modul** | [bab-01.md](https://github.com/ferryas-pens/devsecops/blob/main/bab-01.md) |

> Seluruh output adalah transkrip asli terminal VM.

## 1. Struktur Direktori dan Rekaman Baseline Lingkungan Lab

Sesuai dengan instruksi praktikum, direktori kerja tunggal dibuat untuk mencatat versi komponen sebelum eksperimen agar hasil dapat direproduksi. Berikut adalah hasil perekaman baseline laboratorium pada mesin virtual Debian 13.

### Identitas Host

```console
ilhamwidi@3123510601:~$ grep PRETTY_NAME /etc/os-release
PRETTY_NAME="Debian GNU/Linux 13 (trixie)"
ilhamwidi@3123510601:~$ uname -srm
Linux 6.12.73+deb13-amd64 x86_64
ilhamwidi@3123510601:~$ id
uid=1000(ilhamwidi) gid=1000(ilhamwidi) groups=1000(ilhamwidi),4(adm),27(sudo),100(users),115(docker),999(systemd-journal)
```

Akun praktikum `ilhamwidi` adalah akun non-root yang menjadi anggota grup `docker`, sehingga perintah Docker dijalankan tanpa `sudo`.

### A. Pembuatan Direktori Kerja

```console
ilhamwidi@3123510601:~$ mkdir -p ~/devsecops-lab/{app,policy,reports,sbom,keys}
ilhamwidi@3123510601:~$ cd ~/devsecops-lab
ilhamwidi@3123510601:~/devsecops-lab$ find . -maxdepth 1 -mindepth 1 -type d | sort
./app
./keys
./policy
./reports
./sbom
ilhamwidi@3123510601:~/devsecops-lab$ stat -c '%A %n' reports sbom keys
drwxrwxr-x reports
drwxrwxr-x sbom
drwxrwxr-x keys
```

Catatan Analisis: kelima direktori berhasil dibuat. Izinnya masih `drwxrwxr-x` (775, mengikuti umask 002), sehingga anggota grup dapat menulis ke `keys`. Untuk direktori yang akan menyimpan material kunci, izin `700` lebih sesuai.

### B. Rekaman Versi Docker dan Docker Compose

```console
ilhamwidi@3123510601:~/devsecops-lab$ docker version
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
ilhamwidi@3123510601:~/devsecops-lab$ docker compose version
Docker Compose version 2.26.1-4
```

Catatan Analisis: output versi docker memastikan daemon aktif (bagian Server tampil) dan docker compose menggunakan plugin v2 sesuai prasyarat lab. Docker Engine pada VM ini berasal dari paket Debian (`docker.io`), bukan Docker CE.

### C. Rekaman Versi Tools Pendukung (Git, OpenSSL, cURL)

```console
ilhamwidi@3123510601:~/devsecops-lab$ git --version
git version 2.47.3
ilhamwidi@3123510601:~/devsecops-lab$ openssl version
OpenSSL 3.5.4 30 Sep 2025 (Library: OpenSSL 3.5.4 30 Sep 2025)
ilhamwidi@3123510601:~/devsecops-lab$ curl --version
curl 8.14.1 (x86_64-pc-linux-gnu) libcurl/8.14.1 OpenSSL/3.5.4 zlib/1.3.1 brotli/1.1.0 zstd/1.5.7 libidn2/2.3.8 libpsl/0.21.2 libssh2/1.11.1 nghttp2/1.64.0 nghttp3/1.8.0 librtmp/2.3 OpenLDAP/2.6.10
Release-Date: 2025-06-04, security patched: 8.14.1-2+deb13u7
Protocols: dict file ftp ftps gopher gophers http https imap imaps ipfs ipns ldap ldaps mqtt pop3 pop3s rtmp rtsp scp sftp smb smbs smtp smtps telnet tftp ws wss
Features: alt-svc AsynchDNS brotli GSS-API HSTS HTTP2 HTTP3 HTTPS-proxy IDN IPv6 Kerberos Largefile libz NTLM PSL SPNEGO SSL threadsafe TLS-SRP UnixSockets zstd
```

### D. Status SecurityOptions Daemon Docker

```console
ilhamwidi@3123510601:~/devsecops-lab$ docker info --format '{{json .SecurityOptions}}'
["name=apparmor","name=seccomp,profile=builtin","name=cgroupns"]
```

Catatan Analisis: hasil SecurityOptions menunjukkan mekanisme host seperti apparmor dan seccomp tersedia. Hasil ini tidak boleh disimpulkan sebagai bukti bahwa seluruh container otomatis hardened.

## 2. Threat Statement (Analisis Ancaman)

Berdasarkan pemahaman mengenai risiko yang menyertai perubahan perangkat lunak dalam konsep DevSecOps, berikut adalah threat statement untuk lingkungan eksperimen:

- **Aset:** Repositori kode, infrastruktur CI/CD (pipeline), dan kredensial/rahasia (secrets) yang digunakan untuk akses deployment.
- **Aktor Ancaman:** Penyerang internal yang memiliki akses terbatas (pengembang yang tidak berwenang) atau penyerang eksternal yang mengeksploitasi base image yang rentan pada rantai pasok perangkat lunak.
- **Jalur Serangan:** Penyisipan hardcoded secrets ke dalam kode aplikasi, kelalaian dalam mengelola izin Docker socket, atau pemanfaatan dependensi pihak ketiga yang telah terkompromi.
- **Dampak:** Pengambilalihan kendali atas server host melalui Docker socket, kebocoran data operasional yang sensitif, dan kegagalan kepatuhan yang berdampak pada keberlanjutan layanan operasional aplikasi.

## 3. Jawaban Evaluasi dan Latihan Mandiri

| Pertanyaan Evaluasi | Jawaban Analisis |
|---|---|
| 1. Mengapa DevSecOps tidak dapat direduksi menjadi penambahan scanner pada pipeline? | DevSecOps merupakan sistem sosio-teknis; bukan sekadar menambah alat ke pipeline CI/CD. Menambahkan pemindai tanpa kebijakan yang jelas (seperti kriteria penerimaan atau proses triage) hanya akan menghasilkan peringatan massal tanpa tindakan. Keamanan harus hadir sebagai panduan di setiap tahap (dari desain hingga operasional), dan alat teknis tidak dapat mengompensasi tujuan yang saling bertentangan antara tim pengembang dan operator. |
| 2. Evidence apa yang membedakan klaim kontrol dari kontrol yang benar-benar terverifikasi? | Kontrol yang terverifikasi menghasilkan evidence (bukti) yang dapat digunakan oleh manusia maupun mesin, seperti SBOM (CycloneDX/SPDX), laporan SARIF, attestations, dan log evaluasi kebijakan. Evidence ini harus memiliki identitas terstruktur yang dapat ditelusuri ke commit, image digest, dan waktu eksekusi. Sebaliknya, sekadar screenshot atau klaim kepatuhan manual sulit diproses ulang dan mudah kehilangan konteks. |
| 3. Bagaimana shared responsibility memengaruhi ownership risiko dan tindak lanjut temuan? | Shared responsibility berarti keputusan keamanan didistribusikan kepada pihak yang memiliki konteks teknis paling kuat tanpa memutus peran masing-masing. Product owner menetapkan toleransi risiko, developer mengatasi kerentanan kode, dan tim keamanan menyiapkan aturan serta tata kelola. Akibatnya, temuan keamanan langsung ditindaklanjuti secara paralel dalam workflow tanpa menunggu audit akhir manual di ujung proses, mencegah insiden terabaikan. |
