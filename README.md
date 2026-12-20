# python-project-template

Codex と Claude Code で開発する Python プロジェクトを、[copier](https://copier.readthedocs.io/) で作るテンプレート。

生成したプロジェクトには、次のものが最初から入る。

- 4 層（`adapters -> application -> ports -> domain`）のパッケージの骨組みと、依存の向きの検査（import-linter）
- 品質ゲート 6 本（ruff format・ruff check（関数の複雑さ 10 まで）・mypy・import-linter・deptry・pytest）を、pre-commit と GitHub Actions の両方で流す設定
- PR ごとに、コードの関係の差分（増えた・消えた・引数が変わった関数、モジュールの依存の増減）を CI が PR にコメントする仕組み
- PR ごとに、足した・変えた行にわざと変異を入れ、テストが落とせなかった変異を CI が PR にコメントする仕組み（ミューテーションテスト。mutmut。同じ PR で src/ を変えずにテストのファイルだけを変えた push では、前の push の結果を使い直し、変えたテストが通る関数の変異と前の回に確かめられなかった変異だけを流す。時間の上限は既定で GitHub の runner なら 15 分・自宅の runner なら 60 分、リポジトリの変数 `MUTATION_TIMEOUT_MINUTES` で変えられる）
- エージェント向けの規約 `AGENTS.md` と手順書（ADR・コミット・テンプレートの更新の取り込み）

生成先に写るのは `project/` の中だけ。この README・`docs/adr/`（テンプレート ADR）・テンプレートの CI は写らない。

## 前提

- [uv](https://docs.astral.sh/uv/) 0.10.7 以上（copier は `uvx` で動かすので入れなくてよい）
- GitHub にリポジトリを作るなら [gh](https://cli.github.com/)

## 新しいプロジェクトを作る

```bash
uvx copier copy gh:shogo-hs/python-project-template csv-digest   # 質問に答える（プロジェクト名・パッケージ名・説明）
cd csv-digest
git init -b main
uv lock                                                          # uv.lock を作る（CI は uv.lock どおりに入れる）
git add -A && git commit -m "chore: テンプレートから立ち上げる"
gh repo create <owner>/csv-digest --private --source . --push
```

`uv.lock` と `.copier-answers.yml` は必ずコミットする。続きは生成したプロジェクトの README.md の「セットアップ」。`docs/product/vision.md` は、エージェントが最初の作業の前に聞いて埋める。

## テンプレートの更新を取り込む

生成したプロジェクトで、エージェントに「テンプレートの更新を取り込んで」と頼む（生成先の template-update の手順書）。手で行うなら次のとおり。

```bash
uvx copier check-update      # 新しい版があるかを見る
uvx copier update --defaults # 作業ツリーが空の状態で流す。衝突したファイルは git status で UU と出る
```

README・vision.md・`docs/adr/`（README・0001・0002）・`.env.example`・smoke テスト・Issue のテンプレートはチームのもので、更新では扱わない（消してあっても作り直さない）。`copier recopy` は使わない（生成のやり直しとして扱われ、チームが消したファイルが戻る）。それ以外（AGENTS.md・手順書・`tools/`・CI・pre-commit・pyproject.toml・PR のテンプレート）はテンプレートに追従する。

## 自宅の self-hosted runner で CI を回す

GitHub Actions の無料枠（非公開のリポジトリの分）を使い切ったときなどに、生成先の CI（`.github/workflows/ci.yml`）を自宅の self-hosted runner で回せる（テンプレート ADR 0013・0015）。切り替えは生成先のリポジトリの変数 `USE_HOME_RUNNER`（Settings → Variables）で行い、ワークフローは書き換えない。

| リポジトリ | `USE_HOME_RUNNER` | 実行先 |
| --- | --- | --- |
| 非公開 | `true` | 3 つのジョブ（quality・mutation・code-graph）とも自宅の runner（ラベル `self-hosted`・`linux`・`x64`・`home-ci` を全部持つもの） |
| 非公開 | `mutation` | mutation ジョブだけ自宅の runner、quality と code-graph は GitHub の runner |
| 非公開 | 無い・ほかの値 | 全部 GitHub の runner（`ubuntu-latest`） |
| 公開 | 何でも | 全部 GitHub の runner |

値の大文字小文字は区別しない。fork からの PR は、値が何でも quality だけが GitHub の runner で走る（mutation と code-graph は走らない）。

payload に `repository` の無いイベント（schedule など）も GitHub の runner になる。今の CI は push と pull_request だけで動く。

### 使う前提

- 自宅の runner を付けるのは、非公開で、作者 1 人で、外からの PR（fork からの PR）を受けないリポジトリだけ。
- PR がワークフローを書き換えれば、`runs-on` に自宅の runner のラベルを直接書いて実行先を変えられる（変数を消していても、runner が登録されていれば届く）。dependabot の PR も、変数が `true` か `mutation` のあいだは人が見る前に自宅の runner で流れる（`mutation` なら mutation ジョブだけ）。どちらも承知のうえで使う。ワークフローの式は設定の誤りを防ぐもので、守りの境界は「公開のリポジトリに runner を登録しない」ことと、runner の VM の隔離。
- 自宅の runner は Ubuntu 24.04 x64 にし、git（2.18 以上）と gh を入れておく。setup-python は runner の tool cache に Python を入れる。GitHub の runner でだけ要る手順（sudo でパッケージを入れるなど）は `if: runner.environment == 'github-hosted'` で分け、自宅の runner には先に入れておく。

### 切り替える・戻す

```bash
gh variable set USE_HOME_RUNNER --body true -R <owner>/<repo>       # 3 つのジョブとも自宅の runner にする（runner を登録してから）
gh variable set USE_HOME_RUNNER --body mutation -R <owner>/<repo>   # mutation ジョブだけ自宅の runner にする
gh variable delete USE_HOME_RUNNER -R <owner>/<repo>                # 全部 GitHub の runner に戻す（false にしてもよい）
```

- mutation ジョブを自宅の runner で回すリポジトリ（`true` か `mutation`）では、自宅の runner が止まっているあいだ mutation ジョブは待ち、CI は必須なので PR のマージも待つ。`mutation` なら、mutation ジョブは下書きの PR では走らず、quality と code-graph は GitHub の runner で終わるので、作業中の push は止まらない（`true` なら、下書きでも quality と code-graph が自宅の runner を待つ）。
- 自宅の runner が止まっていると、ジョブは GitHub の runner に移らずに待つ（24 時間で取り消される）。変数を消しても、もう待っているジョブは移らない。変数を消すか `false` にしたあと、待っている実行を `gh run cancel <id> -R <owner>/<repo>` で取り消し、新しく push するか PR を閉じて開き直して、CI を流し直す。
- 無料枠が戻ったら、変異テストを自宅で回し続けるなら `mutation` に変える（quality と code-graph は GitHub の runner に戻る）。全部戻すなら変数を消すか `false` にし（リポジトリの変数 `MUTATION_TIMEOUT_MINUTES` を入れていたら消す。入れたままだと GitHub の runner でもその時間まで走る）、しばらく使わないなら runner の登録も外す。self-hosted の runner は 14 日を超えて GitHub につながらないと GitHub から消えるので、止めたまま 14 日を過ぎたら、使い直すときに登録し直す。
- 非公開のリポジトリを公開に変える前に、変数を消し、そのリポジトリから自宅の runner の登録を外す（Settings → Actions → Runners → Remove）。

### 自宅の runner の手入れ

- setup-uv の GitHub のキャッシュは自宅の runner では使わず、runner の利用者の uv のキャッシュ（`~/.cache/uv`、または runner の `.env` の `UV_CACHE_DIR`）がジョブをまたいで残る。ふくらむので、runner の側で `uv cache prune` を定期的に流す。

## 既にあるプロジェクトに入れる

テンプレートから作っていないプロジェクトや、copier に移る前（v1.0.0 より前）にこのテンプレートから作ったプロジェクトに入れるときは、上書きしてから差分を選び戻す。

copier に移る前のテンプレートから作ったプロジェクトでは、先に旧テンプレートから来たものを消す。消さないと、旧テンプレートの ADR と廃止した手順書が残り、ADR 0002 が 2 本並ぶ（どれも `git diff` には出ない）。旧テンプレートの ADR は 0001 から始まる連番だが、何本あるかは作った時期で違う（0001〜0003 の版も 0001〜0006 の版もある）。`docs/adr/README.md` の一覧と中身を読み、チームが自分で書いた ADR と見分けてから、旧テンプレートのものだけを消す。

```bash
git switch -c chore/adopt-template          # 作業ツリーが空の状態から始める
# copier に移る前のテンプレートから作ったときだけ: 旧テンプレートの ADR・ADR の一覧・廃止した手順書を消す
# （<旧テンプレートの ADR> には、上で見分けたファイルを並べる。例 docs/adr/000[1-6]-*.md）
git rm -r docs/adr/README.md <旧テンプレートの ADR> \
  .agents/skills/python-project-bootstrap .agents/skills/python-uv-ci-setup \
  .claude/skills/python-project-bootstrap .claude/skills/python-uv-ci-setup
uvx copier copy --overwrite gh:shogo-hs/python-project-template .
git diff                                     # 消えた・変わった自分の内容を確かめる
git checkout -p -- <残したいファイル>         # 自分の内容に戻したい部分を選ぶ
```

旧テンプレートから移したときは、新しく入った `docs/adr/README.md` の一覧に、残したチームの ADR を書き足す。

`--overwrite` を付けないと、既にあるファイルとぶつかったところで止まり、途中まで書いた状態で残る。`.copier-answers.yml` を手で置いて `copier update` するだけでは、プロジェクトに無いファイルは「消したもの」と扱われ、何も足されない。

## テンプレートを保守する

保守の規約は [AGENTS.md](AGENTS.md)、テンプレートの設計判断は [docs/adr/](docs/adr/README.md)（テンプレート ADR）。

1. ブランチで `project/` か `copier.yml` を直し、PR を出す。テンプレートの CI（`.github/workflows/template-ci.yml`）が、PR の版から生成して品質ゲートを流す。
2. 手元で試すときは、PR の版（未コミットの変更を含む）から生成する。

   ```bash
   uvx --from copier==9.19.1 copier copy --vcs-ref HEAD --defaults -d project_name=try-sample . /tmp/try-sample
   ```

   `--vcs-ref HEAD` を付けないと、最新のタグの版から生成される。
3. マージしたら版のタグを付ける。**タグを付けないと、利用者の `copier copy`・`copier update` に届かない**（copier は最新のタグを使う）。

   ```bash
   gh release create v1.1.0 --generate-notes   # 互換を壊す変更は v2.0.0 のように上げる
   ```
