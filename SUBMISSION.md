# SUBMISSION

## 好任务

科研人员判断一个方向"现在做到哪、往哪走、哪里还空着"，靠的不是一次检索，而是把同一主题下跨年份、跨子领域的文献放在一起看。现有 Agent 的常见失败模式很具体：把检索结果的前几条当"前沿"，把关键词热度当"趋势"，把术语换说法当"新兴主题"，把最高被引当"代表作"，把"没检索到"当"研究空白"。这些错误的共同根源是：年度口径、主题谱系、方法首创和空白排除没有被编码成机器可检查的中间产物。本题要求把这些判断做成可复跑、可核验的 Skill，让每条结论都能回到原文，让每个空白都有排除证据。这是一个真实、高频、可检查的任务，值得做的理由是它直接决定趋势分析能否进入真实科研流程。

## 好作品

本作品是一个薄控制面 Skill（research-frontier-trend-analysis-skill，研究前沿与趋势分析；评估器安装目录为 /skills/weekly-skill），由 SKILL.md、8 个方法与细则参考、2 个纯标准库脚本（7 个流水线子命令 + 1 个校验器）、5 个模板、1 个最小示例和 1 套随包回归测试（tests/，101 项断言，`python tests/run_tests.py` 一键复算）组成。版本演进见 CHANGELOG.md。代码与文档发布于 GitHub：https://github.com/mccgege/research-frontier-trend-analysis-skill

关键流程为八阶段流水线：任务契约（抄录 output_contract，并立即用 bootstrap 生成保底 result.json 骨架，此后逐阶段增量更新）→ 语料规范化（版本去重、日期事件、覆盖报告；字段按可得性填写，脚本对缺失自动降级）→ 时间趋势（双口径计数、三种切法、变点候选复现标记）→ 主题演化（五层区分、八类事件、跨窗边计算）→ 代表性工作（五通道召回、字段要求按语料规模分档、先例检索限拟首创候选）→ 研究空白（三通道正向证据+必做排除、生命周期六状态、非空交付）→ 证据回链（结论三级措辞，完成后早校验）→ 输出组装与校验（run_manifest 复跑清单 + 契约校验器）。脚本调用一律使用 Skill 安装目录的绝对路径（/skills/weekly-skill），避免运行时工作目录差异导致脚本不可达；脚本失败时有手工最低统计的替代路径，保证部分结果仍可交付。SKILL.md 本体压缩为执行清单（7.4KB），逐阶段细则在 references/stage-playbook.md 按需读取；预算策略内置两条铁律（先落盘、材料 ≥5 个走六步快路径），保证 64 次请求 / 900 秒预算内交付完整四类产物。

v0.2 在上述流程上增加证据对象增强：逐篇抽取表为每个字段登记 field_status（extracted / not_reported / needs_full_text / extraction_failed），空字段不得解释为"原文没有"；空白候选先二分为阅读覆盖缺口（写入 uncertainty）与研究空白（进三通道裁决），证据冲突必须附 conflict_snapshot（冲突双方文献构成）；证据矩阵使用 claim_id 与 support_relation（supports / contradicts / partial）绑定论断与引句；主题分析前生成别名表归并旧称与缩写；任务协议清单（对象、时间、口径、预印本政策、空白政策）写入结果与运行清单；校验器在契约检查之外增加 warning 级质量检查（措辞强度、末年标记、代表作通道覆盖、证据支持关系、改名证据、gap_scope）。

v0.3 在 v0.2 之上补齐实现严谨性与记录纪律：修复传递版本链丢失、同作品多日期取值、末年 partial 漏标与超快照窗、日期格式崩溃、gap_type 无枚举校验、校验器可被嵌套占位符绕过等实现缺陷（详见 CHANGELOG.md）；吸收 PRISMA-S 式记录纪律——逐记录筛选台账（screening_ledger）、流程计数自动勾稽（识别=重复+并入+纳入+缺ID，不平衡即降级）、分析语料与代表作子集分口径报告、反证检索式留痕。

v0.4 补齐回链闭环的机器校验与输入健壮性：契约检查升级为形状校验（垃圾集合不算命中），代表作与空白证据的幽灵 record_id 被拦截，产物引用的 claim_ids 必须存在于证据矩阵；缺 record_id 可读跳过、版本链断链与成环警告、非法月日与日期倒挂警告、全文可得性四级分级、空语料提示、快照日期固化；formal 口径回退清单、窗间增长率（partial 窗不可比）、主题份额、别名冲突警告同步落地，并新增与基础 Agent 的对照协议（references/comparison-protocol.md）。

