# PopCon-Grader — 프롬프트 반영도 채점기

글로 노래를 만드는 생성 모델(예: Suno)에 넣은 **프롬프트**와 그렇게 만든 **노래**를 함께 올리면, 프롬프트에서 요청한 요소가 노래에 실제로 들어갔는지 요소마다 재서 보여 주는 로컬 웹 도구입니다.

"funk, instrumental, 110 bpm, live drums, electric bass, brass section"이라고 썼다면, 확인할 것은 다음 다섯 가지입니다.

- 정말 펑크로 들리는가
- 보컬은 정말 없는가
- 템포는 110 bpm 근처인가
- 드럼·베이스·금관은 들어갔는가
- 들어갔다면 곡의 어느 부분에서 들리는가

PopCon-Grader는 이 물음에 맞춰 측정값과 시간축을 보여 줍니다.

## 무엇을 하나

```
프롬프트 ──▶ 요구사항 추출 ──┐
                              ├──▶ 요청 ↔ 측정값 나란히 + 시간축 보드
노래 ──────▶ 8개 요소 측정 ──┘
```

1. **프롬프트에서 요구사항을 뽑습니다.** 틀은 8개 요소로 고정되어 있고, 프롬프트에 없는 요소는 비워 둡니다. 결과는 JSON입니다.
2. **노래를 8개 요소로 잽니다.** 스템 분리, 부분 음량, 악기·장르 분류, 박·마디 추적, 화성 분석, 구조 분석을 거칩니다.
3. **보드에 요청과 측정값을 나란히 놓습니다.**
   - 요청한 요소에는 표시를 붙이고, 요청한 단어는 프롬프트 안에서 강조합니다.
   - 시간축 위에서 재생 위치를 따라가며 어느 구간에서 무엇이 들리는지 봅니다.

### 채점 방식

요소마다 **요청**과 **측정값**을 짝지어 보여 줍니다. 예를 들면 다음과 같습니다.

| 요소 | 요청 | 측정 |
|---|---|---|
| 템포 | 110 bpm | 가장 가까운 값과 그 차이 (박 추적이 2배·절반으로 잡히는 경우도 함께) |
| 악기 | brass section | 금관 확률, 그 소리가 들어 있는 스템이 곡에서 들리는 비율 |

총점 하나나 합격·불합격으로 줄이지는 않습니다. 판단 근거가 되는 숫자와 시간축을 정확히 보여 주는 데까지가 이 도구의 몫입니다.

## 8개 요소

| 요소 | 프롬프트에서 뽑는 것 (예) | 재는 방법 |
|---|---|---|
| 악기 종류 | `live drums`, `electric bass`, `brass section` | Demucs 6스템 분리. 각 스템에 AudioSet 분류 모델(AST)을 돌려 10초 조각마다 악기별 확률을 냄 |
| 악기 음량 | `brass-led`, `subtle piano` | 스템마다 부분 음량(섞인 곡 안에서 실제로 들리는 크기, Glasberg·Moore 모델)을 1초 단위로 구해 비율로 나타냄. 악기 구성이 바뀌는 지점에서 구간을 나눔 |
| 템포 | `110 bpm` | 박 추적 후 박 간격으로 시간별 BPM. 실제의 절반·2배로 잡히는 경우를 위해 그 값도 함께 표시 |
| 장르 | `funk`, `soul` | 디스콕스 스타일 400개 분류 모델(MAEST). 10초마다 앞뒤를 포함한 30초를 넣어 스타일별 확률을 냄 |
| 화성 | `in A minor`, `Am - F - C - G` | 드럼·보컬을 뺀 스템으로 계산 (아래 세 줄) |
| 길이 | `3:00`, `180 seconds` | 파일 길이 |
| 구조 | `verse`, `chorus`, `bridge` | SongFormer로 인트로·벌스·프리코러스·코러스·브리지·간주·아웃트로 구간을 나눔 |
| 보컬 | `instrumental`, `female vocal` | 보컬 스템의 부분 음량 비율. 보컬 스템에 AST를 돌려 노래·여성·남성·랩 확률을 냄 |

화성은 세 가지를 잽니다.

