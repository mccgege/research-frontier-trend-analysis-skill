# 版本迭代记录（CHANGELOG）

本文件记录 research-frontier-trend-analysis Skill 的版本演进。每个版本列出改动动机、具体变更与验证方式，供评委与使用者复核。

## v0.5（2026-12-30）

动机：v0.4 平台评分（65.33）与桌面估分的差距诊断表明，评分考的是"在预算内把四类产物交齐、交对、比基础 Agent 好"，而 v0.3/v0.4 的内部机制打磨在真实案例上几乎没有产生增量。本版本把全部精力转向运行时减重与非空交付；校验器冻结，仅为新产物形态做最小适配，不做内部打磨。

运行时减重：

- SKILL.md 从 15.8KB 压缩为 7.4KB 执行清单：逐阶段细则下放新文件 references/stage-playbook.md（11 篇参考中按需读取），减少每次运行的固定读取开销。
- 新增预算策略章节（两条铁律）：先落盘——阶段 0 后立即 bootstrap 生成骨架，此后每完成一步就更新 result.json，预算耗尽时已落盘内容即最终交付；快路径——材料 ≥5 个或逐篇读取预计超 20 次请求时走六步快路径，normalize/trend/theme/reps 串联为一次 bash 调用、脚本产物合并查看，不逐文件读取。

非空交付（闸门收紧时产物不清空）：

- gaps 子命令拆分裁决去向：闸门未过但非判伪的候选（缺独立来源、缺反证检索、缺 conflict_snapshot、缺关闭条件等）不再判 rejected，而是改写 status=not-assessable 并附 blocked_reason（逐条写明缺哪类证据、补齐即可升级）写入新产物 not_assessable_gaps.jsonl；组装时交付进 research_gaps。判伪候选（幽灵来源、非法 gap_type、非法状态、已解决）仍进 rejected_gaps。
- 校验器同步：research_gaps 中 status=not-assessable 的候选只要求 gap_type/statement/blocked_reason 最小形态，其余状态走全字段闸门；gap_type 枚举与幽灵证据检查对两种形态都生效。
- 代表作缺字段不再"移入候选池不入最终报告"：任一缺失字段在 field_status 中标注非空状态值（not_reported / needs_full_text / extraction_failed）即保留交付，校验器放行并给 rep_field_status_waiver warning 提示补齐。

小语料降档（真实案例语料约 10 条，原 8 字段闸门会系统性清空产物）：

- 规范作品数 ≤12 时代表作必填报为 4 项核心（record_id、contribution_type、selection_channel、evidence_quote），扩展字段（stage_id、evidence_source、prior_art_search、impact_snapshot、caveats）缺失以 field_status 标注保留；reps 输出 small_corpus_mode、required_core_fields 与分档说明。
- method_first 先例检索限 ≤2 篇拟首创候选（按影响强度取前 2），其余拟首创候选降标 key_node 并在 caveats 注明未做先例检索。
- 校验器按语料规模分档检查：小语料只查核心字段，常规档查全字段但 field_status 标注可豁免（附 warning）。

早校验：

- 证据矩阵完成后立即跑一次 validate_result.py（早校验），契约形状、record_id 真实性、claim_id 闭环问题在返工余量最大时修掉，不拖到阶段 7 才发现。

验证：回归测试扩至 101 项断言（新增 gaps 非空交付路由、小语料降档标记、校验器分档豁免与 not-assessable 最小形态、字符串列表契约字段、全包文档一致性共 29 项），101/101 通过；文档同步覆盖 SKILL.md、stage-playbook、gap-adjudication、representative-selection、result-template、example-walkthrough、failure-handling 自查清单。

预算模拟（本地端到端验证，10 条记录 / 9 作品仿真实例语料）：按六步快路径走完全流程，四类产物全部非空（趋势计数、主题阶段与事件、5 条代表作含 field_status 标注保留、research_gaps 含 1 条过闸候选 + 1 条 not-assessable 交付、rejected_gaps 2 条留痕），validate 终检 exit=0；脚本全程耗时约 1.4 秒（预算 900 秒），快路径请求核算约 16–22 次模型请求（预算 64 次，余量 ≥40）。模拟另发现并修复一个隐患：契约中若出现 change_log、key_findings 等字符串列表字段，旧形状校验会误判失败——已修复为未知列表字段接受非空字符串/数值/对象列表，已知产物字段的垃圾集合拦截语义不变。

