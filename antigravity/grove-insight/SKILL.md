---
name: grove-insight
description: Antigravity CLI(agy)から使うディープリサーチ。問いの木を深く伸ばし、集めた事実を一度抽象化してから一本の論に組み直す。検索役(既定は Codex の Luna)を「1 本の問いを受け持つ研究者」として並列に走らせ、答えと一緒に次の問いを持ち帰らせる。スケジューラが Marlin / AB-MCTS 風の Thompson sampling で「深めるか、広げるか」を選び、問い A → A' → A'' と木を深く伸ばす。事実は出典の系統(最初に出した一次資料)つきで共同の台帳に記録し、命題は観測・機構・原理の層を持つインサイトの木として構築する。素朴な問い(基本の量や概念を初学者の形で問うもの)と理論の地図を最初に立て、事実の統合は Codex の Terra、根幹の論の設計は Fable の役が行う。論は「なぜ」の問いの連鎖で組み、段ごとに採らなかった説明と退けた理由、依存する前提(通説の前提を含む)を書き、Opus の役が反証する立場で監査し、前提と対立説明を検索と実験で確かめてから Fable の役が直す。各子の実行記録(推論の要約、検索、ツールの出力、トークン数)は、Claude Code、Codex、Antigravity CLI のどれで動かしても同じ形で保存し、まとめる。報告書は番号を知らなくても読める日本語の文章で、要約、本文、注、付録の順に書き、エージェントの動作は末尾の付録にまとめる。図表入りの Markdown とインタラクティブな HTML(求められれば PDF)を作る。思索モードでは、仮説同士の突き合わせ、手元での軽い実験、新しい命題の着想と Elo の試合まで行う。1〜2 時間かけて、ふつうの検索では出ない資料と、理論に裏付けられた洞察を得たいときに使う。「木で深く調べて」「grove-insight」「熟考したリサーチ」「洞察まで出して」「思慮深く」「理解の深いレポート」「本質から」「理論的に」「思索モードで」「仮説を立てて検証まで」「◯周回して」「サブエージェント◯本で」等で発動する。1 回の検索で済む事実確認、短時間で浅く広く集めたいとき(grove-search)、知らない分野の全体像をつかむキャッチアップには使わない。
---

# grove-insight: 問いの木と抽象化によるディープリサーチ

このスキルは次の 6 点を軸にする。

1. 検索役は問いを持つ研究者である。1 本の問いに答えを出し、根拠と一緒に、答えを見て生まれた子の問いを持ち帰る
2. 木は深く伸びる。周という区切りは無い。空きが出るたびに、スケジューラが木の全体から次の 1 本を選ぶ。報酬の高い枝ほど深く掘られ、報酬の低い枝は自然に止まる(Marlin の基盤である AB-MCTS を問いの木に移した仕組み)
3. 集めた先で考える。事実は出典系統つきで共同の台帳に記録し、事実を束ねた命題でインサイトの木を構築する。探して無かった場所も台帳に残し、次の検索役に渡す
4. 一度抽象化してから組み直す。依頼を要素に分けて集めるだけでは、答えは「集めた情報の要約」で終わる。最初に素朴な問いと理論の地図を立て、命題に観測・機構・原理の層を付け、最後に事実を理論の水準で組み直す。そのうえで具体へ戻る。理論は予測を持つものだけを使い、予測を台帳で判定する
5. 報告書は単体で読める一本の論である。番号(F12、C3)を知らなくても読める日本語の文章で書く。出典は注に、エージェントの動作は末尾の付録に置く
6. なぜ、なぜ他ではないか、何を前提にしているかを欄として持つ。論は「なぜ」の問いの連鎖で組み、前の章の答えが次の章の問いを生む。中心の機構を 1 つ決めて章をまたいで使う。論証ステップごとに、採らなかった説明を最強の形で書いて退けた理由を示し、依存する前提を前提の台帳に書いて、崩れると結論が変わるものは検索と実験で確かめる

