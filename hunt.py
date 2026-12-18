"""Parallel restarts with a permanent, independently verified hall of fame."""
import concurrent.futures as cf
import hashlib
import json
import os
import secrets
import subprocess
import threading
import time
import tempfile
from contextlib import contextmanager
import argparse

from verify import ROOT, TILES, BASELINE, check, export, load

folder = ROOT / "records"
lock = threading.Lock()
pool = {}
index = ROOT / "top3.json"


def atomic(path, content):
    with tempfile.NamedTemporaryFile("w", dir=path.parent, encoding="utf-8",
                                     newline="\n", delete=False, suffix=".tmp") as out:
        tmp = out.name
        out.write(content)
        out.flush()
        os.fsync(out.fileno())
    os.replace(tmp, path)
    if os.name == "posix":
        fd = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


@contextmanager
def exclusive():
    """Only one writer per checkout, released by the OS even after a crash."""
    with (ROOT / ".hunt.lock").open("a+b") as handle:
        if os.name == "nt":
            import msvcrt
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def recover():
    pool.clear()
    seen = set()
    for path in sorted(folder.glob("*.csv")):
        board = tuple(load(path))
        if board not in seen:
            pool[path] = check(board)
            seen.add(board)
    snapshot()


def leaders():
    return sorted(pool, key=lambda p: (pool[p], p.name))[:3]


def snapshot():
    data = [{"B": pool[p], "csv": p.name} for p in leaders()]
    atomic(index, json.dumps(data, indent=2) + "\n")
    print(data, flush=True)


def save(board, score, seed, source):
    if check(board) != score:
        raise ValueError("Invalid candidate")
    with lock:
        if score > pool[leaders()[-1]]:
            return
        csv = export(board)
        digest = hashlib.sha256(csv.encode()).hexdigest()[:16]
        path = folder / f"b{score:03}_{digest}.csv"
        if path.exists() or any(board == load(p) for p in pool if pool[p] == score):
            return
        atomic(path, csv)
        pool[path] = score
        print(time.ctime(), source.name, seed, path.name, flush=True)
        snapshot()


def job(i):
    seed = secrets.randbits(32) or 1
    with lock:
        choices = leaders() + [folder / f for f in ("b040_72.csv", "b043_65.csv", "b047.csv")] + [BASELINE]
        source = secrets.choice(leaders()) if args.focus else secrets.choice(choices)
    exe = ROOT / args.binary
    with subprocess.Popen([str(exe), str(TILES), str(seed), str(args.nodes), "stream"],
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as proc:
        proc.stdin.write(" ".join(map(str, load(source))) + "\n")
        proc.stdin.close()
        for line in proc.stdout:
            tag, score, *values = line.split()
            if tag == "BEST":
                save(list(map(int, values)), int(score), seed, source)
            elif tag == "END":
                print(i, source.name, seed, values[-1], flush=True)
        if proc.wait():
            raise RuntimeError(proc.returncode)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--jobs", type=int, default=32)
    parser.add_argument("--nodes", type=int, default=400000000)
    parser.add_argument("--binary", default="solver.exe" if os.name == "nt" else "solver")
    parser.add_argument("--focus", action="store_true", help="Restart only from the current podium")
    args = parser.parse_args()
    with exclusive():
        recover()
        with cf.ThreadPoolExecutor(args.workers) as executor:
            list(executor.map(job, range(args.jobs)))
        snapshot()

