/* 蓝图 · 大作业设计工作台 —— 前端逻辑 */
'use strict';

const $ = (id) => document.getElementById(id);

const SECTION_HINT = {
  demand: '写清楚：给谁用、在什么场景、解决什么麻烦、现在是怎么凑合解决的。',
  scope: '写清楚：这次做什么、明确不做什么、为什么不做。',
  structure: '写清楚：分成哪几个模块，每个模块有哪些功能，模块之间怎么配合。',
  ux: '写清楚：有哪些界面、怎么跳转、空状态和错误提示放在哪里。',
  data: '写清楚：有哪几张表、字段是什么、数据怎么读写。',
  ai_flow: '写清楚：哪个环节用 AI、输入输出是什么、失败了怎么办、什么时候结束。',
  stack: '写清楚：用什么技术、为什么选它、备选方案是什么。',
  plan: '写清楚：三轮迭代各自的目标，以及怎么验证这一轮做成了。',
};

const PLACEHOLDER = {
  demand: '例：给每周要交三份作业的大二学生用。周五晚上发现两个截止日期撞在一起，现在只能靠手机备忘录猜。',
  scope: '例：这次做录入、检索、提醒三块。不做社交分享，不做多端同步。',
  structure: '例：一、录入模块：拍照或手填，保存到本地库。二、检索模块：按课程与截止时间排序。',
  ux: '例：共四个界面：列表、详情、编辑、设置。列表为空时显示引导。',
  data: '例：三张表：tasks、courses、reminders。tasks 通过 course_id 关联 courses。',
  ai_flow: '例：用户点“拆解任务”时调用模型，返回子任务列表；超过 20 秒算失败，提示重试。',
  stack: '例：Python + PyWebView + SQLite。不用 Electron 是因为打包体积太大。',
  plan: '例：R1 跑通增删改查；R2 接入 AI；R3 导出与打包。',
};

let API = null;
const state = {
  projects: [],
  current: null,
  activeKey: null,
  dirty: null,
  timer: null,
  templateId: 0,
};

/* ---------------- 基础工具 ---------------- */
function esc(s) {
  return String(s == null ? '' : s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
}

async function call(name, ...args) {
  if (!API) throw new Error('后端尚未就绪');
  const res = await API[name](...args);
  if (!res || res.ok !== true) {
    const err = new Error((res && res.error) || '调用失败');
    err.code = (res && res.code) || 'ERR';
    throw err;
  }
  return res.data;
}

let toastTimer = null;
function toast(msg, bad) {
  const el = $('toast');
  el.textContent = msg;
  el.className = 'toast' + (bad ? ' bad' : '');
  el.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { el.hidden = true; }, 2200);
}

function confirmBox(title, text, okText) {
  // 已有一个确认框在等结果时直接拒绝，避免覆盖 mOk.onclick 让上一次 await 永久挂起
  if (!$('modal').hidden) return Promise.resolve(false);
  $('mInput').hidden = true;
  $('mInput').value = '';
  return new Promise((resolve) => {
    $('mTitle').textContent = title;
    $('mText').textContent = text;
    $('mOk').textContent = okText || '删除';
    $('modal').hidden = false;
    const done = (v) => {
      $('modal').hidden = true;
      $('mOk').onclick = null;
      $('mCancel').onclick = null;
      resolve(v);
    };
    $('mOk').onclick = () => done(true);
    $('mCancel').onclick = () => done(false);
  });
}

function inputBox(title, initial, okText) {
  // 带输入框的对话框（重命名用），同样加并发保护
  if (!$('modal').hidden) return Promise.resolve(null);
  $('mInput').hidden = false;
  $('mInput').value = initial || '';
  return new Promise((resolve) => {
    $('mTitle').textContent = title;
    $('mText').textContent = '';
    $('mOk').textContent = okText || '确定';
    $('modal').hidden = false;
    const done = (v) => {
      $('modal').hidden = true;
      $('mOk').onclick = null;
      $('mCancel').onclick = null;
      $('mInput').hidden = true;
      resolve(v);
    };
    $('mOk').onclick = () => done($('mInput').value.trim());
    $('mCancel').onclick = () => done(null);
    setTimeout(() => {
      $('mInput').focus();
      $('mInput').select();
    }, 60);
  });
}

function showView(name) {
  document.querySelectorAll('.view').forEach((v) => v.classList.remove('on'));
  $('view-' + name).classList.add('on');
  document.querySelectorAll('#railNav a').forEach((a) => {
    a.classList.toggle('on', a.dataset.view === name);
  });
}

/* ---------------- 项目库 ---------------- */
async function loadProjects(keyword) {
  try {
    state.projects = await call('list_projects', keyword || '');
    renderProjects(keyword);
  } catch (e) {
    toast(e.message, true);
    renderListError(keyword, e);
  }
}

