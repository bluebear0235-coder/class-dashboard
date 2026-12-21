"""모듈 D: 특별실 신청/예약 — 체육실·운동장·컴퓨터실 등 교시별 예약 (학교 공용 예약표).

예약표와 특별실 목록은 학교 전체가 함께 씁니다. 다른 선생님 계정으로 로그인해도 같은 예약표가 보이고,
같은 특별실·같은 날짜·같은 교시는 한 번만 예약됩니다. 취소는 예약한 본인만 할 수 있습니다.
"""
from datetime import date, timedelta

import pandas as pd

from core.school import WEEKDAYS

MODULE_INFO = {
    "id": "rooms",
    "name": "특별실 예약",
    "icon": "🏫",
    "description": "체육실·운동장·컴퓨터실 등 특별실을 교시별로 예약합니다. (특별실을 직접 추가할 수 있습니다)",
    "order": 50,
}

DEFAULT_ROOMS = ["체육실", "운동장", "컴퓨터실", "과학실", "음악실", "미술실", "도서관", "시청각실"]


def _rooms(db):
    return db.get_setting(db.SCHOOL_ID, "rooms", DEFAULT_ROOMS)


def _periods(db):
    return db.get_setting(db.SCHOOL_ID, "room_periods", 7)


def _monday(d):
    return d - timedelta(days=d.weekday())


def summary(ctx):
    st = ctx.st
    today = date.today().isoformat()
    mine = ctx.db.list_teacher_bookings(ctx.teacher["id"], today)
    todays = [b for b in mine if b["date"] == today]
    c1, c2 = st.columns(2)
    c1.metric("오늘 내 예약", f"{len(todays)}건")
    c2.metric("앞으로 내 예약", f"{len(mine)}건")
    for b in todays[:4]:
        st.write(f"• {b['period']}교시 **{b['room']}** ({b['class_name']})")


