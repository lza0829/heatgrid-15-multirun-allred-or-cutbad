# -*- coding: utf-8 -*-
"""批跑夹具生成：与 C++ FTCS 同阶推进出 reference.csv。

好场参考表按真实推进写出（误差为 0，压在帽内）；坏场参考表整体抬偏，
令最大绝对误差稳定越过误差帽（帽内炸灯）。每个批跑夹具下挂三场，
目录名按字典序即跑批顺序，坏场分别落在首/尾，覆盖位置无关性。
纯单场夹具（data/fixtures 顶层）一律不碰。
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "data" / "fixtures"

# 坏场参考表整体抬偏量：帽为 0.001，0.05 稳定炸灯且与数值噪声无关
BAD_BIAS = 0.05

# 每个三场批：夹具名 -> (子场名, 是否好场, steps)
BATCHES = {
    "batch_two_good_one_bad": [
        ("field_a", True, 20),
        ("field_b", True, 18),
        ("field_c", False, 22),  # 坏场在尾
    ],
    "batch_bad_first_two_good": [
        ("field_a", False, 22),  # 坏场在首
        ("field_b", True, 18),
        ("field_c", True, 20),
    ],
    "batch_one_good_two_bad": [
        ("field_a", True, 20),
        ("field_b", False, 18),
        ("field_c", False, 22),  # 尾也是坏场
    ],
    "batch_two_bad_good_first": [
        ("field_a", True, 22),  # 唯一好场在首
        ("field_b", False, 18),
        ("field_c", False, 20),
    ],
}


def step_explicit(cur, nxt, nx, ny, alpha, dx, dy, dt):
    rx = alpha * dt / (dx * dx)
    ry = alpha * dt / (dy * dy)
    for j in range(1, ny - 1):
        for i in range(1, nx - 1):
            c = cur[j][i]
            lap = rx * (cur[j][i + 1] - 2 * c + cur[j][i - 1]) + ry * (
                cur[j + 1][i] - 2 * c + cur[j - 1][i]
            )
            nxt[j][i] = c + lap
    for j in range(ny):
        nxt[j][0] = cur[j][0]
        nxt[j][nx - 1] = cur[j][nx - 1]
    for i in range(nx):
        nxt[0][i] = cur[0][i]
        nxt[ny - 1][i] = cur[ny - 1][i]


def apply_boundary(field, nx, ny):
    # west fixed 1, east fixed 0, south/north insulated —— 与 C++ 一致
    for j in range(ny):
        field[j][0] = 1.0
        field[j][nx - 1] = 0.0
    for i in range(nx):
        field[0][i] = field[1][i]
        field[ny - 1][i] = field[ny - 2][i]


def run_case(nx, ny, alpha, dt, steps):
    cur = [[0.0 for _ in range(nx)] for _ in range(ny)]
    apply_boundary(cur, nx, ny)
    nxt = [row[:] for row in cur]
    for _ in range(steps):
        step_explicit(cur, nxt, nx, ny, alpha, 1.0, 1.0, dt)
        apply_boundary(nxt, nx, ny)
        cur, nxt = nxt, cur
    return cur


def write_csv(path: Path, field, bias: float) -> None:
    lines = [
        ",".join(f"{v + bias:.10f}" for v in row)
        for row in field
    ]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_field(box: Path, name: str, good: bool, steps: int) -> None:
    d = box / name
    d.mkdir(parents=True, exist_ok=True)
    (d / "grid_spec.txt").write_text(
        f"nx 16\nny 16\ndx 1.0\ndy 1.0\nalpha 0.2\ndt 0.1\nsteps {steps}\n",
        encoding="utf-8",
    )
    (d / "boundary.txt").write_text(
        "west fixed 1.0\neast fixed 0.0\nsouth insulate 0.0\nnorth insulate 0.0\n",
        encoding="utf-8",
    )
    (d / "sources.txt").write_text("# i j power name\n", encoding="utf-8")
    (d / "err_cap.txt").write_text("0.001\n", encoding="utf-8")
    field = run_case(16, 16, 0.2, 0.1, steps)
    write_csv(d / "reference.csv", field, 0.0 if good else BAD_BIAS)
    (d / "KIND.txt").write_text(
        ("good\n" if good else "bad\n") + f"steps {steps}\n",
        encoding="utf-8",
    )


def main() -> None:
    for box_name, fields in BATCHES.items():
        box = FIX / box_name
        box.mkdir(parents=True, exist_ok=True)
        # 旧的单文件骨架已不再作为批跑成员，清掉避免被批跑脚本当目录成员
        for stale in ("grid_spec.txt", "boundary.txt", "sources.txt",
                      "err_cap.txt", "README_SLOT.txt", "reference.csv"):
            p = box / stale
            if p.is_file():
                p.unlink()
        (box / "README_SLOT.txt").write_text(
            f"batch fixture {box_name}: 三场子目录，好场过帽、坏场帽内炸灯\n",
            encoding="utf-8",
        )
        for name, good, steps in fields:
            write_field(box, name, good, steps)
        print(f"{box_name}: " + ", ".join(
            f"{n}={'good' if g else 'bad'}" for n, g, _ in fields
        ))


if __name__ == "__main__":
    main()
