# -*- coding: utf-8 -*-
"""第二版画面渲染：深色科技风 PPT 演示 + 动画，逐帧送进 ffmpeg"""
import json, math, subprocess
from PIL import Image, ImageDraw, ImageFont, ImageFilter

from render_config import OUT, ffmpeg_path, font_path

FF = ffmpeg_path()
FONT = font_path()
W, H = 1280, 720

BG      = (12, 17, 25)
GOLD    = (227, 168, 60)
GOLD_LT = (255, 205, 110)
WHITE   = (242, 240, 234)
GREY    = (138, 150, 166)
CARD    = (20, 30, 43)
CARD_LN = (34, 48, 66)
TEAL    = (79, 179, 168)
DIM     = (46, 60, 78)

with open(f"{OUT}/timeline.json", encoding="utf-8") as timeline:
    tl = json.load(timeline)
FPS = tl["fps"]; TOTAL = tl["total"]; STEPS = tl["steps"]; STAGE_OF = tl["stage_of"]
SCENES = tl["scenes"]

f_small = ImageFont.truetype(FONT, 20)
f_chap  = ImageFont.truetype(FONT, 24)
f_title = ImageFont.truetype(FONT, 54)
f_sub   = ImageFont.truetype(FONT, 23)
f_card  = ImageFont.truetype(FONT, 26)
f_step  = ImageFont.truetype(FONT, 20)
f_num   = ImageFont.truetype(FONT, 18)
f_tiny  = ImageFont.truetype(FONT, 16)
f_big   = ImageFont.truetype(FONT, 40)

# 预渲染静态底
base = Image.new("RGB", (W, H), BG)
bd = ImageDraw.Draw(base)
bd.rectangle([0, 0, 13, H], fill=GOLD)                     # 左侧金色竖条
for r in (250, 330, 420, 520):                               # 右上装饰弧线
    bd.arc([W-r-40, -r+40, W+r-40, r+40], 0, 90, fill=(27, 42, 58), width=2)
bd.text((72, 52), "AI COMIC STUDIO  /  PRODUCTION PLAYBOOK", font=f_small, fill=(96, 112, 132))
bd.line([(72, 656), (1208, 656)], fill=(30, 42, 58), width=1)


def ease(x):
    x = max(0.0, min(1.0, x))
    return x*x*(3-2*x)


def alpha_color(c1, c2, a):
    return tuple(int(c1[i] + (c2[i]-c1[i])*a) for i in range(3))


def wrap(text, font, maxw):
    out, cur = [], ""
    for ch in text:
        if font.getbbox(cur+ch)[2] > maxw and cur:
            out.append(cur); cur = ch
        else:
            cur += ch
    if cur: out.append(cur)
    return out


def draw_stepbar(d, sc, local, dur):
    """底部 12 环节紧凑珠链，按阶段高亮，核心环节额外强调"""
    x0, y = 72, 632
    bw, gap = 86, 8
    cur_stage = {"stage1":1,"stage2":2,"stage3":3,"stage4":4}.get(sc["id"])
    for i in range(12):
        x = x0 + i*(bw+gap)
        on = (cur_stage is not None and STAGE_OF[i] == cur_stage)
        core = (i+1) in sc.get("hl", [])
        if core:
            fill, line, tc = (58, 44, 20), GOLD, GOLD_LT
        elif on:
            fill, line, tc = (30, 40, 54), (110, 130, 152), (200, 210, 222)
        else:
            fill, line, tc = (18, 26, 37), CARD_LN, (80, 92, 108)
        d.rounded_rectangle([x, y, x+bw, y+26], radius=5, fill=fill, outline=line, width=1)
        d.text((x+7, y+3), f"{i+1:02d}", font=f_tiny, fill=tc)
        d.text((x+31, y+3), STEPS[i][:4], font=f_tiny, fill=tc)


