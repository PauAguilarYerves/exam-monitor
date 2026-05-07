import os
import sqlite3
import shutil
import requests
from pathlib import Path
from datetime import datetime

history = Path(os.environ["LOCALAPPDATA"]) / "Google/Chrome/User Data/Default/History"
print("Chrome existe:", history.exists())

tmp = Path(os.environ["TEMP"]) / "chrome_test"
shutil.copy2(history, tmp)

conn = sqlite3.connect(tmp)
rows = conn.execute("SELECT url, title FROM urls ORDER BY last_visit_time DESC LIMIT 5").fetchall()
conn.close()
tmp.unlink()

print("Ultimas URLs:")
for url, title in rows:
    print(" -", url[:70])

payload = {
    "pc": "TEST-WINDOWS",
    "urls": [{"url": u, "title": t or "", "visited_at": datetime.now().isoformat()} for u, t in rows]
}
r = requests.post("http://192.168.6.74:5000/api/report", json=payload)
print("Respuesta servidor:", r.json())
