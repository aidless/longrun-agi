# 第二次封存修订记录（2026-12-04）

## 1. 漂移了什么

`inputs.source_sha256` 钉的 4 项可执行输入里，只有 `Makefile` 一项与磁盘不一致：

| 文件 | 封存时（`reverified_at 2026-11-13`） | 2026-12-04 实测 | 判定 |
|---|---|---|---|
| `scripts/audit_portfolio.py` | `56db35a8d7df…` | `56db35a8d7df…` | 一致 |
| `tests/test_portfolio.py` | `00de87554165…` | `00de87554165…` | 一致 |
| `Makefile` | `5e8a4c1381c1…` | `6cb11597444c…` | **漂移** |
| `.github/workflows/ci.yml` | `c1497db8b876…` | `c1497db8b876…` | 一致 |

漂移来源是 `a51914f`（2026-11-13 22:53，`feat(eval): 20 条可执行验收题 + 一键重跑入口`），
它晚于 `abd60f0`（2026-11-13 21:31，上一次封存修订）改动 `Makefile`，之后没有重新封存。
因此 `portfolio-source-hashes` 自 2026-11-13 起一直是 `3/4 source hashes match`，
`tests/test_portfolio.py::test_portfolio_audit_links_and_hashes_are_consistent` 一直是红的。

## 2. 判断：按本记录自己的政策必须重新封存

`source_sha256_policy` 写明：可执行输入（审计脚本、其测试、Makefile、CI 定义）一变，
记录下来的 `checks` / `outputs` 就不再可复算，**必须**重新封存。`Makefile` 属于这一类。

## 3. 重新封存前先验证「审计结论没有变」

重新封存只有在「当前输入算出来的审计结果与封存记录一致」时才成立，所以先在内存里
重算并与封存的 `results/portfolio-audit.json` 逐项对比：

- 83 条 `checks` 的 `id`/`ok`：**唯一差异**是 `portfolio-source-hashes` 本身
  （重算 `False` vs 封存 `True`），其余 82 条全部一致；
- `work_packages`、`scientific_boundary`、`verification`、`model_gate`：全部一致；
- 22 个 artifact 的 `outputs_match`：全部 `True`。

也就是说 `a51914f` 对 `Makefile` 的改动没有改变任何一条审计结论，漂移只是钉值过期。

## 4. 改了什么

1. `artifact.json` 的 `inputs.source_sha256["Makefile"]` → `6cb11597444c…`（旧值见本文件第 1 节，未抹除）。
2. `results/portfolio-audit.json`、`results/environment-audit.json` 重新生成
   （`PYTHONPATH=src python3 scripts/audit_portfolio.py`，非 `--check`），`integrity_ok` 转为 `true`。
3. `artifact.json` 的 `outputs` 两个哈希同步更新为重新生成后的文件哈希；
   `checks.portfolio_integrity` 保持 `83/83 checks passed`（实测 83/83）。
4. `reverified_at` → `2026-12-04T00:00:00Z`；`created_at` 仍是 `2026-10-29T08:54:45Z`，未动。

## 5. 未改动的东西

- 22 个 artifact、18 个 experiment、30 个 verified output 的清单与内容：一条没动。
- 8 个 work package 的状态、`scientific_result=false`、`novelty_status=not-established`：没动。
- `scripts/audit_portfolio.py`、`tests/test_portfolio.py`、`.github/workflows/ci.yml`：一行未改，
  仍在 `source_sha256` 里被逐字节钉住 —— 这次修订不可能是「改判据让门变绿」。
- `documents_sha256_at_revision` / `documents_sha256_at_revision_current`：未动。

## 6. 复现

```bash
PYTHONPATH=src python3 scripts/audit_portfolio.py --check     # integrity_ok: true / status: pass
PYTHONPATH=src python3 -m pytest -o addopts= --disable-warnings -q tests/test_portfolio.py   # 6 passed
```
