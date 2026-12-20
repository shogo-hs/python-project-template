# ADR 0015: mutation ジョブだけを自宅の self-hosted runner で回せるようにする

最終更新: 2026-12-20
- ステータス: 承認済み(accepted)
- 決定者: shogo-hs
- 関連: [ADR 0013](./0013-switch-to-home-runner-by-variable.md)（実行先の切り替え）, [ADR 0014](./0014-mutation-testing-ci-only.md)（変異テストは CI の結果だけを見る）, [ADR 0011](./0011-mutation-testing-on-changed-functions.md)・[ADR 0012](./0012-mutation-testing-on-changed-lines.md)（時間の上限の既定を置き換えた）

## 1. 文脈

- ADR 0013 で、非公開のリポジトリの CI を、リポジトリの変数 `USE_HOME_RUNNER` が `true` のとき 3 つのジョブ（quality・mutation・code-graph）とも自宅の runner で回せるようにした。無料枠が戻ったら、変数を消して 3 つとも GitHub の runner に戻す想定だった。
- 2026-12-20 に、変異テスト（mutation ジョブ）は無料枠が戻ったあとも GitHub の runner では回さず、自宅の runner だけで回すと決めた。quality と code-graph は、無料枠が戻ったら GitHub の runner に戻す。mutation は 3 つのジョブのうち 1 回がいちばん長くなりうる（変異を流す上限は既定で 15 分）。
- 自宅の runner では、上限を 60 分にしたい。リポジトリの変数 `MUTATION_TIMEOUT_MINUTES` で 60 にすると、`USE_HOME_RUNNER` を戻したときに GitHub の runner でも 60 分になり、無料枠を早く使い切る。

## 2. 決定

- 変数を増やさず、`USE_HOME_RUNNER` の値を 1 つ足す。

  | `USE_HOME_RUNNER` | 自宅の runner で回すジョブ |
  | --- | --- |
  | `true` | quality・mutation・code-graph（今までどおり） |
  | `mutation` | mutation だけ |
  | 無い・ほかの値 | 無し（全部 GitHub の runner） |

  mutation ジョブの `runs-on` は `(vars.USE_HOME_RUNNER == 'true' || vars.USE_HOME_RUNNER == 'mutation')` を見る。quality と code-graph は `vars.USE_HOME_RUNNER == 'true'` のまま。値の比較は大文字小文字を区別しない。
- 非公開のリポジトリであること・PR なら同じリポジトリのブランチからであること（ADR 0013）は、全部のジョブの条件に残す。公開のリポジトリは、値が何でも全部 GitHub の runner。
- `MUTATION_TIMEOUT_MINUTES` の既定を、実行する runner で分ける。GitHub の runner なら 15 分（今までどおり）、self-hosted runner なら 60 分（`runner.environment == 'self-hosted'`）。リポジトリの変数を入れたら、それを優先する。変数で 60 を入れる運用にすると、`USE_HOME_RUNNER` を戻したときに GitHub の runner でも 60 分走るので、変数は入れずに既定に任せる。
- 判断の基準として、次の 3 つを優先した。1 つ目は、今の `USE_HOME_RUNNER=true` を入れたリポジトリが何もしなくても今までどおり動くこと（移行が要らない）。2 つ目は、1 つの変数を見れば実行先が分かり、変数どうしが食い違う組み合わせが無いこと。3 つ目は、無料枠が戻ったときの切り替えが値を 1 つ変えるだけで済むこと（`true` → `mutation`）。

## 3. 代替案と不採用理由

- 代替案A: 変数 `HOME_RUNNER_JOBS`（`all` / `mutation`）を足し、`USE_HOME_RUNNER` と並べる。
  - 不採用理由: 2 つの変数の組み合わせ（`USE_HOME_RUNNER=false` で `HOME_RUNNER_JOBS=all` など）の意味を決めて書く必要があり、どちらを見ればよいかが分かりにくい。
- 代替案B: `USE_HOME_RUNNER` を `HOME_RUNNER_JOBS` に置き換える。
  - 不採用理由: 今 `USE_HOME_RUNNER=true` を入れている relkb・exocortex で、テンプレートの更新と変数の入れ替えを同時に行う移行が要る。どちらかを忘れると、気づかないうちに GitHub の runner に戻る。
- 代替案C: ジョブごとに変数を分ける（`MUTATION_RUNNER` など）。
  - 不採用理由: 代替案 A と同じく、変数どうしの組み合わせが増える。今要る組み合わせは「全部」と「mutation だけ」の 2 つしか無い。

## 4. 影響

- コードへの影響: `project/.github/workflows/ci.yml` の mutation ジョブの `runs-on` と、冒頭のコメント。`MUTATION_TIMEOUT_MINUTES` を、ワークフロー全体の `env` から変異を流すステップの `env` に移した（`runner` はステップでしか読めない）。`USE_HOME_RUNNER=true` のリポジトリの実行先は変わらない（時間の上限は、変数を入れていなければ 15 分から 60 分に延びる）。
- 運用への影響: mutation を自宅にしたリポジトリ（`true` か `mutation`）では、自宅の runner が止まっているあいだ mutation ジョブは自宅の runner を待ち（self-hosted のジョブは 24 時間で取り消される）、CI は必須なので PR のマージも待つ。待っているあいだも、変異テストを手元で流して代わりにはしない（ADR 0014）。`mutation` なら、mutation ジョブは下書きの PR では走らず、quality と code-graph は GitHub の runner で終わるので、作業中の push は止まらない（`true` なら、下書きでも quality と code-graph が自宅の runner を待つ）。
- ドキュメントへの影響: 根の `README.md`（自宅の self-hosted runner で CI を回す）、`project/AGENTS.md`（テストの節）。

## 5. フォローアップ

- [ ] 無料枠が戻ったら、relkb・exocortex の `USE_HOME_RUNNER` を `true` から `mutation` に変える。
- [ ] `USE_HOME_RUNNER` を `mutation` に変えるのは、この版（`mutation` の値を読む `ci.yml`）を取り込んだあとにする（ADR 0014 のフォローアップと同じ）。
- [ ] relkb・exocortex がこの版を取り込んだら、リポジトリの変数 `MUTATION_TIMEOUT_MINUTES`（60）を消す。

## 6. 変更履歴

- 2026-12-20: 初版作成。
- 2026-12-20: レビューを受けて、`MUTATION_TIMEOUT_MINUTES` の既定を runner で分けた（GitHub 15 分・self-hosted 60 分）。`true` のときは下書きでも quality と code-graph が待つことを書いた。
