# grove-deep-research

AI コーディングハーネスから使うディープリサーチのスキル 2 本を収める。

- **grove-insight**：問いの木を深く伸ばし、集めた事実を一度抽象化してから一本の論に組み直す。1〜2 時間かけて、ふつうの検索では出ない資料と、理論に裏付けられた洞察を得るときに使う。Claude Code 用。
- **grove-search**：答えが埋まっている場所を逆算して掘り筋を立て、検索役を良い検索エンジンとして並列に走らせ、数周で掘り直す。集めた資料はふつうにまとめる。一次資料つきの値や一覧、現状の情報やニュースを短時間で集めて整理するときに使う。Claude Code、Codex、ChatGPT 用。

## 2 本の違い

| | grove-insight | grove-search |
|---|---|---|
| 向く依頼 | 仕組みの説明、判断材料、新しい命題。「なぜ」に答える | 値の表、一覧、手法と根拠、現状やニュースのまとめ。「何が、どこに」に答える |
| 探索の単位 | 問いのノード。スケジューラが Thompson sampling で次の 1 本を選び、木を深さ 6 程度まで伸ばす | 掘り筋。本体が周ごとに立て直す |
| 既定の規模 | 検索役 100 本、同時 8 本、探索 120 分。組み立てと執筆に別に 60〜90 分 | 最大 3 周、1 周に検索役 6 本まで |
| 検索役 | Codex の GPT シリーズの最新の Luna(effort high) | Codex の Luna。使えなければ最新の Claude Haiku |
| 集めた後の処理 | 出典の系統つきの事実の台帳、インサイトの木、理論の地図、前提の台帳を作り、最新の Claude Fable が論を設計し、最新の Claude Opus が倒すつもりで監査する | 本体が要の値を一次資料と照らし、台帳にまとめる |
| 成果物 | `report.md` と `report.html`(求められれば PDF) | `report.md` |
| 作業場所 | `~/research/grove-insight/<slug>/` | `~/research/grove-search/<slug>/` |

規模の数字は各 SKILL.md の既定値である。grove-insight は「軽く」「徹底的に」「N 周」「サブエージェント N 本」などの言葉で規模を変える。

## 構成

```
claude-code/
  grove-insight/
    SKILL.md            手順の本体
    references/         木と台帳、検索役、理論の地図、組み立て、執筆、成果物、思索モード、Codex への役の移し替え
    scripts/            grove.py(スケジューラ)と、検査や集計のスクリプト 12 本
  grove-search/
    SKILL.md
    references/worker.md  検索役の判定、起動、指示の雛形
codex/
  grove-search/          Codex を本体にして回す版
chatgpt/
  grove-search/          ChatGPT の Pro モードの並列エージェントで回す版
```

## 必要なもの

### grove-insight

- Claude Code。サブエージェントとして Fable、Opus、最新の Claude Sonnet、Haiku を起動する。model 引数は `haiku` などの別名で渡し、最新版を指す
- Codex CLI にログイン済みで、Luna と GPT シリーズの最新の Terra を使えること。数理モデルを解く実験役には GPT シリーズの最新の Sol を使う。モデルの設定値は系統名(`luna` など)で書き、実行時に `scripts/models.py` が最新版の slug に解決する
- Python 3。スクリプトは標準ライブラリだけで動く
- PDF を読む処理(`cite_check.py`、`pdf_pages.py`)は macOS の swift を使う
- 執筆の段で、文章規範のスキル yomiyasu、japanese-tech-writing-gen、cognitive-rhythm-writing を `~/.claude/skills/` から読む。この 3 本はこのリポジトリに含まない

Codex が使えない環境では、`config.json` の `worker` を `claude` にして検索役を Haiku で回す(`references/explorer.md` 1 節)。Claude の役を Codex に移すモード(`role_backend: "codex"`)もある(`references/codex_roles.md`)。

### grove-search

- Claude Code 版：Codex CLI(Luna)か、Haiku のサブエージェント
- Codex 版：別プロセスの `codex exec`(Luna)か `claude -p --model haiku`
- ChatGPT 版：Pro モードの並列エージェント

