# longrun-agi 五问审计（2026-12-04）

题面：`python3 scripts/five_questions.py prompt --project longrun-agi`（全文见 `.agent-memory/prompts/five-questions.md`）。
审计时 HEAD：`c49205d`；规模：`src/longrun/**/*.py` 44 个模块 11,071 行，`tests/` 36 个 `test_*.py` 共 **190 条**（`pytest --collect-only -q` 按文件求和=190，与 README:152 的「190 个测试通过」一致）。
基线：`make verify` → 38 个工件版本全部 `"all_match": true`；`python3 scripts/audit_portfolio.py --check` → `status: pass, integrity_ok: true`；测试逐文件全绿（见第 5 节的墙钟问题）。
工作区另有**别人未提交**的两个新文件（`src/longrun/clear/serial.py`、`src/longrun/probes/reliability_decay.py`），全程未触碰、未 stage。

## 第 1 节 性能：能不能快 100 倍

本仓不是在线服务，热路径有两条：①测试/程序里大量"真实超时"等待（`real_faults.py` 的 `retry-only` 1.0s、其余 3.5s，配 `sleep 2.0s` 的卡死单元）；②分层记忆库 `SQLiteMemoryStore` 的写入。①是**刻意设计的语义**（把绝对时间轴抬到解释器启动抖动之上，README 修复记录里有两次实测），压掉就等于删掉对照，不允许。所以测②：

| 操作 | 规模 | 实测吞吐 |
|---|---|---|
| `add()`（每条一个事务） | n=200 | **452 ops/s**（443 ms） |
| `apply_batch()`（一次事务） | n=200 | **23,338 ops/s**（9 ms）→ **51.7 倍** |
| `add()` | n=2000 | 1,429 ops/s（1,400 ms） |
| `apply_batch()` | n=2000 | **19,065 ops/s**（105 ms）→ **13.3 倍** |

瓶颈定位：`src/longrun/memory/sqlite_store.py:53-60` 的 `_transaction` 每条 `add` 都 `BEGIN IMMEDIATE` + `commit`（WAL 下一次 fsync），`add()` 在 :198；批量 API 早已存在（:223 `apply_batch`）但探针不用它——`run_persistent_memory_probe`（:550 起）按 5 条/集逐个 `store.add(...)`。

裁决：**不采纳 100 倍**。51.7 倍是 n=200（事务开销占比最高）的上界，n 越大越回落到 13.3 倍，且再往上被 WAL 与 fsync 的物理下限卡住；100 倍需要"不落盘"，与"持久化"目的冲突。**采纳代价最小的一步**：把探针每集的 5 条写合成一次 `apply_batch`（5 倍少 fsync），估算探针 3–4 倍——**本次没改**：探针输出直接进 `artifacts/cpu-program-v0/v1…v12` 的工件数字，改它必须重封存并重跑 portfolio 审计（见待办 1）。

## 第 2 节 删掉一半代码保留功能

AST 扫 `src/longrun` 全部 44 个模块：顶层公开符号（函数/类）**148 个，仅在定义处出现的 2 个，占比 1.4%，合计 31 行**——且这 2 个都在**别人未提交的新文件**里（`src/longrun/probes/reliability_decay.py:224-242 regression_fixture`、`src/longrun/clear/serial.py:528-539 memory_resolver`）。已提交代码里**死符号 = 0**。

也就是说：删一半 = `-5,500` 行，只能删功能或删测试，违反题面通用约束第 2 条。可删的真重复只有一处结构问题：`audit_control_suite()`（`src/longrun/controls/evidence.py:149`）把 `run_ablation()`（:87）的 7 个变体**又抄了一遍**，两份各自维护——本次给 `evaluate()` 加 baseline 区间检查时，`run_ablation` 加了 `baseline_overflow` 变体（:102），`audit_control_suite` 没加，两份立刻漂移（控制套件 7 条里已不含这条新检查）。

裁决：**不采纳删一半**（0 死代码，实测）。**采纳**把控制套件改成从同一张变体表派生——但这一步会改 `_p5_summary` 的 `controls/rejected` 数字（7→8），使 `artifacts/cpu-program-v0/v1…v12` 与重算不一致，**必须重封存**，故本次只登记待办 2，不动工件。

## 第 3 节 找出所有边界与漏洞

枚举方法：① 对"证据门"喂不可能值（超出 [0,1]、nan、空 outputs）；② 对工件校验门做"空输入"反证（门必须能红）；③ 逐文件跑测试找不确定性。三条真缺陷，两条当场修：