- **조성:** 크로마 평균과 Krumhansl–Kessler 조성 윤곽의 상관으로 정합니다.
- **코드:** 박마다 장·단 3화음 틀과 비교한 뒤 평활합니다.
- **마디와 반복 진행:** 마디는 Beat This!로 찾고, 반복되는 진행을 묶습니다.

## 화면

![항목별 분석 화면](docs/board_items.png)

**첫 화면**

- 노래 파일(mp3, wav, flac, ogg, m4a)을 끌어 놓습니다. 프롬프트는 함께 넣어도 되고 빼도 됩니다.
- 분석 단계가 차례로 표시됩니다: 스템 분리 → 부분 음량 → 악기 구성 구간 → 악기·보컬 판별 → 장르 → 템포 → 화성 → 구조 → 보드 만들기.
- "과거 파일을 선택"에서 지난 분석을 다시 엽니다.

**항목별 분석**

- 맨 위에 프롬프트에서 추출한 요구사항을 보여 줍니다.
- 8개 요소마다 칸 하나에 **요청**(프롬프트 단어)과 **측정**을 나란히 적습니다.
- 요청한 요소가 앞에 오고, 요청하지 않은 요소는 뒤에 흐리게 측정값만 둡니다.
- 칸을 누르면 그 요소의 시간축과 근거 숫자를 자세히 봅니다. 악기 음량은 스템별로 따로 봅니다.
- 재생하면 재생 위치와 '지금 코드'가 따라 움직입니다.

**그래프 분석**

- 요소별 시간축을 위아래로 쌓아, 곡의 어느 구간에서 무엇이 들리는지 한 번에 봅니다.

프롬프트 없이 올린 곡은 요청 없이 8개 요소의 측정값만 보여 줍니다.

## 설치

필요한 것

- Python 3.10 이상 (3.13에서 확인)
- NVIDIA GPU 권장 (CPU로도 돌지만 느림)

1. 패키지를 설치합니다.

   ```bash
   pip install -r popcon_eval/requirements.txt
   ```

2. **구조 분석(SongFormer)은 따로 준비합니다.**
   - SongFormer 저장소를 `external/SongFormer`에 받습니다.
   - 저장소 안내대로 `src/SongFormer/ckpts`에 가중치(SongFormer, MusicFM)를 내려받습니다.
   - 추가로 필요한 패키지(`muq`, `ema-pytorch`, `omegaconf`, `safetensors` 등)를 설치합니다.

나머지 모델 가중치(Demucs, AST, MAEST, Beat This!)는 처음 실행할 때 자동으로 내려받습니다. 이 저장소에는 모델 가중치가 들어 있지 않습니다.

## 실행

사이트를 켜면 http://localhost:8790 에서 열립니다. 이 컴퓨터(127.0.0.1)에서만 접속됩니다. 노래 올리기와 분석도 이 서버가 함께 합니다.

```bash
python site/serve.py
```

포트를 바꾸려면 번호를 붙입니다.

```bash
python site/serve.py 8800
```

모델은 첫 곡을 분석할 때 불러 두고 계속 씁니다. 여러 곡을 올리면 한 곡씩 차례로 분석합니다.

