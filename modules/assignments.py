"""모듈 F: 과제 관리 — 과제 등록, 제출 현황표, 미제출자 필터·안내문, 학생별/모둠별 피드백.

모둠 과제는 '자리 배치'에서 만든 모둠형 배치의 모둠 구성을 그대로 가져옵니다.
"""
from datetime import date, datetime, time, timedelta

import pandas as pd

from core.school import hakbun

MODULE_INFO = {
    "id": "assignments",
    "name": "과제 관리",
    "icon": "📝",
    "description": "과제를 등록하고 제출 현황·미제출자·피드백을 한 화면에서 관리합니다. (모둠 과제는 자리 배치의 모둠과 연동됩니다)",
    "order": 35,
}

KINDS = {"individual": "👤 개인 보고서", "group": "👥 모둠별 과제"}
STATUS_STYLE = {
    "✅ 제출 완료": "background-color:#DDF2E3;color:#1E6B34",
    "⏰ 지연 제출": "background-color:#FFF1CC;color:#8A5A00",
    "❌ 미제출": "background-color:#FDE0DE;color:#A12A1F",
    "⏳ 미제출(마감 전)": "background-color:#EEF1F6;color:#4A5468",
}
FMT = "%Y-%m-%d %H:%M"


# ====================== 모둠 연동 ======================
def seating_groups(ctx):
    """자리 배치 모듈에 저장된 모둠형 배치 → {"1": [학생 id...], ...}. 모둠형 배치가 없으면 None."""
    saved = ctx.db.get_setting(ctx.teacher["id"], "mod:seating:last")
    if not saved or saved.get("layout", {}).get("mode") != "group":
        return None
    try:
        from modules.seating import geometry
    except ImportError:
        return None
    geo = geometry(saved["layout"])
    groups = {}
    for y, x, sid in saved["seats"]:
        gid = geo["group"].get((y, x))
        if gid is not None:
            groups.setdefault(str(gid + 1), []).append(sid)
    return dict(sorted(groups.items(), key=lambda kv: int(kv[0])))


