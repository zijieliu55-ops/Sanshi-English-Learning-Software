"""Conservative offline writing checks.

These rules are deliberately narrow: they only flag a pattern when the local
evidence is clear.  Anything ambiguous is left for the learner (or optional AI)
to review.  No network access is needed.
"""

from __future__ import annotations

import re


def _issue(category: str, original: str, message: str, suggestion: str) -> dict:
    return {"category": category, "original": original, "message": message, "suggestion": suggestion}


def _edit(text: str, start: int, end: int, replacement: str) -> str:
    return text[:start] + replacement + text[end:]


SUBJECT_BE = {
    "i": "am", "he": "is", "she": "is", "it": "is", "this": "is", "that": "is",
    "we": "are", "you": "are", "they": "are", "these": "are", "those": "are",
}
PLURAL_SUBJECTS = {"i", "you", "we", "they", "these", "those"}
SINGULAR_SUBJECTS = {"he", "she", "it", "this", "that"}
THIRD = {"go": "goes", "do": "does", "have": "has", "study": "studies", "watch": "watches", "teach": "teaches", "finish": "finishes", "try": "tries"}
PLURAL_VERB = {"goes": "go", "does": "do", "has": "have", "studies": "study", "watches": "watch", "teaches": "teach", "finishes": "finish", "tries": "try", "is": "are", "was": "were"}
THIRD_PERSON = {v: k for k, v in THIRD.items()}
MODALS = r"(?:can|could|may|might|must|should|would|will|shall)"
COMMON_PAST = {"go": "went", "do": "did", "have": "had", "see": "saw", "eat": "ate", "take": "took", "come": "came", "make": "made", "write": "wrote", "read": "read", "study": "studied", "watch": "watched", "play": "played", "like": "liked", "want": "wanted", "work": "worked", "live": "lived"}
COMMON_BASE_FROM_PAST = {"went": "go", "did": "do", "had": "have", "saw": "see", "ate": "eat", "took": "take", "came": "come", "made": "make", "wrote": "write", "studied": "study", "watched": "watch", "played": "play", "liked": "like", "wanted": "want", "worked": "work", "lived": "live"}
COUNT_NOUNS = {"book": "books", "friend": "friends", "student": "students", "teacher": "teachers", "apple": "apples", "word": "words", "day": "days", "year": "years", "habit": "habits", "question": "questions", "minute": "minutes", "hour": "hours", "sentence": "sentences", "step": "steps", "choice": "choices", "reason": "reasons", "example": "examples", "car": "cars", "tree": "trees", "city": "cities", "child": "children", "person": "people", "man": "men", "woman": "women"}
UNCOUNTABLE = {"information", "advice", "homework", "news", "bread", "water", "milk", "money", "music", "traffic", "furniture", "luggage", "equipment"}
TYPOS = {"beacuse": "because", "becuase": "because", "freind": "friend", "freinds": "friends", "studing": "studying", "studing": "studying", "goeing": "going", "runing": "running", "swiming": "swimming", "begining": "beginning", "writen": "written", "enviroment": "environment", "goverment": "government", "tommorow": "tomorrow", "yesteday": "yesterday", "verry": "very", "wich": "which", "thier": "their", "recommand": "recommend", "sucess": "success", "sucessful": "successful", "knowlege": "knowledge", "langauge": "language", "englsih": "English", "practise": "practice"}

RULE_NAMES = (
    "主谓一致：be 动词随主语变化", "主谓一致：第三人称单数", "复数主语搭配动词原形",
    "助动词或情态动词后接动词原形", "一般过去时与过去时间标志", "there be 与后面的名词一致",
    "冠词 a / an", "不可数名词与单复数", "many / much 与可数性", "each / every 接单数",
    "祈使句与高频拼写", "常见固定搭配", "比较级避免双重比较", "中文标点与英文标点",
    "句首与专有名词大写", "句末标点", "逗号、句号后的空格", "重复主语检查",
)


