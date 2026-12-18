"""One threaded web process owns the search and durable ranking."""
import os
import secrets
import subprocess
import threading
from pathlib import Path
from flask import Flask, request, jsonify, Response
import hunt
from verify import ROOT, TILES, BASELINE, tiles, load, export
from auth import Gate, enrollment_reply

server = Flask(__name__,static_folder='web',static_url_path='/web')
server.config["MAX_CONTENT_LENGTH"] = 512
state = Path(os.getenv("EDGE_STATE",ROOT/"state"/"preview"))
state.mkdir(exist_ok=True,parents=True)
gate = Gate(state)
hunt.folder = state/"records"
hunt.folder.mkdir(exist_ok=True)
hunt.index = state/"top3.json"
for src in (ROOT/"records").glob("*.csv"):
    dest = hunt.folder/src.name
    if not dest.exists():
        hunt.atomic(dest,export(load(src)))
hunt.recover()
control = threading.Lock()
running = threading.Event()
child = thread = None
jobs = 0
error = False


def search():
    global child, jobs, error
    try:
        while running.is_set():
            with hunt.lock:
                top = hunt.leaders()
                if hunt.pool[top[0]] == 0:
                    break
                source = secrets.choice(top + [BASELINE,hunt.folder/"b047.csv"] +
                                        [p for p in hunt.pool if p.name.startswith("b036_")][:2])
            seed = secrets.randbits(32) or 1
            cmd = [str(ROOT/("solver.exe" if os.name=="nt" else "solver")),
                   str(TILES),str(seed),"500000000","stream"]
            with subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True) as proc:
                child = proc
                if not running.is_set():
                    proc.terminate()
                    break
                if hasattr(os,"sched_setaffinity"):
                    os.sched_setaffinity(proc.pid,{min(os.sched_getaffinity(0))})
                proc.stdin.write(" ".join(map(str,load(source)))+"\n")
                proc.stdin.close()
                for line in proc.stdout:
                    tag, score, *values = line.split()
                    if tag=="BEST":
                        hunt.save(list(map(int,values)),int(score),seed,source)
                if proc.wait() and running.is_set():
                    raise RuntimeError("Search exited")
                if running.is_set():
                    jobs += 1
            child = None
    except Exception:
        if running.is_set():
            error = True
            server.logger.exception("Search stopped")
    finally:
        child = None
        running.clear()


@server.after_request
def headers(response):
    response.headers["Cache-Control"]="no-store"
    response.headers["Content-Security-Policy"]="default-src 'self'; frame-ancestors 'none'; base-uri 'none'"
    return response


@server.get("/")
def home():
    return server.send_static_file("index.html")


@server.post("/api/enrollment/<action>")
def enrollment(action):
    with control:
        return enrollment_reply(state,action,request.get_data(),gate.otp.secret)


@server.post("/api/compute")
def toggle():
    global thread, error
    body = request.get_json()
    if not isinstance(body,dict) or type(body.get("enabled")) is not bool:
        return "",400
    with control:
        if not gate.authorize(body.get("code")):
            return "",403
        if body["enabled"] and not running.is_set():
            error = False
            running.set()
            thread = threading.Thread(target=search,daemon=True)
            thread.start()
        elif not body["enabled"]:
            running.clear()
            proc = child
            if proc and proc.poll() is None:
                proc.terminate()
            if thread:
                thread.join()
    return status()


@server.get("/api/status")
def status():
    with hunt.lock:
        top = [dict(id=p.stem,B=hunt.pool[p],board=load(p)) for p in hunt.leaders()]
    return jsonify(top=top,enabled=running.is_set(),workers=1,jobs=jobs,error=error)


@server.get("/api/tiles")
def patterns():
    return jsonify(tiles)


@server.get("/records/<name>.csv")
def download(name):
    with hunt.lock:
        p = next((p for p in hunt.pool if p.stem==name),None)
    if not p:
        return "",404
    return Response(export(load(p)),mimetype="text/csv",headers={"Content-Disposition":f"attachment; filename={p.name}"})


if __name__=="__main__":
    server.run(host="127.0.0.1",port=8050,threaded=True)
