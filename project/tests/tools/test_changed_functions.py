"""tools/changed_functions.py が、中身の変わった関数・メソッドだけを mutmut の名前で出すことを確かめる。"""

import json
from pathlib import Path

import pytest
from tools import changed_functions


def _write(root: Path, files: dict[str, str]) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


BASE = {
    "app/__init__.py": "def top() -> int:\n    return 1\n",
    "app/order.py": (
        "def keep() -> int:\n    return 1\n\n\n"
        "def body() -> int:\n    return 1\n\n\n"
        "def args() -> int:\n    return 1\n\n\n"
        "def gone() -> int:\n    return 1\n\n\n"
        "def outer() -> int:\n    def inner() -> int:\n        return 1\n\n    return inner()\n\n\n"
        "class Order:\n"
        "    def keep(self) -> int:\n        return 1\n\n"
        "    def body(self) -> int:\n        return 1\n\n"
        "    class Line:\n        def qty(self) -> int:\n            return 1\n"
    ),
}
HEAD = {
    "app/__init__.py": "def top() -> int:\n    return 2\n",
    "app/order.py": (
        "# コメントと空行を足しても、keep は変わっていない\n\n\n"
        "def keep() -> int:\n    return 1  # 行がずれただけ\n\n\n"
        "def body() -> int:\n    return 2\n\n\n"
        "def args(rate: int = 1) -> int:\n    return 1\n\n\n"
        "def outer() -> int:\n    def inner() -> int:\n        return 2\n\n    return inner()\n\n\n"
        "async def added() -> int:\n    return 1\n\n\n"
        "class Order:\n"
        "    def keep(self) -> int:\n        return 1\n\n"
        "    def body(self) -> int:\n        return 2\n\n"
        "    @staticmethod\n    def added() -> int:\n        return 1\n\n"
        "    class Line:\n        def qty(self) -> int:\n            return 2\n"
    ),
    "app/new.py": "def first() -> int:\n    return 1\n",
    "app/broken.py": "def (:\n",
}


def test_changed_lists_only_functions_whose_tree_differs(tmp_path: Path) -> None:
    base = _write(tmp_path / "base", BASE)
    head = _write(tmp_path / "head", HEAD)

    assert changed_functions.changed(base, head) == [
        "app.x_top",  # __init__.py はパッケージの名前になる
        "app.new.x_first",  # base に無いファイル
        "app.order.x_body",
        "app.order.x_args",  # 引数だけの変更
        "app.order.x_outer",  # 中の関数の変更は、外側の関数の変更になる
        "app.order.x_added",
        "app.order.xǁOrderǁbody",
        "app.order.xǁOrderǁadded",
    ]
    assert changed_functions.changed(head, head) == []
    assert changed_functions.changed(tmp_path / "missing", _write(tmp_path / "one", BASE)) == [
        "app.x_top",
        "app.order.x_keep",
        "app.order.x_body",
        "app.order.x_args",
        "app.order.x_gone",
        "app.order.x_outer",
        "app.order.xǁOrderǁkeep",
        "app.order.xǁOrderǁbody",
    ]


def test_main_prints_one_name_per_line(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    base = _write(tmp_path / "base", {"app/a.py": "def f() -> int:\n    return 1\n"})
    head = _write(
        tmp_path / "head",
        {"app/a.py": "def f() -> int:\n    return 2\n\n\ndef g() -> int:\n    return 1\n"},
    )

    assert changed_functions.main(["--base", str(base), "--head", str(head)]) == 0
    assert capsys.readouterr().out == "app.a.x_f\napp.a.x_g\n"


def test_added_lines_counts_added_and_replaced_lines_of_the_new_side(tmp_path: Path) -> None:
    root = _write(tmp_path, {"old.py": "a\n\nb\n\nc\n", "new.py": "a\n\nB\n\nc\nd\n"})

    assert changed_functions.added_lines(root / "old.py", root / "new.py") == {3, 6}
    assert changed_functions.added_lines(root / "old.py", root / "old.py") == set()
    assert changed_functions.added_lines(root / "missing.py", root / "new.py") == {1, 2, 3, 4, 5, 6}
    # 改ページは行の区切りに数えない（mutmut と ast の行番号に合わせる）
    root = _write(tmp_path, {"old.py": 'x = "\x0c"\ny = 1\n', "new.py": 'x = "\x0c"\ny = 2\n'})
    assert changed_functions.added_lines(root / "old.py", root / "new.py") == {2}


def test_changed_mutants_keeps_only_mutants_on_added_lines(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    old = (
        "def f(limit: int, count: int = 1) -> int:\n"  # 1
        "    if count > limit:\n"  # 2
        '        raise ValueError("over")\n'  # 3
        "    return limit - count\n"  # 4
        "\n\n"
        "def g() -> int:\n"  # 7
        "    return 1\n"  # 8
    )
    _write(tmp_path / "base", {"app/a.py": old})
    _write(tmp_path / "src", {"app/a.py": old.replace("limit - count", "max(limit - count, 0)")})
    # mutmut 3.9.0 の meta の形。値は [始まりの行, 列, 終わりの行, 列]
    spans = {
        "app.a.x_f__mutmut_1": [1, 30, 1, 31],  # 変えていない行の既定値
        "app.a.x_f__mutmut_2": [3, 25, 3, 31],  # 変えていない行の文言
        "app.a.x_f__mutmut_3": [4, 15, 4, 28],  # 変えた行
        "app.a.x_f__mutmut_4": [2, 7, 4, 3],  # 変えた行にかかる、複数行の変異
        "app.a.x_g__mutmut_1": [8, 11, 8, 12],  # 中身を変えていない関数
    }
    meta = tmp_path / "mutants/src/app/a.py.meta"
    meta.parent.mkdir(parents=True)
    meta.write_text(json.dumps({"source_span_by_key": spans}), encoding="utf-8")

    assert changed_functions.changed_mutants(Path("base"), Path("src"), Path("mutants")) == [
        "app.a.x_f__mutmut_3",
        "app.a.x_f__mutmut_4",
    ]
    # 変異の無いファイル（meta が無い）は飛ばす
    _write(tmp_path / "src", {"app/b.py": "def h() -> int:\n    return 1\n"})
    assert changed_functions.main(["--base", "base", "--head", "src", "--mutants", "mutants"]) == 0
    assert capsys.readouterr().out == "app.a.x_f__mutmut_3\napp.a.x_f__mutmut_4\n"
    # 変えた関数があるのに .meta を 1 つも読めないときは、0 個と言わずに止まる
    with pytest.raises(FileNotFoundError):
        changed_functions.changed_mutants(Path("base"), Path("src"), Path("elsewhere"))
