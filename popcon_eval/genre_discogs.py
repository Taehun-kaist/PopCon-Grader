"""장르: 디스콕스 스타일 400개 분류 모델 MAEST (Alonso-Jiménez 외, ISMIR 2023, 바르셀로나 MTG).

모델: mtg-upf/discogs-maest-30s-pw-73e-ts (허깅페이스, 비상업 CC BY-NC-SA 4.0)
  디스콕스 메타데이터에 맞춘 약 330만 곡으로 학습. 구조는 AST와 같아 transformers의 ASTForAudioClassification으로 읽는다.
  저장소의 입력 변환 코드(feature_extraction_maest.py)를 읽어 보고 같은 계산을 여기에 옮겼다(원격 코드 실행 없음):
  16kHz, 창 512·간격 256 한 창, 멜 96개(슬레이니), log10(1 + 10000·x), (x − 2.0676) / (2 × 1.2683), 30초(1876프레임)로 자르거나 채움.
출력: 스타일마다 0~1 확률(여러 개가 동시에 높을 수 있음, 합이 1이 아님). 10초마다, 앞뒤를 포함한 30초 창으로 계산.
"""

from __future__ import annotations

import numpy as np

MODEL_ID = "mtg-upf/discogs-maest-30s-pw-73e-ts"
SR = 16_000
WIN_S, HOP_S = 30.0, 10.0
N_FRAMES = 1876
MEAN, STD = 2.06755686098554, 1.268292820667291

