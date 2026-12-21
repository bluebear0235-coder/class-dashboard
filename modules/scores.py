"""모듈 H: 수행평가 점수 관리 — 평가 등록(채점 기준·배점·반영 비율), 점수 입력, 통계, 학기 종합, 학생·학부모 공개.

- 평가마다 채점 기준 항목(예: 내용 40 · 구성 30 · 발표 30)을 정하면 만점은 배점의 합이 됩니다.
- '반영 비율'은 학기 성적에 들어가는 비율(%)입니다. 학기 종합표에서 환산 점수 = 점수 ÷ 만점 × 반영 비율.
- 점수를 '공개'하면 학생·학부모 화면에 자기 점수만 보이고, 앱 알림도 함께 보낼 수 있습니다.
"""
from datetime import date

import pandas as pd

from core.school import hakbun

MODULE_INFO = {
    "id": "scores",
    "name": "수행평가 점수",
    "icon": "💯",
    "description": "수행평가 점수를 채점 기준별로 입력하고 평균·분포·학기 환산 점수를 계산합니다. 점수를 공개하면 학생·학부모가 자기 점수를 확인할 수 있습니다.",
    "order": 37,
}

DEFAULT_CRITERIA = [{"name": "내용", "max": 40}, {"name": "구성", "max": 30}, {"name": "발표", "max": 30}]
LEVELS = [(90, "A"), (80, "B"), (70, "C"), (60, "D"), (0, "E")]  # 만점 대비 % 기준 성취도


def level_of(total, max_score):
    if total is None or not max_score:
        return ""
    pct = total / max_score * 100
    return next(lv for cut, lv in LEVELS if pct >= cut)


def _fmt(v):
    if v is None or pd.isna(v):
        return ""
    return f"{v:g}" if float(v).is_integer() else f"{v:.1f}"


def stats(values):
    s = pd.Series([v for v in values if v is not None], dtype=float)
    if s.empty:
        return None
    return {"n": len(s), "avg": s.mean(), "max": s.max(), "min": s.min(),
            "std": s.std(ddof=0), "median": s.median()}


def taken_totals(scores):
    return [v["total"] for v in scores.values() if v["total"] is not None and not v["absent"]]


# ====================== 대시보드 요약 ======================
def summary(ctx):
    st = ctx.st
    evals = ctx.db.list_evaluations(ctx.teacher["id"])
    if not evals:
        st.caption("등록된 수행평가가 없습니다.")
        return
    n = len(ctx.students)
    for e in evals[:4]:
        sc = {k: v for k, v in ctx.db.get_scores(e["id"]).items()}
        done = sum(1 for s in ctx.students if s["id"] in sc and (sc[s["id"]]["total"] is not None
                                                                 or sc[s["id"]]["absent"]))
        stt = stats(taken_totals(sc))
        avg = f" · 평균 {stt['avg']:.1f}/{_fmt(e['max_score'])}" if stt else ""
        pub = " · 🔓공개" if e["published"] else ""
        st.progress(done / n if n else 0, text=f"**{e['title']}** 입력 {done}/{n}{avg}{pub}")


# ====================== 평가 등록/수정 폼 ======================
def _eval_form(ctx, e=None):
    st = ctx.st
    tid = ctx.teacher["id"]
    key = f"ev_form_{e['id'] if e else 'new'}"
    with st.form(key, clear_on_submit=e is None):
        title = st.text_input("평가명", e["title"] if e else "", placeholder="예: 3단원 탐구 보고서")
        c1, c2, c3 = st.columns(3)
        subject = c1.text_input("과목", e["subject"] if e else "", placeholder="예: 통합과학")
        d = c2.date_input("평가일", date.fromisoformat(e["eval_date"]) if e and e["eval_date"] else date.today())
        weight = c3.number_input("학기 반영 비율(%)", 0.0, 100.0, float(e["weight"]) if e else 10.0, step=5.0,
                                 help="학기 성적에서 이 평가가 차지하는 비율입니다. 아직 정하지 않았다면 0으로 두세요.")
        st.markdown("**채점 기준 (항목별 배점)** — 행을 추가하거나 삭제할 수 있어요. 기준 없이 총점만 매기려면 "
                    "항목을 ‘점수’ 하나만 남겨 두세요.")
        crit = pd.DataFrame(e["criteria"] if e else DEFAULT_CRITERIA, columns=["name", "max"])
        crit_ed = st.data_editor(
            crit.rename(columns={"name": "항목", "max": "배점"}), num_rows="dynamic", hide_index=True,
            key=f"{key}_crit",
            column_config={"항목": st.column_config.TextColumn("항목", required=True),
                           "배점": st.column_config.NumberColumn("배점", min_value=1, step=1, required=True)})
        desc = st.text_area("평가 설명·유의사항 (선택)", e["description"] if e else "", height=70)
        if e and ctx.db.get_scores(e["id"]):
            st.caption("⚠️ 이미 입력한 점수가 있어요. 항목 이름을 바꾸면 해당 항목의 점수를 다시 입력해야 합니다.")
        if st.form_submit_button("💾 저장" if e else "➕ 평가 등록", type="primary"):
            rows = [(str(r["항목"]).strip(), r["배점"]) for _, r in crit_ed.iterrows()
                    if str(r["항목"]).strip() not in ("", "None", "nan") and not pd.isna(r["배점"])]
            names = [n for n, _ in rows]
            if not title.strip():
                st.error("평가명을 입력해 주세요.")
            elif not rows:
                st.error("채점 기준 항목을 하나 이상 넣어 주세요.")
            elif len(names) != len(set(names)):
                st.error("채점 기준 항목 이름이 겹칩니다.")
            else:
                criteria = [{"name": n, "max": float(m)} for n, m in rows]
                eid = ctx.db.save_evaluation(tid, {
                    "title": title.strip(), "subject": subject.strip(), "eval_date": d.isoformat(),
                    "weight": weight, "criteria": criteria, "description": desc.strip()}, e["id"] if e else None)
                st.session_state.ev_sel = eid
                st.session_state.ev_flash = "저장했습니다." if e else "평가를 등록했습니다. 이제 점수를 입력하세요."
                st.rerun()


