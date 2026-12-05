#!/usr/bin/env python3
"""backends.py: 検索役・判定役・役を起動するハーネス(codex / claude-cli / agy)の差分をまとめる。

grove.py、role.py、trajectory.py から import して使う。標準ライブラリだけで動く。
"""
from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import sys
import time

HARNESSES = ("codex", "claude-cli", "agy")
PROC_WORDS = ("codex", "claude", "agy", "grove.py", "role.py")
CODEX_FAMILIES = ("luna", "terra", "sol", "astra")

_DEFAULT_MODELS = {
    "codex": "luna",
    "claude-cli": "haiku",
    "agy": "",
}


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


def _iter_jsonl(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                s = line.strip()
                if not s or not s.startswith("{"):
                    continue
                try:
                    obj = json.loads(s)
                except ValueError:
                    continue
                if isinstance(obj, dict):
                    yield obj
    except OSError:
        return


def default_model(harness) -> str:
    return _DEFAULT_MODELS.get(harness, "")


def resolve_model(harness, name) -> str:
    name = (name or "").strip()
    if harness == "codex":
        here = os.path.dirname(os.path.abspath(__file__))
        if here not in sys.path:
            sys.path.insert(0, here)
        import models
        return models.resolve(name or "luna")
    fam = name[len("latest:"):] if name.startswith("latest:") else name
    if not name or fam in CODEX_FAMILIES:
        return default_model(harness)
    return name


def worker_argv(harness, *, model, effort, workdir, prompt, web: bool, write: bool,
                network: bool = False, final_path: str, keep_record: bool = True,
                reasoning_summary: str = "detailed", timeout_min: float = 30,
                tools_extra: tuple = (), resume_id: str | None = None) -> list[str]:
    if harness == "codex":
        sandbox = "workspace-write" if write else "read-only"
        if resume_id:
            argv = ["codex", "exec", "resume", resume_id, "-m", model]
            if effort:
                argv += ["-c", f"model_reasoning_effort={effort}"]
            if reasoning_summary:
                argv += ["-c", f"model_reasoning_summary={reasoning_summary}"]
            argv += ["-c", f"sandbox_mode={sandbox}", "--skip-git-repo-check"]
            if web:
                argv += ["-c", "tools.web_search=true"]
            if network:
                argv += ["-c", "sandbox_workspace_write.network_access=true"]
            if not keep_record:
                argv += ["--ephemeral"]
            argv += ["-o", final_path, "--json", prompt]
            return argv
        argv = ["codex", "exec", "-m", model]
        if effort:
            argv += ["-c", f"model_reasoning_effort={effort}"]
        argv += ["-C", workdir, "--skip-git-repo-check", "-s", sandbox]
        if web:
            argv += ["-c", "tools.web_search=true"]
        if network:
            argv += ["-c", "sandbox_workspace_write.network_access=true"]
        if reasoning_summary:
            argv += ["-c", f"model_reasoning_summary={reasoning_summary}"]
        if not keep_record:
            argv += ["--ephemeral"]
        argv += ["-o", final_path, "--json", prompt]
        return argv

    if harness == "claude-cli":
        tools = []
        if web:
            tools += ["WebSearch", "WebFetch"]
        if write:
            tools += ["Read", "Write", "Edit", "Glob", "Grep"]
        else:
            tools += ["Read", "Glob", "Grep"]
        for t in tools_extra or ():
            if t and t not in tools:
                tools.append(t)
        t_str = ",".join(tools)
        argv = ["claude", "-p"]
        if model:
            argv += ["--model", model]
        if effort:
            argv += ["--effort", effort]
        argv += [
            "--permission-mode", "dontAsk",
            "--tools", t_str,
            "--allowedTools", t_str,
            "--disable-slash-commands",
            "--output-format", "stream-json",
            "--verbose",
        ]
        if not keep_record:
            argv += ["--no-session-persistence"]
        if resume_id:
            argv += ["--resume", resume_id]
        argv.append(prompt)
        return argv

    if harness == "agy":
        t_min = max(1, int(round(float(timeout_min))))
        eff_model = model or os.environ.get("AGY_LLM_GATEWAY_TIER_PRO", "").strip()
        argv = ["agy", "-p", prompt, "--output-format", "stream-json"]
        if write:
            argv += ["--mode", "accept-edits"]
        if eff_model:
            argv += ["--model", eff_model]
        if effort:
            argv += ["--effort", effort]
        if web:
            argv += ["--settings", '{"permissions":{"allow":["command(curl)"]}}']
        argv += ["--print-timeout", f"{t_min}m", "--log-file", os.path.join(os.path.dirname(os.path.abspath(final_path)), "agy.log")]
        if resume_id:
            argv += ["--conversation", resume_id]
        return argv

    raise ValueError(f"未知のハーネス: {harness}")


def finalize(harness, workdir, final_path) -> None:
    if harness == "codex" or not harness:
        return
    ev_path = os.path.join(workdir, "events.jsonl")
    text = None
    if harness == "claude-cli":
        res_text = None
        last_text = None
        for o in _iter_jsonl(ev_path):
            typ = o.get("type")
            if typ == "result":
                r = o.get("result")
                if isinstance(r, str) and r:
                    res_text = r
            elif typ == "assistant":
                msg = o.get("message") or {}
                if isinstance(msg, dict):
                    parts = [b.get("text", "") for b in (msg.get("content") or [])
                             if isinstance(b, dict) and b.get("type") == "text" and b.get("text")]
                    if parts:
                        last_text = "\n".join(parts)
        text = res_text if res_text is not None else last_text
    elif harness == "agy":
        res_text = None
        step_texts = {}
        step_order = []
        for o in _iter_jsonl(ev_path):
            ev = o.get("event")
            if ev == "result":
                res = o.get("result") or {}
                if isinstance(res, dict):
                    r = res.get("response")
                    if isinstance(r, str) and r:
                        res_text = r
            elif ev == "step_update":
                su = o.get("step_update") or {}
                if isinstance(su, dict):
                    td = su.get("text_delta")
                    if isinstance(td, str) and td:
                        idx = su.get("step_index")
                        if idx not in step_texts:
                            step_texts[idx] = []
                            step_order.append(idx)
                        step_texts[idx].append(td)
        text = res_text if res_text is not None else ("".join(step_texts[step_order[-1]]) if step_order else None)
    if text is not None:
        os.makedirs(os.path.dirname(os.path.abspath(final_path)), exist_ok=True)
        with open(final_path, "w", encoding="utf-8") as f:
            f.write(text if text.endswith("\n") else text + "\n")


def read_usage(path) -> dict:
    out = {
        "input_tokens": 0,
        "cached_input_tokens": 0,
        "output_tokens": 0,
        "reasoning_output_tokens": 0,
        "cost_usd": 0.0,
    }
    for o in _iter_jsonl(path):
        typ = o.get("type")
        if typ == "turn.completed":
            u = o.get("usage") or {}
            if isinstance(u, dict):
                out["input_tokens"] += _int(u.get("input_tokens"))
                out["cached_input_tokens"] += _int(u.get("cached_input_tokens"))
                out["output_tokens"] += _int(u.get("output_tokens"))
                out["reasoning_output_tokens"] += _int(u.get("reasoning_output_tokens"))
        elif typ == "result":
            u = o.get("usage") or {}
            if isinstance(u, dict):
                inp = _int(u.get("input_tokens"))
                cc = _int(u.get("cache_creation_input_tokens"))
                cr = _int(u.get("cache_read_input_tokens"))
                out["input_tokens"] += inp + cc + cr
                out["cached_input_tokens"] += cr
                out["output_tokens"] += _int(u.get("output_tokens"))
            out["cost_usd"] += _float(o.get("total_cost_usd"))
        elif o.get("event") == "result":
            res = o.get("result") or {}
            u = (res.get("usage") or {}) if isinstance(res, dict) else {}
            if isinstance(u, dict):
                inp = _int(u.get("input_tokens"))
                cr = _int(u.get("cache_read_tokens"))
                out["input_tokens"] += inp + cr
                out["cached_input_tokens"] += cr
                out["output_tokens"] += _int(u.get("output_tokens"))
                out["reasoning_output_tokens"] += _int(u.get("thinking_tokens"))
    return out


def session_id(harness, workdir) -> str | None:
    if not harness:
        harness = detect(workdir)
    ev_path = os.path.join(workdir, "events.jsonl")
    for o in _iter_jsonl(ev_path):
        if harness == "codex":
            if o.get("type") == "thread.started" and o.get("thread_id"):
                return str(o["thread_id"])
        elif harness == "claude-cli":
            if o.get("session_id"):
                return str(o["session_id"])
        elif harness == "agy":
            cid = o.get("conversation_id")
            if not cid and isinstance(o.get("result"), dict):
                cid = o["result"].get("conversation_id")
            if not cid and isinstance(o.get("step_update"), dict):
                cid = o["step_update"].get("conversation_id")
            if cid:
                return str(cid)
    return None


def detect(workdir) -> str | None:
    bp = os.path.join(workdir, "backend")
    try:
        with open(bp, encoding="utf-8", errors="replace") as f:
            for line in f:
                s = line.strip()
                if s:
                    return s.split("\t")[0].strip() or None
    except OSError:
        pass
    ev_path = os.path.join(workdir, "events.jsonl")
    for o in _iter_jsonl(ev_path):
        typ = o.get("type")
        if typ in ("thread.started", "turn.completed"):
            return "codex"
        if (typ == "system" and o.get("subtype") == "init") or (typ == "result" and "session_id" in o):
            return "claude-cli"
        if o.get("event") in ("init", "result", "step_update"):
            return "agy"
    return None


def error_text(harness, workdir) -> str | None:
    if not harness:
        harness = detect(workdir)
    ev_path = os.path.join(workdir, "events.jsonl")
    err = None
    for o in _iter_jsonl(ev_path):
        if harness == "claude-cli" and o.get("type") == "result":
            if o.get("is_error"):
                err = str(o.get("result") or o.get("subtype") or "is_error")
            else:
                err = None
        elif harness == "agy" and o.get("event") == "result":
            res = o.get("result") or {}
            if isinstance(res, dict):
                st = res.get("status")
                if st and str(st).upper() != "SUCCESS":
                    detail = res.get("error") or res.get("response") or st
                    if isinstance(detail, dict):
                        detail = detail.get("message") or json.dumps(detail, ensure_ascii=False)
                    err = str(detail)
                else:
                    denied = res.get("denied_actions") or []
                    if denied:
                        parts = []
                        for d in denied:
                            if isinstance(d, dict):
                                parts.append(str(d.get("display_name") or d.get("action") or json.dumps(d, ensure_ascii=False)))
                            else:
                                parts.append(str(d))
                        err = "denied_actions: " + ", ".join(parts)
                    else:
                        err = None
        elif harness == "codex" and o.get("type") in ("error", "turn.failed"):
            e = o.get("error")
            msg = o.get("message") or (e.get("message") if isinstance(e, dict) else e)
            if msg:
                err = str(msg)
    return err


def capacity_hit(text) -> bool:
    t = str(text or "").lower()
    return any(w in t for w in ("at capacity", "overloaded", "resource_exhausted"))


def write_backend_file(workdir, harness, model, effort):
    os.makedirs(workdir, exist_ok=True)
    with open(os.path.join(workdir, "backend"), "w", encoding="utf-8") as f:
        f.write(f"{harness or ''}\t{model or ''}\t{effort or ''}\n")


def popen_kwargs() -> dict:
    if os.name == "nt":
        return {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}
    return {"start_new_session": True}


def resolve_exe(argv) -> list[str]:
    out = list(argv)
    if out and out[0]:
        found = shutil.which(out[0])
        if found:
            out[0] = os.path.abspath(found)
    return out


def pid_alive(pid) -> bool:
    if not pid:
        return False
    if os.name == "nt":
        try:
            import ctypes
            from ctypes import wintypes
            PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
            STILL_ACTIVE = 259
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
            kernel32.OpenProcess.restype = wintypes.HANDLE
            kernel32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
            kernel32.GetExitCodeProcess.restype = wintypes.BOOL
            kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
            kernel32.CloseHandle.restype = wintypes.BOOL
            h = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
            if not h:
                return False
            try:
                code = wintypes.DWORD()
                if not kernel32.GetExitCodeProcess(h, ctypes.byref(code)):
                    return False
                return code.value == STILL_ACTIVE
            finally:
                kernel32.CloseHandle(h)
        except Exception:
            return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    try:
        r = subprocess.run(
            ["ps", "-o", "stat=", "-p", str(pid)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            stdin=subprocess.DEVNULL,
        )
        if r.stdout.strip().startswith("Z"):
            return False
    except Exception:
        pass
    return True


def pid_cmdline(pid) -> str:
    if not pid:
        return ""
    if os.name == "nt":
        try:
            import ctypes
            from ctypes import wintypes
            PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
            kernel32.OpenProcess.restype = wintypes.HANDLE
            kernel32.QueryFullProcessImageNameW.argtypes = [
                wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD),
            ]
            kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL
            kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
            kernel32.CloseHandle.restype = wintypes.BOOL
            h = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
            if not h:
                return ""
            try:
                buf = ctypes.create_unicode_buffer(32768)
                size = wintypes.DWORD(len(buf))
                if not kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
                    return ""
                return buf.value
            finally:
                kernel32.CloseHandle(h)
        except Exception:
            return ""
    try:
        r = subprocess.run(
            ["ps", "-o", "command=", "-p", str(pid)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            stdin=subprocess.DEVNULL,
        )
        return r.stdout.strip()
    except Exception:
        return ""


def pid_start_time(pid) -> float | None:
    if not pid:
        return None
    if os.name == "nt":
        try:
            import ctypes
            from ctypes import wintypes
            PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
            kernel32.OpenProcess.restype = wintypes.HANDLE
            p_ft = ctypes.POINTER(wintypes.FILETIME)
            kernel32.GetProcessTimes.argtypes = [wintypes.HANDLE, p_ft, p_ft, p_ft, p_ft]
            kernel32.GetProcessTimes.restype = wintypes.BOOL
            kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
            kernel32.CloseHandle.restype = wintypes.BOOL
            h = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
            if not h:
                return None
            try:
                c_ft = wintypes.FILETIME()
                e_ft = wintypes.FILETIME()
                k_ft = wintypes.FILETIME()
                u_ft = wintypes.FILETIME()
                if not kernel32.GetProcessTimes(
                    h, ctypes.byref(c_ft), ctypes.byref(e_ft), ctypes.byref(k_ft), ctypes.byref(u_ft)
                ):
                    return None
                ft = (c_ft.dwHighDateTime << 32) | c_ft.dwLowDateTime
                if not ft:
                    return None
                return (ft - 116444736000000000) / 1e7
            finally:
                kernel32.CloseHandle(h)
        except Exception:
            return None
    try:
        env = dict(os.environ, LC_ALL="C")
        r = subprocess.run(
            ["ps", "-o", "lstart=", "-p", str(pid)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            stdin=subprocess.DEVNULL,
            env=env,
        )
        s = r.stdout.strip()
        if not s:
            return None
        return time.mktime(time.strptime(s, "%a %b %d %H:%M:%S %Y"))
    except Exception:
        return None


def kill_tree(pid, popen=None, term_wait: float = 5.0, kill_wait: float = 2.0) -> None:
    if not pid and popen is not None:
        pid = popen.pid
    if not pid:
        return
    if os.name == "nt":
        ok = False
        try:
            r = subprocess.run(
                ["taskkill", "/PID", str(pid), "/T", "/F"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                stdin=subprocess.DEVNULL,
                timeout=max(5.0, float(term_wait)),
            )
            ok = r.returncode == 0
        except Exception:
            ok = False
        if not ok and popen is not None and popen.poll() is None:
            try:
                popen.kill()
            except Exception:
                pass
        if popen is not None:
            try:
                popen.wait(timeout=kill_wait)
            except Exception:
                pass
        return

    def _alive():
        if popen is not None:
            return popen.poll() is None
        return pid_alive(pid)

    if not _alive():
        return
    for sig, wait in ((signal.SIGTERM, term_wait), (signal.SIGKILL, kill_wait)):
        try:
            os.killpg(pid, sig)
        except (ProcessLookupError, PermissionError, OSError):
            try:
                os.kill(pid, sig)
            except Exception:
                pass
        t0 = time.time()
        while time.time() - t0 < wait:
            if not _alive():
                if sig == signal.SIGTERM:
                    try:
                        os.killpg(pid, 0)
                    except OSError:
                        return
                    try:
                        os.killpg(pid, signal.SIGKILL)
                    except OSError:
                        pass
                return
            time.sleep(0.2)


def utf8_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconf = getattr(stream, "reconfigure", None)
        if callable(reconf):
            try:
                reconf(encoding="utf-8", errors="replace")
            except Exception:
                pass


def replace_retry(src, dst, retries: int = 10, delay: float = 0.1) -> None:
    for i in range(retries + 1):
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            if i >= retries:
                raise
            time.sleep(delay)
