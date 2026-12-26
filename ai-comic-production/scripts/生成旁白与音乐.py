# -*- coding: utf-8 -*-
"""第二版：生成专业男声旁白、科技感背景音乐、混音与时间轴"""
import asyncio, json, os, subprocess, re
import numpy as np
import edge_tts

from render_config import OUT, ffmpeg_path

FF = ffmpeg_path()
SR = 44100
VOICE = "zh-CN-YunjianNeural"   # 浑厚带激情的男声，适合有起伏的解说

# 每个场景给不同的语速和音高，让全片有起伏，避免一个调子念到底
PACE = {
    "intro":    ("+2%",  "+2Hz"),
    "overview": ("+4%",  "+4Hz"),
    "stage1":   ("+6%",  "+6Hz"),
    "stage2":   ("+8%",  "+10Hz"),
    "stage3":   ("+6%",  "+6Hz"),
    "stage4":   ("+4%",  "+4Hz"),
    "loop":     ("+6%",  "+8Hz"),
    "outro":    ("+0%",  "+0Hz"),
}

# 八个场景：开场目标、全流程总览、四个阶段、闭环动画、结尾目标
SCENES = [
    {
        "id": "intro", "kind": "intro", "stage": "00 项目目标", "page": "01 / 08",
        "title": "一条能反复运行的生产流水线",
        "subtitle": "把创作经验，沉淀为可复制的生产能力",
        "chapter": "项目目标",
        "cards": [
            "先把全流程跑通，不急着批量生产",
            "先验证效果，再决定工具和参数",
            "每次制作都记录耗时、成本与问题",
            "流程成熟后，再考虑自动化",
        ],
        "narration": "我们要搭建的，是一条能够反复运行的 AI 漫剧生产流水线。先把全流程跑通，把每一次制作的耗时、成本与问题都记下来，等流程成熟，再谈自动化。",
        "min_dur": 8.0, "hl": [],
    },
    {
        "id": "overview", "kind": "overview", "stage": "01 全流程总览", "page": "02 / 08",
        "title": "12 个环节，形成完整闭环",
        "subtitle": "从故事来源开始，到发布复盘结束，分成四个阶段推进",
        "chapter": "全流程总览",
        "cards": [],
        "narration": "从故事来源到发布复盘，整条流程拆成十二个环节，按内容与设定、镜头与画面、声音与成片、发布与迭代四个阶段推进。先看全局，再逐个拆开。",
        "min_dur": 8.0, "hl": [],
    },
    {
        "id": "stage1", "kind": "stage", "stage": "阶段一 · 内容与设定", "page": "03 / 08",
        "title": "内容与设定：先把根基打牢",
        "subtitle": "01 选题策划 → 02 剧本创作 → 03 人物设计 → 04 人物三视图 → 05 场景设计",
        "chapter": "阶段一",
        "cards": [
            "确定讲什么，锁定题材与受众",
            "把故事写成能直接开拍的剧本",
            "固定人物长相，出三视图",
            "建立可复用的场景库",
        ],
        "narration": "第一阶段，内容与设定。先定讲什么，再把故事写成能拍的剧本，然后固定人物长相，建立可复用的场景库。剧本、人物、场景是这一阶段的根基，后面所有画面都从这里长出来。",
        "min_dur": 8.0, "hl": [2, 3, 5],
    },
    {
        "id": "stage2", "kind": "stage", "stage": "阶段二 · 镜头与画面", "page": "04 / 08",
        "title": "镜头与画面：决定成片质感",
        "subtitle": "06 分镜设计 → 07 图片生成 → 08 视频生成",
        "chapter": "阶段二",
        "cards": [
            "把每场戏拆成具体镜头",
            "先做静态画面，确认风格一致",
            "再让画面动起来，生成视频片段",
        ],
        "narration": "第二阶段，镜头与画面。把每场戏拆成分镜，先生成静态图片，再让画面动起来。分镜决定节奏，视频生成决定成片质感，这两个环节最见功夫，也是全流程里最该花时间的地方。",
        "min_dur": 8.0, "hl": [6, 8],
    },
    {
        "id": "stage3", "kind": "stage", "stage": "阶段三 · 声音与成片", "page": "05 / 08",
        "title": "声音与成片：把问题挡在发布之前",
        "subtitle": "09 配音音效 → 10 剪辑包装 → 11 质量审核",
        "chapter": "阶段三",
        "cards": [
            "配上配音、配乐与音效",
            "剪辑包装，统一字幕与节奏",
            "逐项验收，不合格就返工",
        ],
        "narration": "第三阶段，声音与成片。配上配音和音效，剪辑包装，再逐项验收。画面、人物、配音、节奏，每一项都要过一遍，不合格就返工，把问题挡在发布之前。",
        "min_dur": 8.0, "hl": [],
    },
    {
        "id": "stage4", "kind": "stage", "stage": "阶段四 · 发布与迭代", "page": "06 / 08",
        "title": "发布与迭代：用数据改进下一次",
        "subtitle": "12 发布复盘 → 回到 01 选题策划",
        "chapter": "阶段四",
        "cards": [
            "发布成片，回收播放与互动数据",
            "记录哪一版钩子更留人",
            "把结论写进下一轮选题",
        ],
        "narration": "第四阶段，发布与迭代。发出去看数据，记录哪一版开头更留人，把结论写进下一轮选题。到第十二个环节，第一轮才算真正跑完。",
        "min_dur": 8.0, "hl": [12],
    },
    {
        "id": "loop", "kind": "loop", "stage": "02 生产闭环", "page": "07 / 08",
        "title": "十二个环节，首尾相接",
        "subtitle": "发布复盘得出的结论，直接回到选题策划，驱动下一轮生产",
        "chapter": "生产闭环",
        "cards": [],
        "narration": "十二个环节首尾相接，形成一条完整闭环。复盘得出的结论，直接回到选题策划，驱动下一轮生产。每转一圈，流程就更顺一点，成本更低一点，产出更稳一点。",
        "min_dur": 16.5, "hl": [],
    },
    {
        "id": "outro", "kind": "outro", "stage": "03 最终目标", "page": "08 / 08",
        "title": "标准化 · 自动化 · 规模化",
        "subtitle": "先跑通，再优化，把一个人的手艺变成一套持续产出的体系",
        "chapter": "最终目标",
        "cards": [
            "故事输入", "标准化制作", "质量验收", "成片输出与持续迭代",
        ],
        "narration": "最终目标，标准化，自动化，规模化。先跑通，再优化，把一个人的手艺，变成一套能持续产出的体系。这就是我们要建的一人公司生产底座。",
        "min_dur": 8.0, "hl": [],
    },
]