# ====================== 표 만들기 ======================
def score_table(ctx, e):
    t = ctx.teacher
    scores = ctx.db.get_scores(e["id"])
    names = [c["name"] for c in e["criteria"]]
    rows = []
    for s in ctx.students:
        rec = scores.get(s["id"], {})
        row = {"sid": s["id"], "학번": hakbun(t, s["number"]), "이름": s["name"]}
        for n in names:
            row[n] = rec.get("scores", {}).get(n)
        total = rec.get("total")
        row.update({"결시": bool(rec.get("absent")), "총점": total,
                    "성취도": "결시" if rec.get("absent") else level_of(total, e["max_score"]),
                    "코멘트": rec.get("comment", "")})
        rows.append(row)
    df = pd.DataFrame(rows)
    for n in names + ["총점"]:
        df[n] = pd.to_numeric(df[n], errors="coerce")
    valid = df[(~df["결시"]) & df["총점"].notna()]
    df["석차"] = valid["총점"].rank(ascending=False, method="min").reindex(df.index)
    df["석차"] = df["석차"].map(lambda v: "" if pd.isna(v) else f"{int(v)}")
    return df, names


# ====================== 화면 ======================
def render(ctx):
    st = ctx.st
    t = ctx.teacher
    tid = t["id"]
    if not ctx.students:
        st.info("학생 명단이 비어 있습니다. '학생 명단' 메뉴에서 먼저 등록해 주세요.")
        return
    if "ev_flash" in st.session_state:
        st.success(st.session_state.pop("ev_flash"))

    evals = ctx.db.list_evaluations(tid)
    with st.expander("➕ 새 수행평가 등록", expanded=not evals):
        _eval_form(ctx)
    if not evals:
        return

    ids = [e["id"] for e in evals]
    by_id = {e["id"]: e for e in evals}
    sel = st.session_state.get("ev_sel")
    eid = st.selectbox("평가 선택", ids, index=ids.index(sel) if sel in ids else 0,
                       format_func=lambda i: f"{by_id[i]['title']} ({by_id[i]['subject'] or '과목 미정'}, "
                                             f"{by_id[i]['eval_date']}, 만점 {_fmt(by_id[i]['max_score'])})"
                                             + (" 🔓공개" if by_id[i]["published"] else ""))
    st.session_state.ev_sel = eid
    e = by_id[eid]
    df, names = score_table(ctx, e)
    stt = stats(df.loc[~df["결시"], "총점"].dropna().tolist())

    c = st.columns(5)
    c[0].metric("입력", f"{int((df['총점'].notna() | df['결시']).sum())}/{len(df)}명")
    c[1].metric("평균", f"{stt['avg']:.1f}" if stt else "-")
    c[2].metric("최고 / 최저", f"{_fmt(stt['max'])} / {_fmt(stt['min'])}" if stt else "-")
    c[3].metric("만점", _fmt(e["max_score"]))
    c[4].metric("공개", "🔓 공개 중" if e["published"] else "🔒 비공개")
    if e["description"]:
        st.caption(e["description"])

    tab_in, tab_stat, tab_sum, tab_pub, tab_edit = st.tabs(
        ["✏️ 점수 입력", "📊 통계", "📋 학기 종합", "🔓 학생·학부모 공개", "⚙️ 평가 수정/삭제"])

    # ---------- 점수 입력 ----------
    with tab_in:
        st.caption("항목별 점수를 입력하고 ‘점수 저장’을 누르면 총점·성취도·석차가 자동 계산됩니다. "
                   f"성취도는 만점 대비 90% 이상 A, 80% 이상 B, 70% 이상 C, 60% 이상 D, 60% 미만 E입니다. "
                   "결시를 체크한 학생은 평균·석차 계산에서 빠집니다.")
        cfg = {n: st.column_config.NumberColumn(f"{n} ({_fmt(cr['max'])})", min_value=0.0,
                                                max_value=float(cr["max"]), step=0.5)
               for n, cr in zip(names, e["criteria"])}
        cfg.update({"결시": st.column_config.CheckboxColumn("결시", width="small"),
                    "총점": st.column_config.NumberColumn(f"총점 ({_fmt(e['max_score'])})", format="%.1f"),
                    "코멘트": st.column_config.TextColumn("코멘트 (점수 공개 시 학생도 볼 수 있음)", width="large")})
        order = ["학번", "이름"] + names + ["결시", "총점", "성취도", "석차", "코멘트"]
        edited = st.data_editor(df[["sid"] + order], hide_index=True, width="stretch", column_order=order,
                                disabled=["학번", "이름", "총점", "성취도", "석차"], column_config=cfg,
                                key=f"ev_editor_{eid}_{hash(df.to_json())}")
        if st.button("💾 점수 저장", type="primary", key=f"ev_save_{eid}"):
            recs, partial = [], []
            for _, r in edited.iterrows():
                vals = {n: float(r[n]) for n in names if not pd.isna(r[n])}
                absent = bool(r["결시"])
                total = None if absent or not vals else round(sum(vals.values()), 2)
                if vals and len(vals) < len(names) and not absent:
                    partial.append(r["이름"])
                comment = "" if pd.isna(r["코멘트"]) else str(r["코멘트"])
                recs.append((int(r["sid"]), vals, total, absent, comment))
            ctx.db.save_scores(eid, recs)
            msg = "점수를 저장했습니다."
            if partial:
                msg += f" (일부 항목이 비어 있는 학생: {', '.join(partial)} — 빈 항목은 0점으로 계산했습니다)"
            st.session_state.ev_flash = msg
            st.rerun()
        st.download_button("⬇️ 점수표 CSV", df[order].to_csv(index=False).encode("utf-8-sig"),
                           file_name=f"수행평가_{e['title']}.csv", mime="text/csv")

    # ---------- 통계 ----------
    with tab_stat:
        if not stt:
            st.info("입력된 점수가 없습니다.")
        else:
            c = st.columns(4)
            c[0].metric("응시 인원", f"{stt['n']}명")
            c[1].metric("중앙값", _fmt(stt["median"]))
            c[2].metric("표준편차", f"{stt['std']:.2f}")
            c[3].metric("결시", f"{int(df['결시'].sum())}명")

            st.markdown("**점수 분포** (만점 대비 %)")
            taken = df[(~df["결시"]) & df["총점"].notna()]
            pct = taken["총점"] / e["max_score"] * 100
            bins = ["0~59", "60~69", "70~79", "80~89", "90~100"]
            cut = pd.cut(pct, [-0.1, 59.999, 69.999, 79.999, 89.999, 100.1], labels=bins)
            st.bar_chart(cut.value_counts().reindex(bins, fill_value=0).rename("학생 수"),
                         x_label="만점 대비 %", y_label="학생 수", color="#4A7BD0")

            lv = taken["성취도"].value_counts()
            st.markdown("**성취도 분포**  " + " · ".join(f"{L} {int(lv.get(L, 0))}명" for _, L in LEVELS))

            if len(names) > 1:
                st.markdown("**채점 기준별 평균**")
                st.dataframe(pd.DataFrame([{
                    "항목": n, "배점": _fmt(cr["max"]), "평균": f"{taken[n].mean():.1f}" if taken[n].notna().any() else "-",
                    "평균 득점률": f"{taken[n].mean() / cr['max'] * 100:.0f}%" if taken[n].notna().any() else "-",
                } for n, cr in zip(names, e["criteria"])]), hide_index=True)
                weakest = min(((taken[n].mean() / cr["max"], n) for n, cr in zip(names, e["criteria"])
                               if taken[n].notna().any()), default=None)
                if weakest:
                    st.caption(f"💡 득점률이 가장 낮은 항목은 **{weakest[1]}**입니다. 다음 수업에서 보충 지도를 하면 좋겠어요.")

            st.markdown("**보충 지도가 필요한 학생** (성취도 D·E)")
            low = taken[taken["성취도"].isin(["D", "E"])]
            if low.empty:
                st.caption("없습니다. 👍")
            else:
                st.dataframe(low[["학번", "이름", "총점", "성취도", "코멘트"]], hide_index=True)

    # ---------- 학기 종합 ----------
    with tab_sum:
        st.caption("모든 수행평가를 학기 반영 비율로 환산해 더합니다. 환산 점수 = 점수 ÷ 만점 × 반영 비율. "
                   "결시·미입력은 0점으로 처리하지 않고 빈칸으로 두며, ‘미입력’ 열에 개수를 표시합니다.")
        subjects = sorted({x["subject"] or "과목 미정" for x in evals})
        subj = st.selectbox("과목", ["전체"] + subjects, key="ev_sum_subj") if len(subjects) > 1 else "전체"
        chosen = [x for x in sorted(evals, key=lambda x: x["eval_date"])
                  if subj == "전체" or (x["subject"] or "과목 미정") == subj]
        total_w = sum(x["weight"] for x in chosen)
        all_scores = {x["id"]: ctx.db.get_scores(x["id"]) for x in chosen}
        rows = []
        for s in ctx.students:
            row = {"학번": hakbun(t, s["number"]), "이름": s["name"]}
            sum_w, missing = 0.0, 0
            for x in chosen:
                rec = all_scores[x["id"]].get(s["id"])
                col = f"{x['title']} ({_fmt(x['weight'])}%)"
                if rec and rec["total"] is not None and not rec["absent"] and x["max_score"]:
                    conv = rec["total"] / x["max_score"] * x["weight"]
                    row[col] = round(conv, 2)
                    sum_w += conv
                else:
                    row[col] = None
                    missing += 1
            row[f"합계 (/{_fmt(total_w)})"] = round(sum_w, 2)
            row["미입력"] = missing
            rows.append(row)
        sdf = pd.DataFrame(rows)
        st.dataframe(sdf, hide_index=True, width="stretch")
        if total_w != 100 and chosen:
            st.info(f"반영 비율 합계가 {_fmt(total_w)}%입니다. 학기 수행평가 전체가 100%가 되도록 하려면 "
                    "‘평가 수정/삭제’ 탭에서 각 평가의 비율을 조정하세요.")
        st.download_button("⬇️ 학기 종합 CSV", sdf.to_csv(index=False).encode("utf-8-sig"),
                           file_name="수행평가_학기종합.csv", mime="text/csv")

    # ---------- 공개 ----------
    with tab_pub:
        st.caption("공개하면 학생·학부모 화면의 ‘수행평가’ 탭에 **자기(자녀) 점수만** 보입니다. "
                   "항목별 점수, 총점, 성취도, 코멘트가 표시되며, 다른 학생의 점수나 석차는 보이지 않습니다.")
        with st.form(f"ev_pub_{eid}"):
            pub = st.toggle("학생·학부모에게 점수 공개", value=bool(e["published"]))
            show_avg = st.checkbox("반 평균도 함께 보여 주기", value=bool(e["show_avg"]))
            notify = st.checkbox("공개할 때 앱 알림 보내기 (학생·학부모 알림함)", value=True,
                                 disabled=bool(e["published"]),
                                 help="알림은 처음 공개할 때 한 번만 보냅니다.")
            if st.form_submit_button("저장", type="primary"):
                ctx.db.set_evaluation_publish(tid, eid, pub, show_avg)
                msg = "공개 설정을 저장했습니다."
                if pub and not e["published"] and notify:
                    ctx.db.send_notice(tid, "성적", f"[{e['subject'] or '수행평가'}] {e['title']} 점수가 공개되었습니다",
                                       f"‘{e['title']}’ 수행평가 점수를 확인할 수 있습니다. "
                                       "‘💯 수행평가’ 탭에서 항목별 점수와 선생님 코멘트를 확인하세요. "
                                       "점수에 이의가 있으면 교과 선생님께 말씀해 주세요.",
                                       "both", [], f"{t['name']} 선생님", auto=True)
                    msg += " 학생·학부모에게 앱 알림을 보냈습니다."
                st.session_state.ev_flash = msg
                st.rerun()

    # ---------- 수정/삭제 ----------
    with tab_edit:
        _eval_form(ctx, e)
        with st.popover("🗑️ 평가 삭제"):
            st.warning("이 평가와 입력한 점수가 모두 삭제됩니다.")
            if st.button("네, 삭제합니다", key=f"ev_del_{eid}"):
                ctx.db.delete_evaluation(tid, eid)
                st.session_state.pop("ev_sel", None)
                st.rerun()
