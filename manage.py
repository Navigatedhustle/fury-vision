"""Install and operate user-scoped, restart-limited services. No root daemon."""
from pathlib import Path
import json, os, re, socket, subprocess, sys, time, urllib.request

ROOT = Path.cwd()
DIR = Path.home()/".config/systemd/user"
port, rtsp = int(os.environ["PORT"]), int(os.environ["RTSP_PORT"])
if not all(1024 <= n <= 65535 for n in (port,rtsp)) or port == rtsp:
    sys.exit("Use distinct unprivileged ports.")
if not re.fullmatch(r"/[A-Za-z0-9_./-]+", str(ROOT)):
    sys.exit("Choose a simple install path without spaces or shell characters.")
prefix=f"fury-vision-{port}-"
review = Path("state/review.enabled").exists()
services = {"rtsp":rtsp, "app":port}
if review: services["vl"]=18787

def unit(name):
    return prefix+name+".service"

def system(*args,check=True,quiet=False):
    return subprocess.run(["systemctl","--user",*args], check=check,
                          stdout=subprocess.DEVNULL if quiet else None)

def definition(name):
    return f"""# managed install {ROOT}
[Unit]
Description=Fury Vision {name}
StartLimitIntervalSec=300
StartLimitBurst=5
[Service]
Type=simple
{"WatchdogSec=45" if name=="app" else ""}
WorkingDirectory={ROOT}
Environment=PORT={port} RTSP_PORT={rtsp} FURY_GPU_UUID={os.environ['FURY_GPU_UUID']}
ExecStart=/bin/bash {ROOT}/service.sh {name}
Restart=always
RestartSec=4
TimeoutStopSec=20
KillMode=control-group
LimitCORE=0
UMask=0077
NoNewPrivileges=yes
[Install]
WantedBy=default.target
"""

def owned(name):
    path=DIR/unit(name)
    if path.exists() and not path.read_text().startswith(f"# managed install {ROOT}\n"):
        sys.exit(f"{path} belongs to another installation. Set a different PORT and RTSP_PORT.")
    return path

def install():
    DIR.mkdir(parents=True,exist_ok=True)
    for name,number in services.items():
        owned(name)
        if system("is-active","--quiet",unit(name),check=False).returncode:
            with socket.socket() as s:
                s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
                try: s.bind(("127.0.0.1",number))
                except OSError: sys.exit(f"Port {number} busy. Stop the other instance first.")
    for name in services:
        path=owned(name)
        temp=path.with_suffix(".tmp")
        temp.write_text(definition(name))
        temp.replace(path)
    Path("state/rtsp.yml").write_text(Path("rtsp.yml").read_text().replace(":18554",f":{rtsp}"))
    system("daemon-reload")

def ready():
    from client import get
    s=get()
    return bool(s["ready"] and s["asr"] and s["rooms"] and
                all(r["age"] is not None and r["age"]<2 and not r["error"] for r in s["rooms"] if r["source"]=="Replay")
                and time.time()-s["stats"].get("stamp",0)<8)

def main(cmd):
    units=[unit(x) for x in services]
    for name in services: owned(name)
    if cmd in ("start","enable","restart"):
        install()
        if cmd=="enable":
            system("enable",*units)
        system("restart" if cmd=="restart" else "start", *units)
        for _ in range(90):
            try:
                if ready():
                    print("Ready. Use ./fury links for the private browser URLs.")
                    return
            except Exception: pass
            time.sleep(1)
        sys.exit("Readiness timed out. Check ./fury status and ./fury logs.")
    elif cmd=="status":
        for name in services:
            print(name,flush=True)
            system("show",unit(name),"-p","ActiveState","-p","NRestarts","-p","MainPID",check=False)
        try: ok=ready()
        except Exception: ok=False
        print("Core ready" if ok else "Core unavailable or waiting for feeds")
        if not ok: sys.exit(1)
    elif cmd=="logs":
        subprocess.run(["journalctl","--user","--no-pager","-n","80",*[a for u in units for a in ("-u",u)]],check=True)
    elif cmd in ("disable","stop","remove-services"):
        if cmd=="stop": system("stop",*units)
        else:
            system("disable","--now",*units)
            if cmd=="remove-services":
                for name in services: owned(name).unlink(missing_ok=True)
                system("daemon-reload")
    else: sys.exit("Unknown command")

if __name__=="__main__": main(sys.argv[1])
