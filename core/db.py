"""SQLite 데이터베이스: 교사 계정, 공통 학생 명단, 출결, 설정.

모든 모듈(기본 기능 + 교사 커스텀 모듈)은 이 파일의 함수로 같은 학생 명단을 공유합니다.
"""
import hashlib
import json
import os
import secrets
import sqlite3

from core.school import josa

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(BASE_DIR, "data", "class.db")

STUDENT_FIELDS = ["number", "name", "gender", "eyesight", "personality", "note"]


BOOKINGS_SQL = """
            CREATE TABLE IF NOT EXISTS room_bookings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                room TEXT NOT NULL,
                date TEXT NOT NULL,
                period INTEGER NOT NULL,
                teacher_id INTEGER NOT NULL,
                teacher_name TEXT DEFAULT '',
                class_name TEXT DEFAULT '',
                purpose TEXT DEFAULT '',
                created TEXT DEFAULT '',
                UNIQUE (room, date, period)
            );
"""

ASSIGNMENT_SQL = """
            CREATE TABLE IF NOT EXISTS assignments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                teacher_id INTEGER NOT NULL,
                title TEXT NOT NULL,
                kind TEXT NOT NULL,              -- 'individual'(개인) / 'group'(모둠)
                due TEXT NOT NULL,               -- 'YYYY-MM-DD HH:MM'
                target_class TEXT DEFAULT '',
                description TEXT DEFAULT '',
                groups TEXT DEFAULT '{}',        -- 모둠 과제: {"1": [학생 id, ...], ...} (등록 시점 모둠 구성)
                created TEXT DEFAULT ''
            );
            CREATE TABLE IF NOT EXISTS submissions (
                assignment_id INTEGER NOT NULL,
                target TEXT NOT NULL,            -- 개인: 학생 id, 모둠: 'g1', 'g2' ...
                submitted_at TEXT DEFAULT '',    -- 비어 있으면 미제출
                feedback TEXT DEFAULT '',
                updated TEXT DEFAULT '',
                PRIMARY KEY (assignment_id, target)
            );
"""

FAMILY_SQL = """
            CREATE TABLE IF NOT EXISTS family_accounts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                name TEXT NOT NULL,
                role TEXT NOT NULL,              -- '학생' / '학부모'
                teacher_id INTEGER NOT NULL,
                student_id INTEGER NOT NULL,
                salt TEXT NOT NULL,
                pw_hash TEXT NOT NULL,
                created TEXT DEFAULT ''
            );
            CREATE TABLE IF NOT EXISTS family_codes (
                code TEXT PRIMARY KEY,
                teacher_id INTEGER NOT NULL,
                student_id INTEGER UNIQUE NOT NULL
            );
            CREATE TABLE IF NOT EXISTS attendance_reports (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                teacher_id INTEGER NOT NULL,
                student_id INTEGER NOT NULL,
                date TEXT NOT NULL,
                status TEXT NOT NULL,            -- '결석' / '지각' / '조퇴'
                reason TEXT DEFAULT '',
                leave_time TEXT DEFAULT '',      -- 조퇴 희망 시각 (예: '13:30')
                approval TEXT DEFAULT '',        -- 조퇴만: 'pending'(대기) / 'approved'(승인) / 'rejected'(거절)
                decided TEXT DEFAULT '',         -- 조퇴 승인·거절한 시각
                account_id INTEGER NOT NULL,
                reporter TEXT DEFAULT '',        -- 예: '학부모 김OO'
                result TEXT DEFAULT '',          -- 'recorded'(출결에 반영) / 'kept'(교사 기록 유지) / 'pending'(조퇴 승인 대기)
                created TEXT DEFAULT '',
                seen INTEGER DEFAULT 0,          -- 교사가 확인했는지
                UNIQUE (student_id, date)
            );
"""

