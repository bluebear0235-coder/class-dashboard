"""확장 모듈 안전 검사와 실행.

교사가 만든(또는 AI가 만든) 모듈은 아래 규칙을 지켜야 장착됩니다.
- 허용된 라이브러리만 import (random, math, datetime 등 + pandas)
- 파일 열기, 다른 코드 실행(exec/eval), 시스템 접근 금지
- 밑줄(_)로 시작하는 숨은 속성 접근 금지

※ 학교 시제품 수준의 안전장치입니다. 완벽한 격리는 아니므로,
  모르는 사람이 보낸 코드를 그대로 올리지 말고 내용을 확인한 뒤 장착하세요.
"""
import ast
import builtins

ALLOWED_IMPORTS = {
    "random", "math", "datetime", "itertools", "collections",
    "statistics", "string", "re", "json", "pandas",
}
BLOCKED_NAMES = {
    "open", "exec", "eval", "compile", "__import__", "globals", "locals",
    "vars", "getattr", "setattr", "delattr", "input", "breakpoint", "exit", "quit",
    "help", "memoryview",
}
SAFE_BUILTINS = {
    n: getattr(builtins, n) for n in (
        "abs all any bool dict divmod enumerate filter float format frozenset int "
        "isinstance len list map max min print range reversed round set sorted str "
        "sum tuple zip ValueError Exception KeyError IndexError TypeError True False None"
    ).split()
}


def _safe_import(name, globals=None, locals=None, fromlist=(), level=0):
    if name.split(".")[0] not in ALLOWED_IMPORTS:
        raise ImportError(f"'{name}' 라이브러리는 사용할 수 없습니다.")
    return __import__(name, globals, locals, fromlist, level)


def check_code(code):
    """문제 목록을 돌려줍니다. 빈 리스트면 통과."""
    problems = []
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        return [f"문법 오류 (줄 {e.lineno}): {e.msg}"]

    has_run = False
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                if a.name.split(".")[0] not in ALLOWED_IMPORTS:
                    problems.append(f"줄 {node.lineno}: '{a.name}' import 는 허용되지 않습니다.")
        elif isinstance(node, ast.ImportFrom):
            if (node.module or "").split(".")[0] not in ALLOWED_IMPORTS:
                problems.append(f"줄 {node.lineno}: '{node.module}' import 는 허용되지 않습니다.")
        elif isinstance(node, ast.Name) and node.id in BLOCKED_NAMES:
            problems.append(f"줄 {node.lineno}: '{node.id}' 는 사용할 수 없습니다.")
        elif isinstance(node, ast.Attribute) and node.attr.startswith("_"):
            problems.append(f"줄 {node.lineno}: 숨은 속성 '{node.attr}' 접근은 허용되지 않습니다.")
        elif isinstance(node, ast.FunctionDef) and node.name == "run":
            has_run = True
    if not has_run:
        problems.append("모듈에 run(st, students) 함수가 있어야 합니다.")
    return problems


def run_module(code, st, students):
    env = {"__builtins__": {**SAFE_BUILTINS, "__import__": _safe_import},
           "__name__": "teacher_module"}
    exec(compile(code, "<teacher_module>", "exec"), env)
    # 학생 명단은 복사본을 넘겨 원본 DB 데이터가 바뀌지 않게 함
    env["run"](st, [dict(s) for s in students])
