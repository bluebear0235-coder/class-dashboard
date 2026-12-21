"""모듈 I: 앱 알림 — 문자 대신 학생·학부모 화면의 '알림함'으로 알림을 보내고, 누가 확인했는지 봅니다.

- 반 전체 또는 고른 학생에게, 학생·학부모·둘 다를 골라 보낼 수 있습니다.
- 학생·학부모가 알림을 열고 '확인했어요'를 누르면 교사 화면에 확인 표시가 됩니다.
- 조퇴 승인·거절, 수행평가 점수 공개, 과제 미제출 안내는 다른 메뉴에서 자동/버튼 한 번으로 보내집니다.
- 실제 휴대폰 문자(SMS)는 아닙니다. 학생·학부모 계정이 있어야 받을 수 있습니다.
"""
from datetime import date

import pandas as pd

from core.school import hakbun, josa

MODULE_INFO = {
    "id": "notices",
    "name": "앱 알림",
    "icon": "📢",
    "description": "문자 대신, 학생·학부모 화면의 알림함으로 공지와 안내를 보내고 확인 여부를 볼 수 있습니다.",
    "order": 16,
}

CATEGORIES = ["공지", "과제", "출결", "성적", "행사", "기타"]
AUDIENCE = {"both": "학생 + 학부모", "학생": "학생만", "학부모": "학부모만"}
TEMPLATES = {
    "직접 쓰기": ("공지", "", ""),
    "준비물 안내": ("공지", "내일 준비물 안내", "내일 ○교시 ○○ 수업에 ○○을(를) 꼭 챙겨 오세요."),
    "가정통신문 회신": ("공지", "가정통신문 회신 요청", "오늘 나눠 준 가정통신문을 읽고 ○월 ○일까지 회신서를 제출해 주세요."),
    "체험학습·행사": ("행사", "○○ 행사 안내", "○월 ○일 ○○ 행사가 있습니다. 집합 시각: ○○:○○, 장소: ○○, 준비물: ○○"),
    "시험·수행평가 일정": ("성적", "수행평가 일정 안내", "○○ 과목 수행평가가 ○월 ○일 ○교시에 있습니다. 평가 기준은 수업 시간에 안내한 내용과 같습니다."),
    "상담 주간": ("공지", "학부모 상담 주간 안내", "○월 ○일~○일은 학부모 상담 주간입니다. 상담을 원하시면 담임 교사에게 희망 날짜를 알려 주세요."),
}


def _label(notice, students_by_id, t):
    if not notice["student_ids"]:
        return "반 전체"
    names = [students_by_id[i]["name"] for i in notice["student_ids"] if i in students_by_id]
    return ", ".join(names[:3]) + (f" 외 {len(names) - 3}명" if len(names) > 3 else "")


def summary(ctx):
    st = ctx.st
    items = ctx.db.list_notices(ctx.teacher["id"], limit=4)
    n_acc = len(ctx.db.list_family_accounts(ctx.teacher["id"]))
    if not items:
        st.caption(f"보낸 알림이 없습니다. (알림을 받을 수 있는 학생·학부모 계정 {n_acc}개)")
        return
    for n in items:
        tot = len(n["recipients"])
        st.write(f"• [{n['category']}] **{n['title']}** — 확인 {len(n['reads'])}/{tot}"
                 f" · {n['created'][5:]}")


def _compose(ctx):
    st = ctx.st
    t = ctx.teacher
    tid = t["id"]
    accounts = ctx.db.list_family_accounts(tid)
    if not accounts:
        st.warning("아직 가입한 학생·학부모 계정이 없어요. 알림은 저장되지만, ‘학생·학부모 연동’ 메뉴의 "
                   "연결 코드로 가입한 사람만 알림을 받을 수 있습니다.")
    tpl = st.selectbox("문구 틀", list(TEMPLATES), key="nt_tpl",
                       help="문구 틀을 고르면 아래 제목과 내용이 자동으로 채워집니다. ○ 부분만 고쳐서 보내세요.")
    if st.session_state.get("nt_tpl_applied") != tpl:
        cat, title, body = TEMPLATES[tpl]
        st.session_state.nt_cat, st.session_state.nt_title, st.session_state.nt_body = cat, title, body
        st.session_state.nt_tpl_applied = tpl

    label = {s["id"]: f"{hakbun(t, s['number'])} {s['name']}" for s in ctx.students}
    c1, c2, c3 = st.columns(3)
    cat = c1.selectbox("분류", CATEGORIES, key="nt_cat")
    scope = c2.radio("받는 학생", ["반 전체", "골라서"], horizontal=True, key="nt_scope")
    aud = c3.radio("받는 사람", list(AUDIENCE), format_func=AUDIENCE.get, horizontal=True, key="nt_aud")
    picked = []
    if scope == "골라서":
        picked = st.multiselect("학생 고르기", list(label), format_func=label.get, key="nt_pick")
    title = st.text_input("제목", key="nt_title", max_chars=60)
    body = st.text_area("내용", key="nt_body", height=120)

    preview = {"audience": aud, "student_ids": picked}
    reach = [a for a in accounts if a["role"] in ((aud,) if aud != "both" else ("학생", "학부모"))
             and (not picked or a["student_id"] in picked)]
    st.caption(f"이 알림을 받는 계정: **{len(reach)}개** "
               f"(학생 {sum(a['role'] == '학생' for a in reach)} · 학부모 {sum(a['role'] == '학부모' for a in reach)})")
    if st.button("📨 알림 보내기", type="primary"):
        if not title.strip():
            st.error("제목을 입력해 주세요.")
        elif scope == "골라서" and not picked:
            st.error("받을 학생을 골라 주세요.")
        else:
            ctx.db.send_notice(tid, cat, title.strip(), body.strip(), preview["audience"], picked,
                               f"{t['name']} 선생님")
            st.session_state.nt_flash = f"‘{title.strip()}’ 알림을 보냈습니다. (받는 계정 {len(reach)}개)"
            for k in ("nt_tpl", "nt_tpl_applied", "nt_title", "nt_body", "nt_pick"):
                st.session_state.pop(k, None)
            st.rerun()


