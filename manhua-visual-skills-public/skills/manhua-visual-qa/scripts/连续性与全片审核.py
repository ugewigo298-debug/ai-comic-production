#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""漫剧视觉 L2 双镜连续性与 L3 全片汇总脚本 V1.0
L2 只做任务卡锚点比对、画面数值连续性测量与并排对比图，复杂语义由 L3 人工终审。
用法:
  python3 连续性与全片审核.py --mode pair --image-a <图A> --card-a SH02 --image-b <图B> --card-b SH03 \
      --task-cards <任务卡JSON> --output <L2报告JSON> --compare <并排对比图PNG>
  python3 连续性与全片审核.py --mode full --l1-dir <L1报告目录> --rulings <人工裁定JSON> --output <全片汇总JSON>
"""
import argparse
import glob
import json
import os
import re
import sys
from datetime import datetime
from PIL import Image, ImageDraw
import numpy as np

SCRIPT_VERSION = "1.0"


def quick_metrics(path):
    im = Image.open(path).convert("RGB")
    w, h = im.size
    small = im.copy()
    small.thumbnail((600, 600))
    a = np.asarray(small, dtype=np.float32)
    lum = 0.299 * a[:, :, 0] + 0.587 * a[:, :, 1] + 0.114 * a[:, :, 2]
    cool = ((a[:, :, 2] > a[:, :, 0] + 4) & (a[:, :, 2] >= a[:, :, 1] - 4)).mean() * 100
    return w, h, float(np.median(lum)), float(cool)


def compare_pair(args):
    cards = {}
    if args.task_cards and os.path.exists(args.task_cards):
        tc = json.load(open(args.task_cards, encoding="utf-8"))
        for s in tc.get("shots", []):
            cards[s["shot_id"]] = s
    ca, cb = cards.get(args.card_a, {}), cards.get(args.card_b, {})
    wa, ha, la, ba = quick_metrics(args.image_a)
    wb, hb, lb, bb = quick_metrics(args.image_b)
    dl, db = round(abs(la - lb), 1), round(abs(ba - bb), 1)
    issues = []

    if (wa, ha) != (wb, hb):
        issues.append({"issue_type": "尺寸突变", "severity": "medium",
                       "evidence": f"{args.card_a} {wa}x{ha} 与 {args.card_b} {wb}x{hb} 不一致",
                       "repair_action": "统一两镜输出规格"})
    if dl > 60:
        issues.append({"issue_type": "亮度突变", "severity": "medium",
                       "evidence": f"亮度中位差 {dl}", "repair_action": "人工核对光线衔接，必要时调整参考光"})
    if db > 35:
        issues.append({"issue_type": "色彩倾向突变", "severity": "medium",
                       "evidence": f"冷蓝占比差 {db}%", "repair_action": "人工核对场景光线与色调"})

    # 同一角色外观锁定项一致性
    la_lock = ca.get("appearance_lock", [])
    lb_lock = cb.get("appearance_lock", [])
    for item in la_lock:
        if item in lb_lock:
            continue
        role = item.split(":")[0]
        if any(x.startswith(role + ":") for x in lb_lock):
            issues.append({"issue_type": "角色锁定项不一致", "severity": "high",
                           "evidence": f"{args.card_a} 与 {args.card_b} 对 {role} 的锁定描述不同",
                           "repair_action": "按参考资产库统一锁定项并复检"})

    # 关键动作落点锚点一致性
    ka = ca.get("must_keep / forbidden_elements", {}).get("must_keep", [])
    kb = cb.get("must_keep / forbidden_elements", {}).get("must_keep", [])
    kbd_a, btn_a = any("键盘回车键上方" in x for x in ka), any("屏幕按钮" in x for x in ka)
    kbd_b, btn_b = any("键盘回车键上方" in x for x in kb), any("屏幕按钮" in x for x in kb)
    if (kbd_a and btn_b) or (btn_a and kbd_b):
        issues.append({"issue_type": "动作落点冲突", "severity": "critical",
                       "evidence": "相邻镜头分别记录屏幕按钮与键盘回车键上方两种落点",
                       "repair_action": "按任务卡统一为键盘回车键上方，重出冲突镜头"})
    elif (kbd_a != kbd_b) and (any("落点" in x for x in ka) or any("落点" in x for x in kb)):
        issues.append({"issue_type": "动作落点连续性风险", "severity": "high",
                       "evidence": f"{args.card_a} 与 {args.card_b} 对键盘回车键上方锚点的记录不一致",
                       "repair_action": "核对任务卡并统一动作落点"})

    critical = [x for x in issues if x["severity"] == "critical"]
    high = [x for x in issues if x["severity"] == "high"]
    gate = "BLOCK" if critical else ("NEEDS_REVIEW" if high else "PASS")
    conclusion = "REJECT" if critical else "NEEDS_REVIEW"

    # 并排对比图
    if args.compare:
        a = Image.open(args.image_a).convert("RGB")
        b = Image.open(args.image_b).convert("RGB")
        a.thumbnail((640, 366))
        b.thumbnail((640, 366))
        out = Image.new("RGB", (1280, 410), (247, 245, 240))
        out.paste(a, (0, 44))
        out.paste(b, (640, 44))
        d = ImageDraw.Draw(out)
        d.text((12, 14), f"{args.card_a}  亮度{la:.1f} 冷蓝{ba:.1f}%", fill=(40, 40, 40))
        d.text((652, 14), f"{args.card_b}  亮度{lb:.1f} 冷蓝{bb:.1f}%", fill=(40, 40, 40))
        os.makedirs(os.path.dirname(os.path.abspath(args.compare)), exist_ok=True)
        out.save(args.compare)

    rep = {
        "project_id": "koujing-A", "episode_id": "EP01",
        "review_id": f"L2-{args.card_a}-{args.card_b}-{datetime.now().strftime('%Y%m%d%H%M%S')}",
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "reviewer": f"连续性审核脚本V{SCRIPT_VERSION}",
        "review_level": "L2",
        "pair_ids": [args.card_a, args.card_b],
        "safety_gate": gate,
        "conclusion": conclusion,
        "l2_note": "L2只做锚点与数值连续性检查，复杂动作与语义衔接由L3人工终审",
        "metrics": {"delta_brightness": dl, "delta_cool_blue": db},
        "issues": issues,
        "compare_image": args.compare
    }
    with open(args.output, "w", encoding="utf-8") as f:
        json.dump(rep, f, ensure_ascii=False, indent=2)
    print(f"L2 {args.card_a}->{args.card_b} | 闸门 {gate} | 亮度差 {dl} | 冷蓝差 {db}% | 问题 {len(issues)}")
    return rep


def full_summary(args):
    reports = []
    files = args.l1_report or (sorted(glob.glob(os.path.join(args.l1_dir, "*.json"))) if args.l1_dir else [])
    for p in files:
        d = json.load(open(p, encoding="utf-8"))
        reports.extend(d.get("reports", []))
    rulings = {}
    if args.rulings and os.path.exists(args.rulings):
        rulings = json.load(open(args.rulings, encoding="utf-8"))
    # 按 shot_id 去重，取最后一条
    by_shot = {}
    for r in reports:
        by_shot[r["shot_id"]] = r
    rows = []
    for sid, r in sorted(by_shot.items()):
        human = rulings.get(sid, {})
        final = human.get("final_conclusion", "NEEDS_REVIEW")
        rows.append({"shot_id": sid, "l1_gate": r["safety_gate"],
                     "l1_issues": len(r["issues"]), "human_conclusion": final,
                     "human_note": human.get("note", ""),
                     "version": r["source_version"]})
    blocked = [x for x in rows if x["human_conclusion"] in ("REJECT", "REPAIR", "NEEDS_REVIEW")]
    hard_blocks = [x for x in rows if x["l1_gate"] == "BLOCK"]
    # 准入条件：29张必审镜头齐全、无未关闭人工阻断项、无L1高置信度硬拦截；L3人工终审拥有最终确认权
    passed = (len(rows) >= 29 and not blocked and not hard_blocks)
    out = {
        "project_id": "koujing-A", "episode_id": "EP01",
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "reviewer": f"全片汇总脚本V{SCRIPT_VERSION}",
        "shot_count": len(rows),
        "admission": "PASS" if passed else "BLOCK",
        "admission_rule": "29张必审镜头齐全，人工终审无REJECT/REPAIR/NEEDS_REVIEW，无L1高置信度硬拦截；低置信度疑似须由人工裁定关闭",
        "rows": rows
    }
    with open(args.output, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print(f"全片汇总 {len(rows)} 镜 | 准入 {out['admission']} | 阻断 {len(blocked)} 镜")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["pair", "full"], required=True)
    ap.add_argument("--image-a", default="")
    ap.add_argument("--image-b", default="")
    ap.add_argument("--card-a", default="")
    ap.add_argument("--card-b", default="")
    ap.add_argument("--task-cards", default="")
    ap.add_argument("--output", required=True)
    ap.add_argument("--compare", default="")
    ap.add_argument("--l1-dir", default="")
    ap.add_argument("--l1-report", action="append", default=[])
    ap.add_argument("--rulings", default="")
    args = ap.parse_args()
    if args.mode == "pair":
        compare_pair(args)
    else:
        full_summary(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
