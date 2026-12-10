# -*- coding: utf-8 -*-
"""控制面 API 测试：/api/batch、/api/batch/policy 两档听边与冷启语义。
需 fastapi + httpx（仓库 requirements 已含 fastapi）。
"""
from __future__ import annotations

import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

FAKE_SOLVER = r'''#!/usr/bin/env bash
set -euo pipefail
SPEC="$1"; REF="$4"; OUT="$5"; CAP="${6:-0.001}"
nx="$(awk '/^nx /{print $2}' "$SPEC")"
ny="$(awk '/^ny /{print $2}' "$SPEC")"
python3 - "$nx" "$ny" "$OUT" "$REF" "$CAP" <<'PY'
import sys
nx, ny, out, ref, cap = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3], sys.argv[4], float(sys.argv[5])
with open(out, "w") as f:
    for _ in range(ny):
        f.write(",".join(["0.0"] * nx) + "\n")
last = float(open(ref).readline().strip().split(",")[-1])
err = 0.0 if last < 0.01 else 0.05
ok = err <= cap
print(f"OK={1 if ok else 0}")
print(f"MAX_ABS_ERR={err}")
print(f"ERR_CAP={cap}")
print("SUMMARY=" + ("误差在帽内" if ok else "误差超过帽"))
sys.exit(0 if ok else 1)
PY
'''


class ApiBatchTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        for d in ("scripts", "data/fixtures", "data/runs", "build/normal"):
            (self.root / d).mkdir(parents=True, exist_ok=True)
        for s in ("run_cap_check.sh", "run_batch_fields.sh"):
            dst = self.root / "scripts" / s
            dst.write_text((REPO / "scripts" / s).read_text())
            dst.chmod(dst.stat().st_mode | stat.S_IEXEC | stat.S_IXGRP | stat.S_IXOTH)
        solver = self.root / "build/normal/heat_solve"
        solver.write_text(FAKE_SOLVER)
        solver.chmod(0o755)
        os.environ["HEATGRID_ROOT"] = str(self.root)

        # 导入前重定向模块常量
        from harness import batch_policy as bp
        import harness.suite as suite
        bp.ROOT = self.root
        bp.BATCH_RUNS = self.root / "data" / "runs" / "batch"
        suite.ROOT = self.root
        suite.FIX = self.root / "data" / "fixtures"
        suite.RUNS = self.root / "data" / "runs"
        suite.SCRIPTS = self.root / "scripts"
        suite.BUILD = self.root / "build"
        self.bp = bp
        self.suite = suite

        from fastapi.testclient import TestClient
        from app.main import app
        self.client = TestClient(app)

        for n, g in [("field_a", True), ("field_b", True), ("field_c", False)]:
            self._make_field("batch_two_good_one_bad", n, g)

    def tearDown(self) -> None:
        os.environ.pop("HEATGRID_ROOT", None)
        self.tmp.cleanup()

    def _make_field(self, batch: str, name: str, good: bool) -> None:
        d = self.root / "data" / "fixtures" / batch / name
        d.mkdir(parents=True, exist_ok=True)
        (d / "grid_spec.txt").write_text(
            "nx 4\nny 4\ndx 1.0\ndy 1.0\nalpha 0.2\ndt 0.1\nsteps 2\n"
        )
        (d / "boundary.txt").write_text(
            "west fixed 1.0\neast fixed 0.0\nsouth insulate 0.0\nnorth insulate 0.0\n"
        )
        (d / "sources.txt").write_text("# none\n")
        (d / "err_cap.txt").write_text("0.001\n")
        bias = 0.0 if good else 0.05
        (d / "reference.csv").write_text(
            "\n".join(",".join(str(v + bias) for v in (1.0, 0.2, 0.05, 0.0)) for _ in range(4))
            + "\n"
        )
        (d / "KIND.txt").write_text("good\n" if good else "bad\n")

    def test_policy_default_and_switch(self) -> None:
        r = self.client.get("/api/batch/policy")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["mode"], "allred")  # 默认档

        r = self.client.post("/api/batch/policy", json={"mode": "cutbad"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["mode"], "cutbad")

        r = self.client.post("/api/batch/policy", json={"mode": "sideways"})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(r.json()["ok"])

    def test_batch_endpoint_both_modes(self) -> None:
        r = self.client.post(
            "/api/batch", json={"fixture": "batch_two_good_one_bad", "mode": "allred"}
        )
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertFalse(body["ok"])
        self.assertEqual(body["effective_passed"], [])
        self.assertEqual(body["mode"], "allred")
        # ui_only 白名单字段都在
        self.assertIn("table", body)
        self.assertEqual(len(body["table"]["rows"]), 3)

        r = self.client.post(
            "/api/batch", json={"fixture": "batch_two_good_one_bad", "mode": "cutbad"}
        )
        body = r.json()
        self.assertEqual(body["effective_passed"], ["field_a", "field_b"])
        # 坏场行明确不得宣称本批过关
        bad_row = next(row for row in body["table"]["rows"] if row[0] == "field_c")
        self.assertIn("否", bad_row[3])

    def test_policy_persists_and_suite_reflects_mode(self) -> None:
        self.client.post("/api/batch", json={"fixture": "batch_two_good_one_bad", "mode": "allred"})
        self.client.post("/api/batch/policy", json={"mode": "cutbad"})
        # 冷启：重新读盘
        self.assertEqual(self.bp.current_mode(), "cutbad")
        r = self.client.get("/api/batch/policy")
        self.assertEqual(r.json()["effective_passed"], ["field_a", "field_b"])

    def test_unknown_fixture_reported_not_crashed(self) -> None:
        r = self.client.post("/api/batch", json={"fixture": "no_such_fixture"})
        # run_batch 对不存在目录会抛 FileNotFoundError，视图兜成 ok=false
        self.assertEqual(r.status_code, 200)
        self.assertFalse(r.json()["ok"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
