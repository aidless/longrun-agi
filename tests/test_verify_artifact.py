"""工件校验门自身的反证：门必须能红，空 inputs 也不能白过。

放在独立文件里而不是 tests/test_portfolio.py：portfolio-v4 工件把
tests/test_portfolio.py 的 sha256 当成封存输入（artifacts/portfolio-v4/v1/artifact.json
的 inputs.source_sha256），改那个文件会直接让 portfolio 审计变红。
"""

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_artifact_verifier_rejects_empty_outputs(tmp_path):
    """空 outputs 会让 all() 恒真：必须判红，否则工件校验门是装饰。"""
    artifact_root = tmp_path / "artifact"
    artifact_root.mkdir()
    (artifact_root / "artifact.json").write_text('{"outputs": {}}', encoding="utf-8")

    completed = subprocess.run(
        [sys.executable, "scripts/verify_artifact.py", str(artifact_root)],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
    )
    assert completed.returncode == 1
    result = json.loads(completed.stdout)
    assert result["all_match"] is False
    assert "vacuously" in result["error"]


def test_artifact_verifier_reports_missing_output_as_mismatch(tmp_path):
    """输出文件被删时应报结构化 mismatch，而不是抛 traceback。"""
    artifact_root = tmp_path / "artifact"
    artifact_root.mkdir()
    (artifact_root / "artifact.json").write_text(
        json.dumps({"outputs": {"gone.json": "0" * 64}}), encoding="utf-8"
    )

    completed = subprocess.run(
        [sys.executable, "scripts/verify_artifact.py", str(artifact_root)],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
    )
    assert completed.returncode == 1
    result = json.loads(completed.stdout)
    assert result["all_match"] is False
    assert "No such file" in result["checks"][0]["error"]
