"""Goal-driven 60-study-day plans.

The daily engine owns how a small block is taught and scored.  This module
owns *what the current cycle is for*: the active growth goal selects a
blueprint with four observable phases, and every day in the cycle carries that
goal and phase.  Blueprints arrange the existing, reviewed practice modules;
they do not pretend to ship a complete exam syllabus or invent a score.
"""
from __future__ import annotations

CYCLE_DAYS = 60

# Each phase is roughly 15 study days.  Order only arranges the selected
# practice blocks; the daily adaptive budget still decides how many fit.
BLUEPRINTS = {
    "foundation": {
        "label": "真正学会基础", "promise": "先能认读和拼写高频词，再用短句读懂、开口、写对。",
        "phases": [
            ("声音与高频词起步", "熟悉字母与常见声音，积累最常用的生活词；先读短句，不急着赶题量。", ["review", "vocab", "grammar", "reading", "writing", "translation", "cloze"]),
            ("把基本句型用熟", "围绕 be 动词、一般现在时和主谓宾，把高频词放进自己的短句里。", ["review", "grammar", "vocab", "reading", "writing", "translation", "cloze"]),
            ("读懂短篇并仿写", "读懂常见时态的小短文，找出原文依据；每周完成仿写并改一稿。", ["review", "vocab", "reading", "grammar", "writing", "cloze", "translation"]),
            ("四项基础综合", "把短阅读、基础完形、短句翻译与小短文放进同一节奏，回收旧错题。", ["review", "reading", "grammar", "translation", "writing", "cloze", "vocab"]),
        ],
    },
    "cet4": {
        "label": "大学英语四级", "promise": "先补高频基础和题型方法，再逐步完成四级风格的短篇训练；不承诺整本词书或过级。",
        "phases": [
            ("高频基础与句子骨架", "先补核心高频词和基本句法，为四级词句理解打地基，不直接硬啃整本四级词书。", ["review", "vocab", "grammar", "reading", "writing", "translation", "cloze"]),
            ("四级词句与短阅读", "在基础词上增加四级高频辨析，练习定位、指代、转折和同义替换。", ["review", "vocab", "reading", "grammar", "cloze", "translation", "writing"]),
            ("翻译写作常备句", "用一般现在时、过去时、连接和固定搭配完成短翻译与仿写；每篇按反馈改一处。", ["review", "vocab", "translation", "writing", "reading", "grammar", "cloze"]),
            ("限时混合小练", "按小份限时完成短阅读、完形、翻译或写作，重点复盘错因与时间分配。", ["review", "reading", "cloze", "translation", "writing", "vocab", "grammar"]),
        ],
    },
    "cet6": {
        "label": "大学英语六级", "promise": "在四级基础上优先扩词族、拆长句、练信息整合和表达升级；不承诺覆盖全部六级大纲。",
        "phases": [
            ("四级转六级词与长句", "先筛出高频差异词与词族，练主干、从句、指代和连接。", ["review", "vocab", "grammar", "reading", "writing", "translation", "cloze"]),
            ("段落逻辑与信息整合", "读短段和短篇，辨别段落功能、证据与作者态度，再用自己的话复述。", ["review", "vocab", "reading", "grammar", "cloze", "translation", "writing"]),
            ("表达升级：准确再丰富", "翻译和仿写先保证准确，再尝试连接、从句和更准确的搭配。", ["review", "vocab", "translation", "writing", "reading", "grammar", "cloze"]),
            ("综合限时与复盘", "混合阅读、完形、翻译、写作小练，按错误类型回收，不追求一次做整套。", ["review", "reading", "cloze", "translation", "writing", "vocab", "grammar"]),
        ],
    },
    "postgraduate": {
        "label": "考研英语", "promise": "从可读懂的长句和高频词起步，逐步练阅读证据、完形、翻译和短文写作；这是阶段训练，不等于完整考研水平。",
        "phases": [
            ("词句地基与长句拆解", "先补高频基础词，分清主谓宾、修饰、指代与连接；不会读长句就从短句开始。", ["review", "vocab", "grammar", "reading", "translation", "writing", "cloze"]),
            ("阅读证据与段落态度", "主旨、细节、推断和态度题都回到原文依据；练同义替换和段落关系。", ["review", "vocab", "reading", "grammar", "cloze", "translation", "writing"]),
            ("完形、翻译与写作句式", "用上下文选搭配，翻译先准确再润色；小作文和大作文先练审题、提纲与短段。", ["review", "vocab", "translation", "writing", "reading", "cloze", "grammar"]),
            ("迷你套题与错题回收", "做小份综合计时练，复盘定位、句法和表达问题；不押题、不承诺分数。", ["review", "reading", "cloze", "translation", "writing", "vocab", "grammar"]),
        ],
    },
    "ielts": {
        "label": "雅思", "promise": "围绕听辨、日常口语、信息定位与任务写作打基础；不把分数当作已达成的事实。",
        "phases": [
            ("听辨、发音与场景词", "练辨音、重音、跟读和日常场景高频词，先敢开口再提准确度。", ["review", "vocab", "grammar", "reading", "writing", "translation", "cloze"]),
            ("日常口语与信息定位", "用短回答描述熟悉话题；阅读练扫读定位和同义替换。", ["review", "vocab", "reading", "grammar", "writing", "translation", "cloze"]),
            ("表格书信与短议论文", "先写准任务结构和分段，再积累连接、数据描述与论证句式。", ["review", "vocab", "writing", "translation", "reading", "grammar", "cloze"]),
            ("小份模拟与修改", "在短时间块里完成小任务，按反馈改一稿，记录自己的常错表达。", ["review", "reading", "writing", "translation", "cloze", "vocab", "grammar"]),
        ],
    },
    "toefl": {
        "label": "托福", "promise": "从学术词句起步，逐步练短讲复述、学术阅读证据和结构化短写作；不承诺一次覆盖整套考试。",
        "phases": [
            ("学术词汇与句子", "先掌握基础学术词和清晰句型，朗读并复述短句。", ["review", "vocab", "grammar", "reading", "writing", "translation", "cloze"]),
            ("短讲座复述与学术阅读", "听短片段抓关键词，再口头复述；阅读练主旨、细节和推理依据。", ["review", "vocab", "reading", "grammar", "writing", "cloze", "translation"]),
            ("综合写作与转述", "先练准确转述、归纳观点和连接，再写短的结构化回答。", ["review", "vocab", "writing", "translation", "reading", "grammar", "cloze"]),
            ("限时迷你任务", "小份计时完成阅读、复述和写作，回听录音或复盘草稿后改一处。", ["review", "reading", "writing", "cloze", "translation", "vocab", "grammar"]),
        ],
    },
    "workplace": {
        "label": "工作英语", "promise": "先补日常高频词与清楚短句，再围绕邮件、会议、汇报和职场沟通做短文与口语练习。",
        "phases": [
            ("职场起步：高频词与清楚短句", "先能读懂、说清时间、人物、任务与请求；用简单句建立信心。", ["review", "vocab", "grammar", "reading", "writing", "translation", "cloze"]),
            ("邮件与即时消息", "练主题、称呼、目的、请求、截止时间和礼貌落款；写完按反馈改一稿。", ["review", "vocab", "writing", "reading", "grammar", "translation", "cloze"]),
            ("会议、汇报与澄清", "练表达进度、提问、请求重复和说明安排；把常用短句放进角色扮演。", ["review", "vocab", "reading", "grammar", "writing", "translation", "cloze"]),
            ("真实工作任务综合", "用短邮件、安排说明或口头汇报完成一次小任务，检查是否清楚、礼貌、准确。", ["review", "writing", "translation", "reading", "cloze", "vocab", "grammar"]),
        ],
    },
    "travel": {
        "label": "旅行与日常交流", "promise": "先练数字、时间、地点与礼貌短句，再逐步走到问路、点餐、酒店和突发求助。",
        "phases": [
            ("出行声音与高频词", "先熟悉字母声音、数字、时间和常见地点词，能跟读简短出行句。", ["review", "vocab", "grammar", "reading", "translation", "writing", "cloze"]),
            ("问路与交通短句", "听懂关键词，用简单句问路、确认方向和说明出发时间。", ["review", "vocab", "reading", "grammar", "translation", "writing", "cloze"]),
            ("酒店、点餐与购物", "练预订、入住、点餐、价格和礼貌请求；在口语角色扮演里把短句说完整。", ["review", "vocab", "translation", "writing", "reading", "grammar", "cloze"]),
            ("求助与情景小对话", "练没听清、遗失、改时间和身体不适时的求助表达，复盘后再说一遍。", ["review", "translation", "writing", "reading", "vocab", "cloze", "grammar"]),
        ],
    },
    "custom": {
        "label": "自定义目标", "promise": "先补高频词与短句，再把练习逐步移向你的具体用途，并用小任务检查是否能实际使用。",
        "phases": [
            ("说清用途，打高频基础", "先积累目标任务反复出现的基础词和清楚短句，不急着背完整本书。", ["review", "vocab", "grammar", "reading", "writing", "translation", "cloze"]),
            ("把词放进关键句型", "围绕目标场景练常用句式、词形和固定搭配，每次只抓一个考点。", ["review", "grammar", "vocab", "reading", "translation", "writing", "cloze"]),
            ("做一个小仿真任务", "完成一次与目标有关的小阅读、短翻译或仿写，先独立写再看反馈。", ["review", "vocab", "reading", "writing", "translation", "cloze", "grammar"]),
            ("按反馈修改并复用", "保留第一版，按反馈只改一两处；把更清楚的表达用进下一次任务。", ["review", "writing", "reading", "translation", "cloze", "vocab", "grammar"]),
        ],
    },
}


