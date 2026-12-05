# grove-deep-research

AI コーディングハーネスやエージェントアプリから使うディープリサーチのスキル 2 本を収めている。

- grove-insight：問いの木を深く伸ばし、集めた事実を一度抽象化してから一本の論に組み直す。1〜2 時間かけて、ふつうの検索では出ない資料と、理論に裏付けられた洞察を得るときに使う。
- grove-search：答えが埋まっている場所を逆算して探索ルートを立て、検索役を良い検索エンジンとして走らせ、数周で掘り直す。集めた資料はふつうにまとめる。一次資料つきの値や一覧、現状の情報やニュースを短時間で集めて整理するときに使う。

正式な対応範囲は、本体が Claude Code、Codex、Antigravity CLI、Muse、Microsoft 365 Copilot(以下「Copilot」)、ChatGPT(Pro モード)、Grok Bot の 7 つ、grove-insight の検索役(子)が Codex、Claude Code、Antigravity CLI の 3 つである。

## 2 本の違い

| | grove-insight | grove-search |
|---|---|---|
| 向く依頼 | 仕組みの説明、判断材料、新しい命題。「なぜ」に答える | 値の表、一覧、手法と根拠、現状やニュースのまとめ。「何が、どこに」に答える |
| 探索の単位 | 問いのノード。CLI 版はスケジューラが Thompson sampling で次の 1 本を選び木を深さ 6 程度まで伸ばす。単一エージェント版は本体が周ごとに深さ 3 まで、ChatGPT の Pro モード版は深さ 4 まで選ぶ | 探索ルート。本体が周ごとに立て直す |
| 既定の規模(CLI 版) | 検索役 100 本、同時 8 本、探索 120 分。組み立てと執筆は別に 60〜90 分 | 最大 3 周、1 周に検索役 6 本まで(並列) |
| 既定の規模(ChatGPT の Pro モード版) | 第 1 層 4〜6 本、4 周、1 周 6 本まで(並列)、計 20〜24 本前後、木の深さ 4 まで(「軽く」は 2 周、「徹底的に」は 6 周) | 最大 3 周、1 周にエージェント 6 本まで(並列) |
| 既定の規模(単一エージェント版) | 第 1 層 3〜4 本、3 周、1 周 3 本まで、計 10 本前後、木の深さ 3 まで(「軽く」は 2 周、「徹底的に」は 5 周) | 最大 3 周、1 周に探索ルート 6 本まで(1 本ずつ順に調べる) |
| 検索役(CLI 版) | 既定は Codex の最新の Luna(effort high)→ 無ければ `claude-cli`(Haiku)。`agy` は指示があるときだけ。Claude Code 本体では Agent ツール(`claude`)も可 | 既定は Codex の Luna → 使えなければ最新の Claude Haiku(Claude Code 本体は Agent ツール、他は `claude -p`)。`agy` は指示があるときだけ |
| 検索役(ChatGPT の Pro モード版) | Pro モードの並列のエージェント(1 本の問いを 1 エージェント) | Pro モードの並列のエージェント(探索ルート 1 本を 1 エージェント) |
| 検索役(単一エージェント版) | 分けない(本体が 1 本ずつ順に調べる) | 分けない(本体が 1 本ずつ順に調べる) |
| 集めた後の処理 | 出典系統つきの事実の台帳、インサイトの木、理論の地図、前提の台帳を作り、Fable の役が論を設計し、Opus の役が反証する立場で監査する | 本体が主要な値を一次資料と照らし合わせ、台帳にまとめる |
| 成果物 | `report.md` と `report.html`(求められれば PDF。単一エージェント版は主に `report.md`) | `report.md` |
| 作業場所 | `~/research/grove-insight/<slug>/`(CLI 版) | `~/research/grove-search/<slug>/`(CLI 版) |

規模の数字は各 SKILL.md の既定値である。grove-insight は「軽く」「徹底的に」「N 周」「サブエージェント N 本」などの言葉に応じて規模を変える。

## 対応するハーネス

