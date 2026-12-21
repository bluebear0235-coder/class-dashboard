"""모듈 E: 일인일역 — 역할 목록(추가/삭제 가능)·인원 설정, 무작위 추첨, 기록, 요일별 정리."""
import random
from datetime import datetime

import pandas as pd

from core.school import WEEKDAYS, hakbun

MODULE_INFO = {
    "id": "roles",
    "name": "일인일역",
    "icon": "🧹",
    "description": "일인일역의 역할과 인원을 정해 추첨하고, 결과를 학생별·요일별로 정리해 기록합니다.",
    "order": 30,
}

ALL_DAYS = [True] * 5
DEFAULT_ROLES = [  # (역할, 인원, 담당 요일[월~금], 설명)
    ("칠판 정리", 2, ALL_DAYS, "쉬는 시간마다 칠판 지우기, 분필·마커 정리"),
    ("분리수거", 2, ALL_DAYS, "종례 후 분리수거함 비우기"),
    ("쓰레기통 비우기", 2, ALL_DAYS, "청소 시간에 교실 쓰레기통 비우기"),
    ("창문 열고 닫기", 2, ALL_DAYS, "환기, 하교 전 창문 잠금 확인"),
    ("전등·전기 끄기", 1, ALL_DAYS, "이동수업·하교 때 전등, 냉난방기 끄기"),
    ("교탁 정리", 1, ALL_DAYS, "교탁 위 정리, 분실물 모으기"),
    ("출석부·학급일지", 1, ALL_DAYS, "출석부 챙기기, 학급일지 쓰기"),
    ("학습지 배부", 2, ALL_DAYS, "유인물·학습지 나눠 주고 걷기"),
    ("TV·컴퓨터 관리", 1, ALL_DAYS, "수업 전 TV·컴퓨터 켜기, 하교 때 끄기"),
    ("게시판 관리", 1, ALL_DAYS, "가정통신문·시간표 게시"),
    ("화분 물 주기", 1, [True, False, True, False, True], "월·수·금 화분 물 주기"),
    ("사물함·신발장 정리", 1, ALL_DAYS, "사물함 위, 신발장 정리 확인"),
    ("복도 정리", 2, ALL_DAYS, "교실 앞 복도 정리"),
    ("급식·우유 당번", 2, ALL_DAYS, "우유 가져오기, 급식 질서 도우미"),
]


def _roles(ctx):
    roles = ctx.get("roles")
    if roles is None:
        roles = [{"name": n, "count": c, "days": list(d), "desc": desc} for n, c, d, desc in DEFAULT_ROLES]
    return roles


def _records(ctx):
    return ctx.get("records", [])  # [{"title", "created", "assign": {student_id(str): role_name}}]


def draw(students, roles, fill_all=True, previous=None, seed=None, tries=300):
    """역할 자리(인원만큼)를 만들고 학생에게 무작위로 나눕니다.

    fill_all: 자리가 학생보다 적으면 남는 학생을 인원이 많은 역할부터 한 명씩 더 넣습니다.
    previous: {학생 id: 지난 역할} — 같은 역할이 다시 걸리는 경우가 가장 적은 추첨을 고릅니다.
    """
    rnd = random.Random(seed)
    slots = [r["name"] for r in roles for _ in range(int(r["count"]))]
    if fill_all and len(slots) < len(students) and roles:
        order = sorted(roles, key=lambda r: -int(r["count"]))
        i = 0
        while len(slots) < len(students):
            slots.append(order[i % len(order)]["name"])
            i += 1
    best, best_bad = None, None
    for _ in range(tries if previous else 1):
        sl = slots[:]
        rnd.shuffle(sl)
        st_order = students[:]
        rnd.shuffle(st_order)
        assign = {s["id"]: role for s, role in zip(st_order, sl)}
        bad = sum(1 for sid, role in assign.items() if previous and previous.get(sid) == role)
        if best is None or bad < best_bad:
            best, best_bad = assign, bad
        if bad == 0:
            break
    return best, len(slots)


def _days_text(days):
    return "매일" if all(days) else ("·".join(d for d, on in zip(WEEKDAYS, days) if on) or "없음")


def _record_table(ctx, record, roles):
    t = ctx.teacher
    role_by = {r["name"]: r for r in roles}
    rows = []
    for s in ctx.students:
        role = record["assign"].get(str(s["id"]))
        r = role_by.get(role)
        rows.append({"student_id": s["id"], "학번": hakbun(t, s["number"]), "이름": s["name"],
                     "역할": role or "(없음)",
                     "담당 요일": _days_text(r["days"]) if r else ""})
    order = {r["name"]: i for i, r in enumerate(roles)}
    rows.sort(key=lambda x: (order.get(x["역할"], 999), x["학번"]))
    return rows