## 導入

grove-insight の手順は `~/.claude/skills/grove-insight` に置かれている前提でスクリプトを呼ぶ。フォルダ名を変えずにリンクする。

```bash
git clone https://github.com/foxn2000/grove-deep-research
cd grove-deep-research

# Claude Code
ln -s "$PWD/claude-code/grove-insight" ~/.claude/skills/grove-insight
ln -s "$PWD/claude-code/grove-search"   ~/.claude/skills/grove-search

# Codex
ln -s "$PWD/codex/grove-search" ~/.codex/skills/grove-search
```

ChatGPT 版は `chatgpt/grove-search` をフォルダのまま、または zip にしてスキルとしてアップロードする。

## 使い方

ハーネスに依頼の言葉で頼むと、description に書いた発動語でスキルが選ばれる。

- grove-insight：「木で深く調べて」「洞察まで出して」「理論的に」「思索モードで」「仮説を立てて検証まで」「100 周回して」「grove-insight」
- grove-search：「深く調べて」「ディープリサーチ」「最新の〇〇を全部洗って」「〇〇の最近の動きをまとめて」「〇〇の値を対象ごとに集めて」「/grove-search」

grove-insight は始める前に、検索役の本数、同時実行数、使うモデルと所要時間の見積もりを申告する。検索役が 200 本を超えるか、探索が 180 分を超える規模では、そこで止めて承認を求める。

探索が終わった後に追加の問いを足して続きを回す手順は、grove-insight の SKILL.md 6 節にある。

## grove-insight の流れ

1. **準備**：日付、依頼の原文、根の問い、初期の仮説、素朴な問い(初学者が最初に聞く形の問い)を書き出す。Fable が理論の地図(理論の候補と、それぞれの予測)を作る
2. **植える**：根の問いを第 1 層の問い 4〜8 本に分ける。直接、隣接、遠隔の問いと、初期の仮説を崩す問い、理論の原典を取る問いを混ぜる。答えによって仮説や理論が分かれる問いを優先する
3. **育てる**：`grove.py run` がスケジューラとして検索役を回す。検索役は答えと一緒に子の問いを持ち帰り、判定役が採点する。事実には、最初に出した一次資料(系統)を付ける。節目ごとに統合役(Terra)が事実をインサイトの木に組み、本体が要の事実を原文と照らして舵を切る。探して無かった場所は次の検索役に渡し、反対の資料が少なければ反証の問いを足す
4. **組み立てる**：枝ごとに証拠を束ね、Fable が「なぜ」の問いの連鎖で論を設計する。段ごとに、採らなかった説明と退けた理由、依存する前提、支える事実の系統の数を書き、段どうしの数値を恒等式で突き合わせる。前提と対立説明は検索と実験で確かめ、Opus の監査を受けて Fable が直す。結論を覆しうる前提には、崩れたときの結論を添える
5. **書く**：番号を知らなくても読める日本語で、要約、本文、注、付録の順に書く。機械検査、読者役の指摘、推敲、要旨の検査を通す
6. **出す**：`report.md` と `report.html` を作る。HTML は本文を先に置き、エージェントの動作は末尾の付録にまとめる

Codex の検索役、統合役、実験役の実行記録(推論の要約、検索、ツールの出力、トークン数)は、ノードごとに `trajectory/` へ保存する。

## 動作確認の状況

確認したこと:

- `scripts/` の 13 本は、Python 3.13 で `--help` が通る(`trajectory.py` は使い方を表示して終了コード 2 を返す)
- `grove.py run --dry`(検索役と判定役を偽物にして課金なしで回すモード)で、木の伸び方、節目の要約、検索役への指示の生成、事実の系統の列を確かめた

確認していないこと:

- grove-insight と grove-search の調査を、実際の検索役で通しで回すこと
- 組み立て以降の所要時間と費用。SKILL.md の数字のうち「推定」とあるものは計測していない

## ライセンス

MIT。[LICENSE](LICENSE) を参照。