/* 列表加载失败时留一个常驻错误块，重试直接再拉一次，不要只靠 toast */
function renderListError(keyword, e) {
  const box = $('projList');
  box.innerHTML = '';
  $('listEmpty').hidden = true;
  $('searchEmpty').hidden = true;
  const wrap = document.createElement('div');
  wrap.className = 'empty';
  const big = document.createElement('div');
  big.className = 'big';
  big.textContent = '项目库加载失败';
  const sub = document.createElement('div');
  sub.className = 'sub';
  sub.textContent = (e && e.message) || '后端没有返回数据';
  const retry = document.createElement('button');
  retry.className = 'btn ghost';
  retry.textContent = '重试';
  retry.onclick = () => loadProjects(keyword);
  wrap.appendChild(big);
  wrap.appendChild(sub);
  wrap.appendChild(retry);
  box.appendChild(wrap);
}

function renderProjects(keyword) {
  const box = $('projList');
  const hasKw = !!(keyword && keyword.trim());
  box.innerHTML = '';

  if (!state.projects.length) {
    $('listEmpty').hidden = hasKw;
    $('searchEmpty').hidden = !hasKw;
    return;
  }
  $('listEmpty').hidden = true;
  $('searchEmpty').hidden = true;

  state.projects.forEach((p) => {
    const row = document.createElement('div');
    row.className = 'prow' + (p.is_sample ? ' sample' : '');
    row.innerHTML =
      '<div><div class="pn">' + esc(p.name) +
      (p.is_sample ? ' <span class="sbadge">示例</span>' : '') + '</div>' +
      '<div class="pm">更新 ' + esc(p.updated_at) + ' · ' + p.done + '/' + p.total + '</div></div>' +
      '<div class="pill">' + p.done + '/' + p.total + '</div>' +
      (p.is_sample ? '<button class="tpl">以它为模板</button>' : '') +
      '<button class="go">打开</button>' +
      '<button class="rn">重命名</button>' +
      '<button class="del">删除</button>';
    row.querySelector('.go').onclick = () => openProject(p.id);
    row.querySelector('.rn').onclick = async () => {
      const name = await inputBox('重命名项目', p.name, '保存');
      if (name === null) return; // 取消
      if (!name) { toast('名字不能为空', true); return; }
      try {
        await call('rename_project', p.id, name);
        toast('已重命名');
        loadProjects($('search').value);
      } catch (e) { toast(e.message, true); }
    };
    if (p.is_sample) {
      row.querySelector('.tpl').onclick = () => openNew(p);
    }
    row.querySelector('.del').onclick = async () => {
      const yes = await confirmBox('删除项目', '「' + p.name + '」及其所有设计内容会被删除，无法恢复。');
      if (!yes) return;
      try {
        await call('delete_project', p.id);
        toast('已删除');
        loadProjects($('search').value);
      } catch (e) { toast(e.message, true); }
    };
    box.appendChild(row);
  });
}

/* ---------------- 新建 ---------------- */
function openNew(tpl) {
  $('newName').value = '';
  $('newErr').textContent = '';
  if (tpl) {
    state.templateId = tpl.id;
    $('newOneLiner').value = tpl.one_liner || '';
    $('tplName').textContent = tpl.name;
    $('tplBar').hidden = false;
    $('newName').value = '';
  } else {
    state.templateId = 0;
    $('newOneLiner').value = '';
    $('tplBar').hidden = true;
  }
  showView('new');
  setTimeout(() => $('newName').focus(), 60);
}

async function createProject() {
  const name = $('newName').value.trim();
  if (!name) {
    $('newErr').textContent = '先给项目起个名字';
    $('newName').focus();
    return;
  }
  $('btnCreate').disabled = true;
  try {
    const p = await call('create_project', name, $('newOneLiner').value.trim(), state.templateId || 0);
    toast(state.templateId ? '已按模板创建，八栏已填好，改成你的内容' : '项目已创建');
    state.templateId = 0;
    await openProject(p.id);
  } catch (e) {
    $('newErr').textContent = e.message;
  } finally {
    $('btnCreate').disabled = false;
  }
}

/* ---------------- 工作台 ---------------- */
async function openProject(id) {
  try {
    const p = await call('get_project', id);
    state.current = p;
    state.activeKey = p.sections[0].key;
    // 先对齐第一栏的已存内容，避免 selectSection 里的 flushSave 把空白当成脏数据写库
    state.dirty = p.sections[0].content || '';
    renderSections();
    selectSection(state.activeKey);
    $('workTitle').textContent = p.name;
    $('workKicker').textContent = 'PROJECT · ' + p.done + '/' + p.total;
    $('workPct').textContent = p.done + ' / ' + p.total;
    $('workErr').hidden = true;
    $('editor').hidden = false;
    showView('work');
    $('aiPanel').hidden = true;
    ai.status = null; ai.question = null; ai.error = null; ai.wording = '';
  } catch (e) {
    toast(e.message, true);
    showWorkError(e);
  }
}

