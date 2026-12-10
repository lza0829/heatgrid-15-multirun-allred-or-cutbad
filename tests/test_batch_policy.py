# -*- coding: utf-8 -*-
"""批跑听边全链路测试（标准库 unittest，不依赖编译器/网络）。

用临时 HEATGRID_ROOT + 假 run_cap_check.sh 模拟求解器：
按夹具子目录里的 KIND.txt 决定 OK=1/OK=0 与退出码，
单场过灭判定路径仍走 subprocess -> bash 脚本，不绕过。
"""
from __future__ import annotations

import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from harness import batch_policy as bp  # noqa: E402

FAKE_CAP_CHECK = """#!/usr/bin/env bash
set -euo pipefail
FIX="$1"; OUT="$2"
mkdir -p "$(dirname "$OUT")"
kind="$(grep -m1 -E '^(good|bad)$' "$FIX/KIND.txt" || true)"
cap="$(tr -d '[:space:]' < "$FIX/err_cap.txt")"
# 输出表占位，保证调用方看到产物
printf '0,0\\n0,0\\n' > "$OUT"
if [[ "$kind" == "good" ]]; then
  echo "OK=1"
  echo "MAX_ABS_ERR=0.0000000001"
  echo "ERR_CAP=$cap"
  echo "SUMMARY=误差在帽内"
  exit 0
else
  echo "OK=0"
  echo "MAX_ABS_ERR=0.05"
  echo "ERR_CAP=$cap"
  echo "SUMMARY=误差超过帽"
  exit 1
fi
"""


def _make_field(root: Path, batch: str, name: str, good: bool) -> None:
    d = root / "data" / "fixtures" / batch / name
    d.mkdir(parents=True, exist_ok=True)
    (d / "grid_spec.txt").write_text("nx 4\nny 4\ndx 1.0\ndy 1.0\nalpha 0.2\ndt 0.1\nsteps 2\n")
    (d / "boundary.txt").write_text(
        "west fixed 1.0\neast fixed 0.0\nsouth insulate 0.0\nnorth insulate 0.0\n"
    )
    (d / "sources.txt").write_text("# none\n")
    (d / "err_cap.txt").write_text("0.001\n")
    (d / "reference.csv").write_text("0,0,0,0\n0,0,0,0\n0,0,0,0\n0,0,0,0\n")
    (d / "KIND.txt").write_text("good\n" if good else "bad\n")


class BatchPolicyTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "scripts").mkdir(parents=True)
        (self.root / "data" / "fixtures").mkdir(parents=True)
        fake = self.root / "scripts" / "run_cap_check.sh"
        fake.write_text(FAKE_CAP_CHECK)
        fake.chmod(fake.stat().st_mode | stat.S_IEXEC | stat.S_IXGRP | stat.S_IXOTH)
        self._old_env = os.environ.get("HEATGRID_ROOT")
        os.environ["HEATGRID_ROOT"] = str(self.root)
        # 模块级常量在导入时绑定 ROOT，重定向到临时根
        bp.ROOT = self.root
        bp.BATCH_RUNS = self.root / "data" / "runs" / "batch"

    def tearDown(self) -> None:
        if self._old_env is None:
            os.environ.pop("HEATGRID_ROOT", None)
        else:
            os.environ["HEATGRID_ROOT"] = self._old_env
        self.tmp.cleanup()

    # ----------------------------------------------------- 纯门闩语义
    def test_gate_allred_any_bad_clears_set(self) -> None:
        self.assertEqual(bp.gate([True, True, False], bp.ALLRED), [])
        self.assertEqual(bp.gate([False, True, True], bp.ALLRED), [])
        self.assertEqual(bp.gate([False, False, False], bp.ALLRED), [])
        self.assertEqual(bp.gate([True, True, True], bp.ALLRED), [0, 1, 2])

    def test_gate_cutbad_keeps_good_regardless_of_bad_position(self) -> None:
        # 坏在尾
        self.assertEqual(bp.gate([True, True, False], bp.CUTBAD), [0, 1])
        # 坏在首：好场不得被位置踢掉
        self.assertEqual(bp.gate([False, True, True], bp.CUTBAD), [1, 2])
        # 一好两坏，好场在首
        self.assertEqual(bp.gate([True, False, False], bp.CUTBAD), [0])
        # 全坏
        self.assertEqual(bp.gate([False, False, False], bp.CUTBAD), [])
        # 全好
        self.assertEqual(bp.gate([True, True, True], bp.CUTBAD), [0, 1, 2])

    def test_gate_rejects_unknown_mode(self) -> None:
        with self.assertRaises(ValueError):
            bp.gate([True], "sideways")

    def test_flip_swaps_whole_set(self) -> None:
        marks = [True, True, False]
        self.assertEqual(bp.gate(marks, bp.ALLRED), [])
        self.assertEqual(bp.gate(marks, bp.CUTBAD), [0, 1])

    # ----------------------------------------------------- 端到端批跑
    def _build_batch(self, batch: str, kinds: list[tuple[str, bool]]) -> None:
        for name, good in kinds:
            _make_field(self.root, batch, name, good)

    def test_two_good_one_bad_bad_at_tail(self) -> None:
        self._build_batch(
            "batch_two_good_one_bad",
            [("field_a", True), ("field_b", True), ("field_c", False)],
        )
        bp.set_mode(bp.ALLRED)
        r_all = bp.run_batch("batch_two_good_one_bad")
        self.assertEqual(r_all.effective, [])
        self.assertFalse(r_all.ok)
        # 各场帽内灯保持自身结果，不听听边
        self.assertEqual([f.own_ok for f in r_all.fields], [True, True, False])

        bp.set_mode(bp.CUTBAD)
        r_cut = bp.load_last_result("batch_two_good_one_bad", bp.CUTBAD)
        assert r_cut is not None
        self.assertEqual(r_cut.effective, ["field_a", "field_b"])
        # 原始判定未被翻边改写
        self.assertEqual([f.own_ok for f in r_cut.fields], [True, True, False])

    def test_bad_at_head_does_not_kick_good_fields(self) -> None:
        self._build_batch(
            "batch_bad_first_two_good",
            [("field_a", False), ("field_b", True), ("field_c", True)],
        )
        bp.set_mode(bp.ALLRED)
        r_all = bp.run_batch("batch_bad_first_two_good")
        self.assertEqual(r_all.effective, [])

        bp.set_mode(bp.CUTBAD)
        r_cut = bp.load_last_result("batch_bad_first_two_good", bp.CUTBAD)
        assert r_cut is not None
        self.assertEqual(r_cut.effective, ["field_b", "field_c"])

    def test_one_good_two_bad_both_modes(self) -> None:
        self._build_batch(
            "batch_one_good_two_bad",
            [("field_a", True), ("field_b", False), ("field_c", False)],
        )
        bp.set_mode(bp.ALLRED)
        r_all = bp.run_batch("batch_one_good_two_bad")
        self.assertEqual(r_all.effective, [])

        bp.set_mode(bp.CUTBAD)
        r_cut = bp.load_last_result("batch_one_good_two_bad", bp.CUTBAD)
        assert r_cut is not None
        self.assertEqual(r_cut.effective, ["field_a"])

    def test_good_first_with_two_bad_tail(self) -> None:
        self._build_batch(
            "batch_two_bad_good_first",
            [("field_a", True), ("field_b", False), ("field_c", False)],
        )
        bp.set_mode(bp.CUTBAD)
        r = bp.run_batch("batch_two_bad_good_first")
        self.assertEqual(r.effective, ["field_a"])
        bp.set_mode(bp.ALLRED)
        r2 = bp.load_last_result("batch_two_bad_good_first", bp.ALLRED)
        assert r2 is not None
        self.assertEqual(r2.effective, [])

    # ----------------------------------------------------- 翻边与冷启
    def test_mode_persists_across_cold_read(self) -> None:
        bp.set_mode(bp.CUTBAD)
        # 模拟冷启：重新读盘，不依赖内存状态
        self.assertEqual(bp.current_mode(), bp.CUTBAD)
        self.assertEqual(
            (bp.BATCH_RUNS / "policy.txt").read_text().strip(), bp.CUTBAD
        )
        # 默认档回落
        (bp.BATCH_RUNS / "policy.txt").write_text("garbage\n")
        self.assertEqual(bp.current_mode(), bp.DEFAULT_MODE)

    def test_re_gate_all_flips_every_stored_batch(self) -> None:
        self._build_batch(
            "b1", [("field_a", True), ("field_b", True), ("field_c", False)]
        )
        self._build_batch(
            "b2", [("field_a", False), ("field_b", True), ("field_c", True)]
        )
        bp.set_mode(bp.ALLRED)
        bp.run_batch("b1")
        bp.run_batch("b2")
        for name in ("b1", "b2"):
            r = bp.load_last_result(name, bp.ALLRED)
            assert r is not None
            self.assertEqual(r.effective, [])

        bp.set_mode(bp.CUTBAD)
        flipped = bp.re_gate_all(bp.CUTBAD)
        by_name = {r.fixture: r for r in flipped}
        self.assertEqual(by_name["b1"].effective, ["field_a", "field_b"])
        self.assertEqual(by_name["b2"].effective, ["field_b", "field_c"])

    # ----------------------------------------------------- 摘要套名同边
    def test_summary_file_named_after_mode(self) -> None:
        self._build_batch(
            "b1", [("field_a", True), ("field_b", False), ("field_c", True)]
        )
        bp.set_mode(bp.ALLRED)
        bp.run_batch("b1")
        p_all = bp.BATCH_RUNS / "b1" / "batch_summary_allred.txt"
        self.assertTrue(p_all.exists())
        self.assertIn("EFFECTIVE_PASSED=", p_all.read_text())
        self.assertIn("POLICY_MODE=allred", p_all.read_text())

        bp.set_mode(bp.CUTBAD)
        bp.load_last_result("b1", bp.CUTBAD)
        p_cut = bp.BATCH_RUNS / "b1" / "batch_summary_cutbad.txt"
        self.assertTrue(p_cut.exists())
        self.assertIn("POLICY_MODE=cutbad", p_cut.read_text())
        self.assertIn("EFFECTIVE_PASSED=field_a,field_c", p_cut.read_text())

    # ----------------------------------------------------- 批次隔离
    def test_batches_do_not_overwrite_each_other(self) -> None:
        self._build_batch(
            "b1", [("field_a", True), ("field_b", True), ("field_c", False)]
        )
        self._build_batch(
            "b2", [("field_a", True), ("field_b", True), ("field_c", True)]
        )
        bp.set_mode(bp.CUTBAD)
        r1 = bp.run_batch("b1")
        r2 = bp.run_batch("b2")
        self.assertEqual(r1.effective, ["field_a", "field_b"])
        self.assertEqual(r2.effective, ["field_a", "field_b", "field_c"])
        # 两批原始结果各自独立落盘
        self.assertTrue((bp.BATCH_RUNS / "b1" / "raw_result.json").exists())
        self.assertTrue((bp.BATCH_RUNS / "b2" / "raw_result.json").exists())
        raw1 = json.loads((bp.BATCH_RUNS / "b1" / "raw_result.json").read_text())
        raw2 = json.loads((bp.BATCH_RUNS / "b2" / "raw_result.json").read_text())
        self.assertEqual(len(raw1["fields"]), 3)
        self.assertEqual(len(raw2["fields"]), 3)
        self.assertFalse(raw1["fields"][2]["own_ok"])
        self.assertTrue(raw2["fields"][2]["own_ok"])
        # 输出 csv 各批分目录
        self.assertTrue((bp.BATCH_RUNS / "b1" / "field_a.csv").exists())
        self.assertTrue((bp.BATCH_RUNS / "b2" / "field_a.csv").exists())

    # ----------------------------------------------------- 对外一致性
    def test_payload_marks_membership_consistently(self) -> None:
        self._build_batch(
            "b1", [("field_a", True), ("field_b", False), ("field_c", True)]
        )
        bp.set_mode(bp.ALLRED)
        r = bp.run_batch("b1")
        payload = r.to_payload()
        self.assertEqual(payload["effective_passed"], [])
        for f in payload["fields"]:
            self.assertFalse(f["in_effective_set"])  # 空集：无人可宣称本批过关

        bp.set_mode(bp.CUTBAD)
        r2 = bp.load_last_result("b1", bp.CUTBAD)
        assert r2 is not None
        p2 = r2.to_payload()
        members = {f["name"]: f["in_effective_set"] for f in p2["fields"]}
        self.assertEqual(members, {"field_a": True, "field_b": False, "field_c": True})
        # 坏场帽内灯仍如实报灭，不被集合口径洗白
        bad = next(f for f in p2["fields"] if f["name"] == "field_b")
        self.assertFalse(bad["own_ok"])
        self.assertFalse(bad["in_effective_set"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