def draw_overview_grid(d, sc, local):
    """全流程总览：12 个环节逐个点亮，分组着色"""
    x0, y0 = 72, 310
    cw, ch, gx, gy = 270, 78, 16, 14
    stage_col = {1:TEAL, 2:GOLD, 3:(120,150,200), 4:(190,130,180)}
    for i in range(12):
        r, c = divmod(i, 4)
        x, y = x0+c*(cw+gx), y0+r*(ch+gy)
        appear = ease((local - 1.0 - i*0.28)/0.5)
        if appear <= 0: continue
        col = stage_col[STAGE_OF[i]]
        fill = alpha_color(CARD, (36, 48, 64), appear)
        d.rounded_rectangle([x, y, x+cw, y+ch], radius=8, fill=fill,
                            outline=alpha_color(CARD_LN, col, appear*0.75), width=2)
        # 点亮瞬间的一道金光
        flash = max(0.0, 1 - abs(local-(1.0+i*0.28+0.35))/0.30)
        nc = alpha_color(col, GOLD_LT, flash)
        d.text((x+18, y+24), f"{i+1:02d}", font=f_chap, fill=nc)
        d.text((x+68, y+23), STEPS[i], font=f_card,
               fill=alpha_color(DIM, WHITE, appear))
    # 四阶段图例
    ly = 610
    names = ["内容与设定", "镜头与画面", "声音与成片", "发布与迭代"]
    for k in range(4):
        x = 72 + k*290
        col = stage_col[k+1]
        d.rounded_rectangle([x, ly, x+18, ly+18], radius=4, fill=col)
        d.text((x+28, ly-3), f"阶段{k+1}  {names[k]}", font=f_small,
               fill=alpha_color(DIM, GREY, ease((local-4.6)/0.8)))


def draw_loop(img, d, sc, local):
    """完整闭环动画：12 个节点围成环，光点跑一圈后回到起点"""
    cx, cy, rx, ry = 640, 470, 430, 140
    pts = []
    for i in range(12):
        a = -math.pi/2 + i*2*math.pi/12
        pts.append((cx+rx*math.cos(a), cy+ry*math.sin(a)))
    # 环线
    for i in range(12):
        x1,y1 = pts[i]; x2,y2 = pts[(i+1)%12]
        d.line([(x1,y1),(x2,y2)], fill=(34,48,66), width=3)
    # 光点沿环推进，2 秒起，13 秒跑完一圈
    prog = ease((local-1.6)/13.0)
    head = prog*12
    # 走过的连线镀金
    for i in range(12):
        if i+1 <= head:
            x1,y1 = pts[i]; x2,y2 = pts[(i+1)%12]
            d.line([(x1,y1),(x2,y2)], fill=GOLD, width=3)
    # 节点
    for i,(x,y) in enumerate(pts):
        lit = (i+1 <= head+0.001)
        col = GOLD_LT if lit else (60,76,96)
        r = 9 if lit else 7
        d.ellipse([x-r,y-r,x+r,y+r], fill=col, outline=GOLD if lit else CARD_LN, width=2)
        d.text((x, y-36), STEPS[i], font=f_num,
               fill=GOLD_LT if lit else DIM, anchor="mm")
    # 流动光点
    if 0 < head < 12.2:
        k = min(11, int(head)); frac = head-k
        x1,y1 = pts[k]; x2,y2 = pts[(k+1)%12]
        hx, hy = x1+(x2-x1)*frac, y1+(y2-y1)*frac
        glow = Image.new("RGBA",(W,H),(0,0,0,0))
        gd = ImageDraw.Draw(glow)
        gd.ellipse([hx-24,hy-24,hx+24,hy+24], fill=(255,205,110,150))
        glow = glow.filter(ImageFilter.GaussianBlur(14))
        img.paste(Image.alpha_composite(img.convert("RGBA"), glow).convert("RGB"),(0,0))
        d = ImageDraw.Draw(img)
        d.ellipse([hx-8,hy-8,hx+8,hy+8], fill=GOLD_LT)
    # 闭环成立的文字
    if local > 14.4:
        a = ease((local-14.4)/0.8)
        d.text((cx, cy-8), "闭环", font=f_big, fill=alpha_color(BG, GOLD_LT, a), anchor="mm")
        d.text((cx, cy+46), "复盘结论回到选题，驱动下一轮", font=f_small,
               fill=alpha_color(BG, GREY, a), anchor="mm")