/* 详情打不开时给一个常驻块，带返回项目库入口，不要停在空白工作台 */
function showWorkError(e) {
  const box = $('workErr');
  box.innerHTML = '';
  state.current = null;   // 清掉旧项目，避免后续 flushSave 写回上一个项目
  const big = document.createElement('div');
  big.className = 'big';
  big.textContent = '项目打不开';
  const sub = document.createElement('div');
  sub.className = 'sub';
  sub.textContent = (e && e.message) || '后端没有返回数据';
  const back = document.createElement('button');
  back.className = 'btn ghost';
  back.textContent = '返回项目库';
  back.onclick = () => { showView('list'); loadProjects($('search').value); };
  box.appendChild(big);
  box.appendChild(sub);
  box.appendChild(back);
  box.hidden = false;
  $('editor').hidden = true;
  $('workTitle').textContent = '项目库';
  $('workKicker').textContent = 'PROJECT';
  $('saveState').textContent = '';
  showView('work');
}

function renderSections() {
  const nav = $('sectionNav');
  nav.innerHTML = '';
  state.current.sections.forEach((s) => {
    const a = document.createElement('a');
    a.href = '#';
    a.dataset.key = s.key;
    a.innerHTML = '<span class="n">' + esc(s.no) + '</span>' + esc(s.title) +
      ((s.content || '').trim() ? '<span class="tick">✓</span>' : '');
    a.onclick = (ev) => { ev.preventDefault(); selectSection(s.key); };
    nav.appendChild(a);
  });
}

function selectSection(key) {
  flushSave();
  state.activeKey = key;
  const s = state.current.sections.find((x) => x.key === key);
  if (!s) return;
  document.querySelectorAll('#sectionNav a').forEach((a) => {
    a.classList.toggle('on', a.dataset.key === key);
  });
  $('secNo').textContent = s.no;
  $('secTitle').textContent = s.title;
  $('editor').value = s.content || '';
  $('editor').placeholder = PLACEHOLDER[key] || '';
  $('secHint').textContent = SECTION_HINT[key] || '';
  $('saveState').textContent = s.content ? '已保存' : '未填写';
  state.dirty = s.content || '';
}

function onEditorInput() {
  const s = state.current.sections.find((x) => x.key === state.activeKey);
  if (!s) return;
  s.content = $('editor').value;
  $('saveState').textContent = '输入中…';
  clearTimeout(state.timer);
  state.timer = setTimeout(flushSave, 700);
}

async function flushSave(force) {
  clearTimeout(state.timer);
  state.timer = null;
  if (!state.current) return;
  const s = state.current.sections.find((x) => x.key === state.activeKey);
  if (!s) return;
  const content = s.content || '';
  if (!force && content === state.dirty) return;
  const pid = state.current.id;
  try {
    const r = await call('save_section', pid, s.key, content);
    s.savedAt = r.saved_at;
    // 等待期间可能已切栏或切项目，串位时只更新数据，不写 DOM
    if (!state.current || state.current.id !== pid) return;
    state.current.done = r.done;
    if (state.activeKey !== s.key) return;
    state.dirty = content;
    $('saveState').textContent = '已保存 ' + (r.saved_at || '');
    $('workPct').textContent = r.done + ' / ' + r.total;
    $('workKicker').textContent = 'PROJECT · ' + r.done + '/' + r.total;
    renderSections();
    document.querySelectorAll('#sectionNav a').forEach((a) => {
      a.classList.toggle('on', a.dataset.key === state.activeKey);
    });
  } catch (e) {
    toast(e.message, true);
    if (!state.current || state.current.id !== pid || state.activeKey !== s.key) return;
    $('saveState').textContent = '保存失败';
  }
}

async function clearSection() {
  const s = state.current.sections.find((x) => x.key === state.activeKey);
  if (!s) return;
  if (!(s.content || '').trim()) { toast('这一栏本来就是空的'); return; }
  const yes = await confirmBox(
    '清空「' + s.title + '」',
    '这一栏的文字会全部删掉，只能靠你自己重新写，确定清空吗？',
    '清空'
  );
  if (!yes) return;
  try {
    const r = await call('clear_section', state.current.id, s.key);
    s.content = '';
    state.dirty = '';
    $('editor').value = '';
    $('saveState').textContent = '已清空';
    state.current.done = r.done;
    $('workPct').textContent = r.done + ' / ' + r.total;
    $('workKicker').textContent = 'PROJECT · ' + r.done + '/' + r.total;
    renderSections();
    document.querySelectorAll('#sectionNav a').forEach((a) => {
      a.classList.toggle('on', a.dataset.key === state.activeKey);
    });
    toast('已清空这一栏');
  } catch (e) { toast(e.message, true); }
}

/* ---------------- 迭代记录 ---------------- */
async function openIter() {
  flushSave();
  try {
    const p = await call('get_project', state.current.id);
    state.current = p;
    renderIter();
    showView('iter');
  } catch (e) { toast(e.message, true); }
}

