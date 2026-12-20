# ADR 0013: 生成先の CI の実行先を、非公開のリポジトリだけリポジトリの変数で自宅の self-hosted runner に切り替えられるようにする

最終更新: 2026-12-20
- ステータス: 承認済み(accepted)
- 決定者: shogo-hs
- 関連: [ADR 0003](./0003-expand-ci-quality-gates.md), [ADR 0008](./0008-distribute-with-copier.md), [ADR 0009](./0009-pin-python-version.md), [ADR 0015](./0015-mutation-only-on-home-runner.md)（値 `mutation` を足した）

## 1. 文脈

- 2026-12 に、個人アカウントの GitHub Actions の無料枠（非公開のリポジトリの分、月 2,000 分）を使い切った。生成先の CI は必須（`project/AGENTS.md`）なので、枠が戻るまで非公開のリポジトリの PR をマージできない。公開のリポジトリは GitHub の runner が無料なので困らない。
- 自宅の Linux PC の VM に self-hosted runner（ラベル `home-ci`）を置き、非公開のリポジトリの CI をそこで回す。枠が戻ったら GitHub の runner に戻したい。
- 生成先の CI（`project/.github/workflows/ci.yml`）はテンプレートに追従するので、切り替えの仕組みはテンプレートに入れ、どのリポジトリで使うかは各リポジトリで決めたい。
- 使う前提: 自宅の runner を付けるのは、非公開で、作者 1 人で、外からの PR（fork からの PR）を受けないリポジトリだけ。PR がワークフローを書き換えれば、`runs-on` に自宅の runner のラベルを直接書いて実行先を変えられる（変数を消していても、runner が登録されていれば届く）ことは承知のうえで使う。dependabot の PR も同じリポジトリのブランチから来るので、変数が `true`（ADR 0015 の `mutation` なら mutation ジョブ）のあいだは、人が見る前に自宅の runner で流れる。ワークフローの式は設定の誤りを防ぐためのもので、守りの境界は「公開のリポジトリに runner を登録しない」ことと、runner の VM の隔離にある。
- `runs-on` で使える文脈は `github`・`needs`・`strategy`・`matrix`・`vars`・`inputs` で、`env` と `runner` は使えない（GitHub Docs の Contexts reference）。`github.event.repository.private` は、push と pull_request のどちらの payload にもある（webhook の payload の repository は必須で、`private` も必須の項目。octokit/webhooks の payload の型）。schedule には webhook の payload が無い（GitHub Docs の Events that trigger workflows）。式の文字列の比較は大文字小文字を区別しない（GitHub Docs の Expressions）。
- self-hosted の runner は、GitHub の runner と違ってジョブごとにまっさらにならない。checkout が掃除するのはリポジトリの作業ツリーの中だけで、その外に作った `../base`（mutation と code-graph の比較用の worktree）は次のジョブに残り、`git worktree add ../base` が `already exists` で落ちる。

## 2. 決定

- 生成先の CI の全ジョブの `runs-on` を、次の式にする。非公開のリポジトリで、リポジトリの変数 `USE_HOME_RUNNER` が `true` で、PR なら同じリポジトリのブランチからのときだけ、自宅の runner（`self-hosted`・`linux`・`x64`・`home-ci` を全部持つ runner）。それ以外は `ubuntu-latest`。mutation ジョブだけは値 `mutation` でも自宅の runner にする（ADR 0015 で一部を置き換えた）。

  ```yaml
  runs-on: >-
    ${{ fromJSON(github.event.repository.private && vars.USE_HOME_RUNNER == 'true'
    && (github.event_name != 'pull_request' || github.event.pull_request.head.repo.full_name == github.repository)
    && '["self-hosted","linux","x64","home-ci"]' || '["ubuntu-latest"]') }}
  ```

  - 変数の値の比較は大文字小文字を区別しないので、`TRUE`・`True` でも自宅の runner になる。`false`・空・ほかの値は GitHub の runner。
  - payload に `repository` の無いイベント（schedule など）では `github.event.repository.private` が取れず、式は偽になって GitHub の runner になる。今の生成先の CI は push と pull_request だけで動く。
