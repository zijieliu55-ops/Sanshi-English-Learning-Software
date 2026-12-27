/* 拾级英语 · 成长训练扩展。独立于原有练习评分，所有状态保存在本机后端。 */
(() => {
  'use strict';
  const S = window.Shiji;
  if (!S) return;
  const { api, toast, esc, state } = S;
  const $ = (s, r = document) => r.querySelector(s);
  const G = window.GrowthState = { goalDraft: null, proposal: null, planPreview: null, speaking: null, wp: null, editor: '', rec: null, uploadChain: Promise.resolve(), role: null, skills: null, band: null, quiz: null, quizAnswers: {}, quizResult: null, quizAssessmentId: null, quizExpression: null, exprMode: 'writing', aiPending: null, aiBusy: false, customWriteOpen: false };
  const TYPE_ZH = { foundation: '基础', cet4: '四级', cet6: '六级', postgraduate: '考研', ielts: '雅思', toefl: '托福', workplace: '工作', travel: '旅行', custom: '自定义' };
  const STATUS = { not_started: ['尚未练', 'gray'], practicing: ['练过', 'orange'], evidenced: ['有证据', 'green'] };
  const money = (s) => { const m = Math.floor((s || 0) / 60); return m ? `${m} 分 ${Math.round((s || 0) % 60)} 秒` : `${Math.round(s || 0)} 秒`; };
  const b = (label, attrs, cls = 'secondary') => `<button class="btn small ${cls}" type="button" ${attrs}>${label}</button>`;
  function chrome(title, sub) {
    const t = $('#top-title'), st = $('#top-sub'); if (t) t.textContent = title; if (st) st.textContent = sub;
    document.querySelectorAll('.nav-btn,.mob-btn').forEach((n) => n.classList.toggle('active', n.dataset.nav === state.view));
  }
  function mount(html) { $('#view').innerHTML = `<div class="page growth-page">${html}</div>`; }
  function rerender() { const fn = window.ShijiGrowthRenderers[state.view]; if (fn) fn(state.params || {}); }
  function errorText(e) { return e.message || '操作没有完成，请再试一次。'; }
  const AI_SEND = {
    speaking: '将发送这条转写文字和对应练习句。AI 读到的是文字，不是你的录音；不评价发音、流利度或口音。',
    writing: '将发送这一稿英文和你选择的写作任务。AI 深评会单独保存，不替换本地规则反馈。',
    roleplay: '将发送这一轮对话文字。AI 只看文字复盘，不评价发音或流利度。',
    band: '将发送你保存在本机的这份表达原文、题目和表达模式。若选口语转写，AI 读到的只是你事后写下的文字。',
  };
  function aiReviewHTML(r) {
    if (!r) return '';
    const issues = r.issues || [];
    return `<div class="ai-review-box"><div class="row between"><div><div class="eyebrow">AI 补充反馈 · 只针对已提交文字</div><strong>${esc(r.overall || 'AI 的补充意见')}</strong></div><span class="badge green">由你手动提交</span></div>
      ${(r.strengths || []).length ? `<p class="ai-sub">AI 看到的亮点</p><ul>${r.strengths.map(x => `<li>${esc(x)}</li>`).join('')}</ul>` : ''}
      ${issues.length ? `<p class="ai-sub">AI 建议继续留意</p>${issues.map(i => `<div class="ai-issue"><strong>${esc([i.category, i.point].filter(Boolean).join(' · ') || '修改建议')}</strong>${i.message ? `<p>${esc(i.message)}</p>` : ''}${i.original ? `<blockquote>${esc(i.original)}</blockquote>` : ''}${i.suggestion ? `<p class="fix">可以试试：${esc(i.suggestion)}</p>` : ''}</div>`).join('')}` : ''}
      ${r.next_step ? `<div class="next-step">${esc(r.next_step)}</div>` : ''}${r.example ? `<details class="ai-example"><summary>先自己改，再展开 AI 给的参考</summary><p>${esc(r.example)}</p></details>` : ''}
      <small class="disclaimer">${esc(r.disclaimer || 'AI 可能误判，不替代教师或完整批改。')}</small>${r.reviewed_at ? `<small class="ai-stamp">本次结果已缓存 · ${esc(r.reviewed_at.replace('T', ' ').slice(0, 16))}</small>` : ''}</div>`;
  }
  function aiEntryHTML(kind, id, configured, label) {
    const pending = G.aiPending && G.aiPending.kind === kind && String(G.aiPending.id) === String(id);
    if (pending) return `<div class="ai-consent"><strong>只在你确认后才发送给 AI</strong><p>${esc(AI_SEND[kind] || '只有确认后才会发送这次选中的文字。')}</p><p class="small">当前结果已经保存在本机。不发送、取消，或 AI 暂时连不上，都不会丢学习记录。确认只会发送这一次，不会自动重发。</p><div class="row">${b('确认发送给 AI →', `data-g="ai-confirm" data-kind="${esc(kind)}" data-id="${esc(String(id))}"`, 'orange')}${b('先不发送', 'data-g="ai-cancel"', 'ghost')}</div></div>`;
    if (!configured) return `<div class="ai-entry"><button class="btn small ghost" type="button" disabled>AI 补充批改（尚未连接）</button><small>本地结果已保存。到“设置”连接模型后，可再回到这里手动选择补充批改。</small></div>`;
    return `<div class="ai-entry">${b(esc(label), `data-g="ai-open" data-kind="${esc(kind)}" data-id="${esc(String(id))}"`, 'secondary')}<small>可选，不会自动运行。点击后还要再确认一次，才会把这次选中的文字发给你配置的 AI；不点就只保留本地结果。</small></div>`;
  }
  function scrollLastReview() { const boxes = document.querySelectorAll('.ai-review-box'); boxes[boxes.length - 1]?.scrollIntoView({ behavior: 'smooth', block: 'center' }); }
  async function renderForAIKind(kind) {
    if (kind === 'writing') await renderWriting();
    else if (kind === 'band') await renderSkills();
    else await renderSpeaking();
  }

  /* ---------------- Goal + countdown ---------------- */
  let goalCache = null;
  async function refreshGoalPill() {
    try {
      const data = await api('/api/growth/goals'); goalCache = data;
      const actions = document.querySelector('.top-actions'); if (!actions) return;
      let pill = $('#growth-top-pill'); if (!pill) { pill = document.createElement('button'); pill.id = 'growth-top-pill'; pill.type = 'button'; pill.className = 'top-pill growth-pill'; pill.dataset.g = 'open-growth'; actions.insertBefore(pill, actions.firstChild); }
      if (data.active) {
        if (data.active.overdue) { pill.innerHTML = `<span class="dot red"></span>目标日已到 · 去复盘`; }
        else { pill.innerHTML = `<span class="dot"></span>距目标还剩 <strong>${data.active.days_left}</strong> 天`; }
        pill.hidden = false;
      } else pill.hidden = true;
    } catch (_e) { /* countdown is progressive enhancement; study page must still load */ }
  }
  function blankGoal() { return { goal_type: 'foundation', title: '两个月建立英语基础', description: '', target_date: new Date(Date.now() + 60 * 86400000).toISOString().slice(0, 10), exam_date: '', target_score: '', current_level: '', daily_minutes: 40 }; }

  function goalForm() {
    const d = G.goalDraft; const p = G.proposal;
    return `<div class="page-heading"><div><div class="eyebrow">不是打卡数字，而是具体要走到的样子</div><h1>先说清楚，你想用英语做什么。</h1><p class="lead">一张目标卡 + 清楚的期限。计划会拆成阶段，但不会承诺考试分数，也不会替你决定人生。</p></div></div>
    <div class="growth-grid growth-goal-grid">
      <section class="card">
        <div class="section-title"><span class="num">1</span>目标是什么</div>
        <div class="form-grid">
          <label>目标类型<select id="g-goal-type">${Object.entries(TYPE_ZH).map(([k, v]) => `<option value="${k}" ${d.goal_type === k ? 'selected' : ''}>${v}</option>`).join('')}</select></label>
          <label>目标名称<input id="g-goal-title" maxlength="60" value="${esc(d.title)}" placeholder="例如：能写工作邮件"></label>
          <label class="span-2">具体用途 / 情境<textarea id="g-goal-desc" rows="2" maxlength="500" placeholder="例如：下个月要在会上做 1 分钟英文进度汇报">${esc(d.description)}</textarea></label>
          <label>希望什么时候做到<input id="g-goal-target" type="date" value="${esc(d.target_date)}" min="${new Date().toISOString().slice(0, 10)}"></label>
          <label>考试日期（可选）<input id="g-exam-date" type="date" value="${esc(d.exam_date || '')}"></label>
          <label>目标分数 / 用途（可选）<input id="g-score" maxlength="40" value="${esc(d.target_score || '')}" placeholder="证书、成绩或具体用途"></label>
          <label>现在最能描述你的一句话<input id="g-level" maxlength="200" value="${esc(d.current_level || '')}" placeholder="例如：能认简单词，但不敢开口"></label>
          <label>每天实际能投入<select id="g-minutes">${[20, 30, 40, 50, 60, 75, 90, 115].map(n => `<option value="${n}" ${Number(d.daily_minutes) === n ? 'selected' : ''}>${n} 分钟</option>`).join('')}</select></label>
        </div>
        <div class="row" style="margin-top:18px">${b('生成阶段方案 →', 'data-g="goal-propose"', 'orange big')}<span class="small">本地会先生成方案；已连接 AI 时，可再让 AI 细化。AI 只提建议，由你确认。</span></div>
      </section>
      <aside class="card soft growth-aside">
        <div class="eyebrow">先把期待放稳</div><h3>什么目标值得设？</h3>
        <p>“能独立读懂一篇 250 词短文，并指出每个答案的依据”是可观察目标；“两个月变成英语大神”无法检验，还容易把学习变成焦虑。</p>
        <p><strong>关于考试：</strong>可以设置考试日、目标分和阶段里程碑；系统只安排词汇、句子、题型和复盘，不预测分数，不保证通过。</p>
        <p>每天有时间也可以先设小一点。真正发生过的主动作，比日历上被填满的计划更有用。</p>
      </aside>
    </div>
    ${p ? `<section class="card proposal-card"><div class="eyebrow">${p.source === 'ai' ? 'AI 提议 · 待你确认' : '本地阶段方案 · 待你确认'}</div><h2>${esc(d.title)}</h2><p class="proposal-rationale">${esc(p.rationale)}</p><div class="estimate-box"><strong>${esc(p.estimate.level)}</strong><span>至目标日约可投入 ${p.estimate.hours} 小时</span><p>${esc(p.estimate.text)}</p><small>${esc(p.estimate.disclaimer)}</small></div>
      <div class="milestone-edit">${p.milestones.map((m, i) => `<div class="ms-edit-row"><span class="ms-num">${String(i + 1).padStart(2, '0')}</span><div><strong>${esc(m.title)}</strong><p>${esc(m.description)}</p><small>建议检查日：${esc(m.due_date)}</small></div></div>`).join('')}</div>
      ${p.ai_note ? `<p class="small">${esc(p.ai_note)}</p>` : ''}
      <div class="row"><button class="btn orange big" data-g="goal-save">确认并采用这个目标 →</button>${b('重新生成', 'data-g="goal-propose"')}<span class="small">保存后首页会显示倒计时；每天练什么，仍可按节奏完成小步任务。</span></div></section>` : ''}`;
  }

  function activeGoal(a, history) {
    const done = a.milestones.filter(m => m.done).length;
    const pct = a.total_days ? Math.max(0, Math.min(100, Math.round(a.days_elapsed / a.total_days * 100))) : 0;
    const pm = a.plan_meta || {}; const planSynced = !!a.plan_synced && pm.goal_id === a.id;
    return `<div class="page-heading"><div><div class="eyebrow">阶段目标 · 不是考试包过承诺</div><h1>${esc(a.title)}</h1><p class="lead">${esc(a.description || '每天完成眼前一小节，让目标慢慢有证据。')}</p></div>${b('调整目标', 'data-g="goal-edit"')}</div>
      <section class="goal-hero"><div class="goal-count"><div class="eyebrow">${a.overdue ? '计划日已到，先复盘' : `距 ${esc(a.target_date)} 还有`}</div><div class="count-number">${a.overdue ? Math.abs(a.days_left) : a.days_left}<small>${a.overdue ? ' 天前' : ' 天'}</small></div><p>${a.overdue ? '期限只是一个复盘点，不代表失败。看看已经完成什么，再决定是否延期或把目标改小。' : `共 ${a.total_days} 天，每天约 ${a.daily_minutes} 分钟。允许休息和中断，回来继续。`}</p></div><div class="goal-progress"><div class="ring" style="--p:${pct}"><span>${pct}%</span></div><div><small>时间进度</small><strong>${a.days_elapsed} / ${a.total_days} 天</strong><small>阶段 ${done} / ${a.milestones.length} 已自评完成</small></div></div></section>
      ${a.exam_date ? `<div class="exam-strip"><strong>${esc(TYPE_ZH[a.goal_type] || '考试')}</strong><span>${a.exam_days_left >= 0 ? `距考试 ${a.exam_days_left} 天` : '考试日期已过'}</span>${a.target_score ? `<span>目标记录：${esc(a.target_score)}</span>` : ''}</div>` : ''}
      <section class="card soft" id="goal-plan-card" style="margin-bottom:18px;border-left:5px solid #2f766d"><div class="row between" style="gap:16px;align-items:flex-start"><div><div class="eyebrow">成长目标 → 学习计划</div><h3 style="margin-bottom:5px">${planSynced ? `接下来的 60 个学习日，已经按“${esc(pm.label || a.goal_type)}”目标排好。` : '这个目标正等着生成对应的学习计划。'}</h3><small>${planSynced ? `第 ${Number(pm.cycle_no || 1)} 个周期 · ${Number(pm.cycle_days || 60)} 个学习日。保存目标后自动同步，已完成的历史学习日保留。` : '完成短诊断后会自动生成；保存新目标也会自动重排未完成部分。'}</small></div>${b('打开学习计划 →', 'data-nav="plan"', 'secondary')}</div>${planSynced ? `<p style="margin:12px 0 7px">${esc(pm.promise || '')}</p><div class="grid-2">${(pm.phases || []).map((p) => `<div class="card tight"><div class="eyebrow">阶段 ${p.no} · 第 ${esc(p.days)} 学习日</div><strong>${esc(p.name)}</strong><p class="small" style="margin:4px 0 0">${esc(p.focus)}</p></div>`).join('')}</div><p class="small" style="margin:10px 0 0">${Number(pm.start_day || 1) > 1 ? `前 ${Number(pm.start_day) - 1} 个学习日保留已完成记录；其余从第 ${Number(pm.start_day)} 天起按当前目标重排。` : '本周期从第 1 个学习日开始，每天只推进一小步。'}${pm.rationale ? ` ${esc(pm.rationale)}` : ''}</p>` : '<p class="small" style="margin:10px 0 0">这里不再只把路线数字前移一档：计划会写入该目标的阶段名称、学习重点和每天的内容安排，并固定为 60 个学习日一个周期。</p>'}</section>
      <div class="growth-grid growth-goal-grid"><section class="card"><div class="section-title"><span class="num">路</span>接下来的检查点</div><div class="timeline">${a.milestones.map((m, i) => `<button class="timeline-item ${m.done ? 'done' : ''}" type="button" data-g="goal-ms" data-goal="${a.id}" data-index="${i}" aria-pressed="${m.done ? 'true' : 'false'}"><span class="tick">${m.done ? '✓' : String(i + 1).padStart(2, '0')}</span><span><strong>${esc(m.title)}</strong><small>${esc(m.description)}</small><em>建议检查：${esc(m.due_date)} · ${m.source === 'ai' ? 'AI 提议' : '本地方案'}</em></span></button>`).join('')}</div><p class="small">勾选只是你自己的阶段自评，不等于能力已经被证明；到“能力档案”看真实作答与作品。</p></section>
      <aside class="stack"><div class="card soft"><div class="eyebrow">怎么走到那里</div><h3>目标不替代每天的小节</h3><p>回到“今日学习”，先完成眼前 10–25 分钟的那一小节。目标会在你每次记录后提供方向，不会因为今天没做完就自动把明天塞满。</p><div class="row"><button class="btn orange" data-nav="today">去今日学习 →</button>${b('看口语练习', 'data-nav="speaking"')}</div></div>
      ${history.length ? `<div class="card"><h3>曾经设过的目标</h3>${history.slice(0, 4).map(h => `<div class="history-goal"><span>${esc(h.title)}</span><small>${esc(h.target_date)}</small></div>`).join('')}</div>` : ''}</aside></div>`;
  }

  async function renderGrowth() {
    chrome('成长目标', '把愿望说具体，把倒计时放在眼前'); mount('<div class="loading"><div class="leaf">标</div><p>正在整理你的目标…</p></div>');
    try {
      const data = await api('/api/growth/goals'); goalCache = data;
      if (!data.active || G.goalDraft) { if (!G.goalDraft) G.goalDraft = blankGoal(); mount(goalForm()); }
      else mount(activeGoal(data.active, data.history));
      refreshGoalPill();
    } catch (e) { S.viewError(e); }
  }
  function collectGoalDraft() {
    const d = G.goalDraft;
    d.goal_type = $('#g-goal-type')?.value || d.goal_type; d.title = $('#g-goal-title')?.value || ''; d.description = $('#g-goal-desc')?.value || ''; d.target_date = $('#g-goal-target')?.value || ''; d.exam_date = $('#g-exam-date')?.value || ''; d.target_score = $('#g-score')?.value || ''; d.current_level = $('#g-level')?.value || ''; d.daily_minutes = Number($('#g-minutes')?.value || 40);
    return d;
  }

  /* ---------------- Speaking studio ---------------- */
  function speak(text, rate = 0.82) {
    if (!('speechSynthesis' in window)) { toast('这个浏览器没有可用的英文朗读，请对照文字自己读。', true); return; }
    window.speechSynthesis.cancel(); const u = new SpeechSynthesisUtterance(text); u.lang = 'en-US'; u.rate = rate; window.speechSynthesis.speak(u);
  }
  function recStatus() {
    const r = G.rec; if (!r) return '';
    return `<div class="rec-banner ${r.recording ? 'live' : ''}"><span class="rec-dot"></span><div><strong>${r.recording ? '正在录音，按自己的节奏说' : '正在保存这条录音…'}</strong><p>${esc(r.task.title)} · 已录 <span id="rec-timer">${r.seconds.toFixed(0)}</span> 秒 <span id="rec-upload-state">${r.uploadNote || ''}</span></p></div>${r.recording ? b('停止并保存', 'data-g="rec-stop"', 'orange') : ''}</div>`;
  }
  function attemptHTML(a, tasks, configured) {
    const task = tasks.find(t => t.prompt === a.prompt_text);
    const fb = a.feedback || {};
    return `<article class="card tight attempt-card" data-attempt="${a.id}">
      <div class="row between"><div><span class="badge ${a.status === 'evaluated' ? 'green' : a.status === 'recording' ? 'orange' : ''}">${a.status === 'recording' ? '录音未完成' : a.status === 'evaluated' ? '已回看' : '已保存录音'}</span> <small>${esc((a.created_at || '').replace('T', ' ').slice(0, 16))} · ${money(a.duration_seconds)}</small></div>${a.audio_url ? `<audio controls preload="metadata" src="${a.audio_url}"></audio>` : ''}</div>
      <p class="attempt-prompt">${esc(a.prompt_text || '口语练习')}</p>
      ${a.status === 'recording' ? '<p class="small">这条录音在中断前已自动保存了一部分。它可能不完整；请回听能播放的部分，或重录一条完整的。</p>' : ''}
      ${a.audio_url ? `<div class="transcript-box"><label for="tr-${a.id}">回放后写转写 <small>离线版没有自动语音识别；写下你实际听到的词或句子，不要求一次全对。</small></label><textarea id="tr-${a.id}" rows="2" maxlength="4000" placeholder="例如：I get up at six and go to work by bus.">${esc(a.transcript || '')}</textarea><div class="row">${b('保存录音到能力证据', `data-g="evidence-speak" data-id="${a.id}"`)}${b('检查转写并给反馈', `data-g="speak-feedback" data-id="${a.id}"`, 'orange')}</div></div>` : ''}
      ${fb.strengths?.length ? `<div class="feedback-box"><div class="eyebrow">${fb.source === 'local' ? '本地转写检查' : 'AI + 本地转写反馈'}</div><ul>${fb.strengths.map(x => `<li>${esc(x)}</li>`).join('')}</ul>${(fb.issues || []).map(i => `<p><strong>${esc(i.point)}</strong><br>${esc(i.suggestion)}</p>`).join('')}<p class="next-step">下一步：${esc(fb.next_step)}</p><small>${esc(fb.disclaimer || '')}</small>${fb.ai_note ? `<small>${esc(fb.ai_note)}</small>` : ''}</div>` : ''}
      ${a.feedback?.strengths?.length ? (a.ai_review ? aiReviewHTML(a.ai_review) : aiEntryHTML('speaking', a.id, configured, '让 AI 再补充看看这份转写（可选）')) : ''}
      ${a.status === 'recording' || !a.audio_url ? b('这份记录暂时不能回放，重新录音', 'data-g="scroll-tasks"') : ''}
    </article>`;
  }
  function roleHTML(data) {
    if (!G.role?.session) return `<div class="role-grid">${data.scenarios.map(s => `<button class="role-card" type="button" data-g="role-start" data-key="${esc(s.key)}"><span class="role-emoji">${s.emoji}</span><span><strong>${esc(s.title)}</strong><small>${esc(s.scene)}</small><em>开始场景 →</em></span></button>`).join('')}</div>`;
    const se = G.role.session, sc = data.scenarios.find(x => x.key === se.scenario_key) || G.role.scenario;
    return `<div class="card role-panel"><div class="row between"><div><div class="eyebrow">${esc(sc.title)} · ${esc(sc.role)}</div><strong>${se.status === 'completed' ? '这一轮对话已完成' : '按场景回一句'}</strong></div>${b('结束并看复盘', `data-g="role-end" data-id="${se.id}"`)}</div><div class="role-turns">${se.turns.map(t => `<div class="role-bubble ${t.role}"><small>${t.role === 'assistant' ? esc(sc.role) + (t.source === 'ai' ? ' · AI 伙伴' : t.source === 'local' ? ' · 本地对话' : '') : '你'}</small><p>${esc(t.text)}</p>${t.role === 'assistant' ? `<button class="tts-link" type="button" data-g="say" data-text="${esc(t.text)}">▶ 听这句</button>` : ''}</div>`).join('')}</div>${se.status === 'active' ? `<div class="role-compose"><textarea id="role-input" rows="2" maxlength="800" placeholder="先读出来，再把你说的话（或关键词）写在这里…"></textarea>${b('发出去，看看对方怎么回应 →', 'data-g="role-turn"', 'orange')}</div>` : ''}${G.role.coach ? `<div class="coach-tip"><strong>这一轮的小提示</strong><p>${esc(G.role.coach.tip)}</p>${G.role.coach.fallback_note ? `<p class="small">${esc(G.role.coach.fallback_note)}</p>` : ''}<p>参考句（不要直接照抄，换成你自己的）：<em>${esc(G.role.coach.example)}</em> ${b('▶ 听参考', `data-g="say" data-text="${esc(G.role.coach.example.replace('{name}', 'Li Ming'))}"`)}</p></div>` : ''}${G.role.feedback ? `<div class="feedback-box"><div class="eyebrow">本地对话复盘</div><ul>${G.role.feedback.strengths.map(x => `<li>${esc(x)}</li>`).join('')}</ul>${G.role.feedback.issues.map(i => `<p><strong>${esc(i.point)}</strong><br>${esc(i.suggestion)}</p>`).join('')}<p class="next-step">下一步：${esc(G.role.feedback.next_step)}</p><small>${esc(G.role.feedback.disclaimer)}</small></div>${G.role.ai_review ? aiReviewHTML(G.role.ai_review) : aiEntryHTML('roleplay', se.id, data.ai_configured, '让 AI 再复盘这段文字对话（可选）')}` : ''}</div>`;
  }
  async function renderSpeaking() {
    chrome('口语练习', '先敢说，再回听；表达力是练出来的'); mount('<div class="loading"><div class="leaf">说</div><p>正在准备口语练习…</p></div>');
    try { G.speaking = await api('/api/growth/speaking/tasks'); const d = G.speaking; mount(`<div class="page-heading"><div><div class="eyebrow">口语闭环 · 四步</div><h1>听懂一句，开口说；录下来，再回听。</h1><p class="lead">这里的顺序是：先听清楚 → 自己说并录音 → 回放、写下听到的话 → 根据反馈重录。不需要一开口就完美。</p></div><span class="badge blue">录音只保存在本机</span></div>
      ${recStatus()}
      <div class="offline-note">离线可用：录音、回放、转写文字检查和口语证据。浏览器不提供语音识别时，需要你回放后输入听到的句子；反馈基于文字，<strong>不假装听到了你的发音</strong>。AI 连接后，可选对转写给文字建议，<strong>只有你手动确认才会发送文字，录音不会自动上传</strong>。</div>
      <section class="stack" id="speak-tasks"><h2>一、先听，再说</h2>${d.tasks.filter(t => t.kind === 'repeat').map(t => `<article class="card speak-task"><div class="row between"><div><span class="badge">${esc(t.level)}</span> <strong>${esc(t.title)}</strong></div><div class="row">${b('▶ 听示范', `data-g="say" data-text="${esc(t.prompt)}"`, 'ghost')}${b('● 开始录音', `data-g="rec-start" data-task="${esc(t.key)}"`, 'orange')}</div></div><p class="speak-line">${esc(t.prompt)}</p><p class="muted">${esc(t.zh)}</p><details><summary>发音小提示</summary><ul>${t.tips.map(x => `<li>${esc(x)}</li>`).join('')}</ul></details></article>`).join('')}
      <div class="section-title" style="margin-top:8px"><span class="num">说</span>不看稿，说说你自己</div>${d.tasks.filter(t => t.kind === 'describe').map(t => `<article class="card speak-task"><div class="row between"><div><span class="badge">${esc(t.level)}</span> <strong>${esc(t.title)}</strong></div><div class="row">${b('▶ 听示范开头', `data-g="say" data-text="${t.kind === 'describe' ? 'I get up at six. Then I eat breakfast.' : 'First, I get up at six. Then I go to work.'}"`, 'ghost')}${b('● 开始录音', `data-g="rec-start" data-task="${esc(t.key)}"`, 'orange')}</div></div><p>${esc(t.prompt)}</p><p class="muted">${esc(t.zh)}</p><details><summary>卡住时可以这样想</summary><ul>${t.tips.map(x => `<li>${esc(x)}</li>`).join('')}</ul></details></article>`).join('')}</section>
      <section class="stack" style="margin-top:26px"><div class="row between"><h2>二、我的录音与回听</h2><small>录音中也能离开吗？尽量停留在本页；保存的片段会留在本机。</small></div>${d.attempts.filter(a => a.status !== 'draft').slice(0, 8).map(a => attemptHTML(a, d.tasks, d.ai_configured)).join('') || '<div class="card empty"><p>还没有录音。挑一句最短的，点“开始录音”。</p></div>'}</section>
      <section class="stack" style="margin-top:28px"><h2>三、角色扮演：把句子用进对话</h2><p class="lead">选一个真实场景。先听对方说什么，再大声回应；也可以把回应写下来。这里是低压力演练，不是考试。</p><div id="role-area">${roleHTML(d)}</div></section>`); }
    catch (e) { S.viewError(e); }
  }
  function appendChunk(blob) {
    const r = G.rec; if (!r) return Promise.resolve();
    const fd = new FormData(); fd.append('token', r.token); fd.append('task_key', r.task.key); fd.append('stage', r.task.kind); fd.append('prompt', r.task.kind === 'repeat' ? r.task.prompt : r.task.prompt); fd.append('mime_type', r.recorder?.mimeType || 'audio/webm'); fd.append('duration', String(r.seconds)); fd.append('audio', blob, 'chunk.webm');
    r.uploadNote = '保存片段中…';
    return fetch('/api/growth/speaking/record', { method: 'POST', body: fd }).then(async (res) => { const j = await res.json(); if (!res.ok) throw new Error(j.error || '录音片段保存失败'); r.uploadNote = ''; }).catch((e) => { r.uploadNote = '有片段尚未保存，请保持页面'; toast(e.message, true); });
  }
  async function startRecording(key) {
    if (G.rec?.recording) { toast('已经有一条正在录音，先停止它。', true); return; }
    if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) { toast('当前浏览器不支持网页录音，请使用新版 Edge 或 Chrome 打开本应用。', true); return; }
    const task = G.speaking.tasks.find(t => t.key === key); if (!task) return;
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const opts = window.MediaRecorder.isTypeSupported?.('audio/webm;codecs=opus') ? { mimeType: 'audio/webm;codecs=opus' } : {};
      const recorder = new MediaRecorder(stream, opts);
      const rec = G.rec = { task, stream, recorder, recording: true, seconds: 0, token: [...crypto.getRandomValues(new Uint8Array(12))].map(x => x.toString(16).padStart(2, '0')).join(''), startedAt: Date.now(), timer: null, uploadNote: '' };
      G.uploadChain = Promise.resolve();
      recorder.ondataavailable = (ev) => { if (ev.data && ev.data.size) { const blob = ev.data; G.uploadChain = G.uploadChain.then(() => appendChunk(blob)); } };
      recorder.onstop = async () => {
        clearInterval(rec.timer); rec.stream.getTracks().forEach(t => t.stop());
        await G.uploadChain; const fd = new FormData(); fd.append('token', rec.token); fd.append('task_key', task.key); fd.append('stage', task.kind); fd.append('prompt', task.kind === 'repeat' ? task.prompt : task.prompt); fd.append('mime_type', recorder.mimeType || 'audio/webm'); fd.append('duration', String(rec.seconds)); fd.append('final', '1');
        try { const res = await fetch('/api/growth/speaking/record', { method: 'POST', body: fd }); const j = await res.json(); if (!res.ok) throw new Error(j.error || '保存失败'); G.rec = null; toast('录音已保存在本机，回听一下吧。'); await renderSpeaking(); document.querySelector('.attempt-card')?.scrollIntoView({ block: 'center', behavior: 'smooth' }); }
        catch (e) { rec.recording = false; toast(e.message, true); }
      };
      recorder.start(4000); rec.timer = setInterval(() => { rec.seconds = (Date.now() - rec.startedAt) / 1000; const el = $('#rec-timer'); if (el) el.textContent = rec.seconds.toFixed(0); if (rec.seconds > 120) stopRecording(); }, 250);
      // Re-render only to place the status banner; recording objects survive outside the DOM.
      await renderSpeaking();
    } catch (e) { toast(e.name === 'NotAllowedError' ? '没有获得麦克风权限。请在浏览器地址栏允许麦克风后重试；不录音也可以做文字练习。' : ('无法开始录音：' + errorText(e)), true); }
  }
  function stopRecording() { const r = G.rec; if (!r?.recording) return; r.recording = false; r.seconds = Math.min(125, (Date.now() - r.startedAt) / 1000); clearInterval(r.timer); try { r.recorder.stop(); } catch (_e) {} toast('正在把录音保存到本机…'); }

  /* ---------------- Writing lab ---------------- */
  async function loadWritingProject(id) {
    const d = await api(`/api/growth/writing/projects/${id}`); G.wp = d; G.editor = d.versions[d.versions.length - 1]?.content || '';
  }
  function writingHome(d, errorMsg = '') {
    return `<div class="page-heading"><div><div class="eyebrow">写作工坊 · 像真实任务一样写</div><h1>不是背范文，是把自己的意思写清楚。</h1><p class="lead">先独立起草，再看先肯定后纠错的反馈；改出第二稿，保存修改前后，再决定是否定稿。</p></div>${b('＋ 自定义写作', 'data-g="wp-custom"', 'secondary')}</div>
      <div class="principle-strip">${d.principles.map((p, i) => `<span><b>${i + 1}</b>${esc(p)}</span>`).join('')}</div>
      <div class="template-grid">${d.templates.map(t => `<article class="card template-card"><div class="eyebrow">${esc(t.genre)} · 目标 ${t.word_target} 词</div><h2>${esc(t.title)}</h2><p>${esc(t.prompt)}</p><small>读者：${esc(t.audience)} · 目的：${esc(t.purpose)}</small><button class="btn orange" type="button" data-g="wp-new" data-template="${esc(t.key)}">开始写这一篇 →</button></article>`).join('')}</div>
      ${G.customWriteOpen ? `<section class="card" style="margin-top:22px"><h3>自定义写作任务</h3><div class="form-grid"><label>题目<input id="wc-title" maxlength="80" placeholder="例如：给房东写一条报修消息"></label><label>文体<input id="wc-genre" maxlength="30" value="实用短文"></label><label>写给谁<input id="wc-audience" maxlength="60" placeholder="例如：房东"></label><label>目的<input id="wc-purpose" maxlength="120" placeholder="例如：说明问题并请求维修"></label><label>建议词数<input id="wc-target" type="number" min="20" max="400" value="80"></label><label class="span-2">具体要求<textarea id="wc-prompt" rows="2" maxlength="1000" placeholder="写清情境、需要包含的信息和不含什么"></textarea></label></div>${b('创建并开始写 →', 'data-g="wp-create-custom"', 'orange')}</section>` : ''}
      <section class="stack" style="margin-top:28px"><h2>我的写作项目</h2>${d.projects.length ? `<div class="project-list">${d.projects.map(p => `<button class="card tight project-row" type="button" data-g="wp-open" data-id="${p.id}"><span class="project-ico">稿</span><span><strong>${esc(p.title)}</strong><small>${esc(p.genre)} · 最新 ${p.latest_word_count} 词 · ${p.version_count} 个版本 · ${esc(p.status === 'final' ? '已定稿' : p.has_feedback ? '待修改' : '草稿')}</small></span><span>打开 →</span></button>`).join('')}</div>` : '<div class="card empty"><p>还没有写作项目，从上面选一个最接近你生活的开始。</p></div>'}</section>`;
  }
  function feedbackHTML(fb) {
    if (!fb) return '';
    return `<div class="write-feedback"><div class="eyebrow">${fb.source === 'local' ? '本地规则反馈' : 'AI 深评 + 本地规则'}</div><h3>先看你做到了什么</h3><ul class="strength-list">${(fb.strengths || []).map(x => `<li>${esc(x)}</li>`).join('')}</ul><h3>再看具体可以改哪里</h3>${(fb.issues || []).length ? fb.issues.map((i, n) => `<div class="write-issue"><strong>${n + 1}. ${esc(i.category || '修改点')}</strong>${i.original ? `<blockquote>${esc(i.original)}</blockquote>` : ''}<p>${esc(i.message)}</p><p class="fix">怎么改：${esc(i.suggestion)}</p></div>`).join('') : '<p>本地规则没有发现明确的形式问题。<strong>这不是全面鉴定</strong>：你仍要检查意思是否清楚、语气是否合适、有没有更准确的词。</p>'}<div class="next-step">下一步任务：${esc(fb.next_step)}</div>${fb.review_items ? `<p class="small"><strong>复习已安排：</strong>${fb.review_items} 个可明确改正的片段已写入错题本，明天到“错题与复习”重写；原作文和修改版本不受影响。</p>` : ''}${fb.revised_text || fb.ai_revised_example ? `<details><summary>先自己改完，再展开参考修改示例</summary><p class="revised-sample">${esc(fb.revised_text || fb.ai_revised_example)}</p><small>示例只供对照，不要求照抄；保留你自己的意思和句型。</small></details>` : ''}<small class="disclaimer">${esc(fb.disclaimer || '')}</small>${fb.ai_note ? `<p class="small">${esc(fb.ai_note)}</p>` : ''}</div>`;
  }
  function writingProject(v) {
    const p = v.project, vers = v.versions || [], latest = vers[vers.length - 1], hasFeedback = !!latest?.feedback;
    const wc = latest ? latest.word_count : 0, target = p.word_target;
    return `<div class="row between" style="margin-bottom:16px">${b('← 全部写作项目', 'data-g="wp-back"', 'ghost')}<span class="badge ${p.status === 'final' ? 'green' : ''}">${p.status === 'final' ? '已定稿' : p.status === 'reviewed' || p.status === 'revising' ? '修改中' : '草稿'}</span></div>
      <div class="write-head"><div><div class="eyebrow">${esc(p.genre)} · 草稿 ${vers.length || 1}</div><h1>${esc(p.title)}</h1><p class="lead">${esc(p.prompt)}</p><div class="write-meta"><span>读者：${esc(p.audience)}</span><span>目的：${esc(p.purpose)}</span><span>建议 ${target} 词</span></div></div>${v.template ? `<div class="frames"><small>可以借用的句式（不是必须）</small>${v.template.frames.map(f => `<code>${esc(f)}</code>`).join('')}</div>` : ''}</div>
      <div class="growth-grid writing-grid"><section class="stack">
        <div class="card"><div class="row between"><div class="section-title" style="margin:0"><span class="num">写</span>${hasFeedback ? '在原意上改出下一稿' : '先写你自己的草稿'}</div><small id="wc-live">${G.editor.trim() ? G.editor.trim().split(/\s+/).filter(w => /[A-Za-z]/.test(w)).length : 0} 词</small></div><textarea id="wp-editor" class="write-editor" rows="9" maxlength="12000" placeholder="从这里开始写英文。离线也可以先写、保存、看本地反馈。">${esc(G.editor)}</textarea><div class="row" style="margin-top:12px">${b('保存草稿', 'data-g="wp-save"', 'secondary')}${b(hasFeedback ? '保存为新一稿并再批改 →' : '保存并请先批改 →', 'data-g="wp-grade"', 'orange')}${vers.length >= 2 && p.status !== 'final' ? b('这一稿我满意，标为定稿', 'data-g="wp-final"', 'secondary') : ''}${latest ? b('把这份草稿存入写作证据', `data-g="evidence-write" data-id="${p.id}"`, 'ghost') : ''}</div><p class="small">每次批改只给下一步的一两处修改，不替你重写。修改后再保存，会自动成为下一版，前一版不会丢。</p></div>
        ${latest?.changes ? `<div class="card soft"><strong>与上一版相比</strong><p>新增词：${latest.changes.added_words.length ? latest.changes.added_words.map(esc).join('、') : '没有新增词'}；移除了：${latest.changes.removed_words.length ? latest.changes.removed_words.map(esc).join('、') : '没有移除词'}。</p><small>这里只做词语集合对比，不能代表写作质量自动提高。</small></div>` : ''}
        <div id="write-feedback">${feedbackHTML(latest?.feedback)}</div>
        <div id="write-ai">${latest?.ai_review ? aiReviewHTML(latest.ai_review) : latest?.feedback ? aiEntryHTML('writing', latest.id, v.ai_configured, '让 AI 再补充批改这一稿（可选）') : ''}</div>
      </section>
      <aside class="stack"><div class="card soft"><div class="eyebrow">版本记录 · 修改过程不会被覆盖</div>${vers.length ? vers.map(ver => `<details class="version-row" ${(latest && ver.id === latest.id && !hasFeedback) ? 'open' : ''}><summary><strong>第 ${ver.version_no} 稿</strong><span>${ver.word_count} 词${ver.feedback ? ' · 已看过反馈' : ''}</span></summary><p>${esc(ver.content)}</p></details>`).join('') : '<p class="small">还没有保存过草稿。写下第一稿后，这里会出现版本记录。</p>'}</div></aside></div>`;
  }
  async function renderWriting() {
    chrome('写作工坊', '先自己写，再看反馈，改出下一稿'); mount('<div class="loading"><div class="leaf">稿</div><p>正在打开写作工坊…</p></div>');
    try { if (G.wp) mount(writingProject(G.wp)); else { const d = await api('/api/growth/writing'); G.writingHomeData = d; mount(writingHome(d)); } }
    catch (e) { S.viewError(e); }
  }
  async function saveDraft() {
    const text = $('#wp-editor')?.value || ''; G.editor = text;
    if (!G.wp) return null;
    try { const d = await api(`/api/growth/writing/projects/${G.wp.project.id}/draft`, { method: 'POST', body: { content: text } }); G.wp = d; G.editor = d.versions[d.versions.length - 1]?.content || text; toast('草稿已保存到本机。'); return d; }
    catch (e) { toast(errorText(e), true); return null; }
  }

  /* ---------------- Skills + no-hint check ---------------- */
  function expressionHTML() {
    if (!G.quizAssessmentId) return '';
    const raw = G.band?.expression_tasks || {};
    const tasks = (Array.isArray(raw) ? raw : Object.entries(raw).map(([key, value]) => ({ key, mode: key, ...value }))).map(t => ({ ...t, mode: t.mode || t.key, title: t.title || (t.key === 'writing' ? '写 3–5 句' : '说 30–45 秒，再转写'), help: t.help || t.hint || '' }));
    const mode = G.exprMode || G.quizExpression?.mode || 'writing';
    const task = tasks.find(x => x.key === mode) || tasks[0];
    if (!task) return '';
    const saved = G.quizExpression && G.quizExpression.mode === mode ? G.quizExpression : null;
    return `<section class="card expr-card"><div class="eyebrow">可选加练 · 不只选 ABCD</div><h3>再用自己的话做一次表达</h3><p class="lead">选择题结果已经保存。下面这项可以现在做，也可以等准备好再回来。</p><div class="expr-tabs">${tasks.map(t => b(esc(t.label), `data-g="expr-mode" data-mode="${esc(t.key)}"`, t.key === mode ? 'orange' : 'secondary')).join('')}</div><div class="expr-task"><strong>${esc(task.title)}</strong><p>${esc(task.prompt)}</p><small>${esc(task.help || '')}</small></div><label for="expr-response" class="small">${task.mode === 'speaking' ? '凭记忆写下你刚才说的内容（只是文字转写，本应用不录音、不评发音）' : '在这里写下你的英文表达'}</label><textarea id="expr-response" rows="5" maxlength="4000" placeholder="${mode === 'writing' ? '例如：Today I read a short story. I felt happy because...' : '把刚才说出的句子写下来，大致写对即可。'}">${esc(saved?.response || '')}</textarea><div class="row">${b(saved ? '保存这份表达（更新本机原文）' : '保存这份表达到本机', 'data-g="expr-save"', 'orange')}<small>先保存在本机。不会自动发给 AI；重新保存会替换这次测评已保存的表达。</small></div>${saved ? `<div class="expr-saved"><div class="eyebrow">只保存在本机 · ${saved.mode === 'writing' ? '短文表达' : '口语转写文字'}</div><p>${esc(saved.response)}</p><small>${saved.word_count} 词 · ${esc(saved.local_note || '')}</small></div>${saved.ai_review ? aiReviewHTML(saved.ai_review) : aiEntryHTML('band', G.quizAssessmentId, G.band?.ai_configured, saved.mode === 'speaking' ? '让 AI 评估这份口语转写（可选）' : '让 AI 评估这份短文（可选）')}` : ''}</section>`;
  }
  function savedExpressionHTML(x) {
    const e = x.expression;
    if (!e?.response) return '';
    return `<details class="past-expr"><summary>查看那次保存的表达 · ${e.mode === 'speaking' ? '口语转写' : '短文'}</summary><p>${esc(e.response)}</p>${e.ai_review ? aiReviewHTML(e.ai_review) : '<small>已保存在本机；如需 AI 补充评估，可在当次测评结果页手动选择。</small>'}</details>`;
  }
  function quizHTML(data) {
    if (G.quizResult) { const r = G.quizResult; return `<section class="card quiz-result"><div class="eyebrow">本次无提示小测结果</div><h2>${r.correct} / ${r.total} 题 · ${esc(r.level)}</h2><p>${esc(r.disclaimer)}</p><div class="quiz-details">${r.details.map(q => `<div class="quiz-detail ${q.correct ? 'ok' : 'bad'}"><span>${q.correct ? '✓' : q.skipped ? '—' : '×'} ${esc(q.skill)}</span><strong>${esc(q.expected)}</strong><small>${esc(q.explanation)}</small></div>`).join('')}</div><div class="next-step">${esc(r.next_step)}</div>${b('返回能力档案', 'data-g="quiz-close"', 'orange')}</section>${expressionHTML()}`; }
    if (G.quiz) { const qs = G.quiz.questions; return `<section class="card quiz-card"><div class="eyebrow">无提示小测 · 不显示答案或解析，不查资料</div><h2>基础综合小测</h2><p class="lead">共 ${qs.length} 题。不会可以跳到下一题；猜对不等于掌握。做完后统一批改。</p>${qs.map((q, i) => `<fieldset class="quiz-q"><legend><span>${i + 1}</span>${esc(q.prompt)}</legend>${q.options.map((o, n) => `<label><input type="radio" name="bz-${q.id}" value="${n}" ${Number(G.quizAnswers[q.id]) === n ? 'checked' : ''}> ${esc(o)}</label>`).join('')}</fieldset>`).join('')}<div class="row">${b('交卷，查看结果', 'data-g="quiz-submit"', 'orange big')}${b('放弃这次小测', 'data-g="quiz-cancel"', 'ghost')}<small>结果只保存在本机，用来决定接下来复习什么。</small></div></section>`; }
    return `<section class="card band-card"><div class="row between"><div><div class="eyebrow">第 14 天后的无提示小测</div><h2>${data.available ? '时间到了，试试不看资料还能想起多少。' : `还有 ${data.days_until} 天到期`}</h2><p>${data.available ? '10 道基础综合题，无提示、不排名；测后看具体错因，而不是给自己贴标签。' : `计划于 ${data.due_date} 开放。先照常完成每天的小节，不用提前刷题。`}</p></div>${data.available ? b('开始无提示小测 →', 'data-g="quiz-start"', 'orange big') : '<span class="badge">到期再测</span>'}</div>${data.history.length ? `<div class="check-history">${data.history.map(x => `<div class="check-history-row"><div><span>${esc(x.completed_at?.slice(0, 10) || '进行中')}</span><strong>${x.result ? `${x.result.correct}/${x.result.total} · ${esc(x.result.level)}` : '未交卷'}</strong></div>${savedExpressionHTML(x)}</div>`).join('')}</div>` : ''}</section>`;
  }
  async function renderSkills() {
    chrome('能力档案', '用主动作答和作品证明，不用“看过几页”代替'); mount('<div class="loading"><div class="leaf">能</div><p>正在整理你的能力证据…</p></div>');
    try { const [sk, band] = await Promise.all([api('/api/growth/skills'), api('/api/growth/band-check')]); G.skills = sk; G.band = band; mount(`<div class="page-heading"><div><div class="eyebrow">成长能力地图 · 分得清练过和有证据</div><h1>不是“学完了”，而是现在能做什么。</h1><p class="lead">${esc(sk.note)}</p></div></div>
      <div class="skill-grid">${sk.stages.map((s, i) => { const [lab, cls] = STATUS[s.status] || STATUS.not_started; return `<article class="card skill-card ${s.status}"><div class="row between"><span class="skill-no">${String(i + 1).padStart(2, '0')}</span><span class="badge ${cls}">${lab}</span></div><h3>${esc(s.title)}</h3><p>${esc(s.description)}</p><div class="evidence-list"><small>已有记录</small>${s.evidence.length ? s.evidence.map(e => `<span>${esc(e)}</span>`).join('') : '<em>还没有可核对的记录。完成一次相关练习、录音或写作后，这里会出现证据。</em>'}</div>${s.status !== 'evidenced' ? `<details><summary>我刚刚做到了一次，记一笔</summary><textarea id="ev-${s.key}" rows="2" maxlength="500" placeholder="写具体表现，例如：不看稿说出 5 句 My Morning，并回听重录；或某次阅读答对并说出了依据。"></textarea>${b('保存为练习证据', `data-g="skill-note" data-key="${s.key}"`, 'secondary')}</details>` : ''}</article>`; }).join('')}</div>
      <div class="section-title" style="margin-top:30px"><span class="num">测</span>两周后的无提示检查</div>${quizHTML(band)}
      <p class="small" style="margin-top:16px">如果你贴上了自己的原书段落、个人录音或作文，已保存在本机学习档案；对外分享前请自己检查隐私和版权。</p>`); }
    catch (e) { S.viewError(e); }
  }

  window.ShijiGrowthRenderers = { growth: renderGrowth, speaking: renderSpeaking, 'writing-lab': renderWriting, skills: renderSkills };

  /* ---------------- Events ---------------- */
  async function clickGrowth(el, ev) {
    const a = el.dataset.g; if (!a) return;
    if (a === 'say') { speak(el.dataset.text || ''); return; }
    if (a === 'open-growth') { if (window.Shiji.go) window.Shiji.go('growth'); return; }
    if (a === 'ai-open') { G.aiPending = { kind: el.dataset.kind, id: el.dataset.id }; await renderForAIKind(el.dataset.kind); $('.ai-consent')?.scrollIntoView({ behavior: 'smooth', block: 'center' }); return; }
    if (a === 'ai-cancel') { const kind = G.aiPending?.kind; G.aiPending = null; if (kind) await renderForAIKind(kind); return; }
    if (a === 'ai-confirm') {
      if (G.aiBusy) return;
      const kind = el.dataset.kind, id = el.dataset.id; G.aiBusy = true;
      const oldLabel = el.textContent; el.disabled = true; el.textContent = 'AI 正在读，请先做别的…';
      toast('正在等你手动提交的这一次 AI 回复；本地记录一直保留。');
      try {
        if (kind === 'writing') { await api(`/api/growth/writing/projects/${G.wp.project.id}/versions/${id}/ai-feedback`, { method: 'POST', body: { confirm: true } }); G.aiPending = null; await loadWritingProject(G.wp.project.id); await renderWriting(); scrollLastReview(); }
        else if (kind === 'speaking') { await api(`/api/growth/speaking/${id}/ai-feedback`, { method: 'POST', body: { confirm: true } }); G.aiPending = null; await renderSpeaking(); scrollLastReview(); }
        else if (kind === 'roleplay') { const r = await api(`/api/growth/roleplay/${id}/ai-review`, { method: 'POST', body: { confirm: true } }); G.aiPending = null; G.role.ai_review = r.ai_review; await renderSpeaking(); scrollLastReview(); }
        else if (kind === 'band') { const r = await api(`/api/growth/band-check/${id}/expression/ai-feedback`, { method: 'POST', body: { confirm: true } }); G.aiPending = null; G.quizExpression = r.expression; await renderSkills(); scrollLastReview(); }
      } catch (e) { el.disabled = false; el.textContent = oldLabel; toast(errorText(e), true); }
      finally { G.aiBusy = false; }
      return;
    }
    if (a === 'goal-edit') { const d = goalCache?.active; G.goalDraft = d ? { goal_type: d.goal_type, title: d.title, description: d.description, target_date: d.target_date, exam_date: d.exam_date || '', target_score: d.target_score || '', current_level: d.current_level || '', daily_minutes: d.daily_minutes } : blankGoal(); G.proposal = null; await renderGrowth(); return; }
    if (a === 'goal-propose') { const d = collectGoalDraft(); try { toast('正在生成阶段方案…'); const r = await api('/api/growth/goals/propose', { method: 'POST', body: d }); G.goalDraft = d; G.proposal = r.proposal; await renderGrowth(); $('.proposal-card')?.scrollIntoView({ behavior: 'smooth', block: 'start' }); } catch (e) { toast(errorText(e), true); } return; }
    if (a === 'goal-save') { if (!G.proposal) return; try { const saved = await api('/api/growth/goals', { method: 'POST', body: { ...G.goalDraft, milestones: G.proposal.milestones, rationale: G.proposal.rationale } }); G.goalDraft = null; G.proposal = null; window.Shiji.state.planData = null; window.Shiji.state.home = await api('/api/home'); toast(saved.message || '目标已采用，学习计划已自动匹配。'); await refreshGoalPill(); await renderGrowth(); } catch (e) { toast(errorText(e), true); } return; }
    if (a === 'goal-plan-preview') { const goal = goalCache?.active; if (!goal) return; try { const r = await api(`/api/growth/goals/${goal.id}/plan-preview`, { method: 'POST', body: {} }); G.planPreview = r.preview; await renderGrowth(); $('#goal-plan-card')?.scrollIntoView({ behavior: 'smooth', block: 'center' }); } catch (e) { toast(errorText(e), true); } return; }
    if (a === 'goal-plan-cancel') { G.planPreview = null; await renderGrowth(); return; }
    if (a === 'goal-plan-apply') { const goal = goalCache?.active, p = G.planPreview; if (!goal || !p || p.goal_id !== goal.id) return; try { const r = await api(`/api/growth/goals/${goal.id}/plan-apply`, { method: 'POST', body: { confirm: true, goal_updated_at: p.goal_updated_at } }); G.planPreview = null; toast(r.message || '计划已调整。'); await renderGrowth(); } catch (e) { toast(errorText(e), true); } return; }
    if (a === 'goal-ms') { try { const r = await api(`/api/growth/goals/${el.dataset.goal}/milestones/${el.dataset.index}`, { method: 'POST', body: {} }); goalCache.active = r.goal; toast(r.goal.milestones[Number(el.dataset.index)].done ? '记下了一个阶段成果。' : '已取消这一项的完成勾选。'); await renderGrowth(); } catch (e) { toast(errorText(e), true); } return; }
    if (a === 'rec-start') { await startRecording(el.dataset.task); return; }
    if (a === 'rec-stop') { stopRecording(); return; }
    if (a === 'speak-feedback') { const id = el.dataset.id, card = el.closest('[data-attempt]'), transcript = card?.querySelector(`#tr-${id}`)?.value || ''; try { await api(`/api/growth/speaking/${id}/feedback`, { method: 'POST', body: { transcript } }); await renderSpeaking(); } catch (e) { toast(errorText(e), true); } return; }
    if (a === 'evidence-speak') { const att = G.speaking.attempts.find(x => x.id === Number(el.dataset.id)); if (!att) return; try { await api('/api/growth/skills/speaking', { method: 'POST', body: { status: 'practicing', evidence: [`口语录音 #${att.id}：${(att.prompt_text || '').slice(0, 80)}（${money(att.duration_seconds)}）`, ...(att.feedback?.strengths || []).slice(0, 1)] } }); toast('已存入能力档案的口语证据。'); } catch (e) { toast(errorText(e), true); } return; }
    if (a === 'role-start') { try { const r = await api('/api/growth/roleplay/start', { method: 'POST', body: { scenario: el.dataset.key } }); G.role = { session: r.session, scenario: r.scenario, feedback: null, coach: null, ai_review: null }; G.aiPending = null; await renderSpeaking(); setTimeout(() => $('#role-area')?.scrollIntoView({ behavior: 'smooth', block: 'start' }), 60); } catch (e) { toast(errorText(e), true); } return; }
    if (a === 'role-turn') { const text = $('#role-input')?.value || ''; if (!text.trim()) { toast('先写下或说出至少一句回应。', true); return; } try { const r = await api(`/api/growth/roleplay/${G.role.session.id}/turn`, { method: 'POST', body: { text } }); G.role.session = r.session; G.role.coach = r.coach; await renderSpeaking(); } catch (e) { toast(errorText(e), true); } return; }
    if (a === 'role-end') { try { const r = await api(`/api/growth/roleplay/${el.dataset.id}/end`, { method: 'POST', body: {} }); G.role.feedback = r.feedback; G.role.ai_review = r.ai_review || null; G.role.session.status = 'completed'; G.aiPending = null; await renderSpeaking(); } catch (e) { toast(errorText(e), true); } return; }
    if (a === 'wp-custom') { G.customWriteOpen = true; await renderWriting(); return; }
    if (a === 'wp-new') { try { const r = await api('/api/growth/writing/projects', { method: 'POST', body: { template: el.dataset.template } }); G.wp = { ...r, versions: r.versions || [] }; G.editor = ''; await renderWriting(); $('#wp-editor')?.focus(); } catch (e) { toast(errorText(e), true); } return; }
    if (a === 'wp-create-custom') { try { const r = await api('/api/growth/writing/projects', { method: 'POST', body: { custom: true, title: $('#wc-title')?.value, genre: $('#wc-genre')?.value, audience: $('#wc-audience')?.value, purpose: $('#wc-purpose')?.value, prompt: $('#wc-prompt')?.value, word_target: Number($('#wc-target')?.value || 80) } }); G.customWriteOpen = false; G.wp = { ...r, versions: r.versions || [] }; G.editor = ''; await renderWriting(); } catch (e) { toast(errorText(e), true); } return; }
    if (a === 'wp-open') { try { await loadWritingProject(Number(el.dataset.id)); await renderWriting(); } catch (e) { toast(errorText(e), true); } return; }
    if (a === 'wp-back') { G.wp = null; G.editor = ''; await renderWriting(); return; }
    if (a === 'wp-save') { const d = await saveDraft(); if (d) await renderWriting(); return; }
    if (a === 'wp-grade') { const text = $('#wp-editor')?.value || ''; if (text.trim().split(/\s+/).filter(w => /[A-Za-z]/.test(w)).length < 3) { toast('至少先写出一句英文，再请批改。', true); return; } const d = await saveDraft(); if (!d) return; const latest = d.versions[d.versions.length - 1]; if (latest.feedback && latest.content.trim() === text.trim()) { toast('这份草稿已经批改过；先修改一两处，再保存会生成新的一稿。'); await renderWriting(); return; } try { toast('正在检查你写的草稿…'); await api(`/api/growth/writing/projects/${G.wp.project.id}/feedback`, { method: 'POST', body: {} }); await loadWritingProject(G.wp.project.id); await renderWriting(); $('#write-feedback')?.scrollIntoView({ behavior: 'smooth', block: 'start' }); } catch (e) { toast(errorText(e), true); } return; }
    if (a === 'wp-final') { try { await api(`/api/growth/writing/projects/${G.wp.project.id}/final`, { method: 'POST', body: {} }); await loadWritingProject(G.wp.project.id); toast('已标为定稿，修改过程仍然保留。'); await renderWriting(); } catch (e) { toast(errorText(e), true); } return; }
    if (a === 'evidence-write') { const ver = G.wp?.versions?.slice(-1)[0]; if (!ver) { toast('先保存一份草稿。', true); return; } try { await api('/api/growth/skills/writing', { method: 'POST', body: { status: 'practicing', evidence: [`写作《${G.wp.project.title}》第 ${ver.version_no} 稿，${ver.word_count} 词，共 {G.wp.versions.length} 个版本`.replace('{G.wp.versions.length}', G.wp.versions.length)] } }); toast('已把这份草稿存入写作证据。'); } catch (e) { toast(errorText(e), true); } return; }
    if (a === 'skill-note') { const note = $(`#ev-${el.dataset.key}`)?.value || ''; if (!note.trim()) { toast('写一句具体的表现再保存。', true); return; } try { await api(`/api/growth/skills/${el.dataset.key}`, { method: 'POST', body: { status: 'practicing', evidence: [note.trim()] } }); toast('证据已记在本机。'); await renderSkills(); } catch (e) { toast(errorText(e), true); } return; }
    if (a === 'quiz-start') { try { const r = await api('/api/growth/band-check/start', { method: 'POST', body: {} }); G.quiz = r; G.quizAnswers = {}; G.quizResult = null; G.quizAssessmentId = null; G.quizExpression = null; G.exprMode = 'writing'; G.aiPending = null; await renderSkills(); } catch (e) { toast(errorText(e), true); } return; }
    if (a === 'quiz-submit') { if (!Object.keys(G.quizAnswers).length) { toast('还没选任何答案；不会可以放弃，下次再测。', true); return; } try { const r = await api(`/api/growth/band-check/${G.quiz.id}/submit`, { method: 'POST', body: { answers: G.quizAnswers } }); G.quiz = null; G.quizResult = r.result; G.quizAssessmentId = r.assessment_id; G.quizExpression = r.expression || null; G.exprMode = r.expression?.mode || 'writing'; G.aiPending = null; await renderSkills(); $('.quiz-result')?.scrollIntoView({ behavior: 'smooth', block: 'start' }); } catch (e) { toast(errorText(e), true); } return; }
    if (a === 'quiz-cancel') { G.quiz = null; G.quizAnswers = {}; await renderSkills(); return; }
    if (a === 'quiz-close') { G.quizResult = null; G.quizAssessmentId = null; G.quizExpression = null; G.exprMode = 'writing'; G.aiPending = null; await renderSkills(); return; }
    if (a === 'expr-mode') { G.exprMode = el.dataset.mode; G.aiPending = null; await renderSkills(); return; }
    if (a === 'expr-save') { const response = $('#expr-response')?.value || ''; if (response.trim().split(/\s+/).filter(w => /[A-Za-z]/.test(w)).length < 2) { toast('至少写几个英文词，再保存表达。', true); return; } try { const r = await api(`/api/growth/band-check/${G.quizAssessmentId}/expression`, { method: 'POST', body: { mode: G.exprMode, response } }); G.quizExpression = r.expression; G.exprMode = r.expression.mode; G.aiPending = null; toast('这份表达已保存在本机；是否请 AI 补充评估，由你决定。'); await renderSkills(); } catch (e) { toast(errorText(e), true); } return; }
  }
  document.addEventListener('click', (event) => { const el = event.target.closest('[data-g]'); if (el) { event.preventDefault(); Promise.resolve(clickGrowth(el, event)).catch(e => toast(errorText(e), true)); } });
  document.addEventListener('change', (event) => {
    const t = event.target;
    if (t.matches?.('input[type=radio][name^="bz-"]')) { G.quizAnswers[t.name.slice(3)] = Number(t.value); }
    if (t.id === 'go') { /* selectors are read directly when submitting */ }
  });
  document.addEventListener('input', (event) => {
    if (event.target.id === 'wp-editor') { G.editor = event.target.value; const live = $('#wc-live'); if (live) live.textContent = `${G.editor.trim() ? G.editor.trim().split(/\s+/).filter(w => /[A-Za-z]/.test(w)).length : 0} 词`; }
  });
  window.addEventListener('pagehide', () => { if (G.rec?.recording) { try { G.rec.recorder.stop(); } catch (_e) {} } if ('speechSynthesis' in window) window.speechSynthesis.cancel(); });
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', () => { refreshGoalPill(); }); else refreshGoalPill();
  window.GrowthRefreshPill = refreshGoalPill;
})();
