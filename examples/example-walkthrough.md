# 最小调用示例

> 说明：本文件全部内容为示意，用于说明接口与完整使用流程，不是正式案例结果，不得冒充平台案例输出。

## 输入（示例）

`corpus.json`（节选，按 corpus-template.json 抽取）：

```json
{
  "case_id": "demo-case",
  "snapshot_date": "2026-06-30",
  "records": [
    {"record_id": "R1", "title": "A method for X", "source_type": "preprint",
     "date_events": [{"event_type": "first_public", "date": "2021-03-01", "basis": "预印本提交日期", "confidence": "explicit"}],
     "topics": ["X", "rule-based"], "cited_by_in_corpus": ["R3"], "cites_in_corpus": []},
    {"record_id": "R2", "title": "A method for X (journal version)", "source_type": "journal",
     "date_events": [{"event_type": "issue", "date": "2022-01-15", "basis": "卷期出版日期", "confidence": "explicit"}],
     "version_of": "R1", "topics": ["X", "rule-based"], "cited_by_in_corpus": [], "cites_in_corpus": []},
    {"record_id": "R3", "title": "Learning-based X", "source_type": "conference",
     "date_events": [{"event_type": "online", "date": "2024-05-01", "basis": "会议论文集上线日期", "confidence": "explicit"}],
     "topics": ["X", "learning-based"], "contribution_statement": "We first propose a learning-based approach for X",
     "cited_by_in_corpus": [], "cites_in_corpus": ["R1"]}
  ]
}
```

## 调用（示例）

运行时（评估器环境）请用 Skill 安装目录的绝对路径（评估器固定安装到 `SKILL_DIR=/skills/weekly-skill`，与本 Skill 的 name 无关）；下面为本地相对路径写法：

```bash
python scripts/pipeline.py bootstrap --case case.json --out output/   # 可选：先生成保底骨架
python scripts/pipeline.py normalize --corpus corpus.json --out work/
python scripts/pipeline.py trend     --corpus corpus.json --out work/
python scripts/pipeline.py theme     --corpus corpus.json --aliases work/aliases.json --out work/
python scripts/pipeline.py reps      --corpus corpus.json --out work/
python scripts/pipeline.py gaps      --input gaps_input.json --out work/ --corpus corpus.json
python scripts/pipeline.py manifest  --work work/ --out work/
python scripts/validate_result.py --result result.json --case case.json --corpus corpus.json
```

## 示意输出（示例，非正式案例结果）

normalize 的覆盖报告示意：

```json
{"case_id": "demo-case", "n_records": 3, "n_works": 2, "n_merged_versions": 1,
 "works_missing_year": [], "partial_year": null}
```

要点：R1 与 R2 合并为同一作品（版本去重），作品级计数不重复；事件级时间线保留 2021 首次公开与 2022 正式见刊两个事件。

trend 的计数表示意（首次公开口径，逐年）：

```
caliber,cut,window_start,window_end,count,partial,beyond_snapshot
first_public,per_year,2021,2021,1,False,False
first_public,per_year,2024,2024,1,False,False
```

Agent 据此只能写"观察到 2 条作品分别出现在 2021 与 2024 年"（语料 <8 条，措辞降级），不得写"2024 年呈现爆发式增长"。

theme 的事件候选示意：R3 的主题词 learning-based 为 emergence 候选（此前窗口无前驱）；R1→R3 存在引用连续性。

reps 的候选池示意：R3 命中 emerging 与 method_first_candidate 两个通道；Agent 须完成先例检索并填写 prior_art_search 后，才可将其作为"方法首创"代表（只能写"本次先例检索范围内最早"）。

gaps 的裁决示意：某空白候选若只有 1 条未决证据且无 counter_search_log，属"闸门未过但非判伪"，将写入 not_assessable_gaps.jsonl（status=not-assessable，blocked_reason 为"通道A要求≥2条独立来源""缺少反证检索记录"），组装时以 not-assessable 交付进 research_gaps；幽灵来源等判伪候选才进 rejected_gaps.jsonl。

## 完整流程小结（示例）

1. 读 case.json 与 task.md，抄录 output_contract 字段清单（阶段 0）。
2. 打开每份材料，按模板登记 corpus.json（阶段 1）。
3. 依次运行脚本子命令，读取各产物（阶段 2–5）。
4. 对脚本候选逐条复核：主题事件补上下文证据、代表作补先例检索、空白补反证记录（阶段 3–6）。
5. 按 result-template.json 组装 result.json，运行 manifest 与 validate_result.py（阶段 7）。
