# ADR 0015: mutation ジョブだけを自宅の self-hosted runner で回せるようにする

最終更新: 2026-12-20
- ステータス: 承認済み(accepted)
- 決定者: 長谷川さん（shogo-hs）
- 関連: [ADR 0013](./0013-switch-to-home-runner-by-variable.md)（実行先の切り替え）, [ADR 0014](./0014-mutation-testing-ci-only.md)（変異テストは CI の結果だけを見る）

## 1. 文脈

- ADR 0013 で、非公開のリポジトリの CI を、リポジトリの変数 `USE_HOME_RUNNER` が `true` のとき 3 つのジョブ（quality・mutation・code-graph）とも自宅の runner で回せるようにした。無料枠が戻ったら、変数を消して 3 つとも GitHub の runner に戻す想定だった。
- 長谷川さんは 2026-12-20 に、変異テスト（mutation ジョブ）は無料枠が戻ったあとも GitHub の runner では回さず、自宅の runner だけで回すと決めた。quality と code-graph は、無料枠が戻ったら GitHub の runner に戻す。mutation は 3 つのジョブのうち 1 回がいちばん長くなりうる（変異を流す上限は既定で 15 分）。
- 自宅の runner では、上限を `MUTATION_TIMEOUT_MINUTES` = 60 にしている（relkb と exocortex のリポジトリの変数）。

## 2. 決定

- 変数を増やさず、`USE_HOME_RUNNER` の値を 1 つ足す。

  | `USE_HOME_RUNNER` | 自宅の runner で回すジョブ |
  | --- | --- |
  | `true` | quality・mutation・code-graph（今までどおり） |
  | `mutation` | mutation だけ |
  | 無い・ほかの値 | 無し（全部 GitHub の runner） |

  mutation ジョブの `runs-on` は `(vars.USE_HOME_RUNNER == 'true' || vars.USE_HOME_RUNNER == 'mutation')` を見る。quality と code-graph は `vars.USE_HOME_RUNNER == 'true'` のまま。値の比較は大文字小文字を区別しない。
- 非公開のリポジトリであること・PR なら同じリポジトリのブランチからであること（ADR 0013）は、全部のジョブの条件に残す。公開のリポジトリは、値が何でも全部 GitHub の runner。
- テンプレートの `MUTATION_TIMEOUT_MINUTES` の既定（15 分）は変えない。自宅の runner で回すときは 60 を勧める（根の README）。
- 判断の基準として、次の 3 つを優先した。1 つ目は、今の `USE_HOME_RUNNER=true` を入れたリポジトリが何もしなくても今までどおり動くこと（移行が要らない）。2 つ目は、1 つの変数を見れば実行先が分かり、変数どうしが食い違う組み合わせが無いこと。3 つ目は、無料枠が戻ったときの切り替えが値を 1 つ変えるだけで済むこと（`true` → `mutation`）。

## 3. 代替案と不採用理由

- 代替案A: 変数 `HOME_RUNNER_JOBS`（`all` / `mutation`）を足し、`USE_HOME_RUNNER` と並べる。
  - 不採用理由: 2 つの変数の組み合わせ（`USE_HOME_RUNNER=false` で `HOME_RUNNER_JOBS=all` など）の意味を決めて書く必要があり、どちらを見ればよいかが分かりにくい。
- 代替案B: `USE_HOME_RUNNER` を `HOME_RUNNER_JOBS` に置き換える。
  - 不採用理由: 今 `USE_HOME_RUNNER=true` を入れている relkb・exocortex で、テンプレートの更新と変数の入れ替えを同時に行う移行が要る。どちらかを忘れると、気づかないうちに GitHub の runner に戻る。
- 代替案C: ジョブごとに変数を分ける（`MUTATION_RUNNER` など）。
  - 不採用理由: 代替案 A と同じく、変数どうしの組み合わせが増える。今要る組み合わせは「全部」と「mutation だけ」の 2 つしか無い。

## 4. 影響

- コードへの影響: `project/.github/workflows/ci.yml` の mutation ジョブの `runs-on` と、冒頭のコメント。`USE_HOME_RUNNER=true` のリポジトリの動きは変わらない。
- 運用への影響: mutation を自宅にしたリポジトリ（`true` か `mutation`）では、Linux PC が落ちているあいだ mutation ジョブは自宅の runner を待ち（self-hosted のジョブは 24 時間で取り消される）、CI は必須なので PR のマージも待つ。待っているあいだも、変異テストを手元で流して代わりにはしない（ADR 0014）。mutation ジョブは下書きの PR では走らないので、作業中の push は止まらない。
- ドキュメントへの影響: 根の `README.md`（自宅の self-hosted runner で CI を回す）、`project/AGENTS.md`（テストの節）。

## 5. フォローアップ

- [ ] 無料枠が戻ったら、relkb・exocortex の `USE_HOME_RUNNER` を `true` から `mutation` に変える。

## 6. 変更履歴

- 2026-12-20: 初版作成。