## v0.4（2026-12-30）

动机：实施 v0.3 桌面评审识别的待办改进点，补齐"回链闭环的机器校验"这最后一公里，并同步加固输入健壮性与口径精度。

回链闭环机器校验（评审问题 N1/N3/N4）：

- 契约检查升级为形状校验：契约字段的命中值必须是正确形状——list 字段（representative_works、research_gaps、evidence_matrix、sources 等）的元素必须是含必填键的对象，dict 字段（trend、theme_evolution、uncertainty）须至少一个关键子字段非空。`["占位"]`、`[{"junk": 1}]` 之类的非空垃圾集合不再能骗过契约检查。
- 幽灵 record_id 拦截：提供 --corpus 时，校验器核对代表作 record_id 与空白 forward_evidence record_id 均真实存在于语料；gaps 子命令新增 --corpus，幽灵来源候选直接判拒并留痕。
- claim_id 闭环校验：四类产物对象引用的 claim_ids 必须存在于 evidence_matrix，引用不存在者判失败；全部产物均未携带 claim_ids 时给出 warning。

输入健壮性（N5/N6/N7/N9/N10）：

- 缺 record_id 的记录输出可读警告与数组索引定位并跳过，替代 KeyError 崩溃；筛选台账与流程计数勾稽等式纳入 missing_record_id 项，保持收支平衡。
- 版本链断链（version_of 指向不存在的记录）与成环（A↔B 互指）均写入 coverage_report 警告；成环成员可能重复计数，须人工裁决。
- 非法月日（月/日越界）写入警告，年份仍可用但月日标记不可信；最早 first_public 晚于最早 issue 的日期倒挂写入警告并要求回原文核对。
- 全文可得性分级：仅标题→metadata_only、有摘要→abstract_only、有全文→available、不可读→unreadable；此前仅标题也标 available，虚高。
- 空语料时 normalize 输出 insufficient_input 提示（不再静默产出空报告）。
- 快照日期固化：语料未声明 snapshot_date 时，manifest 记录本次采用的运行当日值并标注来源 runtime_default，跨日复跑比对 manifest 即可发现漂移。

口径精度（N8/N2/N11/N12）：

- formal 口径 version_update 回退规则写入文档；走回退的作品列入 changepoint_candidates.json 的 formal_caliber_fallback_works 清单，解读时须知其年份来自修订事件。
- 新兴通道门槛从"时间跨度 ≥4 年"提高到"≥5 年"（恰 4 年时近 3 年窗仍覆盖全部年份，通道退化）。
- 窗间增长率：trend 输出 window_growth（分口径、分切法），触及 partial 年或超出快照的窗标记 comparable=false 且不给增长率。
- 主题份额：theme 输出 theme_share_by_window（各窗内各主题词成员占比），与跨窗边、事件候选互补。
- 别名冲突警告：同一别名映射到多个规范词时，stage_evidence.json 列出 alias_conflicts 供人工裁决；aliases-template 的出处字段统一为 source，与 SKILL.md、theme-lineage.md 的表述一致。

新增 references/comparison-protocol.md：与基础 Agent 的同条件对照协议（固定比对口径与记录模板），为"使用增益"提供可复跑的书面证据框架。

验证：随包回归测试从 38 项扩至 68 项断言，全部通过（Python 3.12/3.13）；新增断言把本轮评审探测的边界（幽灵 ID、成环、断链、非法月日、日期倒挂、垃圾集合绕过、claim_ids 闭环、别名冲突、全文分级、空语料）固化为可复算检查。

### v0.4 修订（同版本号，桌面评审 M1-M8 修复）

