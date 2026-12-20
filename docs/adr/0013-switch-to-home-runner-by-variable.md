# ADR 0013: 生成先の CI の実行先を、非公開のリポジトリだけリポジトリの変数で自宅の self-hosted runner に切り替えられるようにする

最終更新: 2026-12-20
- ステータス: 承認済み(accepted)
- 決定者: shogo-hs
- 関連: [ADR 0003](./0003-expand-ci-quality-gates.md), [ADR 0008](./0008-distribute-with-copier.md), [ADR 0009](./0009-pin-python-version.md)

## 1. 文脈

- 2026-12 に、個人アカウントの GitHub Actions の無料枠（非公開のリポジトリの分、月 2,000 分）を使い切った。生成先の CI は必須（`project/AGENTS.md`）なので、枠が戻るまで非公開のリポジトリの PR をマージできない。公開のリポジトリは GitHub の runner が無料なので困らない。
- 自宅の Linux PC の VM に self-hosted runner（ラベル `home-ci`）を置き、非公開のリポジトリの CI をそこで回す。枠が戻ったら GitHub の runner に戻したい。
- 生成先の CI（`project/.github/workflows/ci.yml`）はテンプレートに追従するので、切り替えの仕組みはテンプレートに入れ、どのリポジトリで使うかは各リポジトリで決めたい。
- `runs-on` で使える文脈は `github`・`needs`・`strategy`・`matrix`・`vars`・`inputs` で、`env` と `runner` は使えない（GitHub Docs の Contexts reference）。`github.event.repository.private` は、push と pull_request のどちらの payload にもある（webhook の payload の repository は必須で、`private` も必須の項目。octokit/webhooks の payload の型）。
- self-hosted の runner は、GitHub の runner と違ってジョブごとにまっさらにならない。checkout が掃除するのはリポジトリの作業ツリーの中だけで、その外に作った `../base`（mutation と code-graph の比較用の worktree）は次のジョブに残り、`git worktree add ../base` が `already exists` で落ちる。

## 2. 決定

- 生成先の CI の全ジョブの `runs-on` を、次の式にする。非公開のリポジトリで、リポジトリの変数 `USE_HOME_RUNNER` が `'true'` のときだけ自宅の runner（`self-hosted`・`linux`・`x64`・`home-ci` を全部持つ runner）、それ以外は `ubuntu-latest`。

  ```yaml
  runs-on: ${{ fromJSON(github.event.repository.private && vars.USE_HOME_RUNNER == 'true' && '["self-hosted","linux","x64","home-ci"]' || '["ubuntu-latest"]') }}
  ```

- setup-uv の GitHub のキャッシュは、GitHub の runner でだけ使う（`enable-cache: ${{ runner.environment == 'github-hosted' }}`）。self-hosted では、runner の手元に残る uv のキャッシュを使う。
- setup-python は変えない。setup-python が入れる Python の配布には Ubuntu 24.04 x64 の版があり、runner の tool cache（`RUNNER_TOOL_CACHE`）に sudo 無しで入る。自宅の runner は Ubuntu 24.04 x64 にする。
- mutation と code-graph の比較用の worktree は、毎ジョブの始めと終わりに空になる `$RUNNER_TEMP/base` に置き、前のジョブの登録を `git worktree prune` で消してから足す。GitHub の runner でも同じ動きになる。
- GitHub の runner でだけ要る手順（sudo でパッケージを入れるなど）は、生成先で `if: runner.environment == 'github-hosted'` で分け、自宅の runner には先に入れておく。
- 判断の基準として、次の 3 つを優先した。1 つ目は、公開のリポジトリでは何を設定しても自宅の runner を選ばないこと。2 つ目は、ワークフローを書き換えずに、変数だけで行き来できること。3 つ目は、既定（変数が無い）では今までと同じ GitHub の runner で動くこと。

## 3. 代替案と不採用理由

- 代替案A: 生成先のリポジトリで `runs-on` を `[self-hosted, linux, x64]` に書き換える。
  - 不採用理由: 戻すのに PR が要り、自宅の runner が止まっていると、その戻す PR の CI も自宅の runner を待ってマージできない。テンプレートの更新でも衝突する。
- 代替案B: 実行先のラベルそのものを変数に入れる（`runs-on: ${{ vars.CI_RUNNER || 'ubuntu-latest' }}`）。
  - 不採用理由: 公開のリポジトリでも、変数を入れれば自宅の runner を選べてしまう。公開のリポジトリでは選ばないことを、式で決めておきたい。
- 代替案C: setup-uv の `enable-cache` を既定の `auto` に任せる（setup-uv v10.3.3 の `auto` は self-hosted で使わない）。
  - 不採用理由: 動きは同じだが、`auto` は event の種類でも変わる。GitHub の runner かどうかだけで決まることを、ワークフローを読んで分かるようにした。
- 代替案D: setup-python をやめ、uv が入れる Python を使う。
  - 不採用理由: code-graph のジョブは uv を入れずに `python tools/code_graph.py` を流している。setup-python は Ubuntu 24.04 の self-hosted でも動くので、変える理由が無い。

## 4. 影響

- コードへの影響: `project/.github/workflows/ci.yml` だけ。変数を入れていないリポジトリでは、今までと同じく GitHub の runner で動く。
- 運用への影響: 自宅の runner には、git（2.18 以上。無いと checkout が `.git` 無しで取り出し、worktree が作れない）と gh（PR へのコメント）を入れておく。自宅の runner が止まっていると、ジョブは GitHub の runner に移らずに待つ（`runs-on` のラベルは全部を持つ runner にしか渡らない）。非公開のリポジトリを公開に変える前に、そのリポジトリから自宅の runner の登録を外す。
- ドキュメントへの影響: 根の `README.md`（自宅の self-hosted runner で CI を回す）。

## 5. フォローアップ

- [ ] relkb・exocortex で変数を入れ、自宅の runner で quality・mutation・code-graph が通るかを確かめる（2 回目のジョブで worktree が作れるかも見る）。
- [ ] 無料枠が戻ったら、変数を消すか `false` にする。

## 6. 変更履歴

- 2026-12-20: 初版作成。
