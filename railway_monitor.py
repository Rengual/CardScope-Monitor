import json, os, subprocess, sys
from pathlib import Path
import requests

CONTROL_CENTER_URL=os.environ.get("CONTROL_CENTER_URL","https://private-control-center-production.up.railway.app").rstrip("/")
SYNC_SECRET=os.environ.get("MONITOR_SYNC_SECRET","").strip()
if not SYNC_SECRET: raise SystemExit("MONITOR_SYNC_SECRET is required")
AUTH={"Authorization":f"Bearer {SYNC_SECRET}"}

def load_state():
    r=requests.get(CONTROL_CENTER_URL+"/api/monitor-state",headers=AUTH,timeout=(5,20)); r.raise_for_status()
    p=r.json()
    Path("status.json").write_text(json.dumps(p.get("status",{}),ensure_ascii=False,indent=2),encoding="utf-8")

def publish():
    status=json.loads(Path("status.json").read_text(encoding="utf-8"))
    health=json.loads(Path("monitor_health.json").read_text(encoding="utf-8"))
    r=requests.post(CONTROL_CENTER_URL+"/api/update",headers=AUTH,json={"status":status,"health":health},timeout=(5,30)); r.raise_for_status()
    p=r.json(); print(f"Control Center aktualisiert: {p.get('shops')} Shops, {p.get('products')} Produkte",flush=True)

def main():
    print("Railway Slim Monitor startet",flush=True)
    load_state()
    result=subprocess.run([sys.executable,"-u","slim_monitor.py"],env=os.environ.copy())
    if Path("status.json").exists() and Path("monitor_health.json").exists(): publish()
    raise SystemExit(result.returncode)

if __name__=="__main__": main()