- setup-uv の GitHub のキャッシュは、GitHub の runner でだけ使う（`enable-cache: ${{ runner.environment == 'github-hosted' }}`）。self-hosted では、runner の手元に残る uv のキャッシュを使う（setup-uv はキャッシュを切ると `UV_CACHE_DIR` を書き換えない）。掃除は runner の側で `uv cache prune` を定期的に流す。
- setup-python は変えない。setup-python が入れる Python の配布には Ubuntu 24.04 x64 の版があり、runner の tool cache（`RUNNER_TOOL_CACHE`）に sudo 無しで入る。自宅の runner は Ubuntu 24.04 x64 にする。
- mutation と code-graph の比較用の worktree は `$RUNNER_TEMP/base` に置く（GitHub Docs は `runner.temp` をジョブの始めと終わりに空にすると書くが、runner の利用者が消せないファイルは残る）。足す前に `git worktree prune` で前のジョブの登録を消し、ジョブの終わりに `if: always()` の手順で `git worktree remove --force` で外す。外すのに失敗しても、次のジョブの prune と `runner.temp` の掃除で足せる。GitHub の runner でも同じ動きになる。
- GitHub の runner でだけ要る手順（sudo でパッケージを入れるなど）は、生成先で `if: runner.environment == 'github-hosted'` で分け、自宅の runner には先に入れておく。
- 判断の基準として、次の 3 つを優先した。1 つ目は、公開のリポジトリと fork からの PR では、手を加えていないワークフローが自宅の runner を選ばないこと。2 つ目は、ワークフローを書き換えずに、変数だけで行き来できること。3 つ目は、既定（変数が無い）では今までと同じ GitHub の runner で動くこと。

## 3. 代替案と不採用理由

- 代替案A: 生成先のリポジトリで `runs-on` を `[self-hosted, linux, x64]` に書き換える。
  - 不採用理由: 戻すのに PR が要り、自宅の runner が止まっていると、その戻す PR の CI も自宅の runner を待ってマージできない。テンプレートの更新でも衝突する。
- 代替案B: 実行先のラベルそのものを変数に入れる（`runs-on: ${{ vars.CI_RUNNER || 'ubuntu-latest' }}`）。
  - 不採用理由: 公開のリポジトリでも、変数を入れれば自宅の runner を選べてしまう。公開のリポジトリでは選ばないことを、式で決めておきたい。
- 代替案C: setup-uv の `enable-cache` を既定の `auto` に任せる（setup-uv v10.3.3 の `auto` は self-hosted で使わない）。
  - 不採用理由: 動きは同じだが、`auto` は event の種類でも変わる。GitHub の runner かどうかだけで決まることを、ワークフローを読んで分かるようにした。
- 代替案D: setup-python をやめ、uv が入れる Python を使う。
  - 不採用理由: code-graph のジョブは uv を入れずに `python tools/code_graph.py` を流している。setup-python は Ubuntu 24.04 の self-hosted でも動くので、変える理由が無い。
- 代替案E: 各ジョブに `timeout-minutes` を付け、mutation を `needs: quality` で quality のあとに回す（自宅の runner 1 台で、ハングしたジョブが runner を占め続けるのと、重い mutation が先に runner を取るのを防ぐ）。
  - 不採用理由: mutation の時間の上限はリポジトリの変数 `MUTATION_TIMEOUT_MINUTES` で変わるので、ジョブの上限を決めて書けない。`needs` は GitHub の runner での並列を減らす。実際に困ってから決める。

## 4. 影響

- コードへの影響: `project/.github/workflows/ci.yml` だけ。変数を入れていないリポジトリでは、今までと同じく GitHub の runner で動く。
- 運用への影響（手順は根の `README.md`）:
  - 自宅の runner には、git（2.18 以上。無いと checkout が `.git` 無しで取り出し、worktree が作れない）と gh（PR へのコメント）を入れておく。
  - 自宅の runner が止まっていると、ジョブは GitHub の runner に移らずに待つ（`runs-on` のラベルは全部を持つ runner にしか渡らない）。self-hosted のジョブは 24 時間待つと取り消される（GitHub Docs の Actions limits）。変数を消しても、もう待っているジョブは移らないので、取り消して流し直す。
  - self-hosted の runner は、14 日を超えて GitHub につながらないと GitHub から消える（GitHub Docs の Removing self-hosted runners）。無料枠が戻って長く止めたあとに使い直すときは、登録し直す。
  - 非公開のリポジトリを公開に変える前に、変数を消し、そのリポジトリから自宅の runner の登録を外す。
- ドキュメントへの影響: 根の `README.md`（自宅の self-hosted runner で CI を回す）。

## 5. フォローアップ

- [ ] relkb・exocortex で変数を入れ、自宅の runner で quality・mutation・code-graph が通るかを確かめる（2 回目のジョブで worktree が作れるかも見る）。
- [x] ~~無料枠が戻ったら、変数を消すか `false` にする。~~ → ADR 0015 で置き換えた。無料枠が戻ったら `mutation` に変える（mutation ジョブは自宅に残す）。

## 6. 変更履歴

- 2026-12-20: 初版作成。
- 2026-12-20: `USE_HOME_RUNNER` に値 `mutation`（mutation ジョブだけを自宅の runner で回す）を足した（[ADR 0015](./0015-mutation-only-on-home-runner.md)）。`true` の意味と、非公開・同じリポジトリの PR だけという条件は変えていない。
