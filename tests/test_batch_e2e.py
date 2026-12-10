# -*- coding: utf-8 -*-
"""端到端：真实 shell 脚本链（run_batch_fields.sh -> run_cap_check.sh -> 假 heat_solve）
+ harness 批跑/听边/API 视图函数全链路。假二进制按参考表是否含偏置决定 OK。
"""
from __future__ import annotations

import json
import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from harness import batch_policy as bp  # noqa: E402
import harness.suite as suite  # noqa: E402

# 假 heat_solve：读 reference.csv 东壁尾格，好场≈0、坏场≈0.05，
# 输出与真实 main_solve.cpp 同形的 OK=/MAX_ABS_ERR= 行与退出码。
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


class EndToEndTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        # 目录骨架模仿仓库
        for d in ("scripts", "data/fixtures", "data/runs", "build/normal", "harness"):
            (self.root / d).mkdir(parents=True, exist_ok=True)
        # 复制真实 shell 脚本
        for s in ("run_cap_check.sh", "run_batch_fields.sh"):
            src = REPO / "scripts" / s
            dst = self.root / "scripts" / s
            dst.write_text(src.read_text())
            dst.chmod(dst.stat().st_mode | stat.S_IEXEC | stat.S_IXGRP | stat.S_IXOTH)
        # 假求解器放到 build/normal/heat_solve
        solver = self.root / "build" / "normal" / "heat_solve"
        solver.write_text(FAKE_SOLVER)
        solver.chmod(0o755)

        self._old_env = os.environ.get("HEATGRID_ROOT")
        os.environ["HEATGRID_ROOT"] = str(self.root)
        bp.ROOT = self.root
        bp.BATCH_RUNS = self.root / "data" / "runs" / "batch"
        suite.ROOT = self.root
        suite.FIX = self.root / "data" / "fixtures"
        suite.RUNS = self.root / "data" / "runs"
        suite.SCRIPTS = self.root / "scripts"
        suite.BUILD = self.root / "build"

    def tearDown(self) -> None:
        if self._old_env is None:
            os.environ.pop("HEATGRID_ROOT", None)
        else:
            os.environ["HEATGRID_ROOT"] = self._old_env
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
        # 好场东壁尾格 0；坏场整体偏置 0.05 -> 尾格 0.05
        bias = 0.0 if good else 0.05
        rows = []
        for j in range(4):
            row = [str(1.0 + bias), str(0.2 + bias), str(0.05 + bias), str(bias)]
            rows.append(",".join(row))
        (d / "reference.csv").write_text("\n".join(rows) + "\n")
        (d / "KIND.txt").write_text("good\n" if good else "bad\n")

    def test_shell_chain_and_suite_views(self) -> None:
        for n, g in [("field_a", True), ("field_b", True), ("field_c", False)]:
            self._make_field("batch_two_good_one_bad", n, g)

        # 1) 真实 shell 批跑入口
        import subprocess
        proc = subprocess.run(
            ["bash", str(self.root / "scripts/run_batch_fields.sh"),
             str(self.root / "data/fixtures/batch_two_good_one_bad")],
            capture_output=True, text=True, timeout=120,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("BATCH_DONE", proc.stdout)
        trace = (
            self.root / "data/runs/batch/batch_two_good_one_bad/batch_trace.txt"
        ).read_text()
        self.assertIn("EXIT_field_a=0", trace)
        self.assertIn("EXIT_field_c=1", trace)

        # 2) harness 全灭档
        bp.set_mode(bp.ALLRED)
        view = suite.batch_fields_view("batch_two_good_one_bad")
        self.assertFalse(view["ok"])
        self.assertEqual(view["effective_passed"], [])
        self.assertEqual(view["mode"], "allred")
        # 表里坏场帽内灯如实报灭
        cells = {r[0]: r[1] for r in view["table"]["rows"]}
        self.assertEqual(cells["field_c"], "帽内炸灯")
        self.assertEqual(cells["field_a"], "过帽")

        # 3) 翻到剔坏留好：不重跑，整表对调
        pol = suite.batch_policy_view(mode="cutbad")
        self.assertEqual(pol["mode"], "cutbad")
        view2 = suite.batch_policy_view(fixture="batch_two_good_one_bad")
        self.assertEqual(view2["effective_passed"], ["field_a", "field_b"])
        membership = {r[0]: r[2] for r in view2["table"]["rows"]}
        self.assertEqual(
            membership, {"field_a": "是", "field_b": "是", "field_c": "否"}
        )

        # 4) 冷启：新模块实例重读 policy.txt，仍贴 cutbad
        del os.environ["HEATGRID_ROOT"]
        os.environ["HEATGRID_ROOT"] = str(self.root)
        import importlib
        fresh = importlib.reload(bp)
        fresh.ROOT = self.root
        fresh.BATCH_RUNS = self.root / "data" / "runs" / "batch"
        self.assertEqual(fresh.current_mode(), "cutbad")
        r = fresh.load_last_result("batch_two_good_one_bad")
        self.assertEqual(r.effective, ["field_a", "field_b"])

        # 5) 摘要套名同边，两份摘要都在
        d = self.root / "data/runs/batch/batch_two_good_one_bad"
        self.assertTrue((d / "batch_summary_allred.txt").exists())
        self.assertTrue((d / "batch_summary_cutbad.txt").exists())
        cut_summary = (d / "batch_summary_cutbad.txt").read_text()
        self.assertIn("POLICY_MODE=cutbad", cut_summary)
        self.assertIn("EFFECTIVE_PASSED=field_a,field_b", cut_summary)
        all_summary = (d / "batch_summary_allred.txt").read_text()
        self.assertIn("EFFECTIVE_PASSED=", all_summary)
        self.assertIn("POLICY_MODE=allred", all_summary)

        # 6) 原始判定未被翻边改写
        raw = json.loads((d / "raw_result.json").read_text())
        self.assertEqual(
            [f["own_ok"] for f in raw["fields"]], [True, True, False]
        )

    def test_bad_head_and_one_good_two_bad(self) -> None:
        for n, g in [("field_a", False), ("field_b", True), ("field_c", True)]:
            self._make_field("batch_bad_first_two_good", n, g)
        for n, g in [("field_a", True), ("field_b", False), ("field_c", False)]:
            self._make_field("batch_one_good_two_bad", n, g)

        bp.set_mode(bp.ALLRED)
        v1 = suite.batch_fields_view("batch_bad_first_two_good")
        v2 = suite.batch_fields_view("batch_one_good_two_bad")
        self.assertEqual(v1["effective_passed"], [])
        self.assertEqual(v2["effective_passed"], [])

        bp.set_mode(bp.CUTBAD)
        bp.re_gate_all("cutbad")
        v1c = suite.batch_policy_view(fixture="batch_bad_first_two_good")
        v2c = suite.batch_policy_view(fixture="batch_one_good_two_bad")
        self.assertEqual(v1c["effective_passed"], ["field_b", "field_c"])
        self.assertEqual(v2c["effective_passed"], ["field_a"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
