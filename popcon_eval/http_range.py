"""파일을 보낼 때 구간 요청(Range: bytes=시작-끝)을 지원한다.

브라우저의 오디오 플레이어는 곡 중간으로 건너뛸 때 그 부분만 달라고 요청한다.
서버가 이를 지원하지 않으면(늘 처음부터 전체를 보내면) 크롬은 건너뛰지 못하고 곡 처음으로 돌아간다.
"""

from __future__ import annotations

import re
from pathlib import Path


def send_file(handler, path: Path, ctype: str, head_only: bool = False) -> None:
    """handler: BaseHTTPRequestHandler. 구간 요청이면 206, 아니면 200으로 보낸다."""
    size = path.stat().st_size
    start, end = 0, size - 1
    rng = handler.headers.get("Range")
    m = re.fullmatch(r"bytes=(\d*)-(\d*)", (rng or "").strip())
    partial = bool(m and (m.group(1) or m.group(2)))
    if partial:
        a, b = m.group(1), m.group(2)
        if a:
            start = int(a)
            end = min(int(b), size - 1) if b else size - 1
        else:  # bytes=-N : 끝에서 N바이트
            start = max(0, size - int(b))
        if start > end or start >= size:
            handler.send_response(416)
            handler.send_header("Content-Range", f"bytes */{size}")
            handler.send_header("Content-Length", "0")
            handler.end_headers()
            return
    handler.send_response(206 if partial else 200)
    handler.send_header("Content-Type", ctype)
    handler.send_header("Accept-Ranges", "bytes")
    handler.send_header("Content-Length", str(end - start + 1))
    if partial:
        handler.send_header("Content-Range", f"bytes {start}-{end}/{size}")
    handler.send_header("Cache-Control", "no-store")
    handler.end_headers()
    if head_only:
        return
    with path.open("rb") as f:
        f.seek(start)
        left = end - start + 1
        try:
            while left > 0:
                chunk = f.read(min(1 << 16, left))
                if not chunk:
                    break
                handler.wfile.write(chunk)
                left -= len(chunk)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass  # 브라우저가 건너뛰면서 앞 요청을 끊는 것은 정상
