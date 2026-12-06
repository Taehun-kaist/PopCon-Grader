"""PopCon-Grader: 프롬프트 + 완성곡 -> 요청한 요소별 측정값과 시간축 보드.

모듈
- app:              로컬 웹 앱 (노래·프롬프트 올리기, 분석 진행, 보드 보기)
- board:            곡 하나 -> 보드 HTML (명령줄로도 실행)
- board_analyze:    곡 하나 -> 8개 요소 분석 결과(JSON)
- requirements:     프롬프트 -> 8개 요소 요구사항 (고정 틀, 없는 요소는 비움)
- prompt_parse:     프롬프트 악기 어휘
- separate:         Demucs 6스템 분리 + 디스크 캐시
- partial_loudness: 섞인 곡 안에서 각 스템이 들리는 크기 (Glasberg·Moore 부분 음량)
- arrangement:      악기 구성이 바뀌는 구간 나누기
- ribbon:           부분 음량 캐시 읽기
- sections:         반복 구간 나누기 (구조 모델이 없을 때)
- songform:         노래 형식 구간 (SongFormer)
- genre_discogs:    장르 (디스콕스 스타일 400개, MAEST)
- progression:      마디와 반복되는 코드 진행 묶음
- http_range:       음원 부분 전송 (보드에서 앞뒤로 옮겨 듣기)
- vocab:            공용 이름표와 그림 색
"""

import os
import sys


def exit_now(code: int = 0) -> None:
    """출력을 비우고 즉시 종료한다.

    Windows에서 torch(CUDA)·transformers·librosa를 함께 쓴 뒤 인터프리터 종료 단계가 멈추는 일이 있어서,
    결과를 다 쓴 CLI 끝에서 이걸 부른다.
    """
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(code)
