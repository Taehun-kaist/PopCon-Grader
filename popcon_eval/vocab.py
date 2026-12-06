"""여러 모듈이 같이 쓰는 이름표와 그림 색.

- STEM_OF: 프롬프트의 악기 단어 → Demucs 스템 (스템 음량으로 직접 재는 악기)
- CLAP_INST: '그 외' 스템 안에서 따로 찾는 악기 단어
- COLORS 등: matplotlib 그림용 색
"""

# 악기 -> 스템 (스템 음량으로 직접 재는 악기)
STEM_OF = {"drums": "drums", "bass": "bass", "electric guitar": "guitar", "acoustic guitar": "guitar",
           "guitar": "guitar", "piano": "piano", "vocals": "vocals"}
# '그 외(other)' 스템 안에서 따로 찾는 악기
CLAP_INST = ("brass section", "saxophone", "strings", "organ", "synth pad")

COLORS = {
    "drums": "#2a78d6",
    "bass": "#eb6834",
    "guitar": "#1baf7a",
    "piano": "#eda100",
    "other": "#e87ba4",
    "vocals": "#008300",
}
ORDER = ("drums", "bass", "guitar", "piano", "other", "vocals")
SURFACE = "#fcfcfb"
TEXT = "#0b0b0b"
TEXT2 = "#52514e"
GRID = "#e4e3df"
