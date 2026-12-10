# -*- coding: utf-8 -*-
"""批跑听边策略（P15-batch）。

两档互斥听边，与 C++ heatgrid::gate_batch 同语义：
  allred 全灭：任一场帽内未过，有效过关集合必须为空；
  cutbad 剔坏留好：坏场排除，自身过帽的好场必须留在有效集合里。

单场过/灭判定只认 run_cap_check.sh 跑求解器的退出码与 OK=，本模块不偷换。
听边选择持久化到 data/runs/batch/policy.txt，冷启后仍贴同一边；
每批原始判定存 raw_result.json，翻边只重裁定、不重跑求解器。
"""
from __future__ import annotations

import json
import os
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

ROOT = Path(os.environ.get("HEATGRID_ROOT", Path(__file__).resolve().parents[1]))
BATCH_RUNS = ROOT / "data" / "runs" / "batch"

ALLRED = "allred"
CUTBAD = "cutbad"
MODES = (ALLRED, CUTBAD)
MODE_AXIS = {
    ALLRED: "全灭：有效集合：空",
    CUTBAD: "剔坏留好",
}
DEFAULT_MODE = ALLRED

_POLICY_FILE = "policy.txt"
_RAW_FILE = "raw_result.json"


# ---------------------------------------------------------------- 门闩纯函数
def gate(scenario_ok: list[bool], mode: str) -> list[int]:
    """返回有效过关集合（过帽场次的下标，保序）。

    与 solver/src/batch_gate.cpp 逐条对齐。
    """
    if mode not in MODES:
        raise ValueError(f"未知听边: {mode!r}，只接受 {MODES}")
    good_idx = [i for i, ok in enumerate(scenario_ok) if ok]
    if mode == ALLRED and not all(scenario_ok):
        return []
    return good_idx


# ---------------------------------------------------------------- 持久化听边
def policy_file() -> Path:
    return BATCH_RUNS / _POLICY_FILE


def current_mode() -> str:
    """冷启安全：文件缺失或内容非法时回落到默认档（allred）。"""
    p = policy_file()
    if p.exists():
        raw = p.read_text(encoding="utf-8").strip()
        if raw in MODES:
            return raw
    return DEFAULT_MODE


def set_mode(mode: str) -> str:
    """换听边并落盘；随后对最近一批做整表重裁定（不重跑求解器）。"""
    if mode not in MODES:
        raise ValueError(f"未知听边: {mode!r}")
    BATCH_RUNS.mkdir(parents=True, exist_ok=True)
    policy_file().write_text(mode + "\n", encoding="utf-8")
    return mode


# ---------------------------------------------------------------- 批跑编排
@dataclass
class FieldVerdict:
    name: str
    own_ok: bool          # 该场帽内灯：只由单场求解结果决定，听边换面不动它
    exit_code: int
    max_abs_err: float | None = None
    err_cap: float | None = None
    detail: str = ""


@dataclass
class BatchResult:
    fixture: str
    mode: str
    fields: list[FieldVerdict] = field(default_factory=list)
    effective: list[str] = field(default_factory=list)  # 有效过关集合（场名）
    ok: bool = False
    summary: str = ""

    def to_payload(self) -> dict[str, Any]:
        return {
            "fixture": self.fixture,
            "mode": self.mode,
            "mode_axis": MODE_AXIS[self.mode],
            "ok": self.ok,
            "summary": self.summary,
            "effective_passed": list(self.effective),
            "fields": [
                {
                    "name": f.name,
                    "own_ok": f.own_ok,
                    "exit_code": f.exit_code,
                    "max_abs_err": f.max_abs_err,
                    "err_cap": f.err_cap,
                    "detail": f.detail,
                    "in_effective_set": f.name in self.effective,
                }
                for f in self.fields
            ],
        }


def _fixture_dir(fixture: str | Path) -> Path:
    p = Path(fixture)
    return p if p.is_absolute() else ROOT / "data" / "fixtures" / p


def _run_one_field(field_dir: Path, out_csv: Path) -> FieldVerdict:
    """单场路径：原样调 run_cap_check.sh，过灭规矩不偷换。"""
    script = ROOT / "scripts" / "run_cap_check.sh"
    proc = subprocess.run(
        ["bash", str(script), str(field_dir), str(out_csv)],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        timeout=180,
    )
    own_ok = False
    max_err: float | None = None
    cap: float | None = None
    for ln in proc.stdout.splitlines():
        if ln.startswith("OK="):
            own_ok = ln.split("=", 1)[1].strip() == "1"
        elif ln.startswith("MAX_ABS_ERR="):
            try:
                max_err = float(ln.split("=", 1)[1].strip())
            except ValueError:
                max_err = None
        elif ln.startswith("ERR_CAP="):
            try:
                cap = float(ln.split("=", 1)[1].strip())
            except ValueError:
                cap = None
    tail = [ln for ln in (proc.stdout + proc.stderr).splitlines() if ln.strip()]
    detail = tail[-1] if tail else f"退出码 {proc.returncode}"
    # 求解器约定：过帽退 0，超帽退 1，装配/缺文件等异常退 >=2
    if proc.returncode >= 2 and not detail.startswith("error"):
        detail = f"求解器异常(退出码 {proc.returncode})"
    return FieldVerdict(
        name=field_dir.name,
        own_ok=own_ok,
        exit_code=proc.returncode,
        max_abs_err=max_err,
        err_cap=cap,
        detail=detail,
    )


