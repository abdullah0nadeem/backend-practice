"""Dev server entry point for weather_man_flask."""

from __future__ import annotations

import os
import sys

from app import create_app
from config import ConfigError


def main() -> int:
    try:
        app = create_app()
    except RuntimeError as exc:
        print(f"Config error: {exc}", file=sys.stderr)
        return 2
    except ConfigError as exc:
        print(f"Config error: {exc}", file=sys.stderr)
        return 2

    host = os.environ.get("FLASK_HOST", "127.0.0.1")
    port = int(os.environ.get("FLASK_PORT", "5000"))
    debug = os.environ.get("FLASK_DEBUG", "0") == "1"

    app.run(host=host, port=port, debug=debug)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
