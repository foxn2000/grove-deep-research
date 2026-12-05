# 役を動かすハーネスの切り替え

`config.json` の `role_backend` を `claude` 以外(`claude-cli`、`codex`、`agy`)にすると、Fable、Opus、Sonnet、Haiku の各役を `scripts/role.py` で起動する。本体が Codex や Antigravity CLI のときや、Claude Code 本体から役を別のハーネスで回したいときに使う。検索役、判定役、実験役は `worker`、`judge_worker`、`experiment_worker` で別に決める。

## 1. 設定

```json
{
  "role_backend": "claude",
  "roles": {},
  "codex_models": {"fable": "astra", "opus": "sol", "sonnet": "terra", "haiku": "luna"},
  "codex_effort": "high",
  "agy_models": {}
}
```

- `role_backend`: 役のハーネス。`"claude"`(既定。本体が Claude Code のとき Agent ツールで起動する)、`"claude-cli"`(`claude -p`)、`"codex"`(`codex exec`)、`"agy"`(`agy -p`。2026-12-04、agy 1.5.24 のゲートウェイ経由で起動と `--resume-from` を確認済み)。`"claude"` 以外は `scripts/role.py` が起動する
- `roles`: 役ごとの上書き。`{"opus": "codex:sol", "fable": "claude-cli:fable"}` のように、値は `<ハーネス名>:<モデル>` で書く。モデルを省くと(`"codex:"`)、そのハーネスの既定の読み替えを使う
- `codex_models`: `codex` で役を回すときの読み替えの表。値はモデル系統名(`luna`、`terra`、`sol`、`astra`)で書く。`role.py` が起動の直前に `scripts/models.py` でそのモデル系統の最新版の slug に解決する。バージョンまで固定したいときは完全な slug を書く。省いた行は上の既定を使う。既定では Fable の役を GPT シリーズの最新の Astra、Opus の役を最新の Sol、Sonnet の役を最新の Terra、Haiku の役を最新の Luna に読み替える
- `codex_effort`: `codex` で回す役の reasoning effort。既定は `high`(Haiku の役の既定は `low`)。論の設計(Fable の役)だけ上げたいときは、起動のときに `--effort xhigh` を足す。`claude-cli` と `agy` は `--effort` が明示されたときだけ付ける
- `agy_models`: `agy` で役を回すときのモデル。`{"fable": "google/gemini-4-neon", "opus": "~google/gemini-hydrogen-latest"}` の形で書く。空なら `AGY_LLM_GATEWAY_TIER_PRO` が設定されていればその値を使い、無ければ `agy` の既定を使う。ゲートウェイ経由で `agy` を起動するときは、起動するシェルに `AGY_LLM_GATEWAY_URL`、`AGY_LLM_GATEWAY_WIRE_PROTOCOL`、`AGY_LLM_GATEWAY_API_KEY`、`AGY_LLM_GATEWAY_TIER_PRO` などの環境変数が入っていることを確かめる(`echo ${#AGY_LLM_GATEWAY_API_KEY}` が 0 でない)

`codex` を使うときは、始める前に各モデル系統がどの slug に解決されるかを確かめる。

```bash
python3 scripts/models.py astra sol terra luna
```

解決できないモデル系統があれば、その行を `codex_models` で別のモデル系統か完全な slug に替えるか、その役だけ `roles` で別のハーネスに替える。

## 2. 役ごとの読み替え

| 工程 | 役 | name の例 | `role.py` の引数 | codex のモデル | claude-cli のモデル | agy のモデル |
|---|---|---|---|---|---|---|
| 準備 | 理論の地図 | `map` | `--as fable` | `astra` | `fable` | `agy_models["fable"]`(空なら既定) |
| 3b | 論の設計 | `design` | `--as fable` | `astra` | `fable` | `agy_models["fable"]`(空なら既定) |
| 3c | 批判的監査 | `audit` | `--as opus` | `sol` | `opus` | `agy_models["opus"]`(作者と別モデル) |
| 3d | 改訂と骨格 | `revise` | `--as fable --resume-from design` | `astra` | `fable` | `agy_models["fable"]` |
| 4.0 | 構成案 | `outline` | `--as fable --resume-from revise` | `astra` | `fable` | `agy_models["fable"]` |
| 4.1 | 要約の執筆 | `writer_summary` | `--as opus` | `sol` | `opus` | `agy_models["opus"]` |
| 4.2 | 本文の執筆 | `writer_body` | `--as opus --resume-from writer_summary` | `sol` | `opus` | `agy_models["opus"]` |
| 4.4 | 読者役 | `reader` | `--as sonnet` | `terra` | `sonnet` | `agy_models["sonnet"]` |
| 4.5 | 文の推敲 | `polish` | `--as sonnet` | `terra` | `sonnet` | `agy_models["sonnet"]` |
| 4.6 | 要旨の検査 | `abstract` | `--as haiku` | `luna`(effort `low`) | `haiku` | `agy_models["haiku"]` |
| 5 | HTML 担当 | `html` | `--as sonnet` | `terra` | `sonnet` | `agy_models["sonnet"]` |

