#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v0.5 回归测试（纯标准库，零依赖）。

用法：python tests/run_tests.py
覆盖：传递版本链、双日期取最早、末年 partial 与超快照窗、日期容错、重复 ID 警告、
gaps 枚举校验与 resolved 路由、校验器加固、主题分裂候选、同名异义标记、新兴通道门槛；
v0.4：缺 record_id 可读跳过、版本链断链/成环警告、非法月日与日期倒挂警告、
全文可得性分级、空语料提示、formal 口径回退标记、窗间增长率、主题份额、别名冲突警告、
gaps 幽灵来源拒绝、校验器垃圾集合拦截/幽灵 record_id/claim_id 闭环；
v0.5 新增：gaps 闸门未过但非判伪候选降级 not-assessable（blocked_reason 非空交付）、
reps 小语料降档（≤12 作品核心 4 项 + field_status 标注保留）、校验器分档豁免与
not-assessable 最小形态、SKILL.md 快路径/早校验与全包文档一致性。全部断言可在此文件内复核。
"""

import csv
import json
import subprocess
import sys
import tempfile
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
SKILL_DIR = TESTS_DIR.parent
PIPE = str(SKILL_DIR / "scripts" / "pipeline.py")
VAL = str(SKILL_DIR / "scripts" / "validate_result.py")
CORPUS = str(TESTS_DIR / "corpus_adversarial.json")
CASE = str(TESTS_DIR / "case.json")

sys.path.insert(0, str(SKILL_DIR / "scripts"))
import pipeline  # noqa: E402

results = []


def check(name, ok, detail=""):
    results.append({"check": name, "passed": bool(ok), "detail": str(detail)})
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else " | " + str(detail)))


def run(cmd):
    return subprocess.run([sys.executable] + cmd, capture_output=True, text=True)


def jload(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def jloadl(path):
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]


def write_json(obj, path):
    Path(path).write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")
    return str(path)


tmp = Path(tempfile.mkdtemp(prefix="skill-tests-"))

# ---------- 1. 版本链与覆盖 ----------
corpus = jload(CORPUS)
works, merged, warnings = pipeline.build_works(corpus)
by_work = {w["work_id"]: w for w in works}
check("transitive_version_chain", by_work.get("R1", {}).get("record_ids") == ["R1", "R1j", "R1j2"],
      "R1←R1j←R1j2 应全部并入 R1，实得 %s" % by_work.get("R1", {}).get("record_ids"))
check("work_count", len(works) == 11, "14 记录(含1重复+2传递版本)应为 11 作品，实得 %d" % len(works))
check("merged_count", merged == 2, "并入版本数应为 2，实得 %d" % merged)
check("duplicate_id_warning", any("重复 record_id" in w for w in warnings), "warnings=%s" % warnings)
check("coverage_consistent", sum(len(w["record_ids"]) for w in works) == 13, "覆盖数应为 13 个唯一记录")

# ---------- 2. 双日期取最早 ----------
y, _ = pipeline.pick_year(by_work["R5"], pipeline.EVENT_PRIORITY_FIRST_PUBLIC)
check("pick_year_earliest", y == 2019, "R5 两条乱序 first_public 应取最早 2019，实得 %s" % y)

# ---------- 3. normalize ----------
out_n = tmp / "n"
r = run([PIPE, "normalize", "--corpus", CORPUS, "--out", str(out_n)])
cov = jload(out_n / "coverage_report.json")
check("normalize_exit0", r.returncode == 0, r.stderr[-200:])
check("normalize_partial_year", cov.get("partial_year") == 2026, "快照 2026-06-30 应判 2026 为 partial，实得 %s" % cov.get("partial_year"))
check("normalize_coverage_flag", cov.get("coverage_consistent") is True, "coverage_consistent 应为 true")
ledger = jloadl(out_n / "screening_ledger.jsonl")
check("screening_ledger_rows", len(ledger) == 14, "台账应逐条覆盖全部 14 条记录（含重复），实得 %d" % len(ledger))
stages = [l.get("exclusion_stage") for l in ledger]
check("screening_ledger_dispositions", stages.count("dedup_duplicate_id") == 1 and stages.count("version_merged") == 2,
      "处置应为 1 条重复剔除 + 2 条版本并入，实得 %s" % {s: stages.count(s) for s in set(stages)})
pc = cov.get("prisma_like_counts", {})
check("prisma_reconciliation", pc.get("reconciliation_ok") is True and pc.get("identified") == 14
      and pc.get("duplicates_removed") == 1 and pc.get("version_merged") == 2 and pc.get("included_works") == 11,
      "流程计数应勾稽：14 = 1 重复 + 2 并入 + 11 作品，实得 %s" % pc)

# ---------- 4. trend：partial/beyond 标记与伪候选剔除 ----------
out_t = tmp / "t"
r = run([PIPE, "trend", "--corpus", CORPUS, "--out", str(out_t)])
check("trend_exit0", r.returncode == 0, r.stderr[-200:])
with open(out_t / "time_counts.csv", encoding="utf-8") as f:
    rows = list(csv.DictReader(f))
cand = jload(out_t / "changepoint_candidates.json")
w2527 = [x for x in rows if x["cut"] == "3y" and x["window_start"] == "2025" and x["caliber"] == "first_public"]
check("trend_partial_overlap_flag", bool(w2527) and w2527[0]["partial"] == "True",
      "与 partial 年重叠的 3y 窗应标 partial，实得 %s" % (w2527[0] if w2527 else "无此窗"))
check("trend_beyond_flag", bool(w2527) and w2527[0]["beyond_snapshot"] == "True",
      "窗尾 2027 超出快照年应标 beyond_snapshot，实得 %s" % (w2527[0] if w2527 else "无此窗"))
check("no_candidate_beyond_snapshot", all(c["window_end"] <= 2026 for c in cand["candidates"]),
      "候选窗口超出快照年: %s" % [c for c in cand["candidates"] if c["window_end"] > 2026])
check("excluded_artifacts_listed", isinstance(cand.get("excluded_partial_artifacts"), list),
      "被剔除的 partial 伪候选应留痕")

# ---------- 5. 日期容错 ----------
for bad in ("2026", "2026-6-30"):
    c2 = dict(corpus)
    c2["snapshot_date"] = bad
    p2 = write_json(c2, tmp / ("snap_%s.json" % bad.replace("-", "_")))
    r = run([PIPE, "trend", "--corpus", p2, "--out", str(tmp / ("t_%s" % bad.replace("-", "_")))])
    check("snapshot_tolerance[%s]" % bad, r.returncode == 0, r.stderr[-200:])
c3 = dict(corpus)
c3["snapshot_date"] = "2026-12-15"
p3 = write_json(c3, tmp / "snap_dec15.json")
run([PIPE, "normalize", "--corpus", p3, "--out", str(tmp / "n_dec15")])
cov3 = jload(tmp / "n_dec15" / "coverage_report.json")
check("dec15_is_partial", cov3.get("partial_year") == 2026, "12-15 未到年末应判 partial，实得 %s" % cov3.get("partial_year"))

# ---------- 6. gaps：枚举、resolved 路由、阅读缺口 ----------
out_g = tmp / "g"
run([PIPE, "gaps", "--input", str(TESTS_DIR / "gaps_input.json"), "--out", str(out_g)])
matrix = jloadl(out_g / "gap_evidence_matrix.jsonl")
rej = jloadl(out_g / "rejected_gaps.jsonl")
reading = jloadl(out_g / "reading_coverage_gaps.jsonl")
check("gaps_passed_only_valid", [g["gap_id"] for g in matrix] == ["G1"],
      "仅 G1 应通过，实得 %s" % [g["gap_id"] for g in matrix])
g2 = next((g for g in rej if g["gap_id"] == "G2"), {})
check("gaps_enum_rejected", any("gap_type 不合法" in x for x in g2.get("reasons", [])), "伪造类型应被拒: %s" % g2.get("reasons"))
g3 = next((g for g in rej if g["gap_id"] == "G3"), {})
check("gaps_resolved_routed", g3.get("verdict") == "resolved", "resolved 应移入 rejected_gaps 保留记录")
check("gaps_reading_routed", [g["gap_id"] for g in reading] == ["G4"], "阅读覆盖缺口应单独路由")

# ---------- 7. theme：分裂候选与同名异义 ----------
out_s = tmp / "s"
run([PIPE, "theme", "--corpus", str(TESTS_DIR / "corpus_split.json"), "--out", str(out_s)])
edges = jloadl(out_s / "theme_edges.jsonl")
check("split_candidate", any(e.get("event_candidate") == "split_candidate_needs_agent_review" and e.get("from_term") == "alpha" for e in edges),
      "alpha 分裂为 beta/gamma 应产生 split 候选")
out_th = tmp / "th"
run([PIPE, "theme", "--corpus", CORPUS, "--out", str(out_th)])
stage = jload(out_th / "stage_evidence.json")
check("homonym_flag", any(f.get("term") == "transformer" for f in stage.get("needs_agent_review", [])),
      "transformer 同名异义应触发人工复核标记")

# ---------- 8. reps：新兴门槛、综述排除、影响通道 ----------
out_r = tmp / "r"
run([PIPE, "reps", "--corpus", CORPUS, "--out", str(out_r)])
cands = {c["record_id"]: c for c in jloadl(out_r / "representative_candidates.jsonl")}
check("emerging_gate_older_work", "emerging" not in cands.get("R1", {}).get("channels", []),
      "2021 年作品不应再标 emerging: %s" % cands.get("R1", {}).get("channels"))
check("emerging_new_work", "emerging" in cands.get("R11", {}).get("channels", []),
      "2026 年新词作品应标 emerging: %s" % cands.get("R11", {}).get("channels"))
check("review_excluded_from_method_first", cands.get("R3", {}).get("is_review") and "method_first_candidate" not in cands.get("R3", {}).get("channels", []),
      "综述不得进入方法首创通道")
check("impact_channel", "impact" in cands.get("R1", {}).get("channels", []), "被引作品应有 impact 通道")
covr = jload(out_r / "representative_coverage.json")
check("emerging_channel_enabled", covr.get("emerging_channel") == "enabled", "跨度 8 年应启用新兴通道")
check("corpus_vs_subset_distinction", covr.get("analysis_corpus_size") == 11 and "candidate_pool_size" in covr
      and "不等于" in covr.get("corpus_vs_subset_note", ""),
      "应区分分析语料规模与代表作子集口径: %s" % {k: covr.get(k) for k in ("analysis_corpus_size", "candidate_pool_size")})
short = {"case_id": "short", "snapshot_date": "2026-12-31", "records": [
    {"record_id": "X1", "date_events": [{"event_type": "first_public", "date": "2024-01-01"}], "topics": ["a"]},
    {"record_id": "X2", "date_events": [{"event_type": "first_public", "date": "2025-01-01"}], "topics": ["b"]},
]}
p_short = write_json(short, tmp / "short.json")
run([PIPE, "reps", "--corpus", p_short, "--out", str(tmp / "r_short")])
cov_short = jload(tmp / "r_short" / "representative_coverage.json")
check("emerging_channel_disabled_short_span", cov_short.get("emerging_channel") == "disabled_short_span",
      "跨度 <5 年应禁用新兴通道: %s" % cov_short.get("emerging_channel"))

# ---------- 8b. 边界语料：缺 ID/断链/成环/非法日期/倒挂/全文分级/空语料 ----------
EDGE = str(TESTS_DIR / "corpus_edge.json")
out_e = tmp / "e"
r = run([PIPE, "normalize", "--corpus", EDGE, "--out", str(out_e)])
check("edge_normalize_exit0", r.returncode == 0, r.stderr[-200:])
edge_cov = jload(out_e / "coverage_report.json")
ew = " | ".join(edge_cov.get("warnings", []))
check("edge_missing_id_warning", "缺 record_id" in ew, ew)
check("edge_broken_chain_warning", "断链" in ew and "E404" in ew, ew)
check("edge_cycle_warning", "成环" in ew and "E7" in ew, ew)
check("edge_bad_date_warning", "非法月日" in ew, ew)
check("edge_inversion_warning", "日期倒挂" in ew and "E4" in ew, ew)
epc = edge_cov.get("prisma_like_counts", {})
check("edge_reconciliation_with_missing", epc.get("reconciliation_ok") is True and epc.get("missing_record_id") == 1,
      "勾稽等式应含 missing_record_id 项: %s" % epc)
ledger_e = jloadl(out_e / "screening_ledger.jsonl")
st_e = [l.get("exclusion_stage") for l in ledger_e]
check("edge_ledger_missing_row", st_e.count("missing_record_id") == 1, "台账应含缺 ID 排除行: %s" % st_e)
fs = {l["record_id"]: l["fulltext_status"] for l in ledger_e if l.get("record_id")}
check("edge_fulltext_grading", fs.get("E1") == "available" and fs.get("E2") == "abstract_only" and fs.get("E3") == "metadata_only",
      "全文分级: E1=%s E2=%s E3=%s" % (fs.get("E1"), fs.get("E2"), fs.get("E3")))
empty = {"case_id": "empty", "records": []}
p_empty = write_json(empty, tmp / "empty.json")
r = run([PIPE, "normalize", "--corpus", p_empty, "--out", str(tmp / "n_empty")])
cov_empty = jload(tmp / "n_empty" / "coverage_report.json")
check("empty_corpus_hint", r.returncode == 0 and cov_empty.get("insufficient_input") is True,
      "空语料应输出 insufficient_input 提示")
r = run([PIPE, "trend", "--corpus", EDGE, "--out", str(tmp / "t_edge")])
check("edge_trend_exit0", r.returncode == 0, r.stderr[-200:])
cand_e = jload(tmp / "t_edge" / "changepoint_candidates.json")
check("formal_fallback_flagged", cand_e.get("formal_caliber_fallback_works") == ["E10"],
      "仅有 version_update 的 E10 应列入 formal 回退清单: %s" % cand_e.get("formal_caliber_fallback_works"))
sens_e = cand_e.get("bad_date_sensitivity", {})
check("bad_date_sensitivity_counts", sens_e.get("bad_date_works") == ["E5"] and
      any(x["caliber"] == "formal" and x["year"] == 2024 and x["count"] == 1 and x["count_excluding_bad_dates"] == 0
          for x in sens_e.get("changed_years", [])),
      "剔除非法月日作品 E5 后 2024 年 formal 计数应 1→0: %s" % sens_e)
check("window_growth_present", isinstance(cand_e.get("window_growth"), list) and len(cand_e["window_growth"]) > 0,
      "应输出窗间增长率记录")
check("window_growth_partial_not_comparable", all(g["comparable"] is False for g in cand_e["window_growth"]
      if g["from_window"][1] >= 2026 or g["to_window"][1] >= 2026) if cand_e["window_growth"] else True,
      "触及末年的窗间增长率应标不可比")

# ---------- 7b. 别名冲突与主题份额 ----------
conf_aliases = {"aliases": [
    {"term": "alpha", "aliases": ["shared-alias"], "source": "测试"},
    {"term": "beta", "aliases": ["shared-alias"], "source": "测试"}]}
p_ca = write_json(conf_aliases, tmp / "conf_aliases.json")
run([PIPE, "theme", "--corpus", str(TESTS_DIR / "corpus_split.json"), "--aliases", p_ca, "--out", str(tmp / "th_conf")])
stage_c = jload(tmp / "th_conf" / "stage_evidence.json")
check("alias_conflict_detected", "shared-alias" in (stage_c.get("alias_conflicts") or {}),
      "同一别名映射两个规范词应报告冲突: %s" % stage_c.get("alias_conflicts"))
check("theme_share_by_window", isinstance(stage_c.get("theme_share_by_window"), dict) and stage_c["theme_share_by_window"],
      "应输出各窗主题份额")

# ---------- 6b. gaps 幽灵来源 ----------
ghost_in = {"gaps": [{"gap_id": "GG", "gap_type": "recurring_unresolved", "gap_scope": "research_gap",
                      "statement": "幽灵来源空白", "status": "supported-open",
                      "forward_evidence": [{"record_id": "GHOST1", "quote": "q"}, {"record_id": "GHOST2", "quote": "q"}],
                      "counter_search_log": "c", "exclusions": "e", "closure_condition": "cc"}]}
p_gg = write_json(ghost_in, tmp / "gaps_ghost.json")
run([PIPE, "gaps", "--input", p_gg, "--out", str(tmp / "g_ghost"), "--corpus", CORPUS])
rej_g = jloadl(tmp / "g_ghost" / "rejected_gaps.jsonl")
check("gaps_ghost_rejected", any("幽灵来源" in x for g in rej_g for x in g.get("reasons", [])),
      "幽灵 record_id 应被拒: %s" % [g.get("reasons") for g in rej_g])


# ---------- 9. 校验器 ----------
def valid_result():
    return {
        "case_id": "test-case-001",
        "status": "complete",
        "trend": {"counts": "见 time_counts.csv", "caliber": "first_public", "wording_strength": "descriptive", "partial_years": [2026]},
        "theme_evolution": {"stages": [{"stage_id": "stage_0"}], "events": []},
        "representative_works": [{
            "record_id": "R1", "stage_id": "stage_1", "contribution_type": "method",
            "selection_channel": ["impact", "lineage_bridge", "method_first"], "evidence_quote": "原文引句",
            "evidence_source": "R1 results", "prior_art_search": "本次先例检索范围内最早",
            "impact_snapshot": {"cited_by_in_corpus": 1}, "caveats": "示意数据",
        }],
        "research_gaps": [{
            "gap_type": "method_boundary", "statement": "示意空白",
            "forward_evidence": [{"record_id": "R2", "locator": "limitations", "quote": "失效陈述"}],
            "counter_search_log": "检索式与结果", "exclusions": "排除项", "status": "supported-open",
            "closure_condition": "关闭条件",
        }],
        "rejected_gaps": [{"statement": "候选X：反证不足", "reasons": ["缺少反证检索记录"]}],
        "evidence_matrix": [{"claim_id": "C1", "claim": "示例论断", "level": "material_fact",
                             "record_id": "R2", "locator": "limitations", "quote": "原文引句", "support_relation": "supports"}],
        "uncertainty": {"conflicts": [], "biases": [], "undetermined": ["测试"]},
        "sources": [{"record_id": "R1"}],
        "change_log": ["tests"],
    }


def run_val(obj, name):
    p = write_json(obj, tmp / ("v_%s.json" % name))
    return run([VAL, "--result", p, "--case", CASE, "--corpus", CORPUS])


r = run_val(valid_result(), "ok")
check("validator_accepts_min_rejected", r.returncode == 0,
      "被拒候选只含 statement+reasons 应通过（G5/G7 一致）: %s" % r.stdout[-300:])

v2 = valid_result()
v2["representative_works"] = []
v2["extra"] = {"scratch": {"representative_works": "占位字符串"}}
r = run_val(v2, "nested")
check("validator_rejects_nested_placeholder", r.returncode == 1, "嵌套占位字符串不应骗过契约检查")

v3 = valid_result()
v3["evidence_matrix"][0].pop("locator")
r = run_val(v3, "no_locator")
check("validator_rejects_incomplete_evidence", r.returncode == 1, "证据行缺 locator 应判失败")

v4 = valid_result()
v4["evidence_matrix"][0]["support_relation"] = "maybe"
r = run_val(v4, "bad_rel")
check("validator_rejects_bad_relation", r.returncode == 1, "非法 support_relation 应判失败")

v5 = valid_result()
v5["research_gaps"] = [{"gap_type": "typo", "statement": "s", "forward_evidence": [{"record_id": "R2"}],
                        "counter_search_log": "c", "exclusions": "e", "status": "supported-open", "closure_condition": "cc"}]
r = run_val(v5, "bad_type")
check("validator_rejects_bad_gap_type", r.returncode == 1, "非法 gap_type 应判失败")

# ---------- 9b. 校验器：垃圾集合/幽灵 record_id/claim_id 闭环 ----------
v6 = valid_result()
v6["representative_works"] = []
v6["extra"] = {"scratch": {"representative_works": ["占位"]}}
r = run_val(v6, "junk_string_list")
check("validator_rejects_junk_string_list", r.returncode == 1, "嵌套 ['占位'] 不应满足契约")

v7 = valid_result()
v7["representative_works"] = []
v7["extra"] = {"scratch": {"representative_works": [{"junk": 1}]}}
r = run_val(v7, "junk_dict_list")
check("validator_rejects_junk_dict_list", r.returncode == 1, "嵌套 [{'junk':1}] 不应满足契约")

v8 = valid_result()
v8["representative_works"][0]["record_id"] = "R999"
r = run_val(v8, "ghost_rep")
check("validator_rejects_ghost_rep_id", r.returncode == 1, "代表作幽灵 record_id 应判失败")

v9 = valid_result()
v9["research_gaps"][0]["forward_evidence"][0]["record_id"] = "R999"
r = run_val(v9, "ghost_gap")
check("validator_rejects_ghost_gap_evidence", r.returncode == 1, "空白正向证据幽灵 record_id 应判失败")

v10 = valid_result()
v10["representative_works"][0]["claim_ids"] = ["C999"]
r = run_val(v10, "dangling_claim")
check("validator_rejects_dangling_claim_id", r.returncode == 1, "引用不存在的 claim_id 应判失败")

v11 = valid_result()
v11["representative_works"][0]["claim_ids"] = ["C1"]
r = run_val(v11, "valid_claim_closure")
check("validator_accepts_valid_claim_closure", r.returncode == 0, "合法 claim_ids 回链应通过: %s" % r.stdout[-200:])

# ---------- 9c. v0.4 评审修复：sources 双形态/空值键/claim 多源/幽灵警告 ----------
v12 = valid_result()
v12["sources"] = ["材料清单：case 材料 1-10"]  # 骨架式字符串条目（M2 回归防护）
r = run_val(v12, "sources_string_form")
check("validator_accepts_sources_string_form", r.returncode == 0,
      "字符串形态的 sources 应通过（SKILL.md 骨架写法）: %s" % r.stdout[-200:])

v13 = valid_result()
v13["representative_works"] = []
v13["extra"] = {"scratch": {"representative_works": [{"record_id": ""}]}}
r = run_val(v13, "empty_value_key")
check("validator_rejects_empty_value_key", r.returncode == 1, "键存在但值为空的对象不应满足契约")

v14 = valid_result()
v14["evidence_matrix"].append({"claim_id": "C1", "claim": "另一论断", "level": "material_fact",
                               "record_id": "R1", "locator": "intro", "quote": "另一引句", "support_relation": "contradicts"})
r = run_val(v14, "claim_multi_source")
check("validator_warns_claim_multi_source", r.returncode == 0 and "claim_id_multi_source" in r.stdout + r.stderr,
      "同一 claim_id 指向多个 record_id 应给 warning: %s" % (r.stdout + r.stderr)[-200:])

v15 = valid_result()
v15["rejected_gaps"].append({"statement": "候选Y", "reasons": ["r"],
                             "forward_evidence": [{"record_id": "GHOST9", "quote": "q"}]})
r = run_val(v15, "rejected_ghost")
check("validator_warns_rejected_gap_ghost", r.returncode == 0 and "rejected_gap_ghost_evidence" in r.stdout + r.stderr,
      "被拒候选幽灵 record_id 应给 warning（不判失败）")

# ---------- 9d. R1/R2 修复：纯空白键值与显式冲突对 ----------
v16 = valid_result()
v16["representative_works"] = []
v16["extra"] = {"scratch": {"representative_works": [{"record_id": "   "}]}}
r = run_val(v16, "whitespace_value_key")
check("validator_rejects_whitespace_value_key", r.returncode == 1, "纯空白键值不应满足契约")

v17 = valid_result()
v17["evidence_matrix"][0]["conflict_pair"] = True  # 合法冲突对：组内整组标注
v17["evidence_matrix"].append({"claim_id": "C1", "claim": "冲突论断", "level": "material_fact",
                               "record_id": "R1", "locator": "intro", "quote": "相反引句",
                               "support_relation": "contradicts", "conflict_pair": True})
r = run_val(v17, "conflict_pair_flagged")
check("validator_accepts_flagged_conflict_pair", r.returncode == 0 and "claim_id_multi_source" not in r.stdout + r.stderr
      and "conflict_pair_malformed" not in r.stdout + r.stderr,
      "整组标注且含 supports/contradicts 的冲突对不应触发 warning: %s" % (r.stdout + r.stderr)[-200:])

v18 = valid_result()
v18["evidence_matrix"].append({"claim_id": "C1", "claim": "冲突论断", "level": "material_fact",
                               "record_id": "R1", "locator": "intro", "quote": "相反引句",
                               "support_relation": "contradicts", "conflict_pair": True})  # 仅标注新增行
r = run_val(v18, "conflict_pair_partial")
check("validator_warns_partially_flagged_group", r.returncode == 0 and "claim_id_multi_source" in r.stdout + r.stderr,
      "只标注部分行的多源组不应免除 warning: %s" % (r.stdout + r.stderr)[-200:])

v19 = valid_result()
v19["evidence_matrix"][0]["conflict_pair"] = True
v19["evidence_matrix"].append({"claim_id": "C1", "claim": "伪冲突", "level": "material_fact",
                               "record_id": "R1", "locator": "intro", "quote": "另一支持引句",
                               "support_relation": "supports", "conflict_pair": True})  # 全组标注但全是 supports
r = run_val(v19, "conflict_pair_malformed")
check("validator_warns_malformed_conflict_pair", r.returncode == 0 and "conflict_pair_malformed" in r.stdout + r.stderr
      and "claim_id_multi_source" not in r.stdout + r.stderr,
      "整组标注但缺 contradicts 行的组应给 conflict_pair_malformed warning: %s" % (r.stdout + r.stderr)[-200:])

v20 = valid_result()
v20["evidence_matrix"][0]["conflict_pair"] = "false"  # U1：误写形态，非布尔 true
v20["evidence_matrix"].append({"claim_id": "C1", "claim": "误写", "level": "material_fact",
                               "record_id": "R1", "locator": "i", "quote": "q", "support_relation": "contradicts",
                               "conflict_pair": 1})
r = run_val(v20, "conflict_pair_nonboolean")
check("validator_nonboolean_conflict_pair_not_flagged", r.returncode == 0 and "claim_id_multi_source" in r.stdout + r.stderr,
      'conflict_pair 为 "false"/1 等非布尔 true 时不应算作已标注: %s' % (r.stdout + r.stderr)[-200:])

# ---------- 8c. v0.4 评审修复：非法月日清单/份额口径/manifest 参数 ----------
edge_cov2 = jload(out_e / "coverage_report.json")
check("bad_date_works_listed", edge_cov2.get("bad_date_works") == ["E5"],
      "含非法月日的作品应单列清单: %s" % edge_cov2.get("bad_date_works"))
stage_note = jload(tmp / "th_conf" / "stage_evidence.json")
check("share_caliber_note_present", bool(stage_note.get("share_caliber_note")), "主题份额应标注多标签口径")
run([PIPE, "manifest", "--work", str(out_e), "--out", str(tmp / "m"), "--corpus", CORPUS])
man = jload(tmp / "m" / "run_manifest.json")
mp = man.get("params", {})
check("manifest_params_expanded", all(k in mp for k in ("emerging_min_span_years", "growth_rule", "theme_share_caliber", "fulltext_grading", "wording_thresholds")),
      "manifest.params 应收录 v0.4 口径: %s" % sorted(mp))
check("manifest_params_sensitivity", bool(mp.get("bad_date_sensitivity")),
      "manifest.params 应收录 bad_date_sensitivity 口径（U2）: %s" % sorted(mp))

# ---------- 10. v0.5 非空交付：gaps 闸门未过但非判伪 → not-assessable ----------
gaps_v05 = {"gaps": [
    {"gap_id": "N1", "gap_type": "recurring_unresolved", "statement": "示意未决：仅 1 条证据",
     "forward_evidence": [{"record_id": "R1", "locator": "intro", "quote": "q"}],
     "status": "supported-open"},
    {"gap_id": "N2", "gap_type": "recurring_unresolved", "statement": "幽灵来源候选",
     "forward_evidence": [{"record_id": "GHOST9", "locator": "x", "quote": "q"}],
     "counter_search_log": "c", "exclusions": "e", "closure_condition": "cc", "status": "supported-open"},
    {"gap_id": "N3", "gap_type": "evidence_conflict", "statement": "冲突候选：缺 conflict_snapshot",
     "forward_evidence": [{"record_id": "R1", "locator": "a", "quote": "q1"},
                          {"record_id": "R2", "locator": "b", "quote": "q2"}],
     "counter_search_log": "c", "exclusions": "e", "closure_condition": "cc", "status": "supported-open"},
]}
p_gv05 = write_json(gaps_v05, tmp / "gaps_v05.json")
out_gv05 = tmp / "g_v05"
run([PIPE, "gaps", "--input", p_gv05, "--out", str(out_gv05), "--corpus", CORPUS])
na = {g["gap_id"]: g for g in jloadl(out_gv05 / "not_assessable_gaps.jsonl")}
rej05 = {g["gap_id"]: g for g in jloadl(out_gv05 / "rejected_gaps.jsonl")}
mat05 = jloadl(out_gv05 / "gap_evidence_matrix.jsonl")
check("gaps_notassessable_routed", set(na) == {"N1", "N3"},
      "闸门未过但非判伪的候选应进 not_assessable_gaps: %s" % sorted(na))
check("gaps_notassessable_status", na.get("N1", {}).get("status") == "not-assessable"
      and isinstance(na.get("N1", {}).get("blocked_reason"), list) and na["N1"]["blocked_reason"],
      "not-assessable 候选应改写 status 并附 blocked_reason: %s" % na.get("N1", {}))
check("gaps_notassessable_reason_content", any("通道A" in x for x in na.get("N1", {}).get("blocked_reason", []))
      and any("conflict_snapshot" in x for x in na.get("N3", {}).get("blocked_reason", [])),
      "blocked_reason 应写明缺哪类证据: %s / %s" % (na.get("N1", {}).get("blocked_reason"), na.get("N3", {}).get("blocked_reason")))
check("gaps_ghost_still_rejected", "N2" in rej05 and any("幽灵来源" in x for x in rej05["N2"].get("reasons", [])),
      "幽灵来源候选仍应判 rejected: %s" % rej05.get("N2", {}))
check("gaps_notassessable_not_in_matrix", all(g["gap_id"] not in ("N1", "N3") for g in mat05),
      "not-assessable 候选不应留在通过矩阵: %s" % [g["gap_id"] for g in mat05])

# ---------- 11. v0.5 小语料降档：reps 分档字段 ----------
covr_v05 = jload(out_r / "representative_coverage.json")
check("small_corpus_mode_on", covr_v05.get("small_corpus_mode") is True and covr_v05.get("analysis_corpus_size") == 11,
      "11 作品语料应触发小语料降档: %s" % {k: covr_v05.get(k) for k in ("small_corpus_mode", "analysis_corpus_size")})
check("small_corpus_core_fields", covr_v05.get("required_core_fields") == ["record_id", "contribution_type", "selection_channel", "evidence_quote"],
      "核心字段清单应为 4 项: %s" % covr_v05.get("required_core_fields"))
c1 = cands.get("R1", {})
check("reps_field_status_annotated", isinstance(c1.get("field_status"), dict) and c1.get("required_mode") == "core4_small_corpus",
      "小语料档候选应带 field_status 与 required_mode: %s" % {k: c1.get(k) for k in ("field_status", "required_mode")})
big = {"case_id": "big", "snapshot_date": "2026-12-31", "records": [
    {"record_id": "B%02d" % i, "date_events": [{"event_type": "first_public", "date": "%d-01-01" % (2010 + i)}]}
    for i in range(13)]}
p_big = write_json(big, tmp / "big.json")
run([PIPE, "reps", "--corpus", p_big, "--out", str(tmp / "r_big")])
cov_big = jload(tmp / "r_big" / "representative_coverage.json")
check("small_corpus_mode_off_big", cov_big.get("small_corpus_mode") is False and cov_big.get("analysis_corpus_size") == 13,
      "13 作品语料应为常规档: %s" % {k: cov_big.get(k) for k in ("small_corpus_mode", "analysis_corpus_size")})

# ---------- 12. v0.5 校验器：分档豁免与 not-assessable 最小形态 ----------
def run_val2(obj, name, corpus):
    p = write_json(obj, tmp / ("v_%s.json" % name))
    return run([VAL, "--result", p, "--case", CASE, "--corpus", corpus])

def remap_big(obj):
    """把 valid_result 的 record_id 重映射到大语料的 B00/B01，隔离字段逻辑与幽灵检查。"""
    s = json.dumps(obj, ensure_ascii=False)
    return json.loads(s.replace('"R1"', '"B00"').replace('"R2"', '"B01"'))

v21 = valid_result()
v21["research_gaps"] = [{"gap_type": "method_boundary", "statement": "非空交付候选",
                         "status": "not-assessable", "blocked_reason": ["缺少原文失效陈述引句"]}]
r = run_val(v21, "gap_notassessable_min")
check("validator_accepts_notassessable_min", r.returncode == 0,
      "not-assessable 候选只要求 gap_type/statement/blocked_reason 应通过: %s" % r.stdout[-300:])

v22 = valid_result()
v22["research_gaps"] = [{"gap_type": "method_boundary", "statement": "缺 blocked_reason", "status": "not-assessable"}]
r = run_val(v22, "gap_notassessable_noreason")
check("validator_rejects_notassessable_no_reason", r.returncode == 1,
      "not-assessable 候选缺 blocked_reason 应判失败")

v23 = valid_result()
v23["representative_works"][0].pop("evidence_source")
v23["representative_works"][0].pop("impact_snapshot")
r = run_val(v23, "rep_small_extended_missing")
check("validator_small_corpus_extended_optional", r.returncode == 0,
      "小语料档缺扩展字段应放行（非空交付）: %s" % r.stdout[-300:])

v24 = valid_result()
v24["representative_works"][0].pop("evidence_source")
v24["representative_works"][0].pop("impact_snapshot")
v24["representative_works"][0]["field_status"] = {"evidence_source": "not_reported", "impact_snapshot": "not_assessable"}
r = run_val(v24, "rep_field_status_waiver")
check("validator_field_status_waiver_warns", r.returncode == 0 and "rep_field_status_waiver" in r.stdout + r.stderr,
      "field_status 标注豁免应放行并给 warning: %s" % (r.stdout + r.stderr)[-200:])

v25 = valid_result()
v25["representative_works"][0].pop("evidence_quote")
r = run_val(v25, "rep_small_core_missing")
check("validator_rejects_small_core_missing", r.returncode == 1,
      "小语料档缺核心字段 evidence_quote 应判失败")

v26 = remap_big(valid_result())
v26["representative_works"][0].pop("evidence_source")
v26["representative_works"][0].pop("prior_art_search")
r = run_val2(v26, "rep_big_extended_missing", p_big)
check("validator_rejects_big_extended_missing", r.returncode == 1,
      "常规档缺扩展字段且无 field_status 应判失败: %s" % r.stdout[-200:])

v27 = remap_big(valid_result())
v27["representative_works"][0]["field_status"] = {"evidence_source": "needs_full_text", "prior_art_search": "not_reported"}
r = run_val2(v27, "rep_big_field_status", p_big)
check("validator_big_field_status_waiver", r.returncode == 0,
      "常规档缺扩展字段但有 field_status 标注应放行: %s" % r.stdout[-200:])

# ---------- 13. v0.5 文档一致性（M2 教训：改产物规则必须全包同步） ----------
skill_text = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
check("doc_skill_has_fastpath", "快路径" in skill_text and "六步快路径" in skill_text, "SKILL.md 应含快路径指令")
check("doc_skill_has_nonempty", "not-assessable" in skill_text and "field_status" in skill_text,
      "SKILL.md 应含非空交付规则")
check("doc_skill_has_early_validate", "早校验" in skill_text, "SKILL.md 应含早校验指令")
check("doc_playbook_exists", (SKILL_DIR / "references" / "stage-playbook.md").exists(), "阶段细则文件应存在")
check("doc_playbook_synced", "not-assessable" in (SKILL_DIR / "references" / "stage-playbook.md").read_text(encoding="utf-8")
      and "small_corpus_mode" in (SKILL_DIR / "references" / "stage-playbook.md").read_text(encoding="utf-8"),
      "阶段细则应同步非空交付与降档规则")
gap_doc = (SKILL_DIR / "references" / "gap-adjudication.md").read_text(encoding="utf-8")
check("doc_gap_blocked_reason", "blocked_reason" in gap_doc and "not_assessable_gaps" in gap_doc,
      "gap-adjudication 应同步 blocked_reason 与新产物文件名")
rep_doc = (SKILL_DIR / "references" / "representative-selection.md").read_text(encoding="utf-8")
check("doc_rep_small_corpus", "small_corpus_mode" in rep_doc and "≤12" in rep_doc,
      "representative-selection 应同步小语料降档")
tmpl_text = (SKILL_DIR / "templates" / "result-template.json").read_text(encoding="utf-8")
check("doc_template_synced", "blocked_reason" in tmpl_text and "field_status" in tmpl_text,
      "result-template 应同步新产物形态说明")

# ---------- 12b. 模拟发现项：字符串列表型契约字段（change_log 等）不应被形状校验误判 ----------
case_cl = write_json({"case_id": "test-case-001",
                      "output_contract": ["change_log"]}, tmp / "case_cl.json")

def run_val3(obj, name, case, corpus):
    p = write_json(obj, tmp / ("v_%s.json" % name))
    return run([VAL, "--result", p, "--case", case, "--corpus", corpus])

r = run_val3(valid_result(), "contract_string_list_ok", case_cl, CORPUS)
check("validator_accepts_string_list_contract", r.returncode == 0,
      "change_log 等字符串列表契约字段应通过形状校验: %s" % r.stdout[-300:])

v28 = valid_result()
v28.pop("change_log")
r = run_val3(v28, "contract_string_list_missing", case_cl, CORPUS)
check("validator_rejects_missing_string_list_contract", r.returncode == 1,
      "契约声明的字符串列表字段缺失仍应判失败")

# ---------- 汇总 ----------
failed = [x for x in results if not x["passed"]]
print("\n==== %d checks, %d failed ====" % (len(results), len(failed)))
for x in failed:
    print("FAILED:", x["check"], "|", x["detail"])
sys.exit(1 if failed else 0)
