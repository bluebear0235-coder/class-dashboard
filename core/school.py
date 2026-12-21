"""학교 공통 도우미: 학번 만들기, 요일 이름 등 여러 모듈이 함께 쓰는 작은 함수들."""
import re

WEEKDAYS = ["월", "화", "수", "목", "금"]


def grade_class(teacher):
    """담당 학급 이름(예: '2학년 3반', '2-3')에서 (학년, 반)을 찾습니다. 못 찾으면 None."""
    name = (teacher or {}).get("class_name") or ""
    m = re.search(r"(\d+)\s*학년\s*(\d+)\s*반", name) or re.search(r"^\s*(\d+)\s*-\s*(\d+)\s*$", name)
    return (int(m.group(1)), int(m.group(2))) if m else None


def hakbun(teacher, number):
    """학번 = 학년(1자리) + 반(2자리) + 번호(2자리). 예: 2학년 3반 5번 → 20305.

    학급 이름에서 학년·반을 알 수 없으면 번호를 그대로 돌려줍니다.
    """
    gc = grade_class(teacher)
    if not gc:
        return str(number)
    return f"{gc[0]}{gc[1]:02d}{int(number):02d}"


def student_label(teacher, s):
    return f"{hakbun(teacher, s['number'])} {s['name']}"


def josa(word, pair):
    """받침에 맞는 조사를 붙입니다. 예: josa('결석', '으로/로') → '결석으로', josa('민지', '이/가') → '민지가'."""
    a, b = pair.split("/")
    ch = str(word).rstrip("’'\")」』 ")[-1:] if word else ""  # 따옴표·괄호 앞 글자로 판단
    if not ("가" <= ch <= "힣"):
        return f"{word}{a}({b})" if a != "으로" else f"{word}(으)로"
    jong = (ord(ch) - 0xAC00) % 28
    if a == "으로":  # 받침이 없거나 ㄹ 받침이면 '로'
        return f"{word}{'로' if jong in (0, 8) else '으로'}"
    return f"{word}{a if jong else b}"
