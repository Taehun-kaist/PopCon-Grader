"""PopCon 웹 앱: 브라우저에서 노래를 올리면 그 자리에서 8개 요소를 분석해 보드를 보여 준다.

    python -m popcon_eval.app            # http://localhost:8781

- 첫 화면에서 노래 파일(+ 프롬프트, 없어도 됨)을 올린다
- 서버(이 컴퓨터)가 분석한다. 진행 단계가 화면에 표시된다. 한 번에 한 곡씩 차례로 처리한다(GPU 하나)
- 끝나면 그 곡의 보드로 넘어간다. 지난 분석은 첫 화면 목록에 남는다
- 이 컴퓨터에서만 열리게 127.0.0.1에만 연다. 올린 노래는 popcon_eval/uploads/, 결과는 popcon_eval/out/<id>/
표준 라이브러리만 쓴다(추가 설치 없음). 모델은 서버를 켤 때 한 번 불러 두고 계속 쓴다.
"""

from __future__ import annotations

import argparse
import json
import mimetypes
import queue
import re
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote

from .board import OUT, render
from .board_analyze import STEPS, analyze
from .http_range import send_file

ROOT = Path(__file__).parent
UPLOADS = ROOT / "uploads"
INDEX = ROOT / "app_index.html"
MAX_BYTES = 300 * 1024 * 1024
AUDIO_EXT = {".mp3", ".wav", ".flac", ".ogg", ".m4a", ".aac", ".aif", ".aiff"}

JOBS: dict[str, dict] = {}
Q: queue.Queue = queue.Queue()
LOCK = threading.Lock()


def safe_name(name: str) -> str:
    name = Path(name).name
    stem, ext = Path(name).stem, Path(name).suffix.lower()
    stem = re.sub(r"[^\w가-힣ㄱ-ㅎㅏ-ㅣ\- ]+", "_", stem).strip(" ._") or "song"
    return stem[:60] + ext


def worker() -> None:
    while True:
        jid = Q.get()
        job = JOBS[jid]
        job.update(state="running", started=time.time())

        def progress(i, name):
            job.update(step_index=i, step=name)

        try:
            res = analyze(Path(job["audio"]), job["prompt"] or None, progress=progress)
            job.update(step_index=len(STEPS), step="보드 만들기")
            res["meta"]["name"] = job["title"]
            res["meta"]["uploaded"] = job["created"]
            render(res, Path(job["audio"]), OUT / jid)
            job.update(state="done", finished=time.time(), board=f"/board/{jid}/board.html")
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            job.update(state="error", error=f"{type(e).__name__}: {e}", finished=time.time())
        Q.task_done()


def past_boards() -> list[dict]:
    out = []
    for d in OUT.iterdir() if OUT.exists() else []:
        f = d / "board.json"
        if not f.exists():
            continue
        try:
            m = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        out.append({"id": d.name, "name": m["meta"].get("name", d.name), "prompt": m["requirements"].get("prompt"),
                    "duration": m["meta"].get("duration"), "time": f.stat().st_mtime, "board": f"/board/{d.name}/board.html"})
    return sorted(out, key=lambda x: -x["time"])


class Handler(BaseHTTPRequestHandler):
    def _send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, code: int = 200) -> None:
        self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def do_GET(self):  # noqa: N802
        path = unquote(self.path.split("?", 1)[0])
        if path in ("/", "/index.html"):
            return self._send(200, INDEX.read_bytes(), "text/html; charset=utf-8")
        if path == "/api/list":
            with LOCK:
                running = [{k: j[k] for k in ("id", "title", "prompt", "state", "step", "step_index")} for j in JOBS.values()
                           if j["state"] in ("queued", "running")]
            return self._json({"boards": past_boards(), "running": running, "steps": STEPS})
        m = re.fullmatch(r"/api/job/([\w\-]+)", path)
        if m:
            job = JOBS.get(m.group(1))
            if not job:
                return self._json({"error": "없는 작업"}, 404)
            now = time.time()
            ahead = sum(1 for j in JOBS.values() if j["state"] == "queued" and j["created"] < job["created"])
            return self._json({**{k: v for k, v in job.items() if k != "audio"}, "steps": STEPS, "ahead": ahead,
                               "elapsed": round(now - job.get("started", now), 1) if job.get("started") else 0})
        m = re.fullmatch(r"/board/([\w\-]+)/([\w\-.]+)", path)
        if m:
            f = (OUT / m.group(1) / m.group(2)).resolve()
            if OUT.resolve() not in f.parents or not f.is_file():
                return self._send(404, b"not found", "text/plain")
            ctype = mimetypes.guess_type(f.name)[0] or "application/octet-stream"
            if ctype.startswith("text/"):
                ctype += "; charset=utf-8"
            # 오디오 플레이어가 곡 중간으로 건너뛸 때 그 부분만 달라고 하므로 구간 요청을 받아 준다
            return send_file(self, f, ctype)
        self._send(404, b"not found", "text/plain")

    def do_POST(self):  # noqa: N802
        if self.path != "/api/analyze":
            return self._send(404, b"not found", "text/plain")
        n = int(self.headers.get("Content-Length", 0))
        if n <= 0 or n > MAX_BYTES:
            return self._json({"error": "파일이 비었거나 너무 큽니다 (300MB까지)"}, 400)
        name = safe_name(unquote(self.headers.get("X-Filename", "song.mp3")))
        if Path(name).suffix.lower() not in AUDIO_EXT:
            return self._json({"error": f"지원하지 않는 형식입니다: {Path(name).suffix} (mp3, wav, flac, ogg, m4a 등)"}, 400)
        prompt = unquote(self.headers.get("X-Prompt", "")).strip()
        data = self.rfile.read(n)
        jid = time.strftime("%Y%m%d-%H%M%S") + "-" + re.sub(r"[^\w\-]", "_", Path(name).stem)[:30]
        d = UPLOADS / jid
        d.mkdir(parents=True, exist_ok=True)
        (d / name).write_bytes(data)
        with LOCK:
            JOBS[jid] = {"id": jid, "title": Path(name).stem, "prompt": prompt, "audio": str(d / name), "state": "queued",
                         "step": "대기 중", "step_index": -1, "created": time.time()}
        Q.put(jid)
        self._json({"id": jid})

    def log_message(self, fmt, *args):
        if "/api/job/" not in str(args[0] if args else ""):
            super().log_message(fmt, *args)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8781)
    a = ap.parse_args()
    threading.Thread(target=worker, daemon=True).start()
    print(f"PopCon 분석 앱: http://localhost:{a.port}", flush=True)
    ThreadingHTTPServer(("127.0.0.1", a.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
