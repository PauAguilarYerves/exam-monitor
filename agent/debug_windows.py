import os
import sqlite3
import shutil
import requests
from pathlib import Path
from datetime import datetime, timedelta

SERVER = "http://192.168.6.74:5000"
history = Path(os.environ["LOCALAPPDATA"]) / "Google/Chrome/User Data/Default/History"
tmp = Path(os.environ["TEMP"]) / "chrome_debug"

print("Archivo History:", history)
print("Existe:", history.exists())

try:
    shutil.copy2(history, tmp)
    print("Copia OK")
except Exception as e:
    print("ERROR copiando:", e)
    exit()

try:
    # Copiar tambien WAL si existe (Chrome en Windows)
    wal = Path(str(history) + "-wal")
    shm = Path(str(history) + "-shm")
    if wal.exists():
        shutil.copy2(wal, str(tmp) + "-wal")
        print("WAL copiado")
    if shm.exists():
        shutil.copy2(shm, str(tmp) + "-shm")
        print("SHM copiado")
except Exception as e:
    print("WAL/SHM error (no critico):", e)

try:
    conn = sqlite3.connect(tmp)
    total = conn.execute("SELECT COUNT(*) FROM urls").fetchone()[0]
    print("Total URLs en historial:", total)

    since = datetime.now() - timedelta(minutes=30)
    epoch = datetime(1601, 1, 1)
    since_chrome = int((since - epoch).total_seconds() * 1_000_000)

    rows = conn.execute(
        "SELECT url, title, last_visit_time FROM urls WHERE last_visit_time > ? ORDER BY last_visit_time DESC LIMIT 10",
        (since_chrome,)
    ).fetchall()
    conn.close()

    print(f"URLs en ultimos 30 min: {len(rows)}")
    urls = []
    for url, title, ts in rows:
        visit = epoch + timedelta(microseconds=ts)
        print(f"  [{visit.strftime('%H:%M:%S')}] {url[:70]}")
        urls.append({"url": url, "title": title or "", "visited_at": visit.isoformat()})

    if urls:
        r = requests.post(f"{SERVER}/api/report", json={"pc": os.environ.get("COMPUTERNAME", "WIN-PC"), "urls": urls})
        print("Enviado al servidor:", r.json())
    else:
        print("Sin URLs recientes para enviar")

except Exception as e:
    print("ERROR leyendo DB:", e)
finally:
    try:
        tmp.unlink()
    except:
        pass