function renderIter() {
  const list = $('iterList');
  list.innerHTML = '';
  const items = state.current.iterations || [];
  $('iterEmpty').hidden = items.length > 0;
  items.forEach((it) => {
    const el = document.createElement('div');
    el.className = 'item';
    el.innerHTML =
      '<div class="dot"></div>' +
      '<div style="flex:1"><h4>R' + it.round_no + ' · ' + esc(it.goal || '未命名') + '</h4>' +
      '<p>改动：' + esc(it.change || '—') + '<br>依据：' + esc(it.evidence || '—') +
      (it.effect ? '<br>效果：' + esc(it.effect) : '') + '</p></div>' +
      '<button class="rm">删除</button>';
    el.querySelector('.rm').onclick = async () => {
      const yes = await confirmBox('删除这一轮', '第 ' + it.round_no + ' 轮记录会被删除。');
      if (!yes) return;
      try {
        await call('delete_iteration', it.id);
        await openIter();
        toast('已删除');
      } catch (e) { toast(e.message, true); }
    };
    list.appendChild(el);
  });
}

async function addIter() {
  if (!state.current) return;
  const goal = $('itGoal').value.trim();
  const change = $('itChange').value.trim();
  const evidence = $('itEvidence').value.trim();
  const effect = $('itEffect').value.trim();
  if (!goal) {
    toast('先把这一轮的目标写上', true);
    $('itGoal').focus();
    return;
  }
  try {
    await call('add_iteration', state.current.id, goal, change, evidence, effect);
    $('itGoal').value = '';
    $('itChange').value = '';
    $('itEvidence').value = '';
    $('itEffect').value = '';
    await openIter();
    toast('已记录一轮');
  } catch (e) { toast(e.message, true); }
}

/* ---------------- 设置 ---------------- */
async function loadSettings() {
  try {
    const s = await call('get_settings');
    $('setKey').value = s.api_key || '';
    $('setModel').value = s.model || '';
    $('setBase').value = s.base_url || '';
    $('setDir').value = s.export_dir || '';
  } catch (e) { toast(e.message, true); }
}

async function saveSettings() {
  const pairs = [
    ['api_key', $('setKey').value.trim()],
    ['model', $('setModel').value.trim()],
    ['base_url', $('setBase').value.trim()],
    ['export_dir', $('setDir').value.trim()],
  ];
  try {
    for (const [k, v] of pairs) await call('set_setting', k, v);
    $('setMsg').textContent = '';
    toast('设置已保存');
  } catch (e) {
    $('setMsg').textContent = e.message;
  }
}

/* ---------------- AI 共创 ---------------- */
const ai = { status: null, question: null, busy: false, error: null, wording: '' };

function aiErrText(e) {
  if (!e) return '';
  if (e.code === 'NO_KEY') return '还没有配置 API Key，AI 功能暂不可用。你可以手动填写八项设计。';
  if (e.code === 'BUSY') return '模型访问量过大，稍后再试。已保留你输入的内容。';
  if (e.code === 'TIMEOUT') return '请求超时，已保留你输入的内容，可重试或改用手动填写。';
  if (e.code === 'NETWORK') return '网络连接失败，已保留你输入的内容，可重试或改用手动填写。';
  if (e.code === 'AUTH') return 'API Key 无效或没有该模型权限，请到设置里检查。';
  return e.message || '调用失败';
}

async function openAi() {
  $('aiPanel').hidden = false;
  ai.busy = true; ai.error = null; renderAi();
  try {
    ai.status = await call('ai_status', state.current.id);
    if (!ai.status.configured) {
      ai.question = null;
    } else {
      const q = await call('ai_question', state.current.id);
      ai.question = q.done ? null : q;
      ai.status.done = !!q.done;
      if (typeof q.answered === 'number') ai.status.answered = q.answered;
    }
  } catch (e) {
    ai.error = e;
  }
  ai.busy = false;
  renderAi();
}

