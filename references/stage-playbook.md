# 阶段操作细则（stage-playbook）

本文件是 SKILL.md 八阶段执行清单的细则展开，按需读取。每阶段的确定性计算交给 `scripts/pipeline.py`，模型请求只花在读材料、判断与写回链上。

## 阶段 0 任务契约（闸门 G0）

1. 读 `/input/case.json` 与 `task.md`。
2. 把 output_contract 的每个字段名抄写进工作笔记，形成《契约字段清单》；最终校验时逐字段打勾。
3. 确认研究问题、时间范围、日期口径是否明确；不明确时先收紧任务或在结果中标记"未指定"，不生成确定性结论。
4. 填写任务协议清单：研究对象、时间范围、日期口径、材料语言、预印本与正式版合并规则、代表作贡献类型口径、空白裁决口径；写入 result.json 的 `protocol` 块与 change_log。

## 阶段 1 语料盘点与规范化（闸门 G1）

1. 按 `templates/corpus-template.json` 逐条登记材料，必须打开实际文件。字段按可得性填写：`record_id` 与日期事件为必需；`topics` 强烈建议；被引关系、引句、贡献声明等可选。脚本对缺失字段自动降级（标 not_assessable），不会崩溃，不要因字段多而放弃登记。另用 `templates/extraction-table-template.csv` 登记逐篇抽取表：每格标 field_status（extracted / not_reported / needs_full_text / extraction_failed），空字段必须标状态，不得解释为"原文没有"。
2. 运行 `python "$SKILL_DIR/scripts/pipeline.py" normalize --corpus corpus.json --out work/`：
   - 版本去重：预印本与正式版指向同一作品时，作品级合并、事件级时间线保留两者；
   - 生成 `works_canonical.jsonl`、`date_events.jsonl`、`coverage_report.json`、`screening_ledger.jsonl`（逐记录筛选台账：每条记录的纳入/并入/重复处置与全文状态）；
   - 核对 `coverage_report.json` 中的 `prisma_like_counts`：识别数 = 重复剔除 + 版本并入 + 纳入作品数，脚本自动勾稽；不平衡即触发 G1 降级，不得手工补数。
3. 覆盖报告须区分"材料提供"与"补充检索"（如有），并记录摘要/全文缺失情况。

## 阶段 2 时间趋势（闸门 G2）

方法细节：`references/date-and-version-semantics.md`、`references/temporal-methods.md`。

1. 为每条记录抽取日期事件（first_public / online / issue / version_update），每个事件写明依据字段；缺日期标 `year_uncertain`，禁止编造。
2. 运行 `python "$SKILL_DIR/scripts/pipeline.py" trend --corpus corpus.json --out work/`，得到双口径计数表（首次公开口径、正式发表口径）、3 年/5 年/逐年三种切法、变点候选与复现标记、末年 partial 检查。
3. 变点措辞规则：候选须在 ≥2 种切法下复现，且有主题组成变化/方法事件/代表作出现等独立证据支持，才可称"稳定结构变化"；否则降级为"观察到的分布变化"。
4. 末年不完整（快照未覆盖整年）时标 `partial=true`，不与完整年度直接比较，不解释为衰退。

## 阶段 3 主题演化（闸门 G3）

方法细节：`references/theme-lineage.md`。

1. 从原文提取主题词（标题、摘要、方法词、对象词、尺度词），建主题词表；同时生成别名表 `work/aliases.json`（核心词、缩写、旧称、相邻方法，逐条注明来源），供改名检测与空白反证检索使用。
2. 运行 `python "$SKILL_DIR/scripts/pipeline.py" theme --corpus corpus.json --aliases work/aliases.json --out work/`，得到主题节点、跨窗边（词表 Jaccard + 共享文献连续性）与事件候选；别名先归并再计算。
3. 对每条变化判断，先归入五层之一：表面词形变化 / 主题组成变化 / 术语漂移 / 同名异义 / 科学问题变化。
4. 八类事件（出现/延续/合并/分裂/衰退/改名/漂移/同名异义）每条给证据；改名须给同义对照，漂移与同名异义须给上下文例句。
5. 阶段划分用时间结构变化 + 主题拓扑变化 + 代表作事件的汇合证据；不同切法冲突时保留"不稳定"标记，不挑最连贯叙事。

## 阶段 4 代表性工作（闸门 G4）

方法细节：`references/representative-selection.md`。

1. 运行 `python "$SKILL_DIR/scripts/pipeline.py" reps --corpus corpus.json --out work/` 生成五通道候选池：① 领域-年份影响 ② 持续与延迟影响 ③ 谱系与桥接 ④ 突发与新兴 ⑤ 方法首创与长尾。
2. 每阶段尽量覆盖高影响、谱系/桥接、方法首创三类；某通道无合格论文时记录空缺原因，不用高被引论文补位。
3. 字段要求按语料规模分档（小语料降档，v0.5）：
   - 常规档（规范作品数 >12）：逐篇必填 8 项——contribution_type、selection_channel、stage_id、evidence_quote、evidence_source、prior_art_search、impact_snapshot、caveats；
   - 小语料档（规范作品数 ≤12）：必填仅 4 项核心——record_id、contribution_type、selection_channel、evidence_quote；evidence_source、impact_snapshot、caveats、stage_id 缺失时以 `field_status` 标注（not_reported / needs_full_text / extraction_failed）保留在最终报告，不移出；脚本会在 `representative_coverage.json` 输出 `small_corpus_mode` 与核心字段清单。
   - method_first 候选仍须 prior_art_search，但先例检索只对拟标"首创"的 ≤2 篇候选执行（按影响强度取前 2）；其余拟首创候选降标 key_node 并在 caveats 注明"未做先例检索"。
