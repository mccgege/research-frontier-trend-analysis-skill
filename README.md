# research-frontier-trend-analysis-skill

研究前沿与趋势分析 Skill：把"现在做到哪、往哪走、哪里还空着"的判断，做成可复跑、可核验的流水线。

## 解决什么问题

在给定文献语料上做趋势分析时，常见的失败模式有明确的结构性根源——年度口径、主题谱系、方法首创和空白排除没有被编码成机器可检查的中间产物：

| 常见失败模式 | 本 Skill 的机制 |
| --- | --- |
| 把检索结果前几条当"前沿" | 代表作五通道召回（高影响 / 谱系桥接 / 方法首创 / 新兴 / 影响），新兴通道设最短时间跨度门槛 |
| 把关键词热度当"趋势" | 双口径年度计数 + 三种切法复现 + 措辞随证据强度降级（n<8 禁用"趋势"） |
| 把术语改名当"新兴主题" | 五层主题区分 + 别名表归并 + 改名 / 分裂事件候选须证据复核 |
| 把最高被引当"代表作" | 综述显式排除出方法首创通道；首创须先例检索，只写"本次检索范围内最早" |
| 把"没检索到"当"研究空白" | 空白先二分（阅读覆盖缺口单独路由），三通道准入要求正向证据 + 反证排除 + 关闭条件 |
| 结论无法回链复核 | claim_id + support_relation 证据矩阵，产物经 claim_id 引用证据，机器校验闭环 |

## 设计原则

- 薄控制面。SKILL.md 只承载执行清单与预算策略（7.4KB）；逐阶段细则在 references/stage-playbook.md 按需读取，统计、口径与校验全部由纯标准库脚本完成。
- 可复跑、可核验。每个统计产物可由第三方用同一语料重跑复现；每条结论回链原文定位；每个空白候选附排除证据。
- 措辞跟着证据走。样本量、口径可比性、变点复现都直接约束结论强度，不产出超出证据的表述。
- 保底交付优先。任务开始即生成结果骨架，逐阶段增量更新；预算内置快路径（材料 ≥5 个时脚本串联一次调用）；任一阶段失败都有手工替代路径与部分交付声明。
- 非空交付。闸门收紧时产物不清空：未过空白闸门的候选以 not-assessable + blocked_reason 交付，代表作缺字段以 field_status 标注保留；小语料（≤12 作品）代表作必填自动降为核心 4 项。

## 八阶段流水线

| 阶段 | 脚本子命令 | 主要产物 |
| --- | --- | --- |
| 1 任务契约 | bootstrap | result.json 保底骨架（带入契约字段与 case_id） |
| 2 语料规范化 | normalize | date_events、版本归并、逐记录筛选台账、覆盖报告与流程计数勾稽 |
| 3 时间趋势 | trend | 双口径计数表、变点候选（复现标记与伪候选剔除留痕）、剔除非法日期的敏感性对照 |
| 4 主题演化 | theme | 主题节点、跨窗连续性边、别名冲突与分裂候选标记 |
| 5 代表性工作 | reps | 五通道候选池、字段分档（小语料核心 4 项 + field_status 标注保留）、通道覆盖检查 |
| 6 研究空白 | gaps | 通过矩阵 + not-assessable 候选（附 blocked_reason）+ 判伪候选留痕 + 阅读覆盖缺口路由 |
| 7 证据回链 | 模板约束 | evidence_matrix：claim_id、locator、quote、support_relation、conflict_pair |
| 8 组装与校验 | manifest / validate_result | run_manifest（参数、口径、哈希）+ 契约与回链终检 |

## 目录结构

```
research-frontier-trend-analysis-skill/
├── SKILL.md                  # 主文档（入口）：流程、规则与调用方式
├── CHANGELOG.md              # 版本演进记录
├── GITHUB_URL.txt            # 仓库地址
├── references/               # 8 篇方法与细则参考（含 stage-playbook 逐阶段细则）
├── scripts/
│   ├── pipeline.py           # 流水线：bootstrap / normalize / trend / theme / reps / gaps / manifest
│   └── validate_result.py    # 契约形状、回链闭环与质量检查
├── templates/                # 语料 / 别名 / 抽取表 / 证据矩阵 / 结果 5 个模板
├── examples/                 # 最小走查示例
└── tests/                    # 回归测试与对抗、边界语料
```

## 快速开始

依赖 Python 3.8+，零第三方依赖（纯标准库）。

```bash
# 一键回归（101 项断言）
python tests/run_tests.py

# 流水线子命令：从 corpus.json 读取，写到 --out 目录
python scripts/pipeline.py normalize --corpus corpus.json --out out/
python scripts/pipeline.py trend    --corpus corpus.json --out out/
python scripts/pipeline.py gaps     --input gaps_input.json --corpus corpus.json --out out/
python scripts/pipeline.py manifest --work out/ --out out/

# 结果校验：契约形状、幽灵引用、claim_id 闭环
python scripts/validate_result.py --result result.json --case case.json --corpus corpus.json
```

集成提示：脚本一律以所在目录的绝对路径调用（先解析出安装目录再拼接命令），避免运行时工作目录差异导致脚本不可达。

## 输入与输出

输入：案例任务说明、文献语料 corpus.json（记录含 record_id、date_events、topics、version_of 等字段，见 templates/corpus-template.json）、可选别名表。

输出：result.json（契约字段 + case_id + status + uncertainty + change_log + rejected_gaps；未过闸门的空白候选以 not-assessable + blocked_reason 保留在 research_gaps），以及可独立复算的中间统计产物（计数表、候选清单、筛选台账、运行清单等）。

## 测试与跨平台

tests/run_tests.py 共 101 项断言，覆盖：版本链传递归并、同作品多日期取最早、末年 partial 与超快照窗、日期格式容错、重复与缺 ID 记录、断链与成环、全文可得性四级分级、gaps 枚举校验与路由（判伪拒绝 / 未过闸门降级 not-assessable）、主题分裂候选与同名异义、新兴通道时间跨度门槛、小语料降档标记、校验器对抗样本（纯空白键值、幽灵 record_id、claim_id 闭环、冲突对标注语义、非布尔误写形态、分档豁免与 not-assessable 最小形态、字符串列表契约字段）、SKILL.md 与全包文档一致性等。

已在 Windows（Python 3.12 / 3.13）与 Linux（Python 3.10.6）验证行为一致。

## 文档地图

| 文档 | 内容 |
| --- | --- |
| SKILL.md | Skill 主文档（执行清单与预算策略），从这里开始 |
| CHANGELOG.md | v0.1 → v0.5 全部修订与理由 |
| references/ | 逐阶段细则、日期与版本语义、时间方法、主题谱系、代表作遴选、空白裁决、失败处理、对照协议 |
| templates/ | 各阶段输入输出模板 |
| examples/ | 端到端最小示例 |
| tests/ | 一键回归与边界语料 |
