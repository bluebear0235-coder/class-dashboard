"""우리반 대시보드 — 코어 시스템 + 학생·학부모 연동

실행:  streamlit run app.py
"""
from datetime import date, timedelta

import streamlit as st
import pandas as pd

from core import db
from core.module_loader import ModuleContext, discover_modules
from core.school import hakbun
from core.sample_data import (CSV_COLUMNS, EYESIGHT, PERSONALITY, make_sample_students,
                              parse_csv, template_csv)

st.set_page_config(page_title="우리반 대시보드", page_icon="🏫", layout="wide")

DEMO_ID, DEMO_PW = "teacher", "1234"
DEMO_FAMILY = [("student", "학생", "1234"), ("parent", "학부모", "1234")]  # 체험용: 1번 학생과 연결


# ====================== 초기화 ======================
@st.cache_resource
def _bootstrap():
    """앱이 처음 실행될 때 한 번: DB를 만들고, 체험용 계정 + 가상 학생 20명을 넣습니다."""
    db.init_db()
    if not db.teacher_exists(DEMO_ID):
        tid = db.create_teacher(DEMO_ID, "김선생", DEMO_PW, "2학년 3반")
        db.replace_students(tid, make_sample_students(20))
    _demo_family()
    return True


def _demo_family():
    """체험용 학생·학부모 계정 (체험 교사 반의 1번 학생과 연결)."""
    t = db.login(DEMO_ID, DEMO_PW)
    if not t:
        return
    students = db.list_students(t["id"])
    if not students:
        return
    first = students[0]
    code = db.family_code_map(t["id"], [first["id"]])[first["id"]]
    for uid, role, pw in DEMO_FAMILY:
        if not db.family_login(uid, pw) and not db.teacher_exists(uid):
            name = first["name"] if role == "학생" else f"{first['name']} 보호자"
            db.create_family_account(uid, name, role, code, pw)


db.init_db()  # 새 표가 생겼을 때를 대비해 매번 확인 (이미 있으면 아무 일도 하지 않음)
_bootstrap()


# ====================== 로그인 ======================
def login_page():
    st.markdown("<h1 style='text-align:center'>🏫 우리반 대시보드</h1>", unsafe_allow_html=True)
    st.markdown("<p style='text-align:center;color:gray'>교사용 학급 관리 플랫폼 · 코어 시스템</p>",
                unsafe_allow_html=True)
    _, mid, _ = st.columns([1, 1.3, 1])
    with mid:
        tab_login, tab_join, tab_family = st.tabs(["로그인", "교사 계정 만들기", "학생·학부모 가입"])
        with tab_login:
            with st.form("login"):
                uid = st.text_input("아이디")
                pw = st.text_input("비밀번호", type="password")
                if st.form_submit_button("로그인", type="primary", width="stretch"):
                    t = db.login(uid.strip(), pw)
                    if t:
                        st.session_state.teacher = t
                        st.rerun()
                    f = db.family_login(uid.strip(), pw)
                    if f:
                        st.session_state.family = f
                        st.rerun()
                    st.error("아이디 또는 비밀번호가 맞지 않습니다.")
            st.info(f"체험용 계정 (비밀번호 모두 **1234**)  \n"
                    f"교사 **{DEMO_ID}** · 학생 **student** · 학부모 **parent**")
        with tab_join:
            with st.form("join"):
                uid = st.text_input("아이디 (영문/숫자)")
                name = st.text_input("선생님 이름")
                cls = st.text_input("담당 학급", placeholder="예: 1학년 2반")
                pw = st.text_input("비밀번호 (4자 이상)", type="password")
                pw2 = st.text_input("비밀번호 확인", type="password")
                if st.form_submit_button("계정 만들기", width="stretch"):
                    if not uid.strip() or not name.strip():
                        st.error("아이디와 이름을 입력해 주세요.")
                    elif len(pw) < 4:
                        st.error("비밀번호는 4자 이상이어야 합니다.")
                    elif pw != pw2:
                        st.error("비밀번호가 서로 다릅니다.")
                    else:
                        taken = _family_id_taken(uid.strip())
                        tid = None if taken else db.create_teacher(uid.strip(), name.strip(), pw, cls.strip())
                        if tid is None:
                            st.error("이미 있는 아이디입니다.")
                        else:
                            db.replace_students(tid, make_sample_students(20))
                            st.success("계정을 만들었습니다. 예시 학생 20명이 함께 등록되어 있어요. ‘로그인’ 탭에서 로그인해 주세요.")
        with tab_family:
            st.caption("담임 선생님께 받은 **연결 코드**(6자리)가 있어야 가입할 수 있습니다. "
                       "학생 본인과 학부모 모두 같은 코드로 각자 가입하세요.")
            with st.form("family_join"):
                role = st.radio("가입하는 사람", ["학생", "학부모"], horizontal=True)
                code = st.text_input("연결 코드", placeholder="예: K7M2QX")
                name = st.text_input("이름", placeholder="학부모는 본인 이름 (예: 홍길순)")
                uid = st.text_input("아이디 (영문/숫자)", key="fj_uid")
                pw = st.text_input("비밀번호 (4자 이상)", type="password", key="fj_pw")
                pw2 = st.text_input("비밀번호 확인", type="password", key="fj_pw2")
                if st.form_submit_button("가입하기", width="stretch"):
                    if not (code.strip() and name.strip() and uid.strip()):
                        st.error("연결 코드, 이름, 아이디를 모두 입력해 주세요.")
                    elif len(pw) < 4:
                        st.error("비밀번호는 4자 이상이어야 합니다.")
                    elif pw != pw2:
                        st.error("비밀번호가 서로 다릅니다.")
                    else:
                        ok, msg = db.create_family_account(uid.strip(), name.strip(), role, code, pw)
                        if ok:
                            st.success(f"{msg} 학생과 연결된 {role} 계정을 만들었습니다. ‘로그인’ 탭에서 로그인해 주세요.")
                        else:
                            st.error(msg)


