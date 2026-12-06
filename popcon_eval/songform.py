"""구조(노래 형식): SongFormer로 인트로·벌스·프리코러스·코러스·브리지·간주·아웃트로 구간을 나눈다.

모델: SongFormer (ASLP-lab, 2025, arXiv 2510.02797). 코드·가중치 CC BY 4.0, external/SongFormer 에 받아 둠.
  두 자기지도 음악 모델(MuQ, MusicFM)의 표현을 30초·420초 창에서 뽑아 합친 뒤 경계와 구간 이름을 예측한다.
  HarmonixSet 시험(팝 912곡): 구간 이름 정확도 0.81, 경계 적중(±0.5초) 0.70 (저자 표).
추론 순서는 저장소의 app.py(process_audio)를 그대로 옮겼다. 바꾼 점:
  - 학습·평가용 msaf, 텍스트용 MuQ-MuLan 은 쓰지 않으므로 빈 모듈로 대신함(설치 충돌 피하기)
  - MusicFM 가중치를 읽을 때 torch.load(weights_only=False) (저장소 안내대로)
  - 경로를 절대 경로로, 끝 조각이 아주 짧을 때 무한 반복하던 부분은 멈추게 함

    python -m popcon_eval.songform 곡.mp3
"""

from __future__ import annotations

import math
import sys
import types
from pathlib import Path

import numpy as np

SF = Path(__file__).resolve().parent.parent / "external" / "SongFormer" / "src"
SF_HOME = SF / "SongFormer"
SR = 24_000
TIME_DUR = 420
FPS = 8.333
DATASET_LABEL = "SongForm-HX-8Class"

LABEL_KO = {"intro": "인트로", "verse": "벌스", "pre-chorus": "프리코러스", "prechorus": "프리코러스", "chorus": "코러스",
            "bridge": "브리지", "inst": "간주", "outro": "아웃트로", "silence": "무음"}

_M: dict = {}


def _conformer_forward(self, hidden_states, attention_mask=None, output_hidden_states=False, **kw):
    """예전 transformers(4.x)의 Wav2Vec2ConformerEncoder.forward와 같은 계산. 층마다의 숨은 상태를 돌려준다.
    새 transformers(5.x)는 이 모듈에서 hidden_states를 돌려주지 않아 MuQ·MusicFM이 깨지므로 바꿔 끼운다(마스크 없는 추론만)."""
    from transformers.modeling_outputs import BaseModelOutput

    if attention_mask is not None:
        raise ValueError("마스크 있는 입력은 지원하지 않음")
    hidden_states = self.dropout(hidden_states)
    rel = self.embed_positions(hidden_states) if self.embed_positions is not None else None
    hs = []
    for layer in self.layers:
        hs.append(hidden_states)
        out = layer(hidden_states, attention_mask=None, relative_position_embeddings=rel)
        hidden_states = out[0] if isinstance(out, tuple) else out
    hidden_states = self.layer_norm(hidden_states)
    hs.append(hidden_states)
    return BaseModelOutput(last_hidden_state=hidden_states, hidden_states=tuple(hs))


def _patch_conformers(model) -> int:
    import types as _t

    n = 0
    for mod in model.modules():
        if type(mod).__name__ == "Wav2Vec2ConformerEncoder":
            mod.forward = _t.MethodType(_conformer_forward, mod)
            n += 1
    return n


def _setup() -> None:
    for p in (SF_HOME, SF / "third_party", SF / "third_party" / "MuQ" / "src"):
        if str(p) not in sys.path:
            sys.path.insert(0, str(p))
    if "msaf" not in sys.modules:  # 학습 평가용. 추론에는 안 씀
        msaf = types.ModuleType("msaf")
        ev = types.ModuleType("msaf.eval")
        ev.compute_results = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("msaf 없음"))
        msaf.eval = ev
        sys.modules["msaf"], sys.modules["msaf.eval"] = msaf, ev
    if "muq.muq_mulan" not in sys.modules:  # 텍스트-음악 모델. 추론에는 안 씀
        mm = types.ModuleType("muq.muq_mulan")
        mm.MuQMuLan = mm.MuQMuLanConfig = None
        sys.modules["muq.muq_mulan"] = mm


def _models():
    if _M:
        return _M
    _setup()
    import importlib

    import torch
    from ema_pytorch import EMA
    from muq import MuQ
    from musicfm.model.musicfm_25hz import MusicFM25Hz
    from omegaconf import OmegaConf
    from safetensors.torch import load_file

    dev = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    muq = MuQ.from_pretrained("OpenMuQ/MuQ-large-msd-iter").to(dev).eval()
    # MuQ는 transformers의 Conformer에 간이 설정(EasyDict)을 넘긴다. 새 transformers가 찾는 주의 방식 값을 채워 준다
    for mod in muq.modules():
        cfg = getattr(mod, "config", None)
        if cfg is not None and getattr(cfg, "_attn_implementation", None) is None:
            try:
                cfg._attn_implementation = "eager"
            except Exception:  # noqa: BLE001
                pass
    orig_load = torch.load
    torch.load = lambda *a, **k: orig_load(*a, **{**k, "weights_only": False})
    try:
        mfm = MusicFM25Hz(is_flash=False, stat_path=str(SF_HOME / "ckpts" / "MusicFM" / "msd_stats.json"),
                          model_path=str(SF_HOME / "ckpts" / "MusicFM" / "pretrained_msd.pt"))
    finally:
        torch.load = orig_load
    mfm = mfm.to(dev).eval()
    _patch_conformers(muq)
    _patch_conformers(mfm)
    for mod in mfm.modules():
        cfg = getattr(mod, "config", None)
        if cfg is not None and getattr(cfg, "_attn_implementation", None) is None:
            try:
                cfg._attn_implementation = "eager"
            except Exception:  # noqa: BLE001
                pass
    hp = OmegaConf.load(str(SF_HOME / "configs" / "SongFormer.yaml"))
    Model = getattr(importlib.import_module("models.SongFormer"), "Model")
    msa = Model(hp)
    ema = EMA(msa, include_online_model=False)
    ema.load_state_dict(load_file(str(SF_HOME / "ckpts" / "SongFormer.safetensors"), device="cpu"))
    msa.load_state_dict(ema.ema_model.state_dict())
    msa.to(dev).eval()
    _M.update(dev=dev, muq=muq, mfm=mfm, msa=msa, hp=hp)
    return _M