function renderAi() {
  const box = $('aiBody');
  box.innerHTML = '';

  if (ai.busy) {
    box.innerHTML = '<div class="spin">处理中…</div>';
    return;
  }

  if (ai.error) {
    const w = document.createElement('div');
    w.className = 'ai-warn';
    w.textContent = aiErrText(ai.error);
    box.appendChild(w);
    const acts = document.createElement('div');
    acts.className = 'ai-acts';
    const retry = document.createElement('button');
    retry.className = 'btn';
    retry.textContent = '重试';
    retry.onclick = () => openAi();
    acts.appendChild(retry);
    if (ai.error.code === 'NO_KEY' || ai.error.code === 'AUTH') {
      const go = document.createElement('button');
      go.className = 'btn ghost';
      go.textContent = '去设置';
      go.onclick = () => { loadSettings(); showView('settings'); };
      acts.appendChild(go);
    }
    box.appendChild(acts);
    return;
  }

  if (!ai.status || !ai.status.configured) {
    const w = document.createElement('div');
    w.className = 'ai-warn';
    w.textContent = '还没有配置 API Key，AI 功能暂不可用。填好 Key 后回来，追问和起草都能用。';
    box.appendChild(w);
    const go = document.createElement('button');
    go.className = 'btn';
    go.textContent = '去设置';
    go.onclick = () => { loadSettings(); showView('settings'); };
    box.appendChild(go);
    return;
  }

  if (ai.status.done) {
    const d = document.createElement('div');
    d.className = 'ai-done';
    d.textContent = '已完成 ' + (ai.status.answered || 0) + ' 问，信息够了。' +
      '可以点上方「让 AI 起草这一栏」，也可以继续手动写。';
    box.appendChild(d);

    const draft = document.createElement('button');
    draft.className = 'btn';
    draft.textContent = '起草当前栏';
    draft.onclick = draftCurrent;
    box.appendChild(draft);

    const again = document.createElement('button');
    again.className = 'btn ghost';
    again.textContent = '重新追问';
    again.onclick = async () => {
      try {
        await call('ai_reset', state.current.id);
        await openAi();
        toast('已清空追问记录');
      } catch (e) { toast(aiErrText(e), true); }
    };
    box.appendChild(again);

    const note = document.createElement('div');
    note.className = 'ai-note';
    note.textContent = 'AI 只是起草，正文永远可以手动修改。';
    box.appendChild(note);
    return;
  }

  if (ai.question) {
    const step = document.createElement('div');
    step.className = 'ai-step';
    const idx = (ai.question.index || 0) + 1;
    step.textContent = '第 ' + idx + ' 问 · 最多 ' + (ai.question.total || 5) + ' 问';
    box.appendChild(step);

    if (ai.question.adaptive) {
      const tag = document.createElement('div');
      tag.className = 'ai-adapt';
      tag.textContent = '前面三问固定，这一问是 AI 读完你的回答后判断还缺的';
      box.appendChild(tag);
    }

    const q = document.createElement('div');
    q.className = 'ai-q';
    q.textContent = ai.question.text;
    box.appendChild(q);

    const ta = document.createElement('textarea');
    ta.className = 'ai-ta';
    ta.id = 'aiAnswer';
    ta.value = ai.wording || '';
    ta.placeholder = '用你自己的话回答，越具体越好';
    ta.oninput = () => { ai.wording = ta.value; };
    box.appendChild(ta);

    const acts = document.createElement('div');
    acts.className = 'ai-acts';
    const ok = document.createElement('button');
    ok.className = 'btn';
    ok.textContent = '回答';
    ok.onclick = () => submitAnswer(false);
    const skip = document.createElement('button');
    skip.className = 'btn ghost';
    skip.textContent = '跳过';
    skip.onclick = () => submitAnswer(true);
    acts.appendChild(ok);
    acts.appendChild(skip);
    box.appendChild(acts);

    const note = document.createElement('div');
    note.className = 'ai-note';
    note.textContent = '断网或额度不足时会停在这里并提示，不会丢掉已填内容。';
    box.appendChild(note);
  }
}

async function submitAnswer(skip) {
  const text = skip ? '（跳过）' : ($('aiAnswer') ? $('aiAnswer').value : '');
  if (!skip && !text.trim()) { toast('先写一句回答，或点跳过', true); return; }
  // 请求前先留住用户原文，不要在请求发出前就清空
  const keep = skip ? '' : text;
  ai.wording = keep;
  ai.busy = true; renderAi();
  try {
    const q = await call('ai_answer', state.current.id, text);
    ai.wording = '';
    ai.status.answered = q.answered != null ? q.answered : (ai.status.answered || 0) + 1;
    if (q.done) {
      ai.status.done = true;
      ai.question = null;
      toast('追问结束，可以让 AI 起草了');
    } else {
      ai.question = q;
    }
  } catch (e) {
    ai.error = e;
    ai.wording = keep;  // 失败时把用户原文放回输入框，和提示里的「已保留」对齐
  }
  ai.busy = false;
  renderAi();
}

