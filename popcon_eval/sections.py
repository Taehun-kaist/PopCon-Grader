"""곡 구간 나누기: 비슷한 소리가 되돌아오는 곳을 찾아 구간 A·B·C…로 나눈다.

방법: Laplacian 구조 분해 (McFee & Ellis 2014, ISMIR; librosa 예제 그대로)
  박자 단위 CQT로 반복 행렬(recurrence) + MFCC로 시간 연속성 행렬 -> 섞어 그래프 라플라시안 -> 고유벡터 k개 -> k-평균.
  같은 글자 = 비슷한 소리가 다시 나온 구간. 이름(벌스·코러스)은 주지 않는다.
후처리 (제가 정한 규칙, 근거 없는 값이라 밝혀 둔다)
  - k = 4 (3분 내외 곡)
  - 8초보다 짧은 구간은 앞 구간에 합친다
  - '코러스 추정': 두 번 이상 나오는 글자 중 믹스 음량 평균이 가장 큰 것

    python -m popcon_eval.sections B05_base_a
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
SUNO = ROOT / "suno_prompts"
A = SUNO / "analysis"
CACHE = Path(__file__).parent / "cache"
K = 4
MIN_SEG_S = 8.0
SR = 22_050
HOP = 512


def segment(path: Path, k: int = K) -> list[dict]:
    import librosa
    import scipy.ndimage
    import sklearn.cluster

    y, sr = librosa.load(str(path), sr=SR, mono=True)
    bins_per_octave = 12 * 3
    C = librosa.amplitude_to_db(np.abs(librosa.cqt(y=y, sr=sr, hop_length=HOP, bins_per_octave=bins_per_octave,
                                                    n_bins=7 * bins_per_octave)), ref=np.max)
    _tempo, beats = librosa.beat.beat_track(y=y, sr=sr, hop_length=HOP, trim=False)
    Csync = librosa.util.sync(C, beats, aggregate=np.median)
    beat_times = librosa.frames_to_time(librosa.util.fix_frames(beats, x_min=0), sr=sr, hop_length=HOP)
    R = librosa.segment.recurrence_matrix(Csync, width=3, mode="affinity", sym=True)
    Rf = librosa.segment.timelag_filter(scipy.ndimage.median_filter)(R, size=(1, 7))
    mfcc = librosa.feature.mfcc(y=y, sr=sr, hop_length=HOP)
    Msync = librosa.util.sync(mfcc, beats)
    path_distance = np.sum(np.diff(Msync, axis=1) ** 2, axis=0)
    sigma = np.median(path_distance)
    path_sim = np.exp(-path_distance / sigma)
    R_path = np.diag(path_sim, k=1) + np.diag(path_sim, k=-1)
    deg_path = np.sum(R_path, axis=1)
    deg_rec = np.sum(Rf, axis=1)
    mu = deg_path.dot(deg_path + deg_rec) / np.sum((deg_path + deg_rec) ** 2)
    Aff = mu * Rf + (1 - mu) * R_path
    L = scipy.sparse.csgraph.laplacian(Aff, normed=True)
    _evals, evecs = scipy.linalg.eigh(L)
    evecs = scipy.ndimage.median_filter(evecs, size=(9, 1))
    Cnorm = np.cumsum(evecs ** 2, axis=1) ** 0.5
    X = evecs[:, :k] / (Cnorm[:, k - 1:k] + 1e-12)
    seg_ids = sklearn.cluster.KMeans(n_clusters=k, n_init=10, random_state=0).fit_predict(X)

    # 박자 경계 -> 구간
    bound_beats = 1 + np.flatnonzero(seg_ids[:-1] != seg_ids[1:])
    bound_beats = librosa.util.fix_frames(bound_beats, x_min=0)
    labels = list(seg_ids[bound_beats])
    times = list(beat_times[bound_beats]) + [len(y) / sr]
    segs = [{"start": float(times[i]), "end": float(times[i + 1]), "cluster": int(labels[i])} for i in range(len(labels))]
    segs[0]["start"] = 0.0
    # 짧은 구간 합치기
    merged = []
    for s in segs:
        if merged and (s["end"] - s["start"] < MIN_SEG_S or s["cluster"] == merged[-1]["cluster"]):
            merged[-1]["end"] = s["end"]
        else:
            merged.append(dict(s))
    if len(merged) > 1 and merged[0]["end"] - merged[0]["start"] < MIN_SEG_S:
        merged[1]["start"] = 0.0
        merged.pop(0)
    # 처음 나온 순서대로 A, B, C…
    order = {}
    for s in merged:
        order.setdefault(s["cluster"], chr(ord("A") + len(order)))
    count = {}
    for s in merged:
        s["letter"] = order[s["cluster"]]
        count[s["letter"]] = count.get(s["letter"], 0) + 1
        s["name"] = f"{s['letter']}{count[s['letter']]}"
    # 코러스 추정: 두 번 이상 나오는 글자 중 음량(RMS) 평균 최대
    rms = librosa.feature.rms(y=y, hop_length=HOP)[0]
    rt = librosa.frames_to_time(np.arange(len(rms)), sr=sr, hop_length=HOP)
    loud = {}
    for s in merged:
        m = (rt >= s["start"]) & (rt < s["end"])
        loud.setdefault(s["letter"], []).append(float(20 * np.log10(np.mean(rms[m]) + 1e-9)))
    rep = {l: np.mean(v) for l, v in loud.items() if len(v) >= 2}
    chorus = max(rep, key=rep.get) if rep else None
    for s in merged:
        s["chorus_guess"] = s["letter"] == chorus
    return merged


def song_sections(key: str) -> list[dict]:
    rows = {r["file"][:-4]: r for r in csv.DictReader(open(A / "stem_summary.csv", encoding="utf-8-sig"))}
    out = CACHE / rows[key]["cache"] / "sections.json"
    if out.exists():
        return json.loads(out.read_text(encoding="utf-8"))
    segs = segment(SUNO / "audio" / f"{key}.mp3")
    out.write_text(json.dumps(segs, ensure_ascii=False, indent=1), encoding="utf-8")
    return segs


if __name__ == "__main__":
    for key in sys.argv[1:]:
        for s in song_sections(key):
            print(f"{key} {s['name']:4} {s['start']:6.1f}–{s['end']:6.1f}s{'  ★코러스 추정' if s['chorus_guess'] else ''}")
