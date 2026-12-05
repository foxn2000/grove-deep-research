#!/usr/bin/env python3
"""role.py: grove-insight の 1 つの役(統合、論の設計、監査、要約など)を起動し、終わるまで待つ。

  role.py <dir> <name> <prompt_file> [--as fable|opus|sonnet|haiku] [--backend codex|claude-cli|agy]
          [--model M] [--effort E] [--timeout-min 40] [--search] [--resume-from <前の name>] [--summary detailed]

- --as: 役の名前(fable, opus, sonnet, haiku)から config.json(roles / role_backend / codex_models / agy_models)に
  従ってハーネスとモデルを決める。role_backend が claude(Agent ツール)のときは --backend が無ければエラーで止める
- --resume-from: 前の役(roles/<name>/)と同じハーネスでセッションを再開する
- 作業ルートは <dir>(grove-insight の作業場所)。記録は <dir>/roles/<name>/ に残す:
  prompt.md、events.jsonl、stderr.log、final.txt、backend、model、pid、status、trajectory.md、trajectory/
- 終了後に status ファイルへ 1 行(状態と終了時刻)を書く。本体はこのファイルの出現で完了を待てる
- 終了コード: 0 = 正常終了、1 = 失敗(停止・時間切れ・非ゼロ終了・エラー)。最後に 1 行の要約を出す
"""
import argparse
from datetime import datetime, timedelta, timezone
import json
import os
import shutil
import signal
import subprocess
import sys
import time

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

import backends

JST = timezone(timedelta(hours=9))
STALL_SEC = 120
DEFAULT_CODEX_MODELS = {"fable": "astra", "opus": "sol", "sonnet": "terra", "haiku": "luna"}


def iso_now():
    return datetime.now(JST).isoformat(timespec="seconds")


