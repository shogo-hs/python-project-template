"""2 つの版の `src/` を比べ、中身の変わった関数・メソッドか、変えた行に入る変異を mutmut の名前で出す。

CI の `mutation` ジョブが、PR で足した・変えた行に入る変異だけを流すのに使う（テンプレート ADR 0012）。
関数を選ぶのが 1 段目、その関数の変異のうち元の行が足した・変えた行に入るものを選ぶのが 2 段目（`--mutants`）。
見るのは mutmut が変異を入れる範囲と同じで、モジュール直下の関数と、モジュール直下のクラスのメソッド
（関数の中の関数は外側の関数の一部として比べる。クラスの中のクラスと `if` / `try` の中の定義は見ない）。
構文木で比べるので、コメント・空行・整形だけの変更と、行がずれただけの関数は出ない。
引数・デコレーター・docstring の変更は出る。

使い方:
    python tools/changed_functions.py --base ../base/src --head src
    python tools/changed_functions.py --base ../base/src --head src --mutants mutants
"""

import argparse
import ast
import difflib
import json
import sys
from pathlib import Path

_FUNC = ast.FunctionDef | ast.AsyncFunctionDef


def functions(path: Path) -> dict[str, str]:
    """1 つのファイルの関数・メソッドを読む。

    Args:
        path: `.py` ファイル。無い・構文エラーで読めないときは、関数が 1 つも無いものとして扱う。

    Returns:
        mutmut の名前（`x_<関数>` か `xǁ<クラス>ǁ<メソッド>`）から、その定義の構文木の文字列への対応。
    """
    try:
        tree = ast.parse(path.read_bytes())
    except (SyntaxError, ValueError, OSError):
        return {}
    found: dict[str, str] = {}
    for node in tree.body:
        if isinstance(node, _FUNC):
            found[f"x_{node.name}"] = ast.dump(node)
        elif isinstance(node, ast.ClassDef):
            for method in node.body:
                if isinstance(method, _FUNC):
                    found[f"xǁ{node.name}ǁ{method.name}"] = ast.dump(method)
    return found


def changed(base: Path, head: Path) -> list[str]:
    """`head` にあって、`base` に無いか中身が違う関数・メソッドを並べる。

    Args:
        base: 変更前の `src/`。無ければ、すべての関数が増えたものとして扱う。
        head: 変更後の `src/`。

    Returns:
        `<モジュール>.x_<関数>` か `<モジュール>.xǁ<クラス>ǁ<メソッド>` の形の名前。
        後ろに `__mutmut_*` を付けると、その関数の変異だけに合うパターンになる。
    """
    names: list[str] = []
    for path in sorted(head.rglob("*.py")):
        rel = path.relative_to(head)
        module = ".".join(rel.with_suffix("").parts).removesuffix(".__init__")
        old = functions(base / rel)
        names += [
            f"{module}.{key}" for key, dump in functions(path).items() if old.get(key) != dump
        ]
    return names


def added_lines(old: Path, new: Path) -> set[int]:
    """`new` の行のうち、`old` から足した・変えた行の番号（1 から数える）を返す。

    Args:
        old: 変更前のファイル。無ければ、すべての行を足したものとして扱う。
        new: 変更後のファイル。
    """
    # str の splitlines は改ページ（\x0c）などでも切り、mutmut や ast と行番号がずれる。bytes は改行でだけ切る
    before = old.read_bytes().splitlines() if old.exists() else []
    after = new.read_bytes().splitlines()
    # autojunk を切らないと、空行のように何度も出る行を突き合わせから外し、変えていない行まで変えた行に数える
    opcodes = difflib.SequenceMatcher(None, before, after, autojunk=False).get_opcodes()
    return {j + 1 for tag, _, _, j1, j2 in opcodes if tag != "equal" for j in range(j1, j2)}


def changed_mutants(base: Path, head: Path, mutants: Path) -> list[str]:
    """中身を変えた関数の変異のうち、壊す元の行が足した・変えた行に入るものを並べる。

    Args:
        base: 変更前の `src/`。
        head: 変更後の `src/`。mutmut の `source_paths` と同じ書き方（`src`）で渡す。
        mutants: mutmut が変異を書き出したディレクトリ。`mutmut run` で先に作っておく。
            変異ごとの元の位置は `<mutants>/<head のファイル>.meta` の `source_span_by_key`
            （mutmut 3.9.0 から。ファイルの行番号で、関数の中での番号ではない）から読む。

    Returns:
        `<モジュール>.x_<関数>__mutmut_N` の形の変異の名前。`mutmut run` にそのまま渡せる。
    """
    wanted = set(changed(base, head))
    names: list[str] = []
    read = 0
    for path in sorted(head.rglob("*.py")):
        meta = mutants / f"{path}.meta"
        if not meta.exists():
            continue
        read += 1
        lines = added_lines(base / path.relative_to(head), path)
        spans = json.loads(meta.read_text(encoding="utf-8"))["source_span_by_key"]
        names += [
            name
            for name, (start, _, end, _) in spans.items()
            if name.rpartition("__mutmut_")[0] in wanted and lines & set(range(start, end + 1))
        ]
    # mutmut は変異を入れるファイルには関数が無くても .meta を書く。1 つも無いのは、head の渡し方か mutmut の置き場所が違うとき
    if wanted and not read:
        raise FileNotFoundError(
            f"{mutants} に {head} のファイルの .meta が 1 つも無い（先に mutmut run を流し、--head は source_paths と同じ書き方で渡す）"
        )
    return names


def main(argv: list[str] | None = None) -> int:
    """コマンドラインから呼び、変わった関数か変異の名前を 1 行に 1 つずつ標準出力に書く。

    Args:
        argv: コマンドライン引数。`None` なら `sys.argv` を使う。

    Returns:
        終了コード（常に 0）。
    """
    parser = argparse.ArgumentParser(
        description="2 つの版の src から、中身の変わった関数か変えた行に入る変異を mutmut の名前で出す。"
    )
    parser.add_argument("--base", type=Path, required=True, help="変更前の src ディレクトリ")
    parser.add_argument("--head", type=Path, required=True, help="変更後の src ディレクトリ")
    parser.add_argument(
        "--mutants",
        type=Path,
        help="mutmut の mutants ディレクトリ。渡すと、関数ではなく変えた行に入る変異の名前を出す",
    )
    args = parser.parse_args(argv)
    if args.mutants is None:
        names = changed(args.base, args.head)
    else:
        names = changed_mutants(args.base, args.head, args.mutants)
    sys.stdout.writelines(f"{name}\n" for name in names)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