def _family_id_taken(uid):
    with db.conn() as c:
        return c.execute("SELECT 1 FROM family_accounts WHERE username=?", (uid,)).fetchone() is not None


# ====================== 학생·학부모 화면 ======================
def family_page(acc):
    """학생·학부모 전용 화면: 결석·지각 신청(입력만), 내 아이의 출결 기록 보기. 수정·삭제 기능은 없습니다."""
    teacher_on = db.get_setting(acc["teacher_id"], "enabled_modules", {}).get("family", True)
    student = db.get_student(acc["teacher_id"], acc["student_id"])
    with st.sidebar:
        st.markdown(f"### 👪 {acc['role']} {acc['name']}")
        if st.button("로그아웃", width="stretch"):
            st.session_state.clear()
            st.rerun()
    if not student:
        st.error("연결된 학생 정보를 찾을 수 없습니다. 담임 선생님께 문의해 주세요.")
        return
    if not teacher_on:
        st.warning("담임 선생님이 학생·학부모 연동 기능을 꺼 두었습니다. 출결 관련 연락은 선생님께 직접 해 주세요.")
        return
    with db.conn() as c:
        tr = c.execute("SELECT name, class_name FROM teachers WHERE id=?", (acc["teacher_id"],)).fetchone()
    t = {"class_name": tr["class_name"]} if tr else {}
    enabled = db.get_setting(acc["teacher_id"], "enabled_modules", {})
    notices = db.notices_for_account(acc) if enabled.get("notices", True) else []
    unread = [n for n in notices if not n["read_at"]]
    if unread and not st.session_state.get("fam_toasted"):
        st.toast(f"🔔 새 알림 {len(unread)}건이 있어요", icon="📢")
        st.session_state.fam_toasted = True
    with st.sidebar:
        if unread:
            st.warning(f"🔔 새 알림 **{len(unread)}건**")

    st.title(f"👪 {student['name']} 학생")
    st.caption(f"{tr['class_name'] if tr else ''} · 담임 {tr['name'] if tr else ''} 선생님 · "
               f"학번 {hakbun(t, student['number'])} · {acc['role']} {acc['name']}")
    if unread:
        st.info(f"🔔 읽지 않은 알림이 **{len(unread)}건** 있습니다. ‘알림함’ 탭에서 확인해 주세요.")

    names = ["📮 출결 신청"]
    if enabled.get("notices", True):
        names.insert(0, f"🔔 알림함{f' ({len(unread)})' if unread else ''}")
    show_scores = enabled.get("scores", True)
    if show_scores:
        names.append("💯 수행평가")
    tabs = dict(zip(names, st.tabs(names)))
    for name, tab in tabs.items():
        with tab:
            if name.startswith("🔔"):
                family_notices(acc, notices, unread)
            elif name.startswith("📮"):
                family_attendance(acc)
            else:
                family_scores(acc)


