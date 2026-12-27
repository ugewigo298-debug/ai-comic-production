#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""漫剧视觉 L1 确定性质检脚本 V1.0
只做确定性测量与安全闸门扫描，单独不批准视觉质量。
用法:
  python3 质检脚本.py --image <图片路径> --task-card <任务卡JSON> --output <报告JSON>
  python3 质检脚本.py --image <图1> --image <图2> --output <报告JSON>
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime
import numpy as np
from PIL import Image

SCRIPT_VERSION = "1.0"
HERE = os.path.dirname(os.path.abspath(__file__))
OCR_SWIFT = os.path.join(HERE, "ocr_vision.swift")

FORBIDDEN_WORDS = [
    # 使用前替换成自己项目里需要拦截的真实公司名、人名、地名、路名、旧编号
    "示例真实公司名", "示例真实人名", "示例真实地名", "示例真实路名", "OLD-",
    "登录凭据", "访问令牌", "密钥", "口令", "密码",
    "token", "password", "apikey", "secret", "watermark", "logo"
]
ALLOWED_CODE = re.compile(r"GB-\d{4}-\d{4}")
NUMBER_RE = re.compile(r"(?<![A-Za-z0-9])-?\d+(?:\.\d+)?(?![A-Za-z0-9])")
ALNUM_RE = re.compile(r"(?<![A-Za-z0-9])[A-Za-z]{1,4}\d{1,4}(?![A-Za-z0-9])")


def metrics_of(path):
    im = Image.open(path)
    w, h = im.size
    rgb = im.convert("RGB")
    small = rgb.copy()
    small.thumbnail((800, 800))
    a = np.asarray(small, dtype=np.float32)
    lum = 0.299 * a[:, :, 0] + 0.587 * a[:, :, 1] + 0.114 * a[:, :, 2]
    gray = lum
    lap = (-4 * gray[1:-1, 1:-1] + gray[:-2, 1:-1] + gray[2:, 1:-1]
           + gray[1:-1, :-2] + gray[1:-1, 2:])
    r, g, b = a[:, :, 0], a[:, :, 1], a[:, :, 2]
    cool = ((b > r + 4) & (b >= g - 4)).mean() * 100
    with open(path, "rb") as f:
        sha = hashlib.sha256(f.read()).hexdigest()[:16]
    return {
        "width": w,
        "height": h,
        "format": im.format,
        "brightness_median": round(float(np.median(lum)), 1),
        "sharpness_median": round(float(np.var(lap)), 1),
        "cool_blue_ratio": round(float(cool), 1),
        "file_size_bytes": os.path.getsize(path),
        "image_sha256_16": sha
    }


def ocr_of(path):
    if not os.path.exists(OCR_SWIFT):
        return [], "OCR组件缺失"
    try:
        r = subprocess.run(["swift", OCR_SWIFT, path], capture_output=True, text=True, timeout=60)
        data = json.loads(r.stdout.strip() or "[]")
        return data, ""
    except Exception as e:
        return [], f"OCR执行失败: {type(e).__name__}"


def scan_text(items):
    hits = []
    for it in items:
        txt = (it.get("text") or "").strip()
        if not txt:
            continue
        conf = it.get("confidence", 0)
        cleaned = ALLOWED_CODE.sub("", txt)
        # 允许清单里的虚拟编号单独记录，不报违规
        if ALLOWED_CODE.search(txt):
            hits.append({"text": ALLOWED_CODE.search(txt).group(0), "type": "允许清单虚拟编号",
                         "severity": "low", "confidence": conf, "action": "豁免"})
        box = {"x": it["x"], "y": it["y"], "w": it["w"], "h": it["h"]} if all(k in it for k in ("x", "y", "w", "h")) else None
        for w in FORBIDDEN_WORDS:
            if w.lower() in txt.lower():
                hits.append({"text": txt, "type": "禁止清单命中", "detail": w,
                             "severity": "critical", "confidence": conf, "box": box,
                             "action": "安全闸门拦截，转人工确认"})
        for m in NUMBER_RE.finditer(cleaned):
            val = m.group(0)
            if len(val.replace("-", "").replace(".", "")) >= 1:
                hard = float(conf) >= 0.5
                hits.append({"text": val, "type": "可读精确数字",
                             "severity": "critical" if hard else "high",
                             "confidence": conf, "box": box,
                             "action": "安全闸门拦截，画面须改抽象色条" if hard else "低置信度疑似数字，转人工对照局部证据图确认"})
        for m in ALNUM_RE.finditer(cleaned):
            hits.append({"text": m.group(0), "type": "可读字母数字混排",
                         "severity": "high", "confidence": conf, "box": box,
                         "action": "人工复核是否属于剧情必要文字"})
    return hits


def crop_evidence(path, box, out_path):
    if not box:
        return ""
    try:
        im = Image.open(path).convert("RGB")
        w, h = im.size
        x0 = max(0, int((box["x"] - 0.03) * w))
        y0 = max(0, int((box["y"] - 0.03) * h))
        x1 = min(w, int((box["x"] + box["w"] + 0.03) * w))
        y1 = min(h, int((box["y"] + box["h"] + 0.03) * h))
        crop = im.crop((x0, y0, x1, y1))
        crop.save(out_path)
        return out_path
    except Exception:
        return ""