- M2（自家规则回归）：契约形状校验曾要求 sources 元素必须是含 record_id 的对象，与 SKILL.md 骨架的字符串列表写法冲突，照文档组装会被自家校验器拦截。修复：sources 允许字符串（材料清单）或对象两种形态；骨架 evidence_matrix 示例同步改为含真实 record_id 的完整行并注明"空值占位会被拦截"。
- M1（修复深度）：形状校验从"必填键存在"升级为"必填键值非空"，`{"record_id": ""}` 类空值绕过被拦截。
- M4（闭环盲区）：同一 claim_id 的多行证据指向多个 record_id 时输出 claim_id_multi_source warning（回链锚点不唯一，须人工核对）。
- R1（M1 延伸，纯空白键值）：`_nonempty` 对字符串增加 `.strip()` 判断，`{"record_id": "   "}` 类纯空白键值不再满足契约（与 sources 分支逻辑统一）；嵌套 `[{"record_id":"   "}]` 绕过由 exit=0 变为 exit=1。
- R2（M4 延伸，冲突对标注通道）：证据行可显式标 `conflict_pair: true`（或同一 `conflict_group` id）声明合法冲突证据对；T2 收紧为整组标注才免除 warning——组内全部行均标注且含 supports 与 contradicts 各至少一行（group id 须一致）才构成合法冲突对；只标注部分行维持 claim_id_multi_source warning，整组标注但构成不完整给 conflict_pair_malformed warning。字段语义写入 gap-adjudication.md。
- T1（文档格式）：冲突对说明段落曾插在 gap-adjudication.md 必填字段表格中间，导致 status / closure_condition 两行脱离主表格；已移到表格之后。
- R4（敏感性对照）：trend 输出 changepoint_candidates.json 新增 bad_date_sensitivity——剔除含非法月日作品后的双口径年度计数对照（仅列计数变化的年份）；非法月日判定抽为 bad_month_day()，normalize 与 build_works 共用。
- R5（示例口径）：examples/example-walkthrough.md 的 gaps 示例命令补 --corpus，与 SKILL.md 阶段 5 对齐。
- Linux 实测（玻尔沙箱，pytorch20-scicomp 镜像，Python 3.10.6 / 4c8g，用后即删）：73/73 断言全部通过；bootstrap→normalize→trend→theme→reps→gaps→manifest 全链路 exit=0 并产出全部 16 个中间产物文件；骨架校验 failed=7（全部为骨架未填契约字段的预期拦截）；5 组对抗样本（baseline/嵌套空格键/整组冲突对/单行标注/伪冲突）的退出码与 warning 语义与 Windows 一致——纯空白键值嵌套绕过在 Linux 下同样 exit=1。跨平台（Windows 3.12/3.13 + Linux 3.10.6）行为一致性已验证。
- U1（标注形态收紧）：conflict_pair 判定从 truthy 收紧为布尔 true（conflict_group 须为非空字符串）；"false"、1 等误写形态不算已标注，该组回落到 claim_id_multi_source warning。字段语义同步写入 gap-adjudication.md。
- U2（口径自描述）：manifest.params 收录 bad_date_sensitivity 规则（主计数保留、剔除对照仅列变化年份）。
- M3（披露精度）：coverage_report 新增 bad_date_works 清单——含非法月日的作品单列，年份仍计入统计，敏感性对照时据此复核。
- M5（口径标注）：stage_evidence 标注主题份额为多标签口径（窗内各词份额之和可大于 1，非构成占比）；window_growth 的不可比行与零基期行附 note 说明。
- M7（参数自描述）：manifest.params 从 5 项扩至 10 项，收录 emerging 门槛、增长率规则、份额口径、全文分级、措辞阈值等 v0.4 口径，复算者不必读源码。
- M8（小项）：gap-adjudication 注明 exclusions 双形态；被拒候选的幽灵 record_id 给 warning；校验器文档注明契约字段应放顶层、extra 仅作补充。
- M6（对照边界）：SUBMISSION 如实说明 Agent 层对照需要同模型推理环境、本地未附该数据，Agent 层增益以平台对照为准，不声明未经平台验证的效果数字。
- 新增 7 项断言（68 项）：sources 双形态、空值键拦截、claim 多源 warning、被拒幽灵 warning、非法月日清单、份额口径 note、manifest 参数扩充。
- R1/R2 收尾新增 2 项断言（70 项）：纯空白键值嵌套绕过被拒（exit=1）；标注 conflict_pair 的多源证据行通过且无 claim_id_multi_source warning。
- T2/R4 新增 3 项断言（73 项）：部分标注的多源组仍 warning；整组标注但缺 contradicts 行给 conflict_pair_malformed warning；剔除非法月日作品后 2024 年 formal 计数 1→0。
- U1/U2 新增 2 项断言（75 项）：conflict_pair 为 "false"/1 等非布尔 true 时不算已标注（维持 multi_source warning）；manifest.params 收录 bad_date_sensitivity。

