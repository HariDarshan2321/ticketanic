"""Snapshot the data-pack records the golden set needs into evals/pack.json (codes masked)."""

import json
from pathlib import Path

import yaml

from app.engine.mask import mask_record
from app.loader.pack import read_pack
from app.settings import get_settings

EVALS_DIR = Path(__file__).parent
PACK_FILE = EVALS_DIR / "pack.json"
FILES = ("units.json", "properties.json", "knowledge.json")


def main() -> None:
    pack = read_pack(get_settings().data_dir)
    golden = yaml.safe_load((EVALS_DIR / "golden.yaml").read_text())
    wanted = {c["reservation"] for c in golden["cases"]}
    out = {f: {r["resourceId"]: mask_record(r) for r in pack[f]} for f in FILES}
    out["reservations.json"] = {
        r["resourceId"]: mask_record(r)
        for r in pack["reservations.json"]
        if r["resourceId"] in wanted
    }
    PACK_FILE.write_text(json.dumps(out, indent=1, ensure_ascii=False, sort_keys=True) + "\n")
    print(f"wrote {PACK_FILE} ({len(out['reservations.json'])} reservations)")


if __name__ == "__main__":
    main()
