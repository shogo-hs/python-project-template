# AGENTS.md

Codex と Claude Code が共通で読むエージェント向けの規約（Claude Code は `CLAUDE.md` の `@AGENTS.md` から読む）。
人向けの入口は `README.md`。

## 基本方針

- ユーザーとのコミュニケーションは日本語で行う。
- 設計の正本はコード。設計判断の理由は `docs/adr/` の ADR にだけ残し、仕様書・API 文書・タスク設計書などコードと重複する文書は作らない。
- プロダクトの目的は `docs/product/vision.md` に書く。`<…>` が残っていたら、作業の前に利用者に聞いて埋める。進捗は git の履歴と Issue で追う。
- クラス・関数の関係図や依存の一覧を手で書かない。PR ごとに CI（`code-graph` ジョブ）がコードから作り直して PR にコメントする。
- ファイルを変える前に、変更の方針をユーザーに示して承認を取る。計画はリポジトリに保存しない。
- 想定外の大量差分、履歴を壊す操作、広範囲の削除が必要になったら作業を止めてユーザーに確認する。
- CI は必須とし、品質ゲートの失敗を残したままにしない。

## 手順書（スキル）

- 手順書は `.agents/skills/<name>/SKILL.md` が正本。`.claude/skills/<name>` はそこへの symlink で、Claude Code 用の入口。
- 手順書を足すときは `.agents/skills/<name>/` を作り、`ln -s ../../.agents/skills/<name> .claude/skills/<name>` で symlink を張る。
- 同じ手順を AGENTS.md と手順書に重複して書かない。AGENTS.md には常に守る規約だけを書く。

## テンプレートとの関係

- このリポジトリは python-project-template から copier で作った。`AGENTS.md`・`.agents/skills/`・`tools/`・`pyproject.toml`・pre-commit と CI の設定はテンプレートに追従する。テンプレートの決まりを外すときは ADR を足す（`docs/adr/0002-adopt-template-baseline.md`）。
- `.copier-answers.yml` は手で書き換えない。テンプレートの更新は template-update の手順書で取り込む。

## 設計

- SOLID と DRY を基本原則にする。
- Hexagonal Architecture を採用し、`adapters` / `application` / `ports` / `domain` の責務を分ける。
- 依存方向は `adapters -> application -> ports -> domain` に固定し、domain は外部技術に依存しない。この依存方向は import-linter で検証する。
- 層の責務:
  - `domain`: ビジネスルール・エンティティ・不変条件。フレームワーク・DB・HTTP クライアントに依存しない。
  - `ports`: ユースケースが要る入出力の契約（抽象）。実装の詳細を持ち込まない。
  - `application`: ユースケースの組み立て。外部とは `ports` を通してやり取りする。
  - `adapters`: Web・DB・外部 API など技術に依存する実装。`ports` を実装する。ビジネスルールを複製しない。

## Python

- Python 3.14 以上を前提にする。
- パッケージの追加・更新・削除は `uv add` / `uv remove` / `uv sync` を使い、`pip install` / `uv pip install` は使わない。
- 型ヒントを必須にし、`mypy` で検証する。
- `ruff` で format と lint をそろえる。関数の複雑さは `max-complexity = 10` に収める。超えるときはまず分割し、分割できないときだけ理由を書いて `# noqa: C901` を付ける。
- docstring は Google style で、処理の意図が分かる説明を日本語で書く。1 行だけで終わらせず、引数があれば `Args`、戻り値があれば `Returns`、送出しうる例外があれば `Raises` を書く。
- docstring の説明を型ヒントと実装の挙動に矛盾させない。

## テスト

- テストは振る舞いを値で確かめる。呼ぶだけのテストや、型・`is not None` だけを確かめるテストでカバレッジを稼がない。
- 変異テストは CI（`mutation` ジョブ）の結果だけを見る。手元では流さない（テンプレート ADR 0014）。CI は、PR で足した・変えた行にわざと入れた変異のうちテストが落とせなかったものを PR にコメントする（変えた関数の中でも、足した・変えた行にかかる変異だけを流す）。同じ PR でテストのファイル（`tests/` の下の `test_*.py`・`*_test.py`）だけを変えた push では、前の push の結果を戻せたら使い直し、変えた・消したテストのファイルにあるテストが前に通っていた関数の変異と、新しいテストが通る関数の生き残り・`no tests` と、前の回に確かめられなかった変異だけを流す（テンプレート ADR 0016）。ほかのファイルを変えた push は全部を流す。
- `tests/` の下の `test_*.py`・`*_test.py` は、ほかのモジュール（`conftest.py` を含む）から import しない。共通の補助は、どちらの名前にも合わないモジュールか `conftest.py` に置く（import された側のテストのファイルを変えても、CI が前の変異テストの結果を使い直してしまう。テンプレート ADR 0016）。前の結果を捨てて全部を流し直すときは、`gh cache list --limit 1000 --key mutmut-pr<PR の番号>- --json id --jq '.[].id' | xargs -r -n1 gh cache delete` で、その PR の分のキャッシュを消してからジョブを流し直す。
- コメントの生き残りのうち、条件・境界・戻り値・順序が変わるものにだけテストを足す。文言だけの変化や結果の変わらない書き換えは残してよく、生き残りを減らすためだけのテスト（help の文言を確かめるなど）は書かない。
- `mutation` ジョブは、下書き（draft）の PR では走らない。作業中は下書きで push し、見てもらう段で下書きを外す。テストを足したら push し、次の CI のコメントで確かめる。fork からの PR では `mutation` ジョブが走らないので、変異テストの結果は出ない。
- `mutation` ジョブを自宅の self-hosted runner で回すリポジトリ（GitHub のリポジトリの変数 `USE_HOME_RUNNER` が `true` か `mutation`）では、runner が止まっているあいだ `mutation` ジョブは待ち、PR のマージも待つ。待っているあいだも手元では流さない。`mutation` ジョブが待ったまま進まないときは、利用者に知らせて止まる。
- CI は変異を流すのを上限（既定は GitHub の runner で 15 分、self-hosted runner で 60 分。GitHub のリポジトリの変数 `MUTATION_TIMEOUT_MINUTES` で変えられる）で打ち切る。打ち切った回も確かめた分を残し、次の回で戻せたら（テストのファイルだけを変えて push し直すか、ジョブを流し直したとき）残りから流す。コメントに「確かめていない変異」が出たときだけ、その名前を手元で `uv run mutmut run` に渡して流してよい（流す前に `mutants/` を消す。mutmut は呼び出し先の関数だけが変わったことに気づかず、前の結果を残す。生き残りは `uv run mutmut results`・`uv run mutmut show <名前>` で見る）。

## 環境変数と秘密情報

- 必要な環境変数は `.env.example` に名前とダミー値で並べてコミットする。変数を足したら `.env.example` も同じコミットで更新する。
- 実際の値は `.env` に書き、コミットしない（`.gitignore` 済み）。読み込みは `uv run --env-file .env <コマンド>`。
- API キー・トークン・秘密鍵・`.env` の中身は、出力・コミット・Issue・PR 本文に書かない。

## 文書の書き分け

- `README.md`: 人が最初に読む入口。目的・全体像・セットアップ・使い方を書く。
- `AGENTS.md`: エージェントが常に守る規約。手順の詳細は手順書に書く。