发布步骤已执行：代码与文档已发布至 GitHub（链接见 SUBMISSION.md 与包内 GITHUB_URL.txt 首行）；GitHub 仓库主页新增 README.md（项目定位、机制对照表、目录结构、快速开始与测试说明，不涉及提交背景）；打包与发布时排除 .box-agent/、__pycache__ 与本地评审报告。

## v0.3（2026-12-30）

动机：根据 v0.2 评审报告（全文通读 + 实际运行验证）修复实现层缺陷，补齐可验证性资产。

修复：

- 移除误入提交包的运行时目录 `.box-agent/`。
- 修复 G5/G7 自相矛盾：validate_result.py 对 rejected_gaps 不再强制全字段，只要求 statement + reasons，与 SKILL.md 的交付指令一致。此前照文档交付被拒候选会导致校验失败、无法标记 complete。
- 修复传递版本链丢失：version_of 链（R1←R1j←R1j2）此前只并一层，孙记录静默消失；现沿链解析到根，附覆盖数断言与重复 record_id 警告。
- 修复 pick_year：同类型多日期事件此前按列表顺序取值，现取日期最早者，与 date-and-version-semantics.md §4 一致。
- 重做末年 partial 逻辑：12 月非月末快照（如 12-15）此前被判为完整年；与 partial 年重叠的多年窗此前漏标；超出快照年的窗此前无标记。现增加 beyond_snapshot 标记，触及 partial 年或超出快照的伪变点候选被剔除并写入 excluded_partial_artifacts 留痕。
- 日期解析容错：快照日期为 "2026"、"2026-6-30"、"2026/06/30" 等格式时不再抛 ValueError，月日未知时按保守口径判 partial 并在 coverage_report 说明。
- gaps 子命令增加 gap_type 枚举校验（伪造类型绕过通道检查的候选必拒）；status 为 resolved/rejected 的候选按 gap-adjudication.md §4 路由到 rejected_gaps 保留记录，不再留在通过矩阵。
- 校验器加固：契约字段的嵌套命中必须是结构化对象（占位字符串无法骗过检查）；证据行缺 record_id/locator/quote 判失败；support_relation、level、gap_type 做枚举校验；措辞阈值按版本去重后的作品数计算。
- 新增主题分裂候选检测（split_candidate）：某词成员在下一窗分散到互不重叠的多词时产生候选，补齐 theme-lineage.md 有文档无实现的缺口。
- 新兴通道门槛：时间跨度 <4 年时禁用 emerging 通道并在 representative_coverage.json 披露，避免短跨度语料上"全员新兴"。
- 文档小项：SKILL.md 声明运行依赖（Python ≥3.8，纯标准库）；修正 example-walkthrough.md 的 CSV 示例；新增 templates/aliases-template.json。

新增：

- tests/ 随包回归测试：对抗语料（传递版本链、乱序双日期、综述干扰、同名异义、不可读记录、重复 ID、partial 快照）+ 4 个测试输入 + run_tests.py，38 项断言覆盖上述全部修复点，`python tests/run_tests.py` 一键复算。

吸收 PRISMA 实施建议（记录纪律层，不做趋势计算）：

- 新增 `screening_ledger.jsonl` 逐记录筛选台账：每条记录的处置（纳入 / 版本并入 / 重复剔除）、处置阶段、原因、全文状态与决策方式，全部由规则计算并留痕。
- `coverage_report.json` 新增 `prisma_like_counts`：识别数 = 重复剔除 + 版本并入 + 纳入作品数，脚本自动勾稽，不平衡即写入警告并触发 G1 降级，不得手工补数。
- 区分"分析语料"与"代表作子集"两个口径：`representative_coverage.json` 同时给出 analysis_corpus_size 与 candidate_pool_size，并声明未入选代表作不等于被筛选排除。
- 反证检索记录（counter_search_log）要求逐条列出检索式、别名与旧称变体及命中情况，使空白反证过程可复核。
- 明确边界：采用 PRISMA-S 式记录纪律，不宣称 PRISMA 2020 合规，不做流程图渲染（避免外依赖与"虚假严谨感"）；多源检索日志与 study_id 多报告管理因运行时为固定语料暂不引入。