예전의 단순한 화면(`popcon_eval/app_index.html`, `board_template.html`)은 `python -m popcon_eval.app`(http://localhost:8781)으로 열 수 있습니다. 분석 결과는 두 화면이 함께 씁니다.

명령줄에서 보드만 만들 수도 있습니다.

```bash
python -m popcon_eval.board --audio 곡.mp3 --prompt "funk, instrumental, 110 bpm, brass section"
```

프롬프트 없이 측정만 할 때는 `--prompt`를 뺍니다.

```bash
python -m popcon_eval.board --audio 곡.mp3
```

결과물이 생기는 곳

- 올린 노래: `popcon_eval/uploads/`
- 결과: `popcon_eval/out/<id>/`

결과 폴더에는 `board.html`, `board.json`, 음원 사본이 들어갑니다.

## 폴더 구조

```
site/
  serve.py            사이트 서버 (화면 파일 + 분석 요청, 표준 라이브러리 HTTP 서버)
  index.html          첫 화면·항목별 분석·그래프 분석
  main.js, board.js   노래 올리기·진행 표시, 항목별 분석 칸과 재생
  detail.js, graph.js 요소별 자세히 보기, 그래프 분석
  assets/, fonts/     그림, 글꼴(Galmuri9)
popcon_eval/
  app.py              분석 작업 처리 (사이트 서버가 이것을 씀) + 예전 단순 화면 서버
  app_index.html      예전 단순 화면의 첫 화면
  board.py            곡 하나 → 보드 HTML
  board_template.html 보드 화면 틀
  board_analyze.py    곡 하나 → 8개 요소 분석(JSON)
  requirements.py     프롬프트 → 8개 요소 요구사항
  prompt_parse.py     프롬프트 악기 어휘
  separate.py         Demucs 6스템 분리 + 캐시
  partial_loudness.py 부분 음량 (Glasberg·Moore)
  arrangement.py      악기 구성 구간
  sections.py         반복 구간 (구조 모델이 없을 때)
  songform.py         노래 형식 구간 (SongFormer)
  genre_discogs.py    장르 (MAEST)
  progression.py      마디와 반복 코드 진행
  ribbon.py           부분 음량 캐시 읽기
  http_range.py       음원 부분 전송
  vocab.py            공용 이름표와 색
  reference/          외이·중이 전달 함수 값과 그 라이선스
```

## 한계

- **요구사항 추출:** 영어 어휘와 정규식 규칙으로 합니다. 사전에 없는 표현은 놓칩니다. 틀이 고정이라 나중에 언어 모델의 구조화 출력으로 바꿔도 보드는 그대로 동작합니다.
  - 쉼표·세미콜론·슬래시로 나뉜 단어는 서로 붙여 읽지 않습니다(`Synth, Bass`는 신스와 베이스 둘).
  - 조성은 `F#`, `Bb`, `F sharp`, `B flat`, `B♭` 표기를 읽습니다.
  - 장르는 정해 둔 목록 안의 단어만 뽑습니다. 장르 모델(디스콕스 스타일 400개)에 없는 장르(예: hyperpop)는 잴 수 없습니다.
- **스템 분리:** 다른 소리가 조금 새어 들 수 있습니다. 그래서 스템이 거의 안 들리는 조각은 악기 이름을 붙일 때 빼고 봅니다.
- **템포:** 박 추적은 실제의 2배나 절반으로 잡히는 일이 흔합니다.
- **장르:** 확률은 스타일마다 따로 낸 값이라 합이 100%가 아닙니다.
- **코드:** 장·단 3화음만 다룹니다. 그 밖의 화음은 가장 가까운 3화음으로 표시됩니다.
- **구조 이름:** 정확도는 저자 발표 기준입니다. 팝 912곡 시험에서 구간 이름 0.81, 경계 적중(±0.5초) 0.70이었습니다.
- **부분 음량 모델:** 에너지 마스킹만 다룹니다. 들리는 정도의 최종 확인은 사람이 들어 보는 것입니다.

## 사용한 모델과 자료

모델 가중치는 각자의 라이선스를 따릅니다. 일부(MAEST 등)는 비상업 용도로만 쓸 수 있습니다.

| 이름 | 쓰는 곳 | 라이선스 |
|---|---|---|
| Demucs `htdemucs_6s` (Meta) | 6스템 분리 | MIT |
| AST `MIT/ast-finetuned-audioset-10-10-0.4593` | 악기·보컬 확률 | BSD-3-Clause |
| MAEST `mtg-upf/discogs-maest-30s-pw-73e-ts` (MTG) | 장르 | CC BY-NC-SA 4.0 |
| Beat This! (CPJKU, 2024) | 박·마디 | MIT |
| SongFormer (ASLP-lab, 2025), MuQ·MusicFM | 노래 형식 구간 | 각 저장소 라이선스를 따름 |
| Glasberg & Moore 부분 음량 모델 | 들리는 크기 | 논문 방법 구현 |
| 외이·중이 전달 함수 값 (MalcolmSlaney/LoudnessModel) | 부분 음량 | BSD-2 (`popcon_eval/reference/ear_transfer_LICENSE.txt`) |
| Galmuri9 글꼴 (Lee Minseo) | 사이트 글꼴 | SIL OFL 1.1 (`site/fonts/Galmuri-LICENSE.txt`) |