この版は Antigravity CLI(`agy`)を本体にして使う版である。`agy` を本体にした対話の流れは実機で確かめていない(2026-12 時点、未検証)。子としての `agy` の起動(判定役、`role.py`、`--resume-from` を含む)は 2026-12-04 に agy 1.5.24(Linux、OpenRouter のゲートウェイ経由)で確かめた。Claude Code 版との違いは、役(Fable、Opus、Sonnet、Haiku)を `scripts/role.py`(`role_backend` の既定は `claude-cli`)で起動すること、`grove.py run` と `role.py` を tmux で起動して 20 分上限の `until` ループで待つこと、シェルのコマンド承認と `permissions.allow` の提案、ページ取得を `curl` で行うこと、子を `agy` で回すときの認証の扱い、成果物を絶対パスで渡すことである。

役割の分担は次のとおり。

| 役 | 誰が | 仕事 |
|---|---|---|
| 本体 | Antigravity CLI 本体 | 問いの設計、素朴な問い、第 1 層の問い、探索制御、主要な事実の照合、骨格の決定、構成案 |
| スケジューラ | `scripts/grove.py` | 木の状態、選び方、起動と監視、台帳、報酬、節目 |
| 検索役 | Codex の Luna(effort high、Web 検索) | 1 本の問いに答え、子の問いを出す。kind で調査方針が変わる。kind T は理論の原典と予測を取る |
| 判定役 | Codex の Luna(effort high、検索なし) | 検索役の成果を採点し、子の問いの価値と重複を判定する |
| 理論の地図、論の設計役(根幹) | Claude Fable(`scripts/role.py --as fable`。`role_backend` 既定 `claude-cli`) | 素朴な問いに関わる理論の候補と予測を出す(準備)。最後に、証拠の束から問いの連鎖、論証ステップ、採らなかった説明、前提の台帳を設計し(3b)、検証と監査を受けて直し、骨格と構成案を書く(3d、4.0) |
| 統合役、証拠の束 | Codex の最新の Terra(effort high。`scripts/role.py`) | 節目ごとに事実をインサイトの木に組み、層を付け、予測を登録し、根拠の弱い箇所を確かめる問いを出す。最後に枝ごとの証拠を束ねる |
| 実験役 | Codex(`experiment_model`。既定は検索役と同じ。数理モデルを解くなら最新の Sol) | kind X。手元で計算・シミュレーションし、前提や予測を確かめる |
| 監査役、執筆役 | 最新の Claude Opus(`scripts/role.py --as opus`。`role_backend` 既定 `claude-cli`) | 論を反証する立場で、連鎖の切れ目、立っていない退け方、書かれていない前提を探す(3c)。report.md を書く |
| 読者役、推敲役、中立レビュー | 最新の Claude Sonnet(`scripts/role.py --as sonnet`。`role_backend` 既定 `claude-cli`) | 本文の読みにくさの指摘(読者役)、yomiyasu の規範による文の推敲(推敲役、読者役とは別の文脈)、HTML の点検 |
| 要旨の検査 | 最新の Claude Haiku(`scripts/role.py --as haiku`。`role_backend` 既定 `claude-cli`) | 冒頭だけを読んで主張を 3 文で言えるかを試す |

**ハーネスの切り替え**: 検索役は `config.json` の `worker` で決める。`codex` が既定で、使えなければ `claude-cli`(`claude -p`、既定は Haiku)にする。`agy` はユーザーの指示があるときだけ検索役に使い、既定の切り替え先にはしない(Codex も Claude Code も使えないときは、ユーザーに `agy` を検索役にしてよいかを尋ねる)。判定役は `judge_worker`(空なら `worker` と同じ)で別に指定できる。通常の使い方(Google アカウントのサインイン)では、`agy` は付属の `search_web` で検索できる。OpenRouter などのゲートウェイ経由で使うときだけ `search_web` が動かず(2026-12-04、agy 1.5.24 で実測)、検索役には使えない。ゲートウェイ経由の `agy` は判定役(`judge_worker`)と役(`role_backend` / `roles`)に使える(同実測)。役(Fable、Opus、Sonnet、Haiku)は `config.json` の `role_backend` を既定の `claude-cli`(`claude auth status` が通れば)に設定し、使えなければ `codex`、どちらも無ければ `agy`(`agy_models` で作者と監査を別のモデルにする)にする。`roles` で役ごとの上書きもできる。役はすべて `scripts/role.py` で起動し、同じ文脈の続きは `--resume-from` で再開する。手順と読み替えの表は [references/roles.md](references/roles.md) にある。