SCORES_SQL = """
            CREATE TABLE IF NOT EXISTS evaluations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                teacher_id INTEGER NOT NULL,
                title TEXT NOT NULL,             -- 예: '3단원 탐구 보고서'
                subject TEXT DEFAULT '',
                eval_date TEXT DEFAULT '',       -- 'YYYY-MM-DD'
                weight REAL DEFAULT 0,           -- 학기 성적 반영 비율(%)
                criteria TEXT DEFAULT '[]',      -- 채점 기준: [{"name": "내용", "max": 40}, ...]
                description TEXT DEFAULT '',
                published INTEGER DEFAULT 0,     -- 1이면 학생·학부모 화면에 점수 공개
                show_avg INTEGER DEFAULT 1,      -- 공개할 때 반 평균도 함께 보여 줄지
                created TEXT DEFAULT ''
            );
            CREATE TABLE IF NOT EXISTS eval_scores (
                eval_id INTEGER NOT NULL,
                student_id INTEGER NOT NULL,
                scores TEXT DEFAULT '{}',        -- 채점 기준별 점수: {"내용": 35, ...}
                total REAL,                      -- 합계 (입력 전이면 NULL)
                absent INTEGER DEFAULT 0,        -- 결시(미응시)
                comment TEXT DEFAULT '',
                updated TEXT DEFAULT '',
                PRIMARY KEY (eval_id, student_id)
            );
"""

NOTICE_SQL = """
            CREATE TABLE IF NOT EXISTS notices (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                teacher_id INTEGER NOT NULL,
                category TEXT DEFAULT '공지',     -- 공지 / 과제 / 출결 / 성적 / 기타
                title TEXT NOT NULL,
                body TEXT DEFAULT '',
                audience TEXT DEFAULT 'both',    -- 'both'(학생+학부모) / '학생' / '학부모'
                student_ids TEXT DEFAULT '[]',   -- 받는 학생 id 목록, [] 이면 반 전체
                sender TEXT DEFAULT '',
                auto INTEGER DEFAULT 0,          -- 1이면 프로그램이 자동으로 보낸 알림
                created TEXT DEFAULT ''
            );
            CREATE TABLE IF NOT EXISTS notice_reads (
                notice_id INTEGER NOT NULL,
                account_id INTEGER NOT NULL,     -- family_accounts.id
                read_at TEXT DEFAULT '',
                PRIMARY KEY (notice_id, account_id)
            );
"""

# 학교 전체가 함께 쓰는 값(특별실 목록 등)은 teacher_id 0 으로 저장합니다.
SCHOOL_ID = 0


def conn():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    return c


def init_db():
    with conn() as c:
        c.executescript(
            """
            CREATE TABLE IF NOT EXISTS teachers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                name TEXT NOT NULL,
                class_name TEXT DEFAULT '',
                salt TEXT NOT NULL,
                pw_hash TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS students (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                teacher_id INTEGER NOT NULL,
                number INTEGER NOT NULL,
                name TEXT NOT NULL,
                gender TEXT DEFAULT '',
                eyesight TEXT DEFAULT '보통',
                personality TEXT DEFAULT '보통',
                note TEXT DEFAULT ''
            );
            CREATE TABLE IF NOT EXISTS attendance (
                teacher_id INTEGER NOT NULL,
                student_id INTEGER NOT NULL,
                date TEXT NOT NULL,
                status TEXT NOT NULL,
                note TEXT DEFAULT '',
                PRIMARY KEY (student_id, date)
            );
            CREATE TABLE IF NOT EXISTS settings (
                teacher_id INTEGER NOT NULL,
                key TEXT NOT NULL,
                value TEXT NOT NULL,
                PRIMARY KEY (teacher_id, key)
            );
            """ + BOOKINGS_SQL + ASSIGNMENT_SQL + FAMILY_SQL + SCORES_SQL + NOTICE_SQL
        )
        _migrate(c)


def _migrate(c):
    """예전 버전 DB 파일에 새로 생긴 칸을 추가합니다."""
    cols = {r["name"] for r in c.execute("PRAGMA table_info(attendance_reports)")}
    for name in ("approval", "leave_time", "decided"):
        if name not in cols:
            c.execute(f"ALTER TABLE attendance_reports ADD COLUMN {name} TEXT DEFAULT ''")


# ---------- 교사 인증 ----------
def _hash(pw, salt):
    return hashlib.pbkdf2_hmac("sha256", pw.encode(), salt.encode(), 200_000).hex()