v0.5 针对"预算内交齐四类产物"做运行时减重与非空交付：SKILL.md 压缩为执行清单、细则下放 stage-playbook.md 按需读取，并内置快路径（材料 ≥5 个时 normalize/trend/theme/reps 串联一次调用）；闸门收紧时产物不清空——未过空白闸门但非判伪的候选以 status=not-assessable + blocked_reason 交付进 research_gaps，代表作缺字段以 field_status 标注保留而非移出；小语料（规范作品 ≤12）代表作必填报为 4 项核心字段、先例检索限 ≤2 篇拟首创候选；证据阶段后增加早校验。校验器冻结，仅为新产物形态做最小适配（详见 CHANGELOG.md v0.5）。

输入是案例的 case.json、task.md 与文献材料；输出是含 output_contract 全部字段、case_id、status、uncertainty、change_log、rejected_gaps 的 result.json，以及可独立复算的中间统计产物。适用条件：给定文献材料上的趋势、演化、代表作与空白分析；不适用于单篇总结、引文格式转换或实时全网计量。

## 创新证据（对照表）

| 基础 Agent / 常见做法的失败模式 | 本 Skill 的机制 | 可核验证据 |
|-|-|-|
| 筛选过程不可审计，代表作遴选被误写成文献筛选 | PRISMA-S 式记录纪律：逐记录筛选台账 + 流程计数自动勾稽（识别=重复+并入+纳入+缺ID，不平衡即降级）；分析语料与代表作子集分口径报告 | normalize 输出 screening_ledger.jsonl 与 coverage_report.prisma_like_counts；reps 输出 analysis_corpus_size / candidate_pool_size 及口径说明 |
| 幽灵引用与断链回链：产物引用不存在的文献或 claim_id | 回链闭环机器校验：契约形状校验拦截垃圾集合；代表作与空白证据的 record_id 须存在于语料；产物 claim_ids 须存在于证据矩阵 | validate_result.py 检查项 rep_record_id_valid / gap_forward_evidence_ids_valid / claim_id_closure；gaps --corpus 幽灵候选直接判拒 |
| 输入脏数据导致崩溃或静默错误 | 缺 record_id 可读跳过、版本链断链与成环警告、非法月日与日期倒挂警告、全文可得性分级、空语料提示、快照日期固化 | normalize 警告留痕；manifest.snapshot 记录来源；coverage_report.insufficient_input |
| 检索结果前几条当"前沿" | 代表作五通道召回，每阶段强制覆盖高影响/谱系桥接/方法首创三组通道；新兴通道设最短时间跨度门槛（<5 年禁用） | reps 子命令输出 representative_coverage.json（含 emerging_channel 状态），缺组即列 missing_groups |
| 关键词热度当"趋势" | 双口径计数 + 三种切法复现 + 独立证据才可升级措辞；n<8 强制描述性措辞；触及 partial 年或超出快照的窗不产生变点候选 | trend 输出 changepoint_candidates.json（含 reproduced_cuts、excluded_partial_artifacts 留痕与剔除非法月日作品的 bad_date_sensitivity 对照） |
| 最高被引当"代表作"（综述霸榜） | 综述显式排除出方法首创通道；方法首创须先例检索（小语料限 ≤2 篇拟首创候选），只写"本次检索范围内最早" | 代表作字段分档：常规档 8 项含 prior_art_search，小语料档核心 4 项；缺字段以 field_status 标注保留交付（reps 输出 small_corpus_mode 与 required_core_fields） |
| 术语改名当"新兴主题" | 五层区分检查表 + 别名表归并 + 改名须同义对照证据 + 分裂候选检测（一词成员分散到互不重叠的多词） | theme 子命令 --aliases 归并（实测别名生效）；split/rename 事件候选均需 Agent 复核；改名事件缺证据触发 warning |
| "没检索到"当"研究空白" | 缺口先二分（阅读覆盖缺口写入 uncertainty），三通道准入要求正向证据+反证排除+关闭条件；闸门未过但非判伪的候选以 not-assessable + blocked_reason 非空交付 | gaps 子命令实测：判伪候选拒绝留痕、闸门未过候选降级 not_assessable_gaps.jsonl、阅读覆盖缺口路由到 uncertainty；四类产物不因闸门收紧变空 |
| 单一"发表年"造成年度漂移 | 日期事件模型（first_public/online/issue/version_update）+ 双口径计数表 + 末年 partial 标记 | normalize 输出 date_events.jsonl 与 coverage_report.json；版本去重实测 9 记录→8 作品 |
| 结论无法回链复核 | claim_id + support_relation 证据矩阵，四类产物对象通过 claim_id 引用证据 | validate_result.py 对证据 record_id 逐条核对语料，无效即 failed |
| 预算耗尽输出为空 | bootstrap 保底骨架 + 逐阶段增量更新 + 快路径（材料 ≥5 个时脚本串联一次调用）+ 闸门降级非空交付 | bootstrap 子命令实测生成含契约字段的骨架；SKILL.md"预算策略"章节；gaps/reps 的 not-assessable 与 field_status 降级产物有实测断言 |