**実行記録**: `grove.py` と `role.py` が起動した子(Codex、`claude-cli`、`agy`)は、終わるたびに `scripts/trajectory.py` が自動で記録を作業場所の `trajectory/` に写し、同じ形の `trajectory.jsonl` と読める形の `trajectory.md` を書く。各役のハーネス・解決後のモデル・出力のパスは `docs/agents.md` に 1 行ずつ書く。探索の終わりに `trajectories/index.tsv`(作業場所ごとのハーネス、推論の要約の数、検索の回数、トークン、費用)を書く。書き直すときは `python3 scripts/trajectory.py export <dir>` を実行する。

## ハーネスごとの操作

共有の `references/` にある記号と操作は、Antigravity CLI では次のとおりに読む。

| 項目 | Antigravity CLI での操作 |
|---|---|
| `{skill}` | `~/.gemini/config/skills/grove-insight`(ワークスペースの `.agents/skills/grove-insight` に置いてもよい) |
| `{skills}` | `~/.gemini/config/skills` |
| 役の起動 | `scripts/role.py` を tmux の中で起動する。`role_backend` の既定は `claude-cli`、使えなければ `codex`、どちらも無ければ `agy`(`agy_models` で作者と監査を別のモデルにする) |
| 同じ文脈で続きを頼む | `scripts/role.py` に `--resume-from <前の name>` を付ける |
| コマンドの承認 | `agy` はシェルのコマンドに承認を求める。`python3`、`tmux`、`codex`、`claude` を毎回承認するか、ユーザーが `~/.gemini/antigravity-cli/settings.json` の `permissions.allow` に `command(python3)`、`command(tmux)`、`command(codex)`、`command(claude)` を足す(本体は設定を書き換えず、足す規則を提案する) |
| 長く走るプロセスの起動 | `grove.py run` と `role.py` は tmux の中で起動する(コマンドの待ち時間の上限が分からないため) |
| 背景の実行と待ち方 | `until` のループに 20 分の上限(`end=$((SECONDS+1200))`)を付けて節目・終了・上限まで待ち、上限に達したら繰り返す。役の完了は `roles/<name>/status` の出現で待つ |
| ページを開く | 承認を得て `curl` で取る(CLI のモデルには `read_url_content` が渡らない。2026-12-04、agy 1.5.24 で実測)。通常の使い方(Google アカウントのサインイン)では本体の `search_web` で検索できるが、OpenRouter などのゲートウェイ経由で使うときだけ `search_web` が動かない(同実測)。検索は検索役に任せる |
| 子を `agy` で回すときの認証 | ゲートウェイ経由(`AGY_LLM_GATEWAY_URL`、`AGY_LLM_GATEWAY_WIRE_PROTOCOL`、`AGY_LLM_GATEWAY_API_KEY`、`AGY_LLM_GATEWAY_TIER_PRO` など)なら、`grove.py` と `role.py` を起動するシェルに変数が入っていることを確かめる(`echo ${#AGY_LLM_GATEWAY_API_KEY}` が 0 でない)。通常の使い方(Google アカウントのサインイン)では `agy` は付属の `search_web` で検索できるが、OpenRouter などのゲートウェイ経由で使うときだけ `search_web` が動かず(2026-12-04、agy 1.5.24 で実測)、検索役には使えない。ゲートウェイ経由の `agy` は判定役(`judge_worker`)と役(`role_backend` / `roles`)に使える(同実測) |
| 成果物を渡す | 成果物の絶対パスを返答に書く |

