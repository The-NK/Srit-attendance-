"""Measure peak memory of a real uvicorn server under enforced host limits.

Usage: python scripts/host_profile.py OUT.json [--cases sample-9,sample-24] [--cpu 0.1] [--memory 512]

Each case starts a fresh server process with the Dockerfile's uvicorn settings and drives it over
loopback HTTP from this process, so the client is outside the measured server. On Windows the server
joins a Job Object with a hard commit limit and a hard CPU cap before it imports the application.
Elsewhere no limit is enforced and the profile is labelled unbounded. No provider is contacted.
"""
import argparse
import ctypes
import io
import json
import logging
import os
import platform
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import preflight_report_matrix as m  # noqa: E402

MIB = 2 ** 20
SIZES = {9: "caseStudy", 17: "mini", 24: "mini"}
DEFAULT = ["sample-9", "sample-17", "sample-24", "ai-9", "ai-17", "concurrent-4x24", "concurrent-ai-4x17",
           "inline-24", "repeat-6x24", "photos-8", "photos-3x8", "bigphoto", "mixed"]
REQUEST = {"action": "generate", "style": "modern", "includeAll": True}


# ---------------------------------------------------------------- Windows limits and counters

if os.name == "nt":
    from ctypes import wintypes as W

    class _Basic(ctypes.Structure):
        _fields_ = [("a", ctypes.c_int64), ("b", ctypes.c_int64), ("flags", W.DWORD), ("c", ctypes.c_size_t),
                    ("d", ctypes.c_size_t), ("procs", W.DWORD), ("aff", ctypes.c_size_t), ("e", W.DWORD),
                    ("f", W.DWORD)]

    class _Extended(ctypes.Structure):
        _fields_ = [("basic", _Basic), ("io", ctypes.c_uint64 * 6), ("process", ctypes.c_size_t),
                    ("job", ctypes.c_size_t), ("peakProcess", ctypes.c_size_t), ("peakJob", ctypes.c_size_t)]

    class _Rate(ctypes.Structure):
        _fields_ = [("flags", W.DWORD), ("rate", W.DWORD)]

    class _Counters(ctypes.Structure):
        _fields_ = [("cb", W.DWORD), ("faults", W.DWORD)] + [
            (n, ctypes.c_size_t) for n in ("peak", "rss", "a", "b", "c", "d", "commit", "peakCommit")]

    K = ctypes.WinDLL("kernel32", use_last_error=True)
    K.CreateJobObjectW.restype = W.HANDLE
    K.GetCurrentProcess.restype = W.HANDLE
    K.SetInformationJobObject.argtypes = [W.HANDLE, ctypes.c_int, ctypes.c_void_p, W.DWORD]
    K.QueryInformationJobObject.argtypes = [W.HANDLE, ctypes.c_int, ctypes.c_void_p, W.DWORD, ctypes.c_void_p]
    K.AssignProcessToJobObject.argtypes = [W.HANDLE, W.HANDLE]
    K.K32GetProcessMemoryInfo.argtypes = [W.HANDLE, ctypes.c_void_p, W.DWORD]
    _JOB = []


def enforce(memory_mib, cpu):
    """Put this process under the limits and read them back."""
    if os.name != "nt":
        return {"enforced": False, "label": "unbounded: limits are implemented for Windows Job Objects only"}
    job = K.CreateJobObjectW(None, None)
    _JOB.append(job)
    me = K.GetCurrentProcess()
    out = {"mechanism": "Windows Job Object", "logicalCpus": os.cpu_count()}
    if memory_mib:
        info = _Extended()
        info.basic.flags = 0x200  # JOB_OBJECT_LIMIT_JOB_MEMORY
        info.job = memory_mib * MIB
        ok = K.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info))
        back = _Extended()
        K.QueryInformationJobObject(job, 9, ctypes.byref(back), ctypes.sizeof(back), None)
        out["memoryCapMiB"] = back.job // MIB if ok else None
        out["memoryMeaning"] = "committed private memory; allocation beyond it fails with MemoryError"
    if cpu:
        rate = _Rate(0x1 | 0x4, max(1, round(cpu / os.cpu_count() * 10000)))  # ENABLE | HARD_CAP
        ok = K.SetInformationJobObject(job, 15, ctypes.byref(rate), ctypes.sizeof(rate))
        back = _Rate()
        K.QueryInformationJobObject(job, 15, ctypes.byref(back), ctypes.sizeof(back), None)
        out["cpuCapCores"] = round(back.rate / 10000 * os.cpu_count(), 3) if ok and back.flags & 0x4 else None
    joined = bool(K.AssignProcessToJobObject(job, me))
    out["enforced"] = joined and (not memory_mib or bool(out.get("memoryCapMiB"))) and (
        not cpu or bool(out.get("cpuCapCores"))) and bool(memory_mib or cpu)
    out["label"] = "enforced" if out["enforced"] else "unbounded or partly enforced"
    out["notEnforced"] = ["disk quota", "Linux cgroup OOM kill", "Linux allocator behaviour"]
    return out