def create_teacher(username, name, pw, class_name=""):
    """새 교사 계정을 만들고 id를 돌려줍니다. 아이디가 이미 있으면 None."""
    salt = secrets.token_hex(16)
    try:
        with conn() as c:
            cur = c.execute(
                "INSERT INTO teachers(username, name, class_name, salt, pw_hash) VALUES (?,?,?,?,?)",
                (username, name, class_name, salt, _hash(pw, salt)),
            )
            return cur.lastrowid
    except sqlite3.IntegrityError:
        return None


def teacher_exists(username):
    with conn() as c:
        return c.execute("SELECT 1 FROM teachers WHERE username=?", (username,)).fetchone() is not None


def login(username, pw):
    with conn() as c:
        row = c.execute("SELECT * FROM teachers WHERE username=?", (username,)).fetchone()
    if row and secrets.compare_digest(row["pw_hash"], _hash(pw, row["salt"])):
        d = dict(row)
        d.pop("salt"), d.pop("pw_hash")
        return d
    return None


# ---------- 공통 학생 명단 ----------
def list_students(tid):
    with conn() as c:
        rows = c.execute(
            "SELECT id, number, name, gender, eyesight, personality, note "
            "FROM students WHERE teacher_id=? ORDER BY number",
            (tid,),
        ).fetchall()
    return [dict(r) for r in rows]


def replace_students(tid, rows):
    """rows: dict 목록(number, name, gender, eyesight, personality, note)으로 명단 전체 교체.

    같은 번호의 학생은 id를 유지하므로 기존 출결 기록이 보존됩니다.
    """
    with conn() as c:
        old = {r["number"]: r["id"] for r in c.execute(
            "SELECT id, number FROM students WHERE teacher_id=?", (tid,))}
        keep = set()
        for r in rows:
            vals = [r.get(f, "") for f in STUDENT_FIELDS[1:]]
            num = int(r["number"])
            if num in old:
                c.execute(
                    "UPDATE students SET name=?, gender=?, eyesight=?, personality=?, note=? WHERE id=?",
                    (*vals, old[num]),
                )
            else:
                c.execute(
                    "INSERT INTO students(teacher_id, number, name, gender, eyesight, personality, note) "
                    "VALUES (?,?,?,?,?,?,?)",
                    (tid, num, *vals),
                )
            keep.add(num)
        for num, sid in old.items():
            if num not in keep:
                c.execute("DELETE FROM students WHERE id=?", (sid,))
                c.execute("DELETE FROM attendance WHERE student_id=?", (sid,))
                for t in ("family_accounts", "family_codes", "attendance_reports"):
                    c.execute(f"DELETE FROM {t} WHERE student_id=?", (sid,))


# ---------- 출결 ----------
def get_attendance(tid, date):
    with conn() as c:
        rows = c.execute(
            "SELECT student_id, status, note FROM attendance WHERE teacher_id=? AND date=?",
            (tid, date),
        ).fetchall()
    return {r["student_id"]: dict(r) for r in rows}


def get_attendance_range(tid, start, end):
    with conn() as c:
        rows = c.execute(
            "SELECT student_id, date, status, note FROM attendance "
            "WHERE teacher_id=? AND date BETWEEN ? AND ? ORDER BY date",
            (tid, start, end),
        ).fetchall()
    return [dict(r) for r in rows]


def save_attendance(tid, date, records):
    """records: [(student_id, status, note), ...]"""
    with conn() as c:
        for sid, status, note in records:
            c.execute(
                "INSERT OR REPLACE INTO attendance(teacher_id, student_id, date, status, note) "
                "VALUES (?,?,?,?,?)",
                (tid, sid, date, status, note or ""),
            )


# ---------- 설정 (ON/OFF 토글, 저장된 자리 배치 등) ----------
def get_setting(tid, key, default=None):
    with conn() as c:
        row = c.execute("SELECT value FROM settings WHERE teacher_id=? AND key=?",
                        (tid, key)).fetchone()
    return json.loads(row["value"]) if row else default


def set_setting(tid, key, value):
    with conn() as c:
        c.execute("INSERT OR REPLACE INTO settings(teacher_id, key, value) VALUES (?,?,?)",
                  (tid, key, json.dumps(value, ensure_ascii=False)))