PARENT_KO = {
    "Blues": "블루스", "Brass & Military": "관악·군악", "Children's": "어린이", "Classical": "클래식", "Electronic": "전자 음악",
    "Folk, World, & Country": "포크·월드·컨트리", "Funk / Soul": "펑크·소울", "Hip Hop": "힙합", "Jazz": "재즈", "Latin": "라틴",
    "Non-Music": "음악 아님", "Pop": "팝", "Reggae": "레게", "Rock": "록", "Stage & Screen": "무대·영상 음악",
}
STYLE_KO = {
    # 블루스
    "Boogie Woogie": "부기우기", "Chicago Blues": "시카고 블루스", "Country Blues": "컨트리 블루스", "Delta Blues": "델타 블루스",
    "Electric Blues": "일렉트릭 블루스", "Harmonica Blues": "하모니카 블루스", "Jump Blues": "점프 블루스",
    "Louisiana Blues": "루이지애나 블루스", "Modern Electric Blues": "모던 일렉트릭 블루스", "Piano Blues": "피아노 블루스",
    "Rhythm & Blues": "리듬 앤 블루스", "Texas Blues": "텍사스 블루스",
    # 관악·군악, 어린이
    "Brass Band": "브라스 밴드", "Marches": "행진곡", "Military": "군가", "Educational": "교육용", "Nursery Rhymes": "동요",
    "Story": "동화",
    # 클래식
    "Baroque": "바로크", "Choral": "합창곡", "Classical": "고전파", "Contemporary": "현대", "Impressionist": "인상주의",
    "Medieval": "중세", "Modern": "근대", "Neo-Classical": "신고전주의", "Neo-Romantic": "신낭만주의", "Opera": "오페라",
    "Post-Modern": "포스트모던", "Renaissance": "르네상스", "Romantic": "낭만파",
    # 전자 음악
    "Abstract": "추상 전자", "Acid": "애시드", "Acid House": "애시드 하우스", "Acid Jazz": "애시드 재즈", "Ambient": "앰비언트",
    "Bassline": "베이스라인", "Beatdown": "비트다운", "Berlin-School": "베를린 스쿨", "Big Beat": "빅비트", "Bleep": "블립",
    "Breakbeat": "브레이크비트", "Breakcore": "브레이크코어", "Breaks": "브레이크스", "Broken Beat": "브로큰 비트",
    "Chillwave": "칠웨이브", "Chiptune": "칩튠", "Dance-pop": "댄스 팝", "Dark Ambient": "다크 앰비언트", "Darkwave": "다크웨이브",
    "Deep House": "딥 하우스", "Deep Techno": "딥 테크노", "Disco": "디스코", "Disco Polo": "디스코 폴로", "Donk": "동크",
    "Downtempo": "다운템포", "Drone": "드론", "Drum n Bass": "드럼 앤 베이스", "Dub": "더브", "Dub Techno": "더브 테크노",
    "Dubstep": "덥스텝", "Dungeon Synth": "던전 신스", "EBM": "일렉트로닉 보디 뮤직", "Electro": "일렉트로",
    "Electro House": "일렉트로 하우스", "Electroclash": "일렉트로클래시", "Euro House": "유로 하우스", "Euro-Disco": "유로 디스코",
    "Eurobeat": "유로비트", "Eurodance": "유로댄스", "Experimental": "실험 음악", "Freestyle": "프리스타일",
    "Future Jazz": "퓨처 재즈", "Gabber": "개버", "Garage House": "개러지 하우스", "Ghetto": "게토", "Ghetto House": "게토 하우스",
    "Glitch": "글리치", "Goa Trance": "고아 트랜스", "Grime": "그라임", "Halftime": "하프타임", "Hands Up": "핸즈업",
    "Happy Hardcore": "해피 하드코어", "Hard House": "하드 하우스", "Hard Techno": "하드 테크노", "Hard Trance": "하드 트랜스",
    "Hardcore": "하드코어", "Hardstyle": "하드스타일", "Hi NRG": "하이 에너지", "Hip Hop": "힙합", "Hip-House": "힙하우스",
    "House": "하우스", "IDM": "지능형 댄스 음악", "Illbient": "일비언트", "Industrial": "인더스트리얼", "Italo House": "이탈로 하우스",
    "Italo-Disco": "이탈로 디스코", "Italodance": "이탈로댄스", "Jazzdance": "재즈댄스", "Juke": "주크", "Jumpstyle": "점프스타일",
    "Jungle": "정글", "Latin": "라틴", "Leftfield": "레프트필드", "Makina": "마키나", "Minimal": "미니멀",
    "Minimal Techno": "미니멀 테크노", "Modern Classical": "현대 클래식", "Musique Concrète": "구체 음악", "Neofolk": "네오포크",
    "New Age": "뉴에이지", "New Beat": "뉴비트", "New Wave": "뉴웨이브", "Noise": "노이즈", "Nu-Disco": "뉴 디스코",
    "Power Electronics": "파워 일렉트로닉스", "Progressive Breaks": "프로그레시브 브레이크스",
    "Progressive House": "프로그레시브 하우스", "Progressive Trance": "프로그레시브 트랜스", "Psy-Trance": "사이 트랜스",
    "Rhythmic Noise": "리드믹 노이즈", "Schranz": "슈란츠", "Sound Collage": "사운드 콜라주", "Speed Garage": "스피드 개러지",
    "Speedcore": "스피드코어", "Synth-pop": "신스팝", "Synthwave": "신스웨이브", "Tech House": "테크 하우스",
    "Tech Trance": "테크 트랜스", "Techno": "테크노", "Trance": "트랜스", "Tribal": "트라이벌", "Tribal House": "트라이벌 하우스",
    "Trip Hop": "트립합", "Tropical House": "트로피컬 하우스", "UK Garage": "영국 개러지", "Vaporwave": "베이퍼웨이브",
    # 포크·월드·컨트리
    "African": "아프리카 음악", "Bluegrass": "블루그래스", "Cajun": "케이준", "Canzone Napoletana": "나폴리 민요",
    "Catalan Music": "카탈루냐 음악", "Celtic": "켈트 음악", "Country": "컨트리", "Fado": "파두", "Flamenco": "플라멩코",
    "Folk": "포크", "Gospel": "가스펠", "Highlife": "하이라이프", "Hillbilly": "힐빌리", "Hindustani": "힌두스탄 음악",
    "Honky Tonk": "홍키통크", "Indian Classical": "인도 고전 음악", "Laïkó": "라이코", "Nordic": "북유럽 민속 음악",
    "Pacific": "태평양 음악", "Polka": "폴카", "Raï": "라이", "Romani": "로마니 음악", "Soukous": "수쿠스", "Séga": "세가",
    "Volksmusik": "독일 민속 음악", "Zouk": "주크(카리브)", "Éntekhno": "엔테크노",
    # 펑크·소울
    "Afrobeat": "아프로비트", "Boogie": "부기", "Contemporary R&B": "현대 알앤비", "Free Funk": "프리 펑크", "Funk": "펑크",
    "Neo Soul": "네오 소울", "New Jack Swing": "뉴 잭 스윙", "P.Funk": "피펑크", "Psychedelic": "사이키델릭", "Soul": "소울",
    "Swingbeat": "스윙비트", "UK Street Soul": "영국 스트리트 소울",
    # 힙합
    "Bass Music": "베이스 뮤직", "Boom Bap": "붐뱁", "Bounce": "바운스", "Britcore": "브릿코어", "Cloud Rap": "클라우드 랩",
    "Conscious": "컨셔스 힙합", "Crunk": "크렁크", "Cut-up/DJ": "컷업·디제이", "DJ Battle Tool": "디제이 배틀용",
    "G-Funk": "지펑크", "Gangsta": "갱스터 랩", "Hardcore Hip-Hop": "하드코어 힙합", "Horrorcore": "호러코어",
    "Instrumental": "연주곡 힙합", "Jazzy Hip-Hop": "재지 힙합", "Miami Bass": "마이애미 베이스", "Pop Rap": "팝 랩",
    "Ragga HipHop": "라가 힙합", "RnB/Swing": "알앤비·스윙", "Screw": "스크루", "Thug Rap": "서그 랩", "Trap": "트랩",
    "Turntablism": "턴테이블리즘",
    # 재즈
    "Afro-Cuban Jazz": "아프로 쿠반 재즈", "Avant-garde Jazz": "아방가르드 재즈", "Big Band": "빅밴드", "Bop": "밥",
    "Bossa Nova": "보사노바", "Contemporary Jazz": "현대 재즈", "Cool Jazz": "쿨 재즈", "Dixieland": "딕실랜드",
    "Easy Listening": "이지 리스닝", "Free Improvisation": "자유 즉흥", "Free Jazz": "프리 재즈", "Fusion": "퓨전",
    "Gypsy Jazz": "집시 재즈", "Hard Bop": "하드 밥", "Jazz-Funk": "재즈 펑크", "Jazz-Rock": "재즈 록", "Latin Jazz": "라틴 재즈",
    "Modal": "모달 재즈", "Post Bop": "포스트 밥", "Ragtime": "래그타임", "Smooth Jazz": "스무스 재즈", "Soul-Jazz": "소울 재즈",
    "Space-Age": "스페이스 에이지", "Swing": "스윙",
    # 라틴
    "Afro-Cuban": "아프로 쿠반", "Baião": "바이앙", "Batucada": "바투카다", "Beguine": "비긴", "Bolero": "볼레로",
    "Boogaloo": "부갈루", "Bossanova": "보사노바", "Cha-Cha": "차차", "Charanga": "차랑가", "Compas": "콤파",
    "Cubano": "쿠바 음악", "Cumbia": "쿰비아", "Descarga": "데스카르가", "Forró": "포호", "Guaguancó": "과관코",
    "Guajira": "과히라", "Guaracha": "과라차", "MPB": "브라질 대중음악", "Mambo": "맘보", "Mariachi": "마리아치",
    "Merengue": "메렝게", "Norteño": "노르테뇨", "Nueva Cancion": "누에바 칸시온", "Pachanga": "파창가", "Porro": "포로",
    "Ranchera": "란체라", "Reggaeton": "레게톤", "Rumba": "룸바", "Salsa": "살사", "Samba": "삼바", "Son": "손",
    "Son Montuno": "손 몬투노", "Tango": "탱고", "Tejano": "테하노", "Vallenato": "바예나토",
    # 음악 아님
    "Audiobook": "오디오북", "Comedy": "코미디", "Dialogue": "대화", "Education": "교육", "Field Recording": "현장 녹음",
    "Interview": "인터뷰", "Monolog": "독백", "Poetry": "시 낭송", "Political": "정치 연설", "Promotional": "홍보",
    "Radioplay": "라디오 드라마", "Religious": "종교", "Spoken Word": "낭독",
    # 팝
    "Ballad": "발라드", "Bollywood": "볼리우드", "Bubblegum": "버블검 팝", "Chanson": "샹송", "City Pop": "시티팝",
    "Europop": "유로팝", "Indie Pop": "인디 팝", "J-pop": "제이팝", "K-pop": "케이팝", "Kayōkyoku": "가요쿄쿠(일본 가요)",
    "Light Music": "경음악", "Music Hall": "뮤직홀", "Novelty": "노벨티", "Parody": "패러디", "Schlager": "슐라거",
    "Vocal": "보컬 팝",
    # 레게
    "Calypso": "칼립소", "Dancehall": "댄스홀", "Lovers Rock": "러버스 록", "Ragga": "라가", "Reggae": "레게",
    "Reggae-Pop": "레게 팝", "Rocksteady": "록스테디", "Roots Reggae": "루츠 레게", "Ska": "스카", "Soca": "소카",
    # 록
    "AOR": "성인 취향 록", "Acid Rock": "애시드 록", "Acoustic": "어쿠스틱", "Alternative Rock": "얼터너티브 록",
    "Arena Rock": "아레나 록", "Art Rock": "아트 록", "Atmospheric Black Metal": "앳모스페릭 블랙 메탈", "Avantgarde": "아방가르드",
    "Beat": "비트 음악", "Black Metal": "블랙 메탈", "Blues Rock": "블루스 록", "Brit Pop": "브릿팝", "Classic Rock": "클래식 록",
    "Coldwave": "콜드웨이브", "Country Rock": "컨트리 록", "Crust": "크러스트", "Death Metal": "데스 메탈", "Deathcore": "데스코어",
    "Deathrock": "데스록", "Depressive Black Metal": "디프레시브 블랙 메탈", "Doo Wop": "두왑", "Doom Metal": "둠 메탈",
    "Dream Pop": "드림 팝", "Emo": "이모", "Ethereal": "이서리얼", "Folk Metal": "포크 메탈", "Folk Rock": "포크 록",
    "Funeral Doom Metal": "퓨너럴 둠 메탈", "Funk Metal": "펑크 메탈", "Garage Rock": "개러지 록", "Glam": "글램 록",
    "Goregrind": "고어그라인드", "Goth Rock": "고스 록", "Gothic Metal": "고딕 메탈", "Grindcore": "그라인드코어",
    "Grunge": "그런지", "Hard Rock": "하드 록", "Heavy Metal": "헤비메탈", "Indie Rock": "인디 록", "Krautrock": "크라우트록",
    "Lo-Fi": "로파이", "Lounge": "라운지", "Math Rock": "매스 록", "Melodic Death Metal": "멜로딕 데스 메탈",
    "Melodic Hardcore": "멜로딕 하드코어", "Metalcore": "메탈코어", "Mod": "모드", "No Wave": "노 웨이브", "Noisecore": "노이즈코어",
    "Nu Metal": "뉴 메탈", "Oi": "오이 펑크", "Pop Punk": "팝 펑크", "Pop Rock": "팝 록", "Pornogrind": "포르노그라인드",
    "Post Rock": "포스트 록", "Post-Hardcore": "포스트 하드코어", "Post-Metal": "포스트 메탈", "Post-Punk": "포스트 펑크",
    "Power Metal": "파워 메탈", "Power Pop": "파워 팝", "Power Violence": "파워 바이올런스", "Prog Rock": "프로그레시브 록",
    "Progressive Metal": "프로그레시브 메탈", "Psychedelic Rock": "사이키델릭 록", "Psychobilly": "사이코빌리",
    "Pub Rock": "펍 록", "Punk": "펑크 록", "Rock & Roll": "로큰롤", "Rockabilly": "로커빌리", "Shoegaze": "슈게이즈",
    "Sludge Metal": "슬러지 메탈", "Soft Rock": "소프트 록", "Southern Rock": "서던 록", "Space Rock": "스페이스 록",
    "Speed Metal": "스피드 메탈", "Stoner Rock": "스토너 록", "Surf": "서프 록", "Symphonic Rock": "심포닉 록",
    "Technical Death Metal": "테크니컬 데스 메탈", "Thrash": "스래시 메탈", "Twist": "트위스트", "Viking Metal": "바이킹 메탈",
    "Yé-Yé": "예예",
    # 무대·영상 음악
    "Musical": "뮤지컬", "Score": "영화 음악(스코어)", "Soundtrack": "사운드트랙", "Theme": "주제곡",
}

