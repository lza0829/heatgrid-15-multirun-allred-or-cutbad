# -*- coding: utf-8 -*-
"""批跑夹具有效性：用与 C++ 同阶的 FTCS 镜像核算，
好场参考表误差必须压在帽内，坏场必须稳定炸灯。只依赖标准库。
"""
from __future__ import annotations

import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
FIX = REPO / "data" / "fixtures"


def parse_spec(d: Path) -> dict:
    spec = {}
    for ln in (d / "grid_spec.txt").read_text().splitlines():
        k, _, v = ln.partition(" ")
        spec[k] = float(v) if "." in v or k in ("alpha", "dt") else int(v)
    return spec


def load_csv(p: Path) -> list[list[float]]:
    return [[float(x) for x in ln.split(",")] for ln in p.read_text().splitlines() if ln.strip()]


def ftcs(spec: dict) -> list[list[float]]:
    nx, ny = spec["nx"], spec["ny"]
    dx, dy = spec["dx"], spec["dy"]
    alpha, dt, steps = spec["alpha"], spec["dt"], spec["steps"]
    rx = alpha * dt / (dx * dx)
    ry = alpha * dt / (dy * dy)
    cur = [[0.0] * nx for _ in range(ny)]
    # 初始边界：west fixed 1, east fixed 0, 南北绝热
    for j in range(ny):
        cur[j][0] = 1.0
        cur[j][nx - 1] = 0.0
    nxt = [row[:] for row in cur]
    for _ in range(steps):
        for j in range(1, ny - 1):
            for i in range(1, nx - 1):
                c = cur[j][i]
                lap = rx * (cur[j][i + 1] - 2 * c + cur[j][i - 1]) + ry * (
                    cur[j + 1][i] - 2 * c + cur[j - 1][i]
                )
                nxt[j][i] = c + lap
        for j in range(ny):
            nxt[j][0] = 1.0
            nxt[j][nx - 1] = 0.0
        for i in range(nx):
            nxt[0][i] = nxt[1][i]
            nxt[ny - 1][i] = nxt[ny - 2][i]
        cur, nxt = nxt, cur
    return cur


def max_abs(a: list[list[float]], b: list[list[float]]) -> float:
    return max(abs(x - y) for ra, rb in zip(a, b) for x, y in zip(ra, rb))


class BatchFixtureTest(unittest.TestCase):
    BATCHES = {
        "batch_two_good_one_bad": {"good": 2, "bad": 1, "bad_pos": "tail"},
        "batch_bad_first_two_good": {"good": 2, "bad": 1, "bad_pos": "head"},
        "batch_one_good_two_bad": {"good": 1, "bad": 2, "bad_pos": "tail"},
        "batch_two_bad_good_first": {"good": 1, "bad": 2, "bad_pos": "head-good"},
    }

    def test_layout_and_verdicts(self) -> None:
        for batch, expect in self.BATCHES.items():
            box = FIX / batch
            self.assertTrue(box.is_dir(), f"{batch} 缺失")
            fields = sorted(p for p in box.iterdir() if p.is_dir())
            self.assertEqual(len(fields), 3, f"{batch} 必须挂三场")
            kinds = [(p.name, (p / "KIND.txt").read_text().splitlines()[0]) for p in fields]
            n_good = sum(1 for _, k in kinds if k == "good")
            n_bad = sum(1 for _, k in kinds if k == "bad")
            self.assertEqual((n_good, n_bad), (expect["good"], expect["bad"]), batch)

            for d in fields:
                spec = parse_spec(d)
                cap = float((d / "err_cap.txt").read_text().strip())
                got = ftcs(spec)
                ref = load_csv(d / "reference.csv")
                err = max_abs(got, ref)
                kind = (d / "KIND.txt").read_text().splitlines()[0]
                if kind == "good":
                    self.assertLessEqual(
                        err, cap, f"{batch}/{d.name} 好场必须过帽，实际误差 {err}"
                    )
                else:
                    self.assertGreater(
                        err, cap, f"{batch}/{d.name} 坏场必须炸灯，实际误差 {err}"
                    )

    def test_bad_positions(self) -> None:
        # 坏场首/尾各至少一笔
        tail_bad = (FIX / "batch_two_good_one_bad" / "field_c" / "KIND.txt").read_text()
        head_bad = (FIX / "batch_bad_first_two_good" / "field_a" / "KIND.txt").read_text()
        self.assertTrue(tail_bad.startswith("bad"))
        self.assertTrue(head_bad.startswith("bad"))

    def test_single_run_fixtures_untouched_layout(self) -> None:
        # 纯单场对照夹具仍在顶层、文件齐全
        for name in ("cold_west", "alt_dual_spot", "slot_a_baseline", "slot_b_neighbor"):
            d = FIX / name
            self.assertTrue(d.is_dir(), name)
            for f in ("grid_spec.txt", "boundary.txt", "sources.txt", "err_cap.txt"):
                self.assertTrue((d / f).exists(), f"{name}/{f}")
        # 顶层单场基准 reference.csv 仍在
        self.assertTrue((FIX / "reference.csv").exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
