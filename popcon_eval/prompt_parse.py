"""프롬프트 문장 -> 요구사항 (장르, 템포, instrumental 여부, 악기 목록).

평가기가 잴 수 있는 악기 어휘에 맞춰 규칙으로 뽑는다(LLM 없음). 긴 표현부터 찾아서
"distorted electric guitar"가 "electric guitar"·"guitar"로 중복 잡히지 않게 한다.
어휘에 있지만 잴 방법이 없는 악기(flute 등)는 `unmeasured`로 따로 돌려준다.

    >>> parse("funk, instrumental, 110 bpm, live drums, electric bass, brass section")["instruments"][0]
    {'word': 'live drums', 'instrument': 'drums', 'measure': 'stem:drums', 'sound': 'live'}
"""

from __future__ import annotations

import re

from .vocab import CLAP_INST, STEM_OF

# 표현 -> (정규 단어, 악기, 음색)
LEXICON: dict[str, tuple[str, str, str | None]] = {
    # 드럼
    "live drums": ("live drums", "drums", "live"), "acoustic drums": ("live drums", "drums", "live"),
    "drum machine": ("drum machine", "drums", "drum machine"), "drum kit": ("drums", "drums", None),
    "drums": ("drums", "drums", None), "drum": ("drums", "drums", None),
    "kick drum": ("drums", "drums", None), "kick": ("drums", "drums", None), "kicks": ("drums", "drums", None),
    "snare drum": ("drums", "drums", None), "snare": ("drums", "drums", None), "snares": ("drums", "drums", None),
    "hi hat": ("drums", "drums", None), "hi hats": ("drums", "drums", None),     # 'hi-hat'은 하이픈이 공백이 됨
    "hihat": ("drums", "drums", None), "hihats": ("drums", "drums", None),
    "cymbal": ("drums", "drums", None), "cymbals": ("drums", "drums", None),
    "breakbeat": ("drums", "drums", None), "breakbeats": ("drums", "drums", None),
    # 베이스
    "electric bass": ("electric bass", "bass", "electric"), "bass guitar": ("electric bass", "bass", "electric"),
    "synth bass": ("synth bass", "bass", "synth"), "bass": ("bass", "bass", None),
    # 기타
    "clean electric guitar": ("clean electric guitar", "electric guitar", "clean"),
    "clean guitar": ("clean electric guitar", "electric guitar", "clean"),
    "distorted electric guitar": ("distorted electric guitar", "electric guitar", "distorted"),
    "distorted guitar": ("distorted electric guitar", "electric guitar", "distorted"),
    "overdriven guitar": ("distorted electric guitar", "electric guitar", "distorted"),
    "electric guitar": ("electric guitar", "electric guitar", None),
    "acoustic guitar": ("acoustic guitar", "acoustic guitar", None),
    "guitar": ("guitar", "guitar", None),
    # 피아노
    "rhodes electric piano": ("rhodes electric piano", "piano", "rhodes"),
    "rhodes": ("rhodes electric piano", "piano", "rhodes"),
    "electric piano": ("rhodes electric piano", "piano", "rhodes"),
    "acoustic piano": ("acoustic piano", "piano", "acoustic"), "grand piano": ("acoustic piano", "piano", "acoustic"),
    "piano": ("piano", "piano", None),
    # other 스템 (CLAP)
    "brass section": ("brass section", "brass section", None), "horn section": ("brass section", "brass section", None),
    "horns": ("brass section", "brass section", None), "brass": ("brass section", "brass section", None),
    "trumpet": ("brass section", "brass section", None), "trombone": ("brass section", "brass section", None),
    "saxophone": ("saxophone", "saxophone", None), "sax": ("saxophone", "saxophone", None),
    "string section": ("strings", "strings", None), "strings": ("strings", "strings", None),
    "violin": ("strings", "strings", None), "cello": ("strings", "strings", None),
    "hammond organ": ("organ", "organ", None), "organ": ("organ", "organ", None),
    "synth pad": ("synth pad", "synth pad", None), "pad": ("synth pad", "synth pad", None),
    # 보컬
    "vocals": ("vocals", "vocals", None), "vocal": ("vocals", "vocals", None),
}
UNMEASURED = ("flute", "harp", "clarinet", "harmonica", "banjo", "ukulele", "accordion", "marimba", "xylophone",
              "vibraphone", "tambourine", "shaker", "congas", "bongos", "percussion", "synthesizer", "synth")
GENRES = ("funk", "disco", "soul", "rock", "pop", "jazz", "rnb", "r&b", "hip hop", "house", "blues", "reggae",
          "country", "metal", "ballad", "electronic", "latin")


def _measure(inst: str) -> str:
    if inst in STEM_OF:
        return f"stem:{STEM_OF[inst]}"
    if inst in CLAP_INST:
        return "clap:other"
    return "none"


def parse(prompt: str) -> dict:
    # 쉼표·세미콜론·슬래시·줄바꿈은 " , "로 남겨, 'Synth, Bass'가 'synth bass' 한 단어로 붙지 않게 한다
    text = re.sub(r"[^a-z0-9&\s,;/|]", " ", prompt.lower())
    text = " " + re.sub(r"[,;/|\n]", " , ", text) + " "
    text = re.sub(r"\s+", " ", text)
    # 장르 이름 속 악기 단어('drum and bass'의 drum·bass)는 악기로 세지 않는다
    text = re.sub(r" drum (?:and|n|&) bass ", lambda m: " " + "_" * (len(m.group(0)) - 2) + " ", text)
    found: list[tuple[int, dict]] = []
    seen = set()
    for phrase in sorted(LEXICON, key=len, reverse=True):
        for m in re.finditer(rf" {re.escape(phrase)} ", text):
            word, inst, sound = LEXICON[phrase]
            if word not in seen:
                seen.add(word)
                found.append((m.start(), {"word": word, "instrument": inst, "measure": _measure(inst), "sound": sound}))
            text = text[:m.start()] + " " + "_" * (len(phrase)) + " " + text[m.end():]
    found.sort(key=lambda x: x[0])
    unmeasured = [w for w in UNMEASURED if re.search(rf" {re.escape(w)} ", text)]
    tempo = re.search(r"(\d{2,3})\s*bpm", prompt.lower())
    genre = next((g for g in GENRES if re.search(rf"\b{re.escape(g)}\b", prompt.lower())), None)
    return {
        "prompt": prompt,
        "genre": genre,
        "tempo_bpm": int(tempo.group(1)) if tempo else None,
        "instrumental": "instrumental" in prompt.lower(),
        "instruments": [x for _, x in found],
        "unmeasured": unmeasured,
    }
