"""악기 띠 그림: 악기(스템)마다 줄 하나, 줄 굵기 = 그 순간 그 악기의 부분 음량(다른 악기와 함께 울릴 때 들리는 크기).

- 가로축: 곡 시간(1초 단위 평균). 세로: 스템마다 한 줄(드럼·베이스·기타·피아노·그 외·보컬).
- 진한 띠: 단기 부분 음량(sone), 섞인 곡 안에서 그 악기가 들리는 크기 (partial_loudness.py)
- 옅은 띠: 같은 악기를 혼자 들었을 때의 단기 음량(sone). 진한 띠와의 차이가 다른 악기에 가려진 정도
- 굵기 척도: 곡 안에서 모든 줄이 같은 척도(혼자 음량 상위 1% 값 = 줄 최대 굵기), sone은 '두 배 크게 들림 = 두 배'인 척도
- 맨 위 '주인공' 줄: 그 순간 부분 음량이 가장 큰 스템의 색
- 오른쪽 숫자: 곡 전체 부분 음량 중앙값 / 혼자 음량 중앙값 (sone)

    python -m popcon_eval.partial_loudness B05_base_a B05_swap_a   # 먼저 계산
    python -m popcon_eval.ribbon B05_base_a B05_swap_a
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import numpy as np

from .vocab import CLAP_INST, STEM_OF
from .vocab import COLORS, GRID, SURFACE, TEXT, TEXT2

ROOT = Path(__file__).resolve().parent.parent
SUNO = ROOT / "suno_prompts"
A = SUNO / "analysis"
CACHE = Path(__file__).parent / "cache"
OUT = A / "figures"

LANES = ("drums", "bass", "guitar", "piano", "other", "vocals")
NAME = {"drums": "드럼", "bass": "베이스", "guitar": "기타", "piano": "피아노", "other": "그 외\n(금관·현악·신스 등)", "vocals": "보컬"}
LANE_H = 0.82
BIN_S = 1.0


def load_pl(cache_dir: Path) -> tuple[np.ndarray, dict, dict]:
    """1초 평균 (시각, 부분 음량 {스템: 배열}, 혼자 음량 {스템: 배열})."""
    d = np.load(cache_dir / "partial_loudness.npz")
    names = [str(n) for n in d["names"]]
    t = d["times"]
    edges = np.arange(0, t[-1] + BIN_S, BIN_S)
    idx = np.digitize(t, edges) - 1
    nb = len(edges) - 1
    cnt = np.maximum(np.bincount(idx, minlength=nb)[:nb], 1)

    def binned(x):
        return np.bincount(idx, weights=x, minlength=nb)[:nb] / cnt

    pl = {n: binned(d["stpl"][i]) for i, n in enumerate(names)}
    alone = {n: binned(d["stl"][i]) for i, n in enumerate(names)}
    return edges[:-1] + BIN_S / 2, pl, alone


def draw(blocks: list[tuple[str, np.ndarray, dict, dict, set[str]]], path: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import FuncFormatter

    plt.rcParams.update({"font.family": ["Malgun Gothic", "DejaVu Sans"], "axes.unicode_minus": False, "font.size": 11,
                         "text.color": TEXT, "axes.labelcolor": TEXT2, "xtick.color": TEXT2, "ytick.color": TEXT2})
    n = len(LANES) + 1
    fig, axes = plt.subplots(len(blocks), 1, figsize=(13, 0.62 * n * len(blocks) + 1.4),
                             gridspec_kw={"hspace": 0.45}, squeeze=False)
    fig.patch.set_facecolor(SURFACE)
    for ax, (title, t, pl, alone, requested) in zip(axes[:, 0], blocks):
        ax.set_facecolor(SURFACE)
        dt = t[1] - t[0]
        scale = max(np.percentile(np.concatenate([alone[s] for s in LANES]), 99), 1e-6)
        stack = np.vstack([pl[s] for s in LANES])
        lead = np.argmax(stack, axis=0)
        on = stack.max(axis=0) > 0.05
        ax.bar(t[on], 0.6, width=dt, bottom=-0.3, color=[COLORS[LANES[k]] for k in lead[on]], linewidth=0)
        labels = ["주인공"]
        for i, s in enumerate(LANES, start=1):
            ax.axhline(i, color=GRID, linewidth=0.8, zorder=0)
            h_alone = np.minimum(alone[s] / scale, 1) * LANE_H / 2
            h_pl = np.minimum(pl[s] / scale, 1) * LANE_H / 2
            ax.fill_between(t, i - h_alone, i + h_alone, color=COLORS[s], alpha=0.22, linewidth=0)
            ax.fill_between(t, i - h_pl, i + h_pl, color=COLORS[s], linewidth=0)
            ax.text(1.006, i, f"{np.median(pl[s]):.1f} / {np.median(alone[s]):.1f}", transform=ax.get_yaxis_transform(),
                    va="center", fontsize=10, color=TEXT2)
            labels.append(NAME[s] + ("  · 요청" if s in requested else ""))
        ax.text(1.006, 0, "부분 / 혼자\n(sone, 중앙값)", transform=ax.get_yaxis_transform(), va="center", fontsize=9, color=TEXT2)
        ax.set_yticks(range(n), labels)
        for lab, s in zip(ax.get_yticklabels()[1:], LANES):
            if s in requested:
                lab.set_fontweight("bold")
        ax.set_ylim(n - 0.45, -0.55)
        ax.set_xlim(t[0] - dt / 2, t[-1] + dt / 2)
        ax.tick_params(axis="y", length=0)
        for side in ("top", "right", "left"):
            ax.spines[side].set_visible(False)
        ax.spines["bottom"].set_color(GRID)
        ax.xaxis.set_major_formatter(FuncFormatter(lambda x, _p: f"{int(x // 60)}:{int(x % 60):02d}"))
        ax.set_title(title, loc="left", fontsize=12, color=TEXT)
    fig.text(0.01, 0.005, "진한 띠 = 부분 음량(섞인 곡 안에서 들리는 크기, Glasberg & Moore 2005) · 옅은 띠 = 그 악기만 들었을 때 · "
             "차이 = 다른 악기에 가려진 정도 · 주인공 = 부분 음량 최대 · 재생 75 dB SPL 가정", fontsize=9, color=TEXT2)
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=130, bbox_inches="tight", facecolor=SURFACE)
    plt.close(fig)


def corpus_block(key: str):
    log = {json.loads(l)["file"][:-4]: json.loads(l) for l in open(SUNO / "generation_log.jsonl", encoding="utf-8")}
    reqs = {json.loads(l)["prompt_id"]: json.loads(l) for l in open(SUNO / "requirements_v1.jsonl", encoding="utf-8")}
    stem = {r["file"][:-4]: r for r in csv.DictReader(open(A / "stem_summary.csv", encoding="utf-8-sig"))}
    o = log[key]
    t, pl, alone = load_pl(CACHE / stem[key]["cache"])
    requested = {STEM_OF[i["instrument"]] for i in reqs[o["prompt_id"]]["instruments"] if i["instrument"] in STEM_OF}
    if any(i["instrument"] in CLAP_INST for i in reqs[o["prompt_id"]]["instruments"]):
        requested.add("other")
    return (f"{key}   ·   {o['style_prompt']}", t, pl, alone, requested)


if __name__ == "__main__":
    keys = sys.argv[1:] or ["B05_base_a", "B05_swap_a"]
    out = OUT / f"ribbon_{'__'.join(keys)}.png"
    draw([corpus_block(k) for k in keys], out)
    print(f"-> {out}")