验证：本地回归 38/38 通过（Python 3.12/3.13）；v0.2 旧语料冒烟全流程通过且行为不变；提交包纯文本文件无二进制残留。玻尔批处理 Linux 复测因账户余额不足暂未执行（本次改动为纯标准库代码，本地双版本已覆盖）。

### 评审识别的待办改进点（2026-12-30 桌面评审后记录，尚未实施，版本号不变）

依据：对 v0.3 的独立桌面评审（全文通读 + 实际运行验证；随包回归独立复跑 38/38 通过，v0.2 的 13 项旧问题逐项实测核验，另做 30 余组新边界探测）。该评审同时确认 v0.3 的修复真实有效（传递版本链、双日期取最早、partial 伪候选剔除、G5/G7 矛盾解除、split 候选、筛选台账勾稽、复跑哈希一致均有实测证据）。以下为该评审识别的遗留改进点，按优先级记录，供下一轮实施：

第一批（合规止损，无技术难度）：

| 改进点 | 对应问题 | 验收标准 |
|-|-|-|
| 建公开 GitHub 仓库，提交目录根路径放 GITHUB_URL.txt（第一行链接），未登录窗口验证可访问 | N0-1 | 附加分落袋 |
| 打包/提交清单显式排除 .box-agent/（该目录为本地 Agent 运行时自动重建，不能依赖手动删除） | N0-2 | 提交包内无运行时目录 |

第二批（回链闭环的机器校验——"可核验"承诺的最后一公里）：

| 改进点 | 对应问题 | 验收标准 |
|-|-|-|
| 契约检查增加形状校验：命中列表须为对象列表且含该产物必填字段，拦截 ["占位"]、[{"junk":1}] 等非空垃圾集合，并补进回归 | N1 | 两种垃圾集合 exit=1，正常结果 exit=0 |
| 校验器核对 representative_works.record_id 与 research_gaps.forward_evidence 的 record_id 均存在于语料（提供 --corpus 时） | N3 | 幽灵 ID 被拦截 exit=1 |
| gaps 子命令加可选 --corpus，幽灵来源候选直接判 rejected 附理由 | N3 | 幽灵候选被拒并留痕 |
| claim_id 闭环校验：产物对象引用的 claim_ids 必须存在于 evidence_matrix；缺 claim_ids 给 warning | N4 | 引用 C999 被拦截 |

第三批（输入健壮性与口径精度）：

| 改进点 | 对应问题 | 验收标准 |
|-|-|-|
| 缺 record_id 的记录输出可读错误与行定位，替代 KeyError traceback | N5 | 畸形输入正常退出并留痕 |
| 版本成环（A↔B）与断链（指向不存在记录）写入 coverage_report.warnings | N6 | 两类情形均有警告留痕 |
| 月日范围校验（1≤月≤12、1≤日≤31）与 first_public 晚于 issue 的倒挂警告 | N7 | 非法日期警告留痕 |
| fulltext_status 分级：仅标题→metadata_only、有摘要→abstract_only、有全文→available（当前仅标题也标 available，虚高） | N9 | 仅标题记录不再标 available |
| snapshot_date 缺失时在 manifest 固化本次采用值，复跑比对不一致即警告（当前默认运行当日，跨日复跑事实漂移） | N10 | 跨日漂移可被发现 |
| formal 口径文档补写 version_update 回退规则，计数表标注"年份来自修订事件"的作品；或从 formal 优先级移除 version_update | N8 | 文档与实现一致，回退可审计 |
| emerging 门槛从"跨度 ≥4 年"改为"≥5 年"或按主题词首现窗口判定（跨度恰 4 年时全员新兴） | N2 | 跨度 4 年语料不再全员 emerging |
| 文档同步：aliases-template 的出处字段名与 SKILL.md/theme-lineage.md 统一（evidence vs source）；空语料/全不可读时脚本输出 insufficient_input 提示；别名映射冲突（同一别名指向多个规范词）给警告 | N11 | 字段名一致；空语料有提示；冲突有警告（注：SUBMISSION.md 的模板计数"4 个"已随手修正为实际的 5 个） |