| 本体 | 検索役・判定役(`worker`) | 役(`role_backend`) | 記録の統合 |
|---|---|---|---|
| Claude Code | `codex`(既定)→ 無ければ `claude-cli`。`agy` は指示があれば。`claude`(Agent ツール、pick / ingest) | `claude`(Agent ツール、既定)、`claude-cli`、`codex`、`agy` | あり |
| Codex | `codex`(既定)→ 無ければ `claude-cli`。`agy` は指示があれば | `claude-cli`(既定、使えなければ `codex`)、`codex`、`agy` | あり |
| Antigravity CLI | `codex`(既定)→ 無ければ `claude-cli`。`agy` は指示があれば | `claude-cli`(既定、使えなければ `codex`)、`codex`、`agy` | あり |
| Muse | 分けない(同じエージェントが調べる) | 分けない | なし |
| Microsoft 365 Copilot | 分けない(同じエージェントが調べる) | 分けない | なし |
| ChatGPT(Pro モード) | 並列のエージェント(検索役は 1 本の問いを 1 エージェント、判定役は周ごとに 1 エージェント) | 監査役、読者役、要旨の検査を別のエージェントに。ほかは本体 | なし |
| Grok Bot | 分けない(同じエージェントが調べる) | 分けない | なし |

Muse、Copilot、Grok Bot は単一エージェント版である。サブエージェントを分けず同じエージェントが全工程を順に行い、スクリプトは使わない。ChatGPT の Pro モード版もスクリプトは使わず、検索と、判定、監査、読者役、要旨の検査を Pro モードの並列のエージェントに任せる。並列のエージェントが使えないときは単一エージェント版と同じ手順で進める。

CLI 版の検索役は、Codex が使えれば `codex`(Luna)、使えなければ Claude Code(`claude-cli`、grove-search の Claude Code 本体は Agent ツールの Haiku)を選び、`agy` はユーザーの指示があるときだけ使う。

## 構成

```
claude-code/
  grove-insight/        本体 Claude Code。scripts/ と references/ の正本
    SKILL.md            手順の本体
    references/         tree.md explorer.md frameworks.md synthesis.md writing.md output.md thinking.md roles.md
    scripts/            grove.py backends.py role.py codex_role.py trajectory.py models.py と検査・集計のスクリプト
  grove-search/         SKILL.md、references/worker.md
codex/
  grove-insight/        SKILL.md(Codex 本体用)。references と scripts は claude-code/grove-insight への相対シンボリックリンク
  grove-search/         SKILL.md、references/worker.md
antigravity/
  grove-insight/        SKILL.md(agy 本体用)。references と scripts は同じく相対シンボリックリンク
  grove-search/         SKILL.md、references/worker.md
muse/
  grove-insight/        SKILL.md、references/(briefs.md、report.md。単一エージェント版)
  grove-search/         SKILL.md、references/agent-brief.md(単一エージェント版)
copilot/
  grove-insight/        SKILL.md、references/(briefs.md、report.md。単一エージェント版)
  grove-search/         SKILL.md、references/agent-brief.md(単一エージェント版)
chatgpt/
  grove-insight/        SKILL.md、references/(briefs.md、report.md。ChatGPT の Pro モードの並列のエージェントを使う版)
  grove-search/         SKILL.md、references/agent-brief.md(同じく Pro モードの並列のエージェントを使う版)
grok/
  grove-insight/        SKILL.md、references/(briefs.md、report.md。Grok Bot 用の単一エージェント版)
  grove-search/         SKILL.md、references/agent-brief.md(単一エージェント版)
```

## 必要な環境

### 前提条件(これが無いと動かないもの)

