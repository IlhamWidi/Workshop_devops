#!/usr/bin/env python3
"""Uji alur OIDC (Authorization Code + PKCE) pada lab Bab 9 tanpa browser.

Skrip TAMBAHAN di luar cheatsheet. Dipakai untuk membuktikan kontrol IAM-07,
IAM-08, IAM-09, IAM-10 dan IAM-14 dengan status HTTP yang sebenarnya.

Keamanan evidence: password dibaca dari .env dan tidak pernah dicetak; kode
otorisasi, token, dan cookie juga tidak dicetak (jejak redirect hanya memuat
host dan path, tanpa query).
"""
import html
import http.cookiejar
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

APP = "http://localhost:5000"
gagal = 0


def baca_env(path=".env"):
    nilai = {}
    for baris in Path(path).read_text(encoding="utf-8").splitlines():
        if "=" in baris and not baris.lstrip().startswith("#"):
            kunci, _, isi = baris.partition("=")
            nilai[kunci.strip()] = isi
    return nilai


class TanpaRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def sesi_baru():
    # Keycloak menandai AUTH_SESSION_ID dan KC_RESTART sebagai Secure (SameSite=None).
    # Browser tetap mengirimnya ke origin loopback (http://localhost dan
    # http://*.localhost dianggap secure context), tetapi cookiejar bawaan Python
    # tidak. Kebijakan ini meniru perilaku browser agar alur login dapat diuji.
    kebijakan = http.cookiejar.DefaultCookiePolicy(secure_protocols=("https", "wss", "http"))
    jar = http.cookiejar.CookieJar(policy=kebijakan)
    return urllib.request.build_opener(
        urllib.request.HTTPCookieProcessor(jar), TanpaRedirect()
    )


def minta(op, url, data=None):
    isi = urllib.parse.urlencode(data).encode() if data is not None else None
    try:
        r = op.open(urllib.request.Request(url, data=isi), timeout=20)
    except urllib.error.HTTPError as e:
        r = e
    badan = r.read().decode("utf-8", "replace")
    return r.getcode(), r.headers.get("Location"), badan


def tuju(url):
    u = urllib.parse.urlsplit(url)
    return f"{u.netloc}{u.path}"


def cek(nama, kondisi, rincian=""):
    global gagal
    status = "PASS" if kondisi else "FAIL"
    tambahan = f" -> {rincian}" if rincian else ""
    print(f"{status}: {nama}{tambahan}", flush=True)
    if not kondisi:
        gagal += 1


def jelajah(op, url, jejak):
    """Ikuti redirect secara manual sampai halaman 200 atau rantai berakhir."""
    for _ in range(12):
        st, loc, badan = minta(op, url)
        jejak.append(f"{st} {tuju(url)}")
        if st in (301, 302, 303, 307) and loc:
            url = urllib.parse.urljoin(url, loc)
            continue
        return st, badan, url
    return 0, "", url


def form_dari(halaman, ciri):
    """Cari <form> yang action-nya memuat `ciri`; kembalikan (action, hidden-input)."""
    for m in re.finditer(r"<form\b(.*?)>(.*?)</form>", halaman, re.S):
        atribut, isi = m.group(1), m.group(2)
        a = re.search(r'action="([^"]+)"', atribut)
        if a and ciri in html.unescape(a.group(1)):
            data = {}
            for i in re.finditer(r"<input\b([^>]*)>", isi):
                at = i.group(1)
                n = re.search(r'name="([^"]*)"', at)
                v = re.search(r'value="([^"]*)"', at)
                t = re.search(r'type="([^"]*)"', at)
                if n and t and t.group(1) == "hidden":
                    data[n.group(1)] = html.unescape(v.group(1)) if v else ""
            return html.unescape(a.group(1)), data
    return None, None


def masuk(op, pengguna, password):
    """Login penuh lewat Keycloak. Kembalikan (status akhir, jejak, halaman akhir)."""
    jejak = []
    st, halaman, url = jelajah(op, APP + "/login", jejak)
    aksi, data = form_dari(halaman, "login-actions/authenticate")
    if aksi is None:
        return st, jejak, halaman
    aksi = urllib.parse.urljoin(url, aksi)
    data.update({"username": pengguna, "password": password})
    st, loc, badan = minta(op, aksi, data)
    jejak.append(f"{st} POST {tuju(aksi)}")
    if st in (301, 302, 303, 307) and loc:
        st, halaman, _ = jelajah(op, urllib.parse.urljoin(aksi, loc), jejak)
        return st, jejak, halaman
    return st, jejak, badan