def family_notices(acc, notices, unread):
    """학생·학부모 알림함: 선생님이 보낸 알림 목록, '확인했어요'를 누르면 선생님 화면에 확인 표시."""
    if not notices:
        st.caption("받은 알림이 없습니다.")
        return
    if len(unread) > 1 and st.button(f"✔ 새 알림 {len(unread)}건 모두 확인했어요", type="primary"):
        db.mark_notices_read(acc, [n["id"] for n in unread])
        st.rerun()
    for n in notices:
        new = not n["read_at"]
        with st.container(border=True):
            c1, c2 = st.columns([5, 1])
            c1.markdown(f"{'🔴 ' if new else ''}**[{n['category']}] {n['title']}**")
            c1.caption(f"{n['sender'] or '담임 선생님'} · {n['created']}"
                       + (f" · ✔ {n['read_at']} 확인" if not new else ""))
            if n["body"]:
                c1.markdown(n["body"].replace("\n", "  \n"))
            if new and c2.button("확인했어요", key=f"nt_read_{n['id']}", width="stretch"):
                db.mark_notices_read(acc, [n["id"]])
                st.rerun()


def family_scores(acc):
    """학생·학부모 화면: 선생님이 공개한 수행평가의 자기(자녀) 점수만 보여 줍니다."""
    items = db.student_scores(acc["teacher_id"], acc["student_id"])
    if not items:
        st.caption("공개된 수행평가 점수가 없습니다.")
        return
    from modules.scores import level_of

    def f(v):
        return "-" if v is None else (f"{v:g}" if float(v).is_integer() else f"{v:.1f}")

    for e in items:
        mine = e["mine"] or {}
        with st.container(border=True):
            st.markdown(f"**{e['title']}** · {e['subject'] or ''} · {e['eval_date']}")
            if mine.get("absent"):
                st.warning("결시(미응시)로 기록되어 있습니다. 궁금한 점은 선생님께 문의해 주세요.")
                continue
            total = mine.get("total")
            c = st.columns(3)
            c[0].metric("내 점수", f"{f(total)} / {f(e['max_score'])}")
            c[1].metric("성취도", level_of(total, e["max_score"]) or "-")
            if e["show_avg"]:
                c[2].metric("반 평균", f(e["avg"]) if e["avg"] is not None else "-")
            if total is not None and len(e["criteria"]) > 1:
                st.dataframe(pd.DataFrame([{"항목": cr["name"], "배점": f(cr["max"]),
                                            "점수": f(mine["scores"].get(cr["name"]))} for cr in e["criteria"]]),
                             hide_index=True)
            if mine.get("comment"):
                st.info(f"💬 선생님 코멘트: {mine['comment']}")
            if total is None:
                st.caption("아직 점수가 입력되지 않았습니다.")