def memory():
    """(current RSS, peak RSS, peak commit) in MiB."""
    if os.name == "nt":
        c = _Counters()
        c.cb = ctypes.sizeof(c)
        K.K32GetProcessMemoryInfo(K.GetCurrentProcess(), ctypes.byref(c), c.cb)
        return [round(v / MIB, 1) for v in (c.rss, c.peak, c.peakCommit)]
    rows = dict(line.split(":", 1) for line in Path("/proc/self/status").read_text().splitlines())
    kb = lambda k: round(int(rows[k].split()[0]) / 1024, 1)  # noqa: E731
    return [kb("VmRSS"), kb("VmHWM"), None]


# ---------------------------------------------------------------- server side

def install_synthetic():
    """Borrow the synthetic provider of the V15 integration fixture without running a request."""
    import pytest
    from tests import test_v15_integration as fixture

    class Stop(BaseException):
        pass

    class Halt:
        def post(self, *a, **k):
            raise Stop()

    patcher = pytest.MonkeyPatch()
    patcher.setattr(fixture, "_create_and_fill", lambda *a, **k: "x")
    try:
        # The case-study branch of the fixture installs an interrupting reviewer.
        fixture.run_default_pipeline(Halt(), patcher, "mini", 17, "")
    except Stop:
        return
    raise RuntimeError("synthetic provider was not installed")


def serve(args):
    limits = enforce(args.memory, args.cpu)
    m.isolate(args.data)
    import uvicorn
    from main import app

    logging.disable(logging.INFO)
    if "ai" in args.case.split("-"):
        install_synthetic()

    async def wrapped(scope, receive, send):
        if scope["type"] == "http" and scope["path"] == "/__profile":
            rss, peak, commit = memory()
            from portal import routes_assignments as routes
            body = json.dumps(dict(limits=limits, rss=rss, peak=peak, peakCommit=commit, cpu=time.process_time(),
                                   threads=threading.active_count(), jobs=len(routes._render_jobs),
                                   blocked=m.blocked())).encode()
            await send({"type": "http.response.start", "status": 200,
                        "headers": [(b"content-type", b"application/json")]})
            await send({"type": "http.response.body", "body": body})
            return
        await app(scope, receive, send)

    server = uvicorn.Server(uvicorn.Config(wrapped, host="127.0.0.1", port=args.port, workers=1,
                                           limit_concurrency=100, timeout_keep_alive=5, log_level="error"))
    server.run()


# ---------------------------------------------------------------- client side