# ---------- 특별실 예약 (학교 공용: 모든 교사 계정이 같은 예약표를 봄) ----------
def _bookings_conn():
    c = conn()
    c.executescript(BOOKINGS_SQL)  # 예전 DB 파일에도 표가 생기도록
    return c


def list_bookings(start, end, room=None):
    q = "SELECT * FROM room_bookings WHERE date BETWEEN ? AND ?"
    args = [start, end]
    if room:
        q += " AND room=?"
        args.append(room)
    with _bookings_conn() as c:
        rows = c.execute(q + " ORDER BY date, period, room", args).fetchall()
    return [dict(r) for r in rows]


def list_teacher_bookings(tid, start):
    with _bookings_conn() as c:
        rows = c.execute("SELECT * FROM room_bookings WHERE teacher_id=? AND date>=? "
                         "ORDER BY date, period", (tid, start)).fetchall()
    return [dict(r) for r in rows]


def add_booking(room, date, period, teacher, class_name, purpose):
    """예약 성공하면 True, 이미 다른 예약이 있으면 False."""
    from datetime import datetime
    try:
        with _bookings_conn() as c:
            c.execute(
                "INSERT INTO room_bookings(room, date, period, teacher_id, teacher_name, class_name, "
                "purpose, created) VALUES (?,?,?,?,?,?,?,?)",
                (room, date, int(period), teacher["id"], teacher["name"], class_name, purpose,
                 datetime.now().strftime("%Y-%m-%d %H:%M")),
            )
        return True
    except sqlite3.IntegrityError:
        return False


def delete_booking(booking_id, tid):
    """본인이 한 예약만 취소할 수 있습니다."""
    with _bookings_conn() as c:
        c.execute("DELETE FROM room_bookings WHERE id=? AND teacher_id=?", (booking_id, tid))


def _now():
    from datetime import datetime
    return datetime.now().strftime("%Y-%m-%d %H:%M")


# ---------- 과제 관리 ----------
def list_assignments(tid):
    with conn() as c:
        rows = c.execute("SELECT * FROM assignments WHERE teacher_id=? ORDER BY due DESC, id DESC",
                         (tid,)).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["groups"] = json.loads(d["groups"] or "{}")
        out.append(d)
    return out


def save_assignment(tid, data, aid=None):
    """data: title, kind, due, target_class, description, groups(dict). 새 과제면 id를 돌려줍니다."""
    vals = (data["title"], data["kind"], data["due"], data.get("target_class", ""),
            data.get("description", ""), json.dumps(data.get("groups", {}), ensure_ascii=False))
    with conn() as c:
        if aid:
            c.execute("UPDATE assignments SET title=?, kind=?, due=?, target_class=?, description=?, groups=? "
                      "WHERE id=? AND teacher_id=?", (*vals, aid, tid))
            return aid
        cur = c.execute("INSERT INTO assignments(teacher_id, title, kind, due, target_class, description, "
                        "groups, created) VALUES (?,?,?,?,?,?,?,?)", (tid, *vals, _now()))
        return cur.lastrowid


def delete_assignment(tid, aid):
    with conn() as c:
        if c.execute("DELETE FROM assignments WHERE id=? AND teacher_id=?", (aid, tid)).rowcount:
            c.execute("DELETE FROM submissions WHERE assignment_id=?", (aid,))


def get_submissions(aid):
    with conn() as c:
        rows = c.execute("SELECT * FROM submissions WHERE assignment_id=?", (aid,)).fetchall()
    return {r["target"]: dict(r) for r in rows}


def save_submissions(aid, records):
    """records: [(target, submitted_at 또는 '', feedback), ...]"""
    with conn() as c:
        for target, at, fb in records:
            c.execute("INSERT OR REPLACE INTO submissions(assignment_id, target, submitted_at, feedback, updated) "
                      "VALUES (?,?,?,?,?)", (aid, str(target), at or "", fb or "", _now()))


