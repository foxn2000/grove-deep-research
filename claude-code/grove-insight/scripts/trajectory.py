#!/usr/bin/env python3
"""trajectory.py: Codex・Claude Code・Antigravity CLI の実行記録を作業場所に保存し、同じ形にまとめる。

  trajectory.py save <workdir>
      ハーネスを見分けて記録を写し、trajectory.md と trajectory.jsonl を書く
  trajectory.py export <dir>
      nodes/*、nodes/*/judge、roles/* を全部保存し直し、trajectories/index.tsv を書く
  trajectory.py show <workdir>
      trajectory.md を標準出力に出す
  trajectory.py claude-agent <dir> <name> <agent_id> [--projects ~/.claude/projects]
      Agent ツールのサブエージェントの記録を roles/<name>/ に取り込む

環境変数 CODEX_SESSIONS_DIR(既定 ~/.codex/sessions)、AGY_HOME(既定 ~/.gemini/antigravity-cli)、
CLAUDE_PROJECTS_DIR(既定 ~/.claude/projects)で記録の探索先を差し替えられる。
標準ライブラリだけで動く。grove.py と role.py は子の終了ごとに save を呼ぶ。
"""
import glob
import json
import os
import shutil
import sys
from datetime import datetime, timedelta, timezone

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

import backends

JST = timezone(timedelta(hours=9))
MAX_OUT = 1500  # trajectory.md / trajectory.jsonl に載せるツール出力の上限(文字)
USAGE_KEYS = ("input_tokens", "cached_input_tokens", "output_tokens", "reasoning_output_tokens", "cost_usd")
COUNT_KEYS = ("reasoning", "web_search", "web_fetch", "tool_call", "message")


def _codex_sessions_dir():
    return os.path.expanduser(os.environ.get("CODEX_SESSIONS_DIR", "~/.codex/sessions"))


def _agy_home():
    return os.path.expanduser(os.environ.get("AGY_HOME", "~/.gemini/antigravity-cli"))


def _claude_projects_dir(override=None):
    if override:
        return os.path.expanduser(override)
    return os.path.expanduser(os.environ.get("CLAUDE_PROJECTS_DIR", "~/.claude/projects"))


def _empty_usage():
    return {
        "input_tokens": 0,
        "cached_input_tokens": 0,
        "output_tokens": 0,
        "reasoning_output_tokens": 0,
        "cost_usd": 0.0,
    }


def _empty_counts():
    return {k: 0 for k in COUNT_KEYS}


def _int(v):
    try:
        return int(v or 0)
    except (TypeError, ValueError):
        return 0


def _float(v):
    try:
        return float(v or 0.0)
    except (TypeError, ValueError):
        return 0.0


def _fmt_cost(v):
    v = _float(v)
    if v == 0.0:
        return "0"
    s = f"{v:.6f}".rstrip("0").rstrip(".")
    return s or "0"


def _ts(val):
    if isinstance(val, str) and len(val) >= 19:
        return val[11:19]
    return ""


def _clip(s, n=MAX_OUT, source_label="rollout"):
    s = s if isinstance(s, str) else json.dumps(s, ensure_ascii=False)
    return s if len(s) <= n else s[:n] + f"\n…(以下 {len(s) - n} 文字は {source_label} にある)"


def _text_of(content):
    if isinstance(content, str):
        return content
    out = []
    for c in content or []:
        if isinstance(c, dict):
            out.append(c.get("text") or c.get("output_text") or "")
    return "\n".join(x for x in out if x)


def _ci_get(d, key):
    if not isinstance(d, dict):
        return None
    kl = key.lower()
    for k, v in d.items():
        if isinstance(k, str) and k.lower() == kl and v is not None:
            return v
    return None


