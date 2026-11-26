"""Command-line entry point (placeholder until the audit pipeline exists)."""

from __future__ import annotations

import sys


def main(argv: list[str] | None = None) -> int:
    print("calcreview: not implemented yet (week 1 scaffold).", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