def number_groups(students, size):
    """모둠형 자리 배치가 없을 때: 번호 순으로 size 명씩 묶기."""
    groups = {}
    for i, s in enumerate(sorted(students, key=lambda s: s["number"])):
        groups.setdefault(str(i // size + 1), []).append(s["id"])
    return groups


# ====================== 상태 계산 ======================
def status_of(submitted_at, due, now=None):
    now = now or datetime.now()
    due_dt = datetime.strptime(due, FMT)
    if submitted_at:
        return "✅ 제출 완료" if datetime.strptime(submitted_at, FMT) <= due_dt else "⏰ 지연 제출"
    return "❌ 미제출" if now > due_dt else "⏳ 미제출(마감 전)"


def targets(ctx, a):
    """과제의 제출 단위 목록: [(target key, 표시 이름, 구성원 학생 목록)]"""
    by_id = {s["id"]: s for s in ctx.students}
    t = ctx.teacher
    if a["kind"] == "group":
        out = []
        for g, ids in a["groups"].items():
            members = [by_id[i] for i in ids if i in by_id]
            out.append((f"g{g}", f"{g}모둠", members))
        return out
    return [(str(s["id"]), f"{hakbun(t, s['number'])} {s['name']}", [s]) for s in ctx.students]


def status_rows(ctx, a):
    subs = ctx.db.get_submissions(a["id"])
    t = ctx.teacher
    rows = []
    for key, label, members in targets(ctx, a):
        sub = subs.get(key, {})
        at = sub.get("submitted_at", "")
        row = {"target": key}
        if a["kind"] == "group":
            row.update({"모둠": label,
                        "모둠원": ", ".join(f"{hakbun(t, m['number'])} {m['name']}" for m in members)})
        else:
            row.update({"학번": hakbun(t, members[0]["number"]), "이름": members[0]["name"]})
        row.update({"상태": status_of(at, a["due"]), "제출": bool(at),
                    "제출 일시": datetime.strptime(at, FMT) if at else None,
                    "피드백": sub.get("feedback", "")})
        rows.append(row)
    return rows


def _style(df):
    df = df.copy()
    if "제출 일시" in df:
        df["제출 일시"] = [v.strftime("%m/%d %H:%M") if v is not None and not pd.isna(v) else ""
                       for v in df["제출 일시"]]
    return df.style.map(lambda v: STATUS_STYLE.get(v, ""), subset=["상태"])


# ====================== 대시보드 요약 ======================
def summary(ctx):
    st = ctx.st
    items = ctx.db.list_assignments(ctx.teacher["id"])
    if not items:
        st.caption("등록된 과제가 없습니다.")
        return
    now = datetime.now()
    for a in items[:4]:
        rows = status_rows(ctx, a)
        done = sum(r["제출"] for r in rows)
        overdue = now > datetime.strptime(a["due"], FMT)
        missing = len(rows) - done
        tag = f" · 🚨 미제출 {missing}" if overdue and missing else ""
        st.progress(done / len(rows) if rows else 0,
                    text=f"**{a['title']}** ({a['due'][5:]} 마감) {done}/{len(rows)} 제출{tag}")


# ====================== 화면 ======================
def _assignment_form(ctx, a=None):
    st = ctx.st
    t = ctx.teacher
    key = f"asg_form_{a['id'] if a else 'new'}"
    with st.form(key, clear_on_submit=a is None):
        title = st.text_input("과제명", a["title"] if a else "", placeholder="예: 3단원 탐구 보고서")
        c1, c2, c3 = st.columns(3)
        kind = c1.radio("과제 유형", list(KINDS), format_func=KINDS.get,
                        index=list(KINDS).index(a["kind"]) if a else 0)
        due_dt = datetime.strptime(a["due"], FMT) if a else datetime.combine(date.today() + timedelta(days=7),
                                                                             time(23, 59))
        d = c2.date_input("제출 마감일", due_dt.date())
        tm = c3.time_input("마감 시각", due_dt.time(), step=timedelta(minutes=10))
        target = st.text_input("대상 학급", a["target_class"] if a else (t.get("class_name") or ""))
        desc = st.text_area("과제 설명 (선택)", a["description"] if a else "", height=80)
        regroup = False
        if a and a["kind"] == "group":
            regroup = st.checkbox("모둠 구성을 지금의 자리 배치 모둠으로 다시 불러오기")
        size = st.number_input("모둠형 자리 배치가 없을 때: 번호 순으로 몇 명씩 묶을까요?", 2, 8, 4,
                               help="‘자리 배치’ 메뉴에서 모둠형 배치를 만들어 두면 그 모둠 구성을 그대로 사용합니다.")
        notify = False
        if a is None:
            notify = st.checkbox("📢 학생·학부모에게 앱 알림으로 과제 안내 보내기", value=True,
                                 help="학생·학부모 화면의 알림함에 과제명·마감·설명이 전달됩니다.")
        if st.form_submit_button("💾 저장" if a else "➕ 과제 등록", type="primary"):
            if not title.strip():
                st.error("과제명을 입력해 주세요.")
                return None
            groups = a["groups"] if a else {}
            msg = ""
            if kind == "group" and (not groups or regroup or (a and a["kind"] != "group")):
                groups = seating_groups(ctx)
                if groups:
                    msg = f"자리 배치의 모둠 {len(groups)}개를 가져왔습니다."
                else:
                    groups = number_groups(ctx.students, int(size))
                    msg = f"모둠형 자리 배치가 없어서 번호 순으로 {int(size)}명씩 {len(groups)}개 모둠을 만들었습니다."
            aid = ctx.db.save_assignment(t["id"], {
                "title": title.strip(), "kind": kind, "due": datetime.combine(d, tm).strftime(FMT),
                "target_class": target.strip(), "description": desc.strip(), "groups": groups,
            }, a["id"] if a else None)
            if notify:
                due_txt = datetime.combine(d, tm).strftime(FMT)
                ctx.db.send_notice(t["id"], "과제", f"{title.strip()} (마감 {due_txt})",
                                   f"‘{title.strip()}’ {KINDS[kind][2:]} 과제가 나왔습니다. 마감: {due_txt}"
                                   + (f"\n{desc.strip()}" if desc.strip() else ""),
                                   "both", [], f"{t['name']} 선생님")
                msg = f"{msg} 학생·학부모에게 앱 알림을 보냈습니다.".strip()
            st.session_state.asg_sel = aid
            st.session_state.asg_flash = ("저장했습니다. " if a else "과제를 등록했습니다. ") + msg
            st.rerun()
    return None


def notice_text(a, missing_rows, style):
    names = [r.get("이름") or f"{r['모둠']}({r['모둠원']})" for r in missing_rows]
    if style == "알림장 (반 전체 공지)":
        return (f"[과제 제출 안내] {a['title']}\n"
                f"마감: {a['due']} (마감 지남)\n"
                f"아직 제출하지 않은 {'모둠' if a['kind'] == 'group' else '학생'}: {', '.join(names)}\n"
                f"오늘 안으로 꼭 제출해 주세요. 사정이 있으면 선생님께 말해 주세요.")
    lines = []
    for r, n in zip(missing_rows, names):
        who = n if a["kind"] == "group" else f"{r['이름']} 학생"
        lines.append(f"{who}, '{a['title']}' 과제가 {a['due']}에 마감되었는데 아직 제출되지 않았어요. "
                     f"가능한 한 빨리 제출해 주세요.")
    return "\n\n".join(lines)


def render(ctx):
    st = ctx.st
    tid = ctx.teacher["id"]
    if not ctx.students:
        st.info("학생 명단이 비어 있습니다. '학생 명단' 메뉴에서 먼저 등록해 주세요.")
        return
    if "asg_flash" in st.session_state:
        st.success(st.session_state.pop("asg_flash"))

    items = ctx.db.list_assignments(tid)
    with st.expander("➕ 새 과제 등록", expanded=not items):
        _assignment_form(ctx)
    if not items:
        return

    ids = [a["id"] for a in items]
    by_id = {a["id"]: a for a in items}
    sel = st.session_state.get("asg_sel")
    aid = st.selectbox("과제 선택", ids, index=ids.index(sel) if sel in ids else 0,
                       format_func=lambda i: f"{KINDS[by_id[i]['kind']][:2]} {by_id[i]['title']} "
                                             f"(마감 {by_id[i]['due']})")
    st.session_state.asg_sel = aid
    a = by_id[aid]
    rows = status_rows(ctx, a)
    df = pd.DataFrame(rows)
    df["제출 일시"] = pd.to_datetime(df["제출 일시"])  # 빈 칸을 'None' 대신 빈칸으로
    overdue = datetime.now() > datetime.strptime(a["due"], FMT)

    counts = df["상태"].value_counts()
    c = st.columns(4)
    c[0].metric("✅ 제출 완료", int(counts.get("✅ 제출 완료", 0)))
    c[1].metric("⏰ 지연 제출", int(counts.get("⏰ 지연 제출", 0)))
    c[2].metric("❌ 미제출", int(counts.get("❌ 미제출", 0) + counts.get("⏳ 미제출(마감 전)", 0)))
    c[3].metric("마감", "지남" if overdue else a["due"][5:])
    if a["description"]:
        st.caption(a["description"])

    tab_status, tab_input, tab_missing, tab_edit = st.tabs(
        ["📊 제출 현황", "✏️ 제출 체크·피드백", "🚨 미제출자", "⚙️ 과제 수정/삭제"])

    show_cols = (["모둠", "모둠원"] if a["kind"] == "group" else ["학번", "이름"]) + ["상태", "제출 일시", "피드백"]

    # ---------- 제출 현황 ----------
    with tab_status:
        filt = st.segmented_control("보기", ["전체", "✅ 제출 완료", "⏰ 지연 제출", "❌ 미제출"], default="전체",
                                    key=f"asg_filter_{aid}")
        view = df
        if filt == "❌ 미제출":
            view = df[df["상태"].str.contains("미제출")]
        elif filt and filt != "전체":
            view = df[df["상태"] == filt]
        st.dataframe(_style(view[show_cols]), hide_index=True, width="stretch")
        st.download_button("⬇️ 현황 CSV", df[show_cols].to_csv(index=False).encode("utf-8-sig"),
                           file_name=f"과제현황_{a['title']}.csv", mime="text/csv")

    # ---------- 제출 체크·피드백 ----------
    with tab_input:
        st.caption("‘제출’을 체크하면 현재 시각이 제출 일시로 입력됩니다. 실제 제출 시각이 다르면 직접 고쳐 주세요. "
                   "마감 이후 시각이면 ‘지연 제출’로 표시됩니다.")
        b1, b2, _ = st.columns([1, 1, 3])
        if b1.button("모두 제출 처리", width="stretch"):
            now = datetime.now().strftime(FMT)
            ctx.db.save_submissions(aid, [(r["target"], r["제출 일시"].strftime(FMT) if r["제출 일시"] else now,
                                           r["피드백"]) for r in rows])
            st.rerun()
        edited = st.data_editor(
            df[["target"] + show_cols[:-3] + ["제출", "제출 일시", "피드백", "상태"]],
            hide_index=True, width="stretch", key=f"asg_editor_{aid}_{hash(str(rows))}",
            disabled=show_cols[:-3] + ["상태"], column_order=show_cols[:-3] + ["제출", "제출 일시", "피드백", "상태"],
            column_config={
                "제출": st.column_config.CheckboxColumn("제출", width="small"),
                "제출 일시": st.column_config.DatetimeColumn("제출 일시", format="YYYY-MM-DD HH:mm"),
                "피드백": st.column_config.TextColumn("피드백 / 특이사항", width="large"),
            },
        )
        if st.button("💾 저장", type="primary", key=f"asg_save_{aid}"):
            now = datetime.now().strftime(FMT)
            recs = []
            for _, r in edited.iterrows():
                at = ""
                if r["제출"]:
                    v = r["제출 일시"]
                    at = pd.to_datetime(v).strftime(FMT) if v is not None and not pd.isna(v) else now
                recs.append((r["target"], at, "" if pd.isna(r["피드백"]) else str(r["피드백"])))
            ctx.db.save_submissions(aid, recs)
            st.session_state.asg_flash = "제출 현황과 피드백을 저장했습니다."
            st.rerun()

    # ---------- 미제출자 ----------
    with tab_missing:
        missing = [r for r in rows if not r["제출"]]
        if not overdue:
            st.info(f"아직 마감 전입니다(마감 {a['due']}). 지금까지 제출하지 않은 "
                    f"{len(missing)}{'개 모둠' if a['kind'] == 'group' else '명'}을 미리 확인할 수 있어요.")
        if not missing:
            st.success("모두 제출했습니다! 🎉")
        else:
            st.dataframe(_style(pd.DataFrame(missing)[show_cols[:-3] + ["상태"]]), hide_index=True, width="stretch")
            style = st.radio("안내문 형식", ["알림장 (반 전체 공지)", "개별 피드백 (한 명씩)"], horizontal=True,
                             key=f"asg_style_{aid}")
            st.caption("오른쪽 위의 복사 버튼을 누른 뒤 원하는 곳에 붙여 넣으세요.")
            st.code(notice_text(a, missing, style), language=None, wrap_lines=True)
            st.markdown("**📢 앱 알림으로 보내기** — 미제출 학생(모둠원) 본인과 학부모의 알림함으로 보냅니다.")
            aud = st.radio("받는 사람", ["학생 + 학부모", "학생만", "학부모만"], horizontal=True,
                           key=f"asg_aud_{aid}")
            if st.button(f"📨 미제출 {len(missing)}{'모둠' if a['kind'] == 'group' else '명'}에게 앱 알림 보내기",
                         key=f"asg_notify_{aid}"):
                by_key = {k: m for k, _, m in targets(ctx, a)}
                sids = [m["id"] for r in missing for m in by_key.get(r["target"], [])]
                ctx.db.send_notice(tid, "과제", f"{a['title']} 과제를 아직 내지 않았어요",
                                   f"‘{a['title']}’ 과제 마감은 {a['due']}입니다. 아직 제출 기록이 없어요. "
                                   "가능한 한 빨리 제출해 주세요. 사정이 있으면 선생님께 말해 주세요.",
                                   {"학생 + 학부모": "both", "학생만": "학생", "학부모만": "학부모"}[aud], sids,
                                   f"{ctx.teacher['name']} 선생님")
                st.session_state.asg_flash = f"미제출 학생 {len(sids)}명에게 앱 알림을 보냈습니다."
                st.rerun()

    # ---------- 수정/삭제 ----------
    with tab_edit:
        _assignment_form(ctx, a)
        if a["kind"] == "group":
            st.caption("현재 모둠 구성: " + " / ".join(f"{g}모둠 {len(m)}명" for g, m in a["groups"].items()))
        with st.popover("🗑️ 과제 삭제"):
            st.warning("과제와 함께 제출 기록과 피드백이 모두 삭제됩니다.")
            if st.button("네, 삭제합니다", key=f"asg_del_{aid}"):
                ctx.db.delete_assignment(tid, aid)
                st.session_state.pop("asg_sel", None)
                st.rerun()