async function draftCurrent() {
  if (ai.busy) return;          // 防连点：同时只跑一次起草
  if (!state.current) return;
  const key = state.activeKey;
  const pid = state.current.id;
  ai.busy = true; ai.error = null; renderAi();
  $('btnDraft').disabled = true;
  $('saveState').textContent = 'AI 起草中…';
  const stale = () => !state.current || state.current.id !== pid || state.activeKey !== key;
  try {
    const r = await call('ai_draft', pid, key);
    if (stale()) {
      toast('已切换栏目，本次起草结果未写入');
      return;
    }
    const sec = state.current.sections.find((x) => x.key === key);
    if (!sec) {
      toast('已切换栏目，本次起草结果未写入');
      return;
    }
    sec.content = r.content;
    state.dirty = r.content;
    $('editor').value = r.content;
    $('saveState').textContent = 'AI 已起草';
    const p = await call('get_project', pid);
    if (stale()) {
      toast('已切换栏目，本次起草结果未写入');
      return;
    }
    state.current.done = p.done;
    $('workPct').textContent = p.done + ' / ' + p.total;
    $('workKicker').textContent = 'PROJECT · ' + p.done + '/' + p.total;
    renderSections();
    document.querySelectorAll('#sectionNav a').forEach((a) => {
      a.classList.toggle('on', a.dataset.key === state.activeKey);
    });
    toast('已起草，可直接修改');
  } catch (e) {
    ai.error = e;
    if (!stale()) $('saveState').textContent = '起草失败';
    toast(aiErrText(e), true);
  } finally {
    ai.busy = false;
    $('btnDraft').disabled = false;
    renderAi();
  }
}

/* ---------------- 设计体检 ---------------- */
const rv = { data: null, busy: false };
const KIND_TEXT = { conflict: '矛盾', gap: '缺口', advice: '建议' };

async function openReview() {
  flushSave();
  showView('review');
  $('rvWarn').hidden = true;
  try {
    const d = await call('review_get', state.current.id);
    renderReview(d);
  } catch (e) {
    toast(e.message, true);
  }
}

async function runReview() {
  if (rv.busy) return;
  rv.busy = true;
  $('btnReviewRun').disabled = true;
  $('btnReviewRun').textContent = '体检中…';
  $('rvWarn').hidden = true;
  try {
    const d = await call('review_run', state.current.id);
    renderReview(d);
    const n = (d.items || []).length;
    toast(n ? ('体检完成，发现 ' + n + ' 处问题') : '体检完成，没有发现问题', false);
  } catch (e) {
    $('rvWarn').hidden = false;
    $('rvWarn').textContent = aiErrText(e);
    toast(aiErrText(e), true);
  }
  $('btnReviewRun').disabled = false;
  $('btnReviewRun').textContent = '重新体检';
  rv.busy = false;
}

function renderReview(d) {
  rv.data = d;
  const list = $('rvList');
  list.innerHTML = '';

  if (!d || !d.exists) {
    $('rvVerdict').textContent = '还没有体检过';
    $('rvStat').textContent = '—';
    $('rvTime').textContent = '';
    $('rvEmpty').hidden = false;
    $('rvClean').hidden = true;
    return;
  }
  $('rvEmpty').hidden = true;

  $('rvVerdict').textContent = d.verdict || '—';
  const items = d.items || [];
  const conflicts = items.filter((i) => i.kind === 'conflict').length;
  const gaps = items.filter((i) => i.kind === 'gap').length;
  const advices = items.filter((i) => i.kind === 'advice').length;
  $('rvStat').textContent = '矛盾 ' + conflicts + ' · 缺口 ' + gaps + ' · 建议 ' + advices;
  $('rvTime').textContent = (d.scope === 'ai' ? '含语义层 · ' : '仅规则层 · ') + (d.created_at || '');

  if (d.error) {
    $('rvWarn').hidden = false;
    $('rvWarn').textContent = d.error.message || aiErrText(d.error);
  }

  $('rvClean').hidden = items.length > 0;
  const cleanSub = $('rvClean').querySelector('.sub');
  if (cleanSub) {
    cleanSub.textContent = d.scope === 'ai'
      ? '八栏结构完整，跨栏也没找到矛盾。导出前再人工读一遍。'
      : '规则层没发现问题，但语义层这次没跑，跨栏矛盾可能漏检。';
  }

  items.forEach((it) => {
    const el = document.createElement('div');
    el.className = 'rvi k-' + it.kind + (it.applied ? ' applied' : '');
    el.innerHTML =
      '<div class="rvi-top">' +
        '<span class="kchip">' + (KIND_TEXT[it.kind] || '建议') + '</span>' +
        '<span class="rvi-sec">' + esc(sectionLabel(it.section_key)) + '</span>' +
      '</div>' +
      '<div class="rvi-title">' + esc(it.title) + '</div>' +
      '<div class="rvi-detail">' + esc(it.detail) + '</div>' +
      (it.patch ? '<pre class="rvi-patch">' + esc(it.patch) + '</pre>' : '');

    const foot = document.createElement('div');
    foot.className = 'rvi-foot';
    if (it.applied) {
      foot.innerHTML = '<span class="rvi-done">已采纳</span>';
    } else if (it.patch && it.section_key) {
      const btn = document.createElement('button');
      btn.className = 'btn ghost mini';
      btn.textContent = '采纳并写入';
      btn.onclick = () => adoptReview(it, el, btn);
      foot.appendChild(btn);
    } else {
      foot.innerHTML = '<span class="rvi-manual">需要你自己改这一栏</span>';
    }
    el.appendChild(foot);
    list.appendChild(el);
  });
}

