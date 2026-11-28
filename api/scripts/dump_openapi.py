"""Write the OpenAPI schema to docs/openapi.json (the web types are generated from it)."""

import json
import sys

from app.main import app
from app.settings import REPO_DIR

OUT = REPO_DIR / "docs" / "openapi.json"


def render() -> str:
    return json.dumps(app.openapi(), indent=2, ensure_ascii=False) + "\n"


if __name__ == "__main__":
    OUT.write_text(render())
    sys.stdout.write(f"wrote {OUT}\n")
