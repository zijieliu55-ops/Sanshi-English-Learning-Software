"""补充语法练习（只含数据，不联网、不读写数据库）。

为内置 11 个语法点 g01..g11 各提供 6 道原创短练习。题目的字段与
content/grammar.json 内置 exercises 完全一致：

- choice：id, kind, prompt, options, answer(选项下标), explanation
- fill：  id, kind, prompt, accepted(已归一化的小写答案), display_answer, explanation
- correct：id, kind, prompt, accepted(已归一化的小写答案), display_answer, explanation

其中 id 为本模块新增的稳定编号（gNN-xK），不与原题重复。
"""

from __future__ import annotations

import copy

GRAMMAR_EXTRA: dict[str, list[dict]] = {
    # ------------------------------------------------------------------
    # g01 be 动词：am / is / are
    "g01": [
        {
            "id": "g01-x1",
            "kind": "choice",
            "prompt": "It ___ a cat.",
            "options": ["am", "is", "are"],
            "answer": 1,
            "explanation": "主语 it 是第三人称单数，be 动词要用 is，不用 am 或 are。正确答案：is。",
        },
        {
            "id": "g01-x2",
            "kind": "choice",
            "prompt": "___ you from China?",
            "options": ["Am", "Is", "Are"],
            "answer": 2,
            "explanation": "主语 you 搭配 are；变疑问句时把 Are 提到句首。正确答案：Are。",
        },
        {
            "id": "g01-x3",
            "kind": "fill",
            "prompt": "My father ___ a driver. 填一个 be 动词。",
            "accepted": ["is"],
            "display_answer": "is",
            "explanation": "my father 指一个人，相当于 he，是第三人称单数，be 动词用 is。正确答案：is。",
        },
        {
            "id": "g01-x4",
            "kind": "fill",
            "prompt": "I ___ a new student. 填一个 be 动词。",
            "accepted": ["am"],
            "display_answer": "am",
            "explanation": "第一人称单数主语 I 后面只能用 am。正确答案：am。",
        },
        {
            "id": "g01-x5",
            "kind": "correct",
            "prompt": "改错：They is my classmates.",
            "accepted": ["they are my classmates"],
            "display_answer": "They are my classmates.",
            "explanation": "主语 they 是复数，be 动词要用 are，不能用 is。正确答案：They are my classmates.",
        },
        {
            "id": "g01-x6",
            "kind": "correct",
            "prompt": "改错：She am a nurse.",
            "accepted": ["she is a nurse"],
            "display_answer": "She is a nurse.",
            "explanation": "主语 she 是第三人称单数，be 动词要用 is，不用 am。正确答案：She is a nurse.",
        },
    ],
    # ------------------------------------------------------------------
    # g02 英文句子的骨架：主谓宾
    "g02": [
        {
            "id": "g02-x1",
            "kind": "choice",
            "prompt": "“我每天学中文。”用下列哪个句子表达？",
            "options": [
                "I study Chinese every day.",
                "I studies Chinese every day.",
                "Chinese study I every day.",
            ],
            "answer": 0,
            "explanation": "主语 I 后面用动词原形 study；英语肯定句用“主语 + 谓语 + 宾语”的陈述语序。正确答案：I study Chinese every day.",
        },
        {
            "id": "g02-x2",
            "kind": "choice",
            "prompt": "下面哪一句是“主语 + 谓语 + 宾语”的结构？",
            "options": ["She sings well.", "He plays football.", "They run fast."],
            "answer": 1,
            "explanation": "plays 是谓语动词，football 是承受“踢”这个动作的对象，作宾语；另外两句里的 well 和 fast 是副词，句子没有宾语。正确答案：He plays football.",
        },
        {
            "id": "g02-x3",
            "kind": "fill",
            "prompt": "My mother ___ (cook) dinner every evening.",
            "accepted": ["cooks"],
            "display_answer": "cooks",
            "explanation": "my mother 是第三人称单数主语，谓语动词 cook 要加 -s，变成 cooks。正确答案：cooks。",
        },
        {
            "id": "g02-x4",
            "kind": "fill",
            "prompt": "The boys ___ (play) basketball after school.",
            "accepted": ["play"],
            "display_answer": "play",
            "explanation": "the boys 是复数主语，谓语动词用原形 play，不加 -s。正确答案：play。",
        },
        {
            "id": "g02-x5",
            "kind": "correct",
            "prompt": "改错：She drink milk every morning.",
            "accepted": ["she drinks milk every morning"],
            "display_answer": "She drinks milk every morning.",
            "explanation": "主语 she 是第三人称单数，谓语动词 drink 要加 -s，变成 drinks。正确答案：She drinks milk every morning.",
        },
        {
            "id": "g02-x6",
            "kind": "correct",
            "prompt": "改错：Likes he music.",
            "accepted": ["he likes music"],
            "display_answer": "He likes music.",
            "explanation": "英语肯定句要用“主语 + 谓语 + 宾语”的陈述语序：he 是主语，放句首，likes 跟在后面。正确答案：He likes music.",
        },
    ],
    # ------------------------------------------------------------------
    # g03 一般现在时与第三人称单数
    "g03": [
        {
            "id": "g03-x1",
            "kind": "choice",
            "prompt": "My aunt ___ in a hospital.",
            "options": ["work", "works", "working"],
            "answer": 1,
            "explanation": "my aunt 是第三人称单数主语，一般现在时里动词 work 要加 -s。正确答案：works。",
        },
        {
            "id": "g03-x2",
            "kind": "choice",
            "prompt": "We ___ breakfast at seven every day.",
            "options": ["have", "has", "having"],
            "answer": 0,
            "explanation": "主语 we 不是第三人称单数，一般现在时的谓语动词用原形 have。正确答案：have。",
        },
        {
            "id": "g03-x3",
            "kind": "fill",
            "prompt": "Tom ___ (go) to school by bike.",
            "accepted": ["goes"],
            "display_answer": "goes",
            "explanation": "主语 Tom 是第三人称单数，以 -o 结尾的 go 要加 -es，变成 goes。正确答案：goes。",
        },
        {
            "id": "g03-x4",
            "kind": "fill",
            "prompt": "My sister ___ (watch) TV in the evening.",
            "accepted": ["watches"],
            "display_answer": "watches",
            "explanation": "my sister 是第三人称单数，以 -ch 结尾的 watch 要加 -es，变成 watches。正确答案：watches。",
        },
        {
            "id": "g03-x5",
            "kind": "correct",
            "prompt": "改错：He study English with me.",
            "accepted": ["he studies english with me"],
            "display_answer": "He studies English with me.",
            "explanation": "主语 he 是第三人称单数；study 以“辅音字母 + y”结尾，要变 y 为 i 再加 -es。正确答案：He studies English with me.",
        },
        {
            "id": "g03-x6",
            "kind": "correct",
            "prompt": "改错：They goes to the park on Sundays.",
            "accepted": ["they go to the park on sundays"],
            "display_answer": "They go to the park on Sundays.",
            "explanation": "主语 they 是复数，一般现在时的谓语动词用原形 go，不加 -es。正确答案：They go to the park on Sundays.",
        },
    ],
    # ------------------------------------------------------------------
    # g04 名词单复数与 a / an
    "g04": [
        {
            "id": "g04-x1",
            "kind": "choice",
            "prompt": "There are two ___ in the bag.",
            "options": ["box", "boxs", "boxes"],
            "answer": 2,
            "explanation": "two 后面要用可数名词复数；box 以 -x 结尾，复数要加 -es。正确答案：boxes。",
        },
        {
            "id": "g04-x2",
            "kind": "choice",
            "prompt": "My uncle is ___ engineer.",
            "options": ["a", "an", "two"],
            "answer": 1,
            "explanation": "engineer 以元音音素开头，表示“一名工程师”时单数可数名词前要用 an。正确答案：an。",
        },
        {
            "id": "g04-x3",
            "kind": "fill",
            "prompt": "I see five ___ (child) in the park.",
            "accepted": ["children"],
            "display_answer": "children",
            "explanation": "five 后面要用名词复数；child 的复数是不规则变化 children，不是 childs。正确答案：children。",
        },
        {
            "id": "g04-x4",
            "kind": "fill",
            "prompt": "There is ___ orange on the table. 填 a 或 an。",
            "accepted": ["an"],
            "display_answer": "an",
            "explanation": "orange 以元音音素开头，单数可数名词前要用 an。正确答案：an。",
        },
        {
            "id": "g04-x5",
            "kind": "correct",
            "prompt": "改错：She has two bus.",
            "accepted": ["she has two buses"],
            "display_answer": "She has two buses.",
            "explanation": "two 后面要用名词复数；bus 以 -s 结尾，复数要加 -es，变成 buses。正确答案：She has two buses.",
        },
        {
            "id": "g04-x6",
            "kind": "correct",
            "prompt": "改错：This is a egg.",
            "accepted": ["this is an egg"],
            "display_answer": "This is an egg.",
            "explanation": "egg 以元音音素开头，前面的不定冠词要用 an，不用 a。正确答案：This is an egg.",
        },
    ],
    # ------------------------------------------------------------------
    # g05 一般现在时的否定与疑问
    "g05": [
        {
            "id": "g05-x1",
            "kind": "choice",
            "prompt": "___ they play football after school?",
            "options": ["Do", "Does", "Are"],
            "answer": 0,
            "explanation": "句中有实义动词 play，疑问句要借助动词 do；主语 they 不是第三人称单数，用 Do。正确答案：Do。",
        },
        {
            "id": "g05-x2",
            "kind": "choice",
            "prompt": "Tom ___ like milk.",
            "options": ["don't", "doesn't", "isn't"],
            "answer": 1,
            "explanation": "实义动词 like 的否定要借助动词 do；主语 Tom 是第三人称单数，所以用 doesn't。正确答案：doesn't。",
        },
        {
            "id": "g05-x3",
            "kind": "fill",
            "prompt": "___ your sister go to school by bus? 填 Do 或 Does。",
            "accepted": ["does"],
            "display_answer": "Does",
            "explanation": "主语 your sister 是第三人称单数，含实义动词 go 的一般疑问句要用 Does 开头。正确答案：Does。",
        },
        {
            "id": "g05-x4",
            "kind": "fill",
            "prompt": "My parents ___ (not watch) TV in the morning.",
            "accepted": ["dont watch", "do not watch"],
            "display_answer": "don't watch",
            "explanation": "主语 my parents 是复数，否定句用 don't + 动词原形 watch。正确答案：don't watch。",
        },
        {
            "id": "g05-x5",
            "kind": "correct",
            "prompt": "改错：Does she likes English?",
            "accepted": ["does she like english"],
            "display_answer": "Does she like English?",
            "explanation": "助动词 Does 已经表示第三人称单数，后面的实义动词要回到原形 like，不能加 -s。正确答案：Does she like English?",
        },
        {
            "id": "g05-x6",
            "kind": "correct",
            "prompt": "改错：They doesn't live here.",
            "accepted": ["they dont live here", "they do not live here"],
            "display_answer": "They don't live here.",
            "explanation": "主语 they 是复数，否定助动词要用 don't，不用 doesn't。正确答案：They don't live here.",
        },
    ],
    # ------------------------------------------------------------------
    # g06 现在进行时：正在做
    "g06": [
        {
            "id": "g06-x1",
            "kind": "choice",
            "prompt": "Listen! The birds ___ in the tree.",
            "options": ["sing", "are singing", "sang"],
            "answer": 1,
            "explanation": "Listen! 提示动作正在发生，要用现在进行时；主语 the birds 是复数，用 are singing。正确答案：are singing。",
        },
        {
            "id": "g06-x2",
            "kind": "choice",
            "prompt": "My mother ___ dinner now.",
            "options": ["cooks", "is cooking", "cook"],
            "answer": 1,
            "explanation": "now 提示动作正在进行，要用现在进行时；主语 my mother 是单数，用 is cooking。正确答案：is cooking。",
        },
        {
            "id": "g06-x3",
            "kind": "fill",
            "prompt": "They are ___ (play) basketball now.",
            "accepted": ["playing"],
            "display_answer": "playing",
            "explanation": "现在进行时的结构是 be 动词 + 动词的 -ing 形式，play 直接加 -ing。正确答案：playing。",
        },
        {
            "id": "g06-x4",
            "kind": "fill",
            "prompt": "Look! The boy is ___ (run) to the shop.",
            "accepted": ["running"],
            "display_answer": "running",
            "explanation": "run 是重读闭音节结尾的动词，加 -ing 前要双写末尾的 n，变成 running。正确答案：running。",
        },
        {
            "id": "g06-x5",
            "kind": "correct",
            "prompt": "改错：We are swiming in the pool.",
            "accepted": ["we are swimming in the pool"],
            "display_answer": "We are swimming in the pool.",
            "explanation": "swim 加 -ing 前要双写末尾的 m，变成 swimming，不是 swiming。正确答案：We are swimming in the pool.",
        },
        {
            "id": "g06-x6",
            "kind": "correct",
            "prompt": "改错：He is watch TV now.",
            "accepted": ["he is watching tv now"],
            "display_answer": "He is watching TV now.",
            "explanation": "现在进行时要用 be 动词 + 动词的 -ing 形式，watch 要变成 watching，不能直接用原形。正确答案：He is watching TV now.",
        },
    ],
    # ------------------------------------------------------------------
    # g07 一般过去时：说说已经发生的事
    "g07": [
        {
            "id": "g07-x1",
            "kind": "choice",
            "prompt": "We ___ to the park last Sunday.",
            "options": ["go", "went", "goes"],
            "answer": 1,
            "explanation": "last Sunday 指过去的时间，要用一般过去时；go 的过去式是 went。正确答案：went。",
        },
        {
            "id": "g07-x2",
            "kind": "choice",
            "prompt": "He ___ his homework at home yesterday.",
            "options": ["do", "does", "did"],
            "answer": 2,
            "explanation": "yesterday 提示动作发生在过去，要用一般过去时；do 的过去式是不规则变化 did。正确答案：did。",
        },
        {
            "id": "g07-x3",
            "kind": "fill",
            "prompt": "I ___ (visit) my grandparents last weekend.",
            "accepted": ["visited"],
            "display_answer": "visited",
            "explanation": "last weekend 指过去的时间；visit 是规则动词，过去式直接加 -ed。正确答案：visited。",
        },
        {
            "id": "g07-x4",
            "kind": "fill",
            "prompt": "Tom ___ (have) a good time at the party last night.",
            "accepted": ["had"],
            "display_answer": "had",
            "explanation": "last night 指过去的时间；have 的过去式是不规则变化 had。正确答案：had。",
        },
        {
            "id": "g07-x5",
            "kind": "correct",
            "prompt": "改错：She didn't watched TV last night.",
            "accepted": [
                "she didnt watch tv last night",
                "she did not watch tv last night",
            ],
            "display_answer": "She didn't watch TV last night.",
            "explanation": "didn't 已经表示过去，后面的实义动词要回到原形 watch，不能再用过去式。正确答案：She didn't watch TV last night.",
        },
        {
            "id": "g07-x6",
            "kind": "correct",
            "prompt": "改错：I see him in the library yesterday.",
            "accepted": ["i saw him in the library yesterday"],
            "display_answer": "I saw him in the library yesterday.",
            "explanation": "yesterday 指过去，谓语动词要用过去式；see 的过去式是 saw。正确答案：I saw him in the library yesterday.",
        },
    ],
    # ------------------------------------------------------------------
    # g08 时间介词：at / on / in
    "g08": [
        {
            "id": "g08-x1",
            "kind": "choice",
            "prompt": "My birthday is ___ March.",
            "options": ["at", "on", "in"],
            "answer": 2,
            "explanation": "March 是月份，月份前用 in。正确答案：in。",
        },
        {
            "id": "g08-x2",
            "kind": "choice",
            "prompt": "The film starts ___ seven o'clock.",
            "options": ["at", "on", "in"],
            "answer": 0,
            "explanation": "seven o'clock 是具体钟点，钟点前用 at。正确答案：at。",
        },
        {
            "id": "g08-x3",
            "kind": "fill",
            "prompt": "We go to school ___ the morning. 填 at、on 或 in。",
            "accepted": ["in"],
            "display_answer": "in",
            "explanation": "in the morning 是固定表达，表示“在早上”，用 in。正确答案：in。",
        },
        {
            "id": "g08-x4",
            "kind": "fill",
            "prompt": "My mother was born ___ 1985. 填 at、on 或 in。",
            "accepted": ["in"],
            "display_answer": "in",
            "explanation": "1985 是年份，年份前用 in。正确答案：in。",
        },
        {
            "id": "g08-x5",
            "kind": "correct",
            "prompt": "改错：We have a music class in Tuesday.",
            "accepted": ["we have a music class on tuesday"],
            "display_answer": "We have a music class on Tuesday.",
            "explanation": "Tuesday 是具体星期几，星期几前用 on，不用 in。正确答案：We have a music class on Tuesday.",
        },
        {
            "id": "g08-x6",
            "kind": "correct",
            "prompt": "改错：She goes to bed on nine o'clock.",
            "accepted": ["she goes to bed at nine oclock"],
            "display_answer": "She goes to bed at nine o'clock.",
            "explanation": "nine o'clock 是具体钟点，钟点前用 at，不用 on。正确答案：She goes to bed at nine o'clock.",
        },
    ],
    # ------------------------------------------------------------------
    # g09 情态动词：can / must / should
    "g09": [
        {
            "id": "g09-x1",
            "kind": "choice",
            "prompt": "We must ___ our homework on time.",
            "options": ["finish", "finishes", "finishing"],
            "answer": 0,
            "explanation": "must 是情态动词，后面接动词原形 finish，不随主语加 -s。正确答案：finish。",
        },
        {
            "id": "g09-x2",
            "kind": "choice",
            "prompt": "You look tired. You should ___ a rest.",
            "options": ["take", "takes", "taking"],
            "answer": 0,
            "explanation": "should 是情态动词，后面接动词原形 take。正确答案：take。",
        },
        {
            "id": "g09-x3",
            "kind": "fill",
            "prompt": "My brother can ___ (ride) a bike.",
            "accepted": ["ride"],
            "display_answer": "ride",
            "explanation": "can 表示“会、能”，后面接动词原形，ride 保持原形。正确答案：ride。",
        },
        {
            "id": "g09-x4",
            "kind": "fill",
            "prompt": "You mustn't ___ (smoke) here. 表示“禁止”。",
            "accepted": ["smoke"],
            "display_answer": "smoke",
            "explanation": "mustn't 是情态动词 must 的否定形式，表示“禁止”，后面接动词原形 smoke。正确答案：smoke。",
        },
        {
            "id": "g09-x5",
            "kind": "correct",
            "prompt": "改错：He cans play the piano.",
            "accepted": ["he can play the piano"],
            "display_answer": "He can play the piano.",
            "explanation": "can 是情态动词，没有人称变化，不随主语 he 加 -s。正确答案：He can play the piano.",
        },
        {
            "id": "g09-x6",
            "kind": "correct",
            "prompt": "改错：You must to do your homework first.",
            "accepted": ["you must do your homework first"],
            "display_answer": "You must do your homework first.",
            "explanation": "must 后直接接动词原形，不加 to。正确答案：You must do your homework first.",
        },
    ],
    # ------------------------------------------------------------------
    # g10 用 and / but / because / so 连接句子
    "g10": [
        {
            "id": "g10-x1",
            "kind": "choice",
            "prompt": "It is raining, ___ I stay at home.",
            "options": ["so", "but", "because"],
            "answer": 0,
            "explanation": "前面“下雨”是原因，后面“待在家”是结果，用 so 连接。正确答案：so。",
        },
        {
            "id": "g10-x2",
            "kind": "choice",
            "prompt": "I like cats, ___ my sister likes dogs.",
            "options": ["and", "but", "so"],
            "answer": 1,
            "explanation": "“我喜欢猫”和“我妹妹喜欢狗”形成对比转折，用 but 连接。正确答案：but。",
        },
        {
            "id": "g10-x3",
            "kind": "fill",
            "prompt": "I can't go out ___ I have a lot of homework to do. 填 and、but、because 或 so。",
            "accepted": ["because"],
            "display_answer": "because",
            "explanation": "后半句“有很多作业要做”是前半句“不能出去”的原因，用 because 引出。正确答案：because。",
        },
        {
            "id": "g10-x4",
            "kind": "fill",
            "prompt": "Tom is only five, ___ he can write his own name. 填 and、but、because 或 so。",
            "accepted": ["but"],
            "display_answer": "but",
            "explanation": "“只有五岁”和“会写自己的名字”形成转折，用 but 连接。正确答案：but。",
        },
        {
            "id": "g10-x5",
            "kind": "correct",
            "prompt": "改错：Because he was ill, so he didn't go to school.",
            "accepted": [
                "because he was ill he didnt go to school",
                "because he was ill he did not go to school",
                "he didnt go to school because he was ill",
                "he did not go to school because he was ill",
            ],
            "display_answer": "Because he was ill, he didn't go to school. / He didn't go to school because he was ill.",
            "explanation": "英语中 because 和 so 不能同时连接同一对分句，要保留 because、删去 so。正确答案：Because he was ill, he didn't go to school.",
        },
        {
            "id": "g10-x6",
            "kind": "correct",
            "prompt": "改错：I like apples and I don't like bananas.",
            "accepted": [
                "i like apples but i dont like bananas",
                "i like apples but i do not like bananas",
            ],
            "display_answer": "I like apples, but I don't like bananas.",
            "explanation": "“喜欢苹果”和“不喜欢香蕉”是转折关系，要用 but，不用 and。正确答案：I like apples, but I don't like bananas.",
        },
    ],
    # ------------------------------------------------------------------
    # g11 like taking：把正在做的动作放在 like 后面
    "g11": [
        {
            "id": "g11-x1",
            "kind": "choice",
            "prompt": "My sister likes ___ music after school.",
            "options": ["listen to", "listening to", "listens to"],
            "answer": 1,
            "explanation": "like 后接动作时要用动词的 -ing 形式；listen 加 -ing 变成 listening，后面的 to 保留。正确答案：listening to。",
        },
        {
            "id": "g11-x2",
            "kind": "choice",
            "prompt": "He likes ___ in the river in summer.",
            "options": ["swim", "swims", "swimming"],
            "answer": 2,
            "explanation": "like 后接动作要用 -ing 形式；swim 是重读闭音节结尾，加 -ing 前要双写末尾的 m，变成 swimming。正确答案：swimming。",
        },
        {
            "id": "g11-x3",
            "kind": "fill",
            "prompt": "I like ___ (dance) with my friends.",
            "accepted": ["dancing"],
            "display_answer": "dancing",
            "explanation": "like 后接动作要用 -ing 形式；dance 以不发音的 e 结尾，去 e 再加 -ing，变成 dancing。正确答案：dancing。",
        },
        {
            "id": "g11-x4",
            "kind": "fill",
            "prompt": "She likes ___ (draw) pictures of birds.",
            "accepted": ["drawing"],
            "display_answer": "drawing",
            "explanation": "like 后接动作要用 -ing 形式，draw 直接加 -ing，变成 drawing。正确答案：drawing。",
        },
        {
            "id": "g11-x5",
            "kind": "correct",
            "prompt": "改错：He likes cook dinner for his family.",
            "accepted": ["he likes cooking dinner for his family"],
            "display_answer": "He likes cooking dinner for his family.",
            "explanation": "like 后接动作要用 -ing 形式，cook 直接加 -ing，变成 cooking。正确答案：He likes cooking dinner for his family.",
        },
        {
            "id": "g11-x6",
            "kind": "correct",
            "prompt": "改错：They like take a walk after dinner.",
            "accepted": ["they like taking a walk after dinner"],
            "display_answer": "They like taking a walk after dinner.",
            "explanation": "like 后接动作要用 -ing 形式；take 以不发音的 e 结尾，去 e 加 -ing，变成 taking。正确答案：They like taking a walk after dinner.",
        },
    ],
}

SUPPORTED_KINDS: tuple[str, ...] = ("choice", "fill", "correct")


def extra_exercises(lesson_id: str) -> list[dict]:
    """返回某节语法课的补充练习（深拷贝，调用方修改不会影响本模块的数据）。

    未收录的 lesson_id 返回空列表。
    """
    return copy.deepcopy(GRAMMAR_EXTRA.get(str(lesson_id or "").strip(), []))