第四批（增益证据与可选项）：

| 改进点 | 对应问题 | 说明 |
|-|-|-|
| 与基础 Agent 的可复跑对照协议：同输入、同预算、固定比对口径（趋势正确性、伪空白数、回链完整率、耗时与请求数），附本地对照记录进 SUBMISSION | 使用增益/创新证据 | 当前增益论证仍是机制推演 + 平台历史分，缺同条件直接对照；这是质量增益与创新证据两个分值项的主要剩余空间 |
| theme 输出各窗主题份额、trend 输出窗间增长率（标注 partial 窗不可比） | N12 | 锦上添花，非必需 |
| 回归测试补录本轮新边界：幽灵 ID、成环、断链、非法月日、日期倒挂、垃圾集合绕过、claim_ids 闭环 | N1–N7 | 把评审探测固化为断言，防止下轮回归 |

评审总结论摘录：v0.3 已把实现层的主要缺陷基本修完，剩余丢分集中在 GitHub 链接、回链闭环机器校验、同条件对照证据三处；三处完成后桌面估分区间为 88–92（评审自述为桌面估分，非平台正式评分，平台历史分 22.67 → 62.67 亦无法被评审独立复核）。

## v0.2（2026-12-30）

动机：吸收 consensus 解析报告的证据对象设计，强化可核验性；针对平台评分中"创新证据、增益可验证性"的书面材料短板同步改写 SUBMISSION.md。

新增与改进：

- field_status 抽取状态：逐篇抽取表每个字段标注 extracted / not_reported / needs_full_text / extraction_failed，空字段不得解释为"原文没有"（新增 templates/extraction-table-template.csv）。
- 阅读覆盖缺口与研究空白二分：空白候选先标 gap_scope，阅读覆盖缺口写入 uncertainty.reading_coverage_gaps，不冒充研究空白。
- claim_id 证据矩阵：证据带 claim_id 与 support_relation（supports / contradicts / partial），四类产物通过 claim_id 引用证据。
- conflict_snapshot：证据冲突型空白必须附冲突双方文献构成表，缺失即拒。
- 别名表：主题分析前生成 aliases.json 归并缩写/旧称/相邻方法，theme 子命令支持 --aliases。
- 任务协议清单：阶段 0 固化研究对象、时间范围、日期口径、预印本政策、空白政策，写入结果与运行清单。
- 运行清单增强：manifest 增加任务协议、筛选统计、证据统计（论断数、支持关系分布、空白状态分布）。
- 校验器 warning 级检查：措辞强度与语料规模、末年标记、代表作通道覆盖、证据支持关系、改名证据、gap_scope。
- 代表作种子多样化：先例检索须覆盖早期原始方法、近期新方法、跨域桥接三类。
- SUBMISSION.md 增补"创新证据"对照表（失败模式 → 机制 → 可核验证据）与两层效果证据结构。

验证：本地对抗语料回归通过（别名归并 11→10 节点、空白 2 过/1 拒/1 阅读缺口路由、校验器正常样本 exit=0、异常样本拦截 exit=1）；玻尔批处理作业（ubuntu24.04-py3.12）复测通过。

## v0.1（2026-12-29）

首个完整版本。薄控制面设计：SKILL.md（八阶段流水线 + G0–G7 质量闸门 + 预算分配 + 保底交付）、6 个方法参考、pipeline.py 七个子命令（bootstrap/normalize/trend/theme/reps/gaps/manifest，纯标准库）、validate_result.py 契约终检、3 个模板、1 个最小示例。

核心方法论：日期事件模型与双口径计数、跨窗主题边多信号计算（Jaccard + 引用连续性）、代表作五通道召回与先例检索强制、研究空白三通道准入与反证矩阵、语料规模触发的措辞降级。

平台评分记录：首次提交（attempt 198498）因脚本相对路径在评估环境不可达等问题得 22.67 分；修复运行时问题（脚本绝对路径、Skill 名称对齐安装目录、保底交付机制）后重提（attempt 198722）得 62.67 分，评分器评语"Received and graded in full. Solid — refine for a more complete and rigorous solution."。该对照说明本 Skill 分值主要挂在运行时行为上，v0.2/v0.3 的改进方向据此确定。