**長く走るプロセスの起動**: コマンドの待ち時間の上限が分からないため、`grove.py run` と `role.py` は tmux の中で起動する。すでに動いている tmux サーバーから `tmux new-session -d` で作ったセッションは起動元のシェルの環境変数を引き継がないため、`$SHELL -ic '...'` で包んでシェルの設定ファイル(`~/.bashrc` や `~/.zshrc`)を読ませる(2026-12-04 実測。`-e` は API キーがコマンドの引数に載るので使わない)。子を `agy` のゲートウェイ経由で回すときは、`AGY_LLM_GATEWAY_*` の変数をシェルの設定ファイルに書いておき、`$DIR` は空白を含まないパスにする。

```bash
# grove.py run の起動
tmux new-session -d -s "grove-<slug>" "$SHELL -ic 'cd ~/.gemini/config/skills/grove-insight && python3 scripts/grove.py run $DIR > $DIR/grove.out 2>&1'"

# role.py の起動
mkdir -p "$DIR/roles"
tmux new-session -d -s "role-<name>" "$SHELL -ic 'cd ~/.gemini/config/skills/grove-insight && python3 scripts/role.py $DIR <name> $DIR/synthesis/prompt_<name>.md --as fable --timeout-min 60 > $DIR/roles/<name>.out 2>&1'"
```

**待ち方**: `until` のループに 20 分の上限(`end=$((SECONDS+1200))`)を付け、節目か終了か上限まで待つ呼び出しを繰り返す。役を待つ例は次のとおり(agy は pid の名前空間を分けないので、`roles/<name>/pid` があれば `kill -0` での生存確認を足してもよい)。

```bash
end=$((SECONDS+1200))
until [ -f "$DIR/roles/<name>/status" ] || [ "$SECONDS" -ge "$end" ]; do sleep 30; done
```

詳細は次のファイルにある。必要になった時点で読む。

- [references/tree.md](references/tree.md): 作業場所、config、ノード、選び方、探索制御、台帳、報酬、節目、grove.py の使い方
- [references/explorer.md](references/explorer.md): 検索役と判定役の調査方針と指示
- [references/frameworks.md](references/frameworks.md): 素朴な問い、理論の地図、予測の登録と判定、抽象化の失敗と防ぎ方
- [references/synthesis.md](references/synthesis.md): 台帳の層、節目の統合、最後の組み立て(証拠の束、論の設計、検証と監査、改訂と骨格、照合)
- [references/writing.md](references/writing.md): 報告書の型、番号と出典の扱い、文章の規範、執筆の工程
- [references/output.md](references/output.md): report.md、report.html、PDF の形式
- [references/thinking.md](references/thinking.md): 思索モード
- [references/roles.md](references/roles.md): 役を動かすハーネスの切り替え(`role_backend`、`roles`、`scripts/role.py`)

## 0. 開始前の準備

1. 日付を取る(`date '+%F %H:%M %Z'`)。取った日付は指示と判断の全部に入れる
2. 指示を保存する。作業場所 `~/research/grove-insight/<slug>/` を作り、`docs/instructions.md` にユーザーの原文と目的・終了条件・許可を書く。途中で追加された指示も原文で足す
3. 問いを `brief.md` に書き出す。内容は次のとおり
   - 根の問い(ユーザーの言葉のまま)と、その背景にある意図
   - 答えの形: 判断材料 / 仕組みの説明 / 値の表 / 一覧 / 新しい命題
   - 対象期間: 指定が無ければ直近 12 か月。「最新」なら直近 6 か月を厚くする
   - 成功の条件: どの主張にどんな根拠が付けば答えたことになるか
   - 初期の仮説: 本体が今の時点で予想する答えを 2〜4 個と、それぞれ何が見つかれば崩れるかを書く。調査はこれらを確かめ、崩すために使う
   - 素朴な問い: 根の問いに出てくる基本の概念と量を、初学者が最初に聞く形で 6 つの型(基本の単位、保存則と恒等式、主体と目的、時間の構造、均衡と増幅、類型と歴史)から 4〜7 個作る(frameworks.md)
   - 機構の仮説: 初期の仮説の背後にある機構を理論の名前で 2〜4 個挙げる。各仮説には、正しければ観測されることを 2 個、崩れる観測を 1 個添える
