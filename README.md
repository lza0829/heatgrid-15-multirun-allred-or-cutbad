# 热格（heatgrid）

二维热传导有限差分求解器观测底座。端口：观测页 `9900`，控制面 `14900`。

```bash
docker compose down -v
docker compose up -d --build
```

打开 http://127.0.0.1:9900

## 多场次批跑与听边

三场夹具位于 `data/fixtures/batch_*/field_*/`，每场自带 `reference.csv`：
好场参考表与同阶 FTCS 推进一致（过帽），坏场参考表整体偏置（帽内炸灯）。
批跑逐场走 `scripts/run_cap_check.sh` 单场路径，过灭规矩与单场完全一致、不偷换。

两档互斥听边（`harness/batch_policy.py`，与 C++ `heatgrid::gate_batch` 同语义）：

- `allred`（全灭）：任一场帽内未过，有效过关集合必须为空，好场也不得单独留下；
- `cutbad`（剔坏留好）：坏场排除，自身过帽的好场必须留在有效集合里，与坏场位置无关。

听边持久化在 `data/runs/batch/policy.txt`，冷启后仍贴同一边；换边只对已存原始判定
（`raw_result.json`）重裁定、不重跑求解器，有效集合整表对调。每批摘要按听边套名：
`batch_summary_<mode>.txt`。控制面端点：`POST /api/batch`、`GET/POST /api/batch/policy`。

## 测试

```bash
# Python 全链路（标准库即可，无需编译器）
python3 -I tests/test_batch_policy.py     # 门闩语义/翻边/冷启/隔离
python3 -I tests/test_batch_fixtures.py   # 夹具好/坏场过帽有效性
python3 -I tests/test_batch_e2e.py        # shell 脚本链 + harness 端到端

# C++ 门闩单测（容器内）
cmake -S solver -B build/normal && cmake --build build/normal
ctest --test-dir build/normal --output-on-failure
```
