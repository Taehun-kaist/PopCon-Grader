"""곡 하나 → 8개 요소 분석 결과(JSON). 보드(board.py)가 이걸 그린다. 판정은 하지 않고 측정값만 낸다.

요소와 방법 (첫 버전, 모두 시간축 포함)
  1·2 악기 종류·음량 : Demucs 6스템 + 부분 음량(partial_loudness.py) → 1초마다 비율, 악기 구성 구간(arrangement.py)
       악기 종류 보강 : AudioSet 분류 모델(AST, MIT/ast-finetuned-audioset-10-10-0.4593) 10초 조각별 악기 확률
  3 템포   : librosa 박 추적 → 박 간격으로 시간별 BPM, 전체는 중앙값
  4 장르   : 디스콕스 스타일 400개 분류 모델 MAEST(genre_discogs.py), 10초 조각별 확률
  5 화성   : 조성 = 크로마 평균과 Krumhansl–Kessler 조성 윤곽 상관, 코드 = 박 단위 크로마와 장·단 3화음 틀 + 비터비 평활
             (드럼·보컬 스템을 뺀 소리로)
  6 길이   : 파일 길이
  7 구조   : SongFormer로 인트로·벌스·프리코러스·코러스·브리지·간주·아웃트로 (songform.py)
  8 보컬   : 보컬 스템 부분 음량 비율 + 보컬 스템에 돌린 AST 노래·남성·여성·랩 확률, 여성:남성 비
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

AST_ID = "MIT/ast-finetuned-audioset-10-10-0.4593"
CHUNK_S = 10.0
LANES = ("drums", "bass", "guitar", "piano", "other", "vocals")
STEM_KO = {"drums": "드럼", "bass": "베이스", "guitar": "기타", "piano": "피아노", "other": "그 외", "vocals": "보컬"}

GENRE_KO = {
    "Pop music": "팝", "Hip hop music": "힙합", "Rock music": "록", "Heavy metal": "헤비메탈", "Punk rock": "펑크 록",
    "Grunge": "그런지", "Progressive rock": "프로그레시브 록", "Rock and roll": "로큰롤", "Psychedelic rock": "사이키델릭 록",
    "Rhythm and blues": "알앤비", "Soul music": "소울", "Reggae": "레게", "Country": "컨트리", "Swing music": "스윙",
    "Bluegrass": "블루그래스", "Funk": "펑크", "Folk music": "포크", "Middle Eastern music": "중동 음악", "Jazz": "재즈",
    "Disco": "디스코", "Classical music": "클래식", "Opera": "오페라", "Electronic music": "전자 음악", "House music": "하우스",
    "Techno": "테크노", "Dubstep": "덥스텝", "Drum and bass": "드럼앤베이스", "Electronica": "일렉트로니카",
    "Electronic dance music": "EDM", "Ambient music": "앰비언트", "Trance music": "트랜스",
    "Music of Latin America": "라틴", "Salsa music": "살사", "Flamenco": "플라멩코", "Blues": "블루스",
    "Music for children": "동요", "New-age music": "뉴에이지", "Vocal music": "성악·보컬 음악", "A capella": "아카펠라",
    "Music of Africa": "아프리카 음악", "Afrobeat": "아프로비트", "Christian music": "기독교 음악", "Gospel music": "가스펠",
    "Music of Asia": "아시아 음악", "Carnatic music": "카르나틱", "Music of Bollywood": "볼리우드", "Ska": "스카",
    "Traditional music": "전통 음악", "Independent music": "인디",
}
INST_KO = {
    "Guitar": "기타", "Electric guitar": "일렉 기타", "Bass guitar": "베이스 기타", "Acoustic guitar": "어쿠스틱 기타",
    "Banjo": "밴조", "Mandolin": "만돌린",
    "Ukulele": "우쿨렐레", "Keyboard (musical)": "건반", "Piano": "피아노", "Electric piano": "일렉 피아노",
    "Organ": "오르간", "Electronic organ": "전자 오르간", "Hammond organ": "해먼드 오르간", "Synthesizer": "신디사이저",
    "Sampler": "샘플러", "Harpsichord": "하프시코드", "Percussion": "타악기", "Drum kit": "드럼 세트",
    "Drum machine": "드럼 머신", "Drum": "드럼", "Snare drum": "스네어", "Bass drum": "베이스 드럼", "Cymbal": "심벌",
    "Hi-hat": "하이햇", "Tambourine": "탬버린", "Maraca": "마라카스", "Marimba, xylophone": "마림바·실로폰",
    "Glockenspiel": "글로켄슈필", "Vibraphone": "비브라폰", "Orchestra": "오케스트라", "Brass instrument": "금관",
    "French horn": "호른", "Trumpet": "트럼펫", "Trombone": "트롬본", "Bowed string instrument": "찰현악기",
    "String section": "현악 합주", "Violin, fiddle": "바이올린", "Cello": "첼로",
    "Double bass": "더블베이스", "Wind instrument, woodwind instrument": "목관", "Flute": "플루트",
    "Saxophone": "색소폰", "Clarinet": "클라리넷", "Harp": "하프", "Harmonica": "하모니카", "Accordion": "아코디언",
}
VOCAL_KO = {"Singing": "노래", "Male singing": "남성 노래", "Female singing": "여성 노래", "Choir": "합창",
            "Rapping": "랩", "Humming": "허밍", "Synthetic singing": "합성 음성 노래", "Child singing": "어린이 노래"}
# 요구 악기 -> AST 항목 (여러 개면 그중 최댓값)
REQ_AST = {"drums": ["Drum kit", "Drum machine"], "bass": ["Bass guitar"], "electric guitar": ["Electric guitar"],
           "acoustic guitar": ["Acoustic guitar"], "guitar": ["Guitar", "Electric guitar", "Acoustic guitar"],
           "piano": ["Piano"], "brass section": ["Brass instrument", "Trumpet", "Trombone"], "saxophone": ["Saxophone"],
           "strings": ["String section", "Violin, fiddle", "Cello"], "organ": ["Organ", "Hammond organ", "Electronic organ"],
           "synth pad": ["Synthesizer"], "synthesizer": ["Synthesizer"]}
REQ_STEM = {"drums": "drums", "bass": "bass", "electric guitar": "guitar", "acoustic guitar": "guitar",
            "guitar": "guitar", "piano": "piano"}
GENRE_AS = {"funk": "Funk", "disco": "Disco", "soul": "Soul music", "rock": "Rock music", "pop": "Pop music",
            "jazz": "Jazz", "r&b": "Rhythm and blues", "rnb": "Rhythm and blues", "hip hop": "Hip hop music",
            "hip-hop": "Hip hop music", "house": "House music", "techno": "Techno", "blues": "Blues", "reggae": "Reggae",
            "country": "Country", "metal": "Heavy metal", "punk": "Punk rock", "electronic": "Electronic music",
            "edm": "Electronic dance music", "latin": "Music of Latin America", "gospel": "Gospel music",
            "folk": "Folk music", "ambient": "Ambient music", "classical": "Classical music", "dubstep": "Dubstep",
            "drum and bass": "Drum and bass", "synthwave": "Electronic music", "trap": "Hip hop music",
            "k-pop": "Pop music", "city pop": "Pop music"}
NOTES = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]
KK_MAJOR = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
KK_MINOR = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])


def r(x, n=3):
    return [None if not np.isfinite(v) else round(float(v), n) for v in np.asarray(x, dtype=float)]


# ---------------- AST: 악기·장르·보컬 ----------------

_ast = None


def ast_model():
    global _ast
    if _ast is None:
        import torch
        from transformers import ASTFeatureExtractor, ASTForAudioClassification

        dev = "cuda" if torch.cuda.is_available() else "cpu"
        _ast = (ASTFeatureExtractor.from_pretrained(AST_ID), ASTForAudioClassification.from_pretrained(AST_ID).to(dev).eval(), dev)
    return _ast


def ast_probs(mix_mono: np.ndarray, sr: int) -> tuple[np.ndarray, dict[str, np.ndarray]]:
    """10초 조각마다 527개 항목 확률(시그모이드). 반환: 조각 중심 시각, 항목 이름 -> 확률 배열."""
    import librosa
    import torch

    fe, model, dev = ast_model()
    y = librosa.resample(mix_mono.astype(np.float32), orig_sr=sr, target_sr=16_000)
    n = int(CHUNK_S * 16_000)
    chunks = [y[i:i + n] for i in range(0, max(len(y) - n // 2, 1), n)]
    probs = []
    for k in range(0, len(chunks), 8):
        batch = fe([c for c in chunks[k:k + 8]], sampling_rate=16_000, return_tensors="pt").to(dev)
        with torch.no_grad():
            probs.append(torch.sigmoid(model(**batch).logits).cpu().numpy())
    P = np.concatenate(probs)
    labels = model.config.id2label
    times = np.array([min(i * CHUNK_S + CHUNK_S / 2, len(y) / 16_000) for i in range(len(chunks))])
    return times, {labels[j]: P[:, j] for j in range(P.shape[1])}


# ---------------- 템포 ----------------

def tempo(y: np.ndarray, sr: int) -> dict:
    import librosa
    from scipy.signal import medfilt

    env = librosa.onset.onset_strength(y=y, sr=sr, hop_length=512)
    est, beats = librosa.beat.beat_track(onset_envelope=env, sr=sr, hop_length=512)
    bt = librosa.frames_to_time(beats, sr=sr, hop_length=512)
    if len(bt) < 4:
        return {"bpm": None, "curve": {"t": [], "bpm": []}, "beats": r(bt)}
    local = 60.0 / np.diff(bt)
    smooth = medfilt(local, kernel_size=9 if len(local) >= 9 else 1)
    return {"bpm": round(float(np.median(local)), 1), "librosa_bpm": round(float(np.atleast_1d(est)[0]), 1),
            "spread_bpm": round(float(np.percentile(smooth, 90) - np.percentile(smooth, 10)), 1),
            "curve": {"t": r(bt[1:], 2), "bpm": r(smooth, 1)}, "beats": r(bt, 3)}


_bt = None


def beat_this(y: np.ndarray, sr: int):
    """Beat This!(CPJKU, ISMIR 2024, MIT): 박·마디 첫 박 시각(초). 코드 진행 묶기의 마디 나누기에 쓴다.
    설치가 안 됐거나 실패하면 (None, None) → 예전 방식(박 4개 = 1마디)으로 돌아간다."""
    global _bt
    try:
        import torch
        from beat_this.inference import Audio2Beats

        if _bt is None:
            _bt = Audio2Beats("final0", device="cuda" if torch.cuda.is_available() else "cpu")
        b, db = _bt(y, sr)
        return np.asarray(b, dtype=float), np.asarray(db, dtype=float)
    except Exception as e:  # noqa: BLE001
        print("마디 첫 박(Beat This!) 실패:", e, flush=True)
        return None, None


# ---------------- 화성 ----------------

def harmony(y: np.ndarray, sr: int, beats: list[float], duration: float) -> dict:
    import librosa

    chroma = librosa.feature.chroma_cqt(y=y, sr=sr, hop_length=512)
    rms = librosa.feature.rms(y=y, hop_length=512)[0]
    # 조성: Krumhansl–Kessler 윤곽과 곡 전체 크로마 평균의 상관
    mean = chroma.mean(axis=1)
    cands = []
    for k in range(12):
        cands.append((float(np.corrcoef(mean, np.roll(KK_MAJOR, k))[0, 1]), f"{NOTES[k]} 장조"))
        cands.append((float(np.corrcoef(mean, np.roll(KK_MINOR, k))[0, 1]), f"{NOTES[k]} 단조"))
    cands.sort(reverse=True)
    # 코드: 박 단위 크로마 vs 장·단 3화음 틀, 비터비로 잦은 바뀜 억제
    bt = np.array([b for b in beats if b is not None])
    edges = np.concatenate([[0.0], bt, [duration]])
    frames = librosa.time_to_frames(edges, sr=sr, hop_length=512)
    names, T = [], []
    for k in range(12):
        for q, iv in (("", (0, 4, 7)), ("m", (0, 3, 7))):
            v = np.zeros(12)
            v[[(k + i) % 12 for i in iv]] = 1
            T.append(v / np.linalg.norm(v))
            names.append(NOTES[k] + q)
    T = np.array(T)
    segs, loud = [], []
    for a, b in zip(frames[:-1], frames[1:]):
        b = max(b, a + 1)
        c = chroma[:, a:b].mean(axis=1)
        segs.append(c / (np.linalg.norm(c) + 1e-9))
        loud.append(float(rms[a:b].mean()) if b <= len(rms) else 0.0)
    C = np.array(segs).T                      # (12, 박 수)
    S = T @ C                                 # (24, 박 수) 코사인 유사도
    silent = np.array(loud) < (max(loud) * 10 ** (-40 / 20) if loud else 0)
    # 비터비: 점수 합 최대, 코드가 바뀔 때마다 SWITCH 만큼 감점
    SWITCH = 0.15
    n = S.shape[1]
    score = S[:, 0].copy()
    back = np.zeros((24, n), dtype=int)
    for t in range(1, n):
        stay = score
        best_prev = int(np.argmax(score))
        move = score[best_prev] - SWITCH
        back[:, t] = np.where(stay >= move, np.arange(24), best_prev)
        score = np.maximum(stay, move) + S[:, t]
    path = np.zeros(n, dtype=int)
    path[-1] = int(np.argmax(score))
    for t in range(n - 1, 0, -1):
        path[t - 1] = back[path[t], t]
    labels = ["N" if silent[t] else names[path[t]] for t in range(n)]
    chords = []
    for t, lab in enumerate(labels):
        s, e = float(edges[t]), float(edges[t + 1])
        if chords and chords[-1]["label"] == lab:
            chords[-1]["end"] = round(e, 2)
        else:
            chords.append({"start": round(s, 2), "end": round(e, 2), "label": lab})
    dur = {}
    for c in chords:
        if c["label"] != "N":
            dur[c["label"]] = dur.get(c["label"], 0) + c["end"] - c["start"]
    top = sorted(dur.items(), key=lambda x: -x[1])[:6]
    # _로 시작하는 값은 코드 진행 묶음(progression.py)에 넘기고 저장 전에 뺀다
    return {"key": cands[0][1], "key_r": round(cands[0][0], 3), "key2": cands[1][1], "key2_r": round(cands[1][0], 3),
            "chords": chords, "top_chords": [[k, round(v, 1)] for k, v in top], "n_changes": len(chords),
            "_C": C, "_edges": edges, "_labels": labels}


# ---------------- 전체 ----------------

STEPS = ["스템 분리", "부분 음량 계산", "악기 구성 구간", "악기·보컬 판별", "장르", "템포", "화성", "구조"]


def analyze(audio: Path, prompt: str | None = None, progress=None) -> dict:
    """progress(i, 단계 이름)을 단계마다 부른다(웹 화면 진행 표시용)."""
    import librosa

    def step(i):
        if progress:
            progress(i, STEPS[i])

    from .arrangement import segments as arr_segments, shares_matrix, summarize
    from .partial_loudness import cache_partial_loudness
    from .requirements import extract
    from .ribbon import load_pl
    from .sections import segment as rep_sections
    from .separate import separate

    audio = Path(audio)
    step(0)
    st = separate(audio)
    d = Path(st.cache)
    duration = st.duration
    req = extract(prompt)

    # 1·2 악기 종류·음량
    step(1)
    cache_partial_loudness(d)
    step(2)
    t1, pl, alone = load_pl(d)
    S, tot = shares_matrix(pl)
    segs = summarize(S, arr_segments(S))
    mean_share = {s: float(np.mean(S[:, i][tot > 0.05])) if (tot > 0.05).any() else 0.0 for i, s in enumerate(LANES)}

    # AST: 악기·보컬은 스템 안 소리로 (곡 전체에 돌리면 악기·여성 노래 확률이 거의 0으로 나오는 곡이 있음)
    step(3)
    mono = st.mono("mix")
    ct, P = ast_probs(mono, st.sr)
    P_stem = {s: ast_probs(st.mono(s), st.sr)[1] for s in ("other", "piano", "guitar")}
    P_voc = ast_probs(st.mono("vocals"), st.sr)[1]
    # 여성:남성 비 = 보컬이 들리는 조각(보컬 비율 5% 이상)에서 여성 노래 확률 합 / (여성 + 남성)
    vshare = S[:, LANES.index("vocals")]
    v_on = np.array([float(np.mean(vshare[int(c - CHUNK_S / 2):int(c + CHUNK_S / 2)] if len(vshare) else 0)) >= 0.05 for c in ct])
    F, Mv = P_voc["Female singing"], P_voc["Male singing"]
    gender = None
    if v_on.any() and (F[v_on] + Mv[v_on]).sum() > 0:
        fr = float(F[v_on].sum() / (F[v_on] + Mv[v_on]).sum())
        curve = [round(float(f / (f + m)), 3) if on and f + m > 0 else None for f, m, on in zip(F, Mv, v_on)]
        gender = {"female": round(fr, 3), "male": round(1 - fr, 3), "n_chunks": int(v_on.sum()), "female_curve": curve}

    # 4 장르: 디스콕스 스타일 400개
    step(4)
    from . import genre_discogs as gd
    gt, g_labels, GP = gd.style_probs(mono, st.sr)
    g_mean = GP.mean(axis=0)
    g_order = np.argsort(-g_mean)
    genre_rows = [{"label": g_labels[j], "ko": gd.ko(g_labels[j]), "parent_ko": gd.parent_ko(g_labels[j]),
                   "values": r(GP[:, j]), "mean": round(float(g_mean[j]), 3)} for j in g_order[:8]]
    parents = {}
    for j, lb in enumerate(g_labels):  # 상위 장르 = 그 아래 스타일 확률의 최댓값(곡 평균)
        k = gd.parent_ko(lb)
        parents[k] = max(parents.get(k, 0.0), float(g_mean[j]))
    genre_parents = [{"ko": k, "mean": round(v, 3)} for k, v in sorted(parents.items(), key=lambda x: -x[1])]

    def group(mapping, top, normalize=False, src=None):
        src = P if src is None else src
        rows = []
        present = [k for k in mapping if k in src]
        M = np.vstack([src[k] for k in present])
        if normalize:
            M = M / np.maximum(M.sum(axis=0, keepdims=True), 1e-9)
        for k, row in zip(present, M):
            rows.append({"label": k, "ko": mapping[k], "values": r(row), "mean": round(float(row.mean()), 3)})
        rows.sort(key=lambda x: -x["mean"])
        return rows[:top]

    # 3 템포
    step(5)
    y22 = librosa.resample(mono.astype(np.float32), orig_sr=st.sr, target_sr=22_050)
    tp = tempo(y22, 22_050)
    bt_beats, bt_down = beat_this(y22, 22_050)

    # 5 화성: 드럼·보컬 뺀 스템
    step(6)
    harm_src = sum(st.stems[s].mean(axis=0) for s in ("bass", "guitar", "piano", "other"))
    yh = librosa.resample(harm_src.astype(np.float32), orig_sr=st.sr, target_sr=22_050)
    hm = harmony(yh, 22_050, tp["beats"], duration)

    # 7 구조: SongFormer (노래 형식 이름) + 반복 구간 글자(이전 방식, 참고용)
    step(7)
    from .songform import analyze as songform
    form = songform(mono, st.sr)
    secs = rep_sections(audio)
    # 코드 진행 묶음: 마디(Beat This! 마디 첫 박)로 나누고 구조 구간 안을 4·8마디로 잘라 닮은 단위끼리 진행1·2…
    from .progression import analyze as progressions
    pr_args = (hm.pop("_C"), hm.pop("_edges"), hm.pop("_labels"))
    try:
        hm["progressions"] = progressions(*pr_args, form, bt_down, bt_beats)
    except Exception as e:  # noqa: BLE001  묶기가 실패해도 나머지 보드는 그린다
        print("코드 진행 묶기 실패:", e, flush=True)
        hm["progressions"] = None

    # 요구사항 ↔ 측정값 짝 (판정 없이 값만)
    lead_idx = np.argmax(S, axis=1)
    on = tot > 0.05
    g_rank = {g_labels[j]: i + 1 for i, j in enumerate(g_order)}

    def genre_measure(word: str) -> dict:
        """요청 장르 단어 → 이름이 맞는 디스콕스 스타일 중 곡 평균 확률이 가장 높은 것."""
        w = word.lower().replace("-", " ").replace("&", "and")
        alias = {"r&b": "contemporary r&b", "rnb": "contemporary r&b", "hip hop": "hip hop", "edm": "electro house",
                 "electronic": "electro", "metal": "heavy metal", "drum and bass": "drum n bass", "lofi": "lo fi",
                 "lo-fi": "lo fi", "kpop": "k pop", "jpop": "j pop"}
        w = alias.get(word.lower(), w)
        cands = [j for j, lb in enumerate(g_labels)
                 if lb.partition("---")[2].lower().replace("-", " ").replace("&", "and") == w.replace("&", "and")]
        if not cands:
            cands = [j for j, lb in enumerate(g_labels) if w in lb.partition("---")[2].lower().replace("-", " ")]
        if not cands:
            return {"word": word, "label": None, "ko": None, "share": None, "rank": None}
        j = max(cands, key=lambda j: g_mean[j])
        return {"word": word, "label": g_labels[j], "ko": gd.ko(g_labels[j]), "share": round(float(g_mean[j]), 3),
                "rank": g_rank[g_labels[j]]}

    def inst_measure(inst: str, sound: str | None = None) -> dict:
        stem = "piano" if inst == "piano" else REQ_STEM.get(inst, "vocals" if inst == "vocals" else "other")
        labels = ["Electric piano"] if (inst == "piano" and sound == "rhodes") else REQ_AST.get(inst, [])
        # 그 악기 항목이 가장 높게 나온 소스(곡 전체 또는 스템)의 곡 평균 확률
        cands = [(float(src[k].mean()), float(src[k].max()), k, name) for k in labels
                 for name, src in (("곡 전체", P), *((STEM_KO[s] + " 스템", P_stem[s]) for s in P_stem)) if k in src]
        best = max(cands) if cands else None
        return {"stem": stem, "stem_ko": STEM_KO[stem], "stem_share": round(mean_share[stem], 3),
                "lead_time": round(float(np.mean(lead_idx[on] == LANES.index(stem))) if on.any() else 0.0, 3),
                "ast_label": best[2] if best else None, "ast_ko": INST_KO.get(best[2]) if best else None,
                "ast_src": best[3] if best else None,
                "ast_mean": round(best[0], 3) if best else None, "ast_max": round(best[1], 3) if best else None}

    req_match = {
        "instruments": [{**i, **inst_measure(i["instrument"], i["sound"])} for i in req["instruments"]],
        "volume": [{**v, **inst_measure(v["target"])} for v in req["volume"]],
        "genre": [genre_measure(g) for g in req["genre"]],
    }

    return {
        "meta": {"file": audio.name, "name": audio.stem, "duration": round(duration, 2), "ast_model": AST_ID,
                 "genre_model": gd.MODEL_ID, "structure_model": "SongFormer (ASLP-lab, 2025)"},
        "requirements": req,
        "req_match": req_match,
        "length": {"seconds": round(duration, 2)},
        "tempo": tp,
        "harmony": hm,
        "structure": {"form": form,
                      "sections": [{"name": s["name"], "letter": s["letter"], "start": round(s["start"], 2),
                                    "end": round(s["end"], 2)} for s in secs]},
        "instruments": {
            "lanes": list(LANES), "lanes_ko": [STEM_KO[s] for s in LANES],
            "per_second": {"t": r(t1, 1), "share": {s: r(S[:, i]) for i, s in enumerate(LANES)},
                           "sone": {s: r(pl[s], 2) for s in LANES}},
            "mean_share": {s: round(v, 3) for s, v in mean_share.items()},
            "segments": [{"start": s["start"], "end": s["end"], "label": s["label"], "lead": s["lead"],
                          "share": {k: round(v, 3) for k, v in s["share"].items()}} for s in segs],
            "ast": {"t": r(ct, 1), "groups": [{"stem": s, "stem_ko": STEM_KO[s], "rows": group(INST_KO, 4, src=P_stem[s])}
                                             for s in ("other", "piano", "guitar")]},
        },
        "genre": {"t": r(gt, 1), "rows": genre_rows, "parents": genre_parents, "source": "discogs400",
                  "note": "디스콕스 스타일 400개 각각의 확률(여러 개가 동시에 높을 수 있음, 합이 100%가 아님)"},
        "vocals": {"share": r(S[:, LANES.index("vocals")]), "mean_share": round(mean_share["vocals"], 3),
                   "gender": gender, "source": "vocals_stem",
                   "ast": {"t": r(ct, 1), "rows": group(VOCAL_KO, 5, src=P_voc)}},
    }


if __name__ == "__main__":
    import sys

    from . import exit_now

    res = analyze(Path(sys.argv[1]), " ".join(sys.argv[2:]) or None)
    print(json.dumps({k: res[k] for k in ("meta", "length")}, ensure_ascii=False))
    print("템포", res["tempo"]["bpm"], "조성", res["harmony"]["key"], "장르", [(g["ko"], g["mean"]) for g in res["genre"]["rows"][:3]])
    print("보컬 성별", res["vocals"]["gender"] and {k: res["vocals"]["gender"][k] for k in ("female", "male", "n_chunks")})
    print("구조", [(x["ko"], x["start"], x["end"]) for x in res["structure"]["form"]])
    exit_now()