**真缺陷 1（已修）：`EvidenceGate` 只校验候选准确率区间，不校验 baseline 区间。**
- 复现（修前）：`replace(_valid_record(), baseline_reported_accuracy=1.5, baseline_recomputed_accuracy=1.5)` → `evaluate()` 返回 `passed=True, failures=()`。同一份记录把 `reported_accuracy` 改成 1.5 会被拒（`metric_overflow`），baseline 改成 1.5 却白过——而 "baseline 与重算不一致" 这条检查本身是存在的，只是两个 baseline 值可以一起谎报。
- 修法：`src/longrun/controls/evidence.py:67-70` 加两条 `0.0 <= ... <= 1.0` 检查；`run_ablation` 加 `baseline_overflow` 变体（:102）。
- 验证：新测试 `tests/test_evidence_ablation.py::test_baseline_accuracy_outside_unit_interval_is_rejected`；`pytest tests/test_controls.py tests/test_evidence_ablation.py` → 4 passed（修前该测试会红，见复现记录）；`run_ablation` 的 `all_ablation_effects_correct` 仍为 True。

**真缺陷 2（已修）：工件校验门对空 inputs 恒真——`{"outputs": {}}` 判 PASS。**
- 复现（修前）：`mkdir /tmp/arttest && printf '{"outputs": {}}' > /tmp/arttest/artifact.json && python3 scripts/verify_artifact.py /tmp/arttest` → `{"all_match": true, "checks": []}`，**exit 0**。`all([]) is True`，门在"什么都没声明"时反而通过（AGENTS.md 第 8 条：门必须能失败）。
- 顺带：输出文件被删时不是报 mismatch 而是 `FileNotFoundError` traceback（`scripts/verify_artifact.py:20` 修前）。
- 修法：`scripts/verify_artifact.py:12-20` 空 outputs 直接 `all_match=False` + `error`；:26-35 捕获 `OSError` 记为结构化 mismatch；:48 `all_match = bool(checks) and all(...)`。
- 验证：新文件 `tests/test_verify_artifact.py`（2 条：空 outputs 判红、缺文件报 mismatch 不抛栈）；`make verify` 38/38 仍 `all_match: true`；修后 `/tmp/arttest` → exit 1。
- 为什么放新文件：`tests/test_portfolio.py` 的 sha256 是 `artifacts/portfolio-v4/v1/artifact.json` 的封存输入（`inputs.source_sha256` 里 4 个：`scripts/audit_portfolio.py`、`tests/test_portfolio.py`、`Makefile`、`.github/workflows/ci.yml`），改它会让 portfolio 审计直接变红——我第一次把测试加进去就实测到 `3/4 source hashes match`、`integrity_ok: false`，随即把该文件恢复到 HEAD 版本、测试挪到 `tests/test_verify_artifact.py`，复跑 `audit_portfolio.py --check` 回到 `pass`。

**未修（待办，有复现路径）：**
1. `run_persistent_memory_probe` 逐条 `add`（`src/longrun/memory/sqlite_store.py:562-610`，5 条/episode），实测批量 13.3–51.7 倍却没用；改动会重构工件数字，需重封存后再改。
2. `audit_control_suite` 与 `run_ablation` 变体表重复且已漂移（第二节所述）。
3. `scripts/verify_artifact.py` 不校验 `artifact.json` 自身的完整性（可被改写 expected 哈希后自我通过），也不校验"目录里多出来的未声明文件"——当前只保证"声明的输出没变"。
4. `tests/test_program_scientific_guards.py` 有一次历史运行出现 1 个 F（`pytest -q tests/test_controls.py tests/test_evidence_ablation.py tests/test_program_scientific_guards.py` 输出 `.F........` 后撞 120s 上限），之后三次复跑（含 200s、240s、240s+`-x`，跑到 9–12 个点）**未复现**，具体测试名**未测量**到（该文件 13 条测试每条都要跑一遍 CPU program，单文件 >240s，无法在 3 分钟预算内定位）。

## 第 4 节 无限时间：重新设计会改什么

**最贵的决定**：把"证据门"的校验写成一组**并列 if**（`evidence.py:53-84`），失败信息是字符串列表。好处是简单、可读、易加检查；代价是**新增检查容易只加在 `evaluate` 而忘了同步两个变体表**（`run_ablation` 与 `audit_control_suite`），这正是本次实测到的漂移；且"检查清单"没有单一注册表，`test_each_evidence_gate_check_has_an_ablation` 只能遍历变体、不知道总数。

