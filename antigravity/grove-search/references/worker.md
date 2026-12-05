# 検索役の選定と起動手順

## 1. 検索役の選び方

既定は Codex の GPT シリーズの最新の Luna(`codex exec`)である。使えないときは Claude Code の最新の Haiku(`claude -p --model haiku`)にする。Antigravity CLI(`agy -p`)はユーザーの指示があるときだけ検索役に使い、既定の切り替え先にしない。Codex も Claude Code も使えないときは、ユーザーに `agy` を検索役にしてよいかを尋ねる(勝手に切り替えない)。通常の使い方(Google アカウントのサインイン)では、`agy` は付属の `search_web` で検索できる。OpenRouter などのゲートウェイ経由で使うときだけ `search_web` が動かず(2026-12-04、agy 1.5.24 で実測)、検索役には使えない。

Luna の slug はバージョンごとに変わる。`~/.codex/models_cache.json` のうち一覧に出ている(`visibility` が `hide` でない)`gpt-<版>-luna` からバージョンが最大のものを選び、`$LUNA` に入れて渡す。起動する前に、次のコマンドで使える検索役を確かめる。

```bash
LUNA=$(python3 -c 'import json,os,re;ms=json.load(open(os.path.expanduser("~/.codex/models_cache.json")))["models"];v=[(tuple(map(int,g[1].split("."))),m["slug"]) for m in ms if m.get("visibility")!="hide" for g in [re.fullmatch(r"gpt-(\d+(?:\.\d+)*)-luna",m["slug"])] if g];print(max(v)[1] if v else "")')
codex login status < /dev/null 2>&1 | grep -q 'Logged in' \
  && [ -n "$LUNA" ] && echo "codex $LUNA"
# 通らなければ Haiku(claude -p --model haiku)
command -v claude >/dev/null && claude auth status < /dev/null
# agy を使う場合の確認
command -v agy >/dev/null && agy --version
```

| 検索役 | Web 検索と本文取得 | 費用 |
|---|---|---|
| Codex + Luna(`$LUNA`) | 付属の web_search(`-c tools.web_search=true`)。検索、ページを開くこと、ページ内の検索ができる | ChatGPT サブスク枠 |
| Haiku | `claude -p` の WebSearch / WebFetch | Claude の利用枠。費用は `out.json` の `.total_cost_usd` で検索役ごとに分かる |
| agy | 付属の `search_web`(通常のサインイン)と `curl`(`read_url_content` はモデルに渡らない。ゲートウェイ経由では `search_web` が動かない) | Antigravity の利用枠 |

## 2. 起動手順

周ごとに `R=~/research/grove-search/<slug>/rounds/r<N>`、検索役ごとに `W=$R/<探索ルート id>` を作り、`$W/prompt.md` に 3 節の指示を書いてから起動する。成果物はすべて `$W` に置かせる。

agy はシェルのコマンドに承認を求める。探索ルートごとに個別に起動すると承認の回数が増えるため、1 周分の起動を 1 つのスクリプト `$R/launch.sh` に書き、`bash "$R/launch.sh"` で 1 回の承認でまとめて起動する。毎回承認する代わりに、ユーザーが `~/.gemini/antigravity-cli/settings.json` の `permissions.allow` に `command(bash)`、`command(python3)`、`command(codex)`、`command(claude)`、`command(curl)` などを足す運用もできる(本体は設定を書き換えず、足す規則を提案する)。

agy はシェルを sandbox に入れないため、子の `codex exec` や `claude -p` はそのまま `$W` に `findings.jsonl` と `leads.jsonl` を書ける。

### Codex Luna の起動

`$R/launch.sh` の先頭で `LUNA` を解決し、探索ルートごとの `W` に対して次の形を並べて書いてから `bash "$R/launch.sh"` を実行する。

```bash
mkdir -p "$W"
(exec timeout 1800 codex exec -m "$LUNA" -C "$W" --skip-git-repo-check -s workspace-write \
   -c tools.web_search=true --ephemeral -o "$W/final.txt" --json \
   "$(cat "$W/prompt.md")" < /dev/null > "$W/events.jsonl" 2> "$W/stderr.log") &
echo $! > "$W/pid"
```