4. 理論の地図を作る。Fable の役(`scripts/role.py --as fable`)を 1 体起動する。入力は brief.md と依頼の原文で、出力は `ledger/frameworks.json` の初版(理論の候補 6〜12 個、各理論の予測つき、`記憶由来・未確認`)とする。指示の雛形は frameworks.md にある。本体はこの中から、T ノードで確かめる理論を選ぶ
5. モードと予算を決める。`$DIR/config.json` を tree.md 2 節の例にならって書く。`role_backend` は `claude-cli`(使えなければ `codex`、どちらも無ければ `agy`)にする。`question`、`today`、`period` は必須で、`question` が空なら `grove.py init` はエラーで止まる。ユーザーの言葉は次のように写す
   - 「N 周」→ `runs = N`(1 周 = 検索役 1 本の掘り)。「サブエージェント N 本」「N 並列」→ `concurrency = N`。「エージェント N 体まで」は検索役の本数の上限として読む
   - 指定が無ければ runs 100、concurrency 8、wall 120 分にする。「軽く」なら runs 30 / concurrency 6、「徹底的に」なら runs 200 / concurrency 12 / wall 180 にする
   - `checkpoint_every` は節目が 6〜8 回になるように決める(`runs / 7` を目安に 10 以上)。節目が多すぎると、統合役の 1 回の処理が次の節目までに終わらず、統合が追いつかない
   - `wall_minutes` は探索(`grove.py run`)だけの上限で、組み立てと執筆の時間は含まない。組み立て以降に 60〜90 分かかる
   - 思索モードの言葉があれば `mode: "think"` にする(thinking.md)
   - 「思慮深く」「理解の深い」「洞察」「本質」「理論的に」は、深さの工程を厚くする指示として読む。予算(runs)を増やすだけで済ませない。T ノードを 3〜4 本にし、論の設計(synthesis.md 3b)を Fable の effort 高めで回し、前提と予測の検証(3c)を省かない
   - 依頼が数理モデルの構築や理論価格の導出を求めるときは、`experiment_model` を `sol`、`experiment_effort` を `high` にし、X ノードで計算させる
6. 検索役と役のハーネスを確かめる(explorer.md 1 節、roles.md 1 節)。Codex が使えなければ検索役を `claude-cli`(`claude -p`、既定は Haiku)に切り替える。`agy` はユーザーの指示があるときだけ使い、Codex も Claude Code も使えないときは、ユーザーに `agy` を検索役にしてよいかを尋ねる
7. 予算を申告する。例: 「検索役 Luna(high)を最大 100 本・同時 8 本、統合と証拠の束に Terra(high)を節目ごとと枝ごと(ChatGPT サブスク枠)。理論の地図・論の設計・改訂と骨格・構成案に Fable を 2〜3 体、批判的監査と執筆に Opus 2 体、推敲と点検に Sonnet 2 体、要旨の検査に Haiku 1 体(`claude-cli` で回すため Claude の利用枠)。目安 2.5〜3 時間」。起動時に `python3 scripts/models.py luna terra sol astra` でモデル系統名の解決結果を確かめ、記録には解決後の slug を書く。ユーザーの承認が要る規模(runs 200 超、wall 180 分超)なら、ここで止めて確かめる

## 1. 第 1 層の問いの設計

根の問いを、答えに必要な部分の問い 4〜8 本に分ける。この分け方が木の質を決める。

各問いについて、次の欄を書く(tree.md 3 節のフィールド)。

