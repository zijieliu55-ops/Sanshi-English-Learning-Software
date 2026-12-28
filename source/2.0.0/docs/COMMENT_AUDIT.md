# 注释清理与保留清单

审计范围：`source/2.0.0` 中 `app.py`、`desktop.py`、`companion/*.py`、`static/*.js`、`static/*.css`。测试代码、内容数据、Markdown 文档与生成资源不计入。

## 处置结果

- 已删除或化简 **61** 处：纯分隔线 27、分区横幅 21、带装饰横线的分组标题 7（保留文字，去掉装饰）、模板化分区标签 6。
- 注释只做清理与品牌更名，没有改变课程、评分、判题或存储逻辑。
- 删除对象均为空泛的装饰/模板标签；解释“为什么”、数据格式、兼容边界、已知回归和可执行约束的注释全部保留。
- 下方列出保留的全部代码注释；其中较长的解释性注释保留原文，其他多为短标签或内联说明。若仍希望移除某条，可直接指出文件与行号。
- 表中行号是审计/清理时记录的位置；清理后部分行号会前移，定位时请以原文片段搜索为准。下表引用的是迁移前路径前缀时为当时快照，现行唯一工作源码根为 `source/2.0.0`。

## 待确认：保留的代码注释

理由：以下注释提供约束、格式、规则范围、兼容性或排错信息，无法诚实判断为“无实质信息”；按“拿不准就留”的规则列为待确认清单。