def image(size, fmt="JPEG", noise=True, quality=80):
    from PIL import Image
    if noise:
        small = Image.frombytes("RGB", (size[0] // 4, size[1] // 4), os.urandom(size[0] // 4 * (size[1] // 4) * 3))
        im = small.resize(size)
    else:
        im = Image.new("RGBA" if fmt == "PNG" else "RGB", size, (90, 120, 150, 200)[:4 if fmt == "PNG" else 3])
    out = io.BytesIO()
    im.save(out, fmt, **({"quality": quality} if fmt == "JPEG" else {}))
    return out.getvalue()


def new_draft(client, pages, ai=False, kind=None):
    kind = kind or SIZES[pages]
    if ai:
        return m.draft(client, kind, pages, contentSource="ai",
                       notes="Assume 50 m horizontal distance, 28.87 m rise and 1.50 m instrument height.")[1]
    extra = {}
    if pages == 24:
        from portal.pdf_engine import worked_examples
        extra["topicInput"] = worked_examples.TOPICS[kind][0]
    return m.draft(client, kind, pages, **extra)[1]


def finish(client, base, body=REQUEST, previews=3):
    began = time.perf_counter()
    r = client.post(base + "/render-pdf/start", json=body)
    if r.status_code != 202:
        return {"ok": False, "status": r.status_code, "error": r.text[:200]}
    job = r.json()["jobId"]
    while True:
        time.sleep(0.5)
        r = client.get(f"{base}/render-pdf/jobs/{job}")
        state = r.json()
        if state.get("status") != "running":
            break
    took = round(time.perf_counter() - began, 1)
    if state.get("status") != "done":
        return {"ok": False, "status": state.get("statusCode"), "seconds": took,
                "error": str(state.get("detail"))[:200]}
    data = state["result"]
    v = data["variants"]["modern"]
    pdf, word = client.get(v["downloadUrl"]), client.get(v["docxUrl"])
    shots = [client.get(u).status_code for u in v["pageUrls"][:previews]]
    return {"ok": pdf.status_code == word.status_code == 200 and set(shots) <= {200}, "seconds": took,
            "pages": data["totalPages"], "resultKiB": len(r.content) // 1024,
            "pdfKiB": len(pdf.content) // 1024, "docxKiB": len(word.content) // 1024}


def drive(case, url):
    import httpx

    def client():
        return httpx.Client(base_url=url, timeout=1800, trust_env=False)

    parts = case.split("-")
    with client() as c:
        if parts[0] in ("sample", "ai"):
            return [finish(c, new_draft(c, int(parts[1]), parts[0] == "ai"))]
        if parts[0] == "inline":
            return [finish(c, new_draft(c, int(parts[1])), dict(REQUEST, includeInlinePages=True))]
        if parts[0] == "repeat":
            n, pages = map(int, parts[1].split("x"))
            rows = []
            for _ in range(n):
                rows.append(dict(finish(c, new_draft(c, pages)), rssAfter=c.get("/__profile").json()["rss"]))
            return rows
        if parts[0] == "concurrent":
            n, pages = map(int, parts[-1].split("x"))
            clients = [client() for _ in range(n)]
            bases = [new_draft(k, pages, "ai" in parts) for k in clients]
            with ThreadPoolExecutor(n) as pool:
                rows = list(pool.map(finish, clients, bases))
            for k in clients:
                k.close()
            return rows
        if parts[0] == "photos":
            n, count = map(int, parts[1].split("x") if "x" in parts[1] else ("1", parts[1]))
            shots = [image((2400, 1800), quality=60) for _ in range(count)]
            clients = [client() for _ in range(n)]
            bases = [new_draft(k, 9, kind="seminar") for k in clients]
            for k, base in zip(clients, bases):
                for i, shot in enumerate(shots):
                    r = k.post(base + "/files", files={"file": (f"p{i}.jpg", shot, "image/jpeg")})
                    if r.status_code != 200:
                        return [{"ok": False, "status": r.status_code, "error": r.text[:200]}]
            with ThreadPoolExecutor(n) as pool:
                rows = list(pool.map(finish, clients, bases))
            for i, row in enumerate(rows):
                if row.get("status") == 503:  # Admission control: the student retries later.
                    rows[i] = dict(finish(clients[i], bases[i]), deferred=True)
            for k in clients:
                k.close()
            return rows
        if parts[0] == "mixed":
            # A photo-heavy render while another student uploads large images.
            shots = [image((2400, 1800), quality=60) for _ in range(8)]
            base = new_draft(c, 9, kind="seminar")
            for i, shot in enumerate(shots):
                r = c.post(base + "/files", files={"file": (f"p{i}.jpg", shot, "image/jpeg")})
                if r.status_code != 200:
                    return [{"ok": False, "status": r.status_code, "error": r.text[:200]}]
            big = [("image/png", image((5000, 4000), "PNG", noise=False)),
                   ("image/png", image((3500, 3500), "PNG", noise=False)),
                   ("image/jpeg", image((8000, 6000), noise=False))]
            others = [client() for _ in range(3)]
            targets = [new_draft(k, 9, kind="seminar") for k in others]
            stop = threading.Event()

            def upload(i):
                codes, n = [], i
                while not stop.is_set() or not codes:
                    mime, data = big[n % len(big)]
                    r = others[i].post(targets[i] + "/files", files={"file": ("big", data, mime)})
                    codes.append(r.status_code)
                    if r.status_code == 200:
                        for f in r.json()["files"]:
                            others[i].delete(f"{targets[i]}/files/{f['id']}")
                    n += 1
                    stop.wait(0.5)
                return {"ok": set(codes) == {200}, "uploads": len(codes), "statuses": sorted(set(codes))}

            with ThreadPoolExecutor(4) as pool:
                job = pool.submit(finish, c, base)
                job.add_done_callback(lambda _: stop.set())
                rows = [f.result() for f in [job] + [pool.submit(upload, i) for i in range(3)]]
            for k in others:
                k.close()
            return rows
        if parts[0] == "bigphoto":
            base = new_draft(c, 9, kind="seminar")
            rows = []
            for size, fmt, mime in (((8000, 6000), "JPEG", "image/jpeg"), ((5000, 4000), "PNG", "image/png"), ((3500, 3500), "PNG", "image/png"), ((9000, 9000), "PNG", "image/png")):
                data = image(size, fmt, noise=False)
                r = c.post(base + "/files", files={"file": ("big", data, mime)})
                rows.append({"ok": r.status_code in (200, 400), "status": r.status_code,
                             "image": f"{fmt} {size[0]}x{size[1]}", "uploadKiB": len(data) // 1024,
                             "peakAfter": c.get("/__profile").json()["peak"]})
            return rows
    raise SystemExit(f"unknown case {case}")


def run_case(case, args):
    import httpx
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    data = tempfile.mkdtemp(prefix="hostprof-")
    log = open(Path(data) / "server.log", "w")
    cmd = [sys.executable, __file__, "unused", "--serve", "--case", case, "--port", str(port), "--data", data,
           "--memory", str(args.memory), "--cpu", str(args.cpu)]
    proc = subprocess.Popen(cmd, stdout=log, stderr=log, cwd=m.ROOT)
    url = f"http://127.0.0.1:{port}"
    row = {"case": case}
    began = time.perf_counter()
    try:
        with httpx.Client(base_url=url, timeout=120, trust_env=False) as probe:
            while True:
                if proc.poll() is not None or time.perf_counter() - began > 600:
                    raise RuntimeError("server did not start")
                try:
                    if probe.get("/api/health").status_code == 200:
                        break
                except httpx.HTTPError:
                    pass
                time.sleep(0.5)
            idle = probe.get("/__profile").json()
            row.update(limits=idle["limits"], startupSeconds=round(time.perf_counter() - began, 1),
                       idleRssMiB=idle["rss"])
            t = time.perf_counter()
            row["runs"] = drive(case, url)
            wall = time.perf_counter() - t
            end = probe.get("/__profile").json()
        cpu = end["cpu"] - idle["cpu"]
        disk = sum(f.stat().st_size for f in Path(data).rglob("*") if f.is_file())
        row.update(ok=all(r["ok"] for r in row["runs"]), peakRssMiB=end["peak"], peakCommitMiB=end["peakCommit"],
                   endRssMiB=end["rss"], wallSeconds=round(wall, 1), cpuSeconds=round(cpu, 1),
                   cpuCoresUsed=round(cpu / wall, 3), diskMiB=round(disk / MIB, 1), threads=end["threads"],
                   blockedNetwork=end["blocked"])
    except Exception as exc:
        row.update(ok=False, error=f"{type(exc).__name__}: {exc}", exitCode=proc.poll())
        log.flush()
        row["log"] = (Path(data) / "server.log").read_text(errors="replace")[-800:]
    finally:
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True)
        else:
            proc.kill()
        proc.wait()
        log.close()
        shutil.rmtree(data, ignore_errors=True)
    return row


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("out", type=Path)
    p.add_argument("--cases", default=",".join(DEFAULT))
    p.add_argument("--memory", type=int, default=512, help="MiB, 0 for none")
    p.add_argument("--cpu", type=float, default=0.1, help="cores, 0 for none")
    for name, kind in (("--case", str), ("--port", int), ("--data", str)):
        p.add_argument(name, type=kind, help=argparse.SUPPRESS)
    p.add_argument("--serve", action="store_true", help=argparse.SUPPRESS)
    args = p.parse_args()
    if args.serve:
        return serve(args)
    sys.path.insert(0, str(m.ROOT))
    report = {"host": platform.platform(), "python": platform.python_version(),
              "server": "uvicorn, 1 worker, limit-concurrency 100, keep-alive 5",
              "rssMeaning": "peak working set" if os.name == "nt" else "VmHWM", "cases": []}
    for case in args.cases.split(","):
        row = run_case(case, args)
        report["cases"].append(row)
        print(json.dumps(row), flush=True)
        args.out.write_text(json.dumps(report, indent=1), encoding="utf-8")
    return 0 if all(r["ok"] for r in report["cases"]) else 1


if __name__ == "__main__":
    sys.exit(main())
