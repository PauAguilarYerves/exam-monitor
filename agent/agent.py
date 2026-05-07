import sqlite3
import shutil
import platform
import socket
import time
import os
import sys
import json
import threading
from pathlib import Path
from datetime import datetime, timedelta
from http.server import HTTPServer, BaseHTTPRequestHandler

try:
    import requests
except ImportError:
    import subprocess
    subprocess.check_call([sys.executable, "-m", "pip", "install", "requests"])
    import requests

AGENT_VERSION = "1.2.0"
SERVER_URL = "http://192.168.6.74:5000"
PC_NAME = socket.gethostname()
STATE_FILE = Path(os.environ.get("TEMP", "/tmp")) / ".exam_last_seen.json"


def get_local_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return ""


def get_username():
    try:
        user = os.environ.get("USER") or os.environ.get("USERNAME")
        if user:
            return user
        if get_system() == "Linux":
            import pwd as _pwd
            return _pwd.getpwuid(os.getuid()).pw_name
        return os.getlogin()
    except Exception:
        return ""


_cached_ip = ""
_cached_user = ""


def get_pc_ip():
    global _cached_ip
    ip = get_local_ip()
    if ip:
        _cached_ip = ip
    return _cached_ip or "desconocida"


def get_pc_user():
    global _cached_user
    user = get_username()
    if user:
        _cached_user = user
    return _cached_user or "desconocido"


PC_IP = get_pc_ip()
PC_USER = get_pc_user()
INTERVAL = 5  # segundos entre cada envío


def get_system():
    return platform.system()


def get_all_users():
    """Devuelve lista de (username, home_path) para todos los usuarios con home en /home/"""
    users = []
    if get_system() == "Linux":
        try:
            import pwd
            for entry in pwd.getpwall():
                home = Path(entry.pw_dir)
                if home.is_relative_to(Path("/home")) and home.exists():
                    users.append((entry.pw_name, home))
        except Exception:
            users.append((get_username(), Path.home()))
    else:
        users.append((get_username(), Path.home()))
    return users


def get_browser_paths_for_user(username, home):
    """Devuelve todos los historiales de navegador de un usuario dado"""
    paths = []
    if get_system() == "Linux":
        candidates = [
            (home / ".config/google-chrome/Default/History", "chrome"),
            (home / ".config/chromium/Default/History", "chrome"),
        ]
        firefox_dir = home / ".mozilla/firefox"
        if firefox_dir.exists():
            for profile in sorted(firefox_dir.iterdir()):
                if profile.is_dir():
                    db = profile / "places.sqlite"
                    if db.exists():
                        candidates.append((db, "firefox"))
                        break
        for path, kind in candidates:
            if path.exists():
                paths.append((path, kind, username))
    elif get_system() == "Windows":
        candidates = [
            (Path(os.environ.get("LOCALAPPDATA", "")) / "Google/Chrome/User Data/Default/History", "chrome"),
            (Path(os.environ.get("LOCALAPPDATA", "")) / "Chromium/User Data/Default/History", "chrome"),
        ]
        firefox_dir = Path(os.environ.get("APPDATA", "")) / "Mozilla/Firefox/Profiles"
        if firefox_dir.exists():
            for profile in sorted(firefox_dir.iterdir()):
                if profile.is_dir():
                    db = profile / "places.sqlite"
                    if db.exists():
                        candidates.append((db, "firefox"))
                        break
        for path, kind in candidates:
            if path.exists():
                paths.append((path, kind, username))
    return paths


def get_tmp_path(name):
    if get_system() == "Windows":
        return Path(os.environ["TEMP"]) / name
    return Path("/tmp") / name


def load_last_seen():
    if STATE_FILE.exists():
        return json.loads(STATE_FILE.read_text())
    return {}


def save_last_seen(state):
    STATE_FILE.write_text(json.dumps(state))


