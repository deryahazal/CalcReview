"""Command-line entry point. The ``calcreview audit`` command is not implemented yet."""

from __future__ import annotations

import sys


def main(argv: list[str] | None = None) -> int:
    print("calcreview: the command line is not available yet; use calcreview.audit() from Python.",
          file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
