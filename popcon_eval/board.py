"""분석 보드: 곡 하나(+ 프롬프트, 없어도 됨) → 8개 요소를 한 화면에 정리한 HTML.

    python -m popcon_eval.board --audio 곡.mp3 --prompt "funk, 110 bpm, brass section"
    python -m popcon_eval.board --audio 아무곡.mp3                      # 프롬프트 없이 측정만

출력 (기본 popcon_eval/out/<곡 이름>/): board.html, board.json, 음원 사본
보드를 열 때 같은 폴더의 음원을 불러오므로 폴더째 연다.
"""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

from .board_analyze import analyze

TEMPLATE = Path(__file__).parent / "board_template.html"
OUT = Path(__file__).parent / "out"


def render(res: dict, audio: Path, out: Path, template: Path = TEMPLATE) -> Path:
    out.mkdir(parents=True, exist_ok=True)
    audio_name = "audio" + audio.suffix.lower()
    if audio.resolve() != (out / audio_name).resolve():
        shutil.copyfile(audio, out / audio_name)
    (out / "board.json").write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
    data = json.dumps(res, ensure_ascii=False).replace("</", "<\\/")
    html = template.read_text(encoding="utf-8").replace("__DATA__", data).replace("__AUDIO__", audio_name)
    page = out / "board.html"
    page.write_text(html, encoding="utf-8")
    return page


def main() -> None:
    ap = argparse.ArgumentParser(description="곡 하나 → 8개 요소 분석 보드")
    ap.add_argument("--audio", required=True)
    ap.add_argument("--prompt", default=None)
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    audio = Path(a.audio).resolve()
    out = Path(a.out) if a.out else OUT / audio.stem
    res = analyze(audio, a.prompt)
    page = render(res, audio, out)
    print(f"-> {page}")


if __name__ == "__main__":
    from . import exit_now

    main()
    exit_now()
