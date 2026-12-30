# 研究空白裁决

## 0. 前置分类：阅读覆盖缺口 ≠ 研究空白

每个空白候选先二分，再进入后续流程：

| 分类 | 判定 | 去向 |
|-|-|-|
| reading_coverage_gap（阅读覆盖缺口） | 当前语料未覆盖某方向，但无法说明公开文献是否已研究 | 写入 `uncertainty.reading_coverage_gaps`，表述为"本语料未覆盖"，不得写成研究空白 |
| research_gap（研究空白） | 在声明的检索/材料范围内，有证据表明问题未被解决、方法存在失效边界或证据冲突 | 进入第 2 节三通道准入 |

分类依据写入候选的 `gap_scope` 字段。未声明 scope 的候选按 research_gap 处理，但校验器会给出 warning。

## 1. 核心立场

"没检索到"不是研究空白。空白是带证据状态的生命周期对象：候选生成 → 反证检索 → 状态裁决 → 关闭条件。正向未决证据与反向排除证据缺一不可。

## 2. 三通道准入矩阵

| 通道 | 正向证据（必须满足） | 必做排除（必须完成并记录） |
|-|-|-|
| A 反复提出仍未决 | 不同时间、尽量独立的研究或综述持续提出同一具体问题（≥2 条独立来源）；近期来源仍将其列为未决 | 检索后续论文、后续综述、同团队进展、方法别名与应用领域；确认未被部分或完全解决 |
| B 方法失效边界 | 原文或独立研究展示特定数据/规模/噪声/对象/资源条件下失效或退化 | 排除实现错误、评价口径不一致、已有修正方法、仅适用旧版本的问题 |
| C 证据冲突未决 | 不同研究对同一问题给出方向或实质不同结果，且对象与指标可比较（≥2 条冲突来源） | 排除样本、测量、基线、统计口径、数据版本等足以解释的差异；检索后续复核与荟萃证据 |

## 3. 只能生成候选、不能通过闸门的情形

- 单次检索返回零条；
- 某主题论文数量少；
- 近年论文减少或没有跟进；
- 一篇论文 Future Work 中泛泛提出"值得进一步研究"；
- 某方法组合在关键词层面没有共现；
- 只有模型生成的"尚无人探索"陈述；
- 引文数量达到门槛，但没有后续解决性检索。

以上情形若出现在候选中，按非空交付处理（v0.5）：候选以 `status: not-assessable` + `blocked_reason`（写明缺哪类证据、补齐即可升级）保留在 research_gaps 中交付，不因闸门收紧而整体变空；`gaps` 子命令会把这类候选写入 `not_assessable_gaps.jsonl`（附 blocked_reason）；只有判伪候选（幽灵来源、非法 gap_type、已解决、非法状态）进 rejected_gaps。

## 4. 生命周期状态

| 状态 | 含义 |
|-|-|
| supported-open | 三要素齐全（正向证据、反证检索、排除记录），截至快照日期仍未决 |
| partially-resolved | 已有部分解决证据，但未覆盖全部对象或条件 |
| resolved | 已找到解决文献（候选被否定，移入 rejected_gaps 并保留记录） |
| disputed | 证据冲突且无法仲裁（可保留，但须两说并陈） |
| not-assessable | 材料不足或闸门未过但非判伪（缺独立来源、缺反证检索等），附 blocked_reason 写明缺什么、补齐即可升级；交付进 research_gaps（非空交付） |
| rejected | 判伪或已关闭：幽灵来源、非法 gap_type、已解决等；附拒绝理由，进 rejected_gaps |

## 5. 每个空白对象的必填字段

| 字段 | 说明 |
|-|-|
| gap_scope | research_gap / reading_coverage_gap（第 0 节前置分类） |
| gap_type | recurring_unresolved / method_boundary / evidence_conflict |
| statement | 具体的空白陈述：未决的对象与条件（不写泛泛的"研究不足"） |
| forward_evidence[] | 支持"仍未决/失效/冲突"的文献定位与引句 |
| conflict_snapshot | 仅通道 C 必填：冲突双方文献的方法/年份/类型构成表，证明"可比"不是口头断言 |
| counter_search_log | 反证检索记录：在语料内查了什么关键词、别名与旧称变体、后续文献，结果如何；逐条列出检索式与命中情况，使反证过程可复核（PRISMA 式记录纪律在空白模块的落点：提供反证可追溯性，而非空白结论本身）。status=not-assessable 的候选可暂缺，升级为 supported-open 前必须补齐 |
| exclusions[] | 已排除的替代解释（已解决/术语改名/口径差异/覆盖不足等）；可以是字符串条目或 `{label, record_ids}` 对象条目，record_ids 须为语料真实 ID。status=not-assessable 的候选可暂缺 |
| status | 六状态之一 |
| closure_condition | 什么证据出现时该空白关闭（可检验的表述）。status=not-assessable 的候选可暂缺 |
| blocked_reason | status=not-assessable 时必填：逐条列出未过闸门的原因（缺哪类证据、通道要求是什么），补齐即可升级 |

冲突证据对的表达：同一 claim_id 下需要并列"支持"与"反驳"两行证据时（通道 C 的合法场景），该 claim_id 组内的全部证据行均标 `"conflict_pair": true`（仅接受布尔 true，"false"、1 等误写不算标注；或同一非空 `conflict_group` id），且组内须同时含 supports 与 contradicts 行，才构成合法冲突对并免除 claim_id_multi_source warning；只标注部分行、或标注组内缺少反驳行，均维持 warning（前者回链锚点仍不唯一，后者不构成冲突对）。

## 6. 可保留的结论强度

通过闸门的空白也只能写限定陈述，例如："截至快照日期，在所述对象与条件下，语料内未见解决该问题的证据"，并附 counter_search_log。不得写"该方向无人研究"。

## 7. 被拒候选的交付

判伪与已关闭的候选写入 result.json 的 rejected_gaps 块，附拒绝理由（如"已在某文中解决""评价指标不可比""只是术语改名""仅当前语料未覆盖""幽灵来源"）。这能防止复跑时重复生成同一伪空白，也让评审看到排除过程。注意与第 3 节非空交付的分工：闸门未过但非判伪的候选不走 rejected_gaps，而是以 not-assessable 保留在 research_gaps 中。
