"""테스트용 가상 학생 명단(20명) 생성과 CSV 업로드 처리."""
import io
import random

import pandas as pd

SURNAMES = list("김이박최정강조윤장임한오서신권황안송류홍")
GIVEN = ["민준", "서연", "도윤", "하은", "시우", "지민", "예준", "서윤", "주원", "지우",
         "하준", "수아", "지호", "채원", "건우", "다은", "우진", "소율", "현우", "윤서",
         "선우", "예린", "유찬", "가은", "은호", "나연"]
EYESIGHT = ["좋음", "보통", "나쁨"]
PERSONALITY = ["활발", "보통", "차분"]

# CSV 열 이름(한글) <-> DB 필드
CSV_COLUMNS = {"번호": "number", "이름": "name", "성별": "gender",
               "시력": "eyesight", "성향": "personality", "비고": "note"}


def make_sample_students(n=20, seed=None):
    rnd = random.Random(seed)
    names = set()
    while len(names) < n:
        names.add(rnd.choice(SURNAMES) + rnd.choice(GIVEN))
    rows = []
    for i, name in enumerate(sorted(names, key=lambda _: rnd.random()), start=1):
        rows.append({
            "number": i,
            "name": name,
            "gender": rnd.choice(["남", "여"]),
            "eyesight": rnd.choices(EYESIGHT, weights=[5, 4, 2])[0],
            "personality": rnd.choices(PERSONALITY, weights=[3, 4, 3])[0],
            "note": "",
        })
    return rows


def template_csv():
    """업로드용 양식 CSV (엑셀에서 한글이 깨지지 않도록 utf-8-sig)."""
    df = pd.DataFrame([
        {"번호": 1, "이름": "홍길동", "성별": "남", "시력": "나쁨", "성향": "활발", "비고": ""},
        {"번호": 2, "이름": "김영희", "성별": "여", "시력": "좋음", "성향": "차분", "비고": ""},
    ])
    return df.to_csv(index=False).encode("utf-8-sig")


def parse_csv(file_bytes):
    """업로드된 CSV를 학생 dict 목록으로 변환. (rows, 경고 목록)을 돌려줍니다.

    엑셀에서 저장한 CSV(cp949)와 UTF-8 모두 읽습니다. 번호·이름 열은 필수입니다.
    """
    df = None
    for enc in ("utf-8-sig", "cp949", "euc-kr"):
        try:
            df = pd.read_csv(io.BytesIO(file_bytes), encoding=enc, dtype=str)
            break
        except (UnicodeDecodeError, pd.errors.ParserError):
            continue
    if df is None:
        raise ValueError("CSV 파일을 읽을 수 없습니다. 엑셀에서 'CSV UTF-8' 형식으로 저장해 보세요.")

    df.columns = [c.strip() for c in df.columns]
    if "이름" not in df.columns:
        raise ValueError("'이름' 열이 필요합니다. 양식 파일을 내려받아 참고하세요.")

    warnings = []
    df = df.fillna("")
    if "번호" not in df.columns or (df["번호"].str.strip() == "").any():
        df["번호"] = range(1, len(df) + 1)
        warnings.append("번호가 비어 있어서 위에서부터 차례대로 1번, 2번, …으로 매겼습니다.")

    rows, seen = [], set()
    for _, r in df.iterrows():
        name = str(r["이름"]).strip()
        if not name:
            continue
        try:
            num = int(float(r["번호"]))
        except ValueError:
            raise ValueError(f"번호 칸에 숫자가 아닌 값('{r['번호']}')이 있습니다.")
        if num in seen:
            raise ValueError(f"{num}번이 두 번 이상 나옵니다. 번호가 겹치지 않게 고쳐 주세요.")
        seen.add(num)
        eye = str(r.get("시력", "")).strip() or "보통"
        per = str(r.get("성향", "")).strip() or "보통"
        if eye not in EYESIGHT:
            warnings.append(f"{name}: 시력 값 '{eye}'은(는) 좋음/보통/나쁨 중 하나가 아니어서 '보통'으로 처리했습니다.")
            eye = "보통"
        if per not in PERSONALITY:
            warnings.append(f"{name}: 성향 값 '{per}'은(는) 활발/보통/차분 중 하나가 아니어서 '보통'으로 처리했습니다.")
            per = "보통"
        rows.append({"number": num, "name": name, "gender": str(r.get("성별", "")).strip(),
                     "eyesight": eye, "personality": per, "note": str(r.get("비고", "")).strip()})
    if not rows:
        raise ValueError("학생이 한 명도 없습니다.")
    return rows, warnings