_m: dict = {}


def _model():
    if not _m:
        import torch
        from transformers import ASTForAudioClassification

        dev = "cuda" if torch.cuda.is_available() else "cpu"
        model = ASTForAudioClassification.from_pretrained(MODEL_ID).to(dev).eval()
        _m.update(model=model, dev=dev, labels=[model.config.id2label[i] for i in range(len(model.config.id2label))])
    return _m


def _features(y16: np.ndarray) -> np.ndarray:
    """저장소 feature_extraction_maest.py와 같은 계산 → (1876, 96)."""
    from transformers.audio_utils import mel_filter_bank, spectrogram, window_function

    mel = mel_filter_bank(num_frequency_bins=257, num_mel_filters=96, min_frequency=0, max_frequency=SR / 2,
                          sampling_rate=SR, norm="slaney", mel_scale="slaney")
    S = spectrogram(y16.astype(np.float32), window=window_function(512, "hann"), frame_length=512, hop_length=256,
                    power=2, mel_filters=mel, min_value=1e-30, mel_floor=1e-30, pad_mode="constant").T
    S = np.log10(1 + S * 10000)
    if S.shape[0] < N_FRAMES:
        S = np.vstack([S, np.zeros((N_FRAMES - S.shape[0], S.shape[1]))])
    S = S[:N_FRAMES]
    return ((S - MEAN) / (STD * 2)).astype(np.float32)