STEPS = ["选题策划","剧本创作","人物设计","人物三视图","场景设计","分镜设计",
         "图片生成","视频生成","配音音效","剪辑包装","质量审核","发布复盘"]
STAGE_OF = [1,1,1,1,1,2,2,2,3,3,3,4]


def wav_len(path):
    r = subprocess.run([FF, "-i", path], capture_output=True, text=True)
    m = re.search(r"Duration: (\d+):(\d+):(\d+\.\d+)", r.stderr)
    if not m:
        raise ValueError(f"无法读取音频时长：{path}；{r.stderr[-500:]}")
    h, mi, s = m.groups()
    return int(h)*3600 + int(mi)*60 + float(s)


async def gen_voices():
    for i, sc in enumerate(SCENES):
        mp3 = f"{OUT}/n{i}.mp3"
        wav = f"{OUT}/n{i}.wav"
        rate, pitch = PACE[sc["id"]]
        c = edge_tts.Communicate(sc["narration"], VOICE, rate=rate, pitch=pitch)
        await c.save(mp3)
        result = subprocess.run([FF,"-y","-i",mp3,"-ar",str(SR),"-ac","1",wav],
                                capture_output=True, text=True)
        if result.returncode:
            raise RuntimeError(f"旁白转换失败（场景 {sc['id']}）：{result.stderr[-1000:]}")
        sc["voice_len"] = wav_len(wav)
        print(f"  旁白 {i} {sc['id']:10s} {sc['voice_len']:.2f} 秒", flush=True)


def load_wav(path):
    import wave
    with wave.open(path, "rb") as w:
        d = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float64)
    return d