# ---------- 학생·학부모 계정 (가족 계정) ----------
def family_code_map(tid, student_ids):
    """학생마다 6자리 연결 코드를 만들어 {학생 id: 코드} 로 돌려줍니다 (없으면 새로 발급)."""
    with conn() as c:
        have = {r["student_id"]: r["code"] for r in c.execute(
            "SELECT * FROM family_codes WHERE teacher_id=?", (tid,))}
        for sid in student_ids:
            if sid not in have:
                have[sid] = _insert_code(c, tid, sid)
    return have


def _insert_code(c, tid, sid):
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # 헷갈리는 0/O, 1/I 제외
    while True:
        code = "".join(secrets.choice(alphabet) for _ in range(6))
        try:
            c.execute("INSERT INTO family_codes(code, teacher_id, student_id) VALUES (?,?,?)", (code, tid, sid))
            return code
        except sqlite3.IntegrityError:
            if c.execute("SELECT 1 FROM family_codes WHERE student_id=?", (sid,)).fetchone():
                c.execute("DELETE FROM family_codes WHERE student_id=?", (sid,))


def reissue_family_code(tid, sid):
    with conn() as c:
        c.execute("DELETE FROM family_codes WHERE student_id=? AND teacher_id=?", (sid, tid))
        return _insert_code(c, tid, sid)


def create_family_account(username, name, role, code, pw):
    """연결 코드가 맞으면 계정을 만들고 (True, 학생 이름), 아니면 (False, 이유)."""
    with conn() as c:
        row = c.execute("SELECT f.teacher_id, f.student_id, s.name FROM family_codes f "
                        "JOIN students s ON s.id=f.student_id WHERE f.code=?",
                        (code.strip().upper(),)).fetchone()
        if not row:
            return False, "연결 코드가 올바르지 않습니다. 담임 선생님께 받은 코드를 확인해 주세요."
        if teacher_exists(username) or c.execute("SELECT 1 FROM family_accounts WHERE username=?",
                                                 (username,)).fetchone():
            return False, "이미 있는 아이디입니다."
        salt = secrets.token_hex(16)
        c.execute("INSERT INTO family_accounts(username, name, role, teacher_id, student_id, salt, pw_hash, created) "
                  "VALUES (?,?,?,?,?,?,?,?)",
                  (username, name, role, row["teacher_id"], row["student_id"], salt, _hash(pw, salt), _now()))
        return True, row["name"]


def family_login(username, pw):
    with conn() as c:
        row = c.execute("SELECT * FROM family_accounts WHERE username=?", (username,)).fetchone()
    if row and secrets.compare_digest(row["pw_hash"], _hash(pw, row["salt"])):
        d = dict(row)
        d.pop("salt"), d.pop("pw_hash")
        return d
    return None


def list_family_accounts(tid):
    with conn() as c:
        rows = c.execute("SELECT a.id, a.username, a.name, a.role, a.student_id, a.created, s.number, "
                         "s.name AS student_name FROM family_accounts a JOIN students s ON s.id=a.student_id "
                         "WHERE a.teacher_id=? ORDER BY s.number, a.role", (tid,)).fetchall()
    return [dict(r) for r in rows]


def delete_family_account(tid, account_id):
    with conn() as c:
        c.execute("DELETE FROM family_accounts WHERE id=? AND teacher_id=?", (account_id, tid))


def get_student(tid, sid):
    with conn() as c:
        row = c.execute("SELECT * FROM students WHERE id=? AND teacher_id=?", (sid, tid)).fetchone()
    return dict(row) if row else None