def blueprint(goal_type: str) -> dict:
    return BLUEPRINTS.get(goal_type, BLUEPRINTS["custom"])


def phase_for_day(day_no: int) -> int:
    """Four quarters cover exactly the 60-day cycle: 1–15, 16–30, 31–45, 46–60."""
    return min(3, max(0, (int(day_no) - 1) // 15))


def generate_goal_plan(goal: dict, diagnostic: dict, *, track: int | None = None,
                       daily_minutes: int | None = None, start_day: int = 1,
                       existing: list[dict] | None = None, cycle_no: int = 1) -> list[dict]:
    """Return 60 goal-labelled days, preserving existing completed prefix days.

    `existing` comes from the durable plan.  Days before start_day are kept
    verbatim; the new blueprint replaces only unstarted/remaining days.  Base
    block selection still comes from planner.generate_plan so adaptive budgets
    and reviewed content IDs stay authoritative.
    """
    from . import planner
    bp = blueprint(str(goal.get("goal_type", "custom")))
    minutes = int(daily_minutes if daily_minutes is not None else goal.get("daily_minutes") or 70)
    route = int(track if track is not None else (diagnostic or {}).get("track", 0))
    generated = planner.generate_plan(route, minutes)
    for day in generated:
        phase = phase_for_day(day["day_no"])
        name, detail, order = bp["phases"][phase]
        priority = {kind: i for i, kind in enumerate(order)}
        day["blocks"] = sorted(day["blocks"], key=lambda b: priority.get(b["type"], 99))
        day["title"] = f"第 {day['day_no']} 天 · {name}"
        # Name the concrete learning items under this goal's phase. Titles
        # change daily as grammar/reading/writing rotate; this is transparent
        # about which reusable lesson unit is being used, not just a renamed
        # generic route.
        assigned = planner._included(day["blocks"], minutes)
        unit_titles = [b["title"] for b in assigned if b["type"] != "review"][:4]
        day["focus"] = f"{detail} 本阶段：{name}。今天的小节：{'；'.join(unit_titles)}。"
        day["goal_id"] = goal.get("id")
        day["goal_type"] = goal.get("goal_type", "custom")
        day["goal_title"] = goal.get("title", "")
        day["phase_no"] = phase + 1
        day["phase_name"] = name
        day["cycle_no"] = cycle_no
        # Persisted blocks carry their curriculum identity.  This lets a later
        # goal change keep finished days truthfully labelled as the old goal,
        # without adding another database table or rewriting learner evidence.
        for block in day["blocks"]:
            block.update(goal_id=day["goal_id"], goal_type=day["goal_type"],
                         goal_title=day["goal_title"], phase_no=day["phase_no"],
                         phase_name=day["phase_name"], cycle_no=cycle_no)
    if existing and start_day > 1:
        keep = {int(d["day_no"]): d for d in existing if int(d["day_no"]) < start_day}
        generated = [keep.get(int(d["day_no"]), d) for d in generated]
    return generated


def plan_meta(goal: dict, bp: dict, *, cycle_no: int = 1, start_day: int = 1,
              synced_at: str = "", track: int | None = None) -> dict:
    return {
        "goal_id": goal.get("id"), "goal_type": goal.get("goal_type", "custom"),
        "goal_title": goal.get("title", ""), "goal_updated_at": goal.get("updated_at"),
        "label": bp["label"], "promise": bp["promise"], "cycle_days": CYCLE_DAYS,
        "cycle_no": int(cycle_no), "start_day": int(start_day), "synced_at": synced_at,
        "daily_minutes": int(goal.get("daily_minutes") or 0), "schema": 2,
        "track": track, "phases": [
            {"no": i + 1, "days": f"{i * 15 + 1}–{(i + 1) * 15}", "name": p[0], "focus": p[1]}
            for i, p in enumerate(bp["phases"])
        ],
    }