| 欄 | 書くこと |
|---|---|
| question | 答えの形が分かる問い。「〜について調べる」にしない |
| why | この答えが根の問いの答えをどう変えるか |
| where | 答えやヒントが埋まっている場所の仮説。誰が最初に書くか、どの文書のどの節か、何を競っている場か、誰が困って測っているか |
| entry | 日付順に並ぶ一覧、記録の場、一次資料の置き場 |
| terms | 界隈での呼び名、略語、論文での言い回し。英語と日本語 |
| expect | 何が分かれば何が決まるか。答えによってどの初期の仮説、機構の仮説、理論が分かれるか |

分け方の決まりは次のとおり。

- 直接・隣接・遠隔を混ぜる。直接(問いそのもの)だけで埋めない。隣接(同じ仕組みの別の場)、遠隔(別分野の似た構造、反対の立場、批判と再現の報告)を最低 1 本ずつ入れる。同じ調査方針の検索役を並べても、4 体前後で頭打ちになる
- 初期の仮説を崩す問いを 1 本入れる
- 仮説を分ける問いを優先する。第 1 層の Q の半分以上は、expect に分ける相手(初期の仮説の組、機構の仮説、理論の組)を名指しする。どの仮説が正しくても同じ答えが返る問いは、網羅に要るものだけにする。分ける相手を名指しした問いには prior を 0.1 高く付ける
- 枠組みの問い(kind T)を 2〜4 本入れる。1 本が 1 つの素朴な問いと、それに関わる理論 2〜4 個を受け持つ。原典かサーベイを開き、中心の命題、この対象での予測、当てはまらない条件を取らせる(frameworks.md、explorer.md)。T は期間の制限を受けない
- 依頼の要素(依頼文に並ぶ個別の項目)は網羅のために第 1 層に置いてよい。ただし、論の形はこの分け方では決めない。論の形は組み立ての工程で機構から組み直す(synthesis.md 3b)
- 具体的な固有名を書いてよいのは、ユーザーが挙げたものと、出典つきで確かめたものだけである。記憶にある名前は「記憶由来・未確認」と付けて、存在と日付を確かめさせる

`python3 scripts/grove.py init <dir>` で木と台帳を作り、`steer.jsonl` に `{"op":"add","parent":"ROOT",...}` の形で書く。1 行ずつ足すなら `grove.py add-root <dir> '<json>'` が使える(tree.md 11 節)。

## 2. 探索の実行と節目での制御

tmux の中で起動する(`$DIR` は空白を含まないパスにする)。

```bash
tmux new-session -d -s "grove-<slug>" "$SHELL -ic 'cd ~/.gemini/config/skills/grove-insight && python3 scripts/grove.py run $DIR > $DIR/grove.out 2>&1'"
```

起動から 2 分以内に `status.md` の「走っている検索役」が増え、`nodes/*/events.jsonl` が伸びていることを確かめる。伸びていなければ `grove.log` を読んで直す。

待つときは、20 分の上限(`end=$((SECONDS+1200))`)を付けた `until` のループで、節目か終了か上限まで待つ。上限で戻ったら `status.md` を確かめてループを繰り返す。K は次に待つ節目の番号で、節目を 1 つ処理するたびに 1 ずつ進める(1, 2, 3, ...)。

```bash
K=1; end=$((SECONDS+1200))
until [ -f "$DIR/ckpt/$K.md" ] || grep -q FINISHED "$DIR/status.md" 2>/dev/null || ! tmux has-session -t "grove-<slug>" 2>/dev/null || [ "$SECONDS" -ge "$end" ]; do sleep 60; done
```

節目ごとに次を行う(synthesis.md 2 節)。