def analyze(y: np.ndarray, sr: int) -> list[dict]:
    """모노 음원 → [{start, end, label, ko}] (label은 SongFormer 이름)."""
    import librosa
    import torch

    _setup()
    from dataset.label2id import DATASET_ID_ALLOWED_LABEL_IDS, DATASET_LABEL_TO_DATASET_ID
    from postprocessing.functional import postprocess_functional_structure

    m = _models()
    dev, muq, mfm, msa, hp = m["dev"], m["muq"], m["mfm"], m["msa"], m["hp"]
    wav = librosa.resample(y.astype(np.float32), orig_sr=sr, target_sr=SR) if sr != SR else y.astype(np.float32)
    audio = torch.tensor(wav).to(dev)
    n_cls = 128
    total_len = (audio.shape[0] // SR) // TIME_DUR * TIME_DUR + TIME_DUR
    total_frames = math.ceil(total_len * FPS)
    f_log = np.zeros([total_frames, n_cls]); f_num = np.zeros([total_frames, n_cls])
    b_log = np.zeros([total_frames])
    mask = np.ones(n_cls, dtype=bool)
    mask[DATASET_ID_ALLOWED_LABEL_IDS[DATASET_LABEL_TO_DATASET_ID[DATASET_LABEL]]] = False
    lens, i, win, hop = 0, 0, TIME_DUR, TIME_DUR
    with torch.no_grad():
        while True:
            s0, s1 = i * SR, min((i + win) * SR, audio.shape[-1])
            if s0 >= audio.shape[-1] or s1 - s0 <= 1024:
                break
            seg = audio[s0:s1].unsqueeze(0)
            muq_420 = muq(seg, output_hidden_states=True)["hidden_states"][10]
            mfm_420 = mfm.get_predictions(seg)[1][10]
            torch.cuda.empty_cache()
            muq_30, mfm_30 = [], []
            for k in range(i, i + hop, 30):
                a0 = k * SR
                a1 = min((k + 30) * SR, audio.shape[-1], (i + hop) * SR)
                if a0 >= audio.shape[-1]:
                    break
                if a1 - a0 <= 1024:
                    continue
                x = audio[a0:a1].unsqueeze(0)
                muq_30.append(muq(x, output_hidden_states=True)["hidden_states"][10])
                mfm_30.append(mfm.get_predictions(x)[1][10])
                torch.cuda.empty_cache()
            if muq_30:
                embs = [torch.cat(mfm_30, dim=1), torch.cat(muq_30, dim=1), mfm_420, muq_420]
                L = min(e.shape[1] for e in embs)
                emb = torch.cat([e[:, :L, :] for e in embs], dim=-1)
                _, logits = msa.infer(input_embeddings=emb, dataset_ids=torch.tensor([5], device=dev, dtype=torch.long),
                                      label_id_masks=torch.tensor(mask, device=dev).unsqueeze(0).unsqueeze(0), with_logits=True)
                f0 = int(i * FPS)
                f1 = f0 + min(math.ceil(hop * FPS), logits["boundary_logits"][0].shape[0])
                f_log[f0:f1] += logits["function_logits"][0].detach().cpu().numpy()[: f1 - f0]
                b_log[f0:f1] = logits["boundary_logits"][0].detach().cpu().numpy()[: f1 - f0]
                f_num[f0:f1] += 1
                lens += f1 - f0
            i += hop
    f_log /= np.maximum(f_num, 1)
    out = postprocess_functional_structure({"function_logits": torch.from_numpy(f_log[:lens]).unsqueeze(0),
                                            "boundary_logits": torch.from_numpy(b_log[:lens]).unsqueeze(0)}, hp)
    dur = len(y) / sr
    segs = []
    for k in range(len(out) - 1):
        t0, lab = float(out[k][0]), out[k][1]
        t1 = min(float(out[k + 1][0]), dur)
        if t1 - t0 > 0.05 and lab != "end":
            segs.append({"start": round(t0, 2), "end": round(t1, 2), "label": lab, "ko": LABEL_KO.get(lab, lab)})
    # 같은 이름이 연달아 나오면(예: 벌스를 앞뒤 절반으로 나눔) 한 구간으로 합치고, 안쪽 경계는 cuts에 남긴다
    merged: list[dict] = []
    for sg in segs:
        if merged and merged[-1]["label"] == sg["label"]:
            merged[-1]["cuts"].append(sg["start"])
            merged[-1]["end"] = sg["end"]
        else:
            merged.append({**sg, "cuts": []})
    return merged


if __name__ == "__main__":
    import librosa

    y, sr = librosa.load(sys.argv[1], sr=SR, mono=True)
    for s in analyze(y, sr):
        print(f"{s['start']:7.2f} {s['end']:7.2f}  {s['ko']}")