def style_probs(y: np.ndarray, sr: int) -> tuple[np.ndarray, list[str], np.ndarray]:
    """모노 음원 → (조각 중심 시각, 스타일 이름 400개, 확률 (조각 수, 400)). 조각 중심은 5, 15, 25…초."""
    import librosa
    import torch

    m = _model()
    y16 = librosa.resample(y.astype(np.float32), orig_sr=sr, target_sr=SR) if sr != SR else y.astype(np.float32)
    dur = len(y16) / SR
    starts = np.arange(0, max(dur - HOP_S / 2, HOP_S / 2), HOP_S)
    feats, times = [], []
    for s in starts:  # 가운데 10초 조각(s ~ s+10)을 앞뒤 10초씩 넓혀 30초 창으로
        a = max(0.0, min(s - HOP_S, dur - WIN_S))
        feats.append(_features(y16[int(a * SR):int((a + WIN_S) * SR)]))
        times.append(min(s + HOP_S / 2, dur))
    P = []
    with torch.no_grad():
        for k in range(0, len(feats), 8):
            x = torch.tensor(np.stack(feats[k:k + 8])).to(m["dev"])
            P.append(torch.sigmoid(m["model"](input_values=x).logits).cpu().numpy())
    return np.array(times), m["labels"], np.concatenate(P)


def ko(label: str) -> str:
    parent, _, style = label.partition("---")
    return STYLE_KO.get(style, style)


def parent_ko(label: str) -> str:
    return PARENT_KO.get(label.partition("---")[0], label.partition("---")[0])