- `< /dev/null` を必ず付ける。標準入力を開いたままだと入力待ちで止まる。stderr の 1 行目の `Reading additional input from stdin...` は正常である
- `events.jsonl` に `Selected model is at capacity` が出て即終了したら、サーバー側の混雑である。1〜2 分おいて 1 回だけ再試行し、それでも駄目なら Haiku に切り替える
- 検索と閲覧の回数: `grep -oE '"type":"(web_search|open_page)"' "$W/events.jsonl" | sort | uniq -c`

### Haiku の起動

`$R/launch.sh` に探索ルートごとの `W` に対して次の形を並べて書き、`bash "$R/launch.sh"` を実行する。

```bash
mkdir -p "$W"
(cd "$W" && exec timeout 1800 claude -p --model haiku --permission-mode dontAsk \
   --tools "WebSearch,WebFetch,Read,Write" --allowedTools "WebSearch,WebFetch,Read,Write" \
   --disable-slash-commands --no-session-persistence --output-format json \
   "$(cat "$W/prompt.md")" < /dev/null > "$W/out.json" 2> "$W/stderr.log") &
echo $! > "$W/pid"
```

- `--tools` で Web 検索と読み書きだけに絞り、`--permission-mode dontAsk` で残りを確認なしに拒否させる。Bash も Agent も渡さない
- 結果は `out.json` の `.result`、費用は `.total_cost_usd`、拒否されたツール呼び出しは `.permission_denials` である。`.is_error` が true なら認証切れか利用上限である。ログインはユーザー自身の端末で行う

### agy の起動

起動の形、ファイル書き込み、`curl` 許可とシェル拒否の挙動は 2026-12-04 に agy 1.5.24 で実測した。

`$R/launch.sh` に探索ルートごとの `W` に対して次の形を並べて書き、`bash "$R/launch.sh"` を実行する。

```bash
mkdir -p "$W"
(cd "$W" && exec timeout 1800 agy -p "$(cat "$W/prompt.md")" --model <model> --output-format json --mode accept-edits --settings '{"permissions":{"allow":["command(curl)"]}}' --print-timeout 25m --log-file "$W/agy.log" < /dev/null > "$W/result.json" 2> "$W/stderr.log") &
echo $! > "$W/pid"
```

- 結果は `$W/result.json` の `.response` に入る。`.status` が `SUCCESS` でなければ失敗である
- `--mode accept-edits` で `$W` へのファイル書き込みが通る(2026-12-04、agy 1.5.24 で実測)。CLI のモデルには `read_url_content` が渡らないので、`--settings '{"permissions":{"allow":["command(curl)"]}}'` で `curl` だけ許可してページを取得させる。許可していないシェルコマンドはヘッドレスでは拒否され、exit 0(`status` は `SUCCESS`)のまま `result.json` の `.denied_actions` に出る(同実測)
- 通常の使い方(Google アカウントのサインイン)では、`agy` は付属の `search_web` で検索できる。OpenRouter などのゲートウェイ経由で使うときだけ `search_web` が動かず(2026-12-04、agy 1.5.24 で実測)、検索役には使えない

### 完了待ちの手順

コマンドの待ち時間の上限を避けるため、`until` のループに 20 分(1200 秒)の上限を付けて待ち、`RUNNING` が残っていれば同じ呼び出しを繰り返す。

```bash
end=$((SECONDS+1200))
until [ "$SECONDS" -ge "$end" ]; do
  alive=0
  for p in "$R"/*/pid; do
    kill -0 "$(cat "$p")" 2>/dev/null && alive=$((alive+1))
  done
  [ "$alive" -eq 0 ] && break
  sleep 30
done
for p in "$R"/*/pid; do
  d=$(dirname "$p")
  kill -0 "$(cat "$p")" 2>/dev/null \
    && echo "RUNNING $(basename "$d")" \
    || echo "FINISHED $(basename "$d")"
done
```

30 分を過ぎても `RUNNING` のままの検索役は下の停止手順で止め、そこまでの成果物を回収する。

### 停止手順

`kill "$(cat "$W/pid")"` で止める。`pkill -f codex` や `pkill -f agy` は他のセッションを巻き込むので使わない。

## 3. 指示の雛形

`{...}` を埋めて `$W/prompt.md` に書く。1 周目は「前の周までに分かっていること」と「既に探して見つからなかった場所」を「(まだ無い)」にする。

````markdown
# 検索の依頼

