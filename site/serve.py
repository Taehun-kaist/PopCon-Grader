"""PopCon 사이트 서버 (메인).

    python site/serve.py 8790

- site/ 폴더의 화면 파일을 보낸다
- 분석도 이 서버가 직접 한다: 노래 올리기(/api/analyze), 진행 확인(/api/job/<id>), 지난 분석 목록(/api/list).
  분석 순서·저장 위치는 popcon_eval.app 과 같다 (올린 노래 popcon_eval/uploads/, 결과 popcon_eval/out/<id>/).
  popcon_eval.app 서버를 따로 켜지 않아도 된다
- /board/<id>/<파일> 은 popcon_eval/out/ 에서 바로 읽는다 (곡 중간으로 건너뛸 수 있게 구간 요청을 받음)
모델은 첫 곡을 분석할 때 불러 두고 계속 쓴다. 한 번에 한 곡씩 차례로 처리한다(GPU 하나).
"""

from __future__ import annotations

import mimetypes
import re
import sys
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote

SITE = Path(__file__).resolve().parent
ROOT = SITE.parent
sys.path.insert(0, str(ROOT))
from popcon_eval import app as A  # noqa: E402
from popcon_eval.http_range import send_file  # noqa: E402

OUT = ROOT / "popcon_eval" / "out"
mimetypes.add_type("image/svg+xml", ".svg")
mimetypes.add_type("font/woff2", ".woff2")
mimetypes.add_type("text/javascript", ".js")


class Handler(A.Handler):
    """/api/... 는 분석 앱(popcon_eval.app)의 처리를 그대로 쓰고, 나머지는 새 사이트 파일."""

    def do_POST(self):  # noqa: N802
        if self.path == "/api/analyze":
            return super().do_POST()
        self._send(404, b"not found", "text/plain")

    def do_GET(self):  # noqa: N802
        path = unquote(self.path.split("?", 1)[0])
        if path.startswith("/api/"):
            return super().do_GET()
        m = re.fullmatch(r"/board/([^/]+)/([^/]+)", path)
        if m:
            f = (OUT / m.group(1) / m.group(2)).resolve()
            if OUT.resolve() not in f.parents or not f.is_file():
                return self._send(404, b"not found", "text/plain")
            ctype = mimetypes.guess_type(f.name)[0] or "application/octet-stream"
            if ctype.startswith("text/") or ctype.endswith("json"):
                ctype += "; charset=utf-8"
            return send_file(self, f, ctype)
        if path in ("", "/"):
            path = "/index.html"
        f = (SITE / path.lstrip("/")).resolve()
        if SITE not in f.parents or not f.is_file() or f.suffix == ".py":
            return self._send(404, b"not found", "text/plain")
        ctype = mimetypes.guess_type(f.name)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype.endswith("javascript"):
            ctype += "; charset=utf-8"
        self._send(200, f.read_bytes(), ctype)

    def log_message(self, fmt, *args):
        if "/api/job/" not in str(args[0] if args else ""):
            super().log_message(fmt, *args)


def main() -> None:
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8790
    threading.Thread(target=A.worker, daemon=True).start()
    print(f"PopCon: http://localhost:{port}", flush=True)
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()


if __name__ == "__main__":
    main()
