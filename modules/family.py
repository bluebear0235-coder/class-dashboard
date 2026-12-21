"""모듈 G: 학생·학부모 연동 (교사 화면) — 결석·지각 신청 알림, 연결 코드, 가입 계정 관리.

학생·학부모는 교사가 나눠 준 '연결 코드'로 가입하고, 결석·지각을 신청하면 출결에 바로 기록됩니다.
학생·학부모는 입력만 할 수 있고, 고치거나 지우는 것은 교사만 할 수 있습니다 (출결 확인 메뉴에서 수정).
이 모듈을 설정에서 끄면 학생·학부모 로그인과 신청이 막힙니다.
"""
import pandas as pd

from core.school import hakbun

MODULE_INFO = {
    "id": "family",
    "name": "학생·학부모 연동",
    "icon": "👪",
    "description": "학생·학부모가 결석·지각을 신청하면 출결에 바로 기록되고, 조퇴는 교사가 승인해야 기록됩니다. (수정은 교사만 가능)",
    "order": 15,
}

RESULT_TEXT = {"recorded": "출결에 반영됨", "kept": "교사 기록 유지 (확인 필요)", "pending": "⏳ 조퇴 승인 대기",
               "rejected": "❌ 조퇴 거절"}


def summary(ctx):
    st = ctx.st
    unseen = ctx.db.list_reports(ctx.teacher["id"], unseen_only=True)
    if not unseen:
        st.caption("새 결석·지각 신청이 없습니다.")
        return
    pending = sum(r["approval"] == "pending" for r in unseen)
    st.warning(f"🔔 새 신청 {len(unseen)}건" + (f" · 조퇴 승인 대기 {pending}건" if pending else ""))
    for r in unseen[:5]:
        tag = " ⏳승인 대기" if r["approval"] == "pending" else ""
        st.write(f"• {r['date']} **{r['student_name']}** {r['status']}{tag} — {r['reporter']}"
                 + (f" ({r['reason']})" if r["reason"] else ""))


def render(ctx):
    st = ctx.st
    db, t = ctx.db, ctx.teacher
    tid = t["id"]
    unseen = db.count_unseen_reports(tid)
    tab_alert, tab_code, tab_acc = st.tabs(
        [f"🔔 신청 알림{f' ({unseen})' if unseen else ''}", "🔑 연결 코드", "👤 가입 계정"])

    # ---------- 신청 알림 ----------
    with tab_alert:
        pend = [r for r in db.list_reports(tid, unseen_only=True) if r["approval"] == "pending"]
        if pend:
            st.markdown(f"#### ⏳ 조퇴 승인 대기 ({len(pend)}건)")
            for r in pend:
                with st.container(border=True):
                    c1, c2, c3 = st.columns([5, 1, 1])
                    c1.write(f"**{r['date']} {r['leave_time']} 조퇴** · {hakbun(t, r['number'])} "
                             f"**{r['student_name']}** — {r['reason']}  \n"
                             f"신청: {r['reporter']} ({r['created']})")
                    if c2.button("✅ 승인", key=f"lv_ok_{r['id']}", type="primary", width="stretch"):
                        db.decide_leave(tid, r["id"], True)
                        st.rerun()
                    if c3.button("❌ 거절", key=f"lv_no_{r['id']}", width="stretch"):
                        db.decide_leave(tid, r["id"], False)
                        st.rerun()
            st.caption("승인하면 그날 출결에 ‘조퇴’로 기록되고, 거절하면 기록하지 않습니다. "
                       "신청한 학생·학부모 화면에 결과가 표시됩니다.")
            st.divider()
        st.caption("학생·학부모가 보낸 출결 신청입니다. 결석·지각은 출결에 바로 기록되며, "
                   "고치거나 지우려면 ‘출결 확인’ 메뉴에서 수정해 주세요.")
        only_new = st.toggle("새 신청만 보기", value=bool(unseen))
        reports = db.list_reports(tid, unseen_only=only_new)
        if not reports:
            st.info("표시할 신청이 없습니다.")
        else:
            df = pd.DataFrame([{
                "id": r["id"], "확인": bool(r["seen"]), "날짜": r["date"],
                "학번": hakbun(t, r["number"]), "학생": r["student_name"],
                "신청": r["status"] + (f" {r['leave_time']}" if r["leave_time"] else ""),
                "사유": r["reason"], "신청자": r["reporter"], "처리": RESULT_TEXT.get(r["result"], ""),
                "신청 시각": r["created"],
            } for r in reports])
            st.dataframe(df.drop(columns=["id"]), hide_index=True, width="stretch")
            new_ids = [r["id"] for r in reports if not r["seen"] and r["approval"] != "pending"]
            if new_ids and st.button(f"✔ {len(new_ids)}건 모두 확인 완료로 표시", type="primary"):
                db.mark_reports_seen(tid, new_ids)
                st.rerun()
            kept = [r for r in reports if r["result"] == "kept"]
            if kept:
                st.info("‘교사 기록 유지’는 그날 이미 선생님이 결석·지각 등으로 기록해 둔 경우입니다. "
                        "필요하면 출결 확인 메뉴에서 직접 고쳐 주세요.")

    # ---------- 연결 코드 ----------
    with tab_code:
        st.caption("학생·학부모는 가입할 때 이 코드를 입력해야 해당 학생과 연결됩니다. 코드는 학생마다 다르며, "
                   "학생 본인과 학부모가 같은 코드를 사용합니다. 코드가 다른 사람에게 알려졌다면 ‘재발급’을 누르세요.")
        if not ctx.students:
            st.info("학생 명단이 비어 있습니다.")
        else:
            codes = db.family_code_map(tid, [s["id"] for s in ctx.students])
            accounts = db.list_family_accounts(tid)
            n_acc = {}
            for a in accounts:
                n_acc.setdefault(a["student_id"], []).append(a["role"])
            table = pd.DataFrame([{
                "학번": hakbun(t, s["number"]), "이름": s["name"], "연결 코드": codes[s["id"]],
                "가입": ", ".join(n_acc.get(s["id"], [])) or "-",
            } for s in ctx.students])
            st.dataframe(table, hide_index=True, width="stretch")
            st.download_button("⬇️ 연결 코드 CSV (가정통신문용)", table.to_csv(index=False).encode("utf-8-sig"),
                               file_name="학생학부모_연결코드.csv", mime="text/csv")
            label = {s["id"]: f"{hakbun(t, s['number'])} {s['name']}" for s in ctx.students}
            c1, c2 = st.columns([3, 1])
            sid = c1.selectbox("코드를 새로 발급할 학생", list(label), format_func=label.get)
            c2.write("")
            if c2.button("재발급", width="stretch"):
                new = db.reissue_family_code(tid, sid)
                st.success(f"{label[sid]} 새 코드: {new} (이미 가입한 계정은 그대로 사용할 수 있습니다)")

    # ---------- 가입 계정 ----------
    with tab_acc:
        accounts = db.list_family_accounts(tid)
        if not accounts:
            st.info("아직 가입한 학생·학부모 계정이 없습니다.")
        for a in accounts:
            c1, c2 = st.columns([5, 1])
            c1.write(f"**{hakbun(t, a['number'])} {a['student_name']}** · {a['role']} {a['name']} "
                     f"(아이디 {a['username']}, {a['created']} 가입)")
            if c2.button("계정 삭제", key=f"fam_del_{a['id']}", width="stretch"):
                db.delete_family_account(tid, a["id"])
                st.rerun()
