"""코드 진행 묶음: 구조 구간 안을 4마디(또는 8마디) 단위로 자르고, 화음 소리가 닮은 단위끼리 '진행1·진행2…'로 묶는다.

검출한 코드 이름은 박마다 흔들리므로(조 밖 코드가 잠깐 끼는 등) 이름이 같은지로 묶지 않고,
반 마디마다의 크로마(12음 세기)가 닮았는지로 묶는다.

- 마디: Beat This!(CPJKU, MIT)가 낸 마디 첫 박을 그대로 씀. 마디마다 길이가 달라도 됨(2/4 한 마디가 끼는 곡 등)
  · 마디가 1.6초보다 짧으면(박이 실제의 2배로 잡힌 곡) 두 개를 한 마디로 봄. 짝은 코드가 바뀌는 자리가 더 많이 맞는 쪽
  · 못갖춘마디: 첫 마디 첫 박 앞에 한 마디보다 짧은 박이 있으면 따로 떼어 '못갖춘마디' 칸으로 둠
  · 마디 첫 박이 없으면(모델 없음) 예전 방식: 박 4개 = 1마디, 첫 박은 코드가 바뀌는 박이 가장 많이 몰리는 자리
- 단위 길이: 반 마디 크로마가 4마디 뒤와 8마디 뒤 중 어디서 더 닮는지로 4마디·8마디 중 고름
- 닮음: 곡 평균 크로마를 뺀 뒤(조성 공통 성분 제거) 반 마디끼리의 코사인 유사도 평균. THRESH 이상이면 같은 진행
- 대표 코드: 같은 진행으로 묶인 단위들의 반 마디 크로마를 평균 내어 장·단 3화음 틀에 맞춘 코드
"""

from __future__ import annotations

import numpy as np

NOTES = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]
THRESH = 0.45   # 같은 진행으로 볼 닮음(경험값)
FAST_BAR_S = 1.6  # 마디가 이보다 짧으면 두 개를 한 마디로 봄


def _templates():
    names, T = [], []
    for k in range(12):
        for q, iv in (("", (0, 4, 7)), ("m", (0, 3, 7))):
            v = np.zeros(12)
            v[[(k + i) % 12 for i in iv]] = 1
            T.append(v / np.linalg.norm(v))
            names.append(NOTES[k] + q)
    return names, np.array(T)


NAMES, TPL = _templates()


def _chord(v) -> str:
    return NAMES[int(np.argmax(TPL @ (v / (np.linalg.norm(v) + 1e-9))))] if np.any(v) else "N"