| 文件 | 行 | 注释（节选） |
|---|---:|---|
| `companion/ai.py` | 122 | `# Usage accounting must never erase a reply the learner already paid for.` |
| `companion/ai.py` | 138 | `# DeepSeek's OpenAI-format endpoints default to thinking enabled.` |
| `companion/ai.py` | 139 | `# Without this opt-out, feedback requests can spend the whole output` |
| `companion/ai.py` | 140 | `# allowance on hidden reasoning and return an empty \`\`content\`\`.` |
| `companion/ai.py` | 178 | `# Reasoning models may put only a thought summary in reasoning_content` |
| `companion/ai.py` | 179 | `# and leave the actual answer empty when the output budget is spent.` |
| `companion/ai.py` | 180 | `# Never show hidden reasoning as if it were a checked final answer.` |
| `companion/ai.py` | 229 | `# Reasoning models spend tokens thinking before the short visible reply.` |
| `companion/ai.py` | 357 | `# Some compatible services do not implement GET /models.  Their` |
| `companion/ai.py` | 358 | `# response still proves the network endpoint exists; do not claim` |
| `companion/ai.py` | 359 | `# that a key or a real answer was verified.` |
| `companion/content.py` | 86 | `# The in-memory library is shared across app instances in tests, and a` |
| `companion/content.py` | 87 | `# stale persisted set may have been registered during an earlier` |
| `companion/content.py` | 88 | `# hydrate. Always refresh this generated id: once ensure_item decides` |
| `companion/content.py` | 89 | `# to rebuild stale vocabulary, the served endpoint must see the new` |
| `companion/content.py` | 90 | `# word ids rather than keep the first cached list forever.` |
| `companion/db.py` | 329 | `# Attach each answer to the day/block the learner was actually working on.` |
| `companion/db.py` | 330 | `# This makes next-day planning use first attempts from that day, never an` |
| `companion/db.py` | 331 | `# estimate based on calendar dates or page-close time.` |
| `companion/extra_content.py` | 1 | `# 补充原创语料，非原书摘录` |
| `companion/extra_content.py` | 16 | `# 15 篇原创短篇完形：每篇 6–8 空。` |
| `companion/extra_content.py` | 17 | `# 每个元素为 (title, text, blanks)；每个 blank 为` |
| `companion/extra_content.py` | 18 | `# (answer, options, answer_index, 中文解释)，且 options[answer_index] == answer。` |
| `companion/extra_content.py` | 250 | `# 24 个原创翻译任务，按 en-zh → zh-en → fill → reorder 循环，每种 6 题。` |
| `companion/extra_content.py` | 251 | `# en-zh / zh-en 带 groups 供要点批改；zh-en / fill / reorder 带 acceptable；` |
| `companion/extra_content.py` | 252 | `# reorder 另带 tokens（按正确顺序可还原 reference，句末标点不放进词块）。` |
| `companion/extra_content.py` | 254 | `# 第一轮：level 1 / 8 分钟` |
| `companion/extra_content.py` | 360 | `# 第二轮：level 2 / 10 分钟` |
| `companion/extra_content.py` | 468 | `# 第三轮：level 2 / 12 分钟` |
| `companion/extra_content.py` | 577 | `# 第四轮：level 3 / 15 分钟` |
| `companion/extra_content.py` | 682 | `# 第五轮：level 3 / 18 分钟` |
| `companion/extra_content.py` | 791 | `# 第六轮：level 4 / 20 分钟` |
| `companion/extra_content.py` | 899 | `# 8 个额外写作题材，字段与 studio._WRITING_BANK 的条目一一对应：` |
| `companion/extra_content.py` | 900 | `# title / prompt / frames / keywords / sample / sample_zh。` |
| `companion/extra_content.py` | 901 | `# 调用方可把它们并入 _WRITING_BANK，再沿用 _build_writing 的等级、词数和清单逻辑。` |
| `companion/extra_grammar.py` | 18 | `# g01 be 动词：am / is / are` |
| `companion/extra_grammar.py` | 69 | `# g02 英文句子的骨架：主谓宾` |
| `companion/extra_grammar.py` | 124 | `# g03 一般现在时与第三人称单数` |
| `companion/extra_grammar.py` | 175 | `# g04 名词单复数与 a / an` |
| `companion/extra_grammar.py` | 226 | `# g05 一般现在时的否定与疑问` |
| `companion/extra_grammar.py` | 277 | `# g06 现在进行时：正在做` |
| `companion/extra_grammar.py` | 328 | `# g07 一般过去时：说说已经发生的事` |
| `companion/extra_grammar.py` | 382 | `# g08 时间介词：at / on / in` |
| `companion/extra_grammar.py` | 433 | `# g09 情态动词：can / must / should` |
| `companion/extra_grammar.py` | 484 | `# g10 用 and / but / because / so 连接句子` |
| `companion/extra_grammar.py` | 543 | `# g11 like taking：把正在做的动作放在 like 后面` |
| `companion/growth.py` | 254 | `except Exception as exc:  # network / malformed model reply: local plan remains usable` |
| `companion/growth.py` | 356 | `# Version 1 metadata had no budget and was written by an earlier sync;` |
| `companion/growth.py` | 357 | `# it cannot prove the rows follow the current goal's daily minutes.` |
| `companion/growth.py` | 375 | `# Keep the learner's chosen small-block lengths; the daily cap decides how` |
| `companion/growth.py` | 376 | `# many of these blocks run, so goal replanning never resets pacing prefs.` |
| `companion/growth.py` | 418 | `# Durable attempts and the readable progress card remain untouched.` |
| `companion/growth.py` | 419 | `# Plan-only rows are restarted for the new cycle; archive old days first.` |
| `companion/growth.py` | 432 | `# Plans generated before block markers existed (or the old generic track)` |
| `companion/growth.py` | 433 | `# keep their completed days with an accurate neutral attribution.` |
| `companion/growth.py` | 443 | `# Persist the neutral attribution too: otherwise plan_get reads the` |
| `companion/growth.py` | 444 | `# untouched legacy JSON and cannot show which goal owned this day.` |
| `companion/growth.py` | 534 | `# Capability map: "learned" requires evidence, never just time spent.` |
| `companion/growth.py` | 570 | `# planner stores the diagnostic domains as a JSON column on a sqlite Row.` |
| `companion/growth.py` | 613 | `from . import speaking  # local import avoids a circular import at module load` |
| `companion/learning.py` | 37 | `# Generated items can predate a metadata field (for example translations` |
| `companion/learning.py` | 38 | `# created before \`\`minutes\`\` was stored). The catalog is what the home` |
| `companion/learning.py` | 39 | `# page asks for first, so one older generated item must never be able to` |
| `companion/learning.py` | 40 | `# take the whole start screen down. Use stable defaults for display` |
| `companion/learning.py` | 41 | `# metadata; the actual block duration still lives in today's plan.` |
| `companion/learning.py` | 54 | `# Vocabulary and spaced review` |
| `companion/learning.py` | 122 | `# Words are grouped in fixed blocks of 18 in the shipped list.` |
| `companion/learning.py` | 182 | `# Grammar` |
| `companion/learning.py` | 190 | `# Built-in lessons start with three items.  Generated daily lessons already` |
| `companion/learning.py` | 191 | `# assembled their nine items in studio._build_grammar.` |
| `companion/learning.py` | 204 | `# Do not ship answers to the browser before an attempt. Explanations arrive with the per-item feedback.` |
| `companion/learning.py` | 267 | `# The next same-format exercise gives a concrete transfer task; its` |
| `companion/learning.py` | 268 | `# answer stays hidden until the learner submits it on the page.` |
| `companion/learning.py` | 281 | `# Reading` |
| `companion/learning.py` | 290 | `# Hold the answer key back until a choice is submitted, so the first` |
| `companion/learning.py` | 291 | `# attempt is a real attempt and the explanation arrives as feedback.` |
| `companion/learning.py` | 363 | `# A readable reference explanation is not the same as a complete match:` |
| `companion/learning.py` | 364 | `# advanced clauses, non-finite verbs and passive structures go beyond the` |
| `companion/learning.py` | 365 | `# eleven local grammar lessons and should be expanded by the configured` |
| `companion/learning.py` | 366 | `# model.  Keep the curated reference as an offline fallback, clearly` |
| `companion/learning.py` | 367 | `# labelled as incomplete rather than pretending it came from a lesson.` |
| `companion/learning.py` | 378 | `# No curated explanation for this sentence (or the learner explicitly asks` |
| `companion/learning.py` | 379 | `# for a second opinion): ask the configured model for a structured answer.` |
| `companion/learning.py` | 450 | `# Cloze` |
| `companion/learning.py` | 494 | `# Point to another blank as the next small contrast task, instead of` |
| `companion/learning.py` | 495 | `# asking for an unguided repeat of the whole passage.` |
| `companion/learning.py` | 507 | `# Translation` |
| `companion/learning.py` | 604 | `# Writing: transparent local checks first, optional AI review second` |
| `companion/learning.py` | 647 | `# Chinese characters` |
| `companion/learning.py` | 651 | `# lowercase sentence starts` |
| `companion/learning.py` | 658 | `# English I` |
| `companion/learning.py` | 663 | `# Missing final punctuation` |
| `companion/learning.py` | 668 | `# like + bare verb` |
| `companion/learning.py` | 677 | `# be + bare action` |
| `companion/learning.py` | 685 | `# he/she/it + bare base verb (not after did/does/modal)` |
| `companion/learning.py` | 697 | `# articles a/an (a small, conservative list of vowel-initial words)` |
| `companion/learning.py` | 711 | `# common spelling slips` |
| `companion/learning.py` | 719 | `# Punctuation spacing` |
| `companion/learning.py` | 724 | `# Length and requested content` |
| `companion/learning.py` | 736 | `# Second pass: conservative grammar rules deployed with the offline app.` |
| `companion/learning.py` | 737 | `# If a rule cannot decide with confidence it stays silent; optional AI is` |
| `companion/learning.py` | 738 | `# only an additional layer, never required for these checks.` |
| `companion/learning.py` | 904 | `# Wrong-answer review and settings` |
| `companion/learning.py` | 953 | `# Do not reveal the original full sentence with the missing word;` |
| `companion/learning.py` | 954 | `# the prompt above already contains the tested options.` |
| `companion/materials.py` | 74 | `# Keep paragraph boundaries; drop inline-line fragmentation caused by many span tags.` |
| `companion/materials.py` | 109 | `# Some otherwise readable EPUBs contain a dangling manifest item that` |
| `companion/materials.py` | 110 | `# EbookLib follows during load. Read the standard OPF/spine directly.` |
| `companion/materials.py` | 131 | `# Ignore empty cover/nav stubs` |
| `companion/materials.py` | 211 | `# Detect image-only scans by sampling pages from the beginning, middle and end.` |
| `companion/materials.py` | 333 | `# An exact phrase is preferred; if it returns nothing we try all tokens below.` |
| `companion/offline_rules.py` | 51 | `# 1. I am / you are / he is ... — only flag the unambiguous wrong forms.` |
| `companion/offline_rules.py` | 61 | `# 2/3. Very common present-simple forms after pronouns.` |
| `companion/offline_rules.py` | 79 | `# 4. Modal / do-support errors.` |
| `companion/offline_rules.py` | 105 | `# 5. Yesterday/last ... is a common past-tense sign.` |
| `companion/offline_rules.py` | 115 | `# 6. There be agreement.` |
| `companion/offline_rules.py` | 123 | `# 7. a / an (if not already handled upstream).` |
| `companion/offline_rules.py` | 131 | `# 8/9. Uncountables and quantifiers (only a closed, conservative list).` |
| `companion/offline_rules.py` | 138 | `# 10. every/each + singular noun.` |
| `companion/offline_rules.py` | 144 | `# 11. Closed-list spelling slips.` |
| `companion/offline_rules.py` | 149 | `# 'practice' is intentionally not auto-rewritten: noun/verb UK-US differs.` |
| `companion/offline_rules.py` | 155 | `# 12. Fixed phrases with clear corrections.` |
| `companion/offline_rules.py` | 169 | `# Only report, do not produce an awkward automated replacement when restructuring is needed.` |
| `companion/offline_rules.py` | 178 | `# 13. Double comparative (separate from phrase list because it needs a clear replacement).` |
| `companion/offline_rules.py` | 183 | `# 14. Chinese punctuation inside an English submission.` |
| `companion/offline_rules.py` | 190 | `# 15. Proper names/weekdays/languages lowercase.` |
| `companion/offline_rules.py` | 196 | `# 16-18. The first pass already handles sentence case/punctuation/spacing,` |
| `companion/offline_rules.py` | 197 | `# but keep these here too for callers using apply_rules() independently.` |
| `companion/planner.py` | 144 | `# Daily plans use the four shipped prompts; generated review variants are` |
| `companion/planner.py` | 145 | `# registered into the same cache with other ids and must not shift this cycle.` |
| `companion/planner.py` | 148 | `# The handwritten library is c1–c3.  Dynamic extra units may share the` |
| `companion/planner.py` | 149 | `# same in-memory cache, so never derive shipped IDs by counting the merged` |
| `companion/planner.py` | 150 | `# list (that produced a missing c4 on a real learner database).` |
| `companion/planner.py` | 182 | `# Every track starts with review, words and one grammar point. Higher` |
| `companion/planner.py` | 183 | `# tracks earn reading first and then add translation/writing one at a` |
| `companion/planner.py` | 184 | `# time; no learner meets six substantial skill blocks on day one.` |
| `companion/planner.py` | 321 | `# Observed speed: total only real study seconds attached to blocks, so a` |
| `companion/planner.py` | 322 | `# paused tab or idle launcher never counts as fast learning.` |
| `companion/planner.py` | 330 | `# A learner can demonstrate readiness within one evening: several finished` |
| `companion/planner.py` | 331 | `# blocks plus a solid run of correct answers is enough to unlock enrichment` |
| `companion/planner.py` | 332 | `# without waiting for several calendar days to pass.  Merely clicking` |
| `companion/planner.py` | 333 | `# "finish" without answering does not trigger acceleration.` |
| `companion/planner.py` | 361 | `# Automatic enrichment needs evidence. Custom lower bounds are handled` |
| `companion/planner.py` | 362 | `# separately below and still apply in slow/fresh modes.` |
| `companion/planner.py` | 366 | `# Do not reopen a finished past day just to add enrichment. The current` |
| `companion/planner.py` | 367 | `# frontier (or a day whose enrichment is already in progress) gets extras.` |
| `companion/planner.py` | 372 | `# Do not make a short target longer in the name of adaptation. Normal` |
| `companion/planner.py` | 373 | `# learners get a small stretch ceiling; fast learners may use their full cap.` |
| `companion/planner.py` | 409 | `# For normal pace prefer comprehension and a preview of the next grammar` |
| `companion/planner.py` | 410 | `# point; fast pace gets the same pool but fills its full budget.` |
| `companion/planner.py` | 420 | `# Missing-type enrichment is automatic only when adaptive evidence is` |
| `companion/planner.py` | 421 | `# available, or when the user asked for a minimum above the base count.` |
| `companion/planner.py` | 439 | `# User-defined per-module daily count bounds. The upper bound is a ceiling` |
| `companion/planner.py` | 440 | `# even for adaptive enrichment; the lower bound is attempted after the` |
| `companion/planner.py` | 441 | `# normal plan, but never by exceeding the day's time ceiling.` |
| `companion/planner.py` | 504 | `# Exclude blocks intentionally left unassigned on a shorter day.` |
| `companion/planner.py` | 532 | `# Merge attempts and review-focused time for the seven visible modules.` |
| `companion/planner.py` | 608 | `# The stored plan is the stable 60-day spine. Each day's working copy is` |
| `companion/planner.py` | 609 | `# materialized on demand from the learner's current pace and saved so the` |
| `companion/planner.py` | 610 | `# same day resumes with the same item ids after a restart.` |
| `companion/planner.py` | 710 | `# A goal saved by an older build may leave a legacy generic plan. Bring` |
| `companion/planner.py` | 711 | `# it into agreement before the first screen (and its daily cap) is built.` |
| `companion/planner.py` | 789 | `# Allow length choices up to the largest option, including 25` |
| `companion/planner.py` | 790 | `# for vocabulary (the generator accepts 10–25 minute chunks).` |
| `companion/planner.py` | 888 | `# A rebuild uses the saved per-module durations, never silently resets` |
| `companion/planner.py` | 889 | `# the learner's 10–25 minute preferences back to factory defaults.` |
| `companion/planner.py` | 926 | `# Enrichment blocks are generated on demand; store their completion` |
| `companion/planner.py` | 927 | `# separately instead of rewriting the saved base plan.` |
| `companion/planner.py` | 1001 | `# Show exactly the blocks assigned for this day's target budget; the` |
| `companion/planner.py` | 1002 | `# stored list is a priority pool, not an invitation to do everything.` |
| `companion/planner.py` | 1004 | `# Day-level attribution comes from markers stored on its generated` |
| `companion/planner.py` | 1005 | `# blocks, so completed days retained after a goal change still show` |
| `companion/planner.py` | 1006 | `# the goal and phase they really belonged to.` |
| `companion/planner.py` | 1012 | `# Self-heal legacy completed days already marked as synced by an` |
| `companion/planner.py` | 1013 | `# older build: they predate goal ownership and stay neutrally labelled.` |
| `companion/planner.py` | 1029 | `active["milestones"] = []  # plan view only needs identity, not the whole goal` |
| `companion/planner.py` | 1038 | `# Round 2: one fixed checklist, then evaluate that day and adapt the next one.` |
| `companion/planner.py` | 1039 | `# The older helpers above remain as migration-compatible utilities for older` |
| `companion/planner.py` | 1040 | `# progress views; every live today/complete/card path resolves to these later` |
| `companion/planner.py` | 1041 | `# definitions in this module.` |
| `companion/planner.py` | 1151 | `# An idle page cannot supply speed evidence. Never turn missing timing into` |
| `companion/planner.py` | 1152 | `# a claim that the learner was fast.` |
| `companion/planner.py` | 1200 | `# A new evaluation supersedes an older stretch instruction on the same day.` |
| `companion/planner.py` | 1233 | `# The previous day's evaluation stores a review-heavy word plan on this` |
| `companion/planner.py` | 1234 | `# day's metadata. Apply it to copies of the blocks (not the raw plan rows)` |
| `companion/planner.py` | 1235 | `# so the item cache is rebuilt with that plan instead of silently rotating` |
| `companion/planner.py` | 1236 | `# new words. The generated payload then stays frozen for this day.` |
| `companion/planner.py` | 1264 | `# Registers updated helper for endpoint resolution. Routes already decorated` |
| `companion/planner.py` | 1265 | `# above look up block_complete at request time; the original view is rebound` |
| `companion/planner.py` | 1266 | `# below only for card statistics.` |
| `companion/speaking.py` | 90 | `# Never overwrite a finished take if a delayed chunk arrives.` |
| `companion/speaking.py` | 236 | `# Local rehearsal is deterministic: every reply keeps the conversation moving.` |
| `companion/speaking.py` | 247 | `# Optional real dialogue: only runs when the learner has configured AI.` |
| `companion/speaking.py` | 248 | `# Offline rehearsal stays deterministic and never waits on a network.` |
| `companion/speaking.py` | 269 | `# The model may finish once the scenario's minimum turns are` |
| `companion/speaking.py` | 270 | `# met, or extend for a little free conversation, with a hard cap.` |
| `companion/speaking.py` | 273 | `# A slow or malformed model must not break local rehearsal.` |
| `companion/studio.py` | 86 | `# A missing table should never take the whole learning app down.` |
| `companion/studio.py` | 98 | `# Vocabulary: new daily sets drawn from the high-frequency bank. Wrong words` |
| `companion/studio.py` | 99 | `# come back first; the other slots rotate so no two adjacent days are equal.` |
| `companion/studio.py` | 114 | `# Boolean presence is robust to huge books; for finer rank, count distinct` |
| `companion/studio.py` | 115 | `# indexed chunks containing the word without loading all text again.` |
| `companion/studio.py` | 139 | `# Wrong words return first. Words whose spaced repetition date has arrived` |
| `companion/studio.py` | 140 | `# follow. The plan for today can reserve a larger review share without` |
| `companion/studio.py` | 141 | `# changing the total number of words.` |
| `companion/studio.py` | 151 | `# Fill any unused review slots with further due words or fresh words, so` |
| `companion/studio.py` | 152 | `# the learner still receives the promised total for this time block.` |
| `companion/studio.py` | 160 | `# Primarily new words; when the bank is nearly exhausted, revisit the` |
| `companion/studio.py` | 161 | `# least recently reviewed words rather than repeating today's set.` |
| `companion/studio.py` | 191 | `# Grammar: the eleven stable teaching points stay the spine. Generated days` |
| `companion/studio.py` | 192 | `# change characters, example frames, order and a transfer sentence; this keeps` |
| `companion/studio.py` | 193 | `# the explanations dependable while preventing pure rote repetition.` |
| `companion/studio.py` | 221 | `# Change names consistently across lesson and exercises. Substitution only` |
| `companion/studio.py` | 222 | `# swaps same-gender, same-number proper nouns or same-category singular` |
| `companion/studio.py` | 223 | `# nouns, so agreement and articles remain valid.` |
| `companion/studio.py` | 243 | `# Noun swaps were deliberately removed: Chinese learners need dependable` |
| `companion/studio.py` | 244 | `# articles and collocations, and substring swaps like tea→milk inside` |
| `companion/studio.py` | 245 | `# "teacher" can silently corrupt an item. Name swaps above are whole-word,` |
| `companion/studio.py` | 246 | `# same-gender and applied identically to answer fields.` |
| `companion/studio.py` | 247 | `# Keep the three original examples and add six newly authored same-rule` |
| `companion/studio.py` | 248 | `# transfer items.  The complete written explanation travels with each` |
| `companion/studio.py` | 249 | `# item's feedback; the browser never receives answers before attempting.` |
| `companion/studio.py` | 257 | `# Readings: six original story families, each with rotating people, jobs,` |
| `companion/studio.py` | 258 | `# places and times. Longer paces keep the final section and add questions.` |
| `companion/studio.py` | 377 | `# Sentence-by-sentence AI analysis is optional; shorten the list for slow` |
| `companion/studio.py` | 378 | `# pacing so the page does not invite a beginner to dissect a whole essay.` |
| `companion/studio.py` | 424 | `# Cloze: generated from a small original story bank with context clues. Each` |
| `companion/studio.py` | 425 | `# day uses a different natural mini-text rather than replaying only 3 pages.` |
| `companion/studio.py` | 439 | `# Low pace offers only the first three blanks; higher pace keeps all.` |
| `companion/studio.py` | 442 | `# Remove unused placeholders from shown text.` |
| `companion/studio.py` | 453 | `# Translation: rotating task types and controlled sentence variations.` |
| `companion/studio.py` | 477 | `# Use a reliable simple pattern with a singular/plural-matched subject.` |
| `companion/studio.py` | 496 | `# have -> has; other verbs add s. read/go stay regular.` |
| `companion/studio.py` | 537 | `# Writing: original prompt frames. Pace changes required length and support.` |
| `companion/studio.py` | 573 | `# A withdrawn/re-evaluated support plan must not remain cached.` |
| `companion/studio.py` | 610 | `# Build only the title for this kind. A dict literal would` |
| `companion/studio.py` | 611 | `# evaluate every branch eagerly and raise KeyError for items` |
| `companion/studio.py` | 612 | `# that legitimately use a different field (for example` |
| `companion/studio.py` | 613 | `# translation.short_title or grammar.title without short_title).` |
| `companion/studio.py` | 636 | `# Keep the original built-in block usable if one generator` |
| `companion/studio.py` | 637 | `# fails unexpectedly. Honesty beats a broken lesson.` |
| `companion/studio.py` | 653 | `# Rollout refresh: on every launch, re-roll only the unstarted window.  We use` |
| `companion/studio.py` | 654 | `# conservative day-level pinning: a completed block, active timer, or any saved` |
| `companion/studio.py` | 655 | `# response/review item keeps that day's generated set byte-for-byte intact.` |
| `companion/studio.py` | 656 | `# Unstarted days keep stable ids, so planner and progress references do not move.` |
| `companion/study_plan.py` | 13 | `# Each phase is roughly 15 study days.  Order only arranges the selected` |
| `companion/study_plan.py` | 14 | `# practice blocks; the daily adaptive budget still decides how many fit.` |
| `companion/study_plan.py` | 130 | `# Name the concrete learning items under this goal's phase. Titles` |
| `companion/study_plan.py` | 131 | `# change daily as grammar/reading/writing rotate; this is transparent` |
| `companion/study_plan.py` | 132 | `# about which reusable lesson unit is being used, not just a renamed` |
| `companion/study_plan.py` | 133 | `# generic route.` |
| `companion/study_plan.py` | 143 | `# Persisted blocks carry their curriculum identity.  This lets a later` |
| `companion/study_plan.py` | 144 | `# goal change keep finished days truthfully labelled as the old goal,` |
| `companion/study_plan.py` | 145 | `# without adding another database table or rewriting learner evidence.` |
| `companion/writing_growth.py` | 169 | `# Unsent edits stay in the same draft; a version is born after feedback.` |
| `desktop.py` | 72 | `# 源码直接运行桌面入口时，资料仍是上一级的用户原始资料夹。` |
| `desktop.py` | 248 | `# 同机再次启动时复用已经在运行的服务；数据仍在同一个 LocalAppData。` |
| `desktop.py` | 259 | `# 优先固定端口；被其他程序占用时使用空闲端口，不干扰别的软件。` |
| `static\app.css` | 337 | `/* 自适应学习量、逐句拆解、AI 状态与答题区 */` |
| `static\app.css` | 394 | `/* 学习中可以随时停下；回来后从原小节继续。 */` |
| `static\app.css` | 492 | `/* Optional AI tutor: floats above the finish bar, never covers the lesson. */` |
| `static\app.css` | 519 | `/* Keep a real gutter for the floating helper so its trigger never covers      a lesson's "开始"/"继续" button at common laptop widths. */` |
| `static\app.js` | 77 | `// Replace only the small region that changed. Answering a question must not` |
| `static\app.js` | 78 | `// rebuild the page, move the reader's scroll position, or close other items.` |
| `static\app.js` | 121 | `// Leaving a lesson only suspends it. Its in-memory answers, drafts and` |
| `static\app.js` | 122 | `// feedback stay untouched until the learner explicitly finishes the block.` |
| `static\app.js` | 168 | `// Optional floating Q&A. It is deliberately separate from grading: local` |
| `static\app.js` | 169 | `// records remain authoritative and nothing is sent until the learner asks.` |
| `static\app.js` | 214 | `// Keep the learner's words on screen and back in the editor so trying` |
| `static\app.js` | 215 | `// again never requires retyping after a timeout or setup problem.` |
| `static\app.js` | 237 | `// 今日` |
| `static\app.js` | 334 | `// 短诊断` |
| `static\app.js` | 398 | `// 60 天路线` |
| `static\app.js` | 429 | `// 自由练习` |
| `static\app.js` | 451 | `// 高频词` |
| `static\app.js` | 506 | `// 语法微课` |
| `static\app.js` | 564 | `// 短阅读` |
| `static\app.js` | 593 | `// The wrapper is rendered once by paintReading().  Patches replace only` |
| `static\app.js` | 594 | `// its innerHTML; returning the wrapper again nested duplicate ids on` |
| `static\app.js` | 595 | `// every retry and made the second request target an ambiguous node.` |
| `static\app.js` | 611 | `// Strictly append the one new reply.  Replacing innerHTML here would remove` |
| `static\app.js` | 612 | `// and recreate earlier AI replies; on a second click that resets their` |
| `static\app.js` | 613 | `// boxes (and briefly collapses the first reply to zero height).` |
| `static\app.js` | 625 | `// Re-asking is append-only.  Freeze the original card and never put a` |
| `static\app.js` | 626 | `// spinner (or the result) inside it: changing its height moves every` |
| `static\app.js` | 627 | `// following sentence and causes the visible jump the learner reported.` |
| `static\app.js` | 640 | `// One click creates one immutable reply.  Earlier replies, the` |
| `static\app.js` | 641 | `// original analysis, and their DOM nodes are never replaced.` |
| `static\app.js` | 701 | `// 完形填空` |
| `static\app.js` | 740 | `// 翻译` |
| `static\app.js` | 799 | `// 写作` |
| `static\app.js` | 844 | `// 错题与间隔复习` |
| `static\app.js` | 897 | `// 学习档案` |
| `static\app.js` | 934 | `// 我的资料` |
| `static\app.js` | 980 | `// 设置` |
| `static\app.js` | 1119 | `// 动作分发` |
| `static\app.js` | 1196 | `// 计时与启动` |
| `static\app.js` | 1218 | `// Navigation never grades, ticks off or discards the lesson in progress.` |
| `static\app.js` | 1219 | `// go() flushes the active seconds and suspends the block; completion` |
| `static\app.js` | 1220 | `// (finishBlock) is the only place that marks it done and refreshes home.` |
| `static\app.js` | 1268 | `// Small integration surface for optional growth modules. Study views and all` |
| `static\app.js` | 1269 | `// local grading stay untouched; growth views are rendered by growth.js.` |
| `static\growth.css` | 1 | `/* Growth workspace additions. Reuses the paper/ink/green tokens in app.css. */` |
| `static\growth.js` | 182 | `// Re-render only to place the status banner; recording objects survive outside the DOM.` |