def _weekday_table(ctx, record, roles):
    """행: 역할, 열: 월~금, 칸: 그날 담당 학생."""
    t = ctx.teacher
    by_role = {}
    for s in ctx.students:
        role = record["assign"].get(str(s["id"]))
        if role:
            by_role.setdefault(role, []).append(f"{hakbun(t, s['number'])} {s['name']}")
    data = []
    for r in roles:
        names = ", ".join(by_role.get(r["name"], []))
        data.append({"역할": r["name"], **{d: (names if on else "") for d, on in zip(WEEKDAYS, r["days"])}})
    return pd.DataFrame(data)


def summary(ctx):
    st = ctx.st
    recs = _records(ctx)
    if not recs:
        st.caption("아직 일인일역 추첨 기록이 없습니다.")
        return
    rec = recs[-1]
    today = datetime.now().weekday()
    st.caption(f"현재: {rec['title']}")
    if today >= 5:
        st.write("오늘은 주말입니다.")
        return
    df = _weekday_table(ctx, rec, _roles(ctx))
    day = WEEKDAYS[today]
    rows = df[df[day] != ""][["역할", day]].rename(columns={day: f"오늘({day}) 담당"})
    st.dataframe(rows, hide_index=True, width="stretch", height=min(35 * len(rows) + 38, 250))