function sectionLabel(key) {
  if (!key) return '整体';
  const s = (state.current.sections || []).find((x) => x.key === key);
  return s ? (s.no + ' ' + s.title) : key;
}

async function adoptReview(it, el, btn) {
  btn.disabled = true;
  btn.textContent = '写入中…';
  try {
    const r = await call('review_apply', state.current.id, it.id);
    it.applied = 1;
    const sec = state.current.sections.find((x) => x.key === r.section_key);
    if (sec) sec.content = r.content;
    state.current.done = r.done;
    $('workPct').textContent = r.done + ' / ' + r.total;
    $('workKicker').textContent = 'PROJECT · ' + r.done + '/' + r.total;
    if (state.activeKey === r.section_key) {
      $('editor').value = r.content;
      state.dirty = r.content;
      $('saveState').textContent = '已保存 ' + (r.saved_at || '');
    }
    renderSections();
    el.classList.add('applied');
    el.querySelector('.rvi-foot').innerHTML = '<span class="rvi-done">已采纳，已写入「' + esc(r.section_title) + '」</span>';
    toast('已写入「' + r.section_title + '」');
  } catch (e) {
    btn.disabled = false;
    btn.textContent = '采纳并写入';
    toast(aiErrText(e), true);
  }
}

/* ---------------- 关于 ---------------- */
async function openAbout() {
  try {
    const d = await call('app_info');
    $('abVer').textContent = d.version + '（' + d.stage + '）';
    $('abMode').textContent = d.frozen ? '打包 exe 运行' : '源码运行（python app.py）';
    $('abOs').textContent = d.os;
    $('abPy').textContent = d.python;
    $('abMachine').textContent = d.machine + ' / ' + d.user;
    $('abData').textContent = d.data_dir;
    $('abDb').textContent = d.db_path;
    $('abTables').textContent = (d.tables || []).length + ' 张：' + (d.tables || []).join('、');

    const tb = $('abStarts');
    tb.innerHTML = '';
    const rows = d.starts || [];
    $('abStartsEmpty').hidden = rows.length > 0;
    rows.forEach((r) => {
      const tr = document.createElement('tr');
      tr.innerHTML =
        '<td class="mono">' + esc(r.created_at) + '</td>' +
        '<td>' + esc(r.machine) + '</td>' +
        '<td>' + esc(r.user_name) + '</td>' +
        '<td class="mono">v' + esc(r.version) + '</td>' +
        '<td>' + (r.fresh ? '<span class="fresh">首次启动</span>' : '再次启动') + '</td>';
      tb.appendChild(tr);
    });
  } catch (e) {
    toast(e.message, true);
  }
}

async function exportInstallRecord() {
  const btn = $('btnInstallRecord');
  btn.disabled = true;
  btn.textContent = '生成中…';
  try {
    const r = await call('export_install_record');
    toast('已生成：' + r.path);
  } catch (e) {
    toast(e.message, true);
  }
  btn.disabled = false;
  btn.textContent = '导出安装验证记录';
}

/* ---------------- 导出与自检 ---------------- */
const exp = { fmt: 'docx', dirLoaded: false };

function setFmt(fmt) {
  exp.fmt = fmt;
  document.querySelectorAll('.fmt').forEach((b) => {
    b.classList.toggle('active', b.dataset.fmt === fmt);
  });
}

async function loadChecks() {
  const d = await call('selfcheck_get', state.current.id);
  exp.data = d;
  const box = $('checkList');
  box.innerHTML = '';
  $('checkScore').textContent = d.passed + ' / ' + d.total;

  const hint = $('genHint');
  const state2 = $('genState');
  const btn = $('btnGenChecks');
  if (d.generated) {
    hint.textContent = '下面的检查项是 AI 照你这个方案出的，换个方案会是另一套。';
    state2.textContent = '检查项已按方案生成，点右下角可以重新生成。';
    btn.textContent = '重新生成';
  } else {
    hint.textContent = '现在是一套通用检查项。点右下角生成，AI 会换成只针对你这个方案的检查项。';
    state2.textContent = '';
    btn.textContent = '按方案生成检查项';
  }

  d.items.forEach((it) => {
    const row = document.createElement('label');
    row.className = 'ck' + (it.done ? ' on' : '');
    const cb = document.createElement('input');
    cb.type = 'checkbox';
    cb.checked = it.done;
    cb.disabled = it.auto;
    cb.onchange = async () => {
      try {
        await call('selfcheck_set', state.current.id, it.key, cb.checked);
        await loadChecks();
      } catch (e) {
        cb.checked = !cb.checked;
        toast(e.message, true);
      }
    };
    const tx = document.createElement('span');
    tx.className = 'tx';
    tx.textContent = it.text;
    const tag = document.createElement('span');
    tag.className = 'tag' + (it.auto ? ' auto' : '');
    tag.textContent = it.auto ? '自动' : '手动';
    row.appendChild(cb);
    row.appendChild(tx);
    row.appendChild(tag);
    box.appendChild(row);
  });
}