- 要旨の検査は「弱い読み手」で測る検査である。`claude` や `claude-cli` が使える環境では `haiku` を使い、`codex` では `luna`(effort `low`)で代える
- 批判的監査は、作者(論の設計役)とは別のモデル系統に置くのが要点である。`codex` では作者が Astra、監査が Sol、`claude-cli` では作者が Fable、監査が Opus になり、別のモデルという条件は保たれる。両方を同じモデルにしない。`agy` だけで回すときは `agy_models` で作者と監査を別のモデルにし、それでも同じ系統になることを付録 A に書く
- 読み替えた役は Web 検索をしない(雛形の規則どおり)。`--search` は付けない

## 3. 起動手順

指示の文は synthesis.md、writing.md、frameworks.md、output.md の雛形をそのまま使う。本体は雛形の `{dir}` などを埋めた全文を `synthesis/prompt_<name>.md` に書き、次の形で起動する。背景で起動し、終わるのを待つ(待ち方は SKILL.md の「ハーネスごとの操作」)。なお、`scripts/codex_role.py` は `--backend codex` を足して `role.py` を呼ぶ互換の入口として残る。

```bash
cd {skill}
python3 scripts/role.py "$DIR" design "$DIR/synthesis/prompt_design.md" --as fable --timeout-min 60
```

同じ文脈に続けて頼むときは、続きの指示だけを書いたファイルを渡し、`--resume-from` に前の役の name を付ける。

```bash
python3 scripts/role.py "$DIR" revise "$DIR/synthesis/prompt_revise.md" --as fable --resume-from design --timeout-min 60
```

`--resume-from` は `roles/<前の name>/` からセッションの id(`codex` は `thread_id`、`claude-cli` は `session_id`、`agy` は `conversation_id`)を読み、同じハーネスで再開する。ハーネスが前の役と違えばエラーで止まる。続きの記録は新しい `roles/<name>/` に残り、`resumed_from` にもとの name とセッションの id が書かれる。

終わると `roles/<name>/status` に 1 行(`ok` / `stalled` / `timeout` / `exit <code>` / `error: <文>`)と終了時刻が書かれる。完了通知が無いハーネス(Codex、Antigravity CLI)では、このファイルの出現で完了を待つ。

所要の目安(推定、未計測): 論の設計 20〜60 分、改訂 15〜40 分、執筆の本文 20〜50 分。`--timeout-min` はこれより長めに置く。

## 4. Agent ツールで回すときとの違い

- 報告ファイルを直接書ける。Agent ツールのサブエージェントは report.md を書けないことがあり、そのときは本文を返答で返し、本体が保存する。`role.py` で起動した役は作業場所に書き込めるので、執筆役は report.md を自分で書く。雛形の「書き込みは〜だけにする」の範囲はそのまま守らせる
- 返答の最終メッセージは `roles/<name>/final.txt` にあり、`role.py` が末尾の 3 行を標準出力に出す。本体は final.txt と、書かれたファイルを読む
- 推論の要約、ツールの呼び出しと出力、トークン数は `roles/<name>/trajectory.md` と `trajectory.jsonl` に自動で記録される(Agent ツールで起動した役は、終わったあとに `trajectory.py claude-agent` で取り込む)
- 利用枠と費用は起動先のハーネスに従う(`codex` は ChatGPT サブスク枠、`claude-cli` は Claude の利用枠、`agy` は Antigravity の利用枠またはゲートウェイの従量課金)。トークンと費用は `trajectories/index.tsv` の `roles/` の行で数える
- Astra など別モデルで回した論の設計の質は、Fable で回したものと並べて確かめていない。初めて使うときは、同じ題材を Fable でも回して比べ、付録 A に結果を書く

## 5. docs/agents.md の書き方

どのハーネスで回した役も同じ表に 1 行ずつ書く。`role.py` で回した役は、モデルの列に解決後のモデル(`roles/<name>/model` と標準出力の `model=` に残る)とハーネス名を書き、「`<ハーネス>:<解決後のモデル>`(Fable の役)」の形で元の役を添える。

Agent ツールで起動した役は、返された agent の id と出力のパスを書き、終わったら `python3 scripts/trajectory.py claude-agent "$DIR" <name> <agent の id>` を実行して記録を `roles/<name>/` に取り込む。