- Claude Code / Codex / Antigravity CLI 本体の grove-insight：Python 3.9 以上(標準ライブラリだけで動く)、検索役に Codex CLI か Claude Code(`claude -p`)のどちらか(ログイン済み)。Codex 本体と Antigravity CLI 本体では `tmux`
- 同じ本体の grove-search：検索役に Codex CLI か Claude Code のどちらか(ログイン済み)。Codex を検索役にするときは `python3`(Luna の slug を調べる 1 行)。Codex 本体と Antigravity CLI 本体の手順は `timeout` を使う(macOS では Homebrew の coreutils)
- `agy` を検索役にするとき：Antigravity CLI にサインインしてあること
- Muse：Muse のアプリ(ファイルの添付と Web ブラウザの機能)
- Copilot：Microsoft 365 Copilot と、スキルを追加できること(Agent Builder か個人のスキル)、管理者設定で Web 検索が有効なこと
- ChatGPT：Pro モードを使えるプラン(Pro、Business、Enterprise)と Web 検索
- Grok Bot：Grok Bot を使えるプラン(X の検索を使うなら X の連携)

### 無くても動くが、あると工程が欠けないもの

- Chrome(`report.html` の点検と PDF の出力)
- macOS の `swift`(`cite_check.py`、`pdf_pages.py` の PDF 照合)
- 下の文章規範のスキル 3 本
- Codex(実験ノード X)

### 併用するスキル

