"""스템별 부분 음량(partial loudness): 다른 악기들이 함께 울릴 때 그 악기가 실제로 얼마나 크게 들리는가.

모델: Glasberg & Moore (2002) 시변 음량 모델 + 부분 음량 확장 (Glasberg & Moore 2005; Moore, Glasberg & Baer 1997).
식과 상수는 Ward (2017, PhD thesis, Birmingham City University) 3장에 정리된 것을 따른다(식 번호는 그 논문).
  1. 외이·중이 전달 함수: ISO 532-2 / ANSI S3.4 표의 확산 음장(df, 헤드폰 청취) 응답
     (값은 MalcolmSlaney/LoudnessModel의 df_32000 FIR 응답, BSD-2, reference/ear_transfer_LICENSE.txt)
  2. 단기 파워 스펙트럼 (p0 = 20 µPa로 정규화, 식 3.42–3.43)
  3. roex 청각 필터로 여기 패턴(excitation pattern): 0.25 Cam 간격 149개 필터, 50 Hz–15 kHz (식 3.44–3.50).
     필터 모양(저역 기울기)은 섞인 소리(mix) 전체의 ERB당 레벨로 정한다(식 3.73). 모든 스템이 같은 필터를 쓴다
  4. 각 스템의 마스커 = 나머지 스템의 여기 패턴 합 (식 3.74), 마스킹 역치 = k·E_mask + E_ThQ (식 3.75–3.76)
  5. 부분 비음량(partial specific loudness) (식 3.77–3.78), 상수 C = 0.046871, G·A·α (식 3.53–3.56)
  6. Cam 축 합 × 0.25 × 2(양이 동일 제시) = 순간 부분 음량, 단기 평활(상승 21.7 ms, 하강 49.5 ms; 식 3.58–3.62)

원 모델과 다른 점 (계산량 때문에 단순화, 결과 해석 때 밝힌다)
  - 6개 창 다중 해상도 FFT(2–64 ms) 대신 64 ms 한 창, 1 ms 대신 10 ms 간격. 시간 해상도가 낮아지지만 1초 단위 그림에는 충분
  - 전달 함수를 FIR로 거는 대신 스펙트럼에 크기 응답을 곱한다(같은 효과, 위상 무시)
  - 좌우 채널 파워 평균을 한 귀 입력으로 보고 양이 동일 제시(×2)로 계산
  - 여기 패턴이 100 dB를 넘는 고레벨 식(3.79–3.80)은 구현하지 않고 중간 레벨 식을 쓴다. 넘는 비율을 같이 보고한다
  - 재생 음량은 알 수 없으므로 믹스 전체 RMS를 75 dB SPL로 가정한다(Ward 2017 5.6.2의 음악 예시와 같은 값)
알려진 한계: 이 모델은 실제 음악에서 마스킹을 실제보다 크게 예측한다는 보고가 있다(Ma et al. 2014; Wichern et al. 2015,
Ward 2017 5.6.2 인용). 정보적 마스킹은 다루지 않는다. 그래서 사람 청취로 확인해야 한다.

    python -m popcon_eval.partial_loudness B05_base_a            # 64곡 중 하나: 캐시에 partial_loudness.npz
    python -m popcon_eval.partial_loudness --selftest              # 1 kHz 순음으로 검산
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import numpy as np

FS = 32_000
N_FFT = 2048          # 64 ms
HOP = 320             # 10 ms
P0 = 2e-5
LISTEN_DB_SPL = 75.0
C = 0.046871
CAM_STEP = 0.25
TAU_ATTACK, TAU_RELEASE = 0.0217, 0.0495   # 단기 음량 (Glasberg & Moore 2002)
REF = Path(__file__).parent / "reference"
CACHE = Path(__file__).parent / "cache"
ROOT = Path(__file__).resolve().parent.parent


def erb(f):
    return 24.673 * (4.368 * f / 1000 + 1)


def cam(f):
    return 21.366 * np.log10(4.368 * f / 1000 + 1)


def cam_to_hz(c):
    return (10 ** (c / 21.366) - 1) * 1000 / 4.368


class Model:
    def __init__(self, field: str = "df"):
        self.freqs = np.fft.rfftfreq(N_FFT, 1 / FS)
        keep = (self.freqs >= 20) & (self.freqs <= 15_000)
        self.kidx = np.where(keep)[0]
        fk = self.freqs[self.kidx]
        self.fk = fk
        tf = np.load(REF / "ear_transfer_32k.npz")
        gain_db = np.interp(fk, tf["freq_hz"], tf[f"{field}_db"])
        self.ear_gain = 10 ** (gain_db / 10)  # 파워 이득
        # 청각 필터 중심
        self.fc = cam_to_hz(np.arange(cam(50), cam(15_000) + 1e-9, CAM_STEP))
        fc = self.fc
        self.pu = 4 * fc / erb(fc)                      # 식 3.47
        self.pu_1k = 4 * 1000 / erb(1000)
        g = np.abs(fk[None, :] - fc[:, None]) / fc[:, None]   # (I, K) 식 3.45
        self.g = np.minimum(g, 2.0)
        self.valid = g <= 2.0
        self.lower = fk[None, :] < fc[:, None]
        w_up = (1 + self.pu[:, None] * self.g) * np.exp(-self.pu[:, None] * self.g)
        self.w_up = np.where(self.valid & ~self.lower, w_up, 0.0)
        # ERB당 레벨용 대칭 roex (성분마다 중심, 식 3.49)
        pj = 4 * fk / erb(fk)
        gj = np.abs(fk[None, :] - fk[:, None]) / fk[:, None]
        self.w_sym = np.where(gj <= 2, (1 + pj[:, None] * np.minimum(gj, 2)) * np.exp(-pj[:, None] * np.minimum(gj, 2)), 0.0)
        # 비음량 상수 (식 3.53–3.56, 500 Hz 이상은 고정값)
        lf = np.log10(fc)
        ethq_db = np.where(fc < 500, 10 ** (0.430688 * lf ** 3 - 2.79761 * lf ** 2 + 5.07385 * lf - 1.20606), 3.73)
        g_db = np.where(fc < 500, 3.73 - ethq_db, 0.0)
        a = (-1.0706497e-6 * g_db ** 5 - 6.0648487e-5 * g_db ** 4 - 0.0012047327 * g_db ** 3
             - 0.0068190418 * g_db ** 2 - 0.11847826 * g_db + 4.7138722)
        self.A = np.where(fc < 500, a, 4.72096)
        self.alpha = np.where(fc < 500, -2.686429e-5 * g_db ** 2 - 0.002002336 * g_db + 0.1999311, 0.2)
        self.ethq = 10 ** (ethq_db / 10)
        self.G = 10 ** (g_db / 10)
        k_db = 317.075 - 418.886 * lf + 212.891 * lf ** 2 - 49.680 * lf ** 3 + 4.468 * lf ** 4   # 식 3.76
        k_db = np.where(fc > 1000, -3.01, k_db)
        self.k = 10 ** (k_db / 10)
        win = np.hanning(N_FFT + 1)[:-1]  # 주기형 Hann
        self.win = win * np.sqrt(N_FFT / np.sum(win ** 2))      # 평균 에너지 1 (식 3.39)
        self.c = 2.0 / (N_FFT * N_FFT * P0 ** 2)                 # 식 3.43 (N_FFT = 창 길이)

    # --- 스펙트럼 ---
    def power_spectrum(self, x_pa: np.ndarray) -> np.ndarray:
        """x_pa: (채널, n) 파스칼 -> (프레임, K) 외이·중이 적용 정규화 파워 (채널 평균)."""
        n = x_pa.shape[-1]
        n_frames = 1 + max(0, (n - N_FFT) // HOP)
        out = np.zeros((n_frames, len(self.kidx)))
        for ch in np.atleast_2d(x_pa):
            frames = np.lib.stride_tricks.sliding_window_view(ch, N_FFT)[::HOP][:n_frames]
            X = np.fft.rfft(frames * self.win, axis=1)[:, self.kidx]
            out += self.c * np.abs(X) ** 2
        return out / np.atleast_2d(x_pa).shape[0] * self.ear_gain

    # --- 여기 패턴 ---
    def excitation(self, specs: np.ndarray, mix_spec: np.ndarray, chunk: int = 64) -> np.ndarray:
        """specs: (스템, 프레임, K), mix_spec: (프레임, K) -> (스템, 프레임, I)."""
        n_src, n_fr, _ = specs.shape
        out = np.zeros((n_src, n_fr, len(self.fc)))
        coef = 0.35 * self.pu[:, None] / self.pu_1k            # (I, 1)
        for s in range(0, n_fr, chunk):
            e = slice(s, min(s + chunk, n_fr))
            l_erb = 10 * np.log10(mix_spec[e] @ self.w_sym.T + 1e-12)          # (F, K) 식 3.49 / 3.73
            pl = np.maximum(self.pu[None, :, None] - coef[None] * (l_erb[:, None, :] - 51), 0.1)  # (F, I, K) 식 3.48
            w_lo = (1 + pl * self.g[None]) * np.exp(-pl * self.g[None])
            w = np.where(self.lower[None] & self.valid[None], w_lo, 0.0) + self.w_up[None]
            out[:, e] = np.einsum("fik,nfk->nfi", w, specs[:, e], optimize=True)
        return out

    # --- 부분 비음량 ---
    def partial_specific(self, E: np.ndarray, E_mask: np.ndarray) -> np.ndarray:
        """식 3.77–3.78 (중간 레벨). E, E_mask: (..., I)."""
        G, A, al, thq = self.G, self.A, self.alpha, self.ethq
        E_thm = self.k * E_mask + thq                            # 식 3.75
        E_mix = E + E_mask
        above = C * (((G * E_mix + A) ** al - A ** al)
                     - ((G * (E_mask + E_thm) + A) ** al - (G * thq + A) ** al) * (E_thm / np.maximum(E, 1e-30)) ** 0.3)
        below = (C * (2 * E / (E + E_thm)) ** 1.5
                 * ((thq * G + A) ** al - A ** al) / ((G * (E_mask + E_thm) + A) ** al - (G * E_mask + A) ** al)
                 * ((G * E_mix + A) ** al - (G * E_mask + A) ** al))
        return np.maximum(np.where(E >= E_thm, above, below), 0.0)

    def smooth(self, inst: np.ndarray) -> np.ndarray:
        """순간 -> 단기 (식 3.58–3.59), 마지막 축이 시간."""
        T = HOP / FS
        a_att, a_rel = 1 - np.exp(-T / TAU_ATTACK), 1 - np.exp(-T / TAU_RELEASE)
        out = np.zeros_like(inst)
        prev = np.zeros(inst.shape[:-1])
        for m in range(inst.shape[-1]):
            a = np.where(inst[..., m] > prev, a_att, a_rel)
            prev = a * inst[..., m] + (1 - a) * prev
            out[..., m] = prev
        return out

    def stems_partial_loudness(self, stems: dict[str, np.ndarray]) -> dict:
        """stems: 이름 -> (채널, n) 32 kHz 파스칼. 반환: 단기 부분 음량(sone), 단독 단기 음량, 고레벨 비율."""
        names = list(stems)
        specs = np.stack([self.power_spectrum(stems[n]) for n in names])
        mix_spec = specs.sum(axis=0)
        E = self.excitation(specs, mix_spec)
        E_mix = E.sum(axis=0)
        inst_pl, inst_l = [], []
        for i in range(len(names)):
            mask = E_mix - E[i]
            inst_pl.append(self.partial_specific(E[i], mask).sum(axis=-1) * CAM_STEP * 2)
            inst_l.append(self.partial_specific(E[i], np.zeros_like(E[i])).sum(axis=-1) * CAM_STEP * 2)
        stpl = self.smooth(np.stack(inst_pl))
        stl = self.smooth(np.stack(inst_l))
        return {"names": names, "times": (np.arange(stpl.shape[1]) * HOP + N_FFT / 2) / FS,
                "stpl": stpl, "stl": stl, "high_level_frac": float((10 * np.log10(E_mix + 1e-30) > 100).mean())}


# ---------------- 64곡 ----------------

def song(key: str, model: Model | None = None) -> Path:
    """64곡 실험의 곡 키로."""
    A = ROOT / "suno_prompts" / "analysis"
    row = {r["file"][:-4]: r for r in csv.DictReader(open(A / "stem_summary.csv", encoding="utf-8-sig"))}[key]
    return cache_partial_loudness(CACHE / row["cache"], model)


def cache_partial_loudness(d: Path, model: Model | None = None) -> Path:
    """분리 캐시 폴더(스템 ogg + meta.json) 하나 -> 같은 폴더에 partial_loudness.npz. 이미 있으면 그대로."""
    from scipy.signal import resample_poly

    from .separate import _read

    out = d / "partial_loudness.npz"
    if out.exists():
        return out
    meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
    raw = {s: resample_poly(_read(d / f"{s}.ogg").astype(np.float64), FS, meta["sr"], axis=-1) for s in meta["sources"]}
    mix = sum(raw.values())
    scale = P0 * 10 ** (LISTEN_DB_SPL / 20) / np.sqrt(np.mean(mix ** 2))   # 믹스 RMS = 75 dB SPL
    res = (model or Model()).stems_partial_loudness({s: x * scale for s, x in raw.items()})
    np.savez_compressed(out, names=np.array(res["names"]), times=res["times"], stpl=res["stpl"].astype(np.float32),
                        stl=res["stl"].astype(np.float32), high_level_frac=res["high_level_frac"],
                        listen_db_spl=LISTEN_DB_SPL)
    return out


def selftest() -> None:
    m = Model(field="ff")
    t = np.arange(int(FS * 1.0)) / FS

    def tone(db, f=1000):
        return np.sqrt(2) * P0 * 10 ** (db / 20) * np.sin(2 * np.pi * f * t)

    rng = np.random.default_rng(0)
    noise = rng.standard_normal(len(t))
    noise *= P0 * 10 ** (60 / 20) / np.sqrt(np.mean(noise ** 2))   # 백색 잡음 60 dB SPL
    print("1 kHz 순음 단독 (기대: 40 dB ≈ 1 sone, 60 dB ≈ 4 sone, 80 dB ≈ 16 sone; ANSI S3.4 기준 근사)")
    for db in (40, 60, 80):
        r = m.stems_partial_loudness({"tone": tone(db)[None]})
        print(f"  {db} dB SPL: {np.median(r['stl'][0][20:-20]):.2f} sone")
    print("1 kHz 순음 + 백색 잡음 60 dB SPL (기대: 부분 음량 < 단독 음량, 순음이 약할수록 크게 줄어듦)")
    for db in (40, 60, 80):
        r = m.stems_partial_loudness({"tone": tone(db)[None], "noise": noise[None]})
        print(f"  순음 {db} dB: 단독 {np.median(r['stl'][0][20:-20]):.2f} sone, 잡음 속 {np.median(r['stpl'][0][20:-20]):.2f} sone")


if __name__ == "__main__":
    import sys

    from . import exit_now

    ap = argparse.ArgumentParser()
    ap.add_argument("keys", nargs="*")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        selftest()
    for k in a.keys:
        print(f"{k} -> {song(k)}", flush=True)
    sys.stdout.flush()
    exit_now()
