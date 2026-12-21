"""SQLite 데이터베이스: 교사 계정, 공통 학생 명단, 출결, 설정, 확장 모듈."""
import hashlib
import json
import os
import secrets
import sqlite3
from datetime import datetime

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "class.db")


def conn():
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
                salt TEXT NOT NULL,
                pw_hash TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS students (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                teacher_id INTEGER NOT NULL,
                number INTEGER NOT NULL,
                name TEXT NOT NULL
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
            CREATE TABLE IF NOT EXISTS modules (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                teacher_id INTEGER NOT NULL,
                name TEXT NOT NULL,
                description TEXT DEFAULT '',
                code TEXT NOT NULL,
                enabled INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL
            );
            """
        )


# ---------- 교사 인증 ----------
def _hash(pw, salt):
    return hashlib.pbkdf2_hmac("sha256", pw.encode(), salt.encode(), 200_000).hex()


def create_teacher(username, name, pw):
    salt = secrets.token_hex(16)
    try:
        with conn() as c:
            c.execute(
                "INSERT INTO teachers(username, name, salt, pw_hash) VALUES (?,?,?,?)",
                (username, name, salt, _hash(pw, salt)),
            )
        return True
    except sqlite3.IntegrityError:
        return False


def login(username, pw):
    with conn() as c:
        row = c.execute("SELECT * FROM teachers WHERE username=?", (username,)).fetchone()
    if row and secrets.compare_digest(row["pw_hash"], _hash(pw, row["salt"])):
        return dict(row)
    return None


# ---------- 공통 학생 명단 ----------
def list_students(tid):
    with conn() as c:
        rows = c.execute(
            "SELECT id, number, name FROM students WHERE teacher_id=? ORDER BY number", (tid,)
        ).fetchall()
    return [dict(r) for r in rows]


def replace_students(tid, rows):
    """rows: [(번호, 이름), ...] 로 명단 전체를 교체."""
    with conn() as c:
        old = {r["number"]: r["id"] for r in c.execute(
            "SELECT id, number FROM students WHERE teacher_id=?", (tid,))}
        keep = set()
        for number, name in rows:
            if number in old:
                c.execute("UPDATE students SET name=? WHERE id=?", (name, old[number]))
                keep.add(number)
            else:
                c.execute("INSERT INTO students(teacher_id, number, name) VALUES (?,?,?)",
                          (tid, number, name))
        for number, sid in old.items():
            if number not in keep:
                c.execute("DELETE FROM students WHERE id=?", (sid,))
                c.execute("DELETE FROM attendance WHERE student_id=?", (sid,))


# ---------- 출결 ----------
def get_attendance(tid, date):
    with conn() as c:
        rows = c.execute(
            "SELECT student_id, status, note FROM attendance WHERE teacher_id=? AND date=?",
            (tid, date),
        ).fetchall()
    return {r["student_id"]: dict(r) for r in rows}


def save_attendance(tid, date, records):
    with conn() as c:
        for sid, status, note in records:
            c.execute(
                "INSERT OR REPLACE INTO attendance(teacher_id, student_id, date, status, note) "
                "VALUES (?,?,?,?,?)",
                (tid, sid, date, status, note),
            )


# ---------- 설정 (ON/OFF 토글 등) ----------
def get_setting(tid, key, default=None):
    with conn() as c:
        row = c.execute("SELECT value FROM settings WHERE teacher_id=? AND key=?",
                        (tid, key)).fetchone()
    return json.loads(row["value"]) if row else default


def set_setting(tid, key, value):
    with conn() as c:
        c.execute("INSERT OR REPLACE INTO settings(teacher_id, key, value) VALUES (?,?,?)",
                  (tid, key, json.dumps(value, ensure_ascii=False)))


# ---------- 확장 모듈 ----------
def list_modules(tid, only_enabled=False):
    q = "SELECT * FROM modules WHERE teacher_id=?" + (" AND enabled=1" if only_enabled else "")
    with conn() as c:
        rows = c.execute(q + " ORDER BY id", (tid,)).fetchall()
    return [dict(r) for r in rows]


def add_module(tid, name, description, code):
    with conn() as c:
        c.execute(
            "INSERT INTO modules(teacher_id, name, description, code, enabled, created_at) "
            "VALUES (?,?,?,?,1,?)",
            (tid, name, description, code, datetime.now().strftime("%Y-%m-%d %H:%M")),
        )


def set_module_enabled(mid, tid, enabled):
    with conn() as c:
        c.execute("UPDATE modules SET enabled=? WHERE id=? AND teacher_id=?",
                  (1 if enabled else 0, mid, tid))


def delete_module(mid, tid):
    with conn() as c:
        c.execute("DELETE FROM modules WHERE id=? AND teacher_id=?", (mid, tid))