def _sent(ctx):
    st = ctx.st
    t = ctx.teacher
    items = ctx.db.list_notices(t["id"])
    if not items:
        st.info("보낸 알림이 없습니다.")
        return
    by_id = {s["id"]: s for s in ctx.students}
    df = pd.DataFrame([{
        "보낸 시각": n["created"], "분류": n["category"] + (" (자동)" if n["auto"] else ""), "제목": n["title"],
        "받는 학생": _label(n, by_id, t), "받는 사람": AUDIENCE.get(n["audience"], n["audience"]),
        "확인": f"{len(n['reads'])} / {len(n['recipients'])}",
        "확인율": (len(n["reads"]) / len(n["recipients"]) if n["recipients"] else 0.0),
    } for n in items])
    st.dataframe(df, hide_index=True, width="stretch", column_config={
        "확인율": st.column_config.ProgressColumn("확인율", min_value=0.0, max_value=1.0, format="percent")})

    st.markdown("**알림별 확인 현황**")
    nid = st.selectbox("알림 고르기", [n["id"] for n in items],
                       format_func=lambda i: next(f"{n['created']} {n['title']}" for n in items if n["id"] == i))
    n = next(n for n in items if n["id"] == nid)
    with st.container(border=True):
        st.markdown(f"**[{n['category']}] {n['title']}**  \n{n['body']}")
        st.caption(f"{n['sender']} · {n['created']}")
    if not n["recipients"]:
        st.caption("이 알림을 받을 수 있는 가입 계정이 없습니다.")
    else:
        st.dataframe(pd.DataFrame([{
            "학번": hakbun(t, a["number"]), "학생": a["student_name"], "계정": f"{a['role']} {a['name']}",
            "확인": f"✅ {n['reads'][a['id']]}" if a["id"] in n["reads"] else "❌ 아직",
        } for a in n["recipients"]]), hide_index=True, width="stretch")
        unread = [a for a in n["recipients"] if a["id"] not in n["reads"]]
        if unread:
            st.caption(f"아직 확인하지 않은 계정 {len(unread)}개: "
                       + ", ".join(f"{a['student_name']}({a['role']})" for a in unread))
    with st.popover("🗑️ 이 알림 삭제"):
        st.warning("학생·학부모의 알림함에서도 삭제됩니다.")
        if st.button("네, 삭제합니다", key=f"nt_del_{nid}"):
            ctx.db.delete_notice(t["id"], nid)
            st.rerun()


def _quick(ctx):
    """오늘 출결이 '출석'이 아닌 학생의 학부모에게 바로 알림."""
    st = ctx.st
    t = ctx.teacher
    st.markdown("**출결 알림** — ‘출결 확인’ 메뉴에서 결석·지각·조퇴로 기록된 학생의 학부모에게 알림을 보냅니다.")
    day = st.date_input("날짜", date.today(), key="nt_q_day")
    rec = ctx.db.get_attendance(t["id"], day.isoformat())
    rows = [(s, rec[s["id"]]) for s in ctx.students if s["id"] in rec and rec[s["id"]]["status"] != "출석"]
    if not rows:
        st.caption("이 날짜에 결석·지각·조퇴로 기록된 학생이 없습니다.")
        return
    sent = {(n["title"], tuple(n["student_ids"])) for n in ctx.db.list_notices(t["id"])}
    for s, r in rows:
        title = f"{day.isoformat()} {s['name']} 학생 {r['status']} 안내"
        done = (title, (s["id"],)) in sent
        c1, c2 = st.columns([4, 1])
        c1.write(f"**{hakbun(t, s['number'])} {s['name']}** — {r['status']}"
                 + (f" ({r['note']})" if r.get("note") else "") + ("  · ✅ 보냄" if done else ""))
        if c2.button("학부모에게 알림", key=f"nt_q_{s['id']}_{day}", disabled=done, width="stretch"):
            ctx.db.send_notice(t["id"], "출결", title,
                               f"{day.isoformat()} {s['name']} 학생이 {josa('‘' + r['status'] + '’', '으로/로')} 기록되었습니다. "
                               "사유가 다르거나 확인이 필요하시면 담임 교사에게 연락해 주세요.",
                               "학부모", [s["id"]], f"{t['name']} 선생님")
            st.rerun()


def render(ctx):
    st = ctx.st
    if not ctx.students:
        st.info("학생 명단이 비어 있습니다. '학생 명단' 메뉴에서 먼저 등록해 주세요.")
        return
    if "nt_flash" in st.session_state:
        st.success(st.session_state.pop("nt_flash"))
    st.caption("휴대폰 문자 대신, 학생·학부모가 로그인하면 보이는 **알림함**으로 알림을 보냅니다. "
               "학생·학부모 화면에 🔔 새 알림 표시가 뜨고, 학생·학부모가 ‘확인했어요’를 누르면 이곳에서 확인 여부를 볼 수 있어요.")
    tab_new, tab_sent, tab_quick = st.tabs(["✉️ 알림 보내기", "📋 보낸 알림·확인 현황", "⚡ 출결 빠른 알림"])
    with tab_new:
        _compose(ctx)
    with tab_sent:
        _sent(ctx)
    with tab_quick:
        _quick(ctx)
