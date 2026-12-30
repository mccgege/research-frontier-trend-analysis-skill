#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""result.json 契约校验器。

用法：
  python validate_result.py --result result.json --case case.json [--corpus corpus.json]

检查项：
  1. output_contract 字段逐一存在且形状正确（顶层优先；已知产物 list 字段元素须为含必填键的对象，
     占位字符串、["占位"]、[{"junk":1}] 等垃圾集合均不算命中；未知 list 字段接受非空字符串/数值/
     非空对象列表——change_log、key_findings 类字符串列表字段不应被误判）
  2. case_id 存在且与 case.json 一致
  3. status 合法（complete / partial / failed）
  4. uncertainty 非空
  5. 证据矩阵：record_id 均存在于语料（提供 corpus 时）；每行须有 record_id/locator/quote；
     support_relation 与 level 取值合法；同 claim_id 多 record_id 的组须整组标注 conflict_pair/conflict_group
     且含 supports 与 contradicts 各至少一行，否则分别给 claim_id_multi_source / conflict_pair_malformed warning
  6. 代表作与 research_gaps 的字段完整性（v0.5 分档）：
     代表作——小语料（规范作品 ≤12）时必填仅核心 4 项（record_id/contribution_type/selection_channel/evidence_quote），
     其余字段缺失可豁免；常规档全 8 项必填，但任一缺失字段在 field_status 中标注非空状态值（如 not_reported）即豁免并给 warning；
     research_gaps——status=not-assessable 的候选只要求 gap_type/statement/blocked_reason（非空交付形态），
     其余状态走全字段闸门；gap_type 枚举两者都查；
     rejected_gaps 为被拒/已关闭记录，只要求 statement + reasons（与 SKILL.md G5 交付指令一致）
  7. 回链闭环（提供 corpus 时）：代表作 record_id、空白 forward_evidence record_id 均须真实存在；
     产物引用的 claim_ids 须存在于 evidence_matrix
