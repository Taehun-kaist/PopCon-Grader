"""악기 구성이 바뀌는 지점으로 곡을 나누고, 구간마다 주인공 악기를 요약한다 (곡 구조 이름은 쓰지 않음).

1. 악기 구성 벡터: 1초마다 6개 스템의 부분 음량 비중 (partial_loudness.py, 합 = 1)
2. 3초 이동 평균으로 박 단위 주고받기를 펴고, 비중의 제곱근 벡터끼리 내적(Bhattacharyya 계수)으로 유사도 행렬을 만든다
3. Foote (2000) 신규성 곡선: 유사도 행렬 대각선을 따라 체커보드 커널(가우스 감쇠)을 밀어,
   '앞 몇 초와 뒤 몇 초의 악기 구성이 다른 정도'를 잰다. 봉우리 = 구성이 바뀌는 지점
4. 구간마다 평균 비중으로 주인공. 2위가 1위의 75% 이상이면 공동 주인공,
   그중 1초 단위 1위가 2위 악기로 바뀐 시간이 25% 이상이면 '주고받음', 아니면 '함께'

정한 값 (근거 없는 설계값이라 밝혀 둔다): 이동 평균 3초, 커널 반폭 8초, 최소 구간 8초,
봉우리 기준 = 신규성 범위의 15% 이상 돌출, 이웃 구간 Bhattacharyya 계수 0.98 이상이면 합침, 공동 75%, 주고받음 25%.

    python -m popcon_eval.arrangement B05_base_a B04_swap_a
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import numpy as np

from .vocab import CLAP_INST, STEM_OF
from .ribbon import load_pl
from .vocab import COLORS, GRID, SURFACE, TEXT, TEXT2

ROOT = Path(__file__).resolve().parent.parent
SUNO = ROOT / "suno_prompts"
A = SUNO / "analysis"
CACHE = Path(__file__).parent / "cache"
OUT = A / "figures"
LANES = ("drums", "bass", "guitar", "piano", "other", "vocals")
SHORT = {"drums": "드럼", "bass": "베이스", "guitar": "기타", "piano": "피아노", "other": "그 외", "vocals": "보컬"}
NAME = {"drums": "드럼", "bass": "베이스", "guitar": "기타", "piano": "피아노", "other": "그 외\n(금관·현악·신스 등)", "vocals": "보컬"}

SMOOTH_S = 3
KERNEL_HALF_S = 8
MIN_SEG_S = 8
PROMINENCE = 0.15
MERGE_SIM = 0.98
CO_LEAD = 0.75
SWAP_FRAC = 0.25
TOP_Y0, TOP_H = -1.75, 1.9   # 전체 비율 막대 위치·굵기 (악기 줄 2개 정도 굵기)


def shares_matrix(pl: dict) -> tuple[np.ndarray, np.ndarray]:
    X = np.vstack([pl[s] for s in LANES]).T            # (T, 6) sone
    tot = X.sum(axis=1, keepdims=True)
    S = np.where(tot > 0.05, X / np.maximum(tot, 1e-9), 0.0)
    return S, tot[:, 0]


def novelty(S: np.ndarray) -> np.ndarray:
    from scipy.ndimage import uniform_filter1d

    Z = np.sqrt(uniform_filter1d(S, size=SMOOTH_S, axis=0, mode="nearest"))   # 비중의 제곱근: 내적 = Bhattacharyya 계수
    Zn = Z / np.maximum(np.linalg.norm(Z, axis=1, keepdims=True), 1e-9)
    ssm = Zn @ Zn.T
    L = KERNEL_HALF_S
    i = np.arange(-L, L + 1)
    g = np.exp(-0.5 * (i / (L / 2)) ** 2)
    kernel = np.outer(np.sign(i) * g, np.sign(i) * g)
    kernel[L, :] = 0
    kernel[:, L] = 0
    pad = np.pad(ssm, L, mode="edge")
    n = len(S)
    # 같은 쪽(앞-앞, 뒤-뒤) 유사도는 +, 앞-뒤 교차 유사도는 −: 경계에서 커짐
    nov = np.array([np.sum(pad[t:t + 2 * L + 1, t:t + 2 * L + 1] * kernel) for t in range(n)])
    return np.maximum(nov, 0)


def segments(S: np.ndarray) -> list[tuple[int, int]]:
    from scipy.signal import find_peaks

    nov = novelty(S)
    rng = nov.max() - nov.min()
    peaks, _ = find_peaks(nov, distance=MIN_SEG_S, prominence=PROMINENCE * rng if rng > 0 else None)
    bounds = [0] + [int(p) for p in peaks if MIN_SEG_S <= p <= len(S) - MIN_SEG_S] + [len(S)]
    segs = [(bounds[k], bounds[k + 1]) for k in range(len(bounds) - 1)]
    merged = [segs[0]]
    for a, b in segs[1:]:
        pa, pb = merged[-1]
        u, v = S[pa:pb].mean(axis=0), S[a:b].mean(axis=0)
        sim = float(np.sum(np.sqrt(u * v)))  # Bhattacharyya 계수 (1 = 구성 같음)
        if sim >= MERGE_SIM:
            merged[-1] = (pa, b)
        else:
            merged.append((a, b))
    return merged


def summarize(S: np.ndarray, segs: list[tuple[int, int]]) -> list[dict]:
    out = []
    for a, b in segs:
        m = S[a:b].mean(axis=0)
        m = m / max(m.sum(), 1e-9)   # 소리 없는 초가 섞여도 구간 비율 합 = 100%
        order = np.argsort(-m)
        first, second = int(order[0]), int(order[1])
        lead_ts = np.argmax(S[a:b], axis=1)
        swap = float(np.mean(lead_ts == second))
        if m[second] >= CO_LEAD * m[first]:
            kind = "주고받음" if swap >= SWAP_FRAC else "함께"
            label = f"{SHORT[LANES[first]]}·{SHORT[LANES[second]]} {kind}"
        else:
            kind = "주도"
            label = f"{SHORT[LANES[first]]} 주도"
        out.append({"start": a, "end": b, "share": {s: float(m[i]) for i, s in enumerate(LANES)},
                    "lead": LANES[first], "second": LANES[second], "kind": kind, "label": label, "swap_frac": swap})
    return out


def draw(blocks: list[tuple[str, np.ndarray, list[dict], set[str]]], path: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle
    from matplotlib.ticker import FuncFormatter

    plt.rcParams.update({"font.family": ["Malgun Gothic", "DejaVu Sans"], "axes.unicode_minus": False, "font.size": 11,
                         "text.color": TEXT, "axes.labelcolor": TEXT2, "xtick.color": TEXT2, "ytick.color": TEXT2})
    n = len(LANES) + 1
    fig, axes = plt.subplots(len(blocks), 1, figsize=(13, 0.68 * (n + 2) * len(blocks) + 1.4),
                             gridspec_kw={"hspace": 0.5}, squeeze=False)
    fig.patch.set_facecolor(SURFACE)
    for ax, (title, S, segs, requested) in zip(axes[:, 0], blocks):
        ax.set_facecolor(SURFACE)
        T = len(S)
        for seg in segs:
            a, b = seg["start"], seg["end"]
            w = b - a
            # 전체 비율 막대: 곡 전체가 같은 굵기, 구간마다 악기별 비율로 위에서부터 나눠 칠함 (악기 순서 고정)
            y = TOP_Y0
            for s in LANES:
                h = seg["share"][s] * TOP_H
                if h <= 0.002:
                    continue
                ax.add_patch(Rectangle((a + 0.3, y), w - 0.6, h, color=COLORS[s], linewidth=0))
                if seg["share"][s] >= 0.2 and w >= 8:
                    ax.text(a + w / 2, y + h / 2, f"{seg['share'][s] * 100:.0f}%", ha="center", va="center", fontsize=8.5,
                            color="#0b0b0b" if s == "piano" else "#ffffff")
                y += h
            # 좁은 구간은 악기 이름만
            names = SHORT[seg["lead"]] if seg["kind"] == "주도" else f"{SHORT[seg['lead']]}·{SHORT[seg['second']]}"
            label = seg["label"] if w >= 24 else names if w >= 7 else ""
            ax.text(a + w / 2, TOP_Y0 - 0.12, label, ha="center", va="bottom", fontsize=9 if w >= 24 else 8, color=TEXT)
            # 스템 줄: 구간 평균 비중을 계단식 굵기로
            for i, s in enumerate(LANES, start=1):
                h = seg["share"][s] * 0.9
                if h > 0.004:
                    ax.add_patch(Rectangle((a + 0.3, i - h / 2), w - 0.6, h, color=COLORS[s], linewidth=0))
                if seg["share"][s] >= 0.25 and w >= 8:   # 띠가 글자보다 두꺼울 때만 숫자
                    ax.text(a + w / 2, i, f"{seg['share'][s] * 100:.0f}%", ha="center", va="center", fontsize=8.5,
                            color="#0b0b0b" if s == "piano" else "#ffffff")
            ax.axvline(a, color=GRID, linewidth=0.8, zorder=0)
        labels = ["전체 비율"] + [NAME[s] + ("  · 요청" if s in requested else "") for s in LANES]
        ax.set_yticks([TOP_Y0 + TOP_H / 2] + list(range(1, n)), labels)
        for lab, s in zip(ax.get_yticklabels()[1:], LANES):
            if s in requested:
                lab.set_fontweight("bold")
        for i in range(1, n):
            ax.axhline(i, color=GRID, linewidth=0.6, zorder=0)
        ax.set_ylim(n - 0.4, TOP_Y0 - 0.55)
        ax.set_xlim(0, T)
        ax.tick_params(axis="y", length=0)
        for side in ("top", "right", "left"):
            ax.spines[side].set_visible(False)
        ax.spines["bottom"].set_color(GRID)
        ax.xaxis.set_major_formatter(FuncFormatter(lambda x, _p: f"{int(x // 60)}:{int(x % 60):02d}"))
        ax.set_title(title, loc="left", fontsize=12, color=TEXT, pad=26)
    fig.text(0.01, 0.005, "세로선 = 악기 구성이 바뀌는 지점(자동 분할) · 전체 비율 막대와 아래 띠 = 그 구간에서 각 악기가 들리는 비율(부분 음량) · "
             "막대 위 = 비율 1위 · 함께 = 2위가 1위의 75% 이상 · 주고받음 = 그중 1초마다 1위가 자주 바뀜",
             fontsize=9, color=TEXT2)
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=130, bbox_inches="tight", facecolor=SURFACE)
    plt.close(fig)


def corpus_block(key: str):
    log = {json.loads(l)["file"][:-4]: json.loads(l) for l in open(SUNO / "generation_log.jsonl", encoding="utf-8")}
    reqs = {json.loads(l)["prompt_id"]: json.loads(l) for l in open(SUNO / "requirements_v1.jsonl", encoding="utf-8")}
    stem = {r["file"][:-4]: r for r in csv.DictReader(open(A / "stem_summary.csv", encoding="utf-8-sig"))}
    o = log[key]
    _t, pl, _alone = load_pl(CACHE / stem[key]["cache"])
    S, _tot = shares_matrix(pl)
    segs = summarize(S, segments(S))
    requested = {STEM_OF[i["instrument"]] for i in reqs[o["prompt_id"]]["instruments"] if i["instrument"] in STEM_OF}
    if any(i["instrument"] in CLAP_INST for i in reqs[o["prompt_id"]]["instruments"]):
        requested.add("other")
    return (f"{key}   ·   {o['style_prompt']}", S, segs, requested)


if __name__ == "__main__":
    keys = sys.argv[1:] or ["B05_base_a", "B05_swap_a"]
    blocks = [corpus_block(k) for k in keys]
    out = OUT / f"arrangement_{'__'.join(keys)}.png"
    draw(blocks, out)
    for title, S, segs, _r in blocks:
        raw_switch = int(np.sum(np.diff(np.argmax(S, axis=1)) != 0))
        print(f"{title}\n  1초 단위 주인공 바뀜 {raw_switch}번 -> 구간 {len(segs)}개")
        for s in segs:
            print(f"  {s['start']:4d}–{s['end']:4d}s  {s['label']:14}  " +
                  "  ".join(f"{SHORT[k]} {v * 100:.0f}%" for k, v in sorted(s['share'].items(), key=lambda x: -x[1])[:3]))
    print(f"-> {out}")
