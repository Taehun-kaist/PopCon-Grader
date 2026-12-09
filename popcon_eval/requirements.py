"""프롬프트 → 8개 요소 요구사항 (구조화 출력, JSON).

틀은 고정이고, 프롬프트에 없는 요소는 null(또는 빈 목록)이다. 지금은 규칙(어휘·정규식)으로 채운다.
나중에 LLM 구조화 출력으로 바꿔도 같은 틀을 쓰면 보드는 그대로 동작한다.

    {
      "instruments": [{"word": "brass section", "instrument": "brass section", "sound": null}, ...],
      "volume":      [{"word": "brass-led", "target": "brass section", "kind": "lead"}, ...],
      "tempo_bpm":   110,
      "genre":       ["funk"],
      "harmony":     {"key": "A minor", "chords": ["Am", "F"]},
      "length_s":    180,
      "structure":   ["intro", "chorus"],
      "vocals":      {"present": false, "gender": null, "words": ["instrumental"]}
    }
"""

from __future__ import annotations

import re

from .prompt_parse import LEXICON, parse

GENRES = ["funk", "disco", "soul", "rock", "pop", "jazz", "r&b", "rnb", "hip hop", "hip-hop", "house", "techno",
          "blues", "reggae", "country", "metal", "punk", "ballad", "electronic", "edm", "latin", "gospel", "folk",
          "lo-fi", "lofi", "ambient", "trap", "k-pop", "city pop", "classical", "synthwave", "drum and bass", "dubstep"]
STRUCTURE = ["intro", "verse", "pre-chorus", "prechorus", "chorus", "hook", "bridge", "breakdown", "build", "buildup",
             "drop", "solo", "outro", "interlude"]
# 음이름 + 올림·내림: 'F#', 'Bb', 'F♯', 'B♭', 'F sharp', 'B flat', 'B-flat'
NOTE = r"([A-G](?:[\s-]*(?:sharp|flat)\b|#|♯|b|♭)?)"


def _note(s: str) -> str:
    """'b flat' → 'Bb', 'f sharp' → 'F#' (글자 하나는 대문자, 올림은 #, 내림은 b)."""
    acc = s[1:].strip(" -").lower()
    return s[0].upper() + ("#" if acc in ("#", "♯", "sharp") else "b" if acc in ("b", "♭", "flat") else "")
LEAD_WORDS = r"(?:-led|led|lead|leading|forward|front|prominent|featured|featuring|loud|dominant)"
SOFT_WORDS = r"(?:subtle|soft|quiet|background|light|gentle|low)"


def _instrument_words() -> list[tuple[str, str]]:
    return sorted(((p, v[1]) for p, v in LEXICON.items()), key=lambda x: -len(x[0]))


def extract(prompt: str | None) -> dict:
    if not prompt:
        return {"prompt": None, "instruments": [], "volume": [], "tempo_bpm": None, "genre": [],
                "harmony": {"key": None, "chords": []}, "length_s": None, "structure": [],
                "vocals": {"present": None, "gender": None, "words": []}}
    low = prompt.lower()
    base = parse(prompt)
    instruments = [{"word": i["word"], "instrument": i["instrument"], "sound": i["sound"]} for i in base["instruments"]
                   if i["instrument"] != "vocals"]
    # 'synth bass'·'synth pad'의 synth는 따로 신스로 세지 않는다
    if re.search(r"\bsynth(?:esizer)?s?\b(?!\s+(?:bass|pad)\b)", low) and not any(i["instrument"] == "synth pad" for i in instruments):
        instruments.append({"word": "synthesizer", "instrument": "synthesizer", "sound": None})

    # 음량·역할: '악기 + led/forward…' 또는 'subtle/background + 악기'
    volume = []
    for phrase, inst in _instrument_words():
        p = re.escape(phrase)
        if re.search(rf"\b{p}\s*{LEAD_WORDS}\b", low) or re.search(rf"\b(?:{LEAD_WORDS})\s+{p}\b", low):
            volume.append({"word": phrase, "target": inst, "kind": "lead"})
        elif re.search(rf"\b{SOFT_WORDS}\s+{p}\b", low):
            volume.append({"word": phrase, "target": inst, "kind": "soft"})
    seen, vol = set(), []
    for v in volume:
        if v["target"] not in seen:
            seen.add(v["target"])
            vol.append(v)

    genre = [g for g in GENRES if re.search(rf"(?<![a-z]){re.escape(g)}(?![a-z])", low)]

    key = None
    m = re.search(rf"\b(?:in|key of)\s+{NOTE}\s*(major|minor|maj|min|m)\b", prompt, re.I) or \
        re.search(rf"\b{NOTE}\s*(major|minor)\b", prompt, re.I)
    if m:
        mode = "minor" if m.group(2).lower() in ("minor", "min", "m") else "major"
        key = f"{_note(m.group(1))} {mode}"
    tok = r"[A-G](?:#|b)?(?:maj7|m7|min7|7|m|min|dim|sus2|sus4)?"
    prog = re.search(rf"\b((?:{tok}\s*[-–/|]\s*)+{tok})\b", prompt)   # 'Am - F - C - G' 같은 진행
    chords = re.split(r"\s*[-–/|]\s*", prog.group(1)) if prog else []

    length = None
    m = re.search(r"\b(\d{1,2}):(\d{2})\b", low)
    if m:
        length = int(m.group(1)) * 60 + int(m.group(2))
    else:
        m = re.search(r"\b(\d+(?:\.\d+)?)\s*(minutes?|mins?|seconds?|secs?|s)\b", low)
        if m:
            length = float(m.group(1)) * (60 if m.group(2).startswith("min") else 1)

    structure = [s for s in STRUCTURE if re.search(rf"(?<![a-z-]){re.escape(s)}(?![a-z])", low)]

    words = [w for w in ("instrumental", "no vocals", "vocals", "vocal", "singing", "female", "male", "rap", "choir",
                         "humming") if re.search(rf"\b{w}\b", low)]
    present = False if ("instrumental" in words or "no vocals" in words) else (True if words else None)
    gender = "female" if "female" in words else "male" if "male" in words else None
    return {"prompt": prompt, "instruments": instruments, "volume": vol, "tempo_bpm": base["tempo_bpm"],
            "genre": genre, "harmony": {"key": key, "chords": chords}, "length_s": length, "structure": structure,
            "vocals": {"present": present, "gender": gender, "words": words}}


if __name__ == "__main__":
    import json
    import sys

    print(json.dumps(extract(" ".join(sys.argv[1:])), ensure_ascii=False, indent=1))
