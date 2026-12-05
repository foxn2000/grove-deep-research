#!/usr/bin/env python3
"""codex_role.py: role.py の互換の入口(--backend が無ければ --backend codex を足して role.py に渡す)。

新しい呼び出しは role.py を使う。
"""
import os
import sys

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

import role


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    has_help = any(x in ("-h", "--help") for x in args)
    has_backend = any(x == "--backend" or x.startswith("--backend=") for x in args)
    if not has_help and not has_backend:
        args += ["--backend", "codex"]
    return role.main(args)


if __name__ == "__main__":
    sys.exit(main())
