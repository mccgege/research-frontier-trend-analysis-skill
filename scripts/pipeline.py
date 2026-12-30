#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""研究前沿与趋势分析流水线（纯标准库，Python 3.8+）。

子命令：
  bootstrap   保底骨架：从 case.json 生成 result.json（带入 case_id 与契约字段）
  normalize  语料规范化：版本去重、日期事件整理、覆盖报告
  trend      时间趋势：双口径计数、三种切法、变点候选与复现标记
  theme      主题谱系：主题节点、跨窗边、事件候选
  reps       代表作：五通道候选池、字段完整性、阶段覆盖检查
  gaps       空白裁决：三通道证据校验、未过闸门候选降级 not-assessable、判伪候选拒绝
  manifest   运行清单：参数、口径、文件哈希、状态

所有子命令均从 corpus.json 读取（gaps 除外），输出写到 --out 目录。
"""

import argparse
import csv
import hashlib
import json
import re
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

EVENT_PRIORITY_FIRST_PUBLIC = ["first_public", "online", "issue", "version_update", "unknown"]
EVENT_PRIORITY_FORMAL = ["issue", "online", "first_public", "version_update", "unknown"]
VALID_GAP_STATUS = {"supported-open", "partially-resolved", "resolved", "disputed", "not-assessable", "rejected"}
VALID_GAP_TYPES = {"recurring_unresolved", "evidence_conflict", "method_boundary"}
METHOD_FIRST_MARKERS = ["首次", "首创", "率先", "first", "propose", "introduce", "novel", "new method", "we present"]
REVIEW_MARKERS = ["review", "survey", "综述", "tutorial", "教程", "opinion", "观点"]


def load_json(path):
    with open(path, "r", encoding="utf-8-sig") as f:
        return json.load(f)


def dump_json(obj, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)


def dump_jsonl(rows, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def year_of(date_str):
    if not date_str:
        return None
    s = str(date_str)
    for token in s.replace("/", "-").split("-"):
        if token.isdigit() and len(token) == 4:
            return int(token)
    return None


def date_tuple(date_str):
    """把日期字符串解析为 (y, m, d) 可比较元组；容忍 YYYY / YYYY-M / YYYY-M-D / YYYY/M/D。"""
    nums = re.findall(r"\d+", str(date_str or ""))
    if not nums or len(nums[0]) != 4:
        return None
    y = int(nums[0])
    m = int(nums[1]) if len(nums) > 1 else 1
    d = int(nums[2]) if len(nums) > 2 else 1
    return (y, m, d)


def bad_month_day(date_str):
    """月日越界判定（如 2024-13-45）：年份仍可用，月日不可信。"""
    nums = re.findall(r"\d+", str(date_str or ""))
    return len(nums) >= 3 and not (1 <= int(nums[1]) <= 12 and 1 <= int(nums[2]) <= 31)


def parse_snapshot(snapshot):
    """解析快照日期，返回 (year, month, day, note)。月日缺失时按保守口径处理并给出提示。"""
    if not snapshot:
        return None, None, None, "snapshot_date 缺失，按运行时当日处理"
    nums = re.findall(r"\d+", str(snapshot))
    if not nums or len(nums[0]) != 4:
        return None, None, None, "snapshot_date 无法解析: %r" % snapshot
    y = int(nums[0])
    m = int(nums[1]) if len(nums) > 1 else None
    d = int(nums[2]) if len(nums) > 2 else None
    note = None
    if m is None:
        note = "snapshot_date 仅有年份，月日未知；数据触及该年时按 partial 保守处理"
    return y, m, d, note


def resolve_root(rid, by_id):
    """沿 version_of 链解析到根记录；断链、自指、成环时把当前记录视为根。"""
    seen = set()
    cur = rid
    while cur in by_id and cur not in seen:
        seen.add(cur)
        tgt = by_id[cur].get("version_of")
        if not tgt or tgt == cur or tgt not in by_id:
            return cur
        cur = tgt
    return cur


def record_year(record):
    for ev in record.get("date_events", []):
        y = year_of(ev.get("date"))
        if y:
            return y
    return None


def build_works(corpus):
    """版本去重：沿 version_of 链解析到根，链式/传递版本全部并入根作品。

    返回 (works, merged_count, warnings)。merged_count 为并入根作品的记录数；
    warnings 含重复 record_id 与版本链异常，供 coverage_report 披露。
    """
    records = [r for r in corpus.get("records", []) if isinstance(r, dict)]
    by_id = {}
    dup_ids = []
    missing_id_idx = []
    for i, r in enumerate(records):
        rid = r.get("record_id")
        if not rid:
            missing_id_idx.append(i)
            continue
        if rid in by_id:
            dup_ids.append(rid)
        by_id[rid] = r
    warnings = []
    if missing_id_idx:
        warnings.append("记录缺 record_id，已跳过（records 数组索引，从 0 计）: %s；请补齐后重跑" % missing_id_idx)
    if dup_ids:
        warnings.append("重复 record_id（后出现者覆盖先出现者）: %s" % sorted(set(dup_ids)))
    # 版本链异常披露：断链与成环（resolve_root 会降级处理，但降级必须留痕）
    broken = sorted("%s->%s" % (rid, by_id[rid]["version_of"])
                    for rid in by_id
                    if by_id[rid].get("version_of") and by_id[rid]["version_of"] != rid
                    and by_id[rid]["version_of"] not in by_id)
    cycles = []
    for rid in by_id:
        seen = set()
        cur = rid
        cyc = False
        while True:
            if cur not in by_id:
                break
            if cur in seen:
                cyc = True
                break
            seen.add(cur)
            t = by_id[cur].get("version_of")
            if not t or t == cur:
                break
            cur = t
        if cyc:
            member = sorted(seen)
            if member not in cycles:
                cycles.append(member)
    if broken:
        warnings.append("版本链断链（version_of 指向不存在的记录，按独立作品处理）: %s" % broken)
    if cycles:
        warnings.append("版本链成环（成员各自按根作品处理，可能重复计数，需人工裁决）: %s" % cycles)
    works_map = {}  # root_id -> [record_ids]，按根首次出现顺序
    for r in records:
        rid = r.get("record_id")
        if not rid:
            continue  # 缺 record_id 的记录已在上方警告并跳过
        root = resolve_root(rid, by_id)
        works_map.setdefault(root, [])
        if rid not in works_map[root]:
            works_map[root].append(rid)
    covered = sum(len(v) for v in works_map.values())
    if covered != len(by_id):
        warnings.append("版本归并覆盖数(%d)与去重记录数(%d)不一致" % (covered, len(by_id)))
    result = []
    merged_count = 0
    for root, rids in works_map.items():
        rids = sorted(set(rids))
        merged_count += len(rids) - 1
        recs = [by_id[rid] for rid in rids]
        events = []
        for rec in recs:
            for ev in rec.get("date_events", []):
                e = dict(ev)
                e["record_id"] = rec["record_id"]
                e["year"] = year_of(ev.get("date"))
                events.append(e)
            if not rec.get("date_events") and rec.get("year"):
                events.append({"event_type": "unknown", "date": str(rec["year"]),
                               "basis": "record.year 字段", "confidence": "explicit",
                               "record_id": rec["record_id"], "year": int(rec["year"])})
        result.append({
            "work_id": root,
            "record_ids": rids,
            "title": recs[0].get("title", ""),
            "source_type": recs[0].get("source_type", "unknown"),
            "date_events": events,
            "topics": sorted(set(t for rec in recs for t in rec.get("topics", []))),
            "year_uncertain": any(rec.get("year_uncertain") for rec in recs) and not any(e["year"] for e in events),
            "notes": "; ".join(rec.get("notes", "") for rec in recs if rec.get("notes")),
        })
    # 日期合法性：非法月日（仅按年份使用）与 first_public/issue 倒挂（疑抽取错误）
    bad_dates, inversions = [], []
    for w in result:
        fp = iss = None
        for ev in w["date_events"]:
            if bad_month_day(ev.get("date")):
                bad_dates.append("%s:%s" % (w["work_id"], ev.get("date")))
            dt = date_tuple(ev.get("date"))
            if ev.get("event_type") == "first_public" and dt:
                fp = dt if fp is None or dt < fp else fp
            if ev.get("event_type") == "issue" and dt:
                iss = dt if iss is None or dt < iss else iss
        if fp and iss and fp > iss:
            inversions.append(w["work_id"])
    if bad_dates:
        warnings.append("非法月日（月份/日期越界，年份仍可用，月日不可信）: %s" % bad_dates)
    if inversions:
        warnings.append("日期倒挂（最早 first_public 晚于最早 issue，疑抽取错误，须回原文核对）: %s" % inversions)
    return result, merged_count, warnings


def pick_year(work, priority):
    """按事件类型优先级取年份；同类型多事件时取日期最早者（与 date-and-version-semantics §4 一致）。"""
    for etype in priority:
        best = None
        for ev in work["date_events"]:
            if ev.get("event_type") == etype and ev.get("year"):
                key = date_tuple(ev.get("date")) or (ev["year"], 12, 31)
                if best is None or key < best[0]:
                    best = (key, ev["year"])
        if best:
            return best[1], etype
    return None, None


def window_cuts(min_year, max_year):
    cuts = []
    span = max_year - min_year + 1
    cuts.append(("per_year", 1))
    if span >= 6:
        cuts.append(("3y", 3))
    if span >= 10:
        cuts.append(("5y", 5))
    return cuts


def window_series(years, min_year, max_year, size):
    start = min_year
    series = []
    while start <= max_year:
        end = start + size - 1
        count = sum(1 for y in years if start <= y <= end)
        series.append({"window_start": start, "window_end": end, "count": count})
        start = end + 1
    return series


def snapshot_partial_year(snapshot):
    """快照未到当年 12-31 即判该年为 partial；月日未知的年份型快照按保守口径也判 partial。"""
    y, m, d, note = parse_snapshot(snapshot)
    if y is None:
        return None, note
    if m is None:
        return y, note
    if m < 12 or (m == 12 and d is not None and d < 31):
        return y, note
    return None, note


def fulltext_status_of(record):
    """全文可得性分级：unreadable / available（有全文）/ abstract_only / metadata_only（仅标题等元数据）。"""
    if record.get("unreadable"):
        return "unreadable"
    if record.get("fulltext"):
        return "available"
    if record.get("abstract"):
        return "abstract_only"
    return "metadata_only"


def cmd_normalize(args):
    corpus = load_json(args.corpus)
    works, merged_count, warnings = build_works(corpus)
    dump_jsonl(works, Path(args.out) / "works_canonical.jsonl")
    events = []
    for w in works:
        for ev in w["date_events"]:
            events.append({"work_id": w["work_id"], **ev})
    dump_jsonl(events, Path(args.out) / "date_events.jsonl")
    missing = [w["work_id"] for w in works if not any(e["year"] for e in w["date_events"])]
    snapshot = corpus.get("snapshot_date") or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    snap_year = year_of(snapshot)
    years = [y for w in works for y, _ in [pick_year(w, EVENT_PRIORITY_FIRST_PUBLIC)] if y]
    partial_year, snap_note = snapshot_partial_year(snapshot)
    if partial_year and years and max(years) < partial_year:
        partial_year = None  # 数据未触及快照年，无 partial 窗
    if snap_note:
        warnings.append(snap_note)
    # PRISMA-S 式记录纪律：逐记录筛选台账 + 流程计数勾稽（不宣称 PRISMA 2020 合规）
    root_of = {}
    for w in works:
        for rid in w["record_ids"]:
            root_of[rid] = w["work_id"]
    ledger = []
    seen = set()
    n_dup_entries = 0
    n_missing_id = 0
    for idx, r in enumerate(corpus.get("records", [])):
        rid = r.get("record_id")
        if not rid:
            n_missing_id += 1
            ledger.append({"record_id": None, "record_index": idx, "work_id": None,
                           "source": "case_material", "decision_by": "deterministic_rule",
                           "screening_status": "excluded", "exclusion_stage": "missing_record_id",
                           "exclusion_reason": "记录缺 record_id，无法回链，已跳过", "fulltext_status": "not_applicable",
                           "evidence_quote": None})
            continue
        row = {
            "record_id": rid, "work_id": root_of.get(rid),
            "source": "case_material", "decision_by": "deterministic_rule",
            "evidence_quote": None,
        }
        if rid in seen:
            n_dup_entries += 1
            row.update({"screening_status": "excluded", "exclusion_stage": "dedup_duplicate_id",
                        "exclusion_reason": "重复 record_id，保留首次出现者", "fulltext_status": "not_applicable"})
        else:
            seen.add(rid)
            if root_of.get(rid) != rid:
                row.update({"screening_status": "merged", "exclusion_stage": "version_merged",
                            "exclusion_reason": "并入根作品 %s" % root_of.get(rid),
                            "fulltext_status": fulltext_status_of(r)})
            else:
                row.update({"screening_status": "included", "exclusion_stage": None,
                            "exclusion_reason": None, "fulltext_status": fulltext_status_of(r)})
        ledger.append(row)
    dump_jsonl(ledger, Path(args.out) / "screening_ledger.jsonl")
    n_entries = len(corpus.get("records", []))
    reconciliation_ok = (n_entries == n_dup_entries + merged_count + len(works) + n_missing_id)
    if not reconciliation_ok:
        warnings.append("筛选流程计数不平衡：identified(%d) != duplicates(%d) + merged(%d) + works(%d) + missing_id(%d)"
                        % (n_entries, n_dup_entries, merged_count, len(works), n_missing_id))
    if not corpus.get("records"):
        warnings.append("insufficient_input：语料为空，无法开展分析；应报告输入问题而非产出结论")
    # M3：含非法月日的作品清单——年份仍计入统计，敏感性对照时须单列复核
    bad_date_works = []
    for w in works:
        if any(bad_month_day(ev.get("date")) for ev in w["date_events"]):
            bad_date_works.append(w["work_id"])
    unreadable_n = len([r for r in corpus.get("records", []) if isinstance(r, dict) and r.get("unreadable")])
    report = {
        "case_id": corpus.get("case_id"),
        "n_records": len(corpus.get("records", [])),
        "n_works": len(works),
        "n_merged_versions": merged_count,
        "works_missing_year": missing,
        "unreadable_records": [r["record_id"] for r in corpus.get("records", []) if isinstance(r, dict) and r.get("unreadable")],
        "snapshot_date": snapshot,
        "snapshot_date_source": "corpus" if corpus.get("snapshot_date") else "runtime_default",
        "partial_year": partial_year,
        "coverage_consistent": sum(len(w["record_ids"]) for w in works) == len({r["record_id"] for r in corpus.get("records", []) if isinstance(r, dict) and r.get("record_id")}),
        "insufficient_input": not corpus.get("records"),
        "bad_date_works": bad_date_works,
        "bad_date_note": "这些作品的月日越界（如 2024-13-45）；年份仍计入统计，做敏感性对照时应单列复核" if bad_date_works else None,
        "fulltext_status_counts": {s: sum(1 for row in ledger if row.get("fulltext_status") == s)
                                   for s in ("available", "abstract_only", "metadata_only", "unreadable", "not_applicable")},
        "prisma_like_counts": {
            "identified": n_entries,
            "duplicates_removed": n_dup_entries,
            "version_merged": merged_count,
            "missing_record_id": n_missing_id,
            "reports_not_retrieved": unreadable_n,
            "included_works": len(works),
            "reconciliation_ok": reconciliation_ok,
        },
        "prisma_note": "采用 PRISMA-S 式记录纪律（识别-去重-并入-纳入逐记录可勾稽）；不宣称 PRISMA 2020 合规，流程图渲染不在本 Skill 范围",
        "warnings": warnings,
    }
    dump_json(report, Path(args.out) / "coverage_report.json")
    print(json.dumps(report, ensure_ascii=False, indent=2))


def cmd_trend(args):
    corpus = load_json(args.corpus)
    works, _, _ = build_works(corpus)
    first_years, formal_years, skipped = [], [], []
    formal_fallback_works = []  # formal 口径年份来自 version_update 回退的作品（须可审计）
    # R4：含非法月日的作品年份仍计入主计数，另做剔除后的敏感性对照
    bad_date_ids = {w["work_id"] for w in works if any(bad_month_day(ev.get("date")) for ev in w["date_events"])}
    sens_years = {"first_public": [], "formal": []}
    for w in works:
        y1, _ = pick_year(w, EVENT_PRIORITY_FIRST_PUBLIC)
        y2, et2 = pick_year(w, EVENT_PRIORITY_FORMAL)
        if y1:
            first_years.append(y1)
            if w["work_id"] not in bad_date_ids:
                sens_years["first_public"].append(y1)
        if y2:
            formal_years.append(y2)
            if w["work_id"] not in bad_date_ids:
                sens_years["formal"].append(y2)
            if et2 == "version_update":
                formal_fallback_works.append(w["work_id"])
        if not y1 and not y2:
            skipped.append(w["work_id"])
    all_years = first_years or formal_years
    # 敏感性对照：双口径下剔除非法月日作品前后计数不同的年份
    sensitivity = []
    for caliber, years in (("first_public", first_years), ("formal", formal_years)):
        full, reduced = {}, {}
        for y in years:
            full[y] = full.get(y, 0) + 1
        for y in sens_years[caliber]:
            reduced[y] = reduced.get(y, 0) + 1
        for y in sorted(set(full) | set(reduced)):
            if full.get(y, 0) != reduced.get(y, 0):
                sensitivity.append({"caliber": caliber, "year": y, "count": full.get(y, 0),
                                    "count_excluding_bad_dates": reduced.get(y, 0)})
    rows = []
    candidates = []
    excluded_artifacts = []
    if all_years:
        min_y, max_y = min(all_years), max(all_years)
        snapshot = corpus.get("snapshot_date") or datetime.now(timezone.utc).strftime("%Y-%m-%d")
        snap_year, _, _, _ = parse_snapshot(snapshot)
        partial_year, _ = snapshot_partial_year(snapshot)
        if partial_year and max_y < partial_year:
            partial_year = None  # 数据未触及快照年
        calibers = [("first_public", first_years), ("formal", formal_years)]
        per_cut_candidates = {}
        growth_rows = []
        for caliber, years in calibers:
            for cut_name, size in window_cuts(min_y, max_y):
                series = window_series(years, min_y, max_y, size)
                for w in series:
                    partial = bool(partial_year and w["window_start"] <= partial_year <= w["window_end"])
                    beyond = bool(snap_year and w["window_end"] > snap_year)
                    rows.append({
                        "caliber": caliber, "cut": cut_name,
                        "window_start": w["window_start"], "window_end": w["window_end"],
                        "count": w["count"],
                        "partial": partial, "beyond_snapshot": beyond,
                    })
                # 窗间增长率（partial/beyond 窗不可比，标注后不计增长率）
                for i in range(1, len(series)):
                    a, b = series[i - 1], series[i]
                    bad = bool((partial_year and (a["window_start"] <= partial_year <= a["window_end"]
                                                  or b["window_start"] <= partial_year <= b["window_end"]))
                               or (snap_year and (a["window_end"] > snap_year or b["window_end"] > snap_year)))
                    growth_rows.append({
                        "caliber": caliber, "cut": cut_name,
                        "from_window": [a["window_start"], a["window_end"]],
                        "to_window": [b["window_start"], b["window_end"]],
                        "from_count": a["count"], "to_count": b["count"],
                        "growth_rate": (None if bad or not a["count"] else round((b["count"] - a["count"]) / a["count"], 4)),
                        "comparable": not bad,
                        "note": ("partial/beyond 窗不可比" if bad else ("基期为零，增长率无定义" if not a["count"] else None)),
                    })
                # 变点候选：连续两窗同向变化；触及 partial 年或超出快照的尾窗不计入
                for i in range(2, len(series)):
                    c0, c1, c2 = series[i - 2]["count"], series[i - 1]["count"], series[i]["count"]
                    direction = None
                    if c2 > c1 > c0:
                        direction = "rise"
                    elif c2 < c1 < c0:
                        direction = "fall"
                    if not direction:
                        continue
                    tail = series[i]
                    touches_partial = bool(partial_year and tail["window_start"] <= partial_year <= tail["window_end"])
                    beyond = bool(snap_year and tail["window_end"] > snap_year)
                    if touches_partial or beyond:
                        excluded_artifacts.append({
                            "caliber": caliber, "cut": cut_name, "direction": direction,
                            "window_start": tail["window_start"], "window_end": tail["window_end"],
                            "reason": "partial_year" if touches_partial else "beyond_snapshot",
                        })
                        continue
                    per_cut_candidates.setdefault((caliber, direction), []).append(
                        {"cut": cut_name, "window_start": series[i]["window_start"], "window_end": series[i]["window_end"]}
                    )
        # 复现标记：候选窗口与其他切法的同向候选时间重叠
        for (caliber, direction), cands in per_cut_candidates.items():
            for c in cands:
                reproduced = set()
                for other in cands:
                    if other["window_start"] <= c["window_end"] and c["window_start"] <= other["window_end"]:
                        reproduced.add(other["cut"])
                candidates.append({
                    "caliber": caliber, "direction": direction,
                    "window_start": c["window_start"], "window_end": c["window_end"],
                    "reproduced_in": sorted(reproduced),
                    "reproduced_cuts": len(reproduced),
                    "needs_corroboration": True,
                    "note": "候选仅为计数现象，须结合主题/方法/代表作独立证据才可称稳定结构变化",
                })
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "time_counts.csv", "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["caliber", "cut", "window_start", "window_end", "count", "partial", "beyond_snapshot"])
        writer.writeheader()
        writer.writerows(rows)
    dump_json({
        "case_id": corpus.get("case_id"),
        "n_works_dated": len(all_years),
        "works_skipped_no_year": skipped,
        "wording_downgrade": len(all_years) < 8,
        "wording_rule": "n<8: 仅描述性计数；8-19: 可用'候选结构变化'；>=20 且多切法复现+独立证据: 可用'稳定结构变化'",
        "partial_year": partial_year,
        "formal_caliber_fallback_works": formal_fallback_works,
        "formal_fallback_note": "formal 口径优先级 issue→online→first_public→version_update；列出的作品年份来自 version_update 回退（仅有修订日期），解读时须知",
        "window_growth": growth_rows,
        "excluded_partial_artifacts": excluded_artifacts,
        "bad_date_sensitivity": {
            "bad_date_works": sorted(bad_date_ids),
            "changed_years": sensitivity,
            "note": ("剔除含非法月日作品后的双口径年度计数对照，仅列出计数变化的年份；无变化不代表这些作品的年份可靠，须回原文核对"
                     if bad_date_ids else None),
        },
        "candidates": candidates,
    }, out / "changepoint_candidates.json")
    print("time_counts rows:", len(rows), "| candidates:", len(candidates), "| wording_downgrade:", len(all_years) < 8)


def cmd_theme(args):
    corpus = load_json(args.corpus)
    works, _, _ = build_works(corpus)
    by_id = {w["work_id"]: w for w in works}
    alias_map = {}
    alias_targets = defaultdict(set)
    if getattr(args, "aliases", None):
        for entry in load_json(args.aliases).get("aliases", []):
            for a in [entry.get("term")] + entry.get("aliases", []):
                if a:
                    alias_targets.setdefault(a, set()).add(entry.get("term"))
    alias_conflicts = {a: sorted(t) for a, t in alias_targets.items() if len(t) > 1}
    alias_map = {a: sorted(t)[0] for a, t in alias_targets.items()}
    if alias_map:
        for w in works:
            w["topics"] = sorted(set(alias_map.get(t, t) for t in w["topics"]))
    years = {}
    for w in works:
        y, _ = pick_year(w, EVENT_PRIORITY_FIRST_PUBLIC)
        if y:
            years[w["work_id"]] = y
    if not years:
        dump_json({"error": "no dated works"}, Path(args.out) / "theme_edges.jsonl")
        print("no dated works")
        return
    min_y, max_y = min(years.values()), max(years.values())
    size = 3 if (max_y - min_y + 1) >= 6 else 1
    windows = []
    start = min_y
    while start <= max_y:
        windows.append((start, start + size - 1))
        start += size
    term_members = defaultdict(lambda: defaultdict(set))  # term -> window_idx -> set(work_id)
    for wid, y in years.items():
        for idx, (ws, we) in enumerate(windows):
            if ws <= y <= we:
                for t in by_id[wid]["topics"]:
                    term_members[t][idx].add(wid)
                break
    # 上下文词表：某主题成员文献的全部主题词
    def context_terms(term, idx):
        ctx = set()
        for wid in term_members[term][idx]:
            ctx |= set(by_id[wid]["topics"])
        ctx.discard(term)
        return ctx

    def citation_links(term_a, idx_a, term_b, idx_b):
        links = 0
        for wid in term_members[term_a][idx_a]:
            rec_targets = set(by_id[wid].get("record_ids", []))
            for other in term_members[term_b][idx_b]:
                other_recs = set(by_id[other].get("record_ids", []))
                src = next((r for r in corpus["records"] if r.get("record_id") == wid), None)
                if src:
                    cited = set(src.get("cites_in_corpus", []))
                    if cited & other_recs:
                        links += 1
        return links

    nodes, edges = [], []
    w1, w2, threshold = 0.5, 0.5, 0.3
    for term, wins in sorted(term_members.items()):
        for idx, members in sorted(wins.items()):
            nodes.append({
                "term": term, "window_start": windows[idx][0], "window_end": windows[idx][1],
                "member_records": sorted(members), "context_terms": sorted(context_terms(term, idx)),
            })
    all_terms = sorted(term_members)
    for idx in range(len(windows) - 1):
        for a in all_terms:
            if not term_members[a][idx]:
                continue
            for b in all_terms:
                if not term_members[b][idx + 1]:
                    continue
                ca, cb = context_terms(a, idx), context_terms(b, idx + 1)
                union = ca | cb
                jac = len(ca & cb) / len(union) if union else 0.0
                links = citation_links(a, idx, b, idx + 1)
                cont = links / min(len(term_members[a][idx]), len(term_members[b][idx + 1]) or 1)
                s = w1 * jac + w2 * cont
                low_context = len(union) < 2
                event = None
                if a == b:
                    event = "continuation"
                elif s >= threshold and not low_context:
                    event = "rename_or_merge_candidate"
                if event:
                    edges.append({
                        "from_term": a, "to_term": b,
                        "from_window": list(windows[idx]), "to_window": list(windows[idx + 1]),
                        "context_jaccard": round(jac, 3), "citation_continuity": round(cont, 3),
                        "S": round(s, 3), "context_size": len(union), "low_context": low_context,
                        "event_candidate": event,
                    })
        for b in all_terms:
            if term_members[b][idx + 1] and not any(term_members[b][i] for i in range(idx + 1)):
                edges.append({
                    "from_term": None, "to_term": b,
                    "from_window": None, "to_window": list(windows[idx + 1]),
                    "context_jaccard": None, "citation_continuity": None, "S": None,
                    "event_candidate": "emergence",
                })
        # 分裂候选：某词在本窗有成员、下一窗消失，其上下文由下一窗 ≥2 个成员互不重叠的词承接
        for a in all_terms:
            if not term_members[a][idx] or term_members[a][idx + 1]:
                continue
            ctx_a = context_terms(a, idx)
            if not ctx_a:
                continue
            heirs = [b for b in all_terms if b != a and term_members[b][idx + 1]
                     and context_terms(b, idx + 1) & ctx_a]
            if len(heirs) < 2:
                continue
            groups = [term_members[b][idx + 1] for b in heirs]
            disjoint = all(not (groups[i] & groups[j]) for i in range(len(groups)) for j in range(i + 1, len(groups)))
            if disjoint:
                edges.append({
                    "from_term": a, "to_term": None,
                    "from_window": list(windows[idx]), "to_window": list(windows[idx + 1]),
                    "context_jaccard": None, "citation_continuity": None, "S": None,
                    "split_to_terms": heirs,
                    "event_candidate": "split_candidate_needs_agent_review",
                })
    for term, wins in term_members.items():
        idxs = sorted(wins)
        for i in range(len(idxs) - 1):
            a, b = idxs[i], idxs[i + 1]
            na, nb = len(term_members[term][a]), len(term_members[term][b])
            if na >= 2 and nb <= na * 0.5:
                edges.append({
                    "from_term": term, "to_term": term,
                    "from_window": list(windows[a]), "to_window": list(windows[b]),
                    "context_jaccard": None, "citation_continuity": None, "S": None,
                    "event_candidate": "decline_candidate_needs_exclusion_check",
                })
    # 漂移/同名异义人工复核标记：同窗成员的上下文词表彼此差异大
    review = []
    for term, wins in term_members.items():
        for idx, members in wins.items():
            if len(members) >= 2:
                ctxs = [set(by_id[m]["topics"]) - {term} for m in members]
                sims = []
                for i in range(len(ctxs)):
                    for j in range(i + 1, len(ctxs)):
                        u = ctxs[i] | ctxs[j]
                        sims.append(len(ctxs[i] & ctxs[j]) / len(u) if u else 0)
                if sims and sum(sims) / len(sims) < 0.2:
                    review.append({"term": term, "window_start": windows[idx][0], "window_end": windows[idx][1],
                                   "flag": "needs_agent_review", "reason": "成员上下文差异大，需人工判断同名异义或漂移"})
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    dump_jsonl(nodes, out / "theme_nodes.jsonl")
    dump_jsonl(edges, out / "theme_edges.jsonl")
    dump_json({
        "case_id": corpus.get("case_id"), "window_size": size,
        "windows": [list(w) for w in windows],
        "weights": {"w1_context_jaccard": w1, "w2_citation_continuity": w2, "threshold": threshold},
        "theme_share_by_window": {
            "%d-%d" % windows[idx]: {
                t: round(len(term_members[t][idx]) / max(1, sum(1 for wid, y in years.items() if windows[idx][0] <= y <= windows[idx][1])), 3)
                for t in sorted(term_members) if term_members[t][idx]
            }
            for idx in range(len(windows))
        },
        "alias_conflicts": alias_conflicts,
        "alias_conflict_note": "同一别名映射到多个规范词，已按字典序取第一个；须人工裁决并更新别名表" if alias_conflicts else None,
        "share_caliber_note": "多标签口径：一篇文献可属多个主题词，窗内各词份额之和可大于 1；表示该词在该窗文献中的出现率，不是构成占比",
        "event_candidates": [e["event_candidate"] for e in edges],
        "needs_agent_review": review,
    }, out / "stage_evidence.json")
    print("theme nodes:", len(nodes), "| edges:", len(edges), "| review flags:", len(review),
          "| alias conflicts:", len(alias_conflicts))


def cmd_reps(args):
    corpus = load_json(args.corpus)
    works, _, _ = build_works(corpus)
    by_id = {w["work_id"]: w for w in works}
    rec_by_id = {r["record_id"]: r for r in corpus["records"] if r.get("record_id")}
    years = {}
    for w in works:
        y, _ = pick_year(w, EVENT_PRIORITY_FIRST_PUBLIC)
        if y:
            years[w["work_id"]] = y
    max_y = max(years.values()) if years else None
    # 新兴通道门槛：时间跨度 <5 年时近3年窗覆盖全部年份，通道失去区分度，禁用并披露
    emerging_enabled = bool(years and (max_y - min(years.values()) + 1) >= 5)
    out_rows, coverage = [], defaultdict(set)
    # v0.5 小语料降档：规范作品数 ≤12 时必填报为 4 项核心字段，非核心字段缺失以
    # field_status 标注保留（不移出候选）；method_first 先例检索限 ≤2 篇拟首创候选。
    SMALL_CORPUS_MAX = 12
    small_corpus = len(works) <= SMALL_CORPUS_MAX
    core_fields = ["contribution_type", "selection_channel", "evidence_quote"]
    extended_fields = ["stage_id", "evidence_source", "prior_art_search", "impact_snapshot", "caveats"]
    for w in works:
        rid = w["work_id"]
        rec = next((r for r in corpus["records"] if r.get("record_id") == rid), {})
        channels = []
        cited_by = [c for c in rec.get("cited_by_in_corpus", []) if c in rec_by_id]
        cites = [c for c in rec.get("cites_in_corpus", []) if c in rec_by_id]
        if cited_by:
            channels.append("impact")
        if len({years.get(c) for c in cited_by if years.get(c)}) >= 2:
            channels.append("sustained")
        if cites and cited_by:
            channels.append("lineage_bridge")
        y = years.get(rid)
        if emerging_enabled and y and max_y and y >= max_y - 3:
            new_terms = [t for t in w["topics"] if sum(1 for ww in works if t in ww["topics"] and years.get(ww["work_id"], 9999) >= max_y - 3) == sum(1 for ww in works if t in ww["topics"])]
            if new_terms:
                channels.append("emerging")
        stmt = (rec.get("contribution_statement") or "") + " " + (w.get("title") or "")
        is_review = any(m in (w.get("title") or "").lower() for m in REVIEW_MARKERS) or w.get("source_type") == "review"
        if not is_review and any(m in stmt.lower() for m in METHOD_FIRST_MARKERS):
            channels.append("method_first_candidate")
        stage_id = None
        if y:
            stage_id = "stage_%d" % ((y - min(years.values())) // 3) if years else None
        required = ["contribution_type", "selection_channel", "stage_id", "evidence_quote", "evidence_source", "prior_art_search", "impact_snapshot", "caveats"]
        row = {
            "record_id": rid, "stage_id": stage_id or rec.get("stage_id"), "channels": channels,
            "is_review": is_review, "cited_by_in_corpus": cited_by, "cites_in_corpus": cites,
            "impact_snapshot": {"cited_by_in_corpus": len(cited_by)} if cited_by else (rec.get("impact_snapshot") or "not_assessable"),
            "contribution_type": rec.get("contribution_type"), "selection_channel": rec.get("selection_channel"),
            "evidence_quote": rec.get("evidence_quote"), "evidence_source": rec.get("evidence_source"),
            "prior_art_search": rec.get("prior_art_search"), "caveats": rec.get("caveats"),
            "note": "方法首创候选须完成先例检索并填写 prior_art_search 后方可入选",
        }
        row["missing_fields"] = [f for f in required if row.get(f) in (None, "", [])]
        # 小语料降档：核心字段缺失仍计入 missing_fields（须补齐或标 field_status），
        # 非核心字段缺失只给 field_status 标注，不再作为移出理由。
        row["field_status"] = {f: "not_reported" for f in row["missing_fields"]}
        row["required_mode"] = "core4_small_corpus" if small_corpus else "full8"
        out_rows.append(row)
        for group in ("impact", "sustained"):
            if group in channels:
                coverage[stage_id].add("high_impact")
        if "lineage_bridge" in channels:
            coverage[stage_id].add("lineage")
        if "method_first_candidate" in channels:
            coverage[stage_id].add("method_first")
    coverage_report = {str(k): sorted(v) for k, v in coverage.items()}
    for stage, groups in coverage_report.items():
        missing_groups = [g for g in ("high_impact", "lineage", "method_first") if g not in groups]
        coverage_report[stage] = {"covered": groups, "missing_groups": missing_groups}
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    dump_jsonl(out_rows, out / "representative_candidates.jsonl")
    dump_json({"case_id": corpus.get("case_id"), "stage_coverage": coverage_report,
               "emerging_channel": "enabled" if emerging_enabled else "disabled_short_span",
               "emerging_rule": "时间跨度 <5 年时禁用新兴通道（近3年窗会覆盖全部年份，失去区分度）",
               "analysis_corpus_size": len(works),
               "candidate_pool_size": len(out_rows),
               "small_corpus_mode": small_corpus,
               "small_corpus_rule": "规范作品数 ≤%d 时代表作必填报为 4 项核心（record_id/contribution_type/selection_channel/evidence_quote），非核心字段缺失以 field_status 标注保留；method_first 先例检索限 ≤2 篇拟首创候选" % SMALL_CORPUS_MAX if small_corpus else None,
               "required_core_fields": ["record_id"] + core_fields,
               "required_extended_fields": extended_fields,
               "corpus_vs_subset_note": "分析语料（全部规范作品）与代表作子集是两个口径：未入选代表作不等于被筛选排除，代表作是从分析语料中按通道再选的子集"},
              out / "representative_coverage.json")
    print("candidates:", len(out_rows), "| stages:", len(coverage_report))


def cmd_gaps(args):
    corpus = load_json(args.corpus) if getattr(args, "corpus", None) else None
    corpus_ids = {r.get("record_id") for r in (corpus or {}).get("records", []) if isinstance(r, dict) and r.get("record_id")} if corpus else None
    data = load_json(args.input)
    matrix, rejected, not_assessable, reading = [], [], [], []
    for g in data.get("gaps", []):
        gtype = g.get("gap_type")
        scope = g.get("gap_scope", "research_gap")
        fwd = g.get("forward_evidence") or []
        distinct = {e.get("record_id") for e in fwd if e.get("record_id")}
        if scope == "reading_coverage_gap":
            row = dict(g)
            row["verdict"] = "reading_coverage"
            row["note"] = "阅读覆盖缺口：当前语料未覆盖，不等于研究空白；写入 uncertainty.reading_coverage_gaps"
            reading.append(row)
            continue
        # 已关闭/已否决的候选不进通过矩阵，保留记录移入 rejected_gaps（gap-adjudication §4）
        if g.get("status") in ("resolved", "rejected"):
            row = dict(g)
            row["verdict"] = g["status"]
            row["reasons"] = list(g.get("reasons") or []) + [
                "status=%s：空白已关闭，保留记录移入 rejected_gaps" % g["status"]]
            rejected.append(row)
            continue
        reasons = []
        if gtype not in VALID_GAP_TYPES:
            reasons.append("gap_type 不合法: %s（须为 %s 之一）" % (gtype, sorted(VALID_GAP_TYPES)))
        if corpus_ids is not None:
            ghosts = sorted({e.get("record_id") for e in fwd if e.get("record_id") and e["record_id"] not in corpus_ids})
            if ghosts:
                reasons.append("forward_evidence 含语料中不存在的 record_id（幽灵来源）: %s" % ghosts)
        if g.get("status") not in VALID_GAP_STATUS:
            reasons.append("状态不合法: %s" % g.get("status"))
        # 闸门未过但非判伪的失败项（v0.5 非空交付）：降级 not-assessable 并写明 blocked_reason，
        # 不再直接判 rejected；判伪项（非法类型、幽灵来源、非法状态）仍走 rejected。
        blocked = []
        if gtype == "recurring_unresolved" and len(distinct) < 2:
            blocked.append("通道A要求≥2条独立来源的未决证据")
        if gtype == "evidence_conflict":
            if len(distinct) < 2:
                blocked.append("通道C要求≥2条冲突来源")
            if not g.get("conflict_snapshot"):
                blocked.append("通道C要求 conflict_snapshot（冲突双方文献的方法/年份/类型构成）")
        if gtype == "method_boundary" and not any(e.get("quote") for e in fwd):
            blocked.append("通道B要求原文失效陈述引句")
        if not g.get("counter_search_log"):
            blocked.append("缺少反证检索记录 counter_search_log")
        if not g.get("exclusions"):
            blocked.append("缺少排除记录 exclusions")
        if not g.get("closure_condition"):
            blocked.append("缺少关闭条件 closure_condition")
        if g.get("status") == "supported-open" and blocked:
            blocked.append("状态为 supported-open 但未通过闸门，降级为 not-assessable")
        row = dict(g)
        if reasons:
            row["verdict"] = "rejected"
            row["reasons"] = reasons
            rejected.append(row)
        elif blocked:
            row["verdict"] = "not_assessable"
            row["status"] = "not-assessable"
            row["blocked_reason"] = blocked
            not_assessable.append(row)
        else:
            row["verdict"] = "passed"
            matrix.append(row)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    dump_jsonl(matrix, out / "gap_evidence_matrix.jsonl")
    dump_jsonl(rejected, out / "rejected_gaps.jsonl")
    dump_jsonl(not_assessable, out / "not_assessable_gaps.jsonl")
    dump_jsonl(reading, out / "reading_coverage_gaps.jsonl")
    print("passed:", len(matrix), "| not_assessable:", len(not_assessable),
          "| rejected:", len(rejected), "| reading_coverage:", len(reading))


def extract_contract_fields(case):
    """尽力从 case.json 提取契约字段名列表。"""
    for key in ("output_contract", "contract", "outputSchema", "output_schema"):
        c = case.get(key)
        if isinstance(c, list):
            return [x if isinstance(x, str) else x.get("name") for x in c if isinstance(x, (str, dict)) and (isinstance(x, str) or x.get("name"))]
        if isinstance(c, dict):
            if isinstance(c.get("fields"), list):
                return [x if isinstance(x, str) else x.get("name") for x in c["fields"] if isinstance(x, (str, dict))]
            if isinstance(c.get("required"), list):
                return c["required"]
            return list(c.keys())
    return []


def cmd_bootstrap(args):
    """生成 result.json 保底骨架：带入 case_id 与契约字段，status=partial。"""
    case = load_json(args.case)
    out_path = Path(args.out)
    if out_path.suffix.lower() != ".json":
        out_path = out_path / "result.json"
    if out_path.exists() and not args.force:
        print("exists, skip (use --force to overwrite):", out_path)
        return
    skeleton = {
        "case_id": case.get("case_id") or case.get("id"),
        "status": "partial",
        "trend": {"counts": "", "caliber": "first_public", "wording_strength": "descriptive"},
        "theme_evolution": {"stages": [], "events": []},
        "representative_works": [],
        "research_gaps": [],
        "rejected_gaps": [],
        "evidence_matrix": [],
        "uncertainty": {"conflicts": [], "biases": [], "undetermined": []},
        "sources": [],
        "change_log": ["bootstrap: 保底骨架已生成，等待各阶段填充"],
    }
    covered = set(skeleton.keys())
    for field in extract_contract_fields(case):
        if field and field not in covered:
            skeleton[field] = {"_status": "pending"}
    dump_json(skeleton, out_path)
    print("bootstrap written:", out_path, "| contract fields:", extract_contract_fields(case))


def cmd_manifest(args):
    work = Path(args.work)
    files = {}
    for p in sorted(work.glob("*")):
        if p.is_file():
            files[p.name] = hashlib.sha256(p.read_bytes()).hexdigest()[:16]
    manifest = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "tool": "pipeline.py (stdlib only)",
        "params": {
            "window_cuts": ["per_year", "3y", "5y"],
            "changepoint_rule": "连续两窗同向变化；≥2 切法重叠复现才可升级（仍需独立证据）",
            "theme_weights": {"w1_context_jaccard": 0.5, "w2_citation_continuity": 0.5, "threshold": 0.3},
            "gap_status_values": sorted(VALID_GAP_STATUS),
            "emerging_min_span_years": 5,
            "growth_rule": "窗间增长率；触及 partial 年或超出快照年的窗 comparable=false 且不给增长率；基期为零时 growth_rate=null",
            "theme_share_caliber": "多标签口径：一篇文献可属多个主题词，窗内各词份额之和可大于 1，不是构成占比",
            "fulltext_grading": ["available", "abstract_only", "metadata_only", "unreadable"],
            "bad_date_sensitivity": "含非法月日作品的年份仍计入主计数；trend 另做剔除后的年度计数对照（changed_years 仅列计数变化的年份），变化年份解读时须回原文核对",
            "wording_thresholds": {"descriptive": "n<8", "candidate": "8<=n<20", "stable": "n>=20 且多切法复现+独立证据"},
            "undisclosed": "language_model_version=not_disclosed; embedding_model=not_disclosed",
        },
        "file_hashes": files,
    }
    if getattr(args, "corpus", None) and Path(args.corpus).exists():
        corpus = load_json(args.corpus)
        works, merged, warnings = build_works(corpus)
        manifest["case_id"] = corpus.get("case_id")
        manifest["screening"] = {
            "n_records": len(corpus.get("records", [])),
            "n_works": len(works), "n_merged_versions": merged,
            "works_missing_year": [w["work_id"] for w in works if not any(e["year"] for e in w["date_events"])],
            "full_text_unavailable": [r["record_id"] for r in corpus.get("records", []) if r.get("unreadable") and r.get("record_id")],
        }
        # N10：快照日期固化——语料无 snapshot_date 时记录运行时默认值，复跑比对不一致即可发现漂移
        manifest["snapshot"] = {
            "snapshot_date_used": corpus.get("snapshot_date") or datetime.now(timezone.utc).date().isoformat(),
            "snapshot_date_source": "corpus" if corpus.get("snapshot_date") else "runtime_default",
            "note": "runtime_default 表示语料未声明快照日期，本次采用运行当日；跨日复跑该值会漂移，比对 manifest 时须注意" if not corpus.get("snapshot_date") else None,
        }
    if getattr(args, "result", None) and Path(args.result).exists():
        result = load_json(args.result)
        evidence = result.get("evidence_matrix") or []
        manifest["task_protocol"] = result.get("protocol")
        manifest["evidence_stats"] = {
            "n_claims": len({e.get("claim_id") for e in evidence if isinstance(e, dict) and e.get("claim_id")}),
            "n_evidence_rows": len(evidence),
            "support_relations": {k: sum(1 for e in evidence if isinstance(e, dict) and e.get("support_relation") == k)
                                  for k in ("supports", "contradicts", "partial", None)},
            "n_representative_works": len(result.get("representative_works") or []),
            "gap_status_counts": {s: sum(1 for g in (result.get("research_gaps") or []) if isinstance(g, dict) and g.get("status") == s)
                                  for s in sorted(VALID_GAP_STATUS)},
            "n_rejected_gaps": len(result.get("rejected_gaps") or []),
            "n_reading_coverage_gaps": len((result.get("uncertainty") or {}).get("reading_coverage_gaps") or []),
        }
    dump_json(manifest, Path(args.out) / "run_manifest.json")
    print("run_manifest.json written, files hashed:", len(files))


def main():
    parser = argparse.ArgumentParser(description="研究前沿与趋势分析流水线")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("normalize")
    p.add_argument("--corpus", required=True)
    p.add_argument("--out", required=True)
    p.set_defaults(func=cmd_normalize)
    p = sub.add_parser("trend")
    p.add_argument("--corpus", required=True)
    p.add_argument("--out", required=True)
    p.set_defaults(func=cmd_trend)
    p = sub.add_parser("theme")
    p.add_argument("--corpus", required=True)
    p.add_argument("--aliases")
    p.add_argument("--out", required=True)
    p.set_defaults(func=cmd_theme)
    p = sub.add_parser("reps")
    p.add_argument("--corpus", required=True)
    p.add_argument("--out", required=True)
    p.set_defaults(func=cmd_reps)
    p = sub.add_parser("gaps")
    p.add_argument("--input", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--corpus", help="可选：提供语料以校验 forward_evidence 的 record_id 是否真实存在（幽灵来源直接拒）")
    p.set_defaults(func=cmd_gaps)
    p = sub.add_parser("manifest")
    p.add_argument("--work", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--corpus")
    p.add_argument("--result")
    p.set_defaults(func=cmd_manifest)
    p = sub.add_parser("bootstrap")
    p.add_argument("--case", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--force", action="store_true")
    p.set_defaults(func=cmd_bootstrap)
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