def submit_family_report(account, date, status, reason, leave_time=""):
    """학생·학부모의 결석/지각/조퇴 신청 (입력만 가능, 수정·삭제 불가).

    - 조퇴는 바로 기록하지 않고 '승인 대기'로 두었다가, 교사가 승인하면 출결에 '조퇴'로 기록됩니다.

    - 같은 학생·같은 날짜 신청은 한 번만 됩니다.
    - 출결 기록이 없거나 '출석'이면 바로 신청 내용으로 기록합니다.
    - 선생님이 이미 결석·지각·조퇴 등으로 기록해 둔 날은 덮어쓰지 않고 신청만 남깁니다.
    돌려주는 값: (성공 여부, 안내 문구)
    """
    if status not in ("결석", "지각", "조퇴"):
        return False, "결석, 지각, 조퇴만 신청할 수 있습니다."
    tid, sid = account["teacher_id"], account["student_id"]
    reporter = f"{account['role']} {account['name']}"
    with conn() as c:
        _migrate(c)
        if c.execute("SELECT 1 FROM attendance_reports WHERE student_id=? AND date=?", (sid, date)).fetchone():
            return False, "이 날짜에는 이미 접수된 신청이 있습니다. 내용을 바꾸려면 담임 선생님께 연락해 주세요."
        if status == "조퇴":
            c.execute("INSERT INTO attendance_reports(teacher_id, student_id, date, status, reason, leave_time, "
                      "approval, account_id, reporter, result, created) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                      (tid, sid, date, status, reason, leave_time, "pending", account["id"], reporter,
                       "pending", _now()))
            return True, (f"{date} 조퇴 신청이 접수되었습니다. 담임 선생님이 승인하면 출결에 기록됩니다. "
                          f"승인 결과는 아래의 ‘보낸 신청’에서 확인하세요.")
        cur = c.execute("SELECT status FROM attendance WHERE student_id=? AND date=?", (sid, date)).fetchone()
        result = "kept"
        if cur is None or cur["status"] == "출석":
            note = f"[{reporter} 신청] {reason}".strip()
            c.execute("INSERT OR REPLACE INTO attendance(teacher_id, student_id, date, status, note) "
                      "VALUES (?,?,?,?,?)", (tid, sid, date, status, note))
            result = "recorded"
        c.execute("INSERT INTO attendance_reports(teacher_id, student_id, date, status, reason, account_id, "
                  "reporter, result, created) VALUES (?,?,?,?,?,?,?,?,?)",
                  (tid, sid, date, status, reason, account["id"], reporter, result, _now()))
    if result == "recorded":
        return True, f"{date} {josa(status, '으로/로')} 기록되었고, 담임 선생님께 알림이 전달되었습니다."
    return True, "신청이 접수되어 담임 선생님께 알림이 전달되었습니다. (선생님이 이미 출결을 기록한 날이라, 선생님이 확인한 뒤 반영합니다)"


def list_reports(tid, unseen_only=False, student_id=None, limit=200):
    q = ("SELECT r.*, s.number, s.name AS student_name FROM attendance_reports r "
         "JOIN students s ON s.id=r.student_id WHERE r.teacher_id=?")
    args = [tid]
    if unseen_only:
        q += " AND (r.seen=0 OR r.approval='pending')"
    if student_id is not None:
        q += " AND r.student_id=?"
        args.append(student_id)
    with conn() as c:
        rows = c.execute(q + " ORDER BY r.created DESC LIMIT ?", (*args, limit)).fetchall()
    return [dict(r) for r in rows]


def decide_leave(tid, report_id, approve):
    """교사가 조퇴 신청을 승인(출결에 '조퇴' 기록) 또는 거절합니다. 교사 본인 반의 신청만 처리됩니다."""
    with conn() as c:
        r = c.execute("SELECT * FROM attendance_reports WHERE id=? AND teacher_id=? AND status='조퇴'",
                      (report_id, tid)).fetchone()
        if not r:
            return False
        if approve:
            note = f"[{r['reporter']} 신청·승인] {r['leave_time']} {r['reason']}".strip()
            c.execute("INSERT OR REPLACE INTO attendance(teacher_id, student_id, date, status, note) "
                      "VALUES (?,?,?,?,?)", (tid, r["student_id"], r["date"], "조퇴", note))
        c.execute("UPDATE attendance_reports SET approval=?, result=?, decided=?, seen=1 WHERE id=?",
                  ("approved" if approve else "rejected", "recorded" if approve else "rejected", _now(),
                   report_id))
    title = f"{r['date']} 조퇴 신청이 {'승인' if approve else '거절'}되었습니다"
    body = (f"{r['date']} {r['leave_time']} 조퇴 신청(사유: {r['reason']})을 담임 선생님이 "
            + ("승인했습니다. 출결에 ‘조퇴’로 기록되었습니다." if approve
               else "거절했습니다. 출결에는 기록되지 않았습니다. 궁금한 점은 선생님께 문의해 주세요."))
    send_notice(tid, "출결", title, body, "both", [r["student_id"]], "담임 선생님", auto=True)
    return True