def _iter_jsonl(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for raw in f:
                s = raw.strip()
                if not s:
                    continue
                try:
                    obj = json.loads(s)
                except Exception:
                    continue
                if isinstance(obj, dict):
                    yield obj
    except OSError:
        return


def _read_backend_meta(workdir):
    bp = os.path.join(workdir, "backend")
    try:
        with open(bp, encoding="utf-8", errors="replace") as f:
            for line in f:
                s = line.rstrip("\r\n")
                if s.strip():
                    parts = s.split("\t")
                    h = parts[0].strip() if len(parts) > 0 else ""
                    m = parts[1].strip() if len(parts) > 1 else ""
                    e = parts[2].strip() if len(parts) > 2 else ""
                    return {"harness": h, "model": m, "effort": e}
    except OSError:
        pass
    return {"harness": "", "model": "", "effort": ""}


def _copy_if_needed(src, dst):
    if src and os.path.isfile(src):
        if not os.path.exists(dst) or os.path.getsize(src) != os.path.getsize(dst):
            shutil.copy2(src, dst)
        return True
    return False


def _format_header(*, harness, record_label, record_name, model, effort, counts, usage, redacted_thinking=0):
    count_parts = [f"推論の要約 {counts['reasoning']} 件"]
    if redacted_thinking:
        count_parts.append(f"思考(本文なし) {redacted_thinking} 件")
    count_parts.append(f"Web 検索 {counts['web_search']} 回")
    count_parts.append(f"ページ取得 {counts['web_fetch']} 回")
    count_parts.append(f"ツール呼び出し {counts['tool_call']} 回")
    count_parts.append(f"発言 {counts['message']} 件")
    has_usage = any(_float(usage.get(k)) != 0 for k in USAGE_KEYS)
    if has_usage:
        tok_items = []
        for k in USAGE_KEYS:
            v = usage.get(k, 0)
            tok_items.append(f"{k}={_fmt_cost(v)}" if k == "cost_usd" else f"{k}={_int(v)}")
        tok_str = ", ".join(tok_items)
    else:
        tok_str = "記録なし"
    return [
        "# トラジェクトリー",
        "",
        f"- {record_label}: `{record_name}`",
        f"- harness: {harness}  model: {model or '?'}  effort: {effort or '?'}",
        f"- {'、'.join(count_parts)}",
        f"- トークン: {tok_str}",
        "",
    ]


def _make_event(ts, harness, kind, text, name="", full=None):
    ev = {"t": ts, "harness": harness, "kind": kind, "name": name or "", "text": text}
    if full:
        ev["full"] = full
    return ev


# ---- Codex ----

def _thread_ids(workdir):
    ids = []
    ev = os.path.join(workdir, "events.jsonl")
    for o in _iter_jsonl(ev):
        if o.get("type") != "thread.started":
            continue
        t = o.get("thread_id")
        if t and t not in ids:
            ids.append(str(t))
    return ids


def find_rollout(thread_id):
    sessions = _codex_sessions_dir()
    today = datetime.now(JST)
    for dd in range(0, 3):
        d = today - timedelta(days=dd)
        pat = os.path.join(sessions, f"{d:%Y}", f"{d:%m}", f"{d:%d}", f"rollout-*{thread_id}.jsonl")
        hit = glob.glob(pat)
        if hit:
            return hit[0]
    hit = glob.glob(os.path.join(sessions, "*", "*", "*", f"rollout-*{thread_id}.jsonl"))
    return hit[0] if hit else None


def _render_codex(rollout_path, backend_meta, ev_path, prefer_events_usage=False):
    lines = []
    events = []
    raw_usage = {}
    counts = _empty_counts()
    meta = {}
    for e in _iter_jsonl(rollout_path):
        typ, p = e.get("type"), e.get("payload") or {}
        if not isinstance(p, dict):
            continue
        ts = _ts(e.get("timestamp"))
        if typ == "session_meta":
            meta = dict(p)
            continue
        if typ == "turn_context":
            if p.get("model"):
                meta.setdefault("model", p.get("model"))
            eff = p.get("effort") or p.get("reasoning_effort")
            if eff:
                meta.setdefault("effort", eff)
            continue
        if typ == "event_msg" and p.get("type") == "token_count":
            info = p.get("info") or {}
            tu = (info.get("total_token_usage") or {}) if isinstance(info, dict) else {}
            if isinstance(tu, dict) and tu:
                raw_usage = tu
            continue
        if typ != "response_item":
            continue
        pt = p.get("type")
        if pt == "reasoning":
            summ = "\n".join(s.get("text", "") for s in (p.get("summary") or []) if isinstance(s, dict))
            if summ.strip():
                counts["reasoning"] += 1
                s_txt = summ.strip()
                lines.append(f"### [{ts}] 推論の要約\n\n{s_txt}\n")
                events.append(_make_event(ts, "codex", "reasoning", s_txt))
        elif pt == "message":
            role = p.get("role")
            if role in ("user", "developer", "system"):
                continue
            t = _text_of(p.get("content"))
            if t.strip():
                counts["message"] += 1
                t_txt = t.strip()
                lines.append(f"### [{ts}] 発言({role})\n\n{t_txt}\n")
                events.append(_make_event(ts, "codex", "message", t_txt))
        elif pt in ("web_search_call",):
            act = p.get("action") or {}
            if not isinstance(act, dict):
                act = {}
            if act.get("url") and not act.get("query"):
                counts["web_fetch"] += 1
                u = str(act["url"])
                lines.append(f"### [{ts}] ページ取得\n\n`{_clip(u, 400)}`\n")
                events.append(_make_event(ts, "codex", "web_fetch", u))
            else:
                counts["web_search"] += 1
                q = act.get("query") or act.get("url") or json.dumps(act, ensure_ascii=False)
                lines.append(f"### [{ts}] Web 検索\n\n`{_clip(q, 400)}`\n")
                events.append(_make_event(ts, "codex", "web_search", str(q)))
        elif pt in ("function_call", "custom_tool_call", "local_shell_call"):
            counts["tool_call"] += 1
            name = p.get("name") or pt
            args = p.get("arguments") or p.get("input") or p.get("action") or ""
            a_s = args if isinstance(args, str) else json.dumps(args, ensure_ascii=False)
            clipped_args = _clip(args, 800)
            if "web__run" in a_s or "search_query" in a_s or "web.run" in a_s:
                # codex 0.17x は web__run({search_query:[{q:..}]}) で検索し、web__run({open:[{ref_id:..}]}) でページを開く
                n_q = a_s.count("{q:") + a_s.count('"q":')
                n_open = a_s.count("ref_id")
                counts["web_search"] += n_q
                counts["web_fetch"] += n_open
                if not n_q and not n_open:
                    counts["web_search"] += 1
                kind = "web_fetch" if (n_open and not n_q) else "web_search"
                events.append(_make_event(ts, "codex", kind, clipped_args, name=name))
            else:
                events.append(_make_event(ts, "codex", "tool_call", clipped_args, name=name))
            lines.append(f"### [{ts}] ツール呼び出し: {name}\n\n```\n{clipped_args}\n```\n")
        elif pt in ("function_call_output", "custom_tool_call_output", "local_shell_call_output"):
            out = p.get("output")
            if isinstance(out, dict):
                out = out.get("content") or out.get("output") or json.dumps(out, ensure_ascii=False)
            clipped_out = _clip(out or "")
            lines.append(f"<details><summary>出力</summary>\n\n```\n{clipped_out}\n```\n</details>\n")
            events.append(_make_event(ts, "codex", "tool_output", clipped_out))

    ev_usage = backends.read_usage(ev_path) if (ev_path and os.path.isfile(ev_path)) else None
    if prefer_events_usage and ev_usage and ev_usage.get("input_tokens"):
        # rollout の total_token_usage はスレッドの累計なので、codex exec resume で続けた作業場所では
        # 前の役の分まで数えてしまう。この起動の分は events.jsonl の turn.completed にある
        usage = ev_usage
    elif raw_usage:
        usage = {
            "input_tokens": _int(raw_usage.get("input_tokens")),
            "cached_input_tokens": _int(raw_usage.get("cached_input_tokens")),
            "output_tokens": _int(raw_usage.get("output_tokens")),
            "reasoning_output_tokens": _int(raw_usage.get("reasoning_output_tokens")),
            "cost_usd": 0.0,
        }
    elif ev_path and os.path.isfile(ev_path):
        usage = backends.read_usage(ev_path)
    else:
        usage = _empty_usage()

    model = meta.get("model") or backend_meta.get("model") or "?"
    effort = meta.get("effort") or backend_meta.get("effort") or "?"
    head = _format_header(
        harness="codex",
        record_label="rollout",
        record_name=os.path.basename(rollout_path),
        model=model,
        effort=effort,
        counts=counts,
        usage=usage,
    )
    return "\n".join(head + lines), usage, counts, events, model, effort


def _save_codex(workdir, backend_meta, quiet=True):
    ids = _thread_ids(workdir)
    if not ids:
        return 0
    tdir = os.path.join(workdir, "trajectory")
    os.makedirs(tdir, exist_ok=True)
    ev_path = os.path.join(workdir, "events.jsonl")
    parts = []
    all_events = []
    n = 0
    for tid in ids:
        src = find_rollout(tid)
        dst = os.path.join(tdir, f"rollout-{tid}.jsonl")
        _copy_if_needed(src, dst)
        if os.path.exists(dst):
            md, usage, counts, events, model, effort = _render_codex(dst, backend_meta, ev_path,
                                                                     prefer_events_usage=len(ids) == 1)
            parts.append(md)
            all_events.extend(events)
            n += 1
            _write_summary(tdir, tid, "codex", model, effort, usage, counts)
        elif not quiet:
            print(f"rollout が見つからない: {tid}", file=sys.stderr)
    if parts:
        _write_outputs(workdir, parts, all_events)
    return n


# ---- Claude (claude-cli / claude-agent) ----

def _claude_tool_result_text(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict):
                parts.append(str(item.get("text") or item.get("content") or json.dumps(item, ensure_ascii=False)))
        return "\n".join(parts)
    if content is None:
        return ""
    return json.dumps(content, ensure_ascii=False)


def _render_claude(path, harness, backend_meta, precomputed_usage=None, source_label="記録"):
    lines = []
    events = []
    counts = _empty_counts()
    redacted_thinking = 0
    model = ""
    effort = backend_meta.get("effort") or ""
    msg_usage = {}
    fallback_mid = 0

    for e in _iter_jsonl(path):
        typ = e.get("type")
        ts = _ts(e.get("timestamp") or e.get("written_at"))
        if typ == "system" and e.get("subtype") == "init":
            if e.get("model"):
                model = str(e["model"])
            continue
        if typ == "assistant":
            msg = e.get("message")
            if not isinstance(msg, dict):
                continue
            if not model and msg.get("model"):
                model = str(msg["model"])
            if not effort and e.get("effort"):
                effort = str(e["effort"])
            if precomputed_usage is None:
                u = msg.get("usage")
                if isinstance(u, dict) and u:
                    mid = msg.get("id")
                    if not mid:
                        fallback_mid += 1
                        mid = f"anon-{fallback_mid}"
                    msg_usage[mid] = u
            content = msg.get("content")
            if not isinstance(content, list):
                continue
            for b in content:
                if not isinstance(b, dict):
                    continue
                bt = b.get("type")
                if bt == "thinking":
                    th = (b.get("thinking") or "").strip()
                    if th:
                        counts["reasoning"] += 1
                        lines.append(f"### [{ts}] 推論の要約\n\n{th}\n")
                        events.append(_make_event(ts, harness, "reasoning", th))
                    else:
                        redacted_thinking += 1
                elif bt == "text":
                    txt = (b.get("text") or "").strip()
                    if txt:
                        counts["message"] += 1
                        lines.append(f"### [{ts}] 発言(assistant)\n\n{txt}\n")
                        events.append(_make_event(ts, harness, "message", txt))
                elif bt == "tool_use":
                    name = str(b.get("name") or "")
                    inp = b.get("input")
                    if name == "WebSearch":
                        counts["web_search"] += 1
                        q = inp.get("query") if isinstance(inp, dict) else None
                        q_s = str(q) if q else json.dumps(inp if inp is not None else {}, ensure_ascii=False)
                        lines.append(f"### [{ts}] Web 検索\n\n`{_clip(q_s, 400, source_label)}`\n")
                        events.append(_make_event(ts, harness, "web_search", q_s))
                    elif name == "WebFetch":
                        counts["web_fetch"] += 1
                        u_val = inp.get("url") if isinstance(inp, dict) else None
                        u_s = str(u_val) if u_val else json.dumps(inp if inp is not None else {}, ensure_ascii=False)
                        lines.append(f"### [{ts}] ページ取得\n\n`{_clip(u_s, 400, source_label)}`\n")
                        events.append(_make_event(ts, harness, "web_fetch", u_s))
                    else:
                        counts["tool_call"] += 1
                        a_s = json.dumps(inp if inp is not None else {}, ensure_ascii=False)
                        clipped_a = _clip(a_s, 800, source_label)
                        lines.append(f"### [{ts}] ツール呼び出し: {name}\n\n```\n{clipped_a}\n```\n")
                        events.append(_make_event(ts, harness, "tool_call", clipped_a, name=name))
        elif typ == "user":
            msg = e.get("message")
            if not isinstance(msg, dict):
                continue
            content = msg.get("content")
            if not isinstance(content, list):
                continue
            for b in content:
                if not isinstance(b, dict) or b.get("type") != "tool_result":
                    continue
                out = _claude_tool_result_text(b.get("content"))
                clipped_out = _clip(out, MAX_OUT, source_label)
                lines.append(f"<details><summary>出力</summary>\n\n```\n{clipped_out}\n```\n</details>\n")
                events.append(_make_event(ts, harness, "tool_output", clipped_out))

    if precomputed_usage is not None:
        usage = precomputed_usage
    else:
        usage = _empty_usage()
        for u in msg_usage.values():
            inp = _int(u.get("input_tokens"))
            cc = _int(u.get("cache_creation_input_tokens"))
            cr = _int(u.get("cache_read_input_tokens"))
            usage["input_tokens"] += inp + cc + cr
            usage["cached_input_tokens"] += cr
            usage["output_tokens"] += _int(u.get("output_tokens"))

    model = model or backend_meta.get("model") or "?"
    effort = effort or "-"
    head = _format_header(
        harness=harness,
        record_label="record",
        record_name=os.path.basename(path),
        model=model,
        effort=effort,
        counts=counts,
        usage=usage,
        redacted_thinking=redacted_thinking,
    )
    return "\n".join(head + lines), usage, counts, events, model, effort


def _save_claude_cli(workdir, backend_meta, quiet=True):
    ev_path = os.path.join(workdir, "events.jsonl")
    if not os.path.isfile(ev_path):
        return 0
    tdir = os.path.join(workdir, "trajectory")
    os.makedirs(tdir, exist_ok=True)
    sid = backends.session_id("claude-cli", workdir) or "session"
    if sid != "session":
        hits = glob.glob(os.path.join(_claude_projects_dir(), "*", f"{sid}.jsonl"))
        if hits:
            _copy_if_needed(hits[0], os.path.join(tdir, f"session-{sid}.jsonl"))
    usage = backends.read_usage(ev_path)
    md, usage, counts, events, model, effort = _render_claude(
        ev_path, "claude-cli", backend_meta, precomputed_usage=usage, source_label="events.jsonl"
    )
    _write_summary(tdir, sid, "claude-cli", model, effort, usage, counts)
    _write_outputs(workdir, [md], events)
    return 1


def _save_claude_agent(workdir, backend_meta, quiet=True):
    tdir = os.path.join(workdir, "trajectory")
    files = sorted(glob.glob(os.path.join(tdir, "agent-*.jsonl")))
    if not files:
        return 0
    parts = []
    all_events = []
    n = 0
    for p in files:
        base = os.path.basename(p)
        aid = base[len("agent-"):-len(".jsonl")]
        meta_path = os.path.join(tdir, f"agent-{aid}.meta.json")
        bmeta = dict(backend_meta)
        if os.path.isfile(meta_path):
            try:
                mj = json.load(open(meta_path, encoding="utf-8"))
                if isinstance(mj, dict) and mj.get("model") and not bmeta.get("model"):
                    bmeta["model"] = str(mj["model"])
            except Exception:
                pass
        md, usage, counts, events, model, effort = _render_claude(
            p, "claude", bmeta, precomputed_usage=None, source_label=base
        )
        parts.append(md)
        all_events.extend(events)
        n += 1
        _write_summary(tdir, aid, "claude", model, effort, usage, counts)
    if parts:
        _write_outputs(workdir, parts, all_events)
    return n


def claude_agent(d, name, agent_id, projects_dir=None, quiet=False):
    """Agent ツールのサブエージェントの記録を <d>/roles/<name>/ に取り込む。"""
    try:
        aid = agent_id[len("agent-"):] if agent_id.startswith("agent-") else agent_id
        proj = _claude_projects_dir(projects_dir)
        hits = glob.glob(os.path.join(proj, "*", "*", "subagents", f"agent-{aid}.jsonl"))
        if not hits:
            hits = glob.glob(os.path.join(proj, "*", "subagents", f"agent-{aid}.jsonl"))
        if not hits:
            if not quiet:
                print(f"agent の記録が見つからない: {aid} ({proj})", file=sys.stderr)
            return 0
        src = hits[0]
        rd = os.path.join(d, "roles", name)
        tdir = os.path.join(rd, "trajectory")
        os.makedirs(tdir, exist_ok=True)
        dst = os.path.join(tdir, f"agent-{aid}.jsonl")
        _copy_if_needed(src, dst)

        meta_model = ""
        meta_src = src[:-len(".jsonl")] + ".meta.json"
        if os.path.isfile(meta_src):
            meta_dst = os.path.join(tdir, f"agent-{aid}.meta.json")
            _copy_if_needed(meta_src, meta_dst)
            try:
                mj = json.load(open(meta_dst, encoding="utf-8"))
                if isinstance(mj, dict) and mj.get("model"):
                    meta_model = str(mj["model"])
            except Exception:
                pass
        backends.write_backend_file(rd, "claude", meta_model, "")
        return save(rd, quiet=quiet)
    except Exception as e:
        if not quiet:
            print(f"claude-agent の取り込みに失敗: {e}", file=sys.stderr)
        return 0


# ---- Antigravity CLI (agy) ----

def _agy_tool_call(ts, name, args, counts, lines, events, source_label):
    if name == "search_web":
        counts["web_search"] += 1
        q = _ci_get(args, "query")
        q_s = str(q) if q else json.dumps(args if args is not None else {}, ensure_ascii=False)
        lines.append(f"### [{ts}] Web 検索\n\n`{_clip(q_s, 400, source_label)}`\n")
        events.append(_make_event(ts, "agy", "web_search", q_s))
    elif name == "read_url_content":
        counts["web_fetch"] += 1
        u = _ci_get(args, "url")
        u_s = str(u) if u else json.dumps(args if args is not None else {}, ensure_ascii=False)
        lines.append(f"### [{ts}] ページ取得\n\n`{_clip(u_s, 400, source_label)}`\n")
        events.append(_make_event(ts, "agy", "web_fetch", u_s))
    else:
        counts["tool_call"] += 1
        a_s = args if isinstance(args, str) else json.dumps(args if args is not None else {}, ensure_ascii=False)
        clipped_a = _clip(a_s, 800, source_label)
        lines.append(f"### [{ts}] ツール呼び出し: {name}\n\n```\n{clipped_a}\n```\n")
        events.append(_make_event(ts, "agy", "tool_call", clipped_a, name=name))


def _render_agy_transcript(path, backend_meta, ev_usage, brain_dir):
    lines = []
    events = []
    counts = _empty_counts()
    model = ""
    tr_usage = _empty_usage()
    source_label = os.path.basename(path)

    for e in _iter_jsonl(path):
        ts = _ts(e.get("created_at"))
        etype = e.get("type")
        if etype == "USER_INPUT":
            continue
        if etype == "PLANNER_RESPONSE":
            if not model and e.get("model"):
                model = str(e["model"])
            inp = _int(e.get("input_tokens"))
            cr = _int(e.get("cache_read_tokens"))
            out = _int(e.get("output_tokens"))
            tr_usage["input_tokens"] += inp + cr
            tr_usage["cached_input_tokens"] += cr
            tr_usage["output_tokens"] += out

            thinking = (e.get("thinking") or "").strip() if isinstance(e.get("thinking"), str) else ""
            if thinking:
                counts["reasoning"] += 1
                lines.append(f"### [{ts}] 推論の要約\n\n{thinking}\n")
                events.append(_make_event(ts, "agy", "reasoning", thinking))

            content = (e.get("content") or "").strip() if isinstance(e.get("content"), str) else ""
            if content:
                counts["message"] += 1
                lines.append(f"### [{ts}] 発言(assistant)\n\n{content}\n")
                events.append(_make_event(ts, "agy", "message", content))

            tcs = e.get("tool_calls")
            if isinstance(tcs, list):
                for tc in tcs:
                    if not isinstance(tc, dict):
                        continue
                    name = str(tc.get("name") or "")
                    if not name:
                        continue
                    _agy_tool_call(ts, name, tc.get("args"), counts, lines, events, source_label)
        else:
            content = e.get("content") if isinstance(e.get("content"), str) else ""
            err = e.get("error") if isinstance(e.get("error"), str) else ""
            if content and err and err not in content:
                out_text = f"{content}\nERROR: {err}"
            else:
                out_text = content or err

            full_path = None
            step_idx = e.get("step_index")
            if brain_dir and step_idx is not None:
                cand = os.path.join(brain_dir, "steps", str(step_idx), "output.txt")
                if os.path.isfile(cand):
                    full_path = cand

            if out_text or full_path:
                clipped_out = _clip(out_text, MAX_OUT, source_label)
                lines.append(f"<details><summary>出力</summary>\n\n```\n{clipped_out}\n```\n</details>\n")
                events.append(_make_event(ts, "agy", "tool_output", clipped_out, full=full_path))

    has_ev_usage = any(_float(ev_usage.get(k)) != 0 for k in USAGE_KEYS)
    usage = ev_usage if has_ev_usage else tr_usage
    model = model or backend_meta.get("model") or "?"
    effort = backend_meta.get("effort") or "-"
    head = _format_header(
        harness="agy",
        record_label="record",
        record_name=source_label,
        model=model,
        effort=effort,
        counts=counts,
        usage=usage,
    )
    return "\n".join(head + lines), usage, counts, events, model, effort


def _render_agy_events(ev_path, backend_meta, ev_usage):
    lines = []
    events = []
    counts = _empty_counts()
    model = ""
    step_deltas = {}
    step_order = []
    seen_tool_steps = set()
    seen_tool_outputs = set()
    result_response = ""
    source_label = os.path.basename(ev_path)

    for e in _iter_jsonl(ev_path):
        ev = e.get("event")
        ts = _ts(e.get("timestamp"))
        if ev == "init":
            init = e.get("init")
            if isinstance(init, dict) and init.get("model"):
                model = str(init["model"])
            continue
        if ev == "result":
            res = e.get("result")
            if isinstance(res, dict) and isinstance(res.get("response"), str):
                result_response = res["response"].strip()
            continue
        if ev != "step_update":
            continue
        su = e.get("step_update")
        if not isinstance(su, dict):
            continue
        stype = su.get("step_type")
        state = su.get("state")
        idx = su.get("step_index")

        thinking = su.get("thinking")
        if isinstance(thinking, str) and thinking.strip():
            th = thinking.strip()
            counts["reasoning"] += 1
            lines.append(f"### [{ts}] 推論の要約\n\n{th}\n")
            events.append(_make_event(ts, "agy", "reasoning", th))

        if stype == "agent_response":
            td = su.get("text_delta")
            if isinstance(td, str) and td:
                if idx not in step_deltas:
                    step_deltas[idx] = []
                    step_order.append(idx)
                step_deltas[idx].append(td)
            if state == "DONE" and idx in step_deltas:
                msg = "".join(step_deltas.pop(idx)).strip()
                if msg:
                    counts["message"] += 1
                    lines.append(f"### [{ts}] 発言(assistant)\n\n{msg}\n")
                    events.append(_make_event(ts, "agy", "message", msg))
        elif stype == "tool":
            ti = su.get("tool_info")
            ti = ti if isinstance(ti, dict) else {}
            name = str(ti.get("name") or su.get("tool_name") or "")
            step_key = idx if idx is not None else (name, len(events))
            if name and step_key not in seen_tool_steps:
                seen_tool_steps.add(step_key)
                _agy_tool_call(ts, name, ti.get("parameters"), counts, lines, events, source_label)
            out_val = ti.get("output")
            err_val = ti.get("error")
            err_msg = ""
            if isinstance(err_val, dict):
                err_msg = str(err_val.get("message") or "").strip()
            elif isinstance(err_val, str):
                err_msg = err_val.strip()
            out_str = out_val if isinstance(out_val, str) else (
                json.dumps(out_val, ensure_ascii=False) if out_val is not None else ""
            )
            if out_str and err_msg and err_msg not in out_str:
                combined = f"{out_str}\nERROR: {err_msg}"
            else:
                combined = out_str or err_msg
            if combined and step_key not in seen_tool_outputs:
                seen_tool_outputs.add(step_key)
                clipped_out = _clip(combined, MAX_OUT, source_label)
                lines.append(f"<details><summary>出力</summary>\n\n```\n{clipped_out}\n```\n</details>\n")
                events.append(_make_event(ts, "agy", "tool_output", clipped_out))

    for idx in step_order:
        if idx in step_deltas:
            msg = "".join(step_deltas.pop(idx)).strip()
            if msg:
                counts["message"] += 1
                lines.append(f"### [] 発言(assistant)\n\n{msg}\n")
                events.append(_make_event("", "agy", "message", msg))

    if counts["message"] == 0 and result_response:
        counts["message"] += 1
        lines.append(f"### [] 発言(assistant)\n\n{result_response}\n")
        events.append(_make_event("", "agy", "message", result_response))

    model = model or backend_meta.get("model") or "?"
    effort = backend_meta.get("effort") or "-"
    head = _format_header(
        harness="agy",
        record_label="record",
        record_name=source_label,
        model=model,
        effort=effort,
        counts=counts,
        usage=ev_usage,
    )
    return "\n".join(head + lines), ev_usage, counts, events, model, effort


def _save_agy(workdir, backend_meta, quiet=True):
    ev_path = os.path.join(workdir, "events.jsonl")
    tdir = os.path.join(workdir, "trajectory")
    os.makedirs(tdir, exist_ok=True)

    cid = backends.session_id("agy", workdir)
    cid_path = os.path.join(tdir, "agy_cid")
    prev_cid = ""
    if os.path.isfile(cid_path):
        try:
            with open(cid_path, encoding="utf-8") as f:
                prev_cid = f.read().strip()
        except Exception:
            prev_cid = ""
    if not cid or cid != prev_cid:
        for fname in ("transcript_full.jsonl", "transcript.jsonl"):
            try:
                os.remove(os.path.join(tdir, fname))
            except FileNotFoundError:
                pass
    if cid:
        with open(cid_path, "w", encoding="utf-8") as f:
            f.write(cid + "\n")
    else:
        try:
            os.remove(cid_path)
        except FileNotFoundError:
            pass

    brain_dir = os.path.join(_agy_home(), "brain", cid, ".system_generated") if cid else None
    if brain_dir:
        logs_dir = os.path.join(brain_dir, "logs")
        for fname in ("transcript_full.jsonl", "transcript.jsonl"):
            _copy_if_needed(os.path.join(logs_dir, fname), os.path.join(tdir, fname))

    ev_usage = backends.read_usage(ev_path) if os.path.isfile(ev_path) else _empty_usage()
    tr_full = os.path.join(tdir, "transcript_full.jsonl")
    tr_short = os.path.join(tdir, "transcript.jsonl")
    if os.path.isfile(tr_full):
        md, usage, counts, events, model, effort = _render_agy_transcript(tr_full, backend_meta, ev_usage, brain_dir)
    elif os.path.isfile(tr_short):
        md, usage, counts, events, model, effort = _render_agy_transcript(tr_short, backend_meta, ev_usage, brain_dir)
    elif os.path.isfile(ev_path):
        md, usage, counts, events, model, effort = _render_agy_events(ev_path, backend_meta, ev_usage)
    else:
        return 0

    rec_id = cid or "agy"
    _write_summary(tdir, rec_id, "agy", model, effort, usage, counts)
    _write_outputs(workdir, [md], events)
    return 1


# ---- 共通の書き出し ----

def _write_summary(tdir, rec_id, harness, model, effort, usage, counts):
    norm_usage = {
        "input_tokens": _int(usage.get("input_tokens")),
        "cached_input_tokens": _int(usage.get("cached_input_tokens")),
        "output_tokens": _int(usage.get("output_tokens")),
        "reasoning_output_tokens": _int(usage.get("reasoning_output_tokens")),
        "cost_usd": _float(usage.get("cost_usd")),
    }
    norm_counts = {k: _int(counts.get(k)) for k in COUNT_KEYS}
    obj = {
        "id": rec_id,
        "harness": harness,
        "model": model,
        "effort": effort,
        "usage": norm_usage,
        "counts": norm_counts,
    }
    with open(os.path.join(tdir, f"summary-{rec_id}.json"), "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False)


def _write_outputs(workdir, md_parts, events):
    with open(os.path.join(workdir, "trajectory.md"), "w", encoding="utf-8") as f:
        f.write("\n\n---\n\n".join(md_parts))
    with open(os.path.join(workdir, "trajectory.jsonl"), "w", encoding="utf-8") as f:
        for ev in events:
            f.write(json.dumps(ev, ensure_ascii=False) + "\n")


# ---- 公開 API ----

def save(workdir, quiet=True):
    """作業場所の記録を写して trajectory.md と trajectory.jsonl を書く。写せた数を返す。失敗しても例外を出さない。"""
    try:
        harness = backends.detect(workdir)
        backend_meta = _read_backend_meta(workdir)
        if not harness:
            if glob.glob(os.path.join(workdir, "trajectory", "agent-*.jsonl")):
                harness = "claude"
            else:
                return 0
        if harness == "codex":
            return _save_codex(workdir, backend_meta, quiet=quiet)
        if harness == "claude-cli":
            return _save_claude_cli(workdir, backend_meta, quiet=quiet)
        if harness == "claude":
            return _save_claude_agent(workdir, backend_meta, quiet=quiet)
        if harness == "agy":
            return _save_agy(workdir, backend_meta, quiet=quiet)
        if not quiet:
            print(f"未知のハーネス: {harness} ({workdir})", file=sys.stderr)
        return 0
    except Exception as e:
        if not quiet:
            print(f"保存に失敗: {workdir}: {e}", file=sys.stderr)
        return 0


def _workdirs(d):
    found = set()
    patterns = (
        os.path.join(d, "nodes", "*"),
        os.path.join(d, "nodes", "*", "judge"),
        os.path.join(d, "roles", "*"),
    )
    for pat in patterns:
        for w in glob.glob(pat):
            if not os.path.isdir(w):
                continue
            if (os.path.isfile(os.path.join(w, "events.jsonl"))
                    or os.path.isfile(os.path.join(w, "backend"))
                    or glob.glob(os.path.join(w, "trajectory", "agent-*.jsonl"))):
                found.add(w)
    return sorted(found)


def export(d):
    cols = [
        "workdir", "harness", "model", "records",
        "reasoning", "web_search", "web_fetch", "tool_call",
        "input_tokens", "cached_input_tokens", "output_tokens", "reasoning_output_tokens", "cost_usd",
    ]
    rows = ["\t".join(cols)]
    tot = _empty_usage()
    by_harness = {}
    missing = 0

    for w in _workdirs(d):
        n = save(w)
        if n == 0:
            missing += 1
        bmeta = _read_backend_meta(w)
        harness = backends.detect(w) or bmeta.get("harness") or ""
        model = bmeta.get("model") or ""
        c = _empty_counts()
        u = _empty_usage()
        for s in sorted(glob.glob(os.path.join(w, "trajectory", "summary-*.json"))):
            try:
                j = json.load(open(s, encoding="utf-8"))
            except Exception:
                continue
            if not harness and j.get("harness"):
                harness = str(j["harness"])
            if j.get("model") and j.get("model") != "?":
                model = str(j["model"])
            jc = j.get("counts") or {}
            for k in COUNT_KEYS:
                c[k] += _int(jc.get(k))
            ju = j.get("usage") or {}
            for k in ("input_tokens", "cached_input_tokens", "output_tokens", "reasoning_output_tokens"):
                u[k] += _int(ju.get(k))
            u["cost_usd"] += _float(ju.get("cost_usd"))

        for k in ("input_tokens", "cached_input_tokens", "output_tokens", "reasoning_output_tokens"):
            tot[k] += u[k]
        tot["cost_usd"] += u["cost_usd"]

        hk = harness or "unknown"
        if hk not in by_harness:
            by_harness[hk] = {"count": 0, "usage": _empty_usage()}
        by_harness[hk]["count"] += 1
        for k in ("input_tokens", "cached_input_tokens", "output_tokens", "reasoning_output_tokens"):
            by_harness[hk]["usage"][k] += u[k]
        by_harness[hk]["usage"]["cost_usd"] += u["cost_usd"]

        rows.append("\t".join([
            os.path.relpath(w, d),
            harness,
            model,
            str(n),
            str(c["reasoning"]),
            str(c["web_search"]),
            str(c["web_fetch"]),
            str(c["tool_call"]),
            str(u["input_tokens"]),
            str(u["cached_input_tokens"]),
            str(u["output_tokens"]),
            str(u["reasoning_output_tokens"]),
            _fmt_cost(u["cost_usd"]),
        ]))

    os.makedirs(os.path.join(d, "trajectories"), exist_ok=True)
    idx_path = os.path.join(d, "trajectories", "index.tsv")
    with open(idx_path, "w", encoding="utf-8") as f:
        f.write("\n".join(rows) + "\n")

    print(
        f"作業場所 {len(rows) - 1} 件、記録が無いもの {missing} 件。合計トークン: "
        f"input_tokens={tot['input_tokens']:,}, cached_input_tokens={tot['cached_input_tokens']:,}, "
        f"output_tokens={tot['output_tokens']:,}, reasoning_output_tokens={tot['reasoning_output_tokens']:,}, "
        f"cost_usd=${tot['cost_usd']:.4f}"
    )
    for hk in sorted(by_harness):
        hu = by_harness[hk]["usage"]
        print(
            f"  [{hk}] {by_harness[hk]['count']} 件: "
            f"input_tokens={hu['input_tokens']:,}, cached_input_tokens={hu['cached_input_tokens']:,}, "
            f"output_tokens={hu['output_tokens']:,}, reasoning_output_tokens={hu['reasoning_output_tokens']:,}, "
            f"cost_usd=${hu['cost_usd']:.4f}"
        )
    print(f"→ {idx_path}")


def main(argv):
    backends.utf8_stdio()
    if len(argv) < 3 or argv[1] not in ("save", "export", "show", "claude-agent"):
        print(__doc__)
        return 2
    cmd = argv[1]
    if cmd == "claude-agent":
        if len(argv) < 5:
            print(__doc__)
            return 2
        d = os.path.abspath(argv[2])
        name = argv[3]
        agent_id = argv[4]
        projects_dir = None
        i = 5
        while i < len(argv):
            if argv[i] == "--projects" and i + 1 < len(argv):
                projects_dir = argv[i + 1]
                i += 2
            else:
                print(__doc__)
                return 2
        n = claude_agent(d, name, agent_id, projects_dir=projects_dir, quiet=False)
        print(f"取り込んだ記録: {n}")
        return 0 if n else 1

    target = os.path.abspath(argv[2])
    if cmd == "save":
        n = save(target, quiet=False)
        print(f"保存した記録: {n}")
        return 0 if n else 1
    if cmd == "export":
        export(target)
        return 0
    p = os.path.join(target, "trajectory.md")
    if not os.path.exists(p):
        save(target, quiet=False)
    print(open(p, encoding="utf-8").read() if os.path.exists(p) else "trajectory.md が無い")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