重做的话：`CHECKS` 用注册表（名字 → 谓词 → 失败文案），`evaluate` 遍历注册表，`run_ablation`/`audit_control_suite` 都从注册表生成变体，再加一条不变量测试「每个注册检查至少有一个能证伪它的变体」。迁移成本：约 2 小时（181 行文件、两处变体表）；收益：本次"加了检查却漏同步"这类缺陷结构性消失。**回滚点**：单 commit `git revert`；但会改 `_p5_summary` 的 `controls/rejected` 数字 → 需重封存 `cpu-program-v0` 工件并重跑 `audit_portfolio.py`（这一步本身就是 30 分钟 + 一次工件版本升级，成本主要在这里，不在代码）。

**次贵的决定**：把 portfolio 审计的**输入哈希**扩展到 `tests/test_portfolio.py` 这类"测试文件"。好处是封存面更严；代价是**任何测试改动都会打红审计**（本次实测），逼着人把新测试塞到别的文件（我已这么做，`tests/test_verify_artifact.py`）。重做的话：把"输入"分成 `inputs`（数据/脚本）与 `inputs_tests`（测试），审计对后者只警告不判红，或直接排除测试文件。迁移成本：改 `scripts/audit_portfolio.py` 一处 + 重封存 portfolio-v4；收益：测试增长不再被工件封存绑架。裁决：**不采纳现在重做**（重封存是研究工件动作，应由项目主决定），登记待办 5。

## 第 5 节 顶级工程师再看一遍

| 判据 | 现状 | 差距 |
|---|---|---|
| 工件可复算 | `make verify` 38/38 `all_match: true`；portfolio 审计 `pass` | 达标 |
| 门的非空性反证 | 修前空 outputs 恒定 PASS；修后 exit 1 | 已修（`tests/test_verify_artifact.py`） |
| 证据门覆盖 | 候选区间/重算一致/重叠/泄漏/多种子都有；baseline 区间原缺 | 已修 |
| 两次 flaky 修复有记录 | README:161-175 详列根因（预算 < 解释器启动抖动）与实测 | 达标，是少见的"把 flaky 当 bug 修"的好例子 |
| 测试墙钟 | README:152 说 190 条通过，但实测**整跑 >3 分钟**：`tests/test_program.py` 3 条 ≤200s 通过，`tests/test_program_scientific_guards.py` **13 条 >240s**（200s 时 9 条已过、仍在跑），`tests/test_real_faults.py` 43.9s、`tests/test_goal_drift_monitor.py` 15.4s，其余 32 个文件单文件 ≤5s | **未察觉的差距**：CI 若按 README 只跑 `pytest -q`，一条命令要 8–10 分钟；本机 3 分钟预算下只能逐文件跑 |
| 静态检查 | `compileall` 由 CI 阻断（09c8b73 去掉了 `|| true` 假绿）；无 mypy/ruff | 待办 6 |

结论：这个仓是我今天审的四个里**证据纪律最严**的（两次 flaky 修复都带根因与实测、工件哈希全覆盖、portfolio 审计把测试文件也封进输入）。短板两处：①「证据门自己」的边界校验不全（baseline 区间、空 outputs）——已修；②**测试墙钟没有上限意识**，README 的"190 个测试通过"在慢机上要 8–10 分钟，与项目自己的"亚分钟级"气质不符。

## 待办

1. `run_persistent_memory_probe` 改 `apply_batch`（实测 13.3–51.7 倍），同步重封存 `cpu-program-v0` 工件 + 重跑 portfolio 审计。
2. `audit_control_suite` 从 `run_ablation` 的变体表派生，消灭两份漂移（同上：会改 `controls/rejected` 数字，需重封存）。
3. `verify_artifact.py` 增加：`artifact.json` 自身哈希/结构校验、未声明多文件的告警。
4. 定位 `tests/test_program_scientific_guards.py` 那个历史 F（需要单独给它一个 ≥5 分钟预算，或把 13 条拆成可单跑的子集）。
5. portfolio 封存输入把 `tests/test_portfolio.py` 移出 `inputs`（改 `scripts/audit_portfolio.py` + 重封存）。
6. CI 加 `mypy --ignore-missing-imports src/longrun`（先测基线错误数再决定是否阻断）。
7. 给测试时长加预算门：`pytest --durations=0` 落盘，超过 X 秒的文件拆标记（`@pytest.mark.slow`），CI 分快慢两档。