4. 综述/观点文章不得占用"方法首创"通道；"方法首创"只能写"在本次先例检索范围内最早"，不得写"史上首次"。

## 阶段 5 研究空白（闸门 G5）

方法细节：`references/gap-adjudication.md`。

1. 每个候选先做前置分类（`gap_scope`）：reading_coverage_gap 写入 `uncertainty.reading_coverage_gaps`；research_gap 进入三通道准入。
2. research_gap 候选逐条过三通道之一（正向证据 + 必做排除，缺一不可）：A 反复提出仍未决 / B 方法失效边界 / C 证据冲突未决（通道 C 须附 conflict_snapshot）。
3. 非空交付（v0.5）：未过闸门但非判伪的候选（如独立来源不足、缺反证检索记录），以 `status: not-assessable` + `blocked_reason`（写明缺哪类证据、补齐即可升级）交付进 research_gaps；只有判伪候选（幽灵来源、已解决、非法类型）与已关闭候选进 rejected_gaps。四类产物不允许因闸门收紧而整体变空。
4. 每个空白填写：gap_scope、gap_type、statement、forward_evidence[]、status、blocked_reason（not-assessable 时）；过闸门候选另附 counter_search_log、exclusions[]、closure_condition（通道 C 另附 conflict_snapshot）。
5. 运行 `python "$SKILL_DIR/scripts/pipeline.py" gaps --input gaps_input.json --out work/ --corpus corpus.json`：通过候选进 `gap_evidence_matrix.jsonl`；闸门未过但非判伪的进 `not_assessable_gaps.jsonl`（附 blocked_reason）；判伪/已关闭的进 `rejected_gaps.jsonl`；阅读覆盖缺口进 `reading_coverage_gaps.jsonl`。
6. 组装 result.json 时：not_assessable_gaps 以 status=not-assessable 写入 research_gaps；rejected_gaps 附拒绝理由，防止复跑重复生成同一伪空白。

## 阶段 6 证据回链（闸门 G6）

1. 用 `templates/evidence-matrix-template.csv` 逐条登记：claim_id、主张、结论等级、record_id、定位、原文引句、support_relation（supports / contradicts / partial）；同一 claim_id 下并列支持与反驳两行时，该组全部证据行均标 `conflict_pair: true`；逐条回读引句核验其确实支持论断（引用存在≠引用支持），四类产物对象通过 claim_id 引用证据。
2. 结论措辞三级：材料事实（直接引用）/ 合理推断（写明推理链）/ 无法确定（列入 uncertainty）。
3. 题录身份与支持关系分别核验。
4. 早校验（v0.5）：证据矩阵完成后立即跑一次 `validate_result.py`，此时返工余量最大；契约字段形状、record_id 真实性、claim_id 闭环问题在此轮修掉，不要拖到阶段 7。

## 阶段 7 输出组装与自检（闸门 G7）

1. 按 `templates/result-template.json` 组装 `result.json`：output_contract 全部字段 + case_id + status + uncertainty + change_log + run_manifest_ref + rejected_gaps。最小合格骨架（字段名以 case.json 的 output_contract 为准，逐一映射，不得遗漏）：

```json
{
  "case_id": "与 /input/case.json 一致",
  "status": "partial",
  "trend": {"counts": "逐年计数或表路径", "caliber": "first_public", "wording_strength": "descriptive"},
  "theme_evolution": {"stages": [], "events": []},
  "representative_works": [],
  "research_gaps": [],
  "rejected_gaps": [],
  "evidence_matrix": [{"claim_id": "C1", "claim": "论断", "level": "material_fact", "record_id": "语料中真实记录ID", "locator": "段落/页码", "quote": "原文引句", "support_relation": "supports"}],
  "uncertainty": {"conflicts": [], "biases": [], "undetermined": []},
  "sources": ["材料清单：字符串条目或 {\"record_id\": \"R1\"} 对象条目均可"],
  "change_log": ["口径与归并决定"]
}
```

骨架注意：evidence_matrix 的 record_id 必须替换为语料中真实存在的记录 ID；契约字段不得留空值占位。
2. 运行 `python "$SKILL_DIR/scripts/pipeline.py" manifest --work work/ --out work/ --result /app/output/result.json --corpus corpus.json` 生成运行清单。
3. 运行 `python "$SKILL_DIR/scripts/validate_result.py" --result result.json --case /input/case.json --corpus corpus.json`，未通过不得标记 complete。校验器会做回链闭环检查：契约字段形状、代表作与空白 forward_evidence 的 record_id 真实性、产物引用的 claim_ids 是否存在于证据矩阵。
4. 案例要求图表时：用 matplotlib 出 PNG 并附数据表（运行时产物可为二进制）。

## 阶段 8 失败处理（贯穿）

七类异常（材料为空、年份缺失、主题歧义、文献量爆炸、证据冲突、权限不足、筛选计数不平衡）的识别与处置见 `references/failure-handling.md`；输出中使用对应标记（insufficient_input / year_uncertain / topic_ambiguous / sampled / conflict_open / unreadable_source / count_reconciliation_failed）。

脚本无法运行时（如解释器缺失、路径不可达）：不得放弃交付。手工完成最低统计——逐年计数表（标明口径）+ 每条结论的 record_id 回链，照常组装 result.json，并在 change_log 记录脚本失败原因与手工替代口径。