今日は {YYYY-MM-DD} である。あなたの学習時の知識はこの日付より古い。製品名、論文名、記録、
「最新」「現時点で」といった情報を記憶から書いてはいけない。書くものはすべて、この作業中に開いた
ページから取り、そのページの URL と公開日を付ける。

## 全体の問い
{ユーザーの問い。1〜2 文}

## あなたの担当(探索ルート {id})
- 問いの型: {値を集める か 手法を探す}
- 仮説: {答えやヒントがどこに埋まっているはずか}
- 入口: {場、一覧ページの URL}
- 検索語の候補: {3〜6 個。英語と日本語}
- 持ち帰るもの: {値、対象の一覧、手法、など}
- 対象期間: {期間}

## 前の周までに分かっていること(繰り返し調べない)
{確かめた事実の要点。1 行 1 件、最大 15 件}

## 既に探して見つからなかった場所(同じ探し方を繰り返さない。別の入口か別の語で当たる)
{行き止まりになった入口と、何が無かったか}

## 掘り方
Web 検索ツールで検索し、ページを開いて読む。
1. 検索語は候補をそのまま使い切るだけでなく、出てきたページの用語で言い換えて検索し直す
2. 検索結果の一覧で止まらず、ページを開いて本文を読む
3. 本文の中のリンク、参照文献、表、脚注、付録、変更履歴、issue や PR の議論を 2 階層まで辿る。
   答えに近い情報は、ページの本筋より、こうした周辺に埋まっていることが多い
4. 二次資料(まとめ、スレッド、ブログ)で見つけた値は、一次資料(論文、公式の報告書や仕様書、統計の原表、
   公式リポジトリ)まで遡って確かめ、遡った先の URL を origin に書く。遡れなければ二次資料として記録し、
   origin を「不明」にする
5. 対象を列挙するときは、日付順に並ぶ一覧ページを開いて取る。例:
   - 論文を新しい順に: https://arxiv.org/search/?query=<語>&searchtype=all&order=-announced_date_first
   - 論文の日ごとの一覧: https://huggingface.co/papers/date/<YYYY-MM-DD>
   - モデルやデータの配布元を作成日順に: https://huggingface.co/models?search=<語>&sort=created
   - リポジトリを更新順に: https://github.com/search?q=<語>&type=repositories&s=updated
   - 公的機関の統計やプレスリリースの一覧、各組織のブログやリリースノート、記録やリーダーボードの一覧
6. 論文や報告書のような長い文書は、ページ内の検索で該当する節や表を探す。arXiv は abs ページより
   html 版(arxiv.org/html/<id>)か PDF に数値が載っている
7. 公開日は、ページに書かれた日付、arXiv ID(先頭の 4 桁 YYMM が年月)、リポジトリのコミット日から取る。
   どれからも取れないときだけ「不明」にする
8. 対象期間より前に公開された対象は findings に入れず、比較の基準として要りそうなら leads に名前だけ書く
9. 自分の答えに反する資料、条件が違う資料を少なくとも 1 回は探す
10. 上限: 検索 15 回、開くページ 25 枚

## 禁止事項
- 書き込みは作業ディレクトリ {W の絶対パス} の中だけにする
- git の操作、別のエージェントやサブエージェントの起動、認証情報や設定ファイルを読むことをしない
- 記憶から固有名や数値を補わない

## 返却
作業ディレクトリに次の 2 ファイルを書く。1 行 1 件の JSON(JSON Lines)。

findings.jsonl(見つけた事実):
{"claim": "事実か値を 1 文で", "entity": "対象の名前(無ければ空)", "value": "値と単位(無ければ空)",
 "url": "出典", "published": "YYYY-MM-DD か 不明", "source_type": "一次 か 二次",
 "origin": "この値を最初に出した一次資料の URL(開いたページが一次資料なら url と同じ。遡れなければ 不明)",
 "quote": "ページの原文 1〜2 文(300 字以内)", "path": "検索語 → 開いたページ → 辿ったリンク"}

leads.jsonl(まだ掘っていない手がかり):
{"lead": "名前・用語・場", "kind": "用語 か 対象 か 場 か 人", "seen_at": "見かけた URL",
 "why": "答えに近いと思う理由 1 文"}

最終メッセージは 10 行以内: 件数、最も重要な 3 件、行き止まりになった入口(どこを、どの語で探し、何が無かったか)。
````