def render(ctx):
    st = ctx.st
    db, t = ctx.db, ctx.teacher
    rooms, periods = _rooms(db), _periods(db)

    tab_book, tab_week, tab_mine, tab_admin = st.tabs(
        ["📝 예약하기", "🗓️ 주간 예약 현황", "📋 내 예약", "🏷️ 특별실 관리"])

    # ---------- 예약하기 ----------
    with tab_book:
        for kind, msg in st.session_state.pop("rm_flash", []):
            getattr(st, kind)(msg)
        if not rooms:
            st.info("‘특별실 관리’ 탭에서 특별실을 먼저 추가해 주세요.")
        else:
            c1, c2 = st.columns(2)
            room = c1.selectbox("특별실", rooms, key="rm_room")
            day = c2.date_input("날짜", date.today(), key="rm_day")
            if day.weekday() >= 5:
                st.caption("⚠️ 주말 날짜를 골랐습니다.")
            taken = {b["period"]: b for b in db.list_bookings(day.isoformat(), day.isoformat(), room)}

            st.markdown(f"**{day:%m월 %d일}({['월','화','수','목','금','토','일'][day.weekday()]}) "
                        f"{room} 예약 상황**")
            cols = st.columns(periods)
            for p in range(1, periods + 1):
                b = taken.get(p)
                with cols[p - 1].container(border=True):
                    st.markdown(f"**{p}교시**")
                    if b:
                        st.caption(f"🔒 {b['class_name']}\n\n{b['teacher_name']}")
                    else:
                        st.caption("✅ 비어 있음")

            free = [p for p in range(1, periods + 1) if p not in taken]
            with st.form("rm_form", clear_on_submit=True):
                sel = st.multiselect("예약할 교시 (여러 개 선택 가능)", free, format_func=lambda p: f"{p}교시",
                                     placeholder="교시를 고르세요")
                c1, c2 = st.columns(2)
                cls = c1.text_input("사용 학급", t.get("class_name", ""))
                purpose = c2.text_input("사용 목적", placeholder="예: 체육 수행평가, 정보 실습")
                if st.form_submit_button("📌 예약 신청", type="primary"):
                    if not sel:
                        st.error("교시를 하나 이상 골라 주세요.")
                    else:
                        ok = [p for p in sel if db.add_booking(room, day.isoformat(), p, t, cls.strip(),
                                                                purpose.strip())]
                        fail = [p for p in sel if p not in ok]
                        msgs = []
                        if ok:
                            msgs.append(("success", f"{room} {day:%m/%d} "
                                                    f"{', '.join(f'{p}교시' for p in ok)} 예약을 마쳤습니다!"))
                        if fail:
                            msgs.append(("error", f"{', '.join(f'{p}교시' for p in fail)}는 "
                                                  f"방금 다른 선생님이 먼저 예약했습니다."))
                        st.session_state.rm_flash = msgs
                        st.rerun()

    # ---------- 주간 예약 현황 ----------
    with tab_week:
        c1, c2 = st.columns([1, 1])
        pick = c1.date_input("주 선택 (그 주에 속한 아무 날짜나 고르세요)", date.today(), key="rm_week")
        view_room = c2.selectbox("특별실", ["전체"] + rooms, key="rm_week_room")
        mon = _monday(pick)
        days = [mon + timedelta(days=i) for i in range(5)]
        st.caption(f"{days[0]:%Y-%m-%d} (월) ~ {days[-1]:%m-%d} (금)")
        bookings = db.list_bookings(days[0].isoformat(), days[-1].isoformat(),
                                    None if view_room == "전체" else view_room)
        cols = [f"{WEEKDAYS[i]} {d:%m/%d}" for i, d in enumerate(days)]
        grid = pd.DataFrame("", index=[f"{p}교시" for p in range(1, periods + 1)], columns=cols)
        for b in bookings:
            d = date.fromisoformat(b["date"])
            if b["period"] > periods:
                continue
            col = cols[(d - mon).days]
            text = f"{b['class_name']}({b['teacher_name']})"
            if view_room == "전체":
                text = f"{b['room']}: {text}"
            cell = grid.at[f"{b['period']}교시", col]
            grid.at[f"{b['period']}교시", col] = f"{cell} / {text}" if cell else text
        st.dataframe(grid, width="stretch")
        if bookings:
            st.download_button("⬇️ 이번 주 예약 CSV", pd.DataFrame([{
                "날짜": b["date"], "교시": b["period"], "특별실": b["room"], "학급": b["class_name"],
                "선생님": b["teacher_name"], "목적": b["purpose"]} for b in bookings]
            ).to_csv(index=False).encode("utf-8-sig"), file_name=f"특별실예약_{mon:%Y%m%d}.csv",
                mime="text/csv")

    # ---------- 내 예약 ----------
    with tab_mine:
        mine = db.list_teacher_bookings(t["id"], date.today().isoformat())
        if not mine:
            st.caption("앞으로 잡힌 내 예약이 없습니다.")
        for b in mine:
            c1, c2 = st.columns([5, 1])
            c1.write(f"**{b['date']}** {b['period']}교시 · **{b['room']}** · {b['class_name']}"
                     + (f" · {b['purpose']}" if b["purpose"] else ""))
            if c2.button("취소", key=f"rm_del_{b['id']}", width="stretch"):
                db.delete_booking(b["id"], t["id"])
                st.rerun()

    # ---------- 특별실 관리 ----------
    with tab_admin:
        st.caption("특별실 목록과 하루 교시 수는 학교 전체(모든 선생님 계정)가 함께 사용합니다.")
        c1, c2 = st.columns([3, 1])
        new = c1.text_input("새 특별실 이름", placeholder="예: 강당, 소회의실, 메이커실", key="rm_new")
        c2.write("")
        if c2.button("➕ 추가", width="stretch"):
            name = new.strip()
            if not name:
                st.warning("이름을 입력해 주세요.")
            elif name in rooms:
                st.info("이미 있는 특별실입니다.")
            else:
                db.set_setting(db.SCHOOL_ID, "rooms", rooms + [name])
                st.rerun()
        for i, r in enumerate(rooms):
            c1, c2, c3, c4 = st.columns([4, 1, 1, 1])
            c1.write(f"• {r}" + ("  _(기본)_" if r in DEFAULT_ROOMS else ""))
            if c2.button("▲", key=f"rm_up_{i}", disabled=i == 0, width="stretch"):
                rooms[i - 1], rooms[i] = rooms[i], rooms[i - 1]
                db.set_setting(db.SCHOOL_ID, "rooms", rooms)
                st.rerun()
            if c3.button("▼", key=f"rm_dn_{i}", disabled=i == len(rooms) - 1, width="stretch"):
                rooms[i + 1], rooms[i] = rooms[i], rooms[i + 1]
                db.set_setting(db.SCHOOL_ID, "rooms", rooms)
                st.rerun()
            if c4.button("삭제", key=f"rm_rm_{i}", width="stretch"):
                db.set_setting(db.SCHOOL_ID, "rooms", [x for x in rooms if x != r])
                st.rerun()
        c1, c2 = st.columns([3, 1])
        if c1.button("기본 목록으로 되돌리기"):
            db.set_setting(db.SCHOOL_ID, "rooms", DEFAULT_ROOMS)
            st.rerun()
        st.divider()
        np_ = st.number_input("하루 교시 수", 4, 10, periods)
        if np_ != periods:
            db.set_setting(db.SCHOOL_ID, "room_periods", int(np_))
            st.rerun()