方法来源说明：日期事件模型参考 OpenAlex/Crossref/arXiv 的多日期字段实践；主题谱系思想参考 Bibliometrix（跨窗连续性）与 BERTopic（归并需证据）的轻量标准库实现；代表作多通道与空白反证矩阵为针对 Agent 失败模式的原生设计。

## 好效果

效果证据分为两层：可本地复算的实测记录，以及平台对照运行结果。

第一层：可复算的实测记录（本地对抗语料 Windows Python 3.12/3.13、玻尔沙箱 Linux Python 3.10.6，三个环境均可重跑验证；随包 tests/ 提供 101 项断言的一键回归）。预算模拟：在 10 条记录 / 9 作品的仿真实例语料上按六步快路径端到端走完全流程，四类产物全部非空、validate 终检通过，脚本全程耗时约 1.4 秒，快路径请求核算约 16–22 次模型请求（预算 64 次）。

1. 脚本可复算：bootstrap/normalize/trend/theme/reps/gaps/manifest 七个子命令的输出（计数表、候选清单、校验报告）均可由第三方用同一语料重跑得到相同结构化事实；run_manifest 记录参数、口径、任务协议、筛选统计、证据统计与文件哈希。
2. 校验器可拦截：validate_result.py 对契约字段、case_id、status、证据回链、代表作与空白字段做分档终检（小语料档核心 4 项；not-assessable 空白最小形态 gap_type/statement/blocked_reason；常规档全字段，field_status 标注可豁免并附 warning），缺证据的产物无法标记 complete；证据行缺 record_id/locator/quote 判失败，嵌套占位字符串无法骗过契约检查，gap_type / support_relation / level 做枚举校验；被拒候选（rejected_gaps）只要求 statement + reasons，与 SKILL.md 的交付指令一致。实测：正常样本通过（exit=0），篡改 record_id、缺定位引句、嵌套占位符、非法枚举的样本均被拦截（exit=1）；纯空白键值 `[{"record_id":"   "}]` 嵌套绕过被拦截；冲突对标注语义（整组标注+须含 contradicts）在 Linux 沙箱与 Windows 行为一致。
3. 伪结论拦截有实测对照：伪造 gap_type 的候选与幽灵来源候选被 gaps 子命令拒绝并写入 rejected_gaps（附理由）；缺独立来源、缺反证记录、缺 conflict_snapshot 的候选降级为 not-assessable 并写入 not_assessable_gaps.jsonl（附 blocked_reason，非空交付）；resolved 状态的空白按文档路由到 rejected_gaps 保留记录而非留在通过矩阵；阅读覆盖缺口被路由到 uncertainty 而非 research_gaps。
4. 数据口径健壮性有实测对照：传递版本链（R1←R1j←R1j2）全部并入根作品且覆盖数一致；同作品多条 first_public 取日期最早者；与 partial 年重叠的时间窗标记 partial、超出快照年的窗标记 beyond_snapshot，触及末年的伪变点候选被剔除并留痕；快照日期为 "2026"、"2026-6-30"、"2026-12-15" 等格式时不再崩溃且按保守口径判 partial；重复 record_id 输出警告。

第二层：平台对照运行结果。

平台以 3 个固定案例对比基础 Agent 与加载本 Skill 的 Agent（相同案例输入、任务要求与可比条件）。本作品经历两次平台评分：首次提交因脚本相对路径在评估环境下不可达等问题得 22.67 分；修复运行时问题（脚本绝对路径、Skill 名称对齐安装目录、保底交付机制）后得 62.67 分，评分器评语为"Received and graded in full. Solid — refine for a more complete and rigorous solution."。这一对照本身构成增益证据：同一方法论内容，仅修复调用可靠性即带来 +40 分，说明本 Skill 的流水线在评估环境中真实运行并产出四类可检查产物；v0.3 的实现修复与记录纪律增强（版本链、partial 处理、枚举校验、筛选台账勾稽、随包测试）针对评语中"更完整、更严谨"的方向。

与不加载 Skill 的基础 Agent 相比，机制层面的增益在于：基础 Agent 需要自行设计流程、手工补年份、重新统计并反复核对，且容易产出无排除证据的空白主张；加载本 Skill 后走固定流水线，统计与校验由脚本完成（不消耗模型请求），结论强度受语料规模约束，伪空白在机制上被拦截。

对照记录的边界说明：references/comparison-protocol.md 给出了与基础 Agent 做同条件对照的固定口径（契约达标、回链完整率、幽灵引用、伪空白、措辞合规、成本六项），但 Agent 层对照需要同一模型的推理环境，本作品的本地环境不具备该条件，因此未附 Agent 层对照数据；本地可复算的是脚本层拦截与口径处理的实测记录（随包 tests/ 一键回归）。Agent 层增益以平台对照运行结果为准，本作品不声明未经平台验证的效果数字。