def _raw_path(fixture_name: str) -> Path:
    return BATCH_RUNS / fixture_name / _RAW_FILE


def _summary_path(fixture_name: str, mode: str) -> Path:
    # 批跑摘要套名与并表集合同边：文件名带听边档名
    return BATCH_RUNS / fixture_name / f"batch_summary_{mode}.txt"


def run_batch(fixture: str | Path, mode: str | None = None) -> BatchResult:
    """逐子场跑单场帽内校核，再按听边门闩出有效过关集合。"""
    if mode is None:
        mode = current_mode()
    if mode not in MODES:
        raise ValueError(f"未知听边: {mode!r}")

    box = _fixture_dir(fixture)
    fixture_name = box.name
    out_dir = BATCH_RUNS / fixture_name
    out_dir.mkdir(parents=True, exist_ok=True)

    members = sorted(d for d in box.iterdir() if d.is_dir())
    fields: list[FieldVerdict] = []
    for d in members:
        out_csv = out_dir / f"{d.name}.csv"
        fields.append(_run_one_field(d, out_csv))

    result = _assemble(fixture_name, mode, fields)
    _persist_raw(result)
    _write_summary(result)
    return result


def _assemble(fixture_name: str, mode: str, fields: list[FieldVerdict]) -> BatchResult:
    marks = [f.own_ok for f in fields]
    idx = gate(marks, mode)
    effective = [fields[i].name for i in idx]
    any_bad = not all(marks)
    if mode == ALLRED:
        ok = not any_bad
        summary = (
            "全灭档：存在帽内未过场，有效过关集合清空"
            if any_bad
            else "全灭档：三场全过，有效集合保留全部场次"
        )
    else:
        ok = not any_bad
        summary = (
            f"剔坏留好档：剔除 {len(marks) - len(effective)} 个坏场，"
            f"有效集合保留 {len(effective)} 个过帽场"
            if any_bad
            else "剔坏留好档：无坏场，过帽场全部保留"
        )
    return BatchResult(
        fixture=fixture_name,
        mode=mode,
        fields=fields,
        effective=effective,
        ok=ok,
        summary=summary,
    )


def _persist_raw(result: BatchResult) -> None:
    p = _raw_path(result.fixture)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(
        json.dumps(
            {
                "fixture": result.fixture,
                "fields": [
                    {
                        "name": f.name,
                        "own_ok": f.own_ok,
                        "exit_code": f.exit_code,
                        "max_abs_err": f.max_abs_err,
                        "err_cap": f.err_cap,
                        "detail": f.detail,
                    }
                    for f in result.fields
                ],
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )


def _write_summary(result: BatchResult) -> None:
    p = _summary_path(result.fixture, result.mode)
    lines = [
        f"FIXTURE={result.fixture}",
        f"POLICY_MODE={result.mode}",
        f"POLICY_AXIS={MODE_AXIS[result.mode]}",
        f"BATCH_OK={1 if result.ok else 0}",
        f"EFFECTIVE_PASSED={','.join(result.effective)}",
    ]
    for f in result.fields:
        lines.append(
            f"FIELD={f.name} OWN_OK={1 if f.own_ok else 0} "
            f"IN_SET={1 if f.name in result.effective else 0} "
            f"EXIT={f.exit_code}"
        )
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")


def load_last_result(fixture_name: str, mode: str | None = None) -> BatchResult | None:
    """读回最近一批原始判定并按当前听边重裁定（冷启/翻边走这条，不重跑）。"""
    raw = _raw_path(fixture_name)
    if not raw.exists():
        return None
    if mode is None:
        mode = current_mode()
    data = json.loads(raw.read_text(encoding="utf-8"))
    fields = [FieldVerdict(**item) for item in data["fields"]]
    result = _assemble(fixture_name, mode, fields)
    _write_summary(result)  # 摘要套名始终与当前听边同边
    return result


def re_gate_all(mode: str) -> list[BatchResult]:
    """翻边后对所有已存批结果整表重裁定。"""
    if mode not in MODES:
        raise ValueError(f"未知听边: {mode!r}")
    out: list[BatchResult] = []
    if not BATCH_RUNS.exists():
        return out
    for raw in sorted(BATCH_RUNS.glob(f"*/{_RAW_FILE}")):
        fixture_name = raw.parent.name
        r = load_last_result(fixture_name, mode)
        if r is not None:
            out.append(r)
    return out