def count_pending_leave(tid):
    with conn() as c:
        return c.execute("SELECT COUNT(*) FROM attendance_reports WHERE teacher_id=? AND approval='pending'",
                         (tid,)).fetchone()[0]


def count_unseen_reports(tid):
    with conn() as c:
        return c.execute("SELECT COUNT(*) FROM attendance_reports WHERE teacher_id=? "
                         "AND (seen=0 OR approval='pending')", (tid,)).fetchone()[0]


def mark_reports_seen(tid, ids=None):
    with conn() as c:
        if ids is None:  # 조퇴 승인 대기 건은 승인·거절해야 사라집니다
            c.execute("UPDATE attendance_reports SET seen=1 WHERE teacher_id=? AND approval!='pending'", (tid,))
        else:
            c.executemany("UPDATE attendance_reports SET seen=1 WHERE id=? AND teacher_id=? AND approval!='pending'",
                          [(i, tid) for i in ids])


def student_attendance(tid, sid, limit=60):
    with conn() as c:
        rows = c.execute("SELECT date, status, note FROM attendance WHERE teacher_id=? AND student_id=? "
                         "AND status!='출석' ORDER BY date DESC LIMIT ?", (tid, sid, limit)).fetchall()
    return [dict(r) for r in rows]


# ---------- 수행평가 점수 ----------
def _eval_row(r):
    d = dict(r)
    d["criteria"] = json.loads(d["criteria"] or "[]")
    d["max_score"] = sum(float(x["max"]) for x in d["criteria"])
    return d


def list_evaluations(tid):
    with conn() as c:
        rows = c.execute("SELECT * FROM evaluations WHERE teacher_id=? ORDER BY eval_date DESC, id DESC",
                         (tid,)).fetchall()
    return [_eval_row(r) for r in rows]


def save_evaluation(tid, data, eid=None):
    """data: title, subject, eval_date, weight, criteria(list), description. 새 평가면 id를 돌려줍니다."""
    vals = (data["title"], data.get("subject", ""), data.get("eval_date", ""), float(data.get("weight", 0)),
            json.dumps(data.get("criteria", []), ensure_ascii=False), data.get("description", ""))
    with conn() as c:
        if eid:
            c.execute("UPDATE evaluations SET title=?, subject=?, eval_date=?, weight=?, criteria=?, description=? "
                      "WHERE id=? AND teacher_id=?", (*vals, eid, tid))
            return eid
        cur = c.execute("INSERT INTO evaluations(teacher_id, title, subject, eval_date, weight, criteria, "
                        "description, created) VALUES (?,?,?,?,?,?,?,?)", (tid, *vals, _now()))
        return cur.lastrowid


def set_evaluation_publish(tid, eid, published, show_avg=True):
    with conn() as c:
        c.execute("UPDATE evaluations SET published=?, show_avg=? WHERE id=? AND teacher_id=?",
                  (int(published), int(show_avg), eid, tid))


def delete_evaluation(tid, eid):
    with conn() as c:
        if c.execute("DELETE FROM evaluations WHERE id=? AND teacher_id=?", (eid, tid)).rowcount:
            c.execute("DELETE FROM eval_scores WHERE eval_id=?", (eid,))


def get_scores(eid):
    """{학생 id: {"scores": {...}, "total": 합계 또는 None, "absent": bool, "comment": str}}"""
    with conn() as c:
        rows = c.execute("SELECT * FROM eval_scores WHERE eval_id=?", (eid,)).fetchall()
    out = {}
    for r in rows:
        d = dict(r)
        d["scores"] = json.loads(d["scores"] or "{}")
        d["absent"] = bool(d["absent"])
        out[d["student_id"]] = d
    return out


def save_scores(eid, records):
    """records: [(학생 id, {기준: 점수}, 합계 또는 None, 결시 여부, 코멘트), ...]"""
    with conn() as c:
        for sid, scores, total, absent, comment in records:
            c.execute("INSERT OR REPLACE INTO eval_scores(eval_id, student_id, scores, total, absent, comment, "
                      "updated) VALUES (?,?,?,?,?,?,?)",
                      (eid, sid, json.dumps(scores, ensure_ascii=False), total, int(bool(absent)),
                       comment or "", _now()))


