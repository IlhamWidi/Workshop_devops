# Workshop DevOps — Laporan Praktikum Bab 1–9

| | |
|---|---|
| **Nama** | Ilham Widi Mahendra |
| **NRP** | 3126640023 |
| **Kelas** | D4 RPL-LJ IT B |
| **Institusi** | Politeknik Elektronika Negeri Surabaya |
| **Modul** | [ferryas-pens/devsecops](https://github.com/ferryas-pens/devsecops) — Buku Tutorial DevSecOps Praktis Berbasis Docker |

## Daftar Laporan

| Bab | Judul | Laporan |
|---|---|---|
| 1 | Fondasi Teoretis dan Kerangka Kerja DevSecOps | [bab-01](bab-01/README.md) |
| 2 | Konsep Container dan Instalasi Docker | [bab-02](bab-02/README.md) |
| 3 | Docker Network, Volume, Bind Mount, tmpfs, dan Compose | [bab-03](bab-03/README.md) |
| 4 | Web Service Container: Apache, Nginx, Reverse Proxy, dan TLS | [bab-04](bab-04/README.md) |
| 5 | Database Service di Docker: PostgreSQL | [bab-05](bab-05/README.md) |
| 6 | Centralized Logging dengan Fluent Bit dan PostgreSQL | [bab-06](bab-06/README.md) |
| 7 | Monitoring Resource dengan Prometheus, cAdvisor, Node Exporter, dan Grafana | [bab-07](bab-07/README.md) |
| 8 | Docker Security: Hardening, Secrets, Trivy, dan Private Registry | [bab-08](bab-08/README.md) |
| 9 | Identity and Access Management dengan Keycloak di Docker | [bab-09](bab-09/README.md) |

## Tugas PMB

| Tugas | Kasus | Laporan |
|---|---|---|
| PMB DevSecOps Lab | Skenario 22 — Timeout dependency (Paket B) | [pmb](pmb/README.md) |

## Lingkungan Praktikum

| Komponen | Versi |
|---|---|
| Host | Windows 11, Oracle VirtualBox 7.2.2 |
| VM | Debian GNU/Linux 13 (trixie) |
| Docker Engine | 26.1.5 (paket Debian `docker.io`) |
| Docker Compose | 2.26.1 |
| Docker Buildx | 0.13.1 |
| Trivy, registry (Bab 8) | 0.74.0, 3.1.1 |
| Keycloak, PostgreSQL (Bab 9) | 26.7.2, 17.11 |

## Catatan Bukti

- **Bab 1–5:** semua perintah dijalankan ulang di VM pada 29 November 2026. Blok `console` berisi transkrip asli (prompt, perintah, dan keluarannya). Baris progres unduhan image dan build diringkas menjadi satu baris penanda (`… [N baris progres dipangkas] …` atau `… [N layer berstatus Already exists] …`).
- **Bab 6–7:** bukti berupa tangkapan layar dari rekaman demo 24 November 2026 (Paket B: Bab 6 poin 6, Bab 7 poin 16). Query soal evaluasi 5 Bab 6 dijalankan pada 29 November 2026 dan dicantumkan sebagai transkrip.
- **Bab 8–9:** semua perintah dijalankan di VM pada 8 Desember 2026. Blok `console` berisi transkrip asli dengan baris progres yang dipangkas dan ditandai; tangkapan layar diambil dari terminal grafis dan Firefox di VM yang sama, dari eksekusi ulang perintah yang bersangkutan. Kegagalan dan perbaikannya dicatat apa adanya, dan perubahan terhadap berkas cheatsheet dirinci pada bagian "Perubahan terhadap Cheatsheet" di masing-masing laporan. Hasil yang belum terverifikasi ditandai "This needs verification."
- **PMB:** bukti berupa berkas evidence asli (`reports/`) dari run yang direkam 24 November 2026, mencakup Tahap A (baseline), Tahap B (failure injection), dan Tahap C (recovery).
- Berkas `.env`, secret, kunci privat, dan arsip image tidak disertakan di repositori ini.

## Struktur Repositori

```text
.
├── README.md
├── bab-01/README.md
├── bab-02/README.md
├── bab-03/README.md
├── bab-04/README.md
├── bab-05/README.md
├── bab-06/
│   ├── README.md
│   └── img/
├── bab-07/
│   ├── README.md
│   └── img/
├── bab-08/
│   ├── README.md
│   └── img/
├── bab-09/
│   ├── README.md
│   ├── img/
│   └── lampiran/uji-oidc.py
└── pmb/README.md
```