1. `ckpt/<k>.md` を読み、ユーザーに 2〜4 行で現在値を伝える(消化 / 予算、木の深さ、出典数、ETA、次の判断)。区間の事実の向き(支持、反対、文脈)も見る。支持と反対が合わせて 10 件以上あり、反対が 1 割に満たなければ、ckpt に知らせが出る。そのときは 5 で H と C を優先して選ぶ
2. 統合役(Terra、`scripts/role.py`)を tmux で起動し、インサイトの木を更新させる。スケジューラは止めない。統合役が前の節目の処理中なら、終わり次第、最新の節目でまとめて統合する
3. 統合役は命題に層(観測 / 機構 / 原理)を付け、原理には予測を登録し、説明できない観測を記録する。T ノードの結果(`ledger/frames.jsonl`)を `ledger/frameworks.json` に取り込む。探して無かった場所を `deadends` に書く。grove.py はそれを語の近い検索役の指示に渡す
4. 統合役が論の中核に置いた未照合の事実 3〜5 件を、本体が承認を得て `curl` で原文を取得して照らし(CLI のモデルには `read_url_content` が渡らない。通常のサインインでは本体の `search_web` が使えるが、ゲートウェイ経由では動かない)、`grove.py mark` でマークを付ける
5. 統合役の提案から 6 件以内を選んで `steer.jsonl` に足す。根の問いから外れた枝は `prune` する
6. 思索モードで予算の 50% を過ぎていれば、着想・審査・試合・検証を 1 回回す(thinking.md)

**本体が足すノードの parent**: F と V は `"parent": "ROOT"` にする。T も ROOT にする。H / C / D / X は関係する既存のノード(反証したい答えを出したノード、食い違いを拾ったノードなど)を parent にしてよい。予測を確かめる H(`pid` つき)は、その理論の T ノードを parent にする。本体が steer の add で足したノードは `max_depth` の制限を受けない(深さは親 + 1 で記録する)。

ユーザーが途中で観点を足したら、`docs/instructions.md` に原文で足し、その観点の Q を足す。あわせて、その観点に関わる素朴な問いと理論を 1〜2 個 frameworks.json に足し、T を 1 本足す。

**鮮度**: 予算の 75% を消化したら(status.md と ckpt に知らせが出る)、集めた出典のうち最も新しい公開日を基準日にして、kind F のノードを 2〜3 本、parent を ROOT、prior を 0.95 にして足す(prior が低いと予算切れまで選ばれない)。F を足すときは、先に `budget` で runs を F の本数ぶん増やす。日付順の場で基準日より後に出たものを探させる。最新の出典が今日から 6 か月以上前なら、報告書の要約に「列挙が古い可能性」と書く。

**終了条件**: grove.py が予算・時間・候補切れで止まる(tree.md 10 節)。本体は、brief.md の成功の条件が全部満たされ、直近 2 回の節目で信念の更新が無く、新しい出典の割合が 15% を切ったら、`drain` で早めに止めてよい。止めた理由は付録 A に書く。

## 3. 論の組み立て

synthesis.md 3 節の順に進める。

1. 3a 証拠の束と最後の統合(Terra): 枝ごとに並列で `synthesis/briefs/` を書き、最後の 1 体が台帳を仕上げる
2. 3b 論の設計(Fable、1 体): 問いの連鎖と中心の機構、素朴な問いへの答え、理論の適用表、一本の論(各論証ステップ 9 行: なぜの問い → 理論 → 予測 → 台帳での確認 → 反対の観測 → 採らなかった説明 → 依存する前提 → 具体へ戻る → 元の木との対応)、数値の突き合わせ、前提の台帳を `synthesis/reframe.md` に、検証の問いを `synthesis/tests.jsonl` に書く。台帳での確認は独立した出典系統(最初に出した一次資料)の数で重みを付ける
3. 3c 検証と批判的監査(並列): tests.jsonl の H(前提と対立説明、予測)と X(実験)を grove.py で回す。Opus が論を反証する立場で読む(`reframe_audit.md`)。監査は数値の整合(恒等式で値どうしが矛盾しないか)も見る。`abstract_check.py` が 9 行、前提の台帳、問いの連鎖を検査する
4. 3d 改訂と骨格(3b と同じ Fable): 指摘と検証の結果を踏まえて直し、`spine.md` を書く。結論を覆しうる前提ごとに、崩れたときの結論を 1 文で書く
5. 3e 本体の確認と骨格の照合: thesis、問いの連鎖、論拠ごとの採らなかった説明と前提、依頼の項目が漏れていないかを確かめたうえで、`cite_check.py` → V ノード → 骨格の修正の順に進める