def _bars_beat_this(edges, m, labels, voiced, downbeats, beats):
    """마디 첫 박(초) → 박 칸 번호 목록. 못갖춘마디(박 칸 번호 구간, Beat This 박 수)도 함께 돌려줌."""
    grid = np.asarray(edges[:m])
    snap = lambda t: int(np.argmin(np.abs(grid - t)))  # noqa: E731
    db = np.sort(np.asarray(downbeats, dtype=float))
    if len(db) < 4:
        return None
    # 1 기준 마디 길이 L0: 마디 간격 중 ±12% 안에 전체의 20% 이상이 모이는 가장 짧은 값
    #   (모델이 곡 중간에 마디를 2배 길이로 잡는 일이 있어, 짧은 쪽을 기준으로 긴 마디를 나눔)
    iv = np.diff(db)
    common = [v for v in np.sort(iv) if np.mean(np.abs(iv / v - 1) < 0.12) >= 0.2]
    L0 = float(np.median(iv[np.abs(iv / common[0] - 1) < 0.12])) if common else float(np.median(iv))
    t = [db[0]]
    for a, b in zip(db[:-1], db[1:]):
        k = int(round((b - a) / L0))
        if k >= 2 and abs((b - a) / L0 - k) < 0.3:
            t += [a + (b - a) * j / k for j in range(1, k)]
        if b - t[-1] >= 0.5 * L0:
            t.append(b)  # 반 마디도 안 되는 간격은 버림
    db, split = np.array(t), len(t) - len(downbeats)
    # 2 마디가 너무 짧으면(박이 2배로 잡힌 곡) 두 개를 한 마디로. 짝은 코드가 바뀌는 자리가 더 많이 맞는 쪽
    changes = lambda k: int(0 < k < m and labels[k] != labels[k - 1] and voiced[k] and voiced[k - 1])  # noqa: E731
    merged = L0 < FAST_BAR_S
    if merged:
        p = max((0, 1), key=lambda q: sum(changes(snap(x)) for x in db[q::2]))
        db, L0 = db[p::2], L0 * 2
    # 3 첫 마디 앞: 한 마디 가까이(90% 이상) 되면 마디를 앞에 덧붙이고, 그보다 짧으면 못갖춘마디
    bt = np.asarray(beats, dtype=float)
    first = float(bt[0]) if len(bt) else db[0]
    db = list(db)
    while db[0] - first >= 0.9 * L0:
        db.insert(0, db[0] - L0)
    ks = sorted({snap(x) for x in db})
    pickup = None
    if first < db[0] - 0.15 * L0:
        kp = snap(first)
        if kp < ks[0] and voiced[kp:ks[0]].any():
            n = int(np.sum(bt < db[0] - 0.05))
            n = (n // 2 if n % 2 == 0 else n / 2) if merged else n  # 박이 2배로 잡힌 곡은 모델 박 2개 = 1박
            pickup = (kp, ks[0], n, round(first, 2))
    # 4 끝: 마지막 마디 첫 박 뒤가 길면 기준 길이로 더 자름
    L = int(np.median(np.diff(ks))) if len(ks) > 1 else 4
    while ks[-1] + L < m - L // 2:
        ks.append(ks[-1] + L)
    bars = list(zip(ks, ks[1:] + [m]))
    return bars, pickup, {"source": "beat_this", "merged": bool(merged), "bar_s": round(L0, 2), "split": split}


def _bars_legacy(m, labels, voiced):
    bar = 4
    ch = [k for k in range(1, m) if labels[k] != labels[k - 1] and voiced[k] and voiced[k - 1]]
    hist = np.bincount(np.array(ch, dtype=int) % bar, minlength=bar) if ch else np.ones(bar, dtype=int)
    phase = int(np.argmax(hist))
    ks = [0] + [k for k in range(phase, m, bar) if k > 0]
    return list(zip(ks, ks[1:] + [m])), None, {"source": "chord_changes", "merged": False, "phase": phase,
                                               "phase_hist": hist.tolist(), "beats_per_bar": bar}


def analyze(C: np.ndarray, edges: np.ndarray, labels: list[str], form: list[dict],
            downbeats=None, beats=None) -> dict | None:
    """C: (12, m) 박 구간별 크로마(정규화), edges: 구간 경계 시각(m+1개), labels: 구간별 검출 코드, form: SongFormer 구간.
    downbeats·beats: Beat This!가 낸 마디 첫 박·박 시각(초). 없으면 예전 방식으로 마디를 정함."""
    m = C.shape[1]
    if m < 16 or not form:
        return None
    voiced = np.array([lb != "N" for lb in labels])
    Cc = C - C[:, voiced].mean(axis=1, keepdims=True) if voiced.any() else C.copy()
    Cc = Cc / (np.linalg.norm(Cc, axis=0, keepdims=True) + 1e-9)

    got = _bars_beat_this(edges, m, labels, voiced, downbeats, beats) if downbeats is not None and beats is not None else None
    bars, pickup, meter = got or _bars_legacy(m, labels, voiced)
    nb = len(bars)
    bar_start_t = np.array([edges[a] for a, _ in bars])

    # 반 마디 칸 (마디마다 2칸; 박이 1개뿐인 마디는 1칸)
    def halves(a, b):
        if b - a < 2:
            return [(a, b)]
        mid = a + int(round((b - a) / 2))
        return [(a, mid), (mid, b)]

    def slot_vecs(sl):
        V = np.array([Cc[:, a:b].mean(axis=1) for a, b in sl])
        R = np.array([C[:, a:b].mean(axis=1) for a, b in sl])
        on = np.array([voiced[a:b].mean() >= 0.5 for a, b in sl])
        V = V / (np.linalg.norm(V, axis=1, keepdims=True) + 1e-9)
        return V, R, on

    # 단위 길이: 4마디 뒤 vs 8마디 뒤 닮음
    all_sl = [h for a, b in bars for h in halves(a, b)]
    Va, _, ona = slot_vecs(all_sl)

    def lag_sim(L):
        k = np.arange(max(0, len(Va) - L))
        ok = ona[k] & ona[k + L]
        return float(np.mean(np.sum(Va[k] * Va[k + L], axis=1)[ok])) if ok.any() else 0.0

    s4, s8 = lag_sim(8), lag_sim(16)
    UB = 8 if s8 > s4 + 0.08 else 4

    # 구간 경계 → 가장 가까운 마디 첫 박, 구간마다 UB 마디씩
    secs = sorted(form, key=lambda s: s["start"])
    B = [int(np.argmin(np.abs(bar_start_t - s["start"]))) for s in secs] + [nb]
    B[0] = 0
    units = []
    if pickup:
        a, b, n, _ = pickup
        s0 = next((s for s in secs if s.get("label") != "silence"), secs[0])
        units.append({"bars": [(a, b)], "section": s0.get("label"), "section_ko": s0.get("ko"), "pickup": n})
    for s, x, y in zip(secs, B[:-1], B[1:]):
        if y <= x or s.get("label") == "silence":
            continue
        n_full, rem = divmod(y - x, UB)
        cuts = [x + UB * i for i in range(n_full + 1)] if n_full else [x]
        if not n_full or rem >= UB // 2:
            cuts.append(y)
        else:
            cuts[-1] = y
        for p, q in zip(cuts[:-1], cuts[1:]):
            units.append({"bars": bars[p:q], "section": s.get("label"), "section_ko": s.get("ko")})

    for u in units:
        u["a"], u["b"] = u["bars"][0][0], u["bars"][-1][1]
        u["sl"] = [h for a, b in u["bars"] for h in halves(a, b)]
        u["V"], u["R"], u["on"] = slot_vecs(u["sl"])

    def sim(u, cen, cen_on) -> float:
        n = min(len(u["V"]), len(cen))
        if n < max(len(u["V"]), len(cen)) // 2:
            return -1.0
        ok = u["on"][:n] & cen_on[:n]
        if ok.sum() < max(2, n // 2):
            return -1.0
        c = cen[:n] / (np.linalg.norm(cen[:n], axis=1, keepdims=True) + 1e-9)
        return float(np.mean(np.sum(u["V"][:n] * c, axis=1)[ok]))

    # 앞에서부터 차례로: 가장 닮은 묶음이 THRESH 이상이면 그 묶음에, 아니면 새 묶음 (못갖춘마디는 묶지 않음)
    groups: list[dict] = []
    for i, u in enumerate(units):
        if u.get("pickup") or u["on"].mean() < 0.3:
            u["g"] = None
            continue
        best, bs = None, THRESH
        for g in groups:
            s_ = sim(u, g["sum"], g["cnt"] > 0)
            if s_ >= bs:
                best, bs = g, s_
        if best is None:
            best = {"sum": np.zeros((len(u["V"]), 12)), "rsum": np.zeros((len(u["V"]), 12)), "cnt": np.zeros(len(u["V"])),
                    "members": []}
            groups.append(best)
        n = min(len(u["V"]), len(best["sum"]))
        w = u["on"][:n].astype(float)
        best["sum"][:n] += u["V"][:n] * w[:, None]
        best["rsum"][:n] += u["R"][:n]
        best["cnt"][:n] += w
        best["members"].append(i)
        u["g"] = best
        u["sim"] = round(bs, 3) if len(best["members"]) > 1 else None

    pid, patterns = 0, []
    for g in groups:
        rep = g["rsum"] / max(1, len(g["members"]))
        g["chords"] = [_chord(v) for v in rep]
        if len(g["members"]) >= 2:
            pid += 1
            g["id"], g["name"] = pid, f"진행{pid}"
            patterns.append({"id": pid, "name": g["name"], "count": len(g["members"]), "bars": len(rep) // 2,
                             "chords": g["chords"]})
        else:
            g["id"], g["name"] = 0, None

    T = lambda k: round(float(edges[k]), 2)  # noqa: E731
    out_units = []
    for u in units:
        g = u["g"]
        own = [_chord(v) if on else "N" for v, on in zip(u["R"], u["on"])]
        rep = (g["chords"] + own[len(g["chords"]):])[:len(own)] if g else own
        sl = []
        for (a, b), lab in zip(u["sl"], rep):
            if sl and sl[-1][2] == lab:
                sl[-1][1] = T(b)
            else:
                sl.append([T(a), T(b), lab])
        o = {"start": T(u["a"]), "end": T(u["b"]), "id": g["id"] if g else None, "name": g["name"] if g else None,
             "beats": u["b"] - u["a"], "bars": [[T(a), T(b)] for a, b in u["bars"]], "section": u["section"],
             "section_ko": u["section_ko"], "sim": u.get("sim"), "chords": sl}
        if u.get("pickup"):
            o["pickup"] = u["pickup"]
            o["start"] = o["bars"][0][0] = sl[0][0] = pickup[3]  # 못갖춘마디는 모델이 낸 첫 박 시각부터
        out_units.append(o)
    beat_s = float(np.median(np.diff(edges[1:-1]))) if m > 3 else 0.5
    bb = int(round(np.median([b - a for a, b in bars])))
    return {"meter": meter, "unit_bars": UB, "bar_beats": bb, "unit_beats": UB * bb,
            "bpm": round(60.0 / beat_s, 1) if beat_s > 0 else None,
            "pickup": {"start": pickup[3], "end": T(pickup[1]), "beats": pickup[2]} if pickup else None,
            "downbeats": [round(float(d), 2) for d in downbeats] if downbeats is not None else None,
            "lag_sim": {"4": round(s4, 3), "8": round(s8, 3)}, "threshold": THRESH,
            "units": out_units, "patterns": patterns}
