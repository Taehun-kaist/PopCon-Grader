"""Demucs 6스템 분리(htdemucs_6s) + 디스크 캐시.

- 스템: drums, bass, guitar, piano, vocals, other. 색소폰·금관·현·오르간·신스는 모두 other에 들어간다.
- 곡마다 한 번만 분리한다. 결과는 `cache/<파일이름>-<지문>/`에 스템별 OGG(스테레오, 모델 샘플레이트)와
  meta.json으로 저장한다. OGG는 손실 압축이지만 음량·비중 계산과 청취용으로는 충분하고,
  WAV/FLAC로 두면 곡당 수백 MB가 된다.
- 캐시 지문은 파일 크기 + 수정 시각 + 모델 이름이라, 원본 파일이 바뀌면 다시 분리한다.

사용:
    from popcon_eval.separate import separate
    st = separate("song.mp3")     # Stems(sr, stems={"drums": (2, n), ...}, mix=(2, n))
"""

from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np

MODEL = "htdemucs_6s"
SOURCES = ("drums", "bass", "guitar", "piano", "vocals", "other")
CACHE_DIR = Path(__file__).parent / "cache"

_model = None


@dataclass
class Stems:
    sr: int
    stems: dict[str, np.ndarray]  # 이름 -> (2, n) float32
    mix: np.ndarray  # (2, n) float32, 원본 음원
    source: str
    cache: Path

    @property
    def duration(self) -> float:
        return self.mix.shape[1] / self.sr

    def mono(self, name: str) -> np.ndarray:
        x = self.mix if name == "mix" else self.stems[name]
        return x.mean(axis=0)


def _cache_key(path: Path) -> str:
    st = path.stat()
    h = hashlib.sha1(f"{st.st_size}-{int(st.st_mtime)}-{MODEL}".encode()).hexdigest()[:10]
    safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in path.stem)[:60]
    return f"{safe}-{h}"


def _get_model():
    global _model
    if _model is None:
        from demucs.pretrained import get_model

        _model = get_model(MODEL).eval()
    return _model


def _load_stereo(path: Path, sr: int) -> np.ndarray:
    import librosa

    wav, _ = librosa.load(str(path), sr=sr, mono=False)
    if wav.ndim == 1:
        wav = np.stack([wav, wav])
    return wav[:2].astype(np.float32)


def _run_demucs(wav: np.ndarray, device: str | None) -> dict[str, np.ndarray]:
    import torch
    from demucs.apply import apply_model

    model = _get_model()
    device = device or ("cuda" if torch.cuda.is_available() else "cpu")
    x = torch.from_numpy(wav)
    ref = x.mean(0)
    mean, std = ref.mean(), ref.std() + 1e-8
    with torch.no_grad():
        src = apply_model(model, ((x - mean) / std)[None], device=device, split=True, overlap=0.25)[0]
    src = (src * std + mean).cpu().numpy().astype(np.float32)
    return {name: src[i] for i, name in enumerate(model.sources)}


def _write(path: Path, x: np.ndarray, sr: int) -> None:
    import soundfile as sf

    # 한 번에 통째로 쓰면 libsndfile Vorbis 인코더가 Windows에서 스택 오버플로로 죽는다 -> 조각으로 쓴다
    data = np.ascontiguousarray(np.clip(x.T, -1.0, 1.0))
    with sf.SoundFile(str(path), "w", sr, data.shape[1], format="OGG", subtype="VORBIS") as f:
        for i in range(0, len(data), 32_768):
            f.write(data[i : i + 32_768])


def _read(path: Path) -> np.ndarray:
    import soundfile as sf

    x, _ = sf.read(str(path), dtype="float32", always_2d=True)
    return x.T


def separate(path: str | Path, cache_dir: Path = CACHE_DIR, device: str | None = None,
             verbose: bool = True) -> Stems:
    path = Path(path)
    out = cache_dir / _cache_key(path)
    meta_path = out / "meta.json"
    if meta_path.exists():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        stems = {k: _read(out / f"{k}.ogg") for k in meta["sources"]}
        mix = _load_stereo(path, meta["sr"])
        return Stems(meta["sr"], stems, mix, str(path), out)

    model = _get_model()
    sr = model.samplerate
    mix = _load_stereo(path, sr)
    t0 = time.time()
    stems = _run_demucs(mix, device)
    if verbose:
        print(f"[separate] {path.name}: {mix.shape[1] / sr:.0f}s 분리 {time.time() - t0:.0f}s")

    out.mkdir(parents=True, exist_ok=True)
    for k, x in stems.items():
        _write(out / f"{k}.ogg", x, sr)
    meta = {"source": str(path), "model": MODEL, "sr": sr, "sources": list(stems),
            "duration_s": mix.shape[1] / sr}
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    return Stems(sr, stems, mix, str(path), out)
