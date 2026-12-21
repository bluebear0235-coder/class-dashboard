"""모듈 A: 출결 확인 — 출석/결석/지각/조퇴 기록과 표 형태 조회."""
from datetime import date, timedelta

import pandas as pd

MODULE_INFO = {
    "id": "attendance",
    "name": "출결 확인",
    "icon": "📋",
    "description": "학생별 출석·결석·지각·조퇴를 기록하고 표로 확인합니다.",
    "order": 10,
}

STATUSES = ["출석", "결석", "지각", "조퇴"]


def _today_counts(ctx, day):
    rec = ctx.db.get_attendance(ctx.teacher["id"], day.isoformat())
    counts = {s: 0 for s in STATUSES}
    for s in ctx.students:
        counts[rec.get(s["id"], {}).get("status", "출석")] += 1
    return counts, len(rec) > 0


def summary(ctx):
    st = ctx.st
    counts, recorded = _today_counts(ctx, date.today())
    cols = st.columns(4)
    for col, s in zip(cols, STATUSES):
        col.metric(s, counts[s])
    if not recorded:
        st.caption("오늘 출결이 아직 저장되지 않았습니다. (모두 출석으로 표시됩니다)")


def render(ctx):
    st = ctx.st
    tid = ctx.teacher["id"]
    if not ctx.students:
        st.info("학생 명단이 비어 있습니다. '학생 명단' 메뉴에서 먼저 등록해 주세요.")
        return

    tab_input, tab_view = st.tabs(["✏️ 출결 입력", "📊 기간별 조회"])

    # ---------- 출결 입력 ----------
    with tab_input:
        day = st.date_input("날짜", value=date.today(), key="att_day")
        rec = ctx.db.get_attendance(tid, day.isoformat())
        df = pd.DataFrame([{
            "student_id": s["id"],
            "번호": s["number"],
            "이름": s["name"],
            "상태": rec.get(s["id"], {}).get("status", "출석"),
            "사유/메모": rec.get(s["id"], {}).get("note", ""),
        } for s in ctx.students])

        c1, c2 = st.columns([1, 3])
        if c1.button("모두 출석 처리", width="stretch"):
            ctx.db.save_attendance(tid, day.isoformat(),
                                   [(s["id"], "출석", "") for s in ctx.students])
            st.rerun()
        c2.caption("‘상태’ 칸을 눌러 결석·지각·조퇴를 고른 다음, 아래의 [저장]을 누르세요.")

        edited = st.data_editor(
            df,
            key=f"att_editor_{day.isoformat()}",
            hide_index=True,
            width="stretch",
            disabled=["번호", "이름"],
            column_order=["번호", "이름", "상태", "사유/메모"],
            column_config={
                "상태": st.column_config.SelectboxColumn("상태", options=STATUSES, required=True),
                "사유/메모": st.column_config.TextColumn("사유/메모"),
            },
        )
        if st.button("💾 저장", type="primary"):
            ctx.db.save_attendance(tid, day.isoformat(), [
                (int(r["student_id"]), r["상태"], r["사유/메모"]) for _, r in edited.iterrows()
            ])
            st.success(f"{day.isoformat()} 출결을 저장했습니다.")

        cnt = edited["상태"].value_counts()
        st.write(" · ".join(f"**{s}** {int(cnt.get(s, 0))}명" for s in STATUSES))

    # ---------- 기간별 조회 ----------
    with tab_view:
        c1, c2 = st.columns(2)
        start = c1.date_input("시작일", value=date.today() - timedelta(days=13), key="att_start")
        end = c2.date_input("종료일", value=date.today(), key="att_end")
        if start > end:
            st.warning("시작일이 종료일보다 늦습니다. 날짜를 다시 확인해 주세요.")
            return
        rows = ctx.db.get_attendance_range(tid, start.isoformat(), end.isoformat())
        if not rows:
            st.info("이 기간에 저장된 출결 기록이 없습니다.")
            return

        by_id = {s["id"]: s for s in ctx.students}
        rec_df = pd.DataFrame(rows)
        rec_df = rec_df[rec_df["student_id"].isin(by_id)]

        st.markdown("**학생별 누계**")
        summ = (rec_df.pivot_table(index="student_id", columns="status", values="date",
                                   aggfunc="count", fill_value=0)
                .reindex(columns=STATUSES, fill_value=0))
        summ.insert(0, "이름", [by_id[i]["name"] for i in summ.index])
        summ.insert(0, "번호", [by_id[i]["number"] for i in summ.index])
        summ = summ.sort_values("번호").reset_index(drop=True)
        st.dataframe(
            summ.style.map(lambda v: "color:#d33;font-weight:bold" if not isinstance(v, str) and v > 0 else "",
                           subset=["결석", "지각", "조퇴"]),
            hide_index=True, width="stretch",
        )

        st.markdown("**날짜별 출결표**")
        short = {"출석": "○", "결석": "✕", "지각": "△", "조퇴": "◁"}
        grid = rec_df.assign(기호=rec_df["status"].map(short)).pivot_table(
            index="student_id", columns="date", values="기호", aggfunc="first", fill_value="")
        grid.columns = [d[5:] for d in grid.columns]
        grid.insert(0, "이름", [by_id[i]["name"] for i in grid.index])
        grid.insert(0, "번호", [by_id[i]["number"] for i in grid.index])
        grid = grid.sort_values("번호").reset_index(drop=True)
        st.dataframe(grid, hide_index=True, width="stretch")
        st.caption("○ 출석  ✕ 결석  △ 지각  ◁ 조퇴")

        notes = rec_df[rec_df["note"].fillna("") != ""]
        if not notes.empty:
            with st.expander("사유/메모 모아보기"):
                st.dataframe(pd.DataFrame({
                    "날짜": notes["date"], "이름": notes["student_id"].map(lambda i: by_id[i]["name"]),
                    "상태": notes["status"], "사유/메모": notes["note"],
                }), hide_index=True, width="stretch")

        st.download_button("⬇️ 학생별 누계 CSV 내려받기",
                           summ.to_csv(index=False).encode("utf-8-sig"),
                           file_name=f"출결_{start}_{end}.csv", mime="text/csv")