def read_chrome_history(db_path, since_ts):
    tmp = get_tmp_path("exam_chrome_copy")
    try:
        shutil.copy2(db_path, tmp)
        conn = sqlite3.connect(tmp)
        # Chrome guarda tiempo en microsegundos desde 1601-01-01
        chrome_epoch = datetime(1601, 1, 1)
        since_chrome = int((since_ts - chrome_epoch).total_seconds() * 1_000_000)
        cursor = conn.execute(
            "SELECT url, title, last_visit_time FROM urls WHERE last_visit_time > ? ORDER BY last_visit_time ASC",
            (since_chrome,)
        )
        rows = cursor.fetchall()
        conn.close()
        results = []
        max_ts = since_ts
        for url, title, ts in rows:
            visit_dt = chrome_epoch + timedelta(microseconds=ts)
            results.append({"url": url, "title": title or "", "visited_at": visit_dt.isoformat()})
            if visit_dt > max_ts:
                max_ts = visit_dt
        return results, max_ts
    except Exception:
        return [], since_ts
    finally:
        try:
            tmp.unlink()
        except Exception:
            pass


def read_firefox_history(db_path, since_ts):
    tmp = get_tmp_path("exam_firefox_copy")
    try:
        shutil.copy2(db_path, tmp)
        conn = sqlite3.connect(tmp)
        since_us = int(since_ts.timestamp() * 1_000_000)
        cursor = conn.execute(
            "SELECT url, title, last_visit_date FROM moz_places WHERE last_visit_date > ? ORDER BY last_visit_date ASC",
            (since_us,)
        )
        rows = cursor.fetchall()
        conn.close()
        results = []
        max_ts = since_ts
        for url, title, ts in rows:
            if ts is None:
                continue
            visit_dt = datetime.fromtimestamp(ts / 1_000_000)
            results.append({"url": url, "title": title or "", "visited_at": visit_dt.isoformat()})
            if visit_dt > max_ts:
                max_ts = visit_dt
        return results, max_ts
    except Exception:
        return [], since_ts
    finally:
        try:
            tmp.unlink()
        except Exception:
            pass


DNS_NOISE = (
    ".in-addr.arpa", ".ip6.arpa", ".local", ".mshome.net",
    "microsoft.com", "windows.com", "windowsupdate.com", "msftconnecttest.com",
    "msedge.net", "azure.com", "trafficmanager.net", "cloudapp.azure.com",
    "akadns.net", "msecnd.net", "office.com", "office365.com",
    "microsoftonline.com", "akamaiedge.net", "akamai.net",
    "cloud.microsoft", "static.microsoft", "cdn.microsoft",
    "digicert.com", "digicert.cn", "verisign.com",
    "cloudflare.net", "afdcafe",
    "googleapis.com", "gstatic.com", "googlevideo.com",
    "apple.com", "icloud.com", "applecdn.net",
    "amazonaws.com", "cloudfront.net",
    "avast.com", "avg.com",
    # CDNs de redes sociales y medios
    "fbcdn.net", "fbsbx.com", "ytimg.com", "ggpht.com",
    "twimg.com", "cdninstagram.com", "whatsapp.net",
    "ubuntu.com", "snap.com", "snapchat.com",
    # Infraestructura general
    "connectivity-check.ubuntu.com", "ocsp.", "crl.",
)


def is_noise(domain):
    d = domain.lower()
    return any(d == n.lstrip(".") or d.endswith(n) for n in DNS_NOISE)


DNS_LOG_LINUX = Path("/var/log/exam-dns.log")


def read_dnsmasq_log(last_pos):
    if not DNS_LOG_LINUX.exists():
        return [], last_pos
    try:
        with open(DNS_LOG_LINUX, "r") as f:
            f.seek(last_pos)
            lines = f.readlines()
            new_pos = f.tell()
        seen = set()
        results = []
        now = datetime.now().isoformat()
        for line in lines:
            if "query[" not in line:
                continue
            try:
                domain = line.split("query[")[1].split("]")[1].strip().split()[0].rstrip(".")
                if domain and "." in domain and not is_noise(domain) and domain not in seen:
                    seen.add(domain)
                    results.append({
                        "url": f"https://{domain}",
                        "title": domain,
                        "visited_at": now
                    })
            except Exception:
                continue
        return results, new_pos
    except Exception:
        return [], last_pos


def read_dns_cache_windows(seen_dns):
    import subprocess
    try:
        result = subprocess.run(
            ["ipconfig", "/displaydns"],
            capture_output=True, text=True, timeout=10
        )
        domains = set()
        for line in result.stdout.splitlines():
            line = line.strip()
            if "Nombre de registro" in line or "Record Name" in line:
                parts = line.split(":")
                if len(parts) > 1:
                    domain = parts[-1].strip().rstrip(".")
                    if domain and "." in domain and not is_noise(domain) and domain not in seen_dns:
                        domains.add(domain)
        now = datetime.now().isoformat()
        return [{"url": f"https://{d}", "title": d, "visited_at": now} for d in sorted(domains)]
    except Exception:
        return []