def family_attendance(acc):
    """출결 신청(입력만) + 보낸 신청 + 출결 기록."""

    if "fam_flash" in st.session_state:
        ok, msg = st.session_state.pop("fam_flash")
        (st.success if ok else st.error)(msg)

    with st.container(border=True):
        st.subheader("📮 결석·지각·조퇴 신청")
        st.caption("결석·지각은 신청하면 바로 출결에 기록되고, **조퇴는 담임 선생님이 승인해야** 기록됩니다. "
                   "모든 신청은 선생님께 알림으로 전달되며, **보낸 뒤에는 고치거나 취소할 수 없습니다.** "
                   "잘못 보냈다면 선생님께 연락해 주세요.")
        with st.form("fam_report"):
            c1, c2 = st.columns(2)
            kind = c1.radio("신청 종류", ["결석", "지각", "조퇴"], horizontal=True)
            day = c2.date_input("날짜", date.today(), min_value=date.today(),
                                max_value=date.today() + timedelta(days=14),
                                help="오늘부터 2주 뒤까지 신청할 수 있습니다. 지난 날짜는 선생님께 직접 연락해 주세요.")
            reason = st.text_input("사유", placeholder="예: 감기로 병원 진료, 체험학습 등")
            leave = st.time_input("조퇴 희망 시각 (조퇴 신청일 때만)", value=None, step=600)
            sure = st.checkbox("내용을 확인했으며, 보낸 뒤에는 수정할 수 없음을 알고 있습니다.")
            if st.form_submit_button("📨 신청 보내기", type="primary"):
                if not reason.strip():
                    st.error("사유를 적어 주세요.")
                elif kind == "조퇴" and leave is None:
                    st.error("조퇴 희망 시각을 골라 주세요.")
                elif not sure:
                    st.error("확인란에 체크해 주세요.")
                else:
                    st.session_state.fam_flash = db.submit_family_report(
                        acc, day.isoformat(), kind, reason.strip(),
                        leave.strftime("%H:%M") if kind == "조퇴" and leave else "")
                    st.rerun()

    st.subheader("📋 보낸 신청")
    mine = db.list_reports(acc["teacher_id"], student_id=acc["student_id"], limit=30)
    if mine:
        st.dataframe(pd.DataFrame([{
            "날짜": r["date"], "신청": r["status"] + (f" {r['leave_time']}" if r.get("leave_time") else ""),
            "사유": r["reason"], "보낸 사람": r["reporter"],
            "처리 상태": {"pending": "⏳ 승인 대기", "approved": "✅ 승인됨", "rejected": "❌ 거절됨"}.get(
                r.get("approval") or "", "✔ 선생님 확인 완료" if r["seen"] else "기록됨 (선생님 확인 전)"),
            "보낸 시각": r["created"]} for r in mine]),
            hide_index=True, width="stretch")
    else:
        st.caption("보낸 신청이 없습니다.")

    st.subheader("🗓️ 출결 기록 (결석·지각·조퇴한 날)")
    att = db.student_attendance(acc["teacher_id"], acc["student_id"])
    if att:
        st.dataframe(pd.DataFrame([{"날짜": a["date"], "상태": a["status"], "메모": a["note"]} for a in att]),
                     hide_index=True, width="stretch")
    else:
        st.caption("결석·지각·조퇴 기록이 없습니다.")


# ====================== 공통 도우미 ======================
def enabled_map(tid, modules):
    saved = db.get_setting(tid, "enabled_modules", {})
    return {m.id: saved.get(m.id, True) for m in modules}  # 처음에는 모두 켜짐


def _go(page_id):
    st.session_state.nav = page_id


def make_ctx(teacher, students, m):
    return ModuleContext(st=st, teacher=teacher, students=students, module_id=m.id)


# ====================== 페이지 ======================
def dashboard_page(teacher, students, modules, enabled):
    st.title(f"🏠 {teacher.get('class_name') or '우리 반'} 대시보드")
    st.caption(f"{teacher['name']} 선생님, 안녕하세요.")
    unseen = db.count_unseen_reports(teacher["id"]) if enabled.get("family") else 0
    if unseen:
        c1, c2 = st.columns([4, 1])
        pending = db.count_pending_leave(teacher["id"])
        c1.warning(f"🔔 학생·학부모의 새 출결 신청이 **{unseen}건** 있습니다."
                   + (f" (그중 **조퇴 승인 대기 {pending}건**)" if pending else " (모두 출결에 반영되었습니다)"))
        c2.button("확인하러 가기", on_click=_go, args=("family",), width="stretch")

    n = len(students)
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("전체 학생", f"{n}명")
    c2.metric("남 / 여", f"{sum(s['gender'] == '남' for s in students)} / "
                         f"{sum(s['gender'] == '여' for s in students)}")
    c3.metric("시력 '나쁨'", f"{sum(s['eyesight'] == '나쁨' for s in students)}명")
    c4.metric("켜진 기능", f"{sum(enabled.values())} / {len(modules)}")

    active = [m for m in modules if enabled[m.id]]
    if not active:
        st.info("켜진 기능이 없습니다. ⚙️ 설정에서 원하는 기능을 켜 주세요.")
        return
    cols = st.columns(2)
    for i, m in enumerate(active):
        with cols[i % 2].container(border=True):
            st.subheader(f"{m.icon} {m.name}")
            if m.summary:
                try:
                    m.summary(make_ctx(teacher, students, m))
                except Exception as e:  # noqa: BLE001
                    st.error(f"요약을 표시하는 중 오류가 발생했습니다: {e}")
            else:
                st.caption(m.description)
            st.button("열기 →", key=f"open_{m.id}", on_click=_go, args=(m.id,))