## 已删除与化简的条目

| 文件 | 原行号 | 类型 | 原文 |
|---|---:|---|---|
| `source/2.0.0/companion/extra_content.py` | 254 | 装饰性分隔线 | `# ---------- 第一轮：level 1 / 8 分钟 ----------` |
| `source/2.0.0/companion/extra_content.py` | 360 | 装饰性分隔线 | `# ---------- 第二轮：level 2 / 10 分钟 ----------` |
| `source/2.0.0/companion/extra_content.py` | 468 | 装饰性分隔线 | `# ---------- 第三轮：level 2 / 12 分钟 ----------` |
| `source/2.0.0/companion/extra_content.py` | 577 | 装饰性分隔线 | `# ---------- 第四轮：level 3 / 15 分钟 ----------` |
| `source/2.0.0/companion/extra_content.py` | 682 | 装饰性分隔线 | `# ---------- 第五轮：level 3 / 18 分钟 ----------` |
| `source/2.0.0/companion/extra_content.py` | 791 | 装饰性分隔线 | `# ---------- 第六轮：level 4 / 20 分钟 ----------` |
| `source/2.0.0/companion/extra_grammar.py` | 18 | 纯分隔线 | `# ------------------------------------------------------------------` |
| `source/2.0.0/companion/extra_grammar.py` | 70 | 纯分隔线 | `# ------------------------------------------------------------------` |
| `source/2.0.0/companion/extra_grammar.py` | 126 | 纯分隔线 | `# ------------------------------------------------------------------` |
| `source/2.0.0/companion/extra_grammar.py` | 178 | 纯分隔线 | `# ------------------------------------------------------------------` |
| `source/2.0.0/companion/extra_grammar.py` | 230 | 纯分隔线 | `# ------------------------------------------------------------------` |
| `source/2.0.0/companion/extra_grammar.py` | 282 | 纯分隔线 | `# ------------------------------------------------------------------` |
| `source/2.0.0/companion/extra_grammar.py` | 334 | 纯分隔线 | `# ------------------------------------------------------------------` |
| `source/2.0.0/companion/extra_grammar.py` | 389 | 纯分隔线 | `# ------------------------------------------------------------------` |
| `source/2.0.0/companion/extra_grammar.py` | 441 | 纯分隔线 | `# ------------------------------------------------------------------` |
| `source/2.0.0/companion/extra_grammar.py` | 493 | 纯分隔线 | `# ------------------------------------------------------------------` |
| `source/2.0.0/companion/extra_grammar.py` | 553 | 纯分隔线 | `# ------------------------------------------------------------------` |
| `source/2.0.0/companion/growth.py` | 534 | 装饰性分隔线 | `# ------ Capability map: "learned" requires evidence, never just time spent. ------` |
| `source/2.0.0/companion/learning.py` | 54 | 纯分隔线 | `# ---------------------------------------------------------------------------` |
| `source/2.0.0/companion/learning.py` | 183 | 纯分隔线 | `# ---------------------------------------------------------------------------` |
| `source/2.0.0/companion/learning.py` | 283 | 纯分隔线 | `# ---------------------------------------------------------------------------` |
| `source/2.0.0/companion/learning.py` | 453 | 纯分隔线 | `# ---------------------------------------------------------------------------` |
| `source/2.0.0/companion/learning.py` | 511 | 纯分隔线 | `# ---------------------------------------------------------------------------` |
| `source/2.0.0/companion/learning.py` | 609 | 纯分隔线 | `# ---------------------------------------------------------------------------` |
| `source/2.0.0/companion/learning.py` | 910 | 纯分隔线 | `# ---------------------------------------------------------------------------` |
| `source/2.0.0/companion/planner.py` | 1038 | 纯分隔线 | `# ===========================================================================` |
| `source/2.0.0/companion/planner.py` | 1043 | 纯分隔线 | `# ===========================================================================` |
| `source/2.0.0/companion/studio.py` | 99 | 纯分隔线 | `# ---------------------------------------------------------------------------` |
| `source/2.0.0/companion/studio.py` | 193 | 纯分隔线 | `# ---------------------------------------------------------------------------` |
| `source/2.0.0/companion/studio.py` | 260 | 纯分隔线 | `# ---------------------------------------------------------------------------` |
| `source/2.0.0/companion/studio.py` | 428 | 纯分隔线 | `# ---------------------------------------------------------------------------` |
| `source/2.0.0/companion/studio.py` | 458 | 纯分隔线 | `# ---------------------------------------------------------------------------` |
| `source/2.0.0/companion/studio.py` | 543 | 纯分隔线 | `# ---------------------------------------------------------------------------` |
| `source/2.0.0/companion/studio.py` | 660 | 纯分隔线 | `# ---------------------------------------------------------------------------` |
| `source/2.0.0/static/app.js` | 237 | 分区横幅 | `// ------------------------------------------------------------------` |
| `source/2.0.0/static/app.js` | 335 | 分区横幅 | `// ------------------------------------------------------------------` |
| `source/2.0.0/static/app.js` | 400 | 分区横幅 | `// ------------------------------------------------------------------` |
| `source/2.0.0/static/app.js` | 432 | 分区横幅 | `// ------------------------------------------------------------------` |
| `source/2.0.0/static/app.js` | 455 | 分区横幅 | `// ------------------------------------------------------------------` |
| `source/2.0.0/static/app.js` | 511 | 分区横幅 | `// ------------------------------------------------------------------` |
| `source/2.0.0/static/app.js` | 570 | 分区横幅 | `// ------------------------------------------------------------------` |
| `source/2.0.0/static/app.js` | 708 | 分区横幅 | `// ------------------------------------------------------------------` |
| `source/2.0.0/static/app.js` | 748 | 分区横幅 | `// ------------------------------------------------------------------` |
| `source/2.0.0/static/app.js` | 808 | 分区横幅 | `// ------------------------------------------------------------------` |
| `source/2.0.0/static/app.js` | 854 | 分区横幅 | `// ------------------------------------------------------------------` |
| `source/2.0.0/static/app.js` | 908 | 分区横幅 | `// ------------------------------------------------------------------` |
| `source/2.0.0/static/app.js` | 946 | 分区横幅 | `// ------------------------------------------------------------------` |
| `source/2.0.0/static/app.js` | 993 | 分区横幅 | `// ------------------------------------------------------------------` |
| `source/2.0.0/static/app.js` | 1133 | 分区横幅 | `// ------------------------------------------------------------------` |
| `source/2.0.0/static/app.js` | 1211 | 分区横幅 | `// ------------------------------------------------------------------` |
| `source/2.0.0/static/growth.js` | 47 | 分区横幅 | `/* ---------------- Goal + countdown ---------------- */` |
| `source/2.0.0/static/growth.js` | 122 | 分区横幅 | `/* ---------------- Speaking studio ---------------- */` |
| `source/2.0.0/static/growth.js` | 190 | 分区横幅 | `/* ---------------- Writing lab ---------------- */` |
| `source/2.0.0/static/growth.js` | 230 | 分区横幅 | `/* ---------------- Skills + no-hint check ---------------- */` |
| `source/2.0.0/static/growth.js` | 262 | 分区横幅 | `/* ---------------- Events ---------------- */` |
| `source/2.0.0/static/app.css` | 37 | 模板分区标签 | `/* Shell */` |
| `source/2.0.0/static/app.css` | 82 | 模板分区标签 | `/* Cards and layout */` |
| `source/2.0.0/static/app.css` | 95 | 模板分区标签 | `/* Dashboard */` |
| `source/2.0.0/static/app.css` | 137 | 模板分区标签 | `/* Buttons, pills */` |
| `source/2.0.0/static/app.css` | 155 | 模板分区标签 | `/* Forms and learning */` |
| `source/2.0.0/static/app.css` | 251 | 模板分区标签 | `/* Diagnosis, plan, library */` |