## 4. 報告書の執筆

writing.md の工程に従う。要点は次のとおり。

1. 構成案 `synthesis/outline.md`(3b の Fable に続けて頼む): 題(結論を含む平叙文)、一文の答え、章立て(章 = 読者の「なぜ」の問い。各章に採らなかった説明、置いた前提、次の問い)、用語の対訳表、依頼の項目 → 章の表を書く
2. 要約を先に書く。チャットで「要するに」と聞かれたときの答えと同じ中身にする
3. 本文を書く。番号(F/S/I/C/R)は本文に出さず、出典は注 `[n]` にする。`synthesis/footnotes.json` を書く
4. 機械検査: `prose_check.py`、`footnotes.py build` と `check`、`claims_diff.py` を実行する
5. 読者役(Sonnet)の指摘を受けて直す(2 回まで)。そのあと推敲役(Sonnet、別の文脈)が yomiyasu の規範で文を整え、`yomiyasu_check.py` で数値と注が動いていないことを確かめる
6. 要旨の検査(Haiku): 要約だけを読ませ、主張を 3 文で書かせる。spine.md の thesis とずれていれば要約を直す

## 5. 成果物の出力

output.md に従って `report.md` と `report.html` を作る。HTML は本文を先に置き、エージェントの動作(問いの木、調査の流れ、規模、論理の地図、出典、事実)は末尾の付録にまとめる。HTML 担当と中立レビューの反復(2 回まで)のあと、本体がスクリーンショットで確かめる。PDF は求められたときに作る。

ユーザーへの返答は報告書の要約と同じ型で書く(問い、答えの 1 文、手がかり 3〜5 本、次に見るもの)。規模の数字は最後に 1 行で添え、成果物の絶対パスを返答に書く。Artifact として公開せず、push もしない。

## 6. その後の会話と再開

以降の質問には `report.md`、台帳、インサイトの木、`reframe.md` を根拠に答える。資料に無いことを記憶で補うときはそう書く。台帳で答えられない疑問は、問いのノードを `steer.jsonl` に足して `grove.py run` を短く回す(木と台帳は続きから伸びる)。

探索が終わった後(`FINISHED`)に run を再開する手順は次のとおり。

1. `steer.jsonl` に `{"op":"budget","runs":<今の消化数 + 足す本数>}` を書く(消化数は `status.md` の「消化 / 予算」)
2. 経過時間が `wall_minutes` に達して終わっていたら、`{"op":"wall","minutes":<今の経過 + 足す分>}` も書く
3. 足すノードを add し、2 節と同じ形で `grove.py run` を起動する。前回の drain / stop は run の起動で自動で解除され、status.md の FINISHED 行も消える

## 費用と時間の目安

実測に基づく目安は次のとおり。

- 検索役 1 本: 入力 約 90〜95 万トークン(キャッシュ 約 9 割)、出力 約 8,000。判定役 1 回: 入力 約 6 万
- 探索の進み: 同時 12 本で 1 時間に 200〜280 本。木の最大深さは 6 前後になる
- 組み立てから出力まで: 60〜90 分

推定の目安は次のとおり(計測していない)。

- 理論の地図、論の設計、前提と予測の検証、執筆の推敲と検査で、組み立て以降に 40〜60 分かかる
- Claude 側は Fable 3〜4 回(地図、設計、改訂と骨格、構成案)、Opus 2 体(監査、執筆)、Sonnet 2〜3 体、Haiku 1 体。Codex 側の T と予測の H は runs の内数で、全体の数 % にとどまる
- 思索モードでは、予算の 50% を過ぎた後の節目ごとに着想 1 回とメタ審査 1 回が加わる。試合の判定は 1 周 8〜16 回(thinking.md 8 節)

終わったら実績(検索役の本数、トークン、所要時間、各役の起動数)を報告する。トークンと費用は `trajectories/index.tsv` と `grove.py status` に出る。