def roster_page(teacher, students):
    tid = teacher["id"]
    st.title("👥 학생 명단")
    st.caption("모든 기능이 이 명단을 함께 사용합니다. 표에서 바로 고치거나 CSV 파일로 한 번에 올릴 수 있어요.")

    tab_edit, tab_upload = st.tabs(["✏️ 명단 편집", "📤 CSV 업로드"])
    with tab_edit:
        df = pd.DataFrame(students or [], columns=["number", "name", "gender", "eyesight", "personality", "note"])
        df = df.rename(columns={v: k for k, v in CSV_COLUMNS.items()})
        edited = st.data_editor(
            df, num_rows="dynamic", hide_index=True, width="stretch", key="roster_editor",
            column_config={
                "번호": st.column_config.NumberColumn("번호", min_value=1, step=1, required=True),
                "이름": st.column_config.TextColumn("이름", required=True),
                "성별": st.column_config.SelectboxColumn("성별", options=["남", "여"]),
                "시력": st.column_config.SelectboxColumn("시력", options=EYESIGHT, default="보통"),
                "성향": st.column_config.SelectboxColumn("성향", options=PERSONALITY, default="보통"),
                "비고": st.column_config.TextColumn("비고"),
            },
        )
        c1, c2 = st.columns([1, 1])
        if c1.button("💾 명단 저장", type="primary", width="stretch"):
            rows = []
            for _, r in edited.fillna("").iterrows():
                if str(r["이름"]).strip() == "" or r["번호"] == "":
                    continue
                rows.append({CSV_COLUMNS[k]: (str(r[k]).strip() if k != "번호" else int(r[k]))
                             for k in CSV_COLUMNS})
            nums = [r["number"] for r in rows]
            if len(nums) != len(set(nums)):
                st.error("번호가 중복된 학생이 있습니다.")
            else:
                db.replace_students(tid, rows)
                st.success(f"{len(rows)}명 저장했습니다.")
                st.rerun()
        with c2.popover("🔄 예시 명단(20명)으로 초기화", width="stretch"):
            st.warning("현재 명단이 예시 명단으로 바뀌고, 지금까지의 출결 기록도 사라집니다.")
            if st.button("네, 초기화합니다"):
                db.replace_students(tid, [])
                db.replace_students(tid, make_sample_students(20))
                st.rerun()

    with tab_upload:
        st.markdown("열 이름: **번호, 이름, 성별, 시력(좋음/보통/나쁨), 성향(활발/보통/차분), 비고**  \n"
                    "‘이름’ 열은 반드시 있어야 하며, 나머지 열은 비워 두어도 됩니다.")
        st.download_button("⬇️ 업로드 양식 내려받기", template_csv(), file_name="학생명단_양식.csv",
                           mime="text/csv")
        up = st.file_uploader("CSV 파일 선택 (엑셀에서 '다른 이름으로 저장 → CSV')", type=["csv"])
        if up:
            try:
                rows, warns = parse_csv(up.getvalue())
            except ValueError as e:
                st.error(str(e))
            else:
                for w in warns:
                    st.warning(w)
                prev = pd.DataFrame(rows).rename(columns={v: k for k, v in CSV_COLUMNS.items()})
                st.dataframe(prev, hide_index=True, width="stretch")
                st.caption("번호가 같은 학생은 기존 출결 기록이 유지되고, 파일에 없는 번호의 학생은 명단에서 삭제됩니다.")
                if st.button(f"✅ 이 명단({len(rows)}명)으로 교체", type="primary"):
                    db.replace_students(tid, rows)
                    st.success("명단을 교체했습니다.")
                    st.rerun()


