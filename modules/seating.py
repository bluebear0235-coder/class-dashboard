"""모듈 B: 자리 배치 자동화 — 짝꿍형 / 모둠형 / 자율 배치 + 시력·성향·짝꿍 분리 조건."""
import html
import math
import random
from datetime import datetime

import pandas as pd

from core.school import josa

MODULE_INFO = {
    "id": "seating",
    "name": "자리 배치",
    "icon": "🪑",
    "description": "짝꿍형·모둠형(3~6명)·자율 배치 중 하나를 골라 시력·성향·분리 조건을 반영한 좌석표를 만듭니다.",
    "order": 20,
}

MODES = {"pair": "👫 짝꿍형 (2인 책상)", "group": "👥 모둠형", "free": "🧩 자율 배치 (칸 직접 켜기)"}
GROUP_SIZES = [3, 4, 5, 6]

PERSONALITY_COLOR = {"활발": "#FFE3D3", "보통": "#E8EEF7", "차분": "#DDF2E3"}
PERSONALITY_BORDER = {"활발": "#F08A4B", "보통": "#8DA4C8", "차분": "#5DB37A"}

DEFAULT_CFG = {"mode": "pair", "rows": 5, "pairs": 3, "front_rows": 2, "use_eyesight": True,
               "use_personality": True, "mix_gender": False,
               "group_size": 4, "g_rows": 2, "g_cols": 3, "g_front": 1,
               "free_rows": 6, "free_cols": 6, "free_cells": None}


