"""모듈 C: 진도표 — 단원·차시 계획과 반별 수업 진도(완료일)를 한 표로 관리."""
import hashlib
import json
from datetime import date, datetime

import pandas as pd

MODULE_INFO = {
    "id": "progress",
    "name": "진도표",
    "icon": "📚",
    "description": "단원·차시 계획을 세우고, 수업하는 반마다 진도가 어디까지 나갔는지 기록합니다.",
    "order": 40,
}

EXAMPLE_UNITS = [
    ("1. 단원명을 바꿔 쓰세요", "오리엔테이션", ""),
    ("1. 단원명을 바꿔 쓰세요", "1차시 학습 내용", ""),
    ("1. 단원명을 바꿔 쓰세요", "2차시 학습 내용", ""),
    ("2. 다음 단원", "1차시 학습 내용", ""),
    ("2. 다음 단원", "2차시 학습 내용", ""),
    ("2. 다음 단원", "단원 평가", ""),
]


def _classes(ctx):
    default = [ctx.teacher.get("class_name") or "우리 반"]
    return ctx.get("classes", default)


def _units(ctx):
    units = ctx.get("units")
    if units is None:
        units = [{"unit": u, "topic": t, "plan": p, "memo": "", "done": {}} for u, t, p in EXAMPLE_UNITS]
    return units


def _next_index(units, cls):
    for i, u in enumerate(units):
        if not u["done"].get(cls):
            return i
    return None


def summary(ctx):
    st = ctx.st
    units = _units(ctx)
    if not units:
        st.caption("진도 계획이 비어 있습니다.")
        return
    for cls in _classes(ctx):
        done = sum(bool(u["done"].get(cls)) for u in units)
        nxt = _next_index(units, cls)
        st.progress(done / len(units),
                    text=f"**{cls}** {done}/{len(units)}차시 · 다음: "
                         + (f"{units[nxt]['unit']} - {units[nxt]['topic']}" if nxt is not None else "모두 완료 🎉"))