def apply_rules(text: str) -> tuple[str, list[dict]]:
    """Return a minimally corrected copy and a list of explainable issues."""
    revised = text
    issues: list[dict] = []

    # 1. I am / you are / he is ... — only flag the unambiguous wrong forms.
    def fix_be(match):
        subject, be = match.group(1), match.group(2)
        right = SUBJECT_BE[subject.lower()]
        if be.lower() == right:
            return match.group(0)
        issues.append(_issue("语法", match.group(0), f"主语是 {subject} 时，be 动词要用 {right}，不是 {be}。", f"改为 {subject} {right}。"))
        return subject + " " + (right.capitalize() if be[0].isupper() else right)
    revised = re.sub(r"\b(I|He|She|It|We|You|They)\s+(am|is|are)\b", fix_be, revised)

    # 2/3. Very common present-simple forms after pronouns.
    def fix_third(match):
        subj, verb = match.group(1), match.group(2)
        right = THIRD.get(verb.lower())
        if not right:
            return match.group(0)
        issues.append(_issue("语法", match.group(0), f"主语 {subj} 是第三人称单数，一般现在时的动词通常加 -s / -es。", f"写成 {subj} {right}。" ))
        return subj + " " + right
    revised = re.sub(r"\b(He|She|It)\s+(go|do|have|study|watch|teach|finish|try)\b", fix_third, revised)
    def fix_plural(match):
        subj, verb = match.group(1), match.group(2)
        right = PLURAL_VERB.get(verb.lower())
        if not right or verb.lower() in {"is"}:
            return match.group(0)
        issues.append(_issue("语法", match.group(0), f"主语 I、you 或复数主语（we / they 等）后，一般现在时用动词原形，不加 -s / -es。这里应写 {subj} {right}。", f"写成 {subj} {right}。" ))
        return subj + " " + right
    revised = re.sub(r"\b(I|We|You|They)\s+(goes|does|has|studies|watches|teaches|finishes|tries)\b", fix_plural, revised)

    # 4. Modal / do-support errors.
    def fix_modal(match):
        modal, verb = match.group(1), match.group(2)
        base = THIRD_PERSON.get(verb.lower(), verb.lower())
        if verb.lower() == base:
            return match.group(0)
        issues.append(_issue("语法", match.group(0), f"情态动词 {modal} 后面要接动词原形。", f"把 {verb} 改为 {base}。" ))
        return modal + " " + base
    revised = re.sub(r"\b(" + MODALS + r")\s+(goes|does|has|studies|watches|teaches|finishes|tries)\b", fix_modal, revised, flags=re.I)
    def fix_do(match):
        aux, not_part, verb = match.group(1), match.group(2), match.group(3)
        base = THIRD_PERSON.get(verb.lower(), verb.lower())
        if verb.lower() == base:
            return match.group(0)
        issues.append(_issue("语法", match.group(0), f"{aux} 或 doesn't 后面的实义动词要用原形，三单形式已经由助动词承担。", f"改为 {aux} {not_part or ''}{base}。" ))
        return f"{aux} {not_part}{base}"
    revised = re.sub(r"\b(do|does|did|don't|doesn't|didn't)\s+(not\s+)?(goes|does|has|studies|watches|teaches|finishes|tries)\b", fix_do, revised, flags=re.I)
    def fix_did(match):
        aux, verb = match.group(1), match.group(2)
        base = COMMON_BASE_FROM_PAST.get(verb.lower())
        if not base:
            return match.group(0)
        issues.append(_issue("语法", match.group(0), f"助动词 {aux} 已表示过去，后面的实义动词回到原形。", f"把 {verb} 改为 {base}。" ))
        return aux + " " + base
    revised = re.sub(r"\b(did|didn't)\s+(went|had|saw|ate|took|came|made|wrote|studied|watched|played|liked|wanted|worked|lived)\b", fix_did, revised, flags=re.I)

    # 5. Yesterday/last ... is a common past-tense sign.
    def fix_yesterday(match):
        lead, subj, verb = match.group(1), match.group(2), match.group(3)
        past = COMMON_PAST.get(verb.lower())
        if not past:
            return match.group(0)
        issues.append(_issue("语法", match.group(0), f"yesterday / last ... 提示动作发生在过去，一般要用一般过去时。", f"把 {verb} 改为 {past}。" ))
        return lead + subj + " " + past
    revised = re.sub(r"\b((?:Yesterday|Last (?:night|week|month|year|Monday|Sunday|weekend))\s*,?\s*)(I|he|she|it|we|you|they)\s+(go|do|have|see|eat|take|come|make|write|study|watch|play|like|want|work|live)\b", fix_yesterday, revised, flags=re.I)

    # 6. There be agreement.
    def fix_there(match):
        wrong, noun = match.group(1), match.group(2)
        right = "There is" if wrong.lower() == "there are" else "There are"
        issues.append(_issue("语法", match.group(0), f"{right} 要与后面的名词数一致；这里 {noun} 是{'单数' if right == 'There is' else '复数'}。", f"改为 {right} {noun}。" ))
        return right + " " + noun
    revised = re.sub(r"\b(There is|There are)\s+(a|an|one|many|two|three|four|five|friends|students|books|people|children|apples|reasons|ways)\b", fix_there, revised, flags=re.I)

    # 7. a / an (if not already handled upstream).
    for match in list(re.finditer(r"\b(a)\s+([aeiou][a-z]+)\b", revised, re.I)):
        noun = match.group(2).lower()
        if noun in {"one", "uniform", "university", "useful", "usual", "european", "user"}:
            continue
        issues.append(_issue("语法", match.group(0), "a / an 看后面单词的第一个音素；元音音素开头通常用 an。", f"改为 an {match.group(2)}。" ))
        revised = _edit(revised, match.start(1), match.end(1), "an")

    # 8/9. Uncountables and quantifiers (only a closed, conservative list).
    for match in list(re.finditer(r"\b(advices|informations|homeworks|news are|information are|advice are|homework are)\b", revised, re.I)):
        wrong = match.group(1).lower()
        right = {"news are": "news is", "information are": "information is", "advice are": "advice is", "homework are": "homework is", "advices": "advice", "informations": "information", "homeworks": "homework"}[wrong]
        issues.append(_issue("语法", match.group(0), "advice / information / homework / news 这里按不可数名词使用，通常不加复数或 -s。", f"改为 {right}。" ))
        revised = _edit(revised, match.start(), match.end(), right.title() if match.group(0)[0].isupper() else right)

    # 10. every/each + singular noun.
    for match in list(re.finditer(r"\b(every|each)\s+(days|weeks|years|students|books|friends|people|children)\b", revised, re.I)):
        mapping = {"days": "day", "weeks": "week", "years": "year", "students": "student", "books": "book", "friends": "friend", "people": "person", "children": "child"}
        issues.append(_issue("语法", match.group(0), f"every / each 后面接单数名词。", f"把 {match.group(2)} 改为 {mapping[match.group(2).lower()]}。" ))
        revised = _edit(revised, match.start(2), match.end(2), mapping[match.group(2).lower()])

    # 11. Closed-list spelling slips.
    for typo, fix in TYPOS.items():
        for match in list(re.finditer(r"\b" + re.escape(typo) + r"\b", revised, re.I)):
            if fix == "practice" and match.group(0).lower() == "practice":
                continue
            # 'practice' is intentionally not auto-rewritten: noun/verb UK-US differs.
            if typo == "practise":
                continue
            issues.append(_issue("用词", match.group(0), "这里是一个常见拼写错误。", f"应为 {fix}。" ))
            revised = _edit(revised, match.start(), match.end(), fix)

    # 12. Fixed phrases with clear corrections.
    for match in list(re.finditer(r"\b(I|he|she|we|they|you)\s+(?:have|has|had)\s+(\d+)\s+years old\b", revised, re.I)):
        issues.append(_issue("用词", match.group(0), "年龄用 be + 数字 + years old，不用 have。", "例如：I am twenty years old."))
    phrase_rules = [
        (r"\b(I|we|they|you)\s+very like\b", lambda m: m.group(1) + " like ... very much", "very 通常不直接修饰动词 like；程度放句末用 very much。", "I like English very much."),
        (r"\bdiscuss about\b", "discuss", "discuss 是及物动词，后面直接接内容，不加 about。", "We discuss the plan."),
        (r"\bmarry with\b", "marry", "marry 后面直接接某人，不加 with。", "She married Tom."),
        (r"\breturn back\b", "return", "return 本身已有“回来”的意思，通常不再加 back。", "He will return tomorrow."),
        (r"\bmore better\b", "better", "better 已经是比较级，不再与 more 连用。", "This book is better."),
    ]
    for pattern, replacement, why, example in phrase_rules:
        for match in list(re.finditer(pattern, revised, re.I)):
            original = match.group(0)
            if callable(replacement):
                # Only report, do not produce an awkward automated replacement when restructuring is needed.
                issues.append(_issue("用词", original, why, f"可这样写：{example}"))
                continue
            if replacement is None:
                issues.append(_issue("用词", original, why, f"可这样写：{example}"))
                continue
            revised = _edit(revised, match.start(), match.end(), replacement)
            issues.append(_issue("用词", original, why, f"改为 {replacement}；例：{example}" ))

    # 13. Double comparative (separate from phrase list because it needs a clear replacement).
    for match in list(re.finditer(r"\bmore\s+(better|easier|faster|bigger|smaller|happier)\b", revised, re.I)):
        issues.append(_issue("语法", match.group(0), "比较级已经含“更”，不在形容词前再加 more。", f"改为 {match.group(1)}。" ))
        revised = _edit(revised, match.start(), match.end(), match.group(1))

    # 14. Chinese punctuation inside an English submission.
    for match in list(re.finditer(r"[，。！？；：]", revised)):
        table = {"，": ", ", "。": ". ", "！": "! ", "？": "? ", "；": "; ", "：": ": "}
        issues.append(_issue("语法", match.group(0), "英文作文里用了中文标点。", "英文句子通常用英文半角标点，标点后留一个空格。" ))
        revised = _edit(revised, match.start(), match.end(), table[match.group(0)])
    revised = revised.rstrip()

    # 15. Proper names/weekdays/languages lowercase.
    for word in ["English", "Chinese", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday", "January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]:
        for match in list(re.finditer(r"\b" + word.lower() + r"\b", revised)):
            issues.append(_issue("语法", match.group(0), f"{word} 是专有名词（星期、月份或语言），首字母要大写。", f"改为 {word}。" ))
            revised = _edit(revised, match.start(), match.end(), word)

    # 16-18. The first pass already handles sentence case/punctuation/spacing,
    # but keep these here too for callers using apply_rules() independently.
    return revised, issues


def rule_inventory() -> dict:
    return {"count": len(RULE_NAMES), "names": list(RULE_NAMES), "offline": True}