# ====================== 교실 모양(좌석 좌표) ======================
def geometry(layout):
    """layout(배치 방식과 크기) → 좌석 정보.

    seats : 앞자리부터 정렬된 (y, x) 좌표 목록 (y = 앞에서 몇 번째 칸, x = 왼쪽에서 몇 번째 칸)
    group : {좌석: 모둠/책상 번호}  (같은 번호 = 같은 책상·모둠, 자율 배치는 None)
    front : {좌석: 앞에서 몇 번째 줄인지}  (시력 조건에 사용)
    members: {모둠 번호: [좌석...]}
    """
    mode = layout["mode"]
    seats, group, front, members = [], {}, {}, {}
    if mode == "pair":
        for r in range(layout["rows"]):
            for c in range(layout["pairs"] * 2):
                seats.append((r, c))
                group[(r, c)] = r * 100 + c // 2
                front[(r, c)] = r
    elif mode == "group":
        k, w = layout["k"], math.ceil(layout["k"] / 2)  # 모둠 책상: 2줄 × w칸
        for gr in range(layout["g_rows"]):
            for gc in range(layout["g_cols"]):
                gid = gr * layout["g_cols"] + gc
                for i in range(k):
                    seat = (gr * 2 + i // w, gc * w + i % w)
                    seats.append(seat)
                    group[seat] = gid
                    front[seat] = gr
                    members.setdefault(gid, []).append(seat)
    else:  # free
        for y, x in sorted(tuple(c) for c in layout["cells"]):
            seats.append((y, x))
            group[(y, x)] = None
            front[(y, x)] = y
    if mode != "group":
        for seat in seats:
            if group[seat] is not None:
                members.setdefault(group[seat], []).append(seat)
    return {"mode": mode, "seats": seats, "group": group, "front": front, "members": members}


def fill_seats(geo, n):
    """학생 n명이 앉을 좌석. 짝꿍형·자율은 앞자리부터, 모둠형은 모둠 인원이 고르게(차이 최대 1명)."""
    if geo["mode"] != "group":
        return geo["seats"][:n]
    gids = sorted(geo["members"])
    k = len(geo["members"][gids[0]])
    used = min(len(gids), math.ceil(n / k))
    base, extra = divmod(n, used)
    out = []
    for i, gid in enumerate(gids[:used]):
        out += geo["members"][gid][: base + (1 if i < extra else 0)]
    return out


def capacity(cfg):
    if cfg["mode"] == "pair":
        return cfg["rows"] * cfg["pairs"] * 2
    if cfg["mode"] == "group":
        return cfg["g_rows"] * cfg["g_cols"] * cfg["group_size"]
    return len(cfg["free_cells"] or [])


def layout_of(cfg):
    if cfg["mode"] == "pair":
        return {"mode": "pair", "rows": cfg["rows"], "pairs": cfg["pairs"]}
    if cfg["mode"] == "group":
        return {"mode": "group", "k": cfg["group_size"], "g_rows": cfg["g_rows"], "g_cols": cfg["g_cols"]}
    return {"mode": "free", "rows": cfg["free_rows"], "cols": cfg["free_cols"],
            "cells": [list(c) for c in cfg["free_cells"]]}


# ====================== 배치 알고리즘 ======================
def _near(a, b):
    """앞·뒤·옆(대각선 포함)으로 붙어 있는 자리."""
    return a != b and abs(a[0] - b[0]) <= 1 and abs(a[1] - b[1]) <= 1


def _penalty(assign, geo, opt, sep_pairs, detail=False):
    """assign: {seat: student}. 점수가 낮을수록 좋은 배치."""
    score, issues = 0, []
    mode, group = geo["mode"], geo["group"]
    pos = {s["id"]: seat for seat, s in assign.items()}
    front = opt["g_front"] if mode == "group" else opt["front_rows"]
    unit = "모둠" if mode == "group" else "짝꿍"

    if opt["use_eyesight"]:
        for seat, s in assign.items():
            f = geo["front"][seat]
            if s["eyesight"] == "나쁨" and f >= front:
                score += 50
                issues.append(f"시력: {s['name']} 학생이 앞쪽 {front}줄 안에 앉지 못했습니다.")
            elif s["eyesight"] == "좋음" and f < front:
                score += 1  # 가능하면 앞자리를 시력 나쁜 학생에게 양보

    # 같은 책상(짝꿍) / 같은 모둠 안의 조합
    teams = {}
    for seat, s in assign.items():
        if group[seat] is not None:
            teams.setdefault(group[seat], []).append(s)
    if mode == "group" and teams:  # 활발한 학생은 모둠마다 고르게 (피할 수 없는 경우는 벌점 없음)
        limit = math.ceil(sum(s["personality"] == "활발" for s in assign.values()) / len(teams))
    for team in teams.values():
        if opt["use_personality"] and mode == "group":
            act = [s["name"] for s in team if s["personality"] == "활발"]
            if len(act) > limit:
                score += 6 * (len(act) - limit)
                issues.append(f"성향: 활발한 학생({', '.join(act)})이 한 모둠에 몰려 있습니다.")
            calm = sum(s["personality"] == "차분" for s in team)
            score -= min(len(act), calm)  # 활발-차분이 섞인 모둠을 선호
        elif opt["use_personality"]:
            for i, a in enumerate(team):
                for b in team[i + 1:]:
                    p = (a["personality"], b["personality"])
                    if p == ("활발", "활발"):
                        score += 6
                        issues.append(f"성향: 활발한 {a['name']}·{josa(b['name'], '이/가')} 같은 {unit}입니다.")
                    elif p == ("차분", "차분"):
                        score += 2
                    elif set(p) == {"활발", "차분"}:
                        score -= 1
        if opt["mix_gender"]:
            m = sum(s["gender"] == "남" for s in team)
            f = sum(s["gender"] == "여" for s in team)
            score += 3 * max(0, abs(m - f) - 1)

    # 활발한 학생끼리 한곳에 몰리지 않도록 (짝꿍형·자율 배치: 앞뒤옆 이웃)
    if opt["use_personality"] and mode != "group":
        weight = 3 if mode == "free" else 1
        active = [seat for seat, s in assign.items() if s["personality"] == "활발"]
        for i, a in enumerate(active):
            for b in active[i + 1:]:
                if _near(a, b) and (group[a] is None or group[a] != group[b]):
                    score += weight

    # 특정 학생 분리 (예외 조건) — 가장 강한 조건
    for x, y in sep_pairs:
        if x not in pos or y not in pos:
            continue
        a, b = pos[x], pos[y]
        bad = group[a] == group[b] if mode == "group" else _near(a, b)
        if bad:
            score += 100
            where = "같은 모둠에" if mode == "group" else "가까이"
            issues.append(f"분리: {assign[a]['name']}·{josa(assign[b]['name'], '이/가')} {where} 앉았습니다.")
    return (score, issues) if detail else score


def arrange(students, layout, opt, sep_pairs, seed=None, restarts=8, iters=2500):
    rnd = random.Random(seed)
    geo = geometry(layout)
    seats = fill_seats(geo, len(students))
    front = opt["g_front"] if geo["mode"] == "group" else opt["front_rows"]
    best, best_score = None, float("inf")
    for _ in range(restarts):
        order = students[:]
        rnd.shuffle(order)
        if opt["use_eyesight"]:  # 시작부터 시력 나쁜 학생을 앞쪽에 두면 빨리 수렴
            order.sort(key=lambda s: {"나쁨": 0, "보통": 1, "좋음": 2}[s["eyesight"]] + rnd.random() * 1.5)
            seats_sorted = sorted(seats, key=lambda p: (geo["front"][p] >= front, rnd.random()))
        else:
            seats_sorted = seats
        assign = dict(zip(seats_sorted, order))
        cur = _penalty(assign, geo, opt, sep_pairs)
        for _ in range(iters):
            a, b = rnd.sample(seats, 2)
            assign[a], assign[b] = assign[b], assign[a]
            new = _penalty(assign, geo, opt, sep_pairs)
            if new <= cur:
                cur = new
            else:
                assign[a], assign[b] = assign[b], assign[a]
            if cur <= -len(students):  # 충분히 좋은 배치
                break
        if cur < best_score:
            best, best_score = dict(assign), cur
    return best


# ====================== 시각화 ======================
def _cell(s, compact):
    w, h, fs = (64, 40, 12) if compact else (92, 62, 15)
    if s is None:
        return (f"<div style='width:{w}px;height:{h}px;border:1px dashed #ccc;border-radius:6px;"
                f"box-sizing:border-box'></div>")
    bg = PERSONALITY_COLOR.get(s["personality"], "#eee")
    bd = PERSONALITY_BORDER.get(s["personality"], "#999")
    glasses = " 👓" if s["eyesight"] == "나쁨" else ""
    sub = "" if compact else (f"<div style='font-size:11px;color:#555'>{s['number']}번 "
                              f"{html.escape(s['gender'] or '')} · {s['personality']}</div>")
    return (f"<div style='width:{w}px;height:{h}px;background:{bg};border:2px solid {bd};"
            f"border-radius:6px;display:flex;flex-direction:column;align-items:center;box-sizing:border-box;"
            f"justify-content:center;color:#222'>"
            f"<div style='font-size:{fs}px;font-weight:600'>{html.escape(s['name'])}{glasses}</div>"
            f"{sub}</div>")


def _blank(compact):
    w, h = (64, 40) if compact else (92, 62)
    return f"<div style='width:{w}px;height:{h}px'></div>"


def chart_html(assign, layout, compact=False):
    fs = 12 if compact else 15
    out = [f"<div style='font-family:sans-serif;display:inline-block;padding:8px'>"
           f"<div style='margin:0 auto 14px;width:40%;text-align:center;background:#444;color:#fff;"
           f"border-radius:6px;padding:{3 if compact else 6}px;font-size:{fs}px'>교탁 (칠판)</div>"]
    mode = layout["mode"]
    if mode == "pair":
        for r in range(layout["rows"]):
            out.append("<div style='display:flex;gap:22px;margin-bottom:10px;justify-content:center'>")
            for p in range(layout["pairs"]):
                out.append("<div style='display:flex;gap:3px'>")
                for c in (p * 2, p * 2 + 1):
                    out.append(_cell(assign.get((r, c)), compact))
                out.append("</div>")
            out.append("</div>")
    elif mode == "group":
        geo = geometry(layout)
        w = math.ceil(layout["k"] / 2)
        for gr in range(layout["g_rows"]):
            out.append(f"<div style='display:flex;gap:{18 if compact else 28}px;margin-bottom:14px;"
                       f"justify-content:center'>")
            for gc in range(layout["g_cols"]):
                gid = gr * layout["g_cols"] + gc
                seats = geo["members"][gid]
                used = any(seat in assign for seat in seats)
                out.append(f"<div style='border:2px solid {'#B9C3D6' if used else '#eee'};border-radius:10px;"
                           f"padding:4px 6px;background:{'#F7F9FC' if used else 'transparent'}'>"
                           f"<div style='font-size:{11 if compact else 13}px;color:#556;text-align:center;"
                           f"margin-bottom:3px'>{gid + 1}모둠</div>"
                           f"<div style='display:grid;grid-template-columns:repeat({w},auto);gap:3px'>")
                for seat in seats:
                    out.append(_cell(assign.get(seat), compact))
                out.append("</div></div>")
            out.append("</div>")
    else:
        cells = {tuple(c) for c in layout["cells"]}
        for y in range(layout["rows"]):
            out.append("<div style='display:flex;gap:4px;margin-bottom:4px;justify-content:center'>")
            for x in range(layout["cols"]):
                out.append(_cell(assign.get((y, x)), compact) if (y, x) in cells else _blank(compact))
            out.append("</div>")
    if not compact:
        out.append("<div style='font-size:12px;color:#666;margin-top:6px;text-align:center'>"
                   + " ".join(f"<span style='background:{PERSONALITY_COLOR[k]};border:1px solid "
                              f"{PERSONALITY_BORDER[k]};padding:1px 6px;border-radius:4px'>{k}</span>"
                              for k in PERSONALITY_COLOR)
                   + " &nbsp; 👓 시력 나쁨</div>")
    out.append("</div>")
    return "".join(out)


# ====================== 저장/불러오기 ======================
def _load_saved(ctx):
    saved = ctx.get("last")
    if not saved:
        return None, None
    if "layout" not in saved:  # 1단계 저장 형식(짝꿍형만 있던 때)
        saved["layout"] = {"mode": "pair", "rows": saved["rows"], "pairs": saved["pairs"]}
    by_id = {s["id"]: s for s in ctx.students}
    assign = {}
    for y, x, sid in saved["seats"]:
        if sid in by_id:
            assign[(y, x)] = by_id[sid]
    return assign, saved


def _save(ctx, assign, layout):
    ctx.set("last", {
        "layout": layout,
        "seats": [[y, x, s["id"]] for (y, x), s in assign.items()],
        "created": datetime.now().strftime("%Y-%m-%d %H:%M"),
    })


# ====================== 화면 ======================
def summary(ctx):
    st = ctx.st
    assign, saved = _load_saved(ctx)
    if not assign:
        st.caption("아직 저장된 자리 배치가 없습니다. ‘자리 배치’ 메뉴에서 만들어 보세요.")
        return
    st.caption(f"현재 배치: {MODES[saved['layout']['mode']]} · {saved['created']} 생성")
    st.html(chart_html(assign, saved["layout"], compact=True))


def _set_all_cells(rows, cols, value):
    import streamlit as st
    for y in range(rows):
        for x in range(cols):
            st.session_state[f"fc_{y}_{x}"] = value


def _set_aisle_cells(rows, cols):
    """2칸 책상 + 통로 모양: 세 번째 칸마다 비웁니다."""
    import streamlit as st
    for y in range(rows):
        for x in range(cols):
            st.session_state[f"fc_{y}_{x}"] = x % 3 != 2


def _free_editor(ctx, cfg):
    st = ctx.st
    c1, c2 = st.columns(2)
    rows = int(c1.number_input("세로 칸 수 (앞→뒤)", 1, 12, cfg["free_rows"]))
    cols = int(c2.number_input("가로 칸 수", 1, 12, cfg["free_cols"]))
    saved = cfg["free_cells"]
    saved = {tuple(c) for c in saved} if saved is not None else {(y, x) for y in range(6) for x in range(6)}
    for y in range(rows):
        for x in range(cols):
            st.session_state.setdefault(f"fc_{y}_{x}", (y, x) in saved)

    b1, b2, b3, _ = st.columns([1, 1, 1.4, 2])
    b1.button("모두 켜기", on_click=_set_all_cells, args=(rows, cols, True), width="stretch")
    b2.button("모두 끄기", on_click=_set_all_cells, args=(rows, cols, False), width="stretch")
    b3.button("2인 책상+통로 모양", on_click=_set_aisle_cells, args=(rows, cols), width="stretch")
    st.caption("체크한 칸에만 학생이 앉습니다. 맨 위 줄이 교탁(칠판)과 가장 가까운 줄입니다.")
    st.markdown("<div style='text-align:center;background:#444;color:#fff;border-radius:6px;"
                "padding:3px;width:40%;margin:0 auto 6px;font-size:13px'>교탁 (칠판)</div>",
                unsafe_allow_html=True)
    cells = []
    for y in range(rows):
        cs = st.columns(cols)
        for x in range(cols):
            if cs[x].checkbox(f"{y + 1}-{x + 1}", key=f"fc_{y}_{x}", label_visibility="collapsed"):
                cells.append([y, x])
    return rows, cols, cells


def render(ctx):
    st = ctx.st
    students = ctx.students
    if not students:
        st.info("학생 명단이 비어 있습니다. '학생 명단' 메뉴에서 먼저 등록해 주세요.")
        return
    by_id = {s["id"]: s for s in students}
    label = {s["id"]: f"{s['number']}번 {s['name']}" for s in students}
    n = len(students)

    # ---------- 배치 방식과 교실 구조 ----------
    with st.expander("⚙️ 배치 방식과 교실 구조", expanded=True):
        cfg = {**DEFAULT_CFG, **ctx.get("config", {})}
        mode = st.radio("배치 방식", list(MODES), format_func=MODES.get, horizontal=True,
                        index=list(MODES).index(cfg["mode"]))
        cfg["mode"] = mode

        if mode == "pair":
            c1, c2, c3 = st.columns(3)
            cfg["rows"] = int(c1.number_input("줄 수 (앞→뒤)", 1, 10, cfg["rows"]))
            cfg["pairs"] = int(c2.number_input("한 줄의 2인 책상 수", 1, 6, cfg["pairs"]))
            cfg["front_rows"] = int(c3.number_input("시력 나쁜 학생 배치 범위 (앞에서 몇 줄)", 1, 10,
                                                    cfg["front_rows"]))
        elif mode == "group":
            k = st.radio("모둠당 인원", GROUP_SIZES, horizontal=True, format_func=lambda v: f"{v}명",
                         index=GROUP_SIZES.index(cfg["group_size"]))
            if k != cfg["group_size"]:  # 인원을 바꾸면 필요한 모둠 수에 맞게 자동 조정
                need = math.ceil(n / k)
                cfg["g_cols"] = min(need, 3 if need <= 9 else 4)
                cfg["g_rows"] = math.ceil(need / cfg["g_cols"])
            cfg["group_size"] = k
            c1, c2, c3 = st.columns(3)
            cfg["g_rows"] = int(c1.number_input("모둠 줄 수 (앞→뒤)", 1, 6, cfg["g_rows"]))
            cfg["g_cols"] = int(c2.number_input("한 줄의 모둠 수", 1, 6, cfg["g_cols"]))
            cfg["g_front"] = int(c3.number_input("시력 나쁜 학생 배치 범위 (앞에서 몇 번째 모둠 줄까지)",
                                                 1, 6, cfg["g_front"]))
            used = math.ceil(n / k)
            if used <= cfg["g_rows"] * cfg["g_cols"]:
                base, extra = divmod(n, used)
                st.caption(f"학생 {n}명 → {used}개 모둠 사용 "
                           + (f"({extra}개 모둠 {base + 1}명, {used - extra}개 모둠 {base}명)"
                              if extra else f"(모둠마다 {base}명)"))
        else:
            cfg["free_rows"], cfg["free_cols"], cfg["free_cells"] = _free_editor(ctx, cfg)
            cfg["front_rows"] = int(st.number_input("시력 나쁜 학생 배치 범위 (앞에서 몇 칸)", 1, 12,
                                                    cfg["front_rows"]))

        c4, c5, c6 = st.columns(3)
        cfg["use_eyesight"] = c4.checkbox("시력 반영", cfg["use_eyesight"], help="시력이 '나쁨'인 학생을 앞쪽에 배치합니다.")
        cfg["use_personality"] = c5.checkbox(
            "성향 반영", cfg["use_personality"],
            help="활발한 학생끼리 짝이나 모둠이 되거나 한곳에 몰리지 않도록, 활발-차분 조합을 우선합니다.")
        if mode == "free":
            cfg["mix_gender"] = False
        else:
            cfg["mix_gender"] = c6.checkbox("남녀 섞기", cfg["mix_gender"],
                                            help="짝꿍형은 남녀 짝을 우선하고, 모둠형은 모둠마다 남녀 비율을 비슷하게 맞춥니다.")
        if cfg != {**DEFAULT_CFG, **ctx.get("config", {})}:
            ctx.set("config", cfg)

        cap = capacity(cfg)
        if cap < n:
            st.error(f"좌석({cap}개)이 학생 수({n}명)보다 적습니다. 교실 크기를 늘리거나 칸을 더 켜 주세요.")
            return
        st.caption(f"좌석 {cap}개 / 학생 {n}명")

    # ---------- 짝꿍 분리 (예외 조건) ----------
    with st.expander("🚫 떨어뜨릴 학생 (짝꿍·모둠 분리)", expanded=False):
        sep = [p for p in ctx.get("separate", []) if p[0] in by_id and p[1] in by_id]
        st.caption("함께 앉으면 안 되는 두 학생을 고르세요. 짝꿍형·자율 배치에서는 앞·뒤·옆·대각선 자리에 붙지 않게, "
                   "모둠형에서는 같은 모둠에 들어가지 않게 배치합니다.")
        c1, c2, c3 = st.columns([2, 2, 1])
        a = c1.selectbox("학생 1", list(by_id), format_func=label.get, key="sep_a")
        b = c2.selectbox("학생 2", list(by_id), format_func=label.get, key="sep_b", index=min(1, len(by_id) - 1))
        c3.write("")
        if c3.button("추가", width="stretch"):
            if a == b:
                st.warning("서로 다른 학생을 골라 주세요.")
            elif [a, b] in sep or [b, a] in sep:
                st.info("이미 추가한 조합입니다.")
            else:
                sep.append([a, b])
                ctx.set("separate", sep)
                st.rerun()
        for i, (x, y) in enumerate(sep):
            cc1, cc2 = st.columns([5, 1])
            cc1.write(f"• {label[x]} ↔ {label[y]}")
            if cc2.button("삭제", key=f"sep_del_{i}"):
                sep.pop(i)
                ctx.set("separate", sep)
                st.rerun()
    sep_t = [tuple(p) for p in sep]

    # ---------- 생성 ----------
    if st.button(f"🎲 {MODES[cfg['mode']].split(' ', 1)[1]}로 자리 배치 생성", type="primary",
                 width="stretch"):
        layout = layout_of(cfg)
        with st.spinner("조건을 맞추는 중..."):
            assign = arrange(students, layout, cfg, sep_t)
        _save(ctx, assign, layout)
        st.toast("새 자리 배치를 만들었습니다.")

    assign, saved = _load_saved(ctx)
    if not assign:
        st.info("위의 조건을 확인한 뒤 [자리 배치 생성]을 눌러 주세요.")
        return
    layout = saved["layout"]
    geo = geometry(layout)

    st.subheader(f"좌석 배치도  ·  {MODES[layout['mode']]}  ·  {saved['created']}")
    if layout["mode"] != cfg["mode"]:
        st.caption("※ 지금 고른 방식과 다른 방식으로 이전에 만든 배치입니다. 새로 만들려면 [자리 배치 생성]을 누르세요.")
    st.html(chart_html(assign, layout))

    _, issues = _penalty(assign, geo, cfg, sep_t, detail=True)
    missing = [s for s in students if s["id"] not in {v["id"] for v in assign.values()}]
    if missing:
        st.warning("배치를 만든 뒤에 새로 추가된 학생이 있습니다: " + ", ".join(s["name"] for s in missing)
                   + ". 자리 배치를 다시 생성해 주세요.")
    if issues:
        st.warning("지키지 못한 조건이 있습니다. 다시 생성하거나 자리를 직접 바꿔 주세요.\n\n- " + "\n- ".join(issues))
    else:
        st.success("모든 조건을 만족하는 배치입니다.")

    # ---------- 직접 바꾸기 ----------
    with st.expander("🔁 두 학생 자리 직접 바꾸기"):
        seat_of = {s["id"]: seat for seat, s in assign.items()}
        ids = list(seat_of)
        c1, c2, c3 = st.columns([2, 2, 1])
        x = c1.selectbox("학생 A", ids, format_func=label.get, key="sw_a")
        y = c2.selectbox("학생 B", ids, format_func=label.get, key="sw_b", index=min(1, len(ids) - 1))
        c3.write("")
        if c3.button("바꾸기", width="stretch") and x != y:
            sx, sy = seat_of[x], seat_of[y]
            assign[sx], assign[sy] = assign[sy], assign[sx]
            _save(ctx, assign, layout)
            st.rerun()

    rows = []
    for (yy, xx), s in sorted(assign.items(), key=lambda kv: (geo["group"][kv[0]] or 0, kv[0])
                              if layout["mode"] == "group" else kv[0]):
        row = {"줄": yy + 1, "칸": xx + 1, "번호": s["number"], "이름": s["name"]}
        if layout["mode"] == "group":
            row = {"모둠": geo["group"][(yy, xx)] + 1, "번호": s["number"], "이름": s["name"]}
        rows.append(row)
    st.download_button("⬇️ 배치표 CSV 내려받기", pd.DataFrame(rows).to_csv(index=False).encode("utf-8-sig"),
                       file_name="자리배치.csv", mime="text/csv")