def make_music(dur):
    """明亮轻快的科技感音乐：大调琶音、薄和弦垫、轻快节奏点，去掉低沉低频"""
    n = int(dur * SR)
    out = np.zeros(n)
    # C 大调 I-V-vi-IV，明亮音区，每个和弦三个音
    chords = [
        (523.25, 659.25, 783.99),   # C
        (392.00, 493.88, 587.33),   # G
        (440.00, 523.25, 659.25),   # Am
        (349.23, 440.00, 523.25),   # F
    ]
    chord_len = 4.0
    step = 0.5
    # 钢片琴式琶音，每 0.5 秒弹一个音，带高八度点缀和轻快节奏点
    for k, start in enumerate(np.arange(0, dur, step)):
        ci = int(start // chord_len) % 4
        note = chords[ci][k % 3]
        a = int(start*SR); b = min(n, a+int(0.55*SR))
        if a >= n: break
        tt = np.arange(b-a)/SR
        env = np.exp(-tt*7)
        tone = (0.62*np.sin(2*np.pi*note*tt)
                + 0.20*np.sin(2*np.pi*note*2*tt)
                + 0.08*np.sin(2*np.pi*note*3*tt))
        out[a:b] += tone*env*0.55
        out[a:b] += 0.16*np.sin(2*np.pi*note*2*tt)*np.exp(-tt*11)
        tb = min(n, a+int(0.03*SR))
        t2 = np.arange(tb-a)/SR
        out[a:tb] += 0.05*np.sin(2*np.pi*2400*t2)*np.exp(-t2*90)
    # 很薄的中频和弦垫，只做托底，不做低频轰鸣
    for ci in range(4):
        root = chords[ci][0]/2
        for start in np.arange(ci*chord_len, dur, 4*chord_len):
            a = int(start*SR); b = min(n, a+int(chord_len*SR))
            if a >= n: break
            tt = np.arange(b-a)/SR
            env = np.clip(np.minimum(1, tt/0.8)*np.minimum(1, (chord_len-tt)/0.8), 0, 1)
            out[a:b] += (0.10*np.sin(2*np.pi*root*tt)
                         + 0.04*np.sin(2*np.pi*root*2*tt))*env
    # 一点回声，增加空间感
    delay = int(0.22*SR)
    out[delay:] += out[:-delay]*0.22
    fade = int(1.5*SR)
    env = np.ones(n)
    env[:fade] = np.linspace(0, 1, fade)
    env[-fade:] = np.linspace(1, 0, fade)
    out *= env
    out /= max(1e-9, np.max(np.abs(out)))
    return out * 0.18 * 32767


def main():
    os.makedirs(OUT, exist_ok=True)
    print("生成旁白中...", flush=True)
    asyncio.run(gen_voices())

    # 计算时间轴：每个场景时长 = max(旁白+短留白, 动画保护下限)
    cursor = 0.0
    for sc in SCENES:
        need = sc["voice_len"] + 1.9
        sc["dur"] = max(need, sc["min_dur"])
        sc["start"] = cursor
        sc["voice_at"] = cursor + 0.75     # 旁白在场景开始后 0.75 秒进
        cursor += sc["dur"]
    total = cursor
    print(f"全片时长 {total:.1f} 秒（{total/60:.2f} 分钟）", flush=True)

    # 铺旁白到总音轨
    narr = np.zeros(int(total*SR)+SR)
    for i, sc in enumerate(SCENES):
        d = load_wav(f"{OUT}/n{i}.wav")
        a = int(sc["voice_at"]*SR)
        narr[a:a+len(d)] += d

    music = make_music(total + 1)
    music = music[:len(narr)]
    mix = narr * 0.92 + music * 0.38
    peak = np.max(np.abs(mix))
    if peak > 32000:
        mix *= 32000/peak
    mix = np.clip(mix, -32768, 32767).astype(np.int16)

    import wave
    w = wave.open(f"{OUT}/final_audio.wav","wb")
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
    w.writeframes(mix.tobytes()); w.close()

    tl = {"fps": 24, "total": total, "sr": SR, "steps": STEPS,
          "stage_of": STAGE_OF, "scenes": SCENES}
    with open(f"{OUT}/timeline.json", "w", encoding="utf-8") as timeline:
        json.dump(tl, timeline, ensure_ascii=False, indent=1)
    print("时间轴与音轨已生成", flush=True)

if __name__ == "__main__":
    main()