def student_scores(tid, sid):
    """학생·학부모 화면용: 공개된 수행평가만, 반 평균과 함께."""
    out = []
    for e in list_evaluations(tid):
        if not e["published"]:
            continue
        scores = get_scores(e["id"])
        vals = [v["total"] for v in scores.values() if v["total"] is not None and not v["absent"]]
        e["mine"] = scores.get(sid)
        e["avg"] = sum(vals) / len(vals) if vals else None
        out.append(e)
    return out


# ---------- 앱 알림 (학생·학부모에게 보내는 알림) ----------
def send_notice(tid, category, title, body, audience="both", student_ids=None, sender="", auto=False):
    """알림을 저장합니다. 학생·학부모가 로그인하면 알림함에 보입니다. student_ids 가 비면 반 전체."""
    with conn() as c:
        cur = c.execute("INSERT INTO notices(teacher_id, category, title, body, audience, student_ids, sender, auto, "
                        "created) VALUES (?,?,?,?,?,?,?,?,?)",
                        (tid, category, title, body, audience, json.dumps(sorted(set(student_ids or []))),
                         sender, int(bool(auto)), _now()))
        return cur.lastrowid


def _notice_row(r):
    d = dict(r)
    d["student_ids"] = json.loads(d["student_ids"] or "[]")
    return d


def _is_for(notice, role, sid):
    return (notice["audience"] in ("both", role)) and (not notice["student_ids"] or sid in notice["student_ids"])


def notice_recipients(tid, notice):
    """이 알림을 받는 가입 계정 목록 (학생·학부모 계정이 있어야 받을 수 있습니다)."""
    return [a for a in list_family_accounts(tid) if _is_for(notice, a["role"], a["student_id"])]


def list_notices(tid, limit=100):
    """교사 화면용: 보낸 알림 + 받는 계정 수 + 확인한 계정 id 목록."""
    with conn() as c:
        rows = c.execute("SELECT * FROM notices WHERE teacher_id=? ORDER BY id DESC LIMIT ?",
                         (tid, limit)).fetchall()
        reads = {}
        for r in c.execute("SELECT nr.notice_id, nr.account_id, nr.read_at FROM notice_reads nr "
                           "JOIN notices n ON n.id=nr.notice_id WHERE n.teacher_id=?", (tid,)):
            reads.setdefault(r["notice_id"], {})[r["account_id"]] = r["read_at"]
    accounts = list_family_accounts(tid)
    out = []
    for r in rows:
        d = _notice_row(r)
        d["recipients"] = [a for a in accounts if _is_for(d, a["role"], a["student_id"])]
        d["reads"] = {k: v for k, v in reads.get(d["id"], {}).items()
                      if k in {a["id"] for a in d["recipients"]}}
        out.append(d)
    return out


def delete_notice(tid, nid):
    with conn() as c:
        if c.execute("DELETE FROM notices WHERE id=? AND teacher_id=?", (nid, tid)).rowcount:
            c.execute("DELETE FROM notice_reads WHERE notice_id=?", (nid,))


def notices_for_account(acc, limit=100):
    """학생·학부모 화면용: 나에게 온 알림 (최신순) + 읽음 여부."""
    with conn() as c:
        rows = c.execute("SELECT * FROM notices WHERE teacher_id=? ORDER BY id DESC", (acc["teacher_id"],)).fetchall()
        read = {r["notice_id"]: r["read_at"] for r in
                c.execute("SELECT notice_id, read_at FROM notice_reads WHERE account_id=?", (acc["id"],))}
    out = []
    for r in rows:
        d = _notice_row(r)
        if _is_for(d, acc["role"], acc["student_id"]):
            d["read_at"] = read.get(d["id"], "")
            out.append(d)
    return out[:limit]


def mark_notices_read(acc, ids):
    with conn() as c:
        c.executemany("INSERT OR IGNORE INTO notice_reads(notice_id, account_id, read_at) VALUES (?,?,?)",
                      [(i, acc["id"], _now()) for i in ids])
