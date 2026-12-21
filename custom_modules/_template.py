"""새 모듈 템플릿 — 이 파일을 복사해서 이름을 바꾸세요 (밑줄 _ 로 시작하면 불러오지 않습니다).

예: cp _template.py birthday.py
"""

MODULE_INFO = {
    "id": "my_tool",            # 영문 고유 이름 (다른 모듈과 겹치지 않게)
    "name": "나의 기능",           # 메뉴에 보일 이름
    "icon": "🧩",
    "description": "이 기능이 하는 일을 한 줄로",
}


def summary(ctx):
    """(선택) 대시보드 카드에 보일 짧은 요약."""
    ctx.st.metric("학생 수", len(ctx.students))


def render(ctx):
    """(필수) 기능 화면.

    ctx.st        : Streamlit (st.button, st.dataframe ...)
    ctx.students  : 학생 명단 [{id, number, name, gender, eyesight, personality, note}, ...]
    ctx.teacher   : 로그인한 교사 {id, username, name, class_name}
    ctx.get(key) / ctx.set(key, value) : 이 모듈 전용 저장 공간
    ctx.db        : 출결 등 공통 DB 함수 (core/db.py)
    """
    st = ctx.st
    st.write("여기에 기능을 만들어 보세요!")
    st.dataframe(ctx.students)