def peran_di_sesi(halaman):
    m = re.search(r'"roles":\s*\[(.*?)\]', halaman, re.S)
    return re.findall(r'"([^"]+)"', m.group(1)) if m else []


def uji_login_dan_rbac(pengguna, password, harapan):
    print(f"\n# Login {pengguna} lalu uji endpoint terlindungi", flush=True)
    op = sesi_baru()
    st, jejak, halaman = masuk(op, pengguna, password)
    print("  jejak:", " > ".join(jejak), flush=True)
    cek(f"{pengguna} berhasil login lewat Keycloak", st == 200 and "Identitas tervalidasi" in halaman)
    print(f"  role pada sesi aplikasi: {peran_di_sesi(halaman)}", flush=True)
    for path, diharapkan in harapan.items():
        st, _, badan = minta(op, APP + path)
        cek(f"{pengguna} GET {path} menghasilkan HTTP {st} (diharapkan {diharapkan})",
            st == diharapkan, badan.strip())
    return op


def uji_state(password_tidak_dipakai=None):
    print("\n# IAM-07: callback dengan state yang tidak cocok", flush=True)
    op = sesi_baru()
    minta(op, APP + "/login")  # membuat state tersimpan pada sesi aplikasi
    st, _, badan = minta(op, APP + "/callback?code=kode-acak&state=state-acak")
    cek("callback dengan state acak (sesi login ada) ditolak HTTP 400", st == 400, badan.strip())
    st, _, _ = minta(op, APP + "/viewer")
    cek("setelah callback palsu, /viewer tetap meminta login (HTTP 302)", st == 302)
    op2 = sesi_baru()
    st, _, badan = minta(op2, APP + "/callback?code=kode-acak&state=state-acak")
    cek("callback tanpa sesi login ditolak HTTP 400", st == 400, badan.strip())


def uji_logout(pengguna, password):
    print("\n# IAM-14: logout lokal dibandingkan logout SSO", flush=True)
    op = sesi_baru()
    st, jejak, halaman = masuk(op, pengguna, password)
    cek(f"{pengguna} login awal berhasil", st == 200 and "Identitas tervalidasi" in halaman)

    st, _, _ = minta(op, APP + "/logout")
    cek("GET /logout (lokal) mengalihkan ke halaman utama (HTTP 302)", st == 302)
    st, _, _ = minta(op, APP + "/viewer")
    cek("setelah logout lokal, /viewer meminta login lagi (HTTP 302)", st == 302)

    jejak = []
    st, halaman, _ = jelajah(op, APP + "/login", jejak)
    print("  jejak login ulang:", " > ".join(jejak), flush=True)
    cek("login ulang setelah logout lokal berjalan otomatis tanpa form kredensial "
        "(sesi SSO Keycloak masih aktif)", st == 200 and "Identitas tervalidasi" in halaman)

    jejak = []
    st, halaman, url = jelajah(op, APP + "/logout-sso", jejak)
    print("  jejak /logout-sso:", " > ".join(jejak), f"(halaman akhir HTTP {st})", flush=True)
    aksi, data = form_dari(halaman, "logout")
    if aksi:
        aksi = urllib.parse.urljoin(url, aksi)
        data["confirmLogout"] = "Logout"
        st, loc, _ = minta(op, aksi, data)
        jejak = [f"{st} POST {tuju(aksi)}"]
        if st in (301, 302, 303, 307) and loc:
            st, halaman, _ = jelajah(op, urllib.parse.urljoin(aksi, loc), jejak)
        print("  jejak konfirmasi logout:", " > ".join(jejak), f"(halaman akhir HTTP {st})", flush=True)
    cek("logout SSO selesai dan kembali ke aplikasi (HTTP 200)", st == 200)

    jejak = []
    st, halaman, _ = jelajah(op, APP + "/login", jejak)
    aksi, _ = form_dari(halaman, "login-actions/authenticate")
    print("  jejak login setelah logout SSO:", " > ".join(jejak), flush=True)
    cek("setelah logout SSO, login meminta kredensial lagi (form Keycloak tampil)", aksi is not None)


def main():
    env = baca_env()
    uji_login_dan_rbac("mahasiswa1", env["MAHASISWA_PASSWORD"], {"/viewer": 200, "/admin": 403})
    uji_login_dan_rbac("adminlab", env["ADMINLAB_PASSWORD"], {"/viewer": 200, "/admin": 200})
    uji_state()
    uji_logout("mahasiswa1", env["MAHASISWA_PASSWORD"])
    print(f"\nJumlah kegagalan: {gagal}", flush=True)
    return gagal


if __name__ == "__main__":
    sys.exit(main())