def draw_scene(sc, local):
    img = base.copy()
    d = ImageDraw.Draw(img)
    dur = sc["dur"]
    # 章节标签
    d.text((72, 104), sc["chapter"], font=f_chap, fill=GOLD)
    # 标题淡入 + 上移
    a_t = ease((local-0.35)/0.8)
    if a_t > 0:
        yoff = int((1-a_t)*18)
        for j, ln in enumerate(wrap(sc["title"], f_title, 1130)):
            d.text((72, 160+j*68+yoff), ln, font=f_title,
                   fill=alpha_color(BG, WHITE, a_t))
    # 副标题
    a_s = ease((local-0.95)/0.7)
    if a_s > 0:
        nl = wrap(sc["title"], f_title, 1130)
        yy = 160 + len(nl)*68 + 14
        for j, ln in enumerate(wrap(sc["subtitle"], f_sub, 1130)):
            d.text((72, yy+j*34), ln, font=f_sub,
                   fill=alpha_color(BG, GREY, a_s))

    kind = sc["kind"]
    if kind == "overview":
        draw_overview_grid(d, sc, local)
    elif kind == "loop":
        draw_loop(img, d, sc, local)
        d = ImageDraw.Draw(img)
    else:
        # 卡片逐条淡入
        for i, txt in enumerate(sc["cards"]):
            a = ease((local-1.35-i*0.34)/0.55)
            if a <= 0: continue
            y = 312 + i*78
            d.rounded_rectangle([72, y, 1208, y+64], radius=8,
                                fill=alpha_color(BG, CARD, a),
                                outline=alpha_color(BG, CARD_LN, a), width=1)
            bar = GOLD if i%2==0 else TEAL
            d.rounded_rectangle([88, y+16, 94, y+48], radius=3,
                                fill=alpha_color(BG, bar, a))
            d.text((116, y+16), txt, font=f_card,
                   fill=alpha_color(BG, WHITE, a))
        if kind == "stage":
            draw_stepbar(d, sc, local, dur)

    # 底部进度条与页码
    gp = min(1.0, (sc["start"]+local)/TOTAL)
    d.rounded_rectangle([72, 688, 1208, 694], radius=3, fill=(28, 40, 56))
    if gp > 0:
        d.rounded_rectangle([72, 688, int(72+1136*gp), 694], radius=3, fill=GOLD)
    d.text((1208, 662), sc["page"], font=f_num, fill=GREY, anchor="ra")
    d.text((72, 662), sc["stage"], font=f_num, fill=GOLD)
    return img


def scene_at(t):
    for sc in SCENES:
        if sc["start"] <= t < sc["start"]+sc["dur"]:
            return sc, t-sc["start"]
    return SCENES[-1], SCENES[-1]["dur"]-0.01


def main():
    from pathlib import Path
    output = str(Path(OUT) / "AI漫剧生产全流程介绍-第二版.mp4")
    n = int(TOTAL*FPS)
    cmd = [FF, "-y", "-loglevel", "error", "-nostats",
           "-f","rawvideo","-pix_fmt","rgb24","-s",f"{W}x{H}","-r",str(FPS),"-i","-",
           "-i",f"{OUT}/final_audio.wav",
           "-c:v","libx264","-preset","medium","-crf","19","-pix_fmt","yuv420p",
           "-c:a","aac","-b:a","160k","-shortest",
           "-movflags","+faststart", output]
    import os
    import tempfile

    black = Image.new("RGB",(W,H),(0,0,0))
    # 将 ffmpeg 日志写入临时文件，避免管道写满时阻塞渲染。
    with tempfile.TemporaryFile() as log:
        with subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                              stderr=log) as p:
            try:
                for fi in range(n):
                    t = fi/FPS
                    sc, local = scene_at(t)
                    a = min(1.0, local/0.45, (sc["dur"]-local)/0.5, 1.0)
                    frame = draw_scene(sc, local)
                    if a < 1.0:
                        frame = Image.blend(black, frame, max(0.0,a))
                    p.stdin.write(frame.tobytes())
                    if fi % 480 == 0:
                        print(f"  渲染 {fi}/{n} 帧  {t:.0f}秒  {sc['id']}", flush=True)
                p.stdin.close()
            except BrokenPipeError:
                try:
                    p.stdin.close()
                except BrokenPipeError:
                    pass
            rc = p.wait()
        log.seek(0)
        err = log.read().decode("utf-8","ignore")
    print("ffmpeg 返回", rc)
    if rc != 0:
        raise RuntimeError(f"ffmpeg 合成失败：{err[-2000:]}")
    print("成片大小", os.path.getsize(output), "字节")


if __name__ == "__main__":
    main()