def render(ctx):
    st = ctx.st
    students = ctx.students
    if not students:
        st.info("학생 명단이 비어 있습니다. '학생 명단' 메뉴에서 먼저 등록해 주세요.")
        return
    roles = _roles(ctx)
    records = _records(ctx)

    tab_draw, tab_view, tab_roles = st.tabs(["🎲 추첨", "📅 기록·요일별 정리", "🛠️ 역할 설정"])

    # ---------- 역할 설정 ----------
    with tab_roles:
        st.caption("맨 아래 빈 줄에 역할을 추가하거나, 왼쪽을 체크한 뒤 휴지통을 눌러 삭제할 수 있습니다. 역할마다 인원과 담당 요일을 정하세요.")
        df = pd.DataFrame([{"역할": r["name"], "인원": int(r["count"]),
                            **{d: bool(on) for d, on in zip(WEEKDAYS, r["days"])},
                            "설명": r.get("desc", "")} for r in roles],
                          columns=["역할", "인원", *WEEKDAYS, "설명"])
        edited = st.data_editor(
            df, num_rows="dynamic", hide_index=True, width="stretch", key="roles_editor",
            column_config={
                "역할": st.column_config.TextColumn("역할", required=True),
                "인원": st.column_config.NumberColumn("인원", min_value=1, max_value=20, step=1, default=1),
                **{d: st.column_config.CheckboxColumn(d, default=True, width="small") for d in WEEKDAYS},
                "설명": st.column_config.TextColumn("설명", width="large"),
            },
        )
        total = int(pd.to_numeric(edited["인원"], errors="coerce").fillna(1).sum()) if len(edited) else 0
        st.caption(f"역할 {len(edited)}개 · 총 인원 {total}명 / 학생 {len(students)}명")
        c1, c2 = st.columns(2)
        if c1.button("💾 역할 저장", type="primary", width="stretch"):
            new, seen = [], set()
            for _, r in edited.iterrows():
                name = str(r["역할"] or "").strip()
                if not name or name == "nan" or name in seen:
                    continue
                seen.add(name)
                cnt = r["인원"]
                new.append({"name": name, "count": int(cnt) if not pd.isna(cnt) else 1,
                            "days": [bool(r[d]) if not pd.isna(r[d]) else True for d in WEEKDAYS],
                            "desc": "" if pd.isna(r["설명"]) else str(r["설명"])})
            ctx.set("roles", new)
            st.session_state.pop("roles_editor", None)
            st.success(f"역할 {len(new)}개를 저장했습니다.")
            st.rerun()
        with c2.popover("🔄 기본 역할로 되돌리기", width="stretch"):
            st.write("기본 역할 14개로 되돌립니다. (추첨 기록은 그대로 남습니다)")
            if st.button("네, 되돌립니다"):
                ctx.set("roles", None)
                st.session_state.pop("roles_editor", None)
                st.rerun()

    # ---------- 추첨 ----------
    with tab_draw:
        slots = sum(int(r["count"]) for r in roles)
        c1, c2, c3 = st.columns(3)
        c1.metric("역할", f"{len(roles)}개")
        c2.metric("역할 자리", f"{slots}명")
        c3.metric("학생", f"{len(students)}명")
        if not roles:
            st.warning("‘역할 설정’ 탭에서 역할을 먼저 추가해 주세요.")
        else:
            if slots < len(students):
                st.caption(f"역할 자리가 학생 수보다 {len(students) - slots}개 부족합니다.")
            elif slots > len(students):
                st.caption(f"역할 자리가 학생 수보다 {slots - len(students)}개 많습니다. 일부 역할은 정원을 다 채우지 못합니다.")
            title = st.text_input("기록 이름", f"{datetime.now():%Y년 %m월} 일인일역")
            fill_all = st.checkbox("모든 학생에게 역할 주기 (자리가 부족하면 인원이 많은 역할부터 1명씩 추가)",
                                   value=True, disabled=slots >= len(students))
            avoid = st.checkbox("지난번과 같은 역할 피하기", value=bool(records), disabled=not records)
            if st.button("🎲 일인일역 추첨", type="primary", width="stretch"):
                prev = None
                if avoid and records:
                    prev = {int(k): v for k, v in records[-1]["assign"].items()}
                assign, _ = draw(students, roles, fill_all=fill_all, previous=prev)
                records.append({"title": title.strip() or "일인일역",
                                "created": datetime.now().strftime("%Y-%m-%d %H:%M"),
                                "assign": {str(k): v for k, v in assign.items()}})
                ctx.set("records", records[-30:])
                st.session_state.roles_rec = len(records[-30:]) - 1
                st.success("추첨을 마쳤습니다! ‘기록·요일별 정리’ 탭에서 결과를 확인하세요.")
                st.balloons()
            if records:
                rec = records[-1]
                st.markdown(f"**가장 최근 결과 · {rec['title']}** ({rec['created']})")
                st.dataframe(pd.DataFrame(_record_table(ctx, rec, roles)).drop(columns=["student_id"]),
                             hide_index=True, width="stretch")

    # ---------- 기록·요일별 정리 ----------
    with tab_view:
        if not records:
            st.info("아직 추첨 기록이 없습니다. ‘추첨’ 탭에서 먼저 뽑아 주세요.")
            return
        idx_default = min(st.session_state.get("roles_rec", len(records) - 1), len(records) - 1)
        idx = st.selectbox("기록 선택", list(range(len(records)))[::-1], index=len(records) - 1 - idx_default,
                           format_func=lambda i: f"{records[i]['title']} ({records[i]['created']})")
        rec = records[idx]

        st.markdown("#### 📅 요일별 담당")
        wdf = _weekday_table(ctx, rec, roles)
        st.dataframe(wdf, hide_index=True, width="stretch")
        day_tabs = st.tabs(WEEKDAYS)
        for d, tab in zip(WEEKDAYS, day_tabs):
            with tab:
                rows = wdf[wdf[d] != ""][["역할", d]]
                if rows.empty:
                    st.caption("이 요일에 맡은 역할이 없습니다.")
                for _, r in rows.iterrows():
                    st.write(f"• **{r['역할']}** — {r[d]}")

        st.markdown("#### 👤 학생별 역할 (직접 고치기)")
        table = pd.DataFrame(_record_table(ctx, rec, roles))
        options = ["(없음)"] + [r["name"] for r in roles]
        edited = st.data_editor(
            table, hide_index=True, width="stretch", key=f"roles_rec_editor_{idx}_{rec['created']}",
            disabled=["학번", "이름", "담당 요일"], column_order=["학번", "이름", "역할", "담당 요일"],
            column_config={"역할": st.column_config.SelectboxColumn("역할", options=options, required=True)},
        )
        c1, c2, c3 = st.columns(3)
        if c1.button("💾 고친 내용 저장", width="stretch"):
            rec["assign"] = {str(int(r["student_id"])): r["역할"] for _, r in edited.iterrows()
                             if r["역할"] != "(없음)"}
            records[idx] = rec
            ctx.set("records", records)
            st.success("저장했습니다.")
            st.rerun()
        out = table.drop(columns=["student_id"])
        c2.download_button("⬇️ 학생별 CSV", out.to_csv(index=False).encode("utf-8-sig"),
                           file_name=f"일인일역_{rec['title']}.csv", mime="text/csv", width="stretch")
        c3.download_button("⬇️ 요일별 CSV", wdf.to_csv(index=False).encode("utf-8-sig"),
                           file_name=f"일인일역_요일별_{rec['title']}.csv", mime="text/csv",
                           width="stretch")
        with st.popover("🗑️ 이 기록 삭제"):
            if st.button("네, 삭제합니다", key="roles_del"):
                records.pop(idx)
                ctx.set("records", records)
                st.session_state.pop("roles_rec", None)
                st.rerun()