def render(ctx):
    st = ctx.st
    classes = _classes(ctx)
    units = _units(ctx)

    tab_quick, tab_table, tab_setup = st.tabs(["✅ 오늘 수업 기록", "📋 전체 진도표", "⚙️ 수업 반 설정"])

    # ---------- 수업 반 설정 ----------
    with tab_setup:
        st.caption("가르치는 반을 쉼표(,)로 구분하여 적어 주세요. 예: 2-1, 2-2, 2-3")
        txt = st.text_input("수업하는 반", ", ".join(classes))
        if st.button("반 목록 저장"):
            new = [c.strip() for c in txt.split(",") if c.strip()]
            if not new:
                st.error("반을 하나 이상 적어 주세요.")
            else:
                removed = [c for c in classes if c not in new]
                ctx.set("classes", new)
                if removed:
                    st.warning("목록에서 뺀 반의 진도 기록은 표에 표시되지 않습니다: " + ", ".join(removed))
                st.rerun()
        st.divider()
        with st.popover("🔄 진도표 비우기"):
            st.warning("단원·차시 계획과 모든 반의 진도 기록이 지워집니다.")
            if st.button("네, 비웁니다"):
                ctx.set("units", [])
                st.rerun()

    # ---------- 오늘 수업 기록 ----------
    with tab_quick:
        if not units:
            st.info("‘전체 진도표’ 탭에서 단원·차시를 먼저 입력해 주세요.")
        else:
            cols = st.columns(min(len(classes), 4))
            for i, cls in enumerate(classes):
                with cols[i % len(cols)].container(border=True):
                    done = sum(bool(u["done"].get(cls)) for u in units)
                    st.markdown(f"#### {cls}")
                    st.progress(done / len(units), text=f"{done} / {len(units)} 차시")
                    nxt = _next_index(units, cls)
                    if nxt is None:
                        st.success("모든 차시 완료!")
                        continue
                    st.write(f"다음: **{units[nxt]['unit']}**  \n{units[nxt]['topic']}")
                    d = st.date_input("수업한 날", date.today(), key=f"pg_d_{cls}")
                    if st.button("✔ 이 차시 완료", key=f"pg_ok_{cls}", type="primary", width="stretch"):
                        units[nxt]["done"][cls] = d.isoformat()
                        ctx.set("units", units)
                        st.rerun()
                    last = max((j for j, u in enumerate(units) if u["done"].get(cls)), default=None)
                    if last is not None and st.button("↩ 마지막 기록 취소", key=f"pg_undo_{cls}",
                                                      width="stretch"):
                        units[last]["done"].pop(cls, None)
                        ctx.set("units", units)
                        st.rerun()
            # 반별 진도 차이 안내
            counts = {c: sum(bool(u["done"].get(c)) for u in units) for c in classes}
            if len(classes) > 1 and max(counts.values()) - min(counts.values()) >= 2:
                slow = [c for c, v in counts.items() if v == min(counts.values())]
                st.info(f"반별 진도 차이가 {max(counts.values()) - min(counts.values())}차시입니다. "
                        f"진도가 가장 느린 반: {', '.join(slow)}")

    # ---------- 전체 진도표 ----------
    with tab_table:
        st.caption("표에서 단원·차시를 추가하거나 수정하고, 반별 칸에 수업한 날짜를 넣으면 완료로 표시됩니다. "
                   "맨 아래 빈 줄에 입력하면 차시가 추가돼요.")
        df = pd.DataFrame([{
            "단원": u["unit"], "차시 내용": u["topic"], "계획": u.get("plan", ""),
            **{c: (pd.to_datetime(u["done"][c]).date() if u["done"].get(c) else None) for c in classes},
            "비고": u.get("memo", ""),
        } for u in units], columns=["단원", "차시 내용", "계획", *classes, "비고"])
        for c in classes:
            df[c] = pd.to_datetime(df[c]).dt.date if len(df) else df[c]
        edited = st.data_editor(
            df, num_rows="dynamic", hide_index=False, width="stretch",
            # 저장된 내용이 바뀌면 표를 새로 그리도록 내용 기반 key 사용
            key="pg_editor_" + hashlib.md5(json.dumps([classes, units], ensure_ascii=False)
                                           .encode()).hexdigest()[:10],
            column_config={
                "단원": st.column_config.TextColumn("단원", width="medium"),
                "차시 내용": st.column_config.TextColumn("차시 내용", width="large"),
                "계획": st.column_config.TextColumn("계획", help="예: 3월 2주, 3/12"),
                **{c: st.column_config.DateColumn(c, format="MM/DD", help=f"{c} 수업한 날") for c in classes},
                "비고": st.column_config.TextColumn("비고"),
            },
        )
        if st.button("💾 진도표 저장", type="primary"):
            old_done = {i: u["done"] for i, u in enumerate(units)}
            new_units = []
            for i, r in edited.reset_index(drop=True).iterrows():
                unit, topic = str(r["단원"] or "").strip(), str(r["차시 내용"] or "").strip()
                if not unit and not topic:
                    continue
                done = {k: v for k, v in old_done.get(i, {}).items() if k not in classes}  # 숨겨진 반 기록 유지
                for c in classes:
                    v = r[c]
                    if v is not None and not pd.isna(v):
                        done[c] = pd.to_datetime(v).date().isoformat()
                new_units.append({"unit": unit, "topic": topic,
                                  "plan": "" if pd.isna(r["계획"]) else str(r["계획"]),
                                  "memo": "" if pd.isna(r["비고"]) else str(r["비고"]), "done": done})
            ctx.set("units", new_units)
            st.success(f"{len(new_units)}개 차시를 저장했습니다.")
            st.rerun()

        out = edited.copy()
        st.download_button("⬇️ 진도표 CSV 내려받기", out.to_csv(index=False).encode("utf-8-sig"),
                           file_name=f"진도표_{datetime.now():%Y%m%d}.csv", mime="text/csv")