grove-insight の執筆工程では、文章規範のスキル [yomiyasu](https://github.com/nanaism/yomiyasu)、[japanese-tech-writing-gen](https://github.com/foxn2000/japanese-tech-writing-gen)、[cognitive-rhythm-writing](https://gist.github.com/k16shikano/eb2929f13ed19c97188393d297be8432) を各ハーネスのスキル置き場から読む(Codex は無ければ `~/.claude/skills/` から読む)。3 本はこのリポジトリに含まないので、別に入れておく。

## 導入

CLI 版はフォルダ名を変えずにリンクする。`codex/grove-insight` と `antigravity/grove-insight` はリポジトリ内の相対シンボリックリンクで `claude-code/grove-insight` の `scripts/` と `references/` を参照するため、クローンしたリポジトリを消さない。

```bash
git clone https://github.com/foxn2000/grove-deep-research
cd grove-deep-research
```

Claude Code：

```bash
ln -s "$PWD/claude-code/grove-insight" ~/.claude/skills/grove-insight
ln -s "$PWD/claude-code/grove-search"  ~/.claude/skills/grove-search
```

Codex：

```bash
ln -s "$PWD/codex/grove-insight" ~/.codex/skills/grove-insight
ln -s "$PWD/codex/grove-search"  ~/.codex/skills/grove-search
```

Antigravity CLI：

```bash
mkdir -p ~/.gemini/config/skills
ln -s "$PWD/antigravity/grove-insight" ~/.gemini/config/skills/grove-insight
ln -s "$PWD/antigravity/grove-search"  ~/.gemini/config/skills/grove-search
```

- Muse：会話にファイルを添付して使う。grove-insight は `muse/grove-insight/` の `SKILL.md`、`references/briefs.md`、`references/report.md` の 3 ファイルを、grove-search は `muse/grove-search/` の `SKILL.md`、`references/agent-brief.md` の 2 ファイルを添付する。
- Copilot：`copilot/grove-insight` または `copilot/grove-search` を、`SKILL.md` がフォルダの根に来る形で ZIP にし、Agent Builder でエージェントにスキルとして追加する(Copilot Chat の個人のスキルとして追加してもよい)。
- ChatGPT：モデルの選択で Pro を選んで使う。Skills を使えるワークスペースでは、`chatgpt/grove-insight` または `chatgpt/grove-search` のフォルダ(`SKILL.md` と `references/`)を Skills のページからスキルとしてアップロードする。使えなければ、同じファイルを Projects のファイルに追加するか会話に添付し、「grove-insight の手順で〜を調べて」と伝える。
- Grok Bot：`grok/grove-insight` または `grok/grove-search` のファイルを Bot に添付(またはリポジトリの URL を渡)し、Bot のコンピューターの決まったフォルダに保存させる(毎回使うなら、その手順を読んでから始める流れを routine として保存させてよい)。

### OpenCode・DeepSeek Harness(dsh)・Pi など

これらは Claude Code 版を使う。OpenCode は `~/.claude/skills/` を Claude 互換で読む。dsh は `~/.dsh/skills/`、Pi は `~/.pi/agent/skills/` に `claude-code/` の版をリンクする。これらには Agent ツールが無いため、grove-insight の `config.json` で `role_backend` を `claude-cli` か `codex` にする(検索役は既定の `codex` のままでよい)。

## 使い方

ハーネスに依頼を伝えると、description に書いた発動語でスキルが選ばれる(Muse や Grok Bot など添付で使う版と、ChatGPT で Projects や添付で使う場合は「grove-insight の手順で〜を調べて」と伝える)。

- grove-insight：「木で深く調べて」「洞察まで出して」「理論的に」「思索モードで」「仮説を立てて検証まで」「100 周回して」「grove-insight」
- grove-search：「深く調べて」「ディープリサーチ」「最新の〇〇を全部洗って」「〇〇の最近の動きをまとめて」「〇〇の値を対象ごとに集めて」「/grove-search」

grove-insight は始める前に、検索役の本数、同時実行数、使うモデルと所要時間の見積もりを申告する(単一エージェント版と ChatGPT の Pro モード版は周数と本数を 1 行で伝える)。CLI 版で検索役が 200 本を超えるか、探索が 180 分を超える規模では、そこで止めて承認を求める。

探索が終わった後に追加の問いを足して続きを回す手順は、grove-insight の SKILL.md 6 節にある。

## grove-insight の流れ

1. 準備：日付、依頼の原文、根の問い、初期の仮説、素朴な問い(初学者が最初に聞く形の問い)を書き出す。Fable の役が理論の地図(理論の候補とそれぞれの予測)を作る
2. 第 1 層の問いを立てる：根の問いを第 1 層の問い 4〜8 本に分ける。直接、隣接、遠隔の問いと、初期の仮説を崩す問い、理論の原典を取る問いを混ぜる。答えによって仮説や理論が分かれる問いを優先する
3. 探索を実行する：`grove.py run` がスケジューラとして検索役を回す。検索役は答えと一緒に子の問いを持ち帰り、判定役が採点する。事実には最初に出した一次資料(出典系統)を付ける。節目ごとに統合役(Terra)が事実をインサイトの木に組み、本体が主要な事実を原文と照らし合わせて探索を制御する。探して無かった場所は次の検索役に渡し、反対の資料が少なければ反証の問いを足す
4. 組み立てる：枝ごとに証拠を束ね、Fable の役が「なぜ」の問いの連鎖で論を設計する。論証ステップごとに、採らなかった説明と退けた理由、依存する前提、支える事実の出典系統の数を書き、論証ステップどうしの数値を恒等式で突き合わせる。前提と対立説明は検索と実験で確かめ、Opus の役の監査を受けて Fable の役が直す。結論を覆しうる前提には、崩れたときの結論を添える
5. 書く：番号を知らなくても読める日本語で、要約、本文、注、付録の順に書く。機械検査、読者役の指摘、推敲、要旨の検査を通す
6. 出す：`report.md` と `report.html` を作る。HTML は本文を先に置き、エージェントの動作は末尾の付録にまとめる

単一エージェント版(Muse、Copilot、Grok Bot)では、この流れを 1 つのエージェントが順に行い、規模は既定で 3 周・計 10 本前後と小さくしている。ChatGPT の Pro モード版では、検索と、判定、検証の問い、監査、読者役、要旨の検査を並列のエージェントに任せ、残りを本体が行う。規模は既定で 4 周・計 20〜24 本前後である。

Claude Code、Codex、Antigravity CLI の子の実行記録(推論の要約、検索、ツールの出力、トークン数、費用)は、`scripts/trajectory.py` でノード・役ごとの `trajectory.md` と `trajectory.jsonl`、探索全体の `trajectories/index.tsv` に同じ形でまとめる(Claude Code の Agent ツールで起動した役は `trajectory.py claude-agent` で取り込む)。単一エージェント版と ChatGPT の Pro モード版には実行記録の統合は無い。

## ライセンス

MIT。[LICENSE](LICENSE) を参照。