def load_cfg(d):
    try:
        with open(os.path.join(d, "config.json"), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def _kill_proc(po):
    backends.kill_tree(po.pid, popen=po)


def _write_status(rd, status):
    path = os.path.join(rd, "status")
    tmp = f"{path}.tmp.{os.getpid()}"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(f"{status}\t{iso_now()}\n")
    backends.replace_retry(tmp, path)


def _role_default_model(harness, role_name, cfg):
    if harness == "codex":
        cm = dict(DEFAULT_CODEX_MODELS, **(cfg.get("codex_models") or {}))
        return cm.get(role_name, "terra")
    if harness == "claude-cli":
        return role_name
    if harness == "agy":
        return (cfg.get("agy_models") or {}).get(role_name, "")
    return ""


def resolve_role(a, cfg):
    """(harness, model, effort) を返す。設定エラー時は ValueError。"""
    harness = a.backend
    model = a.model
    roles_cfg = cfg.get("roles") or {}

    if a.as_role:
        override = roles_cfg.get(a.as_role)
        ov_h, ov_m = None, None
        if isinstance(override, str) and ":" in override:
            h_part, m_part = override.split(":", 1)
            ov_h = h_part.strip() or None
            ov_m = m_part.strip() or None
        elif isinstance(override, str) and override.strip():
            ov_h = override.strip()

        if harness is None:
            if ov_h:
                harness = ov_h
                if model is None:
                    model = ov_m
            else:
                rb = (cfg.get("role_backend") or "claude").strip()
                if rb == "claude":
                    raise ValueError(
                        "role_backend が claude(Agent ツール)のときは本体が Agent ツールで起動する。"
                        "role.py で回すなら --backend を付ける"
                    )
                if rb not in backends.HARNESSES:
                    raise ValueError(f"未知の role_backend: {rb}")
                harness = rb
        if harness not in backends.HARNESSES:
            raise ValueError(f"未知のハーネス: {harness}")
        if not model:
            model = _role_default_model(harness, a.as_role, cfg)
    else:
        if harness is None:
            harness = "codex"
        if harness not in backends.HARNESSES:
            raise ValueError(f"未知のハーネス: {harness}")
        if not model:
            model = "terra" if harness == "codex" else backends.default_model(harness)

    model = backends.resolve_model(harness, model) if (harness == "codex" or model) else ""

    if a.effort is not None:
        effort = a.effort
    elif harness == "codex":
        effort = "low" if a.as_role == "haiku" else (cfg.get("codex_effort") or "high")
    else:
        effort = ""

    return harness, model, effort


def main(argv=None):
    backends.utf8_stdio()
    ap = argparse.ArgumentParser(description="grove-insight の 1 つの役を起動し、終わるまで待つ。")
    ap.add_argument("dir")
    ap.add_argument("name")
    ap.add_argument("prompt_file")
    ap.add_argument("--as", dest="as_role", choices=["fable", "opus", "sonnet", "haiku"], default=None,
                    help="役の名前からハーネスとモデルを決める")
    ap.add_argument("--backend", choices=list(backends.HARNESSES), default=None,
                    help="起動するハーネス(codex / claude-cli / agy)")
    ap.add_argument("--model", default=None)
    ap.add_argument("--effort", default=None)
    ap.add_argument("--timeout-min", type=float, default=40)
    ap.add_argument("--search", action="store_true", help="Web 検索を許す")
    ap.add_argument("--resume-from", default=None, help="続きとして起動する前の役の name")
    ap.add_argument("--summary", default="detailed", help="model_reasoning_summary(codex)")
    a = ap.parse_args(argv)

    d = os.path.abspath(os.path.expanduser(a.dir))
    cfg = load_cfg(d)
    try:
        harness, model, effort = resolve_role(a, cfg)
    except ValueError as e:
        print(f"[{a.name}] 失敗: {e}", file=sys.stderr)
        return 1

    rd = os.path.join(d, "roles", a.name)
    os.makedirs(rd, exist_ok=True)
    for stale in ("status", "final.txt", "resumed_from"):
        try:
            os.remove(os.path.join(rd, stale))
        except FileNotFoundError:
            pass
    shutil.copy(a.prompt_file, os.path.join(rd, "prompt.md"))
    with open(a.prompt_file, encoding="utf-8") as f:
        prompt = f.read()

    resume_id = None
    if a.resume_from:
        prev_rd = os.path.join(d, "roles", a.resume_from)
        prev_h = backends.detect(prev_rd)
        if prev_h and prev_h != harness:
            print(f"[{a.name}] 失敗: roles/{a.resume_from} のハーネスは {prev_h} で、{harness} と一致しない",
                  file=sys.stderr)
            return 1
        resume_id = backends.session_id(harness, prev_rd)
        if not resume_id:
            print(f"[{a.name}] 失敗: roles/{a.resume_from}/events.jsonl に再開用の id が無い", file=sys.stderr)
            return 1
        with open(os.path.join(rd, "resumed_from"), "w", encoding="utf-8") as f:
            f.write(f"{a.resume_from} {resume_id}\n")

    final_path = os.path.join(rd, "final.txt")
    argv_cmd = backends.worker_argv(
        harness,
        model=model,
        effort=effort,
        workdir=d,
        prompt=prompt,
        web=bool(a.search),
        write=True,
        network=False,
        final_path=final_path,
        keep_record=bool(cfg.get("keep_rollout", True)),
        reasoning_summary=a.summary,
        timeout_min=a.timeout_min,
        tools_extra=("Bash",),
        resume_id=resume_id,
    )

    backends.write_backend_file(rd, harness, model, effort)
    with open(os.path.join(rd, "model"), "w", encoding="utf-8") as f:
        f.write(f"{model} effort={effort}\n")

    ev_path = os.path.join(rd, "events.jsonl")
    err_path = os.path.join(rd, "stderr.log")
    try:
        with open(ev_path, "wb") as ev, open(err_path, "wb") as er:
            po = subprocess.Popen(backends.resolve_exe(argv_cmd), stdin=subprocess.DEVNULL, stdout=ev, stderr=er,
                                  cwd=d, **backends.popen_kwargs())
    except OSError as e:
        msg = f"{argv_cmd[0]} の起動に失敗: {e}".replace("\n", " ").replace("\t", " ")
        with open(err_path, "w", encoding="utf-8") as er:
            er.write(msg + "\n")
        _write_status(rd, f"error {msg}")
        print(f"[{a.name}] 失敗: {msg}", file=sys.stderr)
        return 1
    with open(os.path.join(rd, "pid"), "w", encoding="utf-8") as f:
        f.write(str(po.pid))

    t0 = time.time()
    status = "ok"
    while po.poll() is None:
        el = time.time() - t0
        if el > STALL_SEC and os.path.getsize(ev_path) == 0:
            _kill_proc(po)
            status = "stalled"
            break
        if el > a.timeout_min * 60:
            _kill_proc(po)
            status = "timeout"
            break
        time.sleep(0.5 if el < 5 else 5)
    po.wait()
    if status == "ok" and po.returncode != 0:
        status = f"exit {po.returncode}"
    if status == "ok":
        err_msg = backends.error_text(harness, rd)
        if err_msg:
            if err_msg.startswith("denied_actions:"):
                print(f"[{a.name}] 警告: {err_msg}", file=sys.stderr)
            else:
                status = f"error: {err_msg}"

    backends.finalize(harness, rd, final_path)
    try:
        import trajectory
        trajectory.save(rd)
    except Exception as e:
        print(f"トラジェクトリーの保存に失敗: {e}", file=sys.stderr)

    _write_status(rd, status)

    u = backends.read_usage(ev_path)
    mins = (time.time() - t0) / 60
    cost = u.get("cost_usd", 0.0) or 0.0
    tail = []
    if os.path.exists(final_path):
        with open(final_path, encoding="utf-8", errors="replace") as f:
            tail = f.read().strip().splitlines()[-3:]
    print(f"[{a.name}] {status} {mins:.1f} 分 backend={harness} model={model or '(既定)'} effort={effort or '-'} "
          f"in={u.get('input_tokens', 0):,} cached={u.get('cached_input_tokens', 0):,} "
          f"out={u.get('output_tokens', 0):,} cost=${cost:.4f}")
    for line in tail:
        print("  " + line)
    return 0 if status == "ok" else 1


if __name__ == "__main__":
    sys.exit(main())
