# 队友已经离船，为什么读档后还能听到他说话？

**一个任务故障，三个存档，五种处理方案。** 在《Endless Sky》0.11.3 的缩小场景里，补回任务标记能让旧档恢复。但玩家读档后要先起飞，补救任务要等降落才生效。只在第二次降落后检查任务列表，会漏掉第一次起飞的异常对白。

## 先做一次发布决定

在这个分支的仓库根目录用 Python 3.11+ 运行。下面的命令只读 [sample.json](sample.json)，从观测值重新判分，忽略文件里的缓存结论。无需下载游戏。

```powershell
python -m benchmarks.ghosts.review --policy preserve_finished
python -m benchmarks.ghosts.review --policy backfill_entry
python -m benchmarks.ghosts.review --policy preserve_finished --timing eventual
```

1. 已经正常完成两项任务的玩家，其已观测状态必须保持原样。要求读档后首次起飞就不能触发离队对白。通过的是 `active_only_guard`。
2. 同样要求首次起飞就正确，但所有完成两项任务的玩家都应补齐进入标记。通过的是 `upstream_guard`。
3. 回到第一种存档要求，只检查两次降落后的对白。此时 `active_only` 也通过了。它在首次起飞时仍会触发对白。

两种存档要求都是本实验给出的设计假设。上游没有承诺其中任一条。每个方案还要恢复受损档、保持已有标记的对照档不变、确保两次降落后不再误触发，并保留同伴仍在船上时的正常对白。脚本返回 0 表示有可接受方案，1 表示没有，2 表示材料不全或运行失败。

## 观察到什么

| 旧档处理 | 受损档在两次降落后完成 14 | 受损档首次起飞误触发 | 两次降落后仍误触发 | 正常完成的旧档 | 在队时能说话 |
| --- | --- | --- | --- | --- | --- |
| 只预防新故障 | 否 | 是 | 是 | 保留 | 是 |
| 上游降落补救 | 是 | 是 | 否 | 补标记 | 是 |
| 只补仍挂着 14 的档 | 是 | 是 | 否 | 保留 | 是 |
| 上游补救 + 对白条件 | 是 | 否 | 否 | 补标记 | 是 |
| 只补挂着 14 的档 + 对白条件 | 是 | 否 | 否 | 保留 | 是 |

在 Windows x64、Python 3.13.5 下进行了两轮完整回放，第二轮独立从原任务文本构建每个方案。两轮的任务状态和对白观测逐项相同。仓库附第二轮摘要。

这里的“误触发”用原对白任务的触发记录和随之增加的角色状态交叉检查，两者必须一致。没有通过识别屏幕文字打分。以受损档和上游降落补救为例，底层状态可以解释延迟。

| 观测点 | 14 进行中 | 14 已完成 | 曾进入目标区域 | 补救任务已触发 |
| --- | --- | --- | --- | --- |
| 重新加载 | 1 | 0 | 0 | 0 |
| 再降落一次 | 1 | 0 | 1 | 1 |
| 再降落两次 | 0 | 1 | 1 | 1 |

## 如何从真实修复提取这个案例

- [上游 #12739](https://github.com/endless-sky/endless-sky/pull/12739) 记录了任务 15 先结算、清掉任务 14 所需标记的情况。修复删除了清标记的操作。[上游 #12743](https://github.com/endless-sky/endless-sky/pull/12743) 随后加入了针对旧档的降落补救。测试使用 [该提交中的任务块](https://github.com/endless-sky/endless-sky/blob/19deb5a2d6a64af9f5f547eb8f65b52e6a0d8951/data/successors/successor%202%20ghosts.txt#L1460-L1469)。
- [有限模型](__init__.py) 把两项任务抽象成一次检查和一次清除。Asterloom 搜出无法继续的前缀和可完成的顺序。[回放脚本](replay.py) 据此排列合成存档中已接取的任务，再交给官方引擎结算。顺序来自存档里的任务列表，玩家不需要手动选择交付顺序。
- 两项任务都已满足途经点，目的地简化为 Earth。原清除逻辑下，15 在前产生受损档 `stuck`，14 在前产生已完成但无标记的 `finished`。取消清除后重放 15 在前，得到已完成且有标记的 `marked`。三个快照都从引擎写出的存档读取。每个方案重用相同字节，另有一个只接取了 14 的在队对照。
- `prevention_only` 对已产生的快照不补救。`upstream` 移植原降落任务。`active_only` 额外要求 14 仍在进行。两个 `_guard` 方案分别在这些基础上给原对白的触发条件增加“15 尚未完成”。只修改临时解压目录。
- 对白会暂停流程，因此任务结算时禁用这段对白，再用独立副本分别检查读档后第一次起飞、两次降落后的起飞。这是三个分开的观测，不能推断玩家经历了同一段连续游玩。一次完整运行包含 3 次存档准备、5 次在队对照、5 × 3 × 3 次结算或对白测试，共 53 次引擎调用。

## 用官方引擎重新测量

Windows x64，需要可运行游戏的桌面环境。从仓库根目录执行。下载的是 [官方便携版本](https://github.com/endless-sky/endless-sky/releases/tag/v0.11.3) 和指定版本的任务文件，脚本核对压缩包、程序、任务文件的 SHA-256。游戏约 371 MB，程序会从临时目录启动，使用独立配置和存档目录。每次请为 `--out` 指定一个尚不存在的路径。

```powershell
New-Item -ItemType Directory -Force -Path artifacts/ghosts
curl.exe -fL "https://github.com/endless-sky/endless-sky/releases/download/v0.11.3/EndlessSky-win64-0.11.3.zip" -o artifacts/ghosts/complete.zip
curl.exe -fL "https://raw.githubusercontent.com/endless-sky/endless-sky/19deb5a2d6a64af9f5f547eb8f65b52e6a0d8951/data/successors/successor%202%20ghosts.txt" -o artifacts/ghosts/fixed.txt
python -m benchmarks.ghosts.replay --zip artifacts/ghosts/complete.zip --migration-source artifacts/ghosts/fixed.txt --out artifacts/ghosts-run
python -m benchmarks.ghosts.review --report artifacts/ghosts-run/report.json --check-traces --policy preserve_finished
```

`--check-traces` 会核对本次保存的输入、引擎写出的存档、标准输出和错误日志。快照哈希用于同一轮内配对。不同运行的耗时和存档哈希可能不同。每行的 `seconds` 包括该存档的结算和两次对白检查，未计入准备和在队对照。仓库只附测量摘要，原始日志留在本地。CI 测试离线判分和输入校验。

## 结论的边界

这里只复现了一个历史机制。使用合成角色、简化过的活动任务和游戏原有的对白逻辑。没有完整跑通战役，没有使用真实玩家受损存档，也没有验证当前版本仍有此问题。已完成存档的保护限于表中的观测字段。两种实验补丁还需要维护者判断是否符合剧情。

这个案例已公开答案，只用于开发和演示。**尚未进行模型对比。** 下一次盲测要检验模型能否在两次测试机会内主动选中能区分两种修复的存档和时刻。按任务家族隔离，隐藏历史补丁和判分规则，保留正常行为的反例。把固定规则、直接给出两次测试的模型、看完第一次执行反馈才选择第二次测试的同一模型放在相同预算下比较。记录能被引擎复现的故障、漏报、误报、时间和调用成本。
