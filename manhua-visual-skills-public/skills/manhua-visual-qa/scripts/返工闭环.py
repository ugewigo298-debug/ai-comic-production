#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""返工闭环脚本 V1.0：问题建单、修复关联、复检关闭、全程留痕
用法:
  python3 返工闭环.py --create --l1-report <旧版L1报告JSON> --ledger <台账JSON> --output <问题单JSON>
  python3 返工闭环.py --close --issue-id <问题ID> --fixed-image <修复图路径> --l1-report <复检L1报告JSON> \
      --ledger <台账JSON> --human-conclusion PASS --note <人工裁定说明>
"""
import argparse
import json
import os
import subprocess
import sys
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
CHECK = os.path.join(HERE, "质检脚本.py")


def load_ledger(path):
    if path and os.path.exists(path):
        return json.load(open(path, encoding="utf-8"))
    return {"version": "1.0", "issues": [], "history": []}


def save_ledger(path, ledger):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(ledger, f, ensure_ascii=False, indent=2)


def create(args):
    d = json.load(open(args.l1_report, encoding="utf-8"))
    ledger = load_ledger(args.ledger)
    reps = d.get("reports", [d]) if isinstance(d, dict) else d
    for rep in reps:
        for it in rep.get("issues", []):
            if it["issue_id"] in [x["issue_id"] for x in ledger["issues"]]:
                continue
            it["status"] = "待修复" if it["severity"] != "critical" else "升级人工"
            it["created_at"] = datetime.now().isoformat(timespec="seconds")
            it["target_skill"] = "manhua-visual-optimize/分镜构图与画面文字优化"
            ledger["issues"].append(it)
            ledger["history"].append({"time": it["created_at"], "action": "创建问题单",
                                      "issue_id": it["issue_id"], "status": it["status"]})
    save_ledger(args.ledger, ledger)
    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            json.dump(ledger, f, ensure_ascii=False, indent=2)
    print(f"问题单已创建，台账共 {len(ledger['issues'])} 条")
    return ledger


def close(args):
    ledger = load_ledger(args.ledger)
    target = None
    for it in ledger["issues"]:
        if it["issue_id"] == args.issue_id:
            target = it
            break
    if not target:
        print("找不到问题单", args.issue_id, file=sys.stderr)
        return 1
    # 对修复图重跑 L1 复检
    tmp = args.recheck_report or "/tmp/recheck.json"
    subprocess.run([sys.executable, CHECK, "--image", args.fixed_image,
                    "--output", tmp], check=True, capture_output=True, text=True)
    rep = json.load(open(tmp, encoding="utf-8"))["reports"][0]
    now = datetime.now().isoformat(timespec="seconds")
    target["status"] = "修复中" if args.human_conclusion != "PASS" else "已通过"
    target["retry_count"] = int(target.get("retry_count", 0)) + 1
    target["output_version"] = rep["source_version"]
    target["recheck"] = {
        "time": now, "fixed_image": os.path.abspath(args.fixed_image),
        "l1_gate": rep["safety_gate"], "l1_issues": len(rep["issues"]),
        "human_conclusion": args.human_conclusion, "note": args.note
    }
    ledger["history"].append({"time": now, "action": "复检并关闭" if args.human_conclusion == "PASS" else "复检未通过",
                              "issue_id": args.issue_id, "status": target["status"]})
    save_ledger(args.ledger, ledger)
    print(f"问题 {args.issue_id} 复检：L1 {rep['safety_gate']}，人工 {args.human_conclusion}，状态 {target['status']}")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--create", action="store_true")
    ap.add_argument("--close", action="store_true")
    ap.add_argument("--l1-report", default="")
    ap.add_argument("--ledger", required=True)
    ap.add_argument("--output", default="")
    ap.add_argument("--issue-id", default="")
    ap.add_argument("--fixed-image", default="")
    ap.add_argument("--recheck-report", default="")
    ap.add_argument("--human-conclusion", default="PASS")
    ap.add_argument("--note", default="")
    args = ap.parse_args()
    if args.create:
        create(args)
    elif args.close:
        return close(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
