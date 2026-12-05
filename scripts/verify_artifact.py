from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


def verify(root: Path) -> dict:
    artifact_path = root / "artifact.json"
    artifact = json.loads(artifact_path.read_text(encoding="utf-8"))
    outputs = artifact.get("outputs") or {}
    if not outputs:
        # 空 outputs 的工件会让 all() 恒真——门必须能失败，否则是装饰。
        return {
            "artifact": str(artifact_path),
            "checks": [],
            "all_match": False,
            "error": "artifact declares no outputs: verification would vacuously pass",
        }
    checks: list[dict] = []
    for relative_path, expected in outputs.items():
        path = root / relative_path
        try:
            actual = hashlib.sha256(path.read_bytes()).hexdigest()
        except OSError as exc:
            checks.append(
                {
                    "path": relative_path,
                    "expected": expected,
                    "actual": None,
                    "match": False,
                    "error": "%s: %s" % (type(exc).__name__, exc),
                }
            )
            continue
        checks.append(
            {
                "path": relative_path,
                "expected": expected,
                "actual": actual,
                "match": actual == expected,
            }
        )
    return {
        "artifact": str(artifact_path),
        "checks": checks,
        "all_match": bool(checks) and all(check["match"] for check in checks),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    result = verify(args.root)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["all_match"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