def settings_page(teacher, modules, enabled, errors):
    tid = teacher["id"]
    st.title("⚙️ 설정")

    st.subheader("기능 켜기 / 끄기")
    st.caption("끈 기능은 대시보드와 메뉴에서 숨겨지며, 저장된 데이터는 지워지지 않습니다.")
    new = {}
    for kind, title in (("core", "기본 기능"), ("custom", "내가 추가한 기능 (커스텀 모듈)")):
        group = [m for m in modules if m.kind == kind]
        st.markdown(f"**{title}**")
        if not group:
            st.caption("custom_modules 폴더에 .py 파일을 넣으면 여기에 나타납니다.")
        for m in group:
            c1, c2 = st.columns([1, 4])
            new[m.id] = c1.toggle(f"{m.icon} {m.name}", value=enabled[m.id], key=f"tg_{m.id}")
            c2.caption(m.description)
    if new != enabled:
        db.set_setting(tid, "enabled_modules", {**db.get_setting(tid, "enabled_modules", {}), **new})
        st.rerun()

    if errors:
        st.subheader("⚠️ 불러오지 못한 모듈")
        for fname, msg in errors:
            with st.expander(fname):
                st.code(msg)

    st.divider()
    st.subheader("학급 정보")
    with st.form("profile"):
        cls = st.text_input("담당 학급", value=teacher.get("class_name", ""))
        if st.form_submit_button("저장"):
            with db.conn() as c:
                c.execute("UPDATE teachers SET class_name=? WHERE id=?", (cls.strip(), tid))
            st.session_state.teacher["class_name"] = cls.strip()
            st.success("저장했습니다.")


# ====================== 메인 ======================
def main():
    if st.session_state.get("family"):
        family_page(st.session_state.family)
        return
    teacher = st.session_state.get("teacher")
    if not teacher:
        login_page()
        return

    modules, errors = discover_modules()
    enabled = enabled_map(teacher["id"], modules)
    students = db.list_students(teacher["id"])

    pages = [("home", "🏠 대시보드")]
    unseen = db.count_unseen_reports(teacher["id"]) if enabled.get("family") else 0
    pages += [(m.id, f"{m.icon} {m.name}" + (f"  🔔{unseen}" if m.id == "family" and unseen else ""))
              for m in modules if enabled[m.id]]
    pages += [("roster", "👥 학생 명단"), ("settings", "⚙️ 설정")]
    ids = [p[0] for p in pages]
    if st.session_state.get("nav") not in ids:  # 꺼진 툴의 화면에 있었다면 대시보드로
        st.session_state.nav = "home"

    with st.sidebar:
        st.markdown(f"### 🏫 {teacher.get('class_name') or '우리 반'}")
        st.caption(f"{teacher['name']} 선생님")
        st.radio("메뉴", ids, key="nav", format_func=dict(pages).get, label_visibility="collapsed")
        st.divider()
        if st.button("로그아웃", width="stretch"):
            st.session_state.clear()
            st.rerun()

    page = st.session_state.nav
    if page == "home":
        dashboard_page(teacher, students, modules, enabled)
    elif page == "roster":
        roster_page(teacher, students)
    elif page == "settings":
        settings_page(teacher, modules, enabled, errors)
    else:
        m = next(m for m in modules if m.id == page)
        st.title(f"{m.icon} {m.name}")
        st.caption(m.description)
        try:
            m.render(make_ctx(teacher, students, m))
        except Exception as e:  # noqa: BLE001 - 한 모듈 오류가 앱 전체를 멈추지 않게
            st.error(f"'{m.name}' 기능을 실행하는 중 오류가 발생했습니다: {e}")
            st.exception(e)


main()
