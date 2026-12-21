"""[커스텀 모듈 예시] 랜덤 발표자 뽑기 — 성별·학번(번호) 범위로 대상 좁히기

이 파일은 '교사가 직접 모듈을 추가하는 방법'을 보여 주는 예시입니다.
custom_modules 폴더에 이런 .py 파일을 넣고 앱을 새로고침하면
메뉴, 대시보드, 설정(ON/OFF)에 자동으로 나타납니다.
"""
import random
from datetime import datetime

from core.school import hakbun

MODULE_INFO = {
    "id": "random_picker",
    "name": "발표자 뽑기",
    "icon": "🎯",
    "description": "성별과 번호 범위를 정해 발표자를 무작위로 뽑고, 뽑은 기록을 남깁니다.",
}


def summary(ctx):
    last = ctx.get("last_pick")
    ctx.st.write(f"최근 발표자: **{last}**" if last else "아직 뽑은 발표자가 없습니다.")


def render(ctx):
    st = ctx.st
    students = ctx.students
    if not students:
        st.info("학생 명단이 비어 있습니다.")
        return
    t = ctx.teacher
    history = ctx.get("history", [])  # [{"time", "filter", "ids", "names"}]

    # ---------- 대상 조건 ----------
    with st.container(border=True):
        st.markdown("**뽑을 대상 정하기**")
        c1, c2 = st.columns([1, 2])
        gender = c1.radio("성별", ["전체", "남", "여"], horizontal=True)
        nums = sorted(s["number"] for s in students)
        if nums[0] < nums[-1]:
            lo, hi = c2.slider("번호 범위", nums[0], nums[-1], (nums[0], nums[-1]))
        else:
            lo = hi = nums[0]
        c2.caption(f"학번 {hakbun(t, lo)} ~ {hakbun(t, hi)}")
        exclude = st.checkbox("이미 뽑힌 학생은 빼고 뽑기 (모든 학생이 한 번씩 뽑힐 때까지 중복 없음)", value=False)

    pool = [s for s in students
            if lo <= s["number"] <= hi and (gender == "전체" or s["gender"] == gender)]
    picked_before = {i for h in history for i in h["ids"]}
    if exclude:
        rest = [s for s in pool if s["id"] not in picked_before]
        if pool and not rest:
            st.info("조건에 맞는 학생이 모두 한 번씩 뽑혔습니다. 기록을 초기화하면 처음부터 다시 뽑을 수 있어요.")
        pool = rest

    st.caption(f"대상 학생: **{len(pool)}명**  " +
               (" · ".join(f"{hakbun(t, s['number'])} {s['name']}" for s in pool[:40])
                + (" …" if len(pool) > 40 else "")))
    if not pool:
        st.warning("조건에 맞는 학생이 없습니다. 성별이나 번호 범위를 바꿔 주세요.")
    else:
        n = st.number_input("몇 명 뽑을까요?", 1, len(pool), 1)
        if st.button("🎲 뽑기", type="primary"):
            picked = random.sample(pool, int(n))
            names = ", ".join(f"{hakbun(t, s['number'])} {s['name']}" for s in picked)
            cond = f"{gender} · {hakbun(t, lo)}~{hakbun(t, hi)}"
            history.append({"time": datetime.now().strftime("%m-%d %H:%M"), "filter": cond,
                            "ids": [s["id"] for s in picked], "names": names})
            ctx.set("history", history[-200:])
            ctx.set("last_pick", names)          # 이 모듈 전용 저장 공간
            st.success(f"🎉 {names}")
            st.balloons()

    # ---------- 기록 ----------
    st.divider()
    c1, c2 = st.columns([4, 1])
    c1.markdown("**뽑기 기록** (최근 순)")
    if history and c2.button("기록 초기화", width="stretch"):
        ctx.set("history", [])
        ctx.set("last_pick", None)
        st.rerun()
    if not history:
        st.caption("아직 기록이 없습니다.")
    else:
        st.dataframe([{"시각": h["time"], "조건": h["filter"], "뽑힌 학생": h["names"]}
                      for h in reversed(history)], hide_index=True, width="stretch")
        count = {}
        for h in history:
            for i in h["ids"]:
                count[i] = count.get(i, 0) + 1
        with st.expander("학생별 발표 횟수"):
            st.dataframe([{"학번": hakbun(t, s["number"]), "이름": s["name"], "횟수": count.get(s["id"], 0)}
                          for s in students], hide_index=True, width="stretch")
