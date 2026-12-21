"""모듈(툴) 자동 탐색과 공통 인터페이스.

[모듈 만드는 규칙]  modules/ 또는 custom_modules/ 폴더에 .py 파일 하나를 넣으면 끝입니다.

    MODULE_INFO = {
        "id": "my_tool",          # 영문 고유 이름 (다른 모듈과 겹치면 안 됨)
        "name": "나의 툴",         # 화면에 보일 이름
        "icon": "🧩",             # 메뉴 아이콘
        "description": "한 줄 설명",
        "order": 50,              # (선택) 메뉴 순서, 작을수록 위
    }

    def render(ctx):              # 필수: 툴 전용 화면
        ctx.st.write(ctx.students)

    def summary(ctx):             # 선택: 대시보드 카드에 들어갈 짧은 요약
        ctx.st.metric("학생 수", len(ctx.students))

ctx(ModuleContext) 로 받는 것: st(Streamlit), teacher(로그인한 교사), students(공통 학생 명단),
db(데이터베이스 함수 모음), get/set(이 모듈 전용 저장 공간).
파일 이름이 밑줄(_)로 시작하면 불러오지 않습니다.
"""
import importlib.util
import os
import traceback
from dataclasses import dataclass, field

from core import db

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODULE_DIRS = [
    ("core", os.path.join(BASE_DIR, "modules")),         # 기본 탑재 코어 툴
    ("custom", os.path.join(BASE_DIR, "custom_modules")),  # 교사 커스텀 모듈
]


@dataclass
class LoadedModule:
    id: str
    name: str
    icon: str
    description: str
    kind: str          # "core" 또는 "custom"
    path: str
    render: object
    summary: object = None
    order: int = 100


@dataclass
class ModuleContext:
    st: object
    teacher: dict
    students: list
    module_id: str
    db: object = field(default=db)

    def get(self, key, default=None):
        """이 모듈 전용 저장값 읽기 (교사별로 따로 저장됨)."""
        return db.get_setting(self.teacher["id"], f"mod:{self.module_id}:{key}", default)

    def set(self, key, value):
        db.set_setting(self.teacher["id"], f"mod:{self.module_id}:{key}", value)


def discover_modules():
    """(모듈 목록, 오류 목록)을 돌려줍니다. 오류가 난 파일은 건너뛰어 앱 전체가 멈추지 않습니다."""
    modules, errors, seen = [], [], set()
    for kind, folder in MODULE_DIRS:
        if not os.path.isdir(folder):
            continue
        for fname in sorted(os.listdir(folder)):
            if not fname.endswith(".py") or fname.startswith("_"):
                continue
            path = os.path.join(folder, fname)
            try:
                spec = importlib.util.spec_from_file_location(f"{kind}_mod_{fname[:-3]}", path)
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
                info = getattr(mod, "MODULE_INFO", None)
                if not isinstance(info, dict) or "id" not in info:
                    raise ValueError("MODULE_INFO = {'id': ..., 'name': ...} 가 없습니다.")
                if not callable(getattr(mod, "render", None)):
                    raise ValueError("render(ctx) 함수가 없습니다.")
                if info["id"] in seen:
                    raise ValueError(f"id '{info['id']}' 가 다른 모듈과 겹칩니다.")
                seen.add(info["id"])
                modules.append(LoadedModule(
                    id=info["id"], name=info.get("name", info["id"]), icon=info.get("icon", "🧩"),
                    description=info.get("description", ""), kind=kind, path=path,
                    render=mod.render, summary=getattr(mod, "summary", None),
                    order=info.get("order", 100),
                ))
            except Exception as e:  # noqa: BLE001 - 교사 모듈 오류는 화면에 보여주고 계속 진행
                errors.append((fname, f"{e}\n{traceback.format_exc(limit=2)}"))
    kinds = [k for k, _ in MODULE_DIRS]
    modules.sort(key=lambda m: (kinds.index(m.kind), m.order))  # 같은 order 면 파일 이름 순
    return modules, errors