def make_issues(shot_id, hits, metrics, image_path, evidence_dir):
    issues = []
    for i, hit in enumerate(hits, 1):
        if hit.get("action") == "豁免":
            continue
        ev = f"OCR识别文本「{hit['text']}」，置信度{hit.get('confidence', 0):.2f}；{hit.get('detail','')}"
        if hit.get("box") and evidence_dir:
            os.makedirs(evidence_dir, exist_ok=True)
            cp = crop_evidence(image_path, hit["box"],
                               os.path.join(evidence_dir, f"{shot_id}-L1-{i:02d}.png"))
            if cp:
                ev += f"；局部证据图 {os.path.basename(cp)}"
        issues.append({
            "issue_id": f"{shot_id}-L1-{i:02d}",
            "shot_id": shot_id,
            "issue_type": hit["type"],
            "severity": hit["severity"],
            "score": None,
            "confidence": float(hit.get("confidence", 0)),
            "evidence": ev,
            "repair_action": hit["action"],
            "target_skill": "manhua-visual-optimize/分镜构图与画面文字优化",
            "source_version": metrics["image_sha256_16"],
            "output_version": "",
            "status": "待修复" if hit["severity"] != "critical" else "升级人工",
            "retry_count": 0,
            "reviewer": "质检脚本V1.0",
            "timestamp": datetime.now().isoformat(timespec="seconds")
        })
    return issues


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", action="append", required=True)
    ap.add_argument("--task-card", default="")
    ap.add_argument("--output", default="")
    ap.add_argument("--evidence-dir", default="")
    args = ap.parse_args()

    card_map = {}
    if args.task_card and os.path.exists(args.task_card):
        tc = json.load(open(args.task_card, encoding="utf-8"))
        for s in tc.get("shots", []):
            card_map[s["shot_id"]] = s

    reports = []
    for path in args.image:
        if not os.path.exists(path):
            print(f"找不到图片: {path}", file=sys.stderr)
            continue
        base = os.path.basename(path)
        if len(re.findall(r"SH\d{2}", base)) > 1:
            print(f"跳过非单镜文件（多镜拼图或验收总览）: {base}", file=sys.stderr)
            continue
        shot_id = re.search(r"(SH\d{2})", base)
        shot_id = shot_id.group(1) if shot_id else "UNKNOWN"
        m = metrics_of(path)
        ocr_items, ocr_err = ocr_of(path)
        hits = scan_text(ocr_items)
        issues = make_issues(shot_id, hits, m, path, args.evidence_dir)
        critical = [x for x in issues if x["severity"] == "critical"]
        high = [x for x in issues if x["severity"] == "high"]
        if critical:
            gate, conclusion = "BLOCK", "REJECT"
        elif high:
            gate, conclusion = "NEEDS_REVIEW", "NEEDS_REVIEW"
        elif ocr_err:
            gate, conclusion = "NEEDS_REVIEW", "NEEDS_REVIEW"
        else:
            gate, conclusion = "PASS", "NEEDS_REVIEW"
        # 说明：L1 脚本只做确定性测量与安全闸门；视觉质量结论需 L2/L3 与人工终审
        rep = {
            "project_id": "koujing-A",
            "episode_id": "EP01",
            "review_id": f"{shot_id}-L1-{datetime.now().strftime('%Y%m%d%H%M%S')}",
            "timestamp": datetime.now().isoformat(timespec="seconds"),
            "reviewer": f"质检脚本V{SCRIPT_VERSION}",
            "review_level": "L1",
            "shot_id": shot_id,
            "image_path": os.path.abspath(path),
            "task_card_present": shot_id in card_map,
            "source_version": m["image_sha256_16"],
            "score": None,
            "confidence": 1.0 if not critical else 0.95,
            "conclusion": conclusion,
            "l1_note": "L1脚本不单独批准视觉质量；PASS仅代表确定性规则与安全闸门未拦截",
            "safety_gate": gate,
            "checks": [
                {"item": "dialogue_text", "status": "fail" if critical else ("warn" if high else "pass"),
                 "note": f"文字识别{len(ocr_items)}条，命中问题{len(hits)}条" + (f"；{ocr_err}" if ocr_err else "")},
                {"item": "style_consistency", "status": "needs_review",
                 "note": f"冷蓝占比{m['cool_blue_ratio']}%，亮度中位{m['brightness_median']}，锐度中位{m['sharpness_median']}，需人工对照风格库"}
            ],
            "issues": issues,
            "metrics": m,
            "ocr_items": ocr_items
        }
        reports.append(rep)
        print(f"{shot_id} | 安全闸门 {gate} | 结论 {conclusion} | 问题 {len(issues)} | "
              f"尺寸 {m['width']}x{m['height']} | 亮度 {m['brightness_median']} | 锐度 {m['sharpness_median']} | 冷蓝 {m['cool_blue_ratio']}%")

    out = {"script_version": SCRIPT_VERSION, "timestamp": datetime.now().isoformat(timespec="seconds"),
           "count": len(reports), "reports": reports}
    if args.output:
        os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
        with open(args.output, "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False, indent=2)
        print("报告已写入", args.output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