def collect_urls(last_seen):
    all_urls = []
    new_last_seen = dict(last_seen)
    now = datetime.now()

    # DNS tiempo real — captura todos los usuarios del sistema
    if get_system() == "Linux":
        last_pos = last_seen.get("dnsmasq_pos", 0)
        dns_urls, new_pos = read_dnsmasq_log(last_pos)
        all_urls.extend(dns_urls)
        new_last_seen["dnsmasq_pos"] = new_pos

    # Historial de navegador — escanea TODOS los usuarios del sistema
    for username, home in get_all_users():
        for db_path, kind, uname in get_browser_paths_for_user(username, home):
            state_key = f"{uname}_{db_path.name}"
            if get_system() == "Windows":
                since = now - timedelta(hours=1)
            else:
                since = datetime.fromisoformat(last_seen[state_key]) if state_key in last_seen else now - timedelta(minutes=5)
            if kind == "chrome":
                urls, new_ts = read_chrome_history(db_path, since)
            else:
                urls, new_ts = read_firefox_history(db_path, since)
            # Añadir info del usuario a cada URL
            for u in urls:
                u["browser_user"] = uname
            all_urls.extend(urls)
            if get_system() != "Windows":
                new_last_seen[state_key] = new_ts.isoformat()

    return all_urls, new_last_seen


def send_report(urls):
    try:
        requests.post(
            f"{SERVER_URL}/api/report",
            json={"pc": PC_NAME, "ip": get_pc_ip(), "user": get_pc_user(), "urls": urls},
            timeout=5
        )
    except Exception as e:
        print(f"[ERROR] No se pudo conectar: {e}")


class ExtensionHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def do_POST(self):
        if self.path == "/visit":
            length = int(self.headers.get("Content-Length", 0))
            body = json.loads(self.rfile.read(length))
            url = body.get("url", "")
            title = body.get("title", "")
            if url:
                send_report([{"url": url, "title": title, "visited_at": datetime.now().isoformat()}])
        self.send_response(200)
        self.end_headers()

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "POST")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()


def start_extension_listener():
    try:
        server = HTTPServer(("localhost", 8765), ExtensionHandler)
        server.serve_forever()
    except Exception:
        pass


def check_for_update():
    try:
        res = requests.get(f"{SERVER_URL}/api/version", timeout=5)
        if res.status_code != 200:
            return
        server_version = res.json().get("version", "")
        if not server_version or server_version == AGENT_VERSION:
            return
        print(f"[UPDATE] {AGENT_VERSION} → {server_version}. Descargando...")
        new_code = requests.get(f"{SERVER_URL}/api/agent", timeout=15).text
        # Validar que el código es Python válido antes de sobreescribir
        try:
            compile(new_code, "agent.py", "exec")
        except SyntaxError as e:
            print(f"[UPDATE] Código inválido, abortando: {e}")
            return
        if len(new_code) < 500:
            print("[UPDATE] Descarga incompleta, abortando.")
            return
        Path(__file__).write_text(new_code)
        print(f"[UPDATE] Actualizado a {server_version}. Reiniciando...")
        os.execv(sys.executable, [sys.executable, __file__] + sys.argv[1:])
    except Exception as e:
        print(f"[UPDATE] {e}")


def main():
    threading.Thread(target=start_extension_listener, daemon=True).start()
    print(f"[OK] Agente v{AGENT_VERSION} iniciado — PC: {PC_NAME} — Servidor: {SERVER_URL}")
    check_for_update()
    last_seen = load_last_seen()
    cycle = 0
    while True:
        urls, last_seen = collect_urls(last_seen)
        print(f"[{datetime.now().strftime('%H:%M:%S')}] {len(urls)} URLs — enviando al servidor")
        send_report(urls)
        save_last_seen(last_seen)
        cycle += 1
        if cycle % 120 == 0:  # comprueba actualización cada 10 minutos
            check_for_update()
        time.sleep(INTERVAL)


if __name__ == "__main__":
    main()