契约字段应放在结果顶层；顶层未命中时才在嵌套结构中查找，嵌套命中仅作兜底，
不要把契约字段放进 extra 等自定义容器（顶层优先，兜底位置的合法性以形状校验为准）。
退出码：0 全部通过；1 存在失败项。warning 级问题（措辞强度、末年标记、通道覆盖等）不改变退出码。
"""

import argparse
import json
import sys
from collections import defaultdict

VALID_STATUS = {"complete", "partial", "failed"}
REP_FIELDS = ["record_id", "stage_id", "contribution_type", "selection_channel", "evidence_quote", "evidence_source", "prior_art_search", "impact_snapshot", "caveats"]
REP_CORE_FIELDS = ["contribution_type", "selection_channel", "evidence_quote"]
SMALL_CORPUS_MAX = 12
GAP_FIELDS = ["gap_type", "statement", "forward_evidence", "counter_search_log", "exclusions", "status", "closure_condition"]

# 契约字段形状规则：list 字段的元素必须是含指定键的 dict；dict 字段至少一个 anyof 键有非空值。
# 防止用 ["占位"]、[{"junk": 1}] 之类的非空垃圾集合骗过契约检查。
CONTRACT_LIST_ITEM_KEYS = {
    "representative_works": ["record_id"],
    "research_gaps": ["gap_type", "statement"],
    "rejected_gaps": ["statement"],
    "evidence_matrix": ["record_id", "quote"],
    "evidence": ["record_id", "quote"],
    # sources 单独处理：允许非空字符串列表（材料清单）或含 record_id 的对象列表两种形态
}
CONTRACT_DICT_ANYOF_KEYS = {
    "trend": ["counts", "caliber", "wording_strength", "time_counts_ref"],
    "theme_evolution": ["stages", "events"],
    "uncertainty": ["conflicts", "biases", "undetermined", "reading_coverage_gaps"],
}


def load_json(path):
    with open(path, "r", encoding="utf-8-sig") as f:
        return json.load(f)


def extract_contract_fields(case):
    """尽力从 case.json 提取契约字段名列表；形状未知时返回 None。"""
    for key in ("output_contract", "contract", "outputSchema", "output_schema"):
        c = case.get(key)
        if isinstance(c, list):
            return [x if isinstance(x, str) else x.get("name") for x in c if isinstance(x, (str, dict)) and (isinstance(x, str) or x.get("name"))]
        if isinstance(c, dict):
            if isinstance(c.get("fields"), list):
                return [x if isinstance(x, str) else x.get("name") for x in c["fields"] if isinstance(x, (str, dict))]
            if c.get("required") and isinstance(c["required"], list):
                return c["required"]
            return list(c.keys())
    return None


def _nonempty(v):
    """非空判定：字符串须含非空白字符（拦 "   " 类纯空白绕过），其他类型不在空值集中。"""
    if isinstance(v, str):
        return bool(v.strip())
    return v not in (None, [], {})


def _conflict_flagged(e):
    """U1：冲突对标注的严格形态判定——conflict_pair 须为布尔 true，conflict_group 须为非空字符串；
    "false"、1 等误写形态不算已标注（该组回落到 claim_id_multi_source warning）。"""
    if e.get("conflict_pair") is True:
        return True
    cg = e.get("conflict_group")
    return isinstance(cg, str) and bool(cg.strip())


def contract_shape_ok(field, value):
    """契约字段命中值必须是"正确的形状"：拒绝字符串列表（sources 除外）、拒绝缺必填键或键值为空的对象。"""
    if field == "sources":
        # M2：sources 允许双形态——非空字符串（材料清单）或含非空 record_id 的对象
        if not isinstance(value, list) or not value:
            return False
        return all((isinstance(x, str) and x.strip()) or
                   (isinstance(x, dict) and _nonempty(x.get("record_id"))) for x in value)
    if field in CONTRACT_LIST_ITEM_KEYS:
        if not isinstance(value, list) or not value:
            return False
        req = CONTRACT_LIST_ITEM_KEYS[field]
        # M1：必填键不仅要存在，值也须非空（拦 {"record_id": ""} 这类空值绕过）
        return all(isinstance(x, dict) and x and all(_nonempty(x.get(k)) for k in req) for x in value)
    if isinstance(value, list):
        # 未知契约字段的兜底：接受非空字符串/数值列表或含非空值的对象列表。
        # 已知产物字段已在上方 CONTRACT_LIST_ITEM_KEYS 分流（须含必填键的对象）；
        # change_log、key_findings 等字符串列表字段若出现在契约中不应被误判（模拟实测发现项）。
        return bool(value) and all(
            (isinstance(x, str) and bool(x.strip()))
            or isinstance(x, (int, float))
            or (isinstance(x, dict) and x and any(_nonempty(v) for v in x.values()))
            for x in value)
    if isinstance(value, dict):
        anyof = CONTRACT_DICT_ANYOF_KEYS.get(field)
        if anyof:
            return any(k in value and _nonempty(value[k]) for k in anyof)
        return any(_nonempty(v) for v in value.values())
    return False


def find_contract_value(obj, field, depth=0):
    """顶层优先查找契约字段；未命中或形状不符时递归查找。返回 (value, where) 或 (None, None)。"""
    if isinstance(obj, dict):
        if field in obj and contract_shape_ok(field, obj[field]):
            return obj[field], "toplevel" if depth == 0 else "nested"
        for k, v in obj.items():
            if isinstance(v, (dict, list)) and k != field:
                got = find_contract_value(v, field, depth + 1)
                if got[0] is not None:
                    return got
    elif isinstance(obj, list):
        for v in obj:
            if isinstance(v, (dict, list)):
                got = find_contract_value(v, field, depth + 1)
                if got[0] is not None:
                    return got
    return None, None


def resolve_works(corpus):
    """按 version_of 链解析作品数（与 pipeline.build_works 同口径），用于措辞阈值。"""
    by_id = {}
    for r in corpus.get("records", []):
        if isinstance(r, dict) and r.get("record_id"):
            by_id[r["record_id"]] = r
    roots = set()
    for rid in by_id:
        seen = set()
        cur = rid
        while cur in by_id and cur not in seen:
            seen.add(cur)
            tgt = by_id[cur].get("version_of")
            if not tgt or tgt == cur or tgt not in by_id:
                break
            cur = tgt
        roots.add(cur)
    return len(roots)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--result", required=True)
    parser.add_argument("--case", required=True)
    parser.add_argument("--corpus")
    args = parser.parse_args()
    result = load_json(args.result)
    case = load_json(args.case)
    corpus_ids = set()
    corpus_data = None
    if args.corpus:
        corpus_data = load_json(args.corpus)
        corpus_ids = {r.get("record_id") for r in corpus_data.get("records", []) if isinstance(r, dict) and r.get("record_id")}
    checks = []
    warnings = []

    def check(name, ok, detail=""):
        checks.append({"check": name, "passed": bool(ok), "detail": detail})

    def warn(name, detail=""):
        warnings.append({"check": name, "detail": detail})

    contract = extract_contract_fields(case)
    if contract is None:
        checks.append({"check": "contract_extraction", "passed": True, "detail": "未能从 case.json 提取契约字段，跳过字段级检查（请人工核对 output_contract）"})
    else:
        for field in contract:
            value, where = find_contract_value(result, field)
            check("contract_field:%s" % field, value is not None,
                  "结果中未找到形状正确的非空值（须为结构化对象/含必填键的对象列表，顶层优先，嵌套兜底；占位字符串或垃圾集合无效）" if value is None else "命中位置: %s" % where)

    check("case_id_present", bool(result.get("case_id")), "result.json 缺少 case_id")
    case_id = case.get("case_id") or case.get("id")
    if case_id and result.get("case_id"):
        check("case_id_match", result["case_id"] == case_id, "result.case_id=%s, case=%s" % (result.get("case_id"), case_id))
    check("status_valid", result.get("status") in VALID_STATUS, "status=%s" % result.get("status"))
    check("uncertainty_nonempty", result.get("uncertainty") not in (None, "", [], {}), "须声明口径、冲突与不可确定项")
    check("sources_nonempty", result.get("sources") not in (None, "", [], {}), "须列出材料来源")

    evidence = result.get("evidence_matrix") or result.get("evidence") or []
    if isinstance(evidence, list):
        bad = [e for e in evidence if isinstance(e, dict) and e.get("record_id") and corpus_ids and e["record_id"] not in corpus_ids]
        check("evidence_record_ids_valid", not bad, "无效 record_id: %s" % [e.get("record_id") for e in bad])
        incomplete = [i for i, e in enumerate(evidence)
                      if not (isinstance(e, dict) and e.get("record_id") and e.get("locator") and e.get("quote"))]
        check("evidence_rows_complete", not incomplete,
              "证据行缺 record_id/locator/quote（引句与定位是回链的最小要求）: 行号 %s" % incomplete)
        bad_rel = [i for i, e in enumerate(evidence)
                   if isinstance(e, dict) and e.get("support_relation") not in (None, "supports", "contradicts", "partial")]
        check("evidence_support_relation_enum", not bad_rel, "support_relation 须为 supports/contradicts/partial: 行号 %s" % bad_rel)
        bad_level = [i for i, e in enumerate(evidence)
                     if isinstance(e, dict) and e.get("level") not in (None, "material_fact", "inference", "undetermined")]
        check("evidence_level_enum", not bad_level, "level 须为 material_fact/inference/undetermined: 行号 %s" % bad_level)

    reps = result.get("representative_works") or []
    # v0.5 分档：小语料（规范作品 ≤12）只查核心 4 项；常规档全 8 项但 field_status 标注可豁免
    small_corpus = None
    if corpus_data is not None:
        small_corpus = resolve_works(corpus_data) <= SMALL_CORPUS_MAX
    if isinstance(reps, list):
        for r in reps:
            if isinstance(r, dict):
                fs = r.get("field_status") if isinstance(r.get("field_status"), dict) else {}

                def waived(f):
                    return isinstance(fs.get(f), str) and bool(fs.get(f).strip())

                missing = [f for f in REP_FIELDS if r.get(f) in (None, "", [])]
                if small_corpus is True:
                    need = [f for f in missing if f == "record_id" or f in REP_CORE_FIELDS]
                else:
                    need = [f for f in missing if not waived(f)]
                check("rep_fields:%s" % r.get("record_id"), not need, "缺失: %s" % need)
                waived_missing = [f for f in missing if waived(f)]
                if waived_missing:
                    warn("rep_field_status_waiver:%s" % r.get("record_id"),
                         "缺字段以 field_status 标注保留（非空交付），补齐后可升级: %s" % waived_missing)
                # N3：代表作引用的 record_id 必须真实存在于语料（提供 corpus 时）
                if corpus_ids and r.get("record_id") and r["record_id"] not in corpus_ids:
                    check("rep_record_id_valid:%s" % r.get("record_id"), False,
                          "representative_works 引用语料中不存在的 record_id（幽灵来源）: %s" % r.get("record_id"))

    # research_gaps：status=not-assessable 走非空交付最小字段（gap_type/statement/blocked_reason），
    # 其余状态走全字段闸门；rejected_gaps 是被拒/已关闭记录，只要求可读可追溯
    for g in result.get("research_gaps") or []:
        if isinstance(g, dict):
            if g.get("status") == "not-assessable":
                need_fields = ("gap_type", "statement", "blocked_reason")
            else:
                need_fields = GAP_FIELDS
            missing = [f for f in need_fields if g.get(f) in (None, "", [])]
            check("gap_fields:%s" % (g.get("statement", "")[:20]), not missing, "缺失: %s" % missing)
            if g.get("gap_type") not in (None, "recurring_unresolved", "evidence_conflict", "method_boundary"):
                check("gap_type_enum:%s" % (g.get("statement", "")[:20]), False,
                      "gap_type 不合法: %s" % g.get("gap_type"))
            # N3：空白正向证据的 record_id 必须真实存在于语料（提供 corpus 时）
            if corpus_ids:
                ghosts = sorted({e.get("record_id") for e in (g.get("forward_evidence") or [])
                                 if isinstance(e, dict) and e.get("record_id") and e["record_id"] not in corpus_ids})
                if ghosts:
                    check("gap_forward_evidence_ids_valid:%s" % (g.get("statement", "")[:20]), False,
                          "forward_evidence 含语料中不存在的 record_id（幽灵来源）: %s" % ghosts)
    for g in result.get("rejected_gaps") or []:
        if isinstance(g, dict):
            missing = [f for f in ("statement", "reasons") if g.get(f) in (None, "", [], {})]
            check("rejected_gap_fields:%s" % (g.get("statement", "")[:20]), not missing,
                  "被拒候选至少须有 statement 与 reasons: 缺失 %s" % missing)
            if corpus_ids:
                ghosts = sorted({e.get("record_id") for e in (g.get("forward_evidence") or [])
                                 if isinstance(e, dict) and e.get("record_id") and e["record_id"] not in corpus_ids})
                if ghosts:
                    warn("rejected_gap_ghost_evidence:%s" % (g.get("statement", "")[:20]),
                         "被拒候选 forward_evidence 含语料中不存在的 record_id: %s" % ghosts)

    # N4：claim_id 闭环——产物对象引用的 claim_ids 必须存在于 evidence_matrix
    claim_ids = {e.get("claim_id") for e in evidence if isinstance(e, dict) and e.get("claim_id")} if isinstance(evidence, list) else set()
    claim_refs = []

    def collect_claim_refs(obj):
        if isinstance(obj, dict):
            for k, v in obj.items():
                if k in ("claim_ids", "claim_id_refs"):
                    claim_refs.extend([x for x in (v if isinstance(v, list) else [v]) if isinstance(x, str)])
                elif isinstance(v, (dict, list)):
                    collect_claim_refs(v)
        elif isinstance(obj, list):
            for x in obj:
                collect_claim_refs(x)

    for key in ("representative_works", "research_gaps", "trend", "theme_evolution"):
        collect_claim_refs(result.get(key))
    dangling = sorted({x for x in claim_refs if x not in claim_ids})
    check("claim_id_closure", not dangling, "产物引用了证据矩阵中不存在的 claim_id: %s" % dangling)
    # M4：同一 claim_id 的多行证据须指向同一 record_id，否则回链锚点不唯一。
    # R2/T2：合法冲突对须整组标注（组内全部行标 conflict_pair: true 或同一 conflict_group id）
    # 且含 supports 与 contradicts 各至少一行，才免除 warning；未标注/部分标注维持 multi_source，
    # 整组标注但构成不完整（缺反驳行或 group id 不一致）给出 conflict_pair_malformed。
    if isinstance(evidence, list):
        by_claim = {}
        for e in evidence:
            if isinstance(e, dict) and e.get("claim_id"):
                by_claim.setdefault(e["claim_id"], []).append(e)
        multi, malformed = {}, {}
        for c, rows in by_claim.items():
            recs = sorted({e.get("record_id") for e in rows if e.get("record_id")})
            if len(recs) <= 1:
                continue
            if not all(_conflict_flagged(e) for e in rows):
                multi[c] = recs
                continue
            rels = {e.get("support_relation") for e in rows}
            gids = sorted({e.get("conflict_group") for e in rows if isinstance(e.get("conflict_group"), str) and e.get("conflict_group").strip()})
            if len(gids) > 1:
                malformed[c] = "conflict_group 不一致: %s" % gids
            elif not {"supports", "contradicts"} <= rels:
                malformed[c] = "缺少 supports/contradicts 构成: %s" % sorted(str(r) for r in rels)
        if multi:
            warn("claim_id_multi_source", "同一 claim_id 的证据行指向多个 record_id 且未整组标注 conflict_pair/conflict_group，回链锚点不唯一，须人工核对: %s" % multi)
        if malformed:
            warn("conflict_pair_malformed", "标注为冲突对的 claim 组构成不完整（须 supports 与 contradicts 各至少一行、group id 一致）: %s" % malformed)

    # ---- warning 级检查（不阻断退出码，但须逐条处理或说明） ----
    dated = 0
    years = []
    if args.corpus:
        corpus_data = load_json(args.corpus)
        # 措辞阈值按作品数（版本去重后）计，避免预印本+正式版被重复计数
        dated = resolve_works(corpus_data)
        for r in corpus_data.get("records", []):
            for ev in r.get("date_events") or []:
                ds = str(ev.get("date", ""))
                if ds[:4].isdigit():
                    years.append(int(ds[:4]))
    trend = result.get("trend") if isinstance(result.get("trend"), dict) else {}
    trend_alt = result.get("trend_analysis") if isinstance(result.get("trend_analysis"), dict) else {}
    strength = trend.get("wording_strength") or trend_alt.get("wording_strength")
    partial_declared = trend.get("partial_years") or trend_alt.get("partial_years")
    if dated and dated < 20 and strength == "stable_structural":
        warn("wording_too_strong", "语料 %d 个作品 <20，却使用 stable_structural 措辞" % dated)
    if years and partial_declared in (None, []):
        warn("partial_year_unflagged", "计数表未声明末年是否完整（partial_years 为空）")
    by_stage = defaultdict(set)
    for r in reps if isinstance(reps, list) else []:
        if not isinstance(r, dict):
            continue
        ch = r.get("selection_channel")
        ch = ch if isinstance(ch, list) else ([ch] if ch else [])
        stage = r.get("stage_id")
        if any(c in ("impact", "sustained") for c in ch):
            by_stage[stage].add("high_impact")
        if "lineage_bridge" in ch:
            by_stage[stage].add("lineage")
        if "method_first_candidate" in ch or "method_first" in ch:
            by_stage[stage].add("method_first")
    for stage, groups in by_stage.items():
        missing_groups = [g for g in ("high_impact", "lineage", "method_first") if g not in groups]
        if missing_groups:
            warn("rep_stage_coverage:%s" % stage, "缺通道组: %s" % missing_groups)
    if isinstance(evidence, list):
        no_rel = [e for e in evidence if isinstance(e, dict) and not e.get("support_relation")]
        no_id = [e for e in evidence if isinstance(e, dict) and not e.get("claim_id")]
        if no_rel:
            warn("evidence_support_relation_missing", "%d 条证据缺 support_relation" % len(no_rel))
        if no_id:
            warn("evidence_claim_id_missing", "%d 条证据缺 claim_id" % len(no_id))
    events = (result.get("theme_evolution") or {}).get("events") if isinstance(result.get("theme_evolution"), dict) else None
    for ev in events or []:
        if isinstance(ev, dict) and str(ev.get("event_type", ev.get("type", ""))) in ("rename", "rename_or_merge_candidate", "drift"):
            if not (ev.get("alias_evidence") or ev.get("synonym_evidence") or ev.get("context_quotes")):
                warn("theme_event_evidence:%s" % (ev.get("event_type") or ev.get("type")), "改名/漂移事件缺少别名或上下文证据")
    for g in result.get("research_gaps") or []:
        if isinstance(g, dict) and not g.get("gap_scope"):
            warn("gap_scope_missing", "空白对象未声明 gap_scope（research_gap / reading_coverage_gap）")
    if not claim_refs:
        warn("claim_refs_missing", "四类产物均未通过 claim_ids 引用证据矩阵（阶段6要求产物对象携带 claim_ids 回链）")

    failed = [c for c in checks if not c["passed"]]
    report = {"passed": len(checks) - len(failed), "failed": len(failed), "warnings": len(warnings), "checks": checks, "warning_details": warnings}
    print(json.dumps(report, ensure_ascii=False, indent=2))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
