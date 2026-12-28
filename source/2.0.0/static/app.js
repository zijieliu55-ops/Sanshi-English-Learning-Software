(() => {
  'use strict';

  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));
  const esc = (value) => String(value ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const norm = (value) => String(value ?? '').toLowerCase().replace(/[^a-z0-9]/g, '');
  const shuffle = (list) => { const copy = [...list]; for (let i = copy.length - 1; i > 0; i--) { const j = Math.floor(Math.random() * (i + 1)); [copy[i], copy[j]] = [copy[j], copy[i]]; } return copy; };
  const fmtMinutes = (seconds) => { const m = Math.floor((seconds || 0) / 60); return m >= 60 ? `${Math.floor(m / 60)} 小时 ${m % 60} 分` : `${m} 分钟`; };

  const state = {
    view: 'today', params: {}, home: null, catalog: null, writingPrompts: null,
    currentBlock: null, heldBlock: null, diagData: null, diagResult: null, diagBusy: false,
    vocab: null, grammar: null, reading: null, cloze: null, translation: null, writing: null,
    review: null, progress: null, planData: null, library: null, settings: null, practiceTab: 'grammar',
    timer: 0, lastTick: Date.now(), paused: false, busy: false, pollTimer: null,
    chat: { open: false, messages: [], busy: false, error: '', needsSetup: false },
  };

  const NAV = [
    { id: 'today', label: '今日学习', icon: '今' }, { id: 'plan', label: '学习计划', icon: '图' },
    { id: 'growth', label: '成长目标', icon: '标' }, { id: 'speaking', label: '口语练习', icon: '说' },
    { id: 'writing-lab', label: '写作工坊', icon: '稿' }, { id: 'skills', label: '能力档案', icon: '能' },
    { id: 'practice', label: '自由练习', icon: '练' }, { id: 'review', label: '错题与复习', icon: '复' },
    { id: 'progress', label: '学习档案', icon: '档' }, { id: 'library', label: '我的资料', icon: '书' },
    { id: 'settings', label: '设置', icon: '设' },
  ];
  const MOBILE = ['today', 'practice', 'review', 'progress', 'library'];
  const TYPE = {
    review: { char: '复', label: '先复习' }, vocab: { char: '词', label: '高频词' }, grammar: { char: '句', label: '语法' },
    reading: { char: '读', label: '短阅读' }, translation: { char: '译', label: '翻译' }, writing: { char: '写', label: '写作' }, cloze: { char: '填', label: '完形' },
  };
  const KIND_LABEL = { grammar: '语法', reading: '阅读', cloze: '完形', translation: '翻译', writing: '写作', vocab: '词汇' };
  const VIEW_KIND = { vocab: 'vocabulary', grammar: 'grammar', reading: 'reading', cloze: 'cloze', translation: 'translation', writing: 'writing', review: 'review' };
  const ACTIVE_STUDY_VIEWS = new Set(Object.keys(VIEW_KIND));

  function toast(message, isError = false, holdMs = null) {
    const el = $('#toast'); if (!el) return;
    el.textContent = message; el.classList.toggle('error', isError); el.classList.add('show');
    clearTimeout(toast._timer); toast._timer = setTimeout(() => el.classList.remove('show'), holdMs || (isError ? 4800 : 2700));
  }

  async function api(url, options = {}) {
    const init = { method: options.method || 'GET', headers: { ...(options.headers || {}) } };
    if (options.body !== undefined) { init.headers['Content-Type'] = 'application/json'; init.body = JSON.stringify(options.body); }
    let response;
    try { response = await fetch(url, init); } catch (_err) { throw new Error('连接不到本地应用。请确认启动窗口还开着，然后重试；已保存的记录不会因此消失。'); }
    let data = null;
    try { data = await response.json(); } catch (_err) { /* non-JSON error page */ }
    if (!response.ok) { const error = new Error(data?.error || `请求没有成功（${response.status}）。请稍后再试。`); error.payload = data; throw error; }
    return data;
  }

  function saveActive() {
    try { sessionStorage.setItem('sanshi-active', JSON.stringify({ view: state.view, params: state.params, currentBlock: state.currentBlock, heldBlock: state.heldBlock })); } catch (_err) {}
  }
  function clearActiveBlock() { state.currentBlock = null; saveActive(); }
  function draftKey(key) { return `sanshi-draft:${key}`; }
  function readDraft(key) { try { return localStorage.getItem(draftKey(key)) || localStorage.getItem(`shiji-draft:${key}`) || ''; } catch (_err) { return ''; } }
  function writeDraft(key, value) { try { localStorage.setItem(draftKey(key), value); } catch (_err) {} }
  function clearDraft(key) { try { localStorage.removeItem(draftKey(key)); } catch (_err) {} }

  function setChrome(title, sub) {
    $('#top-title').textContent = title; $('#top-sub').textContent = sub || '';
    $$('.nav-btn').forEach((b) => b.classList.toggle('active', b.dataset.nav === state.view || (b.dataset.nav === 'practice' && ['vocab', 'grammar', 'reading', 'cloze', 'translation', 'writing'].includes(state.view))));
    $$('.mob-btn').forEach((b) => b.classList.toggle('active', b.dataset.nav === state.view || (b.dataset.nav === 'practice' && ['vocab', 'grammar', 'reading', 'cloze', 'translation', 'writing'].includes(state.view))));
    const resume = $('#resume-block');
    if (resume) {
      const held = state.heldBlock;
      resume.hidden = !held;
      if (held) {
        resume.textContent = `继续 · ${held.title}`;
        resume.title = `继续刚才的「${held.title}」，已输入和已作答的内容都在；只有点完成学习才会归档并刷新今日计划。`;
      }
    }
  }
  // Replace only the small region that changed. Answering a question must not
  // rebuild the page, move the reader's scroll position, or close other items.
  function patchHTML(selector, html) {
    const node = $(selector);
    if (!node) return false;
    node.innerHTML = html;
    return true;
  }
  function spinner(label) { return `<span class="loading-dot" aria-hidden="true"></span>${esc(label)}`; }
  function setButtonBusy(selector, busy, label) {
    const button = typeof selector === 'string' ? $(selector) : selector;
    if (!button) return;
    if (busy) {
      if (!button.dataset.idleLabel) button.dataset.idleLabel = button.textContent;
      button.disabled = true; button.setAttribute('aria-busy', 'true'); button.innerHTML = spinner(label);
    } else {
      button.disabled = false; button.removeAttribute('aria-busy');
      button.textContent = button.dataset.idleLabel || button.textContent;
    }
  }
  function loading(text = '正在翻开这一页…') { $('#view').innerHTML = `<div class="loading"><div class="leaf">🌱</div><p>${esc(text)}</p></div>`; }
  function viewError(error) { $('#view').innerHTML = `<div class="page"><div class="error-box"><strong>这一页暂时打不开。</strong><br>${esc(error.message || error)}</div><button class="btn" data-nav="today">回到今日学习</button></div>`; }

  function activeStudyContext() {
    if (!ACTIVE_STUDY_VIEWS.has(state.view)) return null;
    if (state.currentBlock) {
      const target = activeBlockTarget(state.currentBlock);
      if (!target || target.view !== state.view) return null;
    }
    const kind = VIEW_KIND[state.view]; if (!kind) return null;
    return { block_id: state.currentBlock?.id || null, kind, day_no: state.currentBlock?.day_no || state.home?.today?.day_no || null };
  }
  function activeBlockTarget(block) {
    if (!block) return null;
    const view = { review: 'review', vocab: 'vocab', grammar: 'grammar', reading: 'reading', cloze: 'cloze', translation: 'translation', writing: 'writing' }[block.type];
    if (!view) return null;
    if (view === 'review') return { view, params: {} };
    const live = [...(state.home?.today?.blocks || []), ...(state.home?.today?.optional_blocks || [])].find((b) => b.id === block.id);
    const ref = block.ref || live?.ref;
    if (!ref) return null;
    const params = { ref };
    if (view === 'vocab' || view === 'grammar') params.mode = block.mode || live?.mode || 'learn';
    return { view, params };
  }
  // Leaving a lesson only suspends it. Its in-memory answers, drafts and
  // feedback stay untouched until the learner explicitly finishes the block.
  function suspendActiveBlock() {
    if (!state.currentBlock) return;
    const target = activeBlockTarget(state.currentBlock);
    state.heldBlock = {
      ...state.currentBlock,
      ref: state.currentBlock.ref || target?.params?.ref || '',
      mode: state.currentBlock.mode || target?.params?.mode || '',
      paused: state.paused,
    };
    state.currentBlock = null; state.paused = false;
    saveActive();
  }
  function updatePauseButton() {
    const btn = $('#pause-btn'); if (!btn) return;
    btn.textContent = state.paused ? '继续学习 ▶' : '暂停 · 先歇一会儿';
    btn.setAttribute('aria-pressed', state.paused ? 'true' : 'false');
    btn.title = state.paused ? '继续累计学习时间' : '暂停计时，不再把休息算成学习';
  }
  async function go(view, params = {}) {
    const target = activeBlockTarget(state.currentBlock);
    const leavingActive = Boolean(state.currentBlock && target && target.view === state.view && view !== target.view);
    if (state.view !== view) await flushTimer();
    if (leavingActive) suspendActiveBlock();
    state.view = view; state.params = params; saveActive();
    if (!ACTIVE_STUDY_VIEWS.has(view) || (state.heldBlock && !state.currentBlock)) state.timer = 0;
    if (view !== 'library') { clearTimeout(state.pollTimer); state.pollTimer = null; }
    await render();
    $('#pause-btn')?.classList.toggle('show', ACTIVE_STUDY_VIEWS.has(view));
    updatePauseButton();
    window.scrollTo({ top: 0, behavior: 'instant' });
  }

  async function refreshHome() { state.home = await api('/api/home'); if (state.home.profile?.name) $('#top-user').textContent = state.home.profile.name; else $('#top-user').textContent = '本机学习者'; }
  async function refreshTopAI(force = false) {
    const pill = $('#top-ai'), dot = $('#top-ai-dot'), text = $('#top-ai-text'); if (!pill || !dot || !text) return;
    try {
      const data = await api('/api/settings/ai/live' + (force ? '?refresh=1' : '')); const c = data.connection || {}; state.aiLive = data;
      if (!data.configured) { text.textContent = '离线可用'; dot.className = 'dot green'; pill.title = '还没有配置 AI 模型；所有本地练习仍可使用。点击去设置。'; }
      else if (c.status === 'connected') { text.textContent = 'AI 已连接'; dot.className = 'dot green'; pill.title = `已连接 ${data.model || c.tested_model || ''}。${c.message || ''} 点击查看详情。`; }
      else if (c.status === 'failed') { text.textContent = 'AI 未连接'; dot.className = 'dot red'; pill.title = `${c.message || '连接失败'} 点击查看设置。`; }
      else { text.textContent = 'AI 检查中'; dot.className = 'dot'; pill.title = '正在自动检查连接，无需手动测试。'; }
    } catch (_error) { text.textContent = 'AI 状态待刷新'; dot.className = 'dot'; pill.title = '暂时没有读到最新状态；本地练习仍可使用。'; }
    if (state.chat.open) renderChat();
  }

  // Optional floating Q&A. It is deliberately separate from grading: local
  // records remain authoritative and nothing is sent until the learner asks.
  function renderChat() {
    const body = $('#ai-chat-body'), input = $('#ai-chat-input'), send = $('#ai-chat-send');
    if (!body) return;
    const configured = !!state.aiLive?.configured;
    let html = '';
    if (!state.chat.messages.length && !state.chat.busy) {
      html += `<div class="ai-chat-empty"><strong>${configured ? '把没懂的那一句发给我。' : '还没有连接 AI 模型。'}</strong><p>${configured ? '可以问一个语法点、一个词的区别，或让 AI 用更简单的话再讲一次。不会替你写完整作文，也不会编造你原书的页码。' : '本地诊断、计划、批改与记录都不需要密钥。要使用这里，请先到设置填写服务商地址、模型与密钥，并测试连接。'}</p>${configured ? '' : '<button class="btn small orange" type="button" data-act="ai-go-settings">去设置里连接 →</button>'}</div>`;
    }
    html += state.chat.messages.map((m) => `<div class="ai-msg ${m.role === 'user' ? 'user' : 'assistant'}"><span class="ai-msg-role">${m.role === 'user' ? '你' : 'AI 补充讲解'}</span><div>${esc(m.content).replace(/\n/g, '<br>')}</div></div>`).join('');
    if (state.chat.busy) html += '<div class="ai-msg assistant"><span class="ai-msg-role">AI 补充讲解</span><div class="ai-thinking"><span class="loading-dot"></span>正在想一想，请稍等…</div></div>';
    if (state.chat.error) html += `<div class="ai-chat-error" role="alert">${esc(state.chat.error)}${state.chat.needsSetup ? ' <button class="btn small orange" type="button" data-act="ai-go-settings">去设置</button>' : ''}</div>`;
    body.innerHTML = html;
    if (input) input.disabled = !configured || state.chat.busy;
    if (send) { send.disabled = !configured || state.chat.busy; send.textContent = state.chat.busy ? '思考中…' : '发送'; }
    body.scrollTop = body.scrollHeight;
  }
  async function setChatOpen(open) {
    const panel = $('#ai-chat'), fab = $('#ai-fab');
    if (!panel || !fab) return;
    state.chat.open = Boolean(open);
    panel.hidden = !state.chat.open;
    fab.setAttribute('aria-expanded', state.chat.open ? 'true' : 'false');
    fab.classList.toggle('active', state.chat.open);
    if (state.chat.open) {
      await refreshTopAI();
      renderChat();
      $('#ai-chat-input')?.focus();
    }
  }
  async function askAI() {
    const input = $('#ai-chat-input'); if (!input || state.chat.busy) return;
    const question = input.value.trim();
    if (!question) { toast('先写下你想问的一个小问题。'); input.focus(); return; }
    if (!state.aiLive?.configured) { state.chat.needsSetup = true; state.chat.error = '还没有配置 AI 模型。请先到设置填写服务地址和模型；本地练习仍然可用。'; renderChat(); return; }
    const history = state.chat.messages.filter((m) => !m.failed).slice(-4).map((m) => ({ role: m.role, content: m.content }));
    const pendingQuestion = { role: 'user', content: question };
    state.chat.messages.push(pendingQuestion);
    state.chat.busy = true; state.chat.error = ''; state.chat.needsSetup = false;
    input.value = ''; renderChat();
    const context = [$('#top-title')?.textContent, $('#top-sub')?.textContent].filter(Boolean).join(' · ').slice(0, 180);
    try {
      const res = await api('/api/ai/ask', { method: 'POST', body: { question, context, history } });
      state.chat.messages.push({ role: 'assistant', content: res.reply || 'AI 没有返回可显示的回答。' });
    } catch (error) {
      // Keep the learner's words on screen and back in the editor so trying
      // again never requires retyping after a timeout or setup problem.
      const pendingIndex = state.chat.messages.lastIndexOf(pendingQuestion);
      if (pendingIndex >= 0) state.chat.messages.splice(pendingIndex, 1);
      input.value = question;
      state.chat.error = error.message || '这一次没有问到答案，请稍后再试。';
      state.chat.needsSetup = Boolean(error.payload?.needs_setup);
      refreshTopAI(true);
    } finally { state.chat.busy = false; renderChat(); input.focus(); }
  }
  async function chatGoSettings() {
    state.chat.open = false; $('#ai-chat').hidden = true; $('#ai-fab')?.classList.remove('active'); $('#ai-fab')?.setAttribute('aria-expanded', 'false');
    state.settings = null;
    await go('settings');
  }

  async function render() {
    setChrome('叁拾英语', '把基础，练成自己的东西');
    const renderers = { ...(window.SanshiGrowthRenderers || {}), today: renderToday, diag: renderDiagnosis, 'diag-result': renderDiagResult, plan: renderPlan, practice: renderPractice, vocab: renderVocab, grammar: renderGrammar, reading: renderReading, cloze: renderCloze, translation: renderTranslation, writing: renderWriting, review: renderReview, progress: renderProgress, library: renderLibrary, settings: renderSettings };
    const fn = renderers[state.view] || renderToday;
    try { await fn(state.params); } catch (error) { viewError(error); }
  }

  // 今日
  async function renderToday() {
    setChrome('今日学习', '不赶课，只完成眼前这一小节');
    if (!state.home) await refreshHome();
    if (!state.home.diagnostic) return paintWelcome();
    const { today, stats, diagnostic } = state.home;
    if (!today) return paintAllDone();
    const blocks = today.blocks || [];
    const optionalBlocks = today.optional_blocks || [];
    const baseTotal = today.base_minutes ?? today.total_minutes ?? blocks.reduce((n, b) => n + b.minutes, 0);
    const extraTotal = today.extra_minutes ?? optionalBlocks.reduce((n, b) => n + b.minutes, 0);
    const total = baseTotal + extraTotal;
    const done = today.done_minutes || blocks.filter((b) => b.done).reduce((n, b) => n + b.minutes, 0);
    const extraDone = optionalBlocks.filter((b) => b.done).reduce((n, b) => n + b.minutes, 0);
    const pct = baseTotal ? Math.min(100, Math.round(done / baseTotal * 100)) : 0;
    const resumeTarget = state.heldBlock;
    const next = resumeTarget || blocks.find((b) => !b.done);
    const hour = new Date().getHours();
    const greeting = hour < 11 ? '早上好' : hour < 18 ? '下午好' : '晚上好';
    const adaptive = today.adaptive;
    const adaptiveHtml = adaptive ? `<div class="adaptive-banner ${esc(adaptive.level)}" id="adaptive-banner"><div><div class="eyebrow">今天的学习量 · ${esc(adaptive.label)}</div><strong>${esc(adaptive.reason)}</strong></div><div class="adaptive-meta" aria-label="今日自适应学习量说明"><span>核心 ${today.base_minutes ?? total} 分钟</span><span>拓展 ${today.extra_minutes || 0} 分钟</span><span>总计 ${total} 分钟</span></div></div>` : '';
    $('#view').innerHTML = `<div class="page dashboard">
      <section class="hero"><div><div class="eyebrow">第 ${today.day_no} 学习日 · ${esc(today.pace?.name || diagnostic?.track_label || '起步')}节奏</div>
        <h1>${greeting}，今天也只走一小阶。</h1><p>${esc(today.focus || '先复习，再学一点，然后自己试一试。')} 计划上限 ${today.target_minutes} 分钟；必做 ${baseTotal} 分钟${extraTotal ? `，余力选做 ${extraTotal} 分钟` : ''}。忙的时候先做第一块。</p></div>
        <div class="hero-day"><div class="ring" style="--p:${pct}"><div class="ring-inner"><div><strong>${pct}%</strong><span>必做进度</span></div></div></div><div class="hero-day-label"><small>共 60 个学习日</small><strong>${today.day_no}<span> / 60</span></strong><span>必做 ${done}/${baseTotal} 分钟${extraTotal ? ` · 选做 ${extraDone}/${extraTotal}` : ''}</span></div></div></section>
      ${adaptiveHtml}
      <div class="stat-strip"><div class="stat"><div class="stat-label">连续答对 ≥2 次</div><div class="stat-value">${stats.mastered_words}<small style="font-size:12px;font-weight:400"> 个词</small></div><div class="stat-hint">不是“看过”，是答出来的</div></div>
        <div class="stat"><div class="stat-label">到期要回看</div><div class="stat-value">${stats.due_words + stats.due_mistakes}<small style="font-size:12px;font-weight:400"> 项</small></div><div class="stat-hint">${stats.due_words} 个旧词 · ${stats.due_mistakes} 道错题</div></div>
        <div class="stat"><div class="stat-label">主动作答</div><div class="stat-value">${stats.attempts}<small style="font-size:12px;font-weight:400"> 次</small></div><div class="stat-hint">${stats.accuracy === null ? '第一题还没开始' : `累计正确率 ${Math.round(stats.accuracy * 100)}%`}</div></div>
        <div class="stat"><div class="stat-label">真正学过</div><div class="stat-value">${fmtMinutes(stats.total_seconds)}</div><div class="stat-hint">每一分钟都算数</div></div></div>
      <div class="blocks-header"><h2>今天的 ${blocks.length} 个必做小节</h2><label class="small" style="display:flex;align-items:center;gap:7px">今天最多学多久？ <select id="target-select" class="input" style="width:auto;padding:5px 8px;font-size:12px" aria-label="今天的学习时长上限">${[30, 50, 70, 90, 115].map((n) => `<option value="${n}" ${n === today.target_minutes ? 'selected' : ''}>${n} 分钟</option>`).join('')}</select></label></div>
      <div class="blocks">${blocks.map(blockCard).join('')}</div>
      ${optionalBlocks.length ? `<div class="optional-head"><div><div class="eyebrow">余力选做 · 不计入必做</div><h2>完成必做，还有余力再打开</h2><p class="small muted">只在你又快又稳之后出现。做不做都不影响今天完成；它不会新增语法点，也不占用休息时间。</p></div><span class="badge orange">+${extraTotal} 分钟</span></div><div class="blocks optional-blocks">${optionalBlocks.map(blockCard).join('')}</div>` : ''}
      <div class="dashboard-grid"><div class="continue-card"><div><div class="eyebrow">回来时，从这里继续</div><h3>${next ? esc(next.title) : '今天的小节都打勾了'}</h3><p class="muted" style="margin-bottom:0;font-size:13px">${resumeTarget ? `刚才的进度还在：已作答和已输入的内容没有丢。点下面回到原处，只有点了“已完成学习”才会打勾并刷新今日计划。` : next ? `只需先坐下 ${next.minutes} 分钟。中途被打断也没关系。离开界面会暂时挂起，回来可以继续。` : '不用再塞新内容。休息、回看错题，或者把今天留作完整的一天。'}</p></div><div class="row">${next ? `<button class="btn orange big" data-act="start-block" data-id="${esc(next.id)}">${resumeTarget ? '继续刚才的小节 →' : '开始这一小节 →'}</button>` : ''}<button class="btn secondary" data-nav="review">去回看到期错题</button></div></div>
        <div class="card"><div class="section-title"><span class="num">记</span>本次结束，带走一张进度卡</div><p class="small" style="margin-bottom:10px">应用会自动保存。下面这段也可复制，贴到你自己的笔记里，或下次开新对话时带上。</p><pre class="card-text" id="card-text" style="font-size:12px;max-height:210px;overflow:auto">${esc(state.home.card?.text || '今天还没有学习记录。完成一个活动后，这里会出现进度卡。')}</pre><div class="row" style="margin-top:11px"><button class="btn small secondary" data-act="copy-card">复制学习进度卡</button><button class="btn small ghost" data-nav="progress">看完整档案</button></div></div></div>
      <p class="plan-note">说明：这里的短练习是应用内置原创材料，难度按你的诊断和作答调整。它们是起步阶梯，不替代你的原书，也不承诺两个月达到完整考研水平。</p></div>`;
    setChrome('今日学习', `第 ${today.day_no} 学习日 · ${today.pace?.name || diagnostic?.track_label || '起步'}节奏`);
    const select = $('#target-select'); if (select) select.addEventListener('change', changeTarget);
  }
  function blockCard(b) {
    const meta = TYPE[b.type] || TYPE.review;
    const isHeld = state.heldBlock?.id === b.id;
    return `<article class="block-card ${b.done ? 'done' : ''} ${b.optional ? 'optional' : ''} ${isHeld ? 'held' : ''}"><div class="block-icon type-${esc(b.type)}">${meta.char}</div><div class="block-main"><div class="block-title">${esc(b.title)} ${b.optional ? '<span class="badge orange adaptive-tag">余力选做</span>' : (b.adaptive ? '<span class="badge orange adaptive-tag">成长加餐</span>' : '')}${isHeld ? '<span class="badge orange adaptive-tag">有进度 · 待继续</span>' : ''}</div><div class="block-meta"><span class="type-label">${meta.label}</span><span>${b.minutes} 分钟</span>${b.word_count ? `<span>${b.word_count} 个词${b.word_plan?.review_target ? ` · 回看优先 ${b.word_plan.review_target} 个` : ''}</span>` : ''}${b.done ? '<span>本次已完成</span>' : ''}</div></div><div class="block-go"><button class="btn small ${b.done && !isHeld ? 'secondary' : 'orange'}" data-act="start-block" data-id="${esc(b.id)}">${isHeld ? '继续' : (b.done ? '再练一次' : '开始')}</button></div></article>`;
  }
  function paintWelcome() {
    $('#view').innerHTML = `<div class="page"><div class="hero"><div><div class="eyebrow">给下班后还想学一点的你</div><h1>先认识你的起点，<br>再一起排接下来 60 个学习日。</h1><p>不用先背熟字母表，也不用假装懂语法。一次短诊断，把已会的和还没开始的都看清。每题都可以选“暂时不会”，计划不会因此把你拒之门外。</p></div><div class="hero-day"><div class="ring" style="--p:25"><div class="ring-inner"><div><strong>10</strong><span>分钟左右</span></div></div></div></div></div>
      <div class="grid-3" style="margin-bottom:22px"><div class="card"><div class="block-icon type-vocab">01</div><h3 style="margin-top:14px">用中文讲清楚</h3><p class="muted small">术语先解释，再举例。每课只带一个小知识点，不一次倒给你。</p></div><div class="card"><div class="block-icon type-grammar">02</div><h3 style="margin-top:14px">小到可以随时停</h3><p class="muted small">按 10 / 15 / 20 / 25 分钟拆小节。答一题就保存一题，回来能接着做。</p></div><div class="card"><div class="block-icon type-writing">03</div><h3 style="margin-top:14px">先肯定，再改一处</h3><p class="muted small">练习覆盖认词、拼写、语法、短阅读、完形、翻译和写作，难度随表现调整。</p></div></div>
      <div class="card between row"><div><h2 style="margin-bottom:4px;font-size:20px">准备好了吗？</h2><p class="muted small" style="margin:0">建议找个安静角落。答错不会展示难听话，只会告诉你下一步练什么。</p></div><button class="btn orange big" data-act="begin-diag">开始短诊断 →</button></div>
      <p class="plan-note">全程中文讲解，讲义与练习是内置原创短材料（补充讲解）。学习目标会在诊断后写明：先拼高频词、懂常见句型，再逐步走向短阅读、完形、翻译与短文写作。</p></div>`;
  }
  function paintAllDone() {
    $('#view').innerHTML = `<div class="page"><div class="card empty"><div class="big-char">成</div><h1>60 个学习日，都走过了。</h1><p class="lead" style="margin:0 auto 18px">这不是“考研单词全背完”的保证，而是你真实完成的六十次练习。你可以保留档案、回看错题，或到自由练习里继续。想再走一轮，可重新诊断生成新计划。</p><div class="row" style="justify-content:center"><button class="btn" data-nav="progress">看学习档案</button><button class="btn secondary" data-nav="practice">继续自由练习</button></div></div></div>`;
  }
  async function changeTarget(event) {
    try { const res = await api('/api/plan/today-target', { method: 'POST', body: { minutes: Number(event.target.value) } }); state.home.today = res.today; state.home.card = res.card; toast(`已把今天上限调为 ${event.target.value} 分钟，没有删掉已完成的记录。`); await renderToday(); } catch (error) { toast(error.message, true); await refreshHome(); await renderToday(); }
  }
  async function startBlock(id) {
    const today = state.home?.today; const block = [...(today?.blocks || []), ...(today?.optional_blocks || [])].find((b) => b.id === id);
    if (!block) { toast('今天没有找到这个小节，请刷新后再试。', true); return; }
    if (state.heldBlock?.id === id) { await resumeCurrentBlock(); return; }
    state.heldBlock = null;
    state.paused = false; state.lastTick = Date.now(); updatePauseButton();
    state.currentBlock = { id: block.id, day_no: today.day_no, type: block.type, title: block.title, minutes: block.minutes, ref: block.ref || '', mode: block.mode || 'learn' }; saveActive();
    if (block.type === 'review') { state.review = null; await go('review'); return; }
    const target = activeBlockTarget(state.currentBlock);
    if (!target) { clearActiveBlock(); toast('这个小节缺少可用的练习引用，请重新生成计划后再试。', true); return; }
    const fresh = { vocab: () => { state.vocab = null; }, grammar: () => { state.grammar = null; }, reading: () => { state.reading = null; }, cloze: () => { state.cloze = null; }, translation: () => { state.translation = null; }, writing: () => { state.writing = null; } };
    fresh[target.view]?.();
    await go(target.view, target.params);
  }
  async function resumeCurrentBlock() {
    const held = state.heldBlock; if (!held) { await go('today'); return; }
    const target = activeBlockTarget(held);
    if (!target) { state.heldBlock = null; saveActive(); toast('刚才的小节暂时找不到了，已回到今日学习；已保存的作答和草稿不会丢。', true); await go('today'); return; }
    state.heldBlock = null;
    state.currentBlock = { ...held, ref: target.params.ref || held.ref, mode: target.params.mode || held.mode };
    state.paused = Boolean(held.paused); state.lastTick = Date.now(); saveActive();
    await go(target.view, target.params);
  }
  function finishBar(label = '这一小节我学完了') {
    return `<div class="diag-submit"><div><strong>${state.currentBlock ? '觉得这次真的学进去一点了吗？' : '自由练习'}</strong><div class="small">${state.currentBlock ? '确认后本小节打勾，并计入 60 天进度；你的每次作答已经自动记录。' : '自由练习的作答会进入答题记录与错题本，不占今日计划。'}</div></div><button class="btn orange big" data-act="finish-block">${state.currentBlock ? label + ' ✓' : '回今日学习'}</button></div>`;
  }
  async function finishBlock() {
    if (state.busy) return; state.busy = true;
    try {
      if (!state.currentBlock) { toast('自由练习的每题都已保存。'); state.busy = false; await go('today'); return; }
      const block = state.currentBlock;
      await flushTimer(true);
      const res = await api('/api/block/complete', { method: 'POST', body: { day_no: block.day_no, block_id: block.id, done: true } });
      state.heldBlock = null;
      clearActiveBlock(); state.paused = false; state.lastTick = Date.now(); state.home.today = res.today; state.home.card = res.card;
      try { state.home.stats = (await api('/api/progress')).stats; } catch (_err) {}
      toast('这一小节完成了，给自己留一小会儿空白也很好。');
      state.busy = false; await go('today');
    } catch (error) { state.busy = false; toast(error.message, true); }
  }

  // 短诊断
  async function beginDiagnosis() {
    loading('正在准备短诊断…');
    try {
      state.diagData = await api('/api/diagnostic');
      state.diagResult = null;
      await go('diag');
    } catch (error) { viewError(error); }
  }
  let diagSerial = 0;
  async function renderDiagnosis() {
    setChrome('先认识你的起点', '短诊断 · 不排名，不贴标签');
    if (!state.diagData) state.diagData = await api('/api/diagnostic');
    const d = state.diagData; diagSerial = 0;
    const total = d.domains.reduce((n, domain) => n + domain.questions.length, 0);
    $('#view').innerHTML = `<div class="page diagnosis"><div class="page-heading"><div><div class="eyebrow">起点不是标签</div><h1>不会的，就从那里开始。</h1><p class="lead">约 ${d.minutes || 10} 分钟，共 ${total} 小题，覆盖字母、辨音、高频词、基础语法和短阅读。选“暂时不会”也是有效答案；一组全不会，可以勾“这组先跳过”。</p></div></div>
      <div class="diag-intro"><div class="diag-char">诊</div><div><h2>做完会得到什么？</h2><p>一份各领域的小结、一张按你起点安排的 60 天路线。起步节奏不会在第一天就塞整套阅读、完形和写作。之后学了什么，比今天猜对几个更重要。</p></div></div>
      ${d.existing ? '<div class="hint-box" style="margin-bottom:14px">你已经做过诊断。再提交一次会以新结果重排接下来的 60 天，之前的答题记录不删除。</div>' : ''}
      <form id="diag-form" novalidate>${d.domains.map((domain, di) => `<section class="card domain-card" data-domain="${domain.id}"><div class="domain-head"><div><h3><span class="domain-num">${String(di + 1).padStart(2, '0')}</span>${esc(domain.title)}</h3><div class="domain-intro">${esc(domain.intro || '')}</div></div><label class="skip-check"><input type="checkbox" class="skip-domain" data-domain="${domain.id}"> 这组我暂时都不会，先跳过</label></div>${domain.questions.map((q) => diagQuestion(q)).join('')}</section>`).join('')}
      <div class="diag-submit"><div><strong>不用把每道题都查会。</strong><div class="small">我们要的是此刻的真实起点；诊断答案不会计入日常正确率。</div></div><button class="btn orange big" type="button" data-act="submit-diag">看我的诊断结果 →</button></div></form></div>`;
    $$('.skip-domain').forEach((checkbox) => checkbox.addEventListener('change', () => {
      const card = checkbox.closest('[data-domain]'); $$('input,textarea', card).forEach((input) => { if (input !== checkbox) input.disabled = checkbox.checked; }); card.style.opacity = checkbox.checked ? '.58' : '1';
      if (checkbox.checked) $$('.unknown-check').forEach((u) => { if (card.contains(u)) { u.checked = false; u.disabled = true; } }); else { $$('.unknown-check', card).forEach((u) => { u.disabled = false; }); }
    }));
    $$('.unknown-check').forEach((u) => u.addEventListener('change', () => { const q = u.closest('.question'); $$('input[type=radio], input[type=text]', q).forEach((i) => { i.disabled = u.checked; }); }));
  }
  function diagQuestion(q) {
    let field = '';
    if (q.type === 'choice') field = `<div class="options">${q.options.map((opt, i) => `<label class="option"><input type="radio" name="${q.id}" value="${i}"><span class="opt-key">${String.fromCharCode(65 + i)}</span><span class="opt-text">${esc(opt)}</span></label>`).join('')}</div>`;
    else field = `<input class="input" type="text" name="${q.id}" placeholder="${esc(q.placeholder || '写下你的答案')}" autocomplete="off" spellcheck="false" style="max-width:440px">`;
    return `<div class="question" data-question="${q.id}">${q.passage ? `<div class="q-passage">${esc(q.passage)}</div>` : ''}<div class="q-prompt"><span class="q-index">${++diagSerial}</span>${esc(q.prompt)}</div>${field}<label class="skip-check" style="margin-top:7px"><input type="checkbox" class="unknown-check"> 这题我暂时不会</label></div>`;
  }
  async function submitDiagnosis() {
    if (state.diagBusy) return; const form = $('#diag-form'); if (!form) return;
    const skipped = $$('.skip-domain:checked').map((c) => c.dataset.domain);
    const answers = {}; let missing = null;
    for (const domain of state.diagData.domains) {
      if (skipped.includes(domain.id)) continue;
      for (const q of domain.questions) {
        const box = $(`[data-question="${q.id}"]`);
        const unknown = $('.unknown-check', box)?.checked;
        if (unknown) { answers[q.id] = '__unknown__'; continue; }
        if (q.type === 'choice') { const picked = $(`input[name="${q.id}"]:checked`, box); if (!picked) { missing = missing || box; continue; } answers[q.id] = picked.value; }
        else { const value = $(`input[name="${q.id}"]`, box).value.trim(); if (!value) { missing = missing || box; continue; } answers[q.id] = value; }
      }
    }
    if (missing) { missing.scrollIntoView({ behavior: 'smooth', block: 'center' }); const label = $('.q-prompt', missing); label.style.color = '#ad473d'; toast('还有一题没选。选一个答案，或勾“这题我暂时不会”。', true); return; }
    state.diagBusy = true; const button = $('[data-act="submit-diag"]'); if (button) { button.disabled = true; button.textContent = '正在整理你的起点…'; }
    try {
      const res = await api('/api/diagnostic', { method: 'POST', body: { answers, skipped } });
      state.diagResult = res.result; state.home = await api('/api/home');
      state.diagBusy = false; await go('diag-result');
    } catch (error) { state.diagBusy = false; if (button) { button.disabled = false; button.textContent = '看我的诊断结果 →'; } toast(error.message, true); }
  }
  async function renderDiagResult() {
    setChrome('你的起点与路线', '根据这次作答，而不是“零基础”标签');
    if (!state.diagResult) { await go('today'); return; }
    const r = state.diagResult;
    $('#view').innerHTML = `<div class="page"><div class="page-heading"><div><div class="eyebrow">诊断完成</div><h1>你的起点：${esc(r.track_label)}节奏。</h1><p class="lead">${esc(r.reason)}</p></div></div>
      <div class="grid-2" style="align-items:start"><div class="card"><h2>五个方面，各自看清</h2>${r.domains.map((d) => `<div class="result-domain"><div class="r-name">${esc(d.title)}</div>${d.status === 'skipped' ? '<span class="badge">暂未测 · 计划会保留基础</span><div class="spacer"></div>' : `<div class="meter"><span style="width:${Math.round(d.score * 100)}%"></span></div><div class="r-num">${d.correct} / ${d.total}</div>`}</div>`).join('')}<p class="small" style="margin:14px 0 0">答对已测 ${r.correct}/${r.total} 题。这个分数只用来决定起点和讲解密度，不是考试评级；暂未测的内容不等于已经掌握。</p></div>
        <div class="card soft"><div class="eyebrow">接下来两个月，不是两个月读完所有书</div><h2>先能认、能拼、能读懂短句，<br>再逐步走向四种题型。</h2><p>前 12 天把字母音感、高频词与句子骨架练稳；随后加入短阅读、仿写、翻译与短完形。目标会在每周的作答记录里调整。</p><ul class="small" style="padding-left:19px;margin-bottom:13px"><li>起步节奏的小节是 <strong>10、20 分钟</strong>；写作加入后是 <strong>25 分钟</strong>。</li><li>每天总上限先设 ${state.home?.profile?.daily_minutes || 115} 分钟；可以一键降到 30 / 50 / 70 / 90。</li><li>答错的题会进错题本；隔天回看，连续两次重做对才归档。</li></ul><button class="btn orange big" data-act="first-day">开始第 1 天 →</button> <button class="btn secondary" data-nav="plan">先看 60 天路线</button></div></div>
      <p class="plan-note">一句实话：两个月足以踏实建立起步基础、形成每天练的小习惯；能否达到“完整考研水平”取决于你的起点、投入和后续练习，这里不这样承诺。</p></div>`;
  }

  // 60 天路线
  async function renderPlan() {
    setChrome('学习计划', '先定成长目标，再按 60 天一周期走');
    if (!state.home) await refreshHome();
    if (!state.home.diagnostic) { $('#view').innerHTML = `<div class="page"><div class="card empty"><div class="big-char">先</div><h1>先完成短诊断，再生成学习计划。</h1><p class="lead" style="margin:0 auto 18px">只需要十来回分钟。暂时不会的题可以明说，不会因此被挡住。</p><button class="btn orange big" data-act="begin-diag">开始短诊断 →</button></div></div>`; return; }
    if (!state.planData) state.planData = await api('/api/plan');
    paintPlan();
  }
  function paintPlan() {
    const data = state.planData; const days = data.days || [];
    const profile = state.home?.profile || {};
    const meta = data.plan_meta || {}; const active = data.active_goal;
    const matched = !!(active && meta.goal_id === active.id);
    const phases = matched ? (meta.phases || []) : [];
    const goalCard = matched
      ? `<section class="card soft" style="margin-bottom:18px;border-left:5px solid #2f766d"><div class="row between" style="gap:18px;align-items:flex-start"><div><div class="eyebrow">${esc(active.title)} → 学习计划</div><h2 style="margin-bottom:7px">这个 60 天周期，专门为“${esc(meta.label || active.goal_type)}”排的。</h2><p style="margin-bottom:8px">${esc(meta.promise || '')}</p><div class="row"><span class="badge orange">第 ${Number(meta.cycle_no || 1)} 个周期 · ${Number(meta.cycle_days || 60)} 个学习日</span><span class="badge">当前节奏：${esc(trackLabel(profile.track_override === 'auto' ? '跟随诊断' : profile.track_override))}</span><span class="badge">每日上限 ${profile.daily_minutes || meta.minutes || 70} 分钟</span></div></div><button class="btn secondary" data-nav="growth">查看 / 调整成长目标</button></div>${meta.start_day > 1 ? `<p class="small" style="margin:12px 0 0">前 ${meta.start_day - 1} 个学习日保留已完成的真实记录；从第 ${meta.start_day} 天起，内容已按当前目标重排。</p>` : ''}<div class="grid-2" style="margin-top:15px">${phases.map((p) => `<div class="card tight"><div class="eyebrow">阶段 ${p.no} · 第 ${esc(p.days)} 学习日</div><strong>${esc(p.name)}</strong><p class="small" style="margin:5px 0 0">${esc(p.focus)}</p></div>`).join('')}</div><p class="small" style="margin:11px 0 0">${esc(meta.rationale || '')} 这是 60 个学习日的阶段训练，不承诺两个月学完整套资料或达到考试分数；保存新目标会自动重排未开始的部分。</p></section>`
      : `<section class="card soft" style="margin-bottom:18px"><div class="row between"><div><div class="eyebrow">让计划跟着目标走</div><h2 style="margin-bottom:5px">${active ? '这个目标还没有同步到学习计划' : '还没有成长目标，当前显示通用起步计划。'}</h2><p class="small" style="margin:0">设置后会自动生成对应的 60 天学习计划；已有完成记录保留，不要求补学过去的日子。</p></div><button class="btn orange" data-nav="growth">去设置成长目标 →</button></div></section>`;
    const weeks = []; for (let i = 0; i < days.length; i += 7) weeks.push(days.slice(i, i + 7));
    $('#view').innerHTML = `<div class="page"><div class="page-heading"><div><div class="eyebrow">目标 · 阶段 · 每天的一小步</div><h1>学习计划：60 个学习日，一周期。</h1><p class="lead">不同成长目标有不同阶段与题型侧重。每个学习日仍由可独立完成的小节组成：先复习，再学一点，再自己作答。日程按“学习日”推进，中断后接着上次停下的位置继续。</p></div><button class="btn secondary" data-act="redo-diag">重新诊断</button></div>
      ${goalCard}
      ${days.length ? `<div class="card tight" style="margin-bottom:20px"><div class="row between"><div><div class="section-title" style="margin-bottom:3px">调整节奏与每日上限</div><div class="small">${profile.track_override !== 'auto' ? `当前节奏：手动 ${esc(trackLabel(profile.track_override))}` : `当前节奏：跟随诊断（${esc(state.home.diagnostic.track_label)}）`} · 每日上限 ${profile.daily_minutes || 115} 分钟${matched ? ' · 内容仍沿用当前成长目标' : ''}</div></div><div class="row"><label class="small">每日上限 <select id="rebuild-minutes" class="input" style="width:auto;padding:6px 8px;font-size:12px">${[30, 50, 70, 90, 115].map((n) => `<option value="${n}" ${n === Number(profile.daily_minutes) ? 'selected' : ''}>${n} 分钟</option>`).join('')}</select></label><label class="small">节奏 <select id="rebuild-track" class="input" style="width:auto;padding:6px 8px;font-size:12px"><option value="auto" ${profile.track_override === 'auto' ? 'selected' : ''}>跟随诊断</option><option value="foundation" ${profile.track_override === 'foundation' ? 'selected' : ''}>起步：先少量小块</option><option value="consolidate" ${profile.track_override === 'consolidate' ? 'selected' : ''}>巩固：完整一日</option><option value="challenge" ${profile.track_override === 'challenge' ? 'selected' : ''}>提升：更有挑战</option></select></label><button class="btn small" data-act="rebuild-plan">应用并重排</button></div></div><div class="small">调整只重排今天尚未开始的部分及以后；已完成记录保留。如果今天已开始，从下一个学习日重排。换成长目标时以保存后的目标为准。</div></div>` : ''}
      ${days.length ? `<div class="collage"></div><div class="plan-list">${weeks.map((week, index) => { const open = week.some((d) => d.is_current) || (!data.current_day && index === weeks.length - 1); const doneCount = week.filter((d) => d.blocks.length && d.blocks.every((b) => b.done)).length; const stage = week[0].phase_name || (week[0].day_no <= 15 ? '基础起步' : week[0].day_no <= 30 ? '技能巩固' : week[0].day_no <= 45 ? '迁移练习' : '综合复盘'); return `<details class="week" ${open ? 'open' : ''}><summary class="week-head"><strong>第 ${week[0].day_no}–${week[week.length - 1].day_no} 学习日</strong><span>${esc(stage)}${(week[0].day_no <= 15 || week[0].day_no > 45) ? '' : ''} · 已完成 ${doneCount} 天</span></summary><div class="week-body">${week.map((day) => `<div class="plan-day"><div class="pd-num">${String(day.day_no).padStart(2, '0')}${day.is_current ? '<div><span class="badge orange">今天</span></div>' : ''}</div><div class="pd-main"><div class="pd-focus">${esc(day.focus)}</div><div class="pd-blocks">${day.blocks.map((b) => `<span>${esc((TYPE[b.type] || TYPE.review).label)} ${b.minutes}′${b.done ? ' ✓' : ''}</span>`).join('')}</div></div><div class="pd-time">${day.blocks.reduce((n, b) => n + b.minutes, 0)} 分钟</div></div>`).join('')}</div></details>`; }).join('')}</div>` : '<div class="card empty"><div class="big-char">空</div><h2>当前没有可显示的学习计划。</h2><p class="lead">先设置成长目标并完成短诊断，系统会按目标生成一个 60 天周期。</p><button class="btn" data-nav="growth">去设置成长目标</button></div>'}
      <p class="plan-note">计划是一份目标导向的建议：中断了就从上次停下的地方接上，不必补昨天的课。如果一天里连 10 分钟都没有，也可以只打开到期复习，看完一题就走。</p></div>`;
  }
  function trackLabel(value) { return { foundation: '起步', consolidate: '巩固', challenge: '提升' }[value] || value; }
  async function rebuildPlan() {
    const minutes = Number($('#rebuild-minutes')?.value || 115); const track = $('#rebuild-track')?.value || 'auto';
    if (!confirm('会按新的节奏重排今天尚未开始的部分和之后的计划；已经完成的小节、答题和错题都不会删除。继续吗？')) return;
    try { const res = await api('/api/plan/rebuild', { method: 'POST', body: { minutes, track } }); toast(res.message); state.planData = null; state.home = await api('/api/home'); await renderPlan(); } catch (error) { toast(error.message, true); }
  }

  // 自由练习
  async function ensureCatalog() { if (!state.catalog) state.catalog = await api('/api/catalog'); if (!state.writingPrompts) state.writingPrompts = (await api('/api/writing-prompts')).items; }
  async function renderPractice() {
    setChrome('自由练习', '想专门练一种，就从这里挑');
    loading('正在摆好练习册…'); await ensureCatalog();
    const tabs = [['grammar', '语法'], ['vocab', '高频词'], ['reading', '短阅读'], ['cloze', '完形填空'], ['translation', '翻译'], ['writing', '写作']];
    const c = state.catalog; let items = '';
    if (state.practiceTab === 'vocab') items = `<div class="catalog-grid">${Object.entries(c.word_sets).map(([id, set]) => `<article class="catalog-item"><div class="meta"><span class="badge orange">${esc(set.level === 1 ? '起步' : '常见词')}</span><span class="badge">每轮可慢慢练</span></div><h3>${esc(set.title)}</h3><p class="small" style="flex:1">先认意思，再拼出来；旧词会按间隔回到复习。</p><div class="row"><button class="btn small" data-act="open-vocab" data-id="${esc(id)}" data-mode="learn">认识这一组</button><button class="btn small secondary" data-act="open-vocab" data-id="${esc(id)}" data-mode="review">回看旧词</button></div></article>`).join('')}</div>`;
    else {
      const lists = { grammar: c.grammar.map((x) => ({ id: x.id, title: x.title, minutes: x.minutes, level: x.level, extra: x.done ? '已练过' : '微课 + 3–4 题', kind: 'grammar' })), reading: c.readings.map((x) => ({ id: x.id, title: x.title, minutes: x.minutes, level: x.level, extra: '读后作答 + 找依据', kind: 'reading' })), cloze: c.clozes.map((x) => ({ id: x.id, title: x.title, minutes: x.minutes, level: x.level, extra: '先通读，再逐空判断', kind: 'cloze' })), translation: c.translations.map((x) => ({ id: x.id, title: x.title, minutes: x.minutes, level: x.level, extra: ({ 'en-zh': '英译中', 'zh-en': '中译英', fill: '翻译填空', reorder: '句子重组' })[x.type], kind: 'translation' })), writing: (state.writingPrompts || []).map((x) => ({ id: x.id, title: x.title, minutes: x.minutes, level: x.level, extra: `${x.kind === 'imitate' ? '仿写' : '短文'} · ${x.min_words}–${x.max_words} 词`, kind: 'writing' })) };
      items = `<div class="catalog-grid">${(lists[state.practiceTab] || []).map((x) => `<article class="catalog-item"><div class="meta"><span class="badge ${x.kind === 'grammar' ? 'green' : x.kind === 'writing' ? 'red' : 'blue'}">${esc(TYPE[x.kind]?.label || '')}</span><span class="badge">约 ${x.minutes} 分钟</span></div><h3>${esc(x.title)}</h3><p class="small" style="flex:1">${esc(x.extra)}</p><div class="row"><button class="btn small" data-act="open-practice" data-kind="${x.kind}" data-id="${esc(x.id)}">进入练习 →</button></div></article>`).join('')}</div>`;
    }
    $('#view').innerHTML = `<div class="page"><div class="page-heading"><div><div class="eyebrow">按题型查漏补缺</div><h1>想多练哪一种，就点哪一种。</h1><p class="lead">这里每一道题都是为起步和过渡设计的原创短练（补充练习），不是账号配套题库。按自己的时间选，做完自动记录；错题会再回来。</p></div></div><div class="tabs catalog-tabs" role="tablist">${tabs.map(([id, label]) => `<button class="tab ${state.practiceTab === id ? 'active' : ''}" data-act="practice-tab" data-tab="${id}" role="tab">${label}</button>`).join('')}</div>${items}<p class="plan-note">想按部就班建立基础，优先完成“今日学习”的推荐小节；自由练习用来补弱项或满足好奇，不要求样样每天做。</p></div>`;
  }
  async function openVocab(setId, mode, fromBlock = false) { state.vocab = null; await go('vocab', { ref: setId, mode }); }
  async function openGrammar(lessonId, fromBlock = false) { state.grammar = null; await go('grammar', { ref: lessonId }); }
  async function openPractice(kind, id) {
    await ensureCatalog();
    if (['grammar', 'reading', 'cloze', 'translation', 'writing'].includes(kind)) { state[kind] = null; return go(kind, { ref: id }); }
    toast('没有找到这类练习。', true);
  }

  // 高频词
  async function renderVocab(params) {
    setChrome('高频词 · 小步记忆', '先认出来，再拼出来，最后脱离选项');
    if (!state.vocab || state.vocab.setId !== params.ref) {
      const data = await api(`/api/vocab/set/${encodeURIComponent(params.ref)}`);
      state.vocab = { setId: params.ref, set: data, mode: params.mode === 'review' ? 'recognize' : 'recognize', i: 0, feedback: null, options: [], revealed: false, finished: false, session: { answered: 0, correct: 0 }, busy: false, firstMode: params.mode || 'learn' };
      state.vocab.options = vocabOptions(state.vocab);
    }
    paintVocab();
  }
  function currentWord() { return state.vocab.set.words[state.vocab.i]; }
  function vocabOptions(v) { const correct = currentWord().word; const others = v.set.words.filter((w) => w.word !== correct).map((w) => w.word); return shuffle([correct, ...shuffle(others).slice(0, 3)]); }
  const VOCAB_TABS = [['recognize', '看义认词'], ['spell', '听意拼写'], ['meaning', '看词回想'], ['produce', '看义写词']];
  function paintVocab(patch = false) {
    const v = state.vocab; if (!v) return;
    const words = v.set.words; const w = currentWord();
    setChrome(`高频词 · ${v.set.title}`, '看义认词 → 拼写 → 回想，约 20 分钟');
    const tabs = VOCAB_TABS.map(([id, label]) => `<button class="tab ${v.mode === id ? 'active' : ''}" data-act="vocab-mode" data-mode="${id}">${label}</button>`).join('');
    let stage = '';
    if (v.finished) {
      stage = `<div class="card empty"><div class="big-char">词</div><h2>这一轮走完了。</h2><p class="lead" style="margin:0 auto 16px">这一轮主动作答 ${v.session.answered} 次，答对 ${v.session.correct} 次。错过的词不会挨骂，它们会被安排再回来。</p><div class="row" style="justify-content:center"><button class="btn" data-act="vocab-restart">再练一轮</button><button class="btn secondary" data-act="finish-block">${state.currentBlock ? '这一小节完成了 ✓' : '回今日学习'}</button></div></div>`;
    } else {
      let prompt = '';
      if (v.mode === 'recognize') prompt = `<div class="word-hero"><div class="small" style="letter-spacing:.08em">看中文意思，认出英文词</div><div class="meaning">${esc(w.meaning)}</div><div class="part">${esc(w.part || '')}</div>${v.feedback ? '' : '<p class="hint-box" style="display:inline-block;margin-top:14px">先自己认一认，再点下面的词。四个选项里只有一个对。</p>'}</div>`;
      else if (v.mode === 'meaning') prompt = `<div class="word-hero"><div class="small" style="letter-spacing:.08em">先回忆意思，再核对</div><div class="word">${esc(w.word)}</div><div class="part">${esc(w.part || '')}</div>${!v.revealed ? '<p class="hint-box" style="display:inline-block;margin-top:14px">在心里说出它的中文意思，然后再翻开核对。</p>' : `<div class="meaning">${esc(w.meaning)}</div>`}</div>`;
      else prompt = `<div class="word-hero"><div class="small" style="letter-spacing:.08em">${v.mode === 'spell' ? '听一听，看意思拼出来' : '看中文，把这个词写出来'}</div><div class="meaning">${esc(w.meaning)}</div><div class="part">${esc(w.part || '')}</div><button class="btn small secondary" data-act="speak-word" data-word="${esc(w.word)}" style="margin-top:7px" type="button">🔊 听发音</button>${v.feedback ? '' : '<p class="hint-box" style="display:inline-block;margin-top:12px">先一次写完整，不要求一遍就对。</p>'}</div>`;
      let answerArea = '';
      if (!v.feedback) {
        if (v.mode === 'recognize') answerArea = `<div class="choice-grid" id="vocab-options">${v.options.map((word) => `<button class="choice-btn" data-act="vocab-choice" data-word="${esc(word)}">${esc(word)}</button>`).join('')}</div>`;
        else if (v.mode === 'meaning') {
          if (!v.revealed) answerArea = `<div class="row" style="justify-content:center;padding:12px 0"><button class="btn orange" data-act="vocab-reveal">翻开意思，我来核对</button></div>`;
          else answerArea = `<div class="row" style="justify-content:center;gap:11px;padding:12px 0"><button class="btn" data-act="vocab-self" data-value="known">我真想起来了</button><button class="btn secondary" data-act="vocab-self" data-value="unsure">其实没记住</button></div>`;
        } else answerArea = `<div class="answer-row" style="max-width:520px;margin:0 auto"><input class="input" id="vocab-answer" type="text" placeholder="在这里拼写单词" autocomplete="off" autocapitalize="off" spellcheck="false" aria-label="拼写答案"><button class="btn orange" data-act="vocab-check" type="button">检查</button></div>`;
      } else {
        const f = v.feedback;
        answerArea = `<div class="feedback ${f.correct ? 'correct' : 'wrong'}"><div class="feedback-title">${f.correct ? '✓ 答对了，而且是你自己想出来的。' : '× 这次没对上，信息很有用。'}</div><p>正确形式：<strong style="font-family:Georgia,serif;font-size:19px">${esc(f.expected)}</strong>　${esc(f.meaning)}</p><p>${esc(f.explanation)}</p><div class="why"><div class="example-en">${esc(f.example)}</div><div class="example-zh">${esc(f.example_zh)}</div>${f.tip ? `<div class="small" style="margin-top:6px">记忆提示：${esc(f.tip)}</div>` : ''}</div><div class="try-next">${f.correct ? '相近巩固：换一个场景，下一题继续用刚才的方法。' : '相近巩固：' + esc(f.near_transfer || '先点“再试一次”，把答案独立写对；然后下一题用同一方法再练一个词。')}</div></div><div class="row" style="justify-content:center;margin-top:16px">${f.correct ? '' : '<button class="btn secondary" data-act="vocab-retry">再试一次</button>'}<button class="btn orange" data-act="vocab-next">${v.i + 1 >= words.length ? '完成这一轮' : '下一词 →'}</button></div>`;
      }
      const progress = `<div class="row between" style="margin-bottom:11px"><span class="small">${v.i + 1} / ${words.length}</span><span class="small">${v.session.answered ? `本轮主动作答 ${v.session.answered} 次，对 ${v.session.correct} 次` : '每次只作答一个词'}</span></div><div class="meter" style="margin-bottom:10px"><span style="width:${Math.round(v.i / words.length * 100)}%"></span></div><div class="small" style="margin-bottom:12px">${v.mode === 'recognize' ? '能认出来，是第一步。' : v.mode === 'meaning' ? '不要看选项；能自己想起意思，才算真的会认。' : v.mode === 'spell' ? '听和写一起练。拼错时看清是漏了、换了还是顺序错了。' : '写出来，并在心里用它说一句自己的话。'}</div>`;
      stage = `${progress}${prompt}${answerArea}`;
    }
    if (patch && $('#vocab-stage')) {
      patchHTML('#vocab-tabs', tabs); patchHTML('#vocab-stage', stage);
    } else {
      $('#view').innerHTML = `<div class="page" id="vocab-root"><div class="row" style="margin-bottom:15px"><button class="btn ghost small" data-nav="practice">← 自由练习</button>${state.currentBlock ? `<span class="badge">计划小节 · ${esc(state.currentBlock.title)}</span>` : '<span class="badge">自由练习</span>'}</div><div class="card"><div class="tabs" id="vocab-tabs" style="margin-bottom:14px">${tabs}</div><div id="vocab-stage">${stage}</div></div>${finishBar('这一组练完了')}</div>`;
    }
    if (!$('#vocab-options') && v.mode === 'spell' && !v.feedback) setTimeout(() => $('#vocab-answer')?.focus(), 40);
    if (v.mode === 'spell' && !v.feedback && !v.spoken) { v.spoken = true; speakWord(w.word); }
  }
  function speakWord(word) { try { if (!('speechSynthesis' in window)) return; window.speechSynthesis.cancel(); const u = new SpeechSynthesisUtterance(word); u.lang = 'en-US'; u.rate = .78; window.speechSynthesis.speak(u); } catch (_err) {} }
  async function submitVocab(answer, selfReport) {
    const v = state.vocab; if (!v || v.busy) return; v.busy = true;
    try { const res = await api('/api/vocab/check', { method: 'POST', body: { word_id: currentWord().id, mode: v.mode, answer, self_report: selfReport } }); v.feedback = res; v.session.answered++; if (res.correct) v.session.correct++; } catch (error) { toast(error.message, true); } finally { v.busy = false; }
    paintVocab(true);
  }

  // 语法微课
  async function renderGrammar(params) {
    setChrome('语法 · 一个小知识点', '先复习，再解释，然后轮到你作答');
    if (!state.grammar || state.grammar.lesson.id !== params.ref) {
      const data = await api(`/api/grammar/${encodeURIComponent(params.ref)}`);
      state.grammar = { lesson: data.lesson, progress: data.progress, results: {}, reviewResult: null, reviewChecked: false, reviewPick: null, busy: false };
    }
    paintGrammar();
  }
  function grammarExerciseHtml(i) {
    const g = state.grammar; const ex = g.lesson.exercises[i]; const res = g.results[i]; const locked = Boolean(res);
    let input = '';
    if (ex.kind === 'choice') input = `<div class="options">${ex.options.map((opt, j) => `<label class="option ${locked ? 'disabled' : ''}"><input type="radio" name="gex-${i}" value="${j}" ${locked ? 'disabled' : ''}><span class="opt-key">${String.fromCharCode(65 + j)}</span><span class="opt-text">${esc(opt)}</span></label>`).join('')}</div>`;
    else input = `<input class="input" id="gex-${i}" type="text" placeholder="${ex.kind === 'correct' ? '写出改好的完整句子' : '写出应该填的词或形式'}" autocomplete="off" autocapitalize="off" spellcheck="false" ${locked ? 'disabled' : ''} style="max-width:560px">`;
    return `<div class="card tight grammar-ex" id="grammar-ex-${i}" style="margin-top:11px"><div class="row between"><div class="small" style="font-weight:700;color:var(--green)">练习 ${i + 1} · ${ex.kind === 'choice' ? '选择' : ex.kind === 'correct' ? '句子改错' : '填空'}</div>${res ? `<span class="badge ${res.correct ? 'green' : 'red'}">${res.correct ? '这次答对' : '这次没对'}</span>` : ''}</div><div class="q-prompt" style="margin:7px 0 4px">${esc(ex.prompt)}</div>${input}${!locked ? `<button class="btn small orange" data-act="grammar-submit" data-index="${i}" style="margin-top:10px">检查这题</button>` : `<div class="feedback ${res.correct ? 'correct' : 'wrong'}" style="margin-top:10px"><div class="feedback-title">${res.correct ? '✓ 判断正确。' : '× 这次先停一下，找线索。'}</div><p>正确答案：<strong>${esc(res.expected)}</strong></p><p>${esc(res.explanation)}</p>${!res.correct ? `<div class="try-next">相近巩固｜${esc(res.near_transfer || '先点“再试一次”，不看答案把原题改对；下一道题再用同一规则练一次。')}</div>` : '<div class="try-next">做对了就继续下一题；如果只是猜中，试着用一句话说出为什么。</div>'}</div><div class="row" style="margin-top:9px">${!res.correct ? `<button class="btn small secondary" data-act="grammar-retry" data-index="${i}">再试一次</button>` : ''}</div>`}</div>`;
  }
  function paintGrammar(patch = false, only = null) {
    const g = state.grammar; if (!g) return; const lesson = g.lesson;
    setChrome(`语法 · ${lesson.title}`, `微课 + 主动作答，约 ${state.currentBlock?.minutes || lesson.minutes} 分钟`);
    const review = lesson.review;
    let reviewHtml = '';
    if (!g.reviewChecked) {
      reviewHtml = `<div class="card tight" style="background:#fbf6ea"><div class="row between"><div class="section-title" style="margin:0"><span class="num">1</span>先热身：一道小题</div><span class="badge">凭印象选</span></div><div class="q-prompt" style="margin-top:13px">${esc(review.prompt)}</div><div class="options">${review.options.map((opt, i) => `<label class="option"><input type="radio" name="grammar-review" value="${i}"><span class="opt-key">${String.fromCharCode(65 + i)}</span><span class="opt-text">${esc(opt)}</span></label>`).join('')}</div><button class="btn small orange" data-act="grammar-review-check">检查热身题</button>${g.reviewResult ? `<div class="feedback ${g.reviewResult.correct ? 'correct' : 'wrong'}" style="margin-top:12px"><div class="feedback-title">${g.reviewResult.correct ? '✓ 旧知识接上了。' : '× 没关系，这正是今天要补的地方。'}</div><p>正确选项是 <strong>${esc(review.options[review.answer])}</strong>。${esc(review.explanation)}</p></div>` : ''}</div>`;
    } else {
      reviewHtml = `<div class="feedback ${g.reviewResult?.correct ? 'correct' : 'wrong'}"><div class="feedback-title">${g.reviewResult?.correct ? '✓ 热身正确，带着这个感觉往下学。' : '× 热身没对上。先读一遍下面的讲解，再带着线索回原题试一试。'}</div><p>正确选项是 <strong>${esc(review.options[review.answer])}</strong>。${esc(review.explanation)}</p>${g.reviewResult?.correct ? '' : '<div class="row" style="margin-top:9px"><button class="btn small secondary" data-act="grammar-review-retry">我读完讲解，回原题重做</button></div>'}</div>`;
    }
    const examples = lesson.examples.map((ex) => `<div class="example-row"><div class="example-en">${esc(ex.en)}</div><div class="example-zh">${esc(ex.zh)}</div></div>`).join('');
    const exHtml = lesson.exercises.map((_, i) => grammarExerciseHtml(i)).join('');
    if (patch && $('#grammar-root')) {
      if (only === 'review') patchHTML('#grammar-review', reviewHtml);
      else if (only !== null) patchHTML(`#grammar-ex-${only}`, grammarExerciseHtml(only));
      else {
        patchHTML('#grammar-review', reviewHtml);
        lesson.exercises.forEach((_, i) => patchHTML(`#grammar-ex-${i}`, grammarExerciseHtml(i)));
      }
      return;
    }
    $('#view').innerHTML = `<div class="page" id="grammar-root"><div class="row" style="margin-bottom:15px"><button class="btn ghost small" data-nav="practice">← 自由练习</button>${state.currentBlock ? `<span class="badge">计划小节 · ${esc(state.currentBlock.title)}</span>` : '<span class="badge">自由练习</span>'}<span class="badge">约 ${lesson.minutes} 分钟</span></div>
      <div class="page-heading" style="margin-bottom:16px"><div><div class="eyebrow">中文讲清一个点，只讲一个</div><h1>${esc(lesson.title)}</h1></div></div><div class="stack"><div id="grammar-review">${reviewHtml}</div>
      <section class="knowledge-card"><div class="section-title"><span class="num">2</span>用中文，把它讲明白</div>${lesson.explain.map((p) => `<p>${esc(p)}</p>`).join('')}<div class="small" style="margin-top:9px;font-weight:700;color:var(--green)">看两个例子，感受结构</div>${examples}<div class="source-note">${esc(lesson.source || '内置原创微课（补充讲解）。')}</div></section>
      <section><div class="section-title"><span class="num">3</span>轮到你了：自己判断，不先看答案</div><p class="small" style="margin-bottom:0">✅ 每道题提交后才有解析；答错先改原题，再用下一题巩固同一规则。</p><div id="grammar-ex-list">${exHtml}</div></section></div>${finishBar('这一节语法学完了')}</div>`;
    const first = $('.option input[name="grammar-review"]:checked'); if (first) first.focus();
  }
  function checkGrammarReview() {
    const g = state.grammar; if (!g) return; const picked = $('input[name="grammar-review"]:checked'); if (!picked) { toast('先选一个答案，再检查。', true); return; }
    g.reviewResult = { correct: Number(picked.value) === Number(g.lesson.review.answer) }; g.reviewChecked = true; paintGrammar(true, 'review');
  }
  function retryGrammarReview() {
    const g = state.grammar; if (!g) return;
    g.reviewChecked = false; g.reviewResult = null; paintGrammar(true, 'review');
  }
  async function submitGrammar(index) {
    const g = state.grammar; if (!g || g.busy) return; const ex = g.lesson.exercises[index]; let answer; if (ex.kind === 'choice') { const picked = $(`input[name="gex-${index}"]:checked`); if (!picked) { toast('先选一个选项。', true); return; } answer = picked.value; } else { answer = $(`#gex-${index}`)?.value.trim(); if (!answer) { toast('先写下你的答案；不会的可以先看上面的讲解再回来。', true); return; } }
    g.busy = true; const button = $(`[data-act="grammar-submit"][data-index="${index}"]`); if (button) { button.disabled = true; button.textContent = '正在检查…'; }
    try { const res = await api(`/api/grammar/${encodeURIComponent(g.lesson.id)}/answer`, { method: 'POST', body: { exercise_index: index, answer } }); g.results[index] = res; g.progress = res.progress; } catch (error) { toast(error.message, true); } finally { g.busy = false; }
    paintGrammar(true, Number(index));
  }

  // 短阅读
  async function renderReading(params) {
    setChrome('短阅读 · 先读懂，再选答案', '每个选项都要回原文找依据');
    if (!state.reading || state.reading.item.id !== params.ref) {
      const data = await api(`/api/reading/${encodeURIComponent(params.ref)}`);
      state.reading = { item: data.item, results: {}, busy: false, analyses: {}, followups: {}, nextFollowupSeq: 1 };
      for (const [key, value] of Object.entries(data.answered || {})) state.reading.results[key] = { correct: value.correct, saved: true, attempts: value.attempts };
    }
    paintReading();
    if (state.reading.item.sentences?.length) loadReadingAnalyses();
  }
  function sentenceStructureHtml(analysis) {
    const chunks = (analysis.chunks || []).filter((c) => c && c.text);
    if (chunks.length) return chunks.map((c) => `<div class="chunk"><strong>${esc(c.text)}</strong>${c.role ? `<span>${esc(c.role)}</span>` : ''}${c.meaning ? `<small>${esc(c.meaning)}</small>` : ''}</div>`).join('<span class="chunk-plus">＋</span>');
    const parts = String(analysis.structure || '').split(/\s*[＋+]\s*/).filter(Boolean);
    return parts.map((part) => { const m = part.match(/^(.+?)（([^（）]+)）$/); return `<div class="chunk"><strong>${esc(m ? m[1] : part)}</strong>${m ? `<span>${esc(m[2])}</span>` : ''}</div>`; }).join('<span class="chunk-plus">＋</span>');
  }
  function readingAnalysisBodyHtml(a, refs = [], notice = '') {
    const sourceLabel = a.source === 'ai' ? 'AI 补充讲解' : (a.source === 'local_reference' ? '本机参考拆解 · 待 AI 补充' : '本机语法库完整匹配');
    const sourceClass = a.source === 'local_reference' || a.source === 'ai' ? 'orange' : 'green';
    return `<div class="analysis-body"><div class="small analysis-label">句子结构</div><div class="sentence-map" aria-label="句子结构拆分">${sentenceStructureHtml(a)}</div><div class="analysis-explain"><strong>语法讲解</strong><p>${esc(a.grammar_note || '')}</p>${a.tip ? `<p class="small">小提醒：${esc(a.tip)}</p>` : ''}</div><div class="analysis-translate"><span class="small">参考翻译</span>${esc(a.translation || '')}</div><div class="analysis-provenance"><span class="badge ${sourceClass}">${sourceLabel}</span>${refs.length ? `<span class="small">相关本地语法：${refs.map((x) => esc(x.title)).join('、')}</span>` : ''}</div>${a.source === 'local_reference' && notice ? `<div class="try-next">${esc(notice)}</div>` : ''}</div>`;
  }
  function readingAnalysisHtml(index, innerOnly = false) {
    const r = state.reading; if (!r) return ''; const s = r.item.sentences[index]; const entry = r.analyses[index] || {};
    const stateHtml = entry.loading ? `<div class="analysis-loading" role="status">${spinner('正在拆句，并匹配本地语法…')}</div>` : entry.data ? (() => {
      const a = entry.data; const refs = entry.refs || [];
      return `${readingAnalysisBodyHtml(a, refs, entry.notice)}${a.source === 'ai' || a.source === 'local_reference' ? `<div class="row" style="margin-top:10px"><button class="btn small secondary" data-act="reading-analyze" data-index="${index}">${a.source === 'local_reference' ? 'AI 补充讲解' : '请 AI 再讲一次'}</button></div>` : ''}`;
    })() : `<div class="hint-box"><strong>这个句子还需要补充讲解。</strong> ${esc(entry.error || '正在准备自动讲解…')}${entry.needsConfig ? ' 请先到“设置”连接模型；本地阅读练习仍可继续。' : ''}${entry.error && !entry.needsConfig ? ' 可以点下面的按钮再试一次。' : ''}</div><div class="row" style="margin-top:8px">${entry.needsConfig ? '<button class="btn small secondary" data-nav="settings">去设置连接 AI</button>' : ''}<button class="btn small secondary" data-act="reading-analyze" data-index="${index}">重新请求讲解</button></div>`;
    const body = `<div class="example-en" style="font-size:18px">${esc(s.en)}</div>${stateHtml}`;
    // The wrapper is rendered once by paintReading().  Patches replace only
    // its innerHTML; returning the wrapper again nested duplicate ids on
    // every retry and made the second request target an ambiguous node.
    return innerOnly ? body : `<div class="card tight sentence-analysis" id="reading-analysis-${index}">${body}</div>`;
  }
  function paintReadingAnalysis(index) { patchHTML(`#reading-analysis-${index}`, readingAnalysisHtml(index, true)); }
  function readingFollowupHtml(index, followup, ordinal = 1) {
    const r = state.reading; if (!r) return ''; const s = r.item.sentences[index];
    const id = `reading-followup-${index}-${followup.seq}`;
    if (followup.status === 'done') {
      const a = followup.data; const source = a.source === 'ai' ? 'AI 再讲一次' : '本机参考讲解';
      return `<article class="card tight sentence-analysis ai-followup" id="${id}" data-followup-seq="${followup.seq}" data-followup="${ordinal}"><div class="analysis-followup-head"><span class="badge orange">${source}</span><span class="small">第 ${ordinal} 次追加 · 保留原讲解</span></div><div class="example-en" style="font-size:18px">${esc(s.en)}</div>${readingAnalysisBodyHtml(a, followup.refs || [], followup.notice || '')}</article>`;
    }
    return `<article class="card tight sentence-analysis ai-followup ai-followup-note" id="${id}" data-followup-seq="${followup.seq}" data-followup="${ordinal}"><div class="analysis-followup-head"><span class="badge red">这次没有收到新讲解</span><span class="small">第 ${ordinal} 次追加</span></div><p>${esc(followup.message || 'AI 暂时没有返回新的讲解。')}</p><p class="small">原来的讲解保持不变，可以稍后再点上面的按钮。</p></article>`;
  }
  function appendReadingFollowup(index, followup, ordinal) {
    const r = state.reading; if (!r) return;
    const host = $(`#reading-analysis-replies-${index}`); if (!host) return;
    // Strictly append the one new reply.  Replacing innerHTML here would remove
    // and recreate earlier AI replies; on a second click that resets their
    // boxes (and briefly collapses the first reply to zero height).
    if (host.querySelector(`[data-followup-seq="${followup.seq}"]`)) return;
    host.insertAdjacentHTML('beforeend', readingFollowupHtml(index, followup, ordinal));
  }
  async function loadReadingAnalyses(forceIndex = null) {
    const r = state.reading; if (!r || !r.item.sentences?.length) return;
    const indices = forceIndex === null ? r.item.sentences.map((_, i) => i) : [Number(forceIndex)];
    await Promise.all(indices.map(async (i) => {
      const previous = r.analyses[i];
      if (previous?.loading || previous?.retrying) return;
      const forcing = forceIndex !== null && Number(forceIndex) === i;
      if (forcing) {
        // Re-asking is append-only.  Freeze the original card and never put a
        // spinner (or the result) inside it: changing its height moves every
        // following sentence and causes the visible jump the learner reported.
        previous.retrying = true;
        const button = $(`[data-act="reading-analyze"][data-index="${i}"]`);
        if (button) { button.disabled = true; button.setAttribute('aria-busy', 'true'); }
        toast('正在请 AI 重新讲解这一句，请稍候…', false, 60000);
      } else {
        if (previous) return;
        r.analyses[i] = { loading: true, data: null };
        paintReadingAnalysis(i);
      }
      try {
        const res = await api(`/api/reading/${encodeURIComponent(r.item.id)}/analyze`, { method: 'POST', body: { sentence_index: i, ai: forceIndex === i } });
        if (forcing) {
          // One click creates one immutable reply.  Earlier replies, the
          // original analysis, and their DOM nodes are never replaced.
          const reply = { seq: r.nextFollowupSeq++, status: 'done', data: res.analysis, refs: res.grammar_refs || [], matched: res.matched, notice: res.notice || '' };
          const replies = (r.followups[i] ||= []); replies.push(reply);
          if (state.reading === r) {
            const y = window.scrollY; appendReadingFollowup(i, reply, replies.length); if (window.scrollY !== y) window.scrollTo({ top: y, left: window.scrollX, behavior: 'instant' });
            if (res.analysis?.source === 'ai') toast('AI 已重新讲解这一句，新内容已追加在下方。');
            else toast('AI 暂时没有返回新讲解，已保留原讲解并追加本机参考。', true);
          }
        } else {
          r.analyses[i] = { loading: false, data: res.analysis, refs: res.grammar_refs || [], matched: res.matched, notice: res.notice || '' };
          if (state.reading === r) paintReadingAnalysis(i);
        }
      } catch (error) {
        if (forcing) {
          const reply = { seq: r.nextFollowupSeq++, status: 'error', message: error.message || 'AI 暂时没有返回讲解，请稍后再试。' };
          const replies = (r.followups[i] ||= []); replies.push(reply);
          if (state.reading === r) {
            const y = window.scrollY; appendReadingFollowup(i, reply, replies.length); if (window.scrollY !== y) window.scrollTo({ top: y, left: window.scrollX, behavior: 'instant' });
            toast(error.message || 'AI 暂时没有返回讲解，请稍后再试。', true);
          }
        } else {
          r.analyses[i] = { loading: false, error: error.message || '暂时没有拿到讲解。', needsConfig: Boolean(error.payload?.needs_ai) };
          if (state.reading === r) paintReadingAnalysis(i);
        }
      } finally {
        if (forcing) {
          previous.retrying = false;
          const current = $(`[data-act="reading-analyze"][data-index="${i}"]`);
          if (current) { current.disabled = false; current.removeAttribute('aria-busy'); }
        }
      }
    }));
  }
  function readingQuestionHtml(qi) {
    const r = state.reading; const q = r.item.questions[qi]; const res = r.results[String(qi)];
    return `<div class="card tight reading-q" id="reading-q-${qi}" style="margin-top:12px"><div class="row between"><div class="small" style="font-weight:700;color:var(--green)">第 ${qi + 1} 题</div>${res ? `<span class="badge ${res.correct ? 'green' : 'red'}">${res.correct ? '答对了' : '需要回看'}</span>` : ''}</div><div class="q-prompt" style="margin:7px 0 4px">${esc(q.prompt)}</div><div class="options">${q.options.map((opt, oi) => `<label class="option ${res ? 'disabled' : ''}"><input type="radio" name="rq-${qi}" value="${oi}" ${res ? 'disabled' : ''}><span class="opt-key">${String.fromCharCode(65 + oi)}</span><span class="opt-text">${esc(opt)}</span></label>`).join('')}</div>${!res ? `<button class="btn small orange" data-act="reading-submit" data-index="${qi}">提交这一题</button>` : `<div class="feedback ${res.correct ? 'correct' : 'wrong'}" style="margin-top:11px"><div class="feedback-title">${res.correct ? '✓ 判断正确，而且找得到依据。' : '× 先看原文哪里给了线索。'}</div><p>原文依据：<span style="font-family:Georgia,serif">“${esc(res.evidence)}”</span></p><p>${esc(res.explanation)}</p>${!res.correct ? `<div class="try-next">相近巩固｜${esc(res.near_transfer || '回到原文，用手指指出依据所在的那一句；下一题先找依据，再选答案。')}</div>` : ''}</div><div class="row" style="margin-top:8px"><button class="btn small secondary" data-act="reading-retry" data-index="${qi}">带着依据再做一次</button></div>`}</div>`;
  }
  function paintReading(patch = false, onlyIndex = null) {
    const r = state.reading; if (!r) return; const item = r.item;
    setChrome(`短阅读 · ${item.title}`, '先通读，再回原文找证据');
    const qs = item.questions.map((_, qi) => readingQuestionHtml(qi)).join('');
    if (patch && $('#reading-questions')) {
      const targets = onlyIndex === null ? item.questions.map((_, i) => i) : [Number(onlyIndex)];
      targets.forEach((i) => patchHTML(`#reading-q-${i}`, readingQuestionHtml(i)));
      return;
    }
    $('#view').innerHTML = `<div class="page" id="reading-root"><div class="row" style="margin-bottom:15px"><button class="btn ghost small" data-nav="practice">← 自由练习</button>${state.currentBlock ? `<span class="badge">计划小节 · ${esc(state.currentBlock.title)}</span>` : '<span class="badge">自由练习</span>'}<span class="badge">约 ${item.minutes} 分钟</span></div>
      <div class="card"><div class="eyebrow">Step 1 · 通读原文，不查每一个词</div><h1 style="font-size:30px">${esc(item.title)}</h1>${item.paragraphs.map((p) => `<div class="paragraph">${esc(p)}</div>`).join('')}
        ${item.glossary?.length ? `<div class="small" style="font-weight:700;margin:15px 0 7px">读前或读完后的拐杖：</div><div class="glossary">${item.glossary.map((g) => `<span><b>${esc(g.word)}</b>${esc(g.meaning)}</span>`).join('')}</div>` : ''}<div class="source-note">${esc(item.source || '内置原创短阅读（补充练习）。')}</div></div>
      <section style="margin-top:24px"><div class="section-title"><span class="num">2</span>读后作答：答案必须能在原文里找到</div><div id="reading-questions">${qs}</div></section>
      ${item.sentences?.length ? `<section style="margin-top:24px"><div class="section-title"><span class="num">3</span>读后拆句：先拆结构，再懂语法</div><p class="small" style="margin:0 0 9px">先匹配本机语法库；没有覆盖的句子会自动请已配置的模型补充讲解。其他练习不受影响。</p><div class="stack" id="reading-analysis-list">${item.sentences.map((_, i) => `<div class="analysis-thread" id="reading-thread-${i}">${readingAnalysisHtml(i)}<div class="analysis-replies" id="reading-analysis-replies-${i}" aria-live="polite"></div></div>`).join('')}</div></section>` : ''}${finishBar('这篇阅读学完了')}</div>`;
  }
  async function submitReading(index) {
    const r = state.reading; if (!r || r.busy) return; const picked = $(`input[name="rq-${index}"]:checked`); if (!picked) { toast('先选一个选项，再提交。', true); return; }
    r.busy = true; const btn = $(`[data-act="reading-submit"][data-index="${index}"]`); if (btn) { btn.disabled = true; btn.innerHTML = spinner('正在核对原文…'); }
    try { const res = await api(`/api/reading/${encodeURIComponent(r.item.id)}/answer`, { method: 'POST', body: { question_index: Number(index), answer: Number(picked.value) } }); r.results[String(index)] = { ...res, saved: false }; } catch (error) { toast(error.message, true); } finally { r.busy = false; }
    paintReading(true, Number(index));
  }
  function retryReading(index) { const r = state.reading; delete r.results[String(index)]; paintReading(true, Number(index)); }

  // 完形填空
  async function renderCloze(params) {
    setChrome('完形填空 · 先读懂故事', '结合上下文，不靠感觉乱猜');
    if (!state.cloze || state.cloze.item.id !== params.ref) { const data = await api(`/api/cloze/${encodeURIComponent(params.ref)}`); state.cloze = { item: data.item, choices: {}, results: null, busy: false }; }
    paintCloze();
  }
  function clozeText(c) {
    return c.item.text.replace(/\{\{(\d+)\}\}/g, (_, n) => { const idx = Number(n) - 1; const chosen = c.choices[idx]; const label = chosen !== undefined ? c.item.blanks[idx].options[chosen] : `空 ${n}`; return `<span class="blank-pill ${chosen !== undefined ? 'filled' : ''}">${esc(label)}</span>`; });
  }
  function paintCloze(patch = false) {
    const c = state.cloze; if (!c) return; const item = c.item;
    setChrome(`完形 · ${item.title}`, '通读全文，再结合线索逐空作答');
    const checked = c.results;
    const summary = checked ? `<div class="feedback ${checked.all_correct ? 'correct' : 'wrong'}" style="margin-top:15px"><div class="feedback-title">${checked.all_correct ? `✓ ${checked.total} 个空都结合上下文选对了：${checked.correct_count} / ${checked.total}` : `这次选对 ${checked.correct_count} / ${checked.total}。错误已经留下线索。`}</div><p>${checked.all_correct ? '你不仅填对了词，也在用上下文判断。' : '先不重写整篇。只看没对的空，把解析读出声，再重做一次。'}</p>${checked.all_correct ? '' : `<div class="try-next" style="margin-top:10px">相近巩固｜${esc(checked.near_transfer || '先改对没对的空，再把该句读两遍，遮住解析独立做一次。')}</div>`}</div>` : '';
    const blocks = item.blanks.map((blank, bi) => {
      const res = checked?.results?.[bi]; const chosen = c.choices[bi];
      return `<div class="blank-block"><h3>第 ${blank.number} 空 ${res ? `<span class="badge ${res.correct ? 'green' : 'red'}">${res.correct ? '选对了' : '这一空需巩固'}</span>` : ''}</h3><div class="row" style="gap:7px">${blank.options.map((opt, oi) => `<label class="option ${checked ? 'disabled' : ''}" style="display:inline-flex;padding:7px 11px;flex:none"><input type="radio" name="cloze-${bi}" value="${oi}" ${chosen === oi ? 'checked' : ''} ${checked ? 'disabled' : ''}><span>${esc(opt)}</span></label>`).join('')}</div>${res ? `<div class="feedback ${res.correct ? 'correct' : 'wrong'}" style="margin-top:9px"><div class="feedback-title">${res.correct ? '✓ 这一空的逻辑和词形都对。' : `× 正确答案是 ${esc(res.expected)}。`}</div><p>${esc(res.explanation)}</p><p class="small">线索：${esc(res.clue)}</p>${!res.correct ? `<div class="try-next">相近巩固：把这一空所在整句读两遍，先找出主语和时间线索；然后点“再做一次”，先改对这一空。</div>` : ''}</div>` : ''}</div>`;
    }).join('');
    const actions = checked ? `<button class="btn orange" data-act="cloze-retry">再做一次，把错处改对</button>` : `<button class="btn orange big" data-act="cloze-submit">检查整篇完形</button>`;
    if (patch) {
      patchHTML('#cloze-text', clozeText(c));
      patchHTML('#cloze-summary', summary);
      patchHTML('#cloze-blocks', blocks);
      patchHTML('#cloze-actions', actions);
      return;
    }
    $('#view').innerHTML = `<div class="page" id="cloze-root"><div class="row" style="margin-bottom:15px"><button class="btn ghost small" data-nav="practice">← 自由练习</button>${state.currentBlock ? `<span class="badge">计划小节 · ${esc(state.currentBlock.title)}</span>` : '<span class="badge">自由练习</span>'}<span class="badge">约 ${item.minutes} 分钟</span></div>
      <div class="card"><div class="eyebrow">先通读，不急着填</div><h1 style="font-size:30px">${esc(item.title)}</h1><div class="cloze-text" id="cloze-text">${clozeText(c)}</div><div class="source-note">${esc(item.source || '内置原创短完形（补充练习）。')}</div><div id="cloze-summary">${summary}</div></div>
      <section style="margin-top:21px"><div class="section-title"><span class="num">2</span>逐空选择，再统一检查</div><div id="cloze-blocks">${blocks}</div><div class="row" style="margin-top:17px" id="cloze-actions">${actions}</div></section>${finishBar('这篇完形学完了')}</div>`;
    if (!checked) $$('input[type=radio][name^="cloze-"]').forEach((radio) => radio.addEventListener('change', () => { const i = Number(radio.name.split('-')[1]); c.choices[i] = Number(radio.value); const text = $('#cloze-text'); if (text) text.innerHTML = clozeText(c); }));
  }
  async function submitCloze() {
    const c = state.cloze; if (!c || c.busy) return; if (Object.keys(c.choices).length < c.item.blanks.length) { toast('还有空格没有选。可以回到上面的短文，顺着故事判断。', true); return; }
    c.busy = true; const btn = $('[data-act="cloze-submit"]'); setButtonBusy(btn, true, '正在核对整篇…');
    try { c.results = await api(`/api/cloze/${encodeURIComponent(c.item.id)}/check`, { method: 'POST', body: { answers: c.item.blanks.map((_, i) => c.choices[i] ?? null) } }); paintCloze(true); }
    catch (error) { toast(error.message, true); setButtonBusy(btn, false, '检查整篇完形'); }
    finally { c.busy = false; }
  }

  // 翻译
  function translationLabel(type) { return { 'en-zh': '英译中', 'zh-en': '中译英', fill: '翻译填空', reorder: '句子重组' }[type] || '翻译'; }
  async function renderTranslation(params) {
    setChrome('翻译 · 把意思说明白', '先自己写，再对比关键表达');
    if (!state.translation || state.translation.item.id !== params.ref) {
      const data = await api(`/api/translation/${encodeURIComponent(params.ref)}`); const item = data.item; const draft = readDraft(`translation:${item.id}`);
      const tokens = item.tokens ? shuffle(item.tokens.map((text, index) => ({ text, index }))) : [];
      state.translation = { item, feedback: null, ai: null, aiError: '', aiBusy: false, busy: false, tokens, used: [], draft, showHints: false };
    }
    paintTranslation();
  }
  function translationPromptHtml(t) {
    const item = t.item; const isReorder = item.type === 'reorder';
    if (isReorder) {
      const chosen = t.used; const usedSet = new Set(chosen);
      return `<div class="small" style="margin-bottom:9px">点击词块，把它们排成一句完整、正确的英语。点已排好的词可以放回去。</div><div class="token-answer">${chosen.length ? chosen.map((idx, pos) => `<button class="token" data-act="token-remove" data-pos="${pos}" title="点一下放回词块">${esc(t.tokens[idx].text)}</button>`).join('') : '<span class="muted small" style="font-family:var(--sans)">排好的句子会出现在这里…</span>'}</div><div class="small" style="margin:12px 0 6px;font-weight:700">可用词块</div><div class="token-bank">${t.tokens.map((tok) => `<button class="token ${usedSet.has(tok.index) ? 'used' : ''}" data-act="token-add" data-idx="${tok.index}">${esc(tok.text)}</button>`).join('')}</div>${chosen.length ? '<button class="btn ghost small" data-act="token-clear" style="margin-top:6px">全部放回</button>' : ''}`;
    }
    if (item.type === 'fill') return `<div class="translate-box"><div class="source-text">${esc(item.prompt)}</div></div><input class="input" id="translation-answer" data-draft-key="translation:${esc(item.id)}" type="text" placeholder="只写需要填进去的词或词形" autocomplete="off" spellcheck="false" style="margin-top:14px" value="${esc(t.draft)}">`;
    if (item.type === 'zh-en') return `<div class="translate-box"><div class="source-text source-zh">${esc(item.prompt)}</div></div><textarea class="input" id="translation-answer" data-draft-key="translation:${esc(item.id)}" placeholder="先写出你的英文译文…" spellcheck="false" style="margin-top:14px">${esc(t.draft)}</textarea>`;
    return `<div class="translate-box"><div class="source-text">${esc(item.prompt)}</div></div><textarea class="input" id="translation-answer" data-draft-key="translation:${esc(item.id)}" placeholder="先写出你的中文译文，不必和标准答案一模一样…" style="margin-top:14px">${esc(t.draft)}</textarea>`;
  }
  function translationAiAction(t) {
    if (!t.feedback || t.ai) return '';
    return `<button class="btn small ghost" id="translation-ai-btn" data-act="translation-ai" ${t.aiBusy ? 'disabled aria-busy="true"' : ''}>${t.aiBusy ? spinner('AI 正在逐句点评…') : '请 AI 进一步逐句点评（可选）'}</button>`;
  }
  function translationAiZone(t) {
    if (t.aiBusy) return '<div class="analysis-loading" role="status" style="margin-top:12px">' + spinner('已收到，AI 正在逐句看。你可以留在这里等，结果会出现在本页。') + '</div>';
    if (t.aiError) return `<div class="hint-box" style="margin-top:10px">${esc(t.aiError)} 这不是你的问题；本地批改仍可继续使用。</div>`;
    if (t.ai) return `<div class="knowledge-card" style="margin-top:12px"><div class="section-title" style="font-size:15px">AI 逐句点评</div><p style="white-space:pre-wrap;margin:0">${esc(t.ai.feedback || t.ai.error || '没有可显示的点评。')}</p></div>`;
    return '';
  }
  function translationHintHtml(t) {
    return `<div class="row" style="margin-top:11px"><button class="btn small ghost" data-act="translation-hints">${t.showHints ? '收起提示' : '我卡住了，要一点提示'}</button></div>${t.showHints ? `<div class="hint-box" style="margin-top:10px"><strong>可以这样想：</strong>${t.item.hints.map(esc).join('　')}</div>` : ''}`;
  }
  function translationFeedbackHtml(t) {
    const f = t.feedback; if (!f) return '';
    return `<div class="card feedback-card"><div class="feedback-head"><div><div class="eyebrow">批改 · 先看做到的部分</div><h2 style="margin-bottom:0">${f.correct ? '关键意思都到位了。' : f.score > .45 ? '已经抓到一些关键意思，再补齐。' : '先对照要点，把意思一点点补全。'}</h2></div><div class="score-big">${Math.round(f.score * 100)}<small style="font-size:14px">%</small></div></div><p style="margin-top:8px">${esc(f.explanation)}</p>${f.covered?.length ? `<div style="margin-top:11px"><strong style="color:#1c7154">✓ 你表达出来的要点</strong><ul class="strength-list">${f.covered.map((x) => `<li>${esc(x)}</li>`).join('')}</ul></div>` : ''}${f.missing?.length ? `<div class="hint-box" style="margin-top:10px"><strong>还需要补上：</strong>${f.missing.map(esc).join('、')}</div>` : ''}<div class="reference-box"><div class="small" style="font-weight:700;color:#41725e">参考译文（不是唯一正确写法）</div><div class="en">${esc(f.reference)}</div></div>${!f.correct ? `<div class="try-next" style="margin-top:11px">相近巩固｜${esc(f.near_transfer || '先只补一个漏掉的要点，把整句重新说一遍；然后改做同一组里下一题。不要直接抄整句。')}</div>` : '<div class="try-next" style="margin-top:11px">下一步：出声读一遍参考句，再合上答案，用自己的话复述一次。</div>'}<div class="row" style="margin-top:12px"><button class="btn small secondary" data-act="translation-again">再改一版</button>${f.near_transfer_id ? `<button class="btn small orange" data-act="translation-near" data-ref="${esc(f.near_transfer_id)}">先做相近题 →</button>` : ''}<span id="translation-ai-action">${translationAiAction(t)}</span></div><div id="translation-ai-zone">${translationAiZone(t)}</div></div>`;
  }
  function paintTranslation(patch = false) {
    const t = state.translation; if (!t) return; const item = t.item; setChrome(`翻译 · ${item.short_title}`, '先求意思准，再求表达顺');
    const prompt = translationPromptHtml(t); const f = t.feedback;
    const feedback = translationFeedbackHtml(t);
    if (patch) { patchHTML('#translation-prompt', prompt); patchHTML('#translation-hint', translationHintHtml(t)); patchHTML('#translation-submit-zone', f ? '' : '<button class="btn orange big" data-act="translation-submit">提交我的译文</button>'); patchHTML('#translation-feedback', feedback); return; }
    $('#view').innerHTML = `<div class="page" id="translation-root"><div class="row" style="margin-bottom:15px"><button class="btn ghost small" data-nav="practice">← 自由练习</button>${state.currentBlock ? `<span class="badge">计划小节 · ${esc(state.currentBlock.title)}</span>` : '<span class="badge">自由练习</span>'}<span class="badge blue">${translationLabel(item.type)}</span><span class="badge">约 ${item.minutes} 分钟</span></div>
      <div class="card"><div class="eyebrow">Step 1 · 自己先试，不先看参考</div><h1 style="font-size:30px">${esc(item.short_title)}</h1><div id="translation-prompt">${prompt}</div><div id="translation-hint">${translationHintHtml(t)}</div><p class="source-note">${esc(item.source || '内置原创翻译短练（补充练习）。')}</p><div class="row" style="margin-top:17px" id="translation-submit-zone">${!f ? '<button class="btn orange big" data-act="translation-submit">提交我的译文</button>' : ''}</div></div><div id="translation-feedback">${feedback}</div>${finishBar('这道翻译练完了')}</div>`;
  }
  function translationAnswer() {
    const t = state.translation; if (!t) return '';
    if (t.item.type === 'reorder') return t.used.map((idx) => t.tokens[idx].text).join(' ');
    return $('#translation-answer')?.value.trim() || '';
  }
  async function submitTranslation() {
    const t = state.translation; if (!t || t.busy) return; const answer = translationAnswer(); if (!answer) { toast('先写下你的译文，或排好词块，再提交。', true); return; }
    t.busy = true; const btn = $('[data-act="translation-submit"]'); setButtonBusy(btn, true, '正在检查你的译文…');
    try { const res = await api('/api/translate/check', { method: 'POST', body: { id: t.item.id, answer } }); t.feedback = res; t.ai = null; t.aiError = ''; t.aiBusy = false; t.draft = answer; clearDraft(`translation:${t.item.id}`); paintTranslation(true); }
    catch (error) { toast(error.message, true); setButtonBusy(btn, false, '提交我的译文'); }
    finally { t.busy = false; }
  }

  // 写作
  async function renderWriting(params) {
    setChrome('写作 · 先写出来，再改好一句', '不整段重写，不丢掉你的原意');
    await ensureCatalog(); if (!state.writing || state.writing.prompt.id !== params.ref) { const p = state.writingPrompts.find((x) => x.id === params.ref); if (!p) throw new Error('没有找到这个写作任务。'); const draft = readDraft(`writing:${p.id}`); state.writing = { prompt: p, draft, result: null, busy: false, aiBusy: false, aiError: '', showSample: false }; }
    paintWriting();
  }
  function writingAiAction(w) {
    if (!w.result || w.result.ai) return '';
    return `<button class="btn small ghost" id="writing-ai-btn" data-act="writing-ai" ${w.aiBusy ? 'disabled aria-busy="true"' : ''}>${w.aiBusy ? spinner('AI 正在逐句精评…') : '请 AI 逐句精评（可选）'}</button>`;
  }
  function writingIssuesHtml(issues, emptyText) {
    return (issues || []).length ? issues.map((issue) => `<div class="issue-card"><div><span class="badge red">${esc(issue.category || '表达')}</span>${issue.original ? ` 原文片段：<span class="original">${esc(issue.original)}</span>` : ''}</div><div style="margin-top:5px">${esc(issue.message || '')}</div><div style="margin-top:4px"><span class="small" style="font-weight:700">改法：</span>${esc(issue.suggestion || '')}</div></div>`).join('') : `<p class="small" style="margin-top:5px">${esc(emptyText)}</p>`;
  }
  function writingSentenceFeedbackHtml(items, sourceLabel) {
    if (!Array.isArray(items) || !items.length) return '';
    return `<div style="margin-top:13px"><div class="row between"><strong>${esc(sourceLabel)}逐句看原文</strong><span class="badge">按你的句子顺序</span></div><p class="small" style="margin:5px 0 2px">每句先看已经做到的地方，再看这一句最小的改法；不需要整篇推倒重写。</p>${items.map((item) => `<div class="sentence-review-item"><div class="original">${esc(item.original || '')}</div><div class="small" style="margin-top:6px">${esc(item.comment || '')}</div>${item.revised ? `<div class="revised" style="margin-top:5px">这一句可以改成：${esc(item.revised)}</div>` : ''}${item.suggestion ? `<div class="small" style="margin-top:4px"><strong>怎么改：</strong>${esc(item.suggestion)}</div>` : ''}</div>`).join('')}</div>`;
  }
  function writingAiZone(w) {
    if (w.aiBusy) return '<div class="analysis-loading" role="status" style="margin-top:12px">' + spinner('已收到，AI 正在逐句看。你可以留在本页等，结果会直接出现在这里。') + '</div>';
    if (w.aiError) return `<div class="hint-box" style="margin-top:10px">${esc(w.aiError)} 本地反馈仍完整保留，不受影响。</div>`;
    const ai = w.result?.ai; if (!ai) return '';
    return `<div class="knowledge-card writing-ai-result" style="margin-top:13px"><div class="row between"><div><div class="eyebrow">AI 补充精评</div><h3 style="margin:0">逐句看，再只改最值得改的一处。</h3></div><span class="badge orange">AI 补充点评</span></div>${(ai.strengths || []).length ? `<div class="feedback" style="background:#eff6ee;margin-top:11px"><div class="feedback-title">✓ AI 也先指出你做到的地方</div><ul class="strength-list">${ai.strengths.map((s) => `<li>${esc(s)}</li>`).join('')}</ul></div>` : ''}${writingSentenceFeedbackHtml(ai.sentence_feedback, 'AI ')}<div style="margin-top:11px"><strong>AI 指出的具体改法</strong>${writingIssuesHtml(ai.issues, 'AI 没有列出具体句子问题；请看下面的分项点评。')}</div>${ai.revised_text ? `<div class="reference-box" style="margin-top:12px"><div class="small" style="font-weight:700;color:#41725e">AI 按最小改动整理后的版本（供核对，不替你写）</div><div class="en" style="white-space:pre-wrap">${esc(ai.revised_text)}</div></div>` : ''}${ai.categories ? `<div class="about-grid" style="margin-top:12px">${[['grammar', '语法'], ['word_choice', '用词'], ['cohesion', '句子连接'], ['organization', '内容组织']].map(([k, label]) => `<div class="about-item"><strong>${label}</strong>${esc(ai.categories[k] || '未单独点评')}</div>`).join('')}</div>` : ''}<div class="hint-box" style="margin-top:11px"><strong>下一步：</strong>${esc(ai.next_step || '挑一个具体错误，按建议自己改一遍，再读出声。')}</div></div>`;
  }
  function writingFeedbackHtml(w) {
    const result = w.result; if (!result) return '';
    const local = result.feedback; const p = w.prompt;
    const localIssueHtml = writingIssuesHtml(local.issues, '没有发现规则库能明确指出的错误。先不要急着重写，把下面成稿和要点检查一遍。');
    return `<div class="card feedback-card" id="writing-local-feedback"><div class="feedback-head"><div><div class="eyebrow">本地初批 · 透明规则，可离线使用</div><h2 style="margin-bottom:0">先看你的原文，再看改哪里。</h2></div><span class="badge">已保存</span></div><div class="feedback" style="background:#eff6ee;margin-top:13px"><div class="feedback-title">✓ 先指出你做对了什么</div><ul class="strength-list">${(local.strengths || []).map((s) => `<li>${esc(s)}</li>`).join('')}</ul></div><div class="row" style="gap:7px;margin-top:12px"><span class="badge">${local.word_count} 个英文词</span><span class="badge">${local.sentence_count} 个句子</span><span class="badge">${esc(p.kind === 'imitate' ? '仿写' : '短文')}</span></div>${writingSentenceFeedbackHtml(local.sentence_feedback, '先按本地规则')}<p class="small" style="margin-top:8px">以下是本地规则能确认的具体问题；它不会替你判断所有语法，也不假称全面评分。</p><div style="margin-top:11px"><strong>接下来具体改哪些地方</strong>${localIssueHtml}</div>${local.revised_text ? `<div class="reference-box" style="margin-top:14px"><div class="small" style="font-weight:700;color:#41725e">按上面的最小改动整理后的版本（不是在替你重写）</div><div class="en" style="white-space:pre-wrap">${esc(local.revised_text)}</div></div>` : ''}<div class="hint-box" style="margin-top:12px"><strong>相近巩固：</strong>${esc(local.next_step)} 只挑第一个要改的点，写一遍新的；不要整篇抄参考示例。</div><div class="row" style="margin-top:12px"><button class="btn small secondary" data-act="writing-again">根据反馈再交一版</button><span id="writing-ai-action">${writingAiAction(w)}</span></div><div id="writing-ai-zone">${writingAiZone(w)}</div><details style="margin-top:13px"><summary style="cursor:pointer;color:var(--green);font-weight:600;font-size:13px">先改完，再点开参考示例核对</summary><div class="reference-box"><div class="small" style="font-weight:700;color:#41725e">参考示例（不是唯一答案；不要求写成一模一样）</div><div class="en">${esc(local.reference_sample || p.sample || '')}</div>${local.reference_sample_zh ? `<div class="muted" style="margin-top:5px;font-size:13px">${esc(local.reference_sample_zh)}</div>` : ''}</div></details></div>`;
  }
  function paintWriting() {
    const w = state.writing; if (!w) return; const p = w.prompt;
    $('#view').innerHTML = `<div class="page" id="writing-root"><div class="row" style="margin-bottom:15px"><button class="btn ghost small" data-nav="practice">← 自由练习</button>${state.currentBlock ? `<span class="badge">计划小节 · ${esc(state.currentBlock.title)}</span>` : '<span class="badge">自由练习</span>'}<span class="badge">约 ${p.minutes} 分钟</span></div>
      <div class="card"><div class="eyebrow">${p.kind === 'imitate' ? '仿写 · 借用句式，不借用你的生活' : '短文写作 · 先完整，再求变化'}</div><h1 style="font-size:30px">${esc(p.title)}</h1><p style="font-weight:600">${esc(p.prompt)}</p><div class="hint-box" style="white-space:pre-wrap"><strong>情境与示例</strong>
${esc(p.scenario || '')}</div>${p.frames?.length ? `<div style="margin-top:12px"><div class="small" style="font-weight:700;margin-bottom:5px">可以借用的句式</div><div class="row">${p.frames.map((f) => `<span class="badge blue" style="font-family:Georgia,serif;font-size:13px;padding:7px 11px">${esc(f)}</span>`).join('')}</div></div>` : ''}<div class="row" style="margin-top:12px">${p.checklist.map((c) => `<span class="small">□ ${esc(c)}</span>`).join('')}<span class="small">建议 ${p.min_words}–${p.max_words} 词</span></div>
        <div style="margin-top:15px"><label class="field-label" for="writing-answer">你的英文草稿 <span class="small" style="font-weight:400">（会自动保存草稿，改完再提交）</span></label><textarea class="input" id="writing-answer" data-draft-key="writing:${esc(p.id)}" style="min-height:190px" spellcheck="false" placeholder="从你会写的第一句开始，不用先想好整篇…">${esc(w.draft || '')}</textarea></div><div class="row" style="margin-top:12px"><button class="btn orange big" data-act="writing-submit">提交批改 →</button><span class="small">先肯定 → 指出具体错误 → 解释原因 → 改法 → 相近练习</span></div></div><div id="writing-feedback-zone">${writingFeedbackHtml(w)}</div>${finishBar('这次写作练完了')}</div>`;
  }
  async function submitWriting() {
    const w = state.writing; if (!w || w.busy) return; const text = $('#writing-answer')?.value.trim() || ''; if (text.length < 2) { toast('先写一两句英文，哪怕不完整也没关系，再提交批改。', true); return; }
    w.busy = true; w.draft = text; w.aiError = ''; w.aiBusy = false; const btn = $('[data-act="writing-submit"]'); setButtonBusy(btn, true, '老师正在逐句看…');
    try { const res = await api('/api/writing/check', { method: 'POST', body: { prompt_id: w.prompt.id, content: text } }); w.result = res; clearDraft(`writing:${w.prompt.id}`); patchHTML('#writing-feedback-zone', writingFeedbackHtml(w)); }
    catch (error) { toast(error.message, true); }
    finally { w.busy = false; setButtonBusy(btn, false, '提交批改 →'); }
  }
  function patchWritingAi(w) { patchHTML('#writing-ai-action', writingAiAction(w)); patchHTML('#writing-ai-zone', writingAiZone(w)); }

  // 错题与间隔复习
  async function renderReview() {
    setChrome('错题与复习', '先重做，再看答案；第二天还会再见');
    const data = await api('/api/mistakes'); if (!state.review) state.review = { entries: {}, wordFeedback: {}, busy: false }; state.review.data = data; paintReview();
  }
  function mistakeItemHtml(item, entry) {
    const r = state.review; const today = r.data.today; const fb = entry?.feedback; const meta = item.retry || { input: 'text', prompt: item.prompt };
    const due = item.next_review <= today;
    let body = '';
    if (fb) {
      body = `<div class="feedback ${fb.correct ? 'correct' : 'wrong'}" style="margin-top:11px"><div class="feedback-title">${fb.correct ? '✓ 这次独立做对了。' : '× 这次还没对上，信息很有用。'}</div><p><strong>正确形式：</strong><span style="font-family:Georgia,serif;font-size:17px">${esc(fb.expected)}</span></p><p>${esc(fb.explanation)}</p>${fb.missing?.length ? `<p class="small">还缺的要点：${fb.missing.map(esc).join('、')}</p>` : ''}<p class="small">${esc(fb.message || '')}</p>${!fb.correct ? `<div class="try-next">相近巩固｜遮住上面的正确形式，在同一个框里独立重写一次；再把这一句读两遍，下一轮还会回看。</div>` : ''}</div><div class="row" style="margin-top:11px">${fb.resolved ? '<button class="btn small secondary" data-act="review-refresh">刷新错题列表</button>' : fb.correct ? '<button class="btn small secondary" data-act="mistake-retry" data-id="' + item.id + '">再做一次，确认掌握</button>' : '<button class="btn small orange" data-act="mistake-retry" data-id="' + item.id + '">再试一次</button>'}${fb.correct ? '' : '<span class="small">写错不扣分；改对之后，正确形式才真正属于你。</span>'}</div>`;
    } else {
      const p = meta.prompt || item.prompt; let control = '';
      if (meta.input === 'choice') control = `<div class="options mistake-options" role="radiogroup" aria-label="第 ${item.id} 题选项">${(meta.options || []).map((opt, i) => `<label class="option"><input type="radio" name="mr-${item.id}" value="${i}"><span class="opt-key">${String.fromCharCode(65 + i)}</span><span class="opt-text">${esc(opt)}</span></label>`).join('')}</div><button class="btn orange" data-act="mistake-check" data-id="${item.id}">检查这题</button>`;
      else if (meta.input === 'textarea') control = `<label class="field-label" for="mi-${item.id}">你的重做答案</label><textarea class="input" id="mi-${item.id}" style="min-height:100px" placeholder="${esc(meta.placeholder || '重新写出你的答案')}" spellcheck="false"></textarea><button class="btn orange" data-act="mistake-check" data-id="${item.id}" style="margin-top:9px">检查这题</button>`;
      else control = `<div class="answer-row"><input class="input" id="mi-${item.id}" type="text" placeholder="${esc(meta.placeholder || '重新写下答案')}" autocomplete="off" spellcheck="false" aria-label="重做答案"><button class="btn orange" data-act="mistake-check" data-id="${item.id}">检查这题</button></div>`;
      body = `<div class="mistake-answer-panel" data-answer-for="${item.id}"><div class="small" style="font-weight:700;margin-bottom:8px">✎ 在这里重做</div><div class="q-prompt" style="margin-bottom:9px">${esc(p)}</div>${control}</div>`;
    }
    return `<div class="mistake-item" id="mistake-${item.id}"><div class="row between"><div class="m-kind">${esc(KIND_LABEL[item.kind] || item.kind)} · ${due ? '<span style="color:var(--orange);font-weight:700">今天到期</span>' : `下次回看 ${esc(item.next_review)}`} · 已重做对 ${item.review_count} 次</div><span class="badge">${due ? '先重做' : '还没到期 · 也可先练'}</span></div><div class="m-prompt">${esc(item.prompt)}</div>${body}</div>`;
  }
  function wrongWordHtml(w) {
    const fb = state.review.wordFeedback[w.word_id];
    return `<div class="mistake-item" id="wrong-word-${esc(w.word_id)}"><div class="row between"><div class="m-kind">词汇 · ${w.due ? '<span style="color:var(--orange);font-weight:700">今天到期</span>' : `下次回看 ${esc(w.progress.next_review || '待安排')}`} · 曾错 ${w.progress.wrong_count} 次</div><span class="badge orange">${esc(w.meaning)}</span></div><div class="m-prompt" style="font-family:Georgia,serif;font-size:19px">看中文意思，写出英文：</div><div class="mistake-answer-panel"><div class="small" style="font-weight:700;margin-bottom:8px">✎ 在这里写出完整单词</div><div class="answer-row"><input class="input" id="rw-${esc(w.word_id)}" type="text" placeholder="拼写这个单词" autocomplete="off" spellcheck="false" aria-label="拼写这个单词"><button class="btn small orange" data-act="review-word" data-word-id="${esc(w.word_id)}">检查</button></div></div>${fb ? `<div class="feedback ${fb.correct ? 'correct' : 'wrong'}" style="margin-top:10px"><div class="feedback-title">${fb.correct ? '✓ 想起来了，拼写也正确。' : '× 先看一眼正确拼写，再独立写一次。'}</div><p>正确拼写：<strong style="font-family:Georgia,serif;font-size:18px">${esc(fb.expected)}</strong>　${esc(fb.meaning)}</p><p>${esc(fb.explanation)}</p><p class="small">${esc(fb.tip || '')}</p>${fb.correct ? '' : `<div class="try-next">相近巩固｜遮住正确拼写，再在框里独立打一遍；下一轮隔一天还会出现。</div>`}</div>` : ''}</div>`;
  }
  function paintReview() {
    const r = state.review; const d = r.data; const items = d.items || []; const words = d.wrong_words || [];
    const dueItems = items.filter((x) => x.next_review <= d.today); const dueWords = words.filter((w) => w.due);
    r.byId = Object.fromEntries(items.map((x) => [String(x.id), x]));
    const rows = items.map((item) => mistakeItemHtml(item, r.entries[item.id])).join('');
    const wordRows = words.map(wrongWordHtml).join('');
    $('#view').innerHTML = `<div class="page" id="review-root"><div class="page-heading"><div><div class="eyebrow">按错误安排复习</div><h1>错过的题，是下一课的线索。</h1><p class="lead">今天到期 ${dueItems.length} 道错题、${dueWords.length} 个旧词。每道题都有独立的作答框，直接在这里写或选，再检查；不用在脑子里默答。重做对了第一次安排 3 天后回看，连续两次才归档，仍错就明天再见。</p></div></div>
      ${items.length ? `<section><div class="section-title"><span class="num">错</span>题型错题 · ${items.length} 道待消化</div><div class="stack">${rows}</div></section>` : '<div class="card empty" style="padding:30px"><h3>题型错题本还是空的。</h3><p class="muted small" style="margin:0">认真答一次语法、阅读、完形或翻译后，没对上的题会自动来这里。</p></div>'}
      <section style="margin-top:28px"><div class="section-title"><span class="num">词</span>曾拼错或认错的词 · ${words.length} 个</div>${words.length ? `<div class="grid-2">${wordRows}</div>` : '<div class="card tight muted small">还没有错词。做过高频词练习后，错过的词会按到期时间出现在这里，也可直接去“今日”的“先复习”。</div>'}</section>
      <div class="row" style="margin-top:20px"><button class="btn secondary" data-act="review-refresh">刷新到期列表</button><button class="btn ghost" data-nav="practice">去自由练习补同类型 →</button></div>
      ${items.length === 0 && words.length === 0 ? '<div class="card tight" style="margin-top:20px;background:#fbf6ea"><strong>复习本还是空的，这很正常。</strong><div class="small" style="margin-top:5px">第一次学习还没有旧词或错题。这 10 分钟不用硬凑内容：知道“先重做、再核对、隔天回看”的方法，就可以进入今天的第一个新词小节。</div></div>' : ''}
      ${state.currentBlock?.type === 'review' ? finishBar('这节复习完成了') : ''}</div>`;
  }
  async function checkMistake(id) {
    const r = state.review; const item = r.byId?.[String(id)]; if (!item) return; if (r.entries[id]?.busy) return;
    const meta = item.retry || { input: 'text' }; let answer;
    if (meta.input === 'choice') { const picked = $(`input[name="mr-${id}"]:checked`); if (!picked) { toast('先在选项里选一个，再检查。', true); return; } answer = Number(picked.value); }
    else { answer = $(`#mi-${id}`)?.value.trim() || ''; if (!answer) { toast('先在这个题的作答框里写下答案，再检查。', true); return; } }
    r.entries[id] = { busy: true, feedback: null }; const card = $(`#mistake-${id}`); const btn = card?.querySelector('[data-act="mistake-check"]'); if (btn) { btn.disabled = true; btn.innerHTML = spinner('正在检查…'); }
    try { const res = await api(`/api/mistakes/${id}/check`, { method: 'POST', body: { answer } }); r.entries[id] = { busy: false, feedback: res }; patchHTML(`#mistake-${id}`, mistakeItemHtml(item, r.entries[id])); await refreshHome(); }
    catch (error) { toast(error.message, true); r.entries[id] = { busy: false, feedback: null }; if (btn) { btn.disabled = false; btn.textContent = '检查这题'; } }
  }
  function retryMistake(id) { state.review.entries[id] = { busy: false, feedback: null }; const item = state.review.byId?.[String(id)]; if (item) patchHTML(`#mistake-${id}`, mistakeItemHtml(item, state.review.entries[id])); }
  async function reviewWord(wordId) {
    const r = state.review; const input = $(`#rw-${CSS.escape(wordId)}`); const answer = input?.value.trim() || ''; if (!answer) { toast('先写下你还记得的拼写，再检查。', true); return; }
    const w = r.data.wrong_words.find((x) => String(x.word_id) === String(wordId)); const item = $(`#wrong-word-${CSS.escape(wordId)}`); const btn = item?.querySelector('[data-act="review-word"]'); if (btn) { btn.disabled = true; btn.innerHTML = spinner('检查中…'); }
    try { const res = await api('/api/vocab/check', { method: 'POST', body: { word_id: wordId, mode: 'spell', answer } }); r.wordFeedback[wordId] = res; if (w) { patchHTML(`#wrong-word-${CSS.escape(wordId)}`, wrongWordHtml(w)); await refreshHome(); } } catch (error) { toast(error.message, true); if (btn) { btn.disabled = false; btn.textContent = '检查'; } }
  }

  // 学习档案
  function progressChartsHtml(d) {
    const s = d.stats || {};
    const kinds = s.by_kind || [];
    const maxDaily = Math.max(1, ...(s.daily || []).map((x) => Number(x.seconds) || 0));
    const kindHtml = kinds.map((x) => {
      const acc = x.accuracy === null || x.accuracy === undefined ? null : Math.round(x.accuracy * 100);
      const seconds = Number(x.seconds) || 0;
      return `<div class="chart-row" title="${esc(x.label)}：作答 ${Number(x.questions) || 0} 题，用时 ${fmtMinutes(seconds)}"><span>${esc(x.label)}</span><div class="bar-track"><span class="bar-fill ${acc !== null && acc < 70 ? 'weak' : ''}" style="width:${acc === null ? 0 : Math.max(2, acc)}%;display:block"></span></div><span style="text-align:right;white-space:nowrap">${acc === null ? '未作答' : acc + '%'}${seconds > 0 ? ` · ${fmtMinutes(seconds)}` : ''}</span></div>`;
    }).join('') + (Number(s.review_seconds) > 0 ? `<div class="chart-row" title="复习错题与旧词：用时 ${fmtMinutes(s.review_seconds)}"><span>错题复习</span><div class="bar-track"><span class="bar-fill" style="width:100%;display:block"></span></div><span style="text-align:right">${fmtMinutes(s.review_seconds)}</span></div>` : '');
    const daily = (s.daily || []).slice(-14);
    const dailyHtml = daily.length ? `<div class="daily-bars" role="img" aria-label="最近学习时间柱状图">${daily.map((x) => `<div class="daily-col ${x.seconds > 0 ? 'has-work' : ''}" title="${esc(x.day)}：${fmtMinutes(x.seconds)}，${Number(x.sessions) || 0} 次记录"><div class="daily-stick" style="height:${Math.max(2, Math.round((Number(x.seconds) / maxDaily) * 72))}px"></div><span class="daily-date">${esc(String(x.day || '').slice(5))}</span></div>`).join('')}</div>` : '<p class="small">完成第一段学习后，这里会出现每天的学习时间。</p>';
    const totalMistakes = Number(s.total_mistakes) || 0;
    const archived = Number(s.archived_mistakes) || 0;
    const open = Number(s.open_mistakes) || 0;
    const archivedPct = totalMistakes ? Math.round(archived / totalMistakes * 100) : 0;
    return `<section style="margin-top:22px"><div class="section-title"><span class="num">图</span>把进步画出来：正确率、用时与错题去向</div><div class="card"><div class="chart-grid">
      <div class="chart-card"><h3>各模块正确率与实际用时</h3>${kindHtml || '<p class="small">还没有答题记录。</p>'}<p class="small" style="margin:10px 0 0">进度条按主动作答正确率统计，右侧同时标出该模块的实际用时；没作答的模块不显示百分比，不拿 0 分吓你。</p></div>
      <div class="chart-card"><h3>最近 14 天的学习用时</h3>${dailyHtml}<p class="small" style="margin:10px 0 0">只计真正打开练习、阅读或复习页面的时间；暂停或离开页面不再累计。</p></div>
    </div><div class="chart-card" style="margin-top:12px"><h3>错题变化：一共遇到 ${totalMistakes} 道，已归档 ${archived} 道，还待消化 ${open} 道</h3><div class="bar-track" style="height:13px" role="img" aria-label="已归档错题占比 ${archivedPct}%"><span class="bar-fill" style="display:block;width:${archivedPct}%"></span></div><p class="small" style="margin:8px 0 0">错题连续两次做对才会归档；还错就先隔天回看。数字不追求清零，而是把不会的逐步变成会的。</p></div></div></section>`;
  }
  async function renderProgress() {
    setChrome('学习档案', '用作答证据看进步，不用“学了多少页”吓自己');
    state.progress = await api('/api/progress'); paintProgress();
  }
  function paintProgress() {
    const d = state.progress; if (!d) return; const s = d.stats; const diag = d.diagnostic;
    $('#view').innerHTML = `<div class="page"><div class="page-heading"><div><div class="eyebrow">只和上一次的自己比</div><h1>每一次主动作答，都算数。</h1><p class="lead">${diag ? `当前按“${esc(d.pace?.name || diag.track_label)}”的讲解与练习节奏学习，每日上限 ${d.profile.daily_minutes} 分钟。` : '完成首次诊断后，这里会显示你的路线。'}目标不是“看完多少本书”，而是能把会的高频词拼出来，把简单句子读懂、写对。</p></div><button class="btn secondary" data-nav="plan">调整路线</button></div>
      <div class="progress-numbers"><div class="pnum"><strong>${s.completed_days}<small style="font-size:13px;font-weight:400"> / ${s.plan_days || 60}</small></strong><span>完成的计划学习日</span></div><div class="pnum"><strong>${s.mastered_words}</strong><span>连续答对 ≥2 次的词</span></div><div class="pnum"><strong>${s.attempts}</strong><span>累计主动作答次数</span></div><div class="pnum"><strong>${fmtMinutes(s.total_seconds)}</strong><span>在这台电脑上真实学习</span></div></div>
      <div class="grid-2" style="align-items:start"><div class="card"><h2>目前用手摸得到的进步</h2><div class="result-domain"><div class="r-name">已练语法小节</div><div class="meter"><span style="width:${Math.min(100, s.grammar_completed * 12)}%"></span></div><div class="r-num">${s.grammar_completed} 节</div></div><div class="result-domain"><div class="r-name">到期旧词 / 错题</div><div class="row" style="gap:6px"><span class="badge orange">${s.due_words} 个词</span><span class="badge red">${s.due_mistakes} 道题</span></div></div><div class="result-domain"><div class="r-name">累计答对率</div><div class="r-num" style="width:auto;font-weight:700;color:var(--green);font-size:15px">${s.accuracy === null ? '还没有作答' : Math.round(s.accuracy * 100) + '%'}</div></div>${diag ? `<p class="small" style="margin-top:12px">诊断时答对已测 ${diag.correct}/${diag.total} 题（${esc(diag.track_label)}节奏）。当时没选“暂时不会”或跳过的部分，计划里都会从基础开始。</p>` : ''}</div>
        <div class="card"><div class="row between"><h2 style="margin-bottom:0">可复制的进度卡</h2><button class="btn small secondary" data-act="copy-card">复制</button></div><p class="small" style="margin:8px 0 10px">平台保存了你的本机记录；这段文本用于贴到笔记、备份或新对话。</p><pre class="card-text" id="card-text" style="max-height:295px;overflow:auto;font-size:12px">${esc(d.card?.text || '')}</pre></div></div>
      ${progressChartsHtml(d)}
      ${diag ? `<section style="margin-top:22px"><div class="section-title"><span class="num">诊</span>最近一次短诊断</div><div class="card"><div class="grid-3">${diag.domains.map((x) => `<div class="about-item"><strong>${esc(x.title)}</strong>${x.status === 'skipped' ? '暂未测，计划保留基础' : `${x.correct} / ${x.total} 题答对`}</div>`).join('')}</div><p class="small" style="margin:13px 0 0">诊断只用来选起点，不是固定能力标签。真正掌握情况看后面的作答、到期复习与重做记录。</p></div></section>` : ''}
      <section style="margin-top:22px"><div class="section-title"><span class="num">近</span>最近几次主动练习</div><div class="card"><div class="table-wrap"><table class="material-table"><thead><tr><th>时间</th><th>类型</th><th>内容</th><th>结果</th></tr></thead><tbody>${(s.recent || []).length ? s.recent.map((x) => `<tr><td>${esc((x.created_at || '').replace('T', ' ').slice(5, 16))}</td><td>${esc(KIND_LABEL[x.kind] || x.kind)}</td><td>${esc(x.ref_id)}</td><td>${x.correct} / ${x.total}</td></tr>`).join('') : '<tr><td colspan="4" class="muted">还没有作答记录。完成第一次练习后会出现在这里。</td></tr>'}</tbody></table></div></div></section>
      <p class="plan-note">应用保存的是本机学习档案，不是证书，也不对考研结果作保证。目标会根据正确率、复习掌握和实际用时调整。</p></div>`;
  }

  // 我的资料
  async function renderLibrary() {
    setChrome('我的资料', '只读检索原资料；资料只是拐杖');
    if (!state.library) state.library = { files: [], index: null, results: null, message: '', query: '', explain: null, explainError: '', explaining: false, loading: true };
    const lib = state.library;
    try { const data = await api('/api/materials/files'); lib.files = data.files || []; lib.index = data.index; lib.loading = false; } catch (error) { lib.loading = false; lib.error = error.message; }
    paintLibrary(); if (lib.index?.running) scheduleLibraryPoll();
  }
  function scheduleLibraryPoll() {
    clearTimeout(state.pollTimer);
    state.pollTimer = setTimeout(async () => {
      if (state.view !== 'library') return; const lib = state.library; if (!lib) return;
      try { const status = await api('/api/materials/index/status'); lib.index = status.index; if (!status.index.running) { const data = await api('/api/materials/files'); lib.files = data.files || []; lib.index = data.index; } } catch (_err) {}
      if (state.view === 'library') { paintLibrary(); if (lib.index?.running) scheduleLibraryPoll(); }
    }, 1400);
  }
  function fileStatusLabel(status) { return { ready: '可检索', partial: '部分可检索', scanned: '扫描版 · 暂不可检索', failed: '读取失败', not_indexed: '尚未索引' }[status] || status; }
  function fileStatusClass(status) { return { ready: 'green', partial: 'orange', scanned: 'red', failed: 'red', not_indexed: '' }[status] || ''; }
  function sourceCard(s) {
    return `<div class="source-card"><div class="source-head"><span class="source-name">《${esc(s.file_name || s.source || '资料')}》</span><span class="badge blue">${esc(s.locator || '阅读位置')}</span>${s.heading ? `<span class="badge">${esc(s.heading).slice(0, 80)}</span>` : ''}<span class="spacer"></span><button class="btn small ghost" data-act="copy-source" data-file="${esc(s.file_name)}" data-locator="${esc(s.locator)}">复制出处</button></div><div class="source-snippet">${esc(s.snippet || s.excerpt || '')}</div></div>`;
  }
  function paintLibrary() {
    const lib = state.library; if (!lib) return; const files = lib.files || []; const index = lib.index || {}; const running = Boolean(index.running);
    const indexed = files.filter((f) => f.status === 'ready' || f.status === 'partial').length;
    const pct = index.total ? Math.round((index.done || 0) / index.total * 100) : 0;
    let explainHtml = '';
    if (lib.explain) { const e = lib.explain; explainHtml = `<div class="card feedback-card"><div class="eyebrow">AI 短讲解 · 仅据检索摘录生成（补充讲解，请核对出处）</div><h2>${esc(lib.query)}</h2><p style="white-space:pre-wrap">${esc(e.explanation)}</p>${e.source_note ? `<div class="source-note">出处精度：${esc(e.source_note)}</div>` : ''}${e.exercises?.length ? `<div style="margin-top:13px"><strong>趁热做很小的一题</strong>${e.exercises.map((ex, i) => `<div class="issue-card"><div style="font-weight:600">${i + 1}. ${esc(ex.question)}</div><details style="margin-top:6px"><summary class="small" style="cursor:pointer;color:var(--green)">先自己答，再看答案</summary><p style="margin-top:6px">答案：${esc(ex.answer)}<br>${esc(ex.explanation)}</p></details></div>`).join('')}</div>` : ''}<div style="margin-top:12px"><strong class="small">依据的摘录</strong><div class="search-results">${(e.sources || []).map(sourceCard).join('')}</div></div></div>`; }
    $('#view').innerHTML = `<div class="page"><div class="page-heading"><div><div class="eyebrow">原书是查阅工具，不是每日打卡清单</div><h1>书架已有 18 份资料。<br>今天只取需要的一小勺。</h1><p class="lead">这里只读取、不移动、不改名、不覆盖原文件。先建一次文字索引，之后可按关键词找知识出处。大部头词汇书、名著和高难材料按需查阅，不要求两个月学完。</p></div></div>
      <div class="index-box ${running ? '' : 'finished'}"><div class="row between"><div><strong>${running ? '正在只读整理资料…' : indexed ? `资料索引：${indexed} / ${files.length} 份可查` : '资料还没有建立文字索引'}</strong><div class="small">${esc(index.message || '建立索引只会在本应用数据库中保存文字摘录；扫描版或无法可靠提取的文件会如实标注。')}</div></div><button class="btn small ${running ? 'secondary' : 'orange'}" data-act="start-index" ${running || !files.length ? 'disabled' : ''}>${running ? '正在整理…' : indexed ? '重新检查并更新索引' : '建立资料索引（只读）'}</button></div>${running ? `<div class="progress-line"><span>${esc(index.current || '准备中…')}</span><span>${index.done || 0} / ${index.total || '…'}</span></div><div class="meter"><span style="width:${pct}%"></span></div><div class="small" style="margin-top:6px">首次整理约一到两分钟；页面可以正常上下滚动。完成后搜索框会自动可用。</div>` : ''}</div>
      <div class="card"><div class="section-title"><span class="num">查</span>按关键词找一小段</div><div class="mats-toolbar"><input class="input" id="mat-query" type="text" placeholder="例如：主谓宾、一般现在时、conclusion" style="flex:1;min-width:220px" value="${esc(lib.query)}" autocomplete="off"><button class="btn orange" data-act="mat-search">在已索引资料中检索</button><button class="btn secondary" data-act="mat-explain" ${lib.explaining ? 'disabled' : ''}>${lib.explaining ? '正在整理短讲解…' : '请 AI 整理成短讲解与小题（可选）'}</button></div><p class="small" style="margin:9px 0 0">检索显示的是短摘录。EPUB 只能给阅读顺序位置、没有固定页码；PDF 的“物理页”不等于书上的印刷页码。来源拿不准时，不编造引用。</p>${lib.message ? `<p class="small" style="margin-top:10px">${esc(lib.message)}</p>` : ''}${lib.explainError ? `<div class="hint-box" style="margin-top:10px">${esc(lib.explainError)}</div>` : ''}${lib.results ? `<div class="search-results">${lib.results.length ? lib.results.map(sourceCard).join('') : '<div class="muted small">没有找到匹配的短摘录。可以换短一点的词、换英语原形或常见词形。</div>'}</div>` : ''}${explainHtml}</div>
      <section style="margin-top:24px"><div class="row between"><div class="section-title"><span class="num">架</span>本地资料一览</div><button class="btn small ghost" data-act="mat-refresh">刷新文件清单</button></div><div class="card"><div class="table-wrap"><table class="material-table"><thead><tr><th>文件名称</th><th>格式</th><th>大小</th><th>读取程度</th><th>说明</th></tr></thead><tbody>${files.length ? files.map((f) => `<tr><td class="name">${esc(f.file_name)}</td><td>${esc((f.kind || '').toUpperCase())}</td><td style="white-space:nowrap">${(f.size_bytes / 1024 / 1024).toFixed(1)} MB</td><td><span class="badge ${fileStatusClass(f.status)}">${fileStatusLabel(f.status)}</span></td><td class="note">${esc(f.note || '')}</td></tr>`).join('') : '<tr><td colspan="5" class="muted">还没有读取到资料。请确认原资料仍在应用的上一级文件夹，然后点“刷新文件清单”。</td></tr>'}</tbody></table></div></div></section>
      <div class="card soft" style="margin-top:20px"><div class="section-title">怎么用这些书，才不被它们压垮？</div><div class="about-grid"><div class="about-item"><strong>高频词 · 每天一小口</strong>先从内置高频小词组和常用词认读、拼写开始。超大词表当查阅工具，不把整本抄成每日任务。</div><div class="about-item"><strong>语法 · 先会骨架</strong>先学 be 动词、一般现在时、主谓宾等基座；书中的章节作为进一步核对，不需要按顺序啃完。</div><div class="about-item"><strong>分级与双语读物 · 读得下去最重要</strong>从最短最浅的开始，读顺后再加难度。名著套装和长篇暂作兴趣选读，不当作两个月必修清单。</div><div class="about-item"><strong>考研阅读与写作 · 后段再碰</strong>当短阅读正确率稳定、能写完整句后再逐步过渡。原始材料用于找考点与例句；应用里的短练是补充讲解。</div></div><p class="source-note">读取状态第一次建立后由本机文件内容决定。扫描版只能保留“未检索到足够正文”的诚实提示；带阅读顺序或物理页的摘录只用于快速定位，不等同于正式学术引用。</p></div></div>`;
  }
  async function startIndex() {
    try { const res = await api('/api/materials/index', { method: 'POST', body: { force: false } }); state.library.index = res.index; state.library.message = res.message; paintLibrary(); scheduleLibraryPoll(); } catch (error) { toast(error.message, true); }
  }
  async function searchMaterials() {
    const query = $('#mat-query')?.value.trim() || ''; if (query.length < 2) { toast('至少输入两个字符，再检索。', true); return; } state.library.query = query; state.library.explain = null; state.library.explainError = '';
    try { const res = await api(`/api/materials/search?q=${encodeURIComponent(query)}`); state.library.results = res.results || []; state.library.message = res.message || ''; } catch (error) { toast(error.message, true); state.library.results = []; state.library.message = error.message; } paintLibrary();
  }
  async function explainMaterial() {
    const lib = state.library; const query = $('#mat-query')?.value.trim() || ''; if (query.length < 2) { toast('先输入一个想了解的知识点，再请 AI 整理。', true); return; } lib.query = query; lib.explaining = true; lib.explainError = ''; paintLibrary();
    try { lib.explain = await api('/api/materials/explain', { method: 'POST', body: { query } }); lib.explaining = false; paintLibrary(); }
    catch (error) { lib.explaining = false; lib.explain = null; lib.explainError = error.message; lib.results = error.payload?.sources || null; lib.message = ''; paintLibrary(); }
  }

  // 设置
  async function refreshSettingsData(forceBalance = false) {
    const [aiData, learning] = await Promise.all([
      api('/api/settings/ai' + (forceBalance ? '?refresh=1' : '')),
      api('/api/settings/learning'),
    ]);
    const old = state.settings || {};
    state.settings = { ...old, ai: aiData.ai, usage: aiData.usage, balance: aiData.balance, learning, message: old.message || '', test: old.test || '', testError: old.testError || '' };
  }
  function learningSettingsHtml(s) {
    const learning = s.learning || {}; const modules = learning.modules || {}; const labels = learning.module_labels || {};
    const pace = learning.pace_level || 2;
    const options = learning.paces || [];
    const targets = learning.targets || [30, 50, 70, 90, 115];
    return `<div class="card" style="margin-bottom:19px"><div class="row between"><div><h2 style="margin-bottom:4px">每天学多久、每块做多久？</h2><p class="small" style="margin:0">按你今晚的时间和状态调，不用硬撑。改小一点也算认真学；记录不会丢。</p></div><span class="badge">当前上限 ${esc(learning.daily_minutes || 115)} 分钟</span></div>
      <div class="grid-2" style="margin-top:13px"><div class="setting-block"><label class="field-label" for="setting-pace">讲解与练习的节奏</label><select class="input" id="setting-pace">${options.map((x) => `<option value="${esc(x.level)}" ${Number(x.level) === Number(pace) ? 'selected' : ''}>${esc(x.name)} · ${esc(x.desc || '')}</option>`).join('')}</select><p class="small" style="margin-top:5px">节奏越慢，中文解释和提示越多；选“慢一点”不丢人。</p></div>
        <div class="setting-block"><label class="field-label" for="setting-daily">每日计划上限</label><select class="input" id="setting-daily">${targets.map((n) => `<option value="${esc(n)}" ${Number(n) === Number(learning.daily_minutes) ? 'selected' : ''}>${esc(n)} 分钟</option>`).join('')}</select><p class="small" style="margin-top:5px">上限只是天花板，不会把所有空档都塞满。调整后未完成的计划会重排，已完成和答题记录保留。</p></div></div>
      <div class="module-setting-grid">${Object.keys(labels).map((kind) => `<label>${esc(labels[kind])}<select class="input" data-module-select="${esc(kind)}">${(learning.module_options?.[kind] || [modules[kind]]).map((n) => `<option value="${esc(n)}" ${Number(n) === Number(modules[kind]) ? 'selected' : ''}>${esc(n)} 分钟</option>`).join('')}</select></label>`).join('')}</div>
      <p class="small" style="margin:8px 0 10px">小节时长只选 10–25 分钟；复习固定 10 分钟。改了每块时长后，只会按新节奏显示未完成的小节，做完的时长不变。</p>
      <div class="row"><button class="btn orange" data-act="save-pace-settings">保存节奏与每日上限</button><button class="btn secondary" data-act="save-module-settings">保存每块时长</button></div>
      <div style="border-top:1px solid var(--line);margin:16px 0 12px;padding-top:14px"><h3 style="margin:0 0 4px">每日每类做几节？</h3><p class="small" style="margin:0 0 10px">你来定下限和上限。系统只在这个范围内按学习情况增减，并优先保证下限；今日时间上限不够时不会硬塞。</p>
      <div class="count-setting-grid">${Object.keys(labels).map((kind) => { const b=(learning.module_counts||{})[kind]||{min:0,max:1}; const range=(learning.module_count_ranges||{})[kind]||[0,1]; const opts=(from,to)=>Array.from({length:to-from+1},(_,i)=>from+i).map((n)=>`<option value="${n}" ${n===b.min?'selected':''}>${n} 节</option>`).join(''); const optsMax=(from,to)=>Array.from({length:to-from+1},(_,i)=>from+i).map((n)=>`<option value="${n}" ${n===b.max?'selected':''}>${n} 节</option>`).join(''); return `<div class="count-setting"><strong>${esc(labels[kind])}</strong><label>至少<select class="input" data-count-min="${esc(kind)}">${opts(range[0], range[1])}</select></label><label>至多<select class="input" data-count-max="${esc(kind)}">${optsMax(range[0], range[1])}</select></label></div>`; }).join('')}</div>
      <div class="row" style="margin-top:10px"><button class="btn secondary" data-act="save-count-settings">保存每日数量范围</button></div></div></div>`;
  }
  function aiUsageHtml(s) {
    const usage = s.usage || {}; const balance = s.balance || {};
    const today = usage.today || {}; const total = usage.total_tokens || 0;
    let balanceText = '';
    if (balance.available) {
      balanceText = (balance.balances || []).length ? balance.balances.map((b) => `${esc(b.currency || '')} ${esc(b.total ?? '—')}（赠送 ${esc(b.granted ?? '—')}，充值 ${esc(b.topped_up ?? '—')}）`).join('；') : '服务可访问，但没有返回余额明细。';
    } else balanceText = esc(balance.reason || '还没有可显示的余额。');
    const maxTokens = Math.max(1, ...(usage.by_purpose || []).map((x) => Number(x.tokens) || 0));
    const purposeHtml = (usage.by_purpose || []).length ? `<div class="usage-bars">${usage.by_purpose.map((x) => `<div class="usage-row" title="${esc(x.label)}：${Number(x.calls) || 0} 次，${Number(x.tokens) || 0} tokens"><span>${esc(x.label)}</span><div class="bar-track"><span class="bar-fill" style="display:block;width:${Math.max(2, Math.round((Number(x.tokens) || 0) / maxTokens * 100))}%"></span></div><span style="text-align:right">${Number(x.tokens).toLocaleString()} tokens</span></div>`).join('')}</div>` : '<p class="small">还没有 AI 调用记录。</p>';
    return `<div class="card" style="margin-top:19px"><div class="row between"><div><h2 style="margin-bottom:4px">AI 用了多少？还查得到余额吗？</h2><p class="small" style="margin:0">每次 AI 调用成功后，本机自动记下 token 数量；这不是金额，具体价格以服务商账单为准。</p></div><button class="btn small secondary" data-act="refresh-ai-usage">刷新余额与用量</button></div>
      <div class="token-grid"><div class="token-box"><strong>${Number(usage.calls) || 0}</strong><span>累计调用次数</span></div><div class="token-box"><strong>${Number(today.total_tokens || 0).toLocaleString()}</strong><span>今天 tokens</span></div><div class="token-box"><strong>${Number(total).toLocaleString()}</strong><span>累计 tokens</span></div></div>
      <div class="about-grid" style="margin-top:12px"><div class="about-item"><strong>可用余额</strong>${balanceText}${balance.checked_at ? `<div class="small" style="margin-top:4px">查询时间：${esc(String(balance.checked_at).replace('T', ' ').slice(0, 16))}</div>` : ''}</div><div class="about-item"><strong>用量按用途分开</strong>${purposeHtml}</div></div>
      <p class="small" style="margin:9px 0 0">${esc(usage.note || 'token 是计费用量，不等同于金额。')} 非 DeepSeek 的通用服务没有统一余额接口，会提示到服务商控制台查看。</p></div>`;
  }
  async function renderSettings() {
    setChrome('设置', '可选 AI 只是加菜；不配置也能完整使用');
    state.settings = { message: '', test: '', testError: '' };
    await refreshSettingsData();
    paintSettings();
  }
  function aiConnectionHtml(ai) {
    const c = ai.connection || {}; const model = c.tested_model || ai.model || '尚未填写模型'; const when = (c.tested_at || '').replace('T', ' ').slice(0, 16);
    if (c.status === 'connected') return `<div class="ai-connection connected" id="ai-connection-state" role="status"><span class="status-led" aria-hidden="true"></span><div><strong>已连接至 ${esc(model)}</strong><div class="small">服务地址：${esc(ai.base_url || '')}${when ? ` · 自动检查 ${esc(when)}` : ''}。${esc(c.message || '服务响应正常。')} 打开设置页会自动检查，无需手动测试。</div></div><span class="badge green">AI 可用</span></div>`;
    if (c.status === 'failed') return `<div class="ai-connection failed" id="ai-connection-state" role="status"><span class="status-led" aria-hidden="true"></span><div><strong>连接还没有成功：${esc(c.message || '请检查地址、模型和密钥')}</strong><div class="small">当前填写的模型：${esc(model)}${when ? ` · 最近检查 ${esc(when)}` : ''}。本地练习与本地批改仍可正常使用；“保存”或刷新后会重新检查。</div></div><span class="badge red">未连接</span></div>`;
    if (ai.configured) return `<div class="ai-connection waiting" id="ai-connection-state" role="status"><span class="status-led" aria-hidden="true"></span><div><strong>正在自动检查 ${esc(model)} 的连接…</strong><div class="small">服务地址：${esc(ai.base_url || '')}。检查不会消耗对话 token，也不需要点“测试连接”。</div></div><span class="badge orange">检查中</span></div>`;
    return `<div class="ai-connection" id="ai-connection-state" role="status"><span class="status-led" aria-hidden="true"></span><div><strong>尚未连接 AI 模型</strong><div class="small">现在是本机离线模式：诊断、计划、练习、阅读拆句（本地语法库覆盖的句子）与写作本地规则批改均可使用。填写下方空白项并测试后，这里会显示连接结果。</div></div><span class="badge">离线可用</span></div>`;
  }
  function paintSettings() {
    const s = state.settings; if (!s) return; const ai = s.ai || {};
    $('#view').innerHTML = `<div class="page settings-section"><div class="page-heading"><div><div class="eyebrow">本地优先，AI 可选</div><h1>把必要的事，做得很简单。</h1><p class="lead">不配置任何密钥，也能用诊断、计划、高频词、语法、阅读、完形、翻译与写作的本地批改。单独填写 AI 后，才多出更细的译文点评、逐句写作反馈与资料短讲解。</p></div></div>
      ${learningSettingsHtml(s)}
      <div id="ai-live-host">${aiConnectionHtml(ai)}</div>
      <div class="card"><h2>可选：AI 补充批改</h2><p class="small">使用 OpenAI 兼容接口，例如本地模型服务或你信任的在线服务。应用不会内置密钥；密钥只发送到本机后端并存进本地数据库，不会在界面回显。配置后，你主动点击 AI 按钮时，相关练习文本会发送到你填写的服务。</p>
        <div class="grid-2"><div class="setting-block"><label class="field-label" for="ai-base">服务地址（base URL）</label><input class="input" id="ai-base" type="url" placeholder="例如 https://api.example.com/v1" value="${esc(ai.base_url || '')}" autocomplete="off"></div><div class="setting-block"><label class="field-label" for="ai-model">模型名称</label><input class="input" id="ai-model" type="text" placeholder="按你的服务提供方填写" value="${esc(ai.model || '')}" autocomplete="off"></div></div>
        <p class="small" style="margin-top:8px">如果模型会先“思考”再回答（例如 deepseek-v4-pro），思考也占输出额度，回复会更慢。日常跟读、翻译和批改可优先选响应更快的模型（例如 deepseek-flash）；遇到额度用完或回复被截断的提示时，请重试或切换模型。</p>
        <div class="setting-block"><label class="field-label" for="ai-key">API 密钥 <span class="small" style="font-weight:400">${ai.has_key ? `（已保存，来源：${ai.key_source === 'environment' ? '环境变量' : '本机设置'}；留空表示不改）` : '（还没保存）'}</span></label><input class="input" id="ai-key" type="password" placeholder="${ai.has_key ? '已保存，不回显；留空不改' : '没有密钥的话，可先用不需要鉴权的本地服务'}" autocomplete="new-password"></div>
        <div class="row"><button class="btn orange" data-act="save-ai">保存本机设置</button><button class="btn secondary" data-act="test-ai" id="test-ai-btn">测试连接</button>${ai.has_key ? '<button class="btn danger small" data-act="clear-ai-key">清除已保存的密钥</button>' : ''}</div>
        <div class="row" style="margin-top:12px"><span class="badge ${ai.configured ? 'green' : ''}">${ai.configured ? '地址和模型已填写' : '尚未填写完整地址与模型'}</span><span class="badge ${ai.has_key ? 'green' : ''}">${ai.has_key ? '已有密钥' : '没有密钥'}</span>${ai.env_override ? '<span class="badge orange">部分设置由环境变量覆盖</span>' : ''}</div><p class="small" style="margin-top:8px">${esc(s.message || '')}</p>${s.test ? `<div class="feedback correct"><div class="feedback-title">✓ 连接成功</div><p>${esc(s.test)}</p></div>` : ''}${s.testError ? `<div class="hint-box" style="margin-top:9px">${esc(s.testError)}</div>` : ''}</div>
      ${aiUsageHtml(s)}
      <div class="card" style="margin-top:19px"><h2>我的学习怎么保存？</h2><div class="about-grid"><div class="about-item"><strong>进度保存在本机</strong>学习记录在应用目录的 <code>data</code> 文件夹。换电脑前，可以带上这个文件夹（里面有你的学习记录和资料索引）。</div><div class="about-item"><strong>原资料绝不改写</strong>只读打开你的资料来做检索；不移动、不改名、不覆盖。图片型扫描件不会被假装成可检索正文。</div><div class="about-item"><strong>中断了怎么继续？</strong>回到首页点今日学习；已经答过的题和提交过的作文都会保存。写作与翻译输入中的草稿也会自动保留在浏览器里。</div><div class="about-item"><strong>教学边界</strong>内容为原创起步短练（补充练习）。诊断与每次作答帮助你调整计划；不保证两个月达到完整考研水平，也不替代你的原书。</div></div></div>
      <p class="plan-note">程序与原创内容都在这个文件夹里，可离线启动本地服务；启动方式见文件夹里的使用说明。</p></div>`;
  }
  async function saveAI() {
    const s = state.settings; s.message = ''; s.test = ''; s.testError = '';
    const base_url = $('#ai-base')?.value.trim() || ''; const model = $('#ai-model')?.value.trim() || ''; const key = $('#ai-key')?.value.trim() || '';
    if (!base_url || !model) { toast('需要填写服务地址和模型名称，才能保存 AI 设置。', true); return; }
    try { const body = { base_url, model }; if (key) body.api_key = key; const res = await api('/api/settings/ai', { method: 'POST', body }); s.ai = res.ai; s.message = res.message; if ($('#ai-key')) $('#ai-key').value = ''; paintSettings(); await refreshAIStatusSilently(true); await refreshTopAI(true); } catch (error) { toast(error.message, true); }
  }
  async function testAI() {
    const s = state.settings; if (!s || s.testing) return; s.test = ''; s.testError = ''; s.testing = true; setButtonBusy('[data-act="test-ai"]', true, '正在测试连接…');
    try { const res = await api('/api/settings/ai/test', { method: 'POST', body: {} }); s.test = res.message || res.reply || '模型已回复，连接可用。'; s.ai = res.ai || res.config || s.ai; s.testing = false; paintSettings(); refreshTopAI(true); }
    catch (error) { s.testError = error.message; s.testing = false; try { const latest = await api('/api/settings/ai'); if (latest?.ai) s.ai = latest.ai; } catch (_err) {} paintSettings(); refreshTopAI(true); }
  }
  async function clearAIKey() {
    if (!confirm('清除应用里保存的 API 密钥？地址和模型会保留，环境变量密钥（如果设置过）仍会生效。')) return;
    try { const res = await api('/api/settings/ai/clear-key', { method: 'POST', body: {} }); state.settings.ai = res.ai; state.settings.message = res.message; state.settings.test = ''; state.settings.testError = ''; paintSettings(); refreshTopAI(true); } catch (error) { toast(error.message, true); }
  }
  async function savePaceSettings() {
    const s = state.settings; if (!s || s.savingPace) return;
    const level = Number($('#setting-pace')?.value); const daily = Number($('#setting-daily')?.value);
    const oldDaily = Number(s.learning?.daily_minutes || 0);
    const btn = $('[data-act="save-pace-settings"]'); s.savingPace = true; setButtonBusy(btn, true, '正在调整计划…');
    try {
      const paceRes = await api('/api/settings/pace', { method: 'POST', body: { level } });
      s.learning = paceRes.settings;
      if (daily && daily !== oldDaily) {
        const rebuild = await api('/api/plan/rebuild', { method: 'POST', body: { minutes: daily, track: s.learning.track_override || 'auto' } });
        s.learning = await api('/api/settings/learning');
        try { await api('/api/plan/today-target', { method: 'POST', body: { minutes: daily } }); } catch (_err) { /* no active day */ }
        s.message = rebuild.message || '每日上限已保存。';
      } else s.message = paceRes.message || '节奏已保存。';
      await refreshHome();
      s.ai = (await api('/api/settings/ai')).ai || s.ai;
      s.test = ''; s.testError = ''; s.savingPace = false; paintSettings(); toast('节奏与上限已保存，计划已按新设置调整。');
    } catch (error) { s.savingPace = false; toast(error.message || '设置没有保存成功。', true); try { await refreshSettingsData(); } catch (_err) {} paintSettings(); }
  }
  async function saveModuleSettings() {
    const s = state.settings; if (!s || s.savingModules) return;
    const minutes = {}; $$('[data-module-select]').forEach((select) => { minutes[select.dataset.moduleSelect] = Number(select.value); });
    const btn = $('[data-act="save-module-settings"]'); s.savingModules = true; setButtonBusy(btn, true, '正在保存时长…');
    try {
      const res = await api('/api/settings/modules', { method: 'POST', body: { minutes } });
      s.learning = res.settings; s.message = res.message; s.savingModules = false;
      if (state.home?.today) state.home.today = res.today; try { await refreshHome(); } catch (_err) {}
      paintSettings(); toast('每块时长已保存；已完成记录不变。');
    } catch (error) { s.savingModules = false; toast(error.message || '每块时长没有保存成功。', true); try { setButtonBusy(btn, false); } catch (_err) {} }
  }
  async function saveCountSettings() {
    const s = state.settings; if (!s || s.savingCounts) return;
    const counts = {};
    $$('[data-count-min]').forEach((select) => { const kind = select.dataset.countMin; counts[kind] = counts[kind] || {}; counts[kind].min = Number(select.value); });
    $$('[data-count-max]').forEach((select) => { const kind = select.dataset.countMax; counts[kind] = counts[kind] || {}; counts[kind].max = Number(select.value); });
    const btn = $('[data-act="save-count-settings"]'); s.savingCounts = true; setButtonBusy(btn, true, '正在调整…');
    try {
      const res = await api('/api/settings/counts', { method: 'POST', body: { counts } });
      s.learning = res.settings; s.message = res.message; s.savingCounts = false;
      if (state.home?.today) state.home.today = res.today; try { await refreshHome(); } catch (_err) {}
      paintSettings(); toast('每日数量范围已保存；计划已按新边界调整。');
    } catch (error) { s.savingCounts = false; toast(error.message || '数量范围没有保存成功。', true); try { setButtonBusy(btn, false); } catch (_err) {} }
  }
  async function refreshAIUsage() {
    const s = state.settings; if (!s || s.refreshingUsage) return; s.refreshingUsage = true;
    const btn = $('[data-act="refresh-ai-usage"]'); setButtonBusy(btn, true, '正在刷新…');
    try { await refreshSettingsData(true); } catch (error) { toast(error.message || '暂时没有刷新成功。', true); } finally { s.refreshingUsage = false; paintSettings(); }
  }
  async function refreshAIStatusSilently(force = false) {
    if (state.view !== 'settings' || !state.settings || document.visibilityState !== 'visible') return;
    try {
      const data = await api('/api/settings/ai' + (force ? '?refresh=1' : ''));
      if (state.view !== 'settings' || !state.settings) return;
      state.settings.ai = data.ai; state.settings.usage = data.usage; state.settings.balance = data.balance;
      const host = $('#ai-live-host'); if (host) host.innerHTML = aiConnectionHtml(data.ai || {});
    } catch (_error) { /* keep the last status visible; the next check can retry */ }
  }

  // 动作分发
  async function handleAction(el, event) {
    const act = el.dataset.act;
    if (['copy-card'].includes(act)) { const text = $('#card-text')?.textContent || ''; try { await navigator.clipboard.writeText(text); toast('学习进度卡已复制。'); } catch (_err) { const ta = document.createElement('textarea'); ta.value = text; document.body.appendChild(ta); ta.select(); try { document.execCommand('copy'); toast('学习进度卡已复制。'); } catch (e) { toast('复制没有成功，请手动选中卡片文字。', true); } ta.remove(); } return; }
    if (el.dataset.busy === '1') return;
    try {
      switch (act) {
        case 'begin-diag': case 'redo-diag': await beginDiagnosis(); break;
        case 'submit-diag': await submitDiagnosis(); break;
        case 'first-day': await go('today'); break;
        case 'start-block': await startBlock(el.dataset.id); break;
        case 'resume-block': await resumeCurrentBlock(); break;
        case 'finish-block': await finishBlock(); break;
        case 'rebuild-plan': await rebuildPlan(); break;
        case 'practice-tab': state.practiceTab = el.dataset.tab; await renderPractice(); break;
        case 'open-vocab': await openVocab(el.dataset.id, el.dataset.mode, false); break;
        case 'open-practice': await openPractice(el.dataset.kind, el.dataset.id); break;
        case 'vocab-mode': { const v = state.vocab; v.mode = el.dataset.mode; v.i = 0; v.feedback = null; v.revealed = false; v.finished = false; v.options = vocabOptions(v); v.session = { answered: 0, correct: 0 }; v.spoken = false; paintVocab(true); break; }
        case 'vocab-reveal': state.vocab.revealed = true; paintVocab(true); break;
        case 'vocab-choice': await submitVocab(el.dataset.word); break;
        case 'vocab-check': await submitVocab($('#vocab-answer')?.value.trim() || ''); break;
        case 'vocab-self': await submitVocab('', el.dataset.value); break;
        case 'vocab-retry': state.vocab.feedback = null; paintVocab(true); break;
        case 'vocab-next': { const v = state.vocab; v.feedback = null; v.revealed = false; v.spoken = false; if (v.i + 1 >= v.set.words.length) v.finished = true; else { v.i++; v.options = vocabOptions(v); } paintVocab(true); break; }
        case 'vocab-restart': { const v = state.vocab; v.i = 0; v.finished = false; v.feedback = null; v.revealed = false; v.session = { answered: 0, correct: 0 }; v.spoken = false; v.options = vocabOptions(v); paintVocab(true); break; }
        case 'speak-word': speakWord(el.dataset.word); break;
        case 'grammar-review-check': checkGrammarReview(); break;
        case 'grammar-review-retry': retryGrammarReview(); break;
        case 'grammar-submit': await submitGrammar(Number(el.dataset.index)); break;
        case 'grammar-retry': { const g = state.grammar; delete g.results[Number(el.dataset.index)]; paintGrammar(true, Number(el.dataset.index)); break; }
        case 'reading-submit': await submitReading(Number(el.dataset.index)); break;
        case 'reading-retry': retryReading(Number(el.dataset.index)); break;
        case 'reading-analyze': await loadReadingAnalyses(Number(el.dataset.index)); break;
        case 'cloze-submit': await submitCloze(); break;
        case 'cloze-retry': state.cloze.choices = {}; state.cloze.results = null; paintCloze(true); break;
        case 'token-add': { const t = state.translation; if (!t.used.includes(Number(el.dataset.idx))) t.used.push(Number(el.dataset.idx)); paintTranslation(true); break; }
        case 'token-remove': { const t = state.translation; t.used.splice(Number(el.dataset.pos), 1); paintTranslation(true); break; }
        case 'token-clear': state.translation.used = []; paintTranslation(true); break;
        case 'translation-hints': state.translation.showHints = !state.translation.showHints; paintTranslation(true); break;
        case 'translation-submit': await submitTranslation(); break;
        case 'translation-again': { const t = state.translation; const current = translationAnswer(); if (current) t.draft = current; t.feedback = null; t.ai = null; t.aiError = ''; t.aiBusy = false; paintTranslation(true); break; }
        case 'translation-near': await go('translation', { ref: el.dataset.ref }); break;
        case 'translation-ai': { const t = state.translation; if (t.aiBusy) return; t.aiBusy = true; t.aiError = ''; patchHTML('#translation-ai-action', translationAiAction(t)); patchHTML('#translation-ai-zone', translationAiZone(t)); try { t.ai = await api('/api/translate/ai', { method: 'POST', body: { id: t.item.id, answer: translationAnswer() } }); } catch (error) { t.aiError = error.message; } finally { t.aiBusy = false; } patchHTML('#translation-ai-action', translationAiAction(t)); patchHTML('#translation-ai-zone', translationAiZone(t)); break; }
        case 'writing-submit': await submitWriting(); break;
        case 'writing-again': { const w = state.writing; const current = $('#writing-answer')?.value || w.draft || ''; w.draft = current; w.result = null; w.aiError = ''; w.aiBusy = false; patchHTML('#writing-feedback-zone', ''); $('#writing-answer')?.focus(); break; }
        case 'writing-ai': { const w = state.writing; if (!w.result || w.aiBusy) return; w.aiBusy = true; w.aiError = ''; patchWritingAi(w); try { const res = await api(`/api/writing/${w.result.id}/ai`, { method: 'POST', body: {} }); w.result.ai = res.ai; } catch (error) { w.aiError = error.message; } finally { w.aiBusy = false; } patchWritingAi(w); break; }
        case 'mistake-check': await checkMistake(Number(el.dataset.id)); break;
        case 'mistake-retry': retryMistake(Number(el.dataset.id)); break;
        case 'review-word': await reviewWord(el.dataset.wordId); break;
        case 'review-refresh': await renderReview(); toast('已刷新到期列表。'); break;
        case 'start-index': await startIndex(); break;
        case 'mat-search': await searchMaterials(); break;
        case 'mat-explain': await explainMaterial(); break;
        case 'mat-refresh': { state.library = null; await renderLibrary(); toast('文件清单已刷新。'); break; }
        case 'copy-source': { const text = `《${el.dataset.file}》｜${el.dataset.locator}（仅作定位；EPUB 无固定页码，PDF 物理页不等于印刷页）`; try { await navigator.clipboard.writeText(text); toast('出处文字已复制。'); } catch (_err) { toast('复制没有成功，请手动记下出处。', true); } break; }
        case 'save-ai': await saveAI(); break;
        case 'test-ai': await testAI(); break;
        case 'clear-ai-key': await clearAIKey(); break;
        case 'save-pace-settings': await savePaceSettings(); break;
        case 'save-module-settings': await saveModuleSettings(); break;
        case 'save-count-settings': await saveCountSettings(); break;
        case 'refresh-ai-usage': await refreshAIUsage(); break;
        case 'ai-chat-toggle': await setChatOpen(!state.chat.open); break;
        case 'ai-chat-send': await askAI(); break;
        case 'ai-go-settings': await chatGoSettings(); break;
        case 'pause-study': {
          state.paused = !state.paused;
          if (state.paused) await flushTimer(true);
          state.lastTick = Date.now(); updatePauseButton();
          toast(state.paused ? '计时已暂停。休息好再点“继续学习”，不会丢进度。' : '计时继续，接着上次停下的地方。');
          break;
        }
        default: break;
      }
    } catch (error) { toast(error.message || '操作没有完成，请再试一次。', true); }
  }

  // 计时与启动
  async function flushTimer() {
    const seconds = Math.floor(state.timer); if (seconds < 1) return;
    const context = activeStudyContext(); if (!context) { state.timer = 0; return; }
    const amount = Math.min(3600, seconds); state.timer -= amount;
    try { await api('/api/time', { method: 'POST', body: { seconds: amount, block_id: context.block_id, kind: context.kind, day_no: context.day_no } }); } catch (_err) { state.timer += amount; }
  }
  async function sendRemainingTime() {
    const seconds = Math.floor(state.timer); const context = activeStudyContext();
    if (seconds < 1 || !context) return;
    const amount = Math.min(3600, seconds); state.timer -= amount;
    try {
      const response = await fetch('/api/time', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ seconds: amount, ...context }), keepalive: true });
      if (!response.ok) state.timer += amount;
    } catch (_err) { state.timer += amount; }
  }
  function bindGlobal() {
    $('#nav-list').innerHTML = NAV.map((n) => `<button class="nav-btn" data-nav="${n.id}" type="button"><span class="nav-icon">${n.icon}</span>${n.label}</button>`).join('');
    $('#mobile-nav').innerHTML = MOBILE.map((id) => { const n = NAV.find((x) => x.id === id); return `<button class="mob-btn" data-nav="${n.id}" type="button"><span class="mi">${n.icon}</span>${n.label.replace('学习', '').replace('与复习', '').replace('自由', '')}</button>`; }).join('');
    document.addEventListener('click', async (event) => {
      const nav = event.target.closest('[data-nav]'); if (nav) {
        event.preventDefault(); if (nav.dataset.nav === state.view && !state.heldBlock) return;
        // Navigation never grades, ticks off or discards the lesson in progress.
        // go() flushes the active seconds and suspends the block; completion
        // (finishBlock) is the only place that marks it done and refreshes home.
        try { await flushTimer(); } catch (_err) {}
        if (nav.dataset.nav === 'review' && state.currentBlock?.type !== 'review') state.review = null;
        if (nav.dataset.nav === 'plan' && state.currentBlock?.type !== 'plan') state.planData = null;
        if (nav.dataset.nav === 'settings') state.settings = null;
        if (nav.dataset.nav === 'today' && !state.currentBlock) { try { await refreshHome(); } catch (_err) {} }
        await go(nav.dataset.nav); return;
      }
      const action = event.target.closest('[data-act]'); if (action) { handleAction(action, event); }
    });
    document.addEventListener('input', (event) => { const key = event.target?.dataset?.draftKey; if (key) { writeDraft(key, event.target.value); if (state.translation) state.translation.draft = event.target.value; if (state.writing) state.writing.draft = event.target.value; } });
    document.addEventListener('keydown', (event) => { if (event.key === 'Enter' && event.target.id === 'ai-chat-input' && !event.shiftKey && !event.isComposing) { event.preventDefault(); askAI(); return; } if (event.key === 'Enter' && event.target.id === 'vocab-answer') { event.preventDefault(); const btn = $('[data-act="vocab-check"]'); if (btn) btn.click(); } if (event.key === 'Enter' && event.target.id === 'mat-query') { event.preventDefault(); const btn = $('[data-act="mat-search"]'); if (btn) btn.click(); } });
    document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'hidden') { if (state.timer >= 1 && activeStudyContext()) flushTimer(); } else { state.lastTick = Date.now(); } state.lastTick = Date.now(); });
    window.addEventListener('pagehide', () => { sendRemainingTime(); });
    setInterval(() => {
      const now = Date.now();
      if (document.visibilityState === 'visible' && !state.paused && activeStudyContext()) {
        const delta = Math.min(5, Math.max(0, (now - state.lastTick) / 1000)); state.timer += delta;
        if (state.timer >= 30) flushTimer();
      }
      state.lastTick = now;
    }, 1000);
    setInterval(() => { refreshTopAI(); if (state.view === 'settings') refreshAIStatusSilently(); }, 60000);
    document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'visible') { refreshTopAI(); if (state.view === 'settings') refreshAIStatusSilently(); } });
  }
  async function start() {
    bindGlobal(); loading('正在翻开今天这一页…');
    try {
      await Promise.all([refreshHome(), ensureCatalog()]); refreshTopAI();
      const saved = JSON.parse(sessionStorage.getItem('sanshi-active') || sessionStorage.getItem('shiji-active') || 'null');
      if (saved?.currentBlock) {
        const target = activeBlockTarget(saved.currentBlock);
        if (target) {
          state.currentBlock = { ...saved.currentBlock, ref: target.params.ref || saved.currentBlock.ref, mode: target.params.mode || saved.currentBlock.mode };
          state.paused = true; state.lastTick = Date.now(); saveActive();
          await go(target.view, target.params);
          return;
        }
      }
      if (saved?.heldBlock) {
        state.heldBlock = saved.heldBlock;
        const target = activeBlockTarget(saved.heldBlock);
        if (saved.view && saved.view !== 'today' && saved.view !== target?.view) { await go(saved.view, saved.params || {}); return; }
      }
      await go('today');
    }
    catch (error) { viewError(error); }
  }
  // Small integration surface for optional growth modules. Study views and all
  // local grading stay untouched; growth views are rendered by growth.js.
  window.Sanshi = { api, go, toast, esc, state, refreshTopAI, viewError };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start); else start();
})();