async function generateChecks() {
  const btn = $('btnGenChecks');
  const old = btn.textContent;
  btn.disabled = true;
  btn.textContent = '生成中…';
  try {
    await call('selfcheck_generate', state.current.id);
    await loadChecks();
    toast('检查项已按方案生成');
  } catch (e) {
    toast(e.message, true);
  }
  btn.disabled = false;
  btn.textContent = old;
}

async function openExport() {
  $('expMsg').textContent = '';
  $('expMsg').className = '';
  showView('export');
  try {
    // 每次打开都回读设置里的导出目录，避免改完设置后这里显示旧值
    const s = await call('get_settings');
    $('expDir').value = s.export_dir || '';
    exp.dirLoaded = true;
    await loadChecks();
  } catch (e) {
    $('expMsg').className = 'err';
    $('expMsg').textContent = e.message;
  }
}

async function doExport() {
  const btn = $('btnExport');
  btn.disabled = true;
  btn.textContent = '导出中…';
  $('expMsg').className = '';
  $('expMsg').textContent = '';
  try {
    const r = await call('export_project', state.current.id, exp.fmt);
    $('expMsg').className = 'okmsg';
    $('expMsg').textContent = '已保存：' + r.path;
    try { await call('open_folder', r.path); } catch (e) { /* 打开失败不影响导出 */ }
    toast('导出成功');
  } catch (e) {
    $('expMsg').className = 'err';
    $('expMsg').textContent = e.message;
  }
  btn.disabled = false;
  btn.textContent = '导出';
}

/* ---------------- 绑定 ---------------- */
function bind() {
  $('btnNew').onclick = () => openNew(null);
  $('btnNew2').onclick = () => openNew(null);
  $('btnDropTpl').onclick = () => {
    state.templateId = 0;
    $('tplBar').hidden = true;
    $('newOneLiner').value = '';
  };
  $('btnCreate').onclick = createProject;
  $('btnBack1').onclick = () => { showView('list'); loadProjects(); };
  $('btnBack2').onclick = async () => {
    // 先把当前栏存完，再刷列表，否则完成度和更新时间是旧的
    await flushSave();
    showView('list');
    loadProjects($('search').value);
  };
  $('btnBack3').onclick = () => openProject(state.current.id);
  $('btnBack4').onclick = () => showView('work');
  $('btnBackRv').onclick = () => showView('work');
  $('btnIter').onclick = openIter;
  $('btnAddIter').onclick = addIter;
  $('btnAi').onclick = () => {
    if ($('aiPanel').hidden) openAi();
    else { $('aiPanel').hidden = true; }
  };
  $('aiClose').onclick = () => { $('aiPanel').hidden = true; };
  $('btnDraft').onclick = draftCurrent;
  $('btnClearSec').onclick = clearSection;
  $('btnReview').onclick = openReview;
  $('btnReviewRun').onclick = runReview;
  $('btnReviewRun2').onclick = runReview;
  $('btnInstallRecord').onclick = exportInstallRecord;
  $('btnExportView').onclick = openExport;
  $('btnExport').onclick = doExport;
  $('btnGenChecks').onclick = generateChecks;
  document.querySelectorAll('.fmt').forEach((b) => {
    b.onclick = () => setFmt(b.dataset.fmt);
  });
  setFmt('docx');
  $('btnSaveSet').onclick = saveSettings;
  $('editor').addEventListener('input', onEditorInput);
  $('btnClearSearch').onclick = () => { $('search').value = ''; loadProjects(); };

  let searchTimer = null;
  $('search').addEventListener('input', (e) => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => loadProjects(e.target.value), 220);
  });

  document.querySelectorAll('#railNav a').forEach((a) => {
    a.onclick = (ev) => {
      ev.preventDefault();
      const v = a.dataset.view;
      if (v === 'settings') {
        loadSettings();
        showView('settings');
      } else if (v === 'about') {
        openAbout();
        showView('about');
      } else {
        flushSave();
        showView('list');
        loadProjects($('search').value);
      }
    };
  });

  $('newOneLiner').addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); createProject(); }
  });
  $('newName').addEventListener('keydown', (e) => {
    if (e.key === 'Enter') { e.preventDefault(); $('newOneLiner').focus(); }
  });
}

function boot() {
  bind();
  loadProjects();
}

window.addEventListener('pywebviewready', () => {
  API = window.pywebview.api;
  boot();
});

/* 若 3 秒内后端仍未就绪，给出明确提示而不是白屏 */
setTimeout(() => {
  if (!API) {
    document.body.insertAdjacentHTML('beforeend',
      '<div class="toast bad" style="position:fixed;left:50%;bottom:24px;transform:translateX(-50%)">后端未就绪，请从 app.py 启动</div>');
  }
}, 3000);
