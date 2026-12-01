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
  }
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
    row.className = 'prow';
    row.innerHTML =
      '<div><div class="pn">' + esc(p.name) + '</div>' +
      '<div class="pm">更新 ' + esc(p.updated_at) + ' · ' + p.done + '/' + p.total + '</div></div>' +
      '<div class="pill">' + p.done + '/' + p.total + '</div>' +
      '<button class="go">打开</button>' +
      '<button class="del">删除</button>';
    row.querySelector('.go').onclick = () => openProject(p.id);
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
function openNew() {
  $('newName').value = '';
  $('newOneLiner').value = '';
  $('newErr').textContent = '';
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
    const p = await call('create_project', name, $('newOneLiner').value.trim());
    toast('项目已创建');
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
    renderSections();
    selectSection(state.activeKey);
    $('workTitle').textContent = p.name;
    $('workKicker').textContent = 'PROJECT · ' + p.done + '/' + p.total;
    $('workPct').textContent = p.done + ' / ' + p.total;
    showView('work');
    $('aiPanel').hidden = true;
    ai.status = null; ai.question = null; ai.error = null; ai.wording = '';
  } catch (e) {
    toast(e.message, true);
  }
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
}

function onEditorInput() {
  const s = state.current.sections.find((x) => x.key === state.activeKey);
  if (!s) return;
  s.content = $('editor').value;
  $('saveState').textContent = '输入中…';
  clearTimeout(state.timer);
  state.timer = setTimeout(flushSave, 700);
}

async function flushSave() {
  clearTimeout(state.timer);
  state.timer = null;
  if (!state.current) return;
  const s = state.current.sections.find((x) => x.key === state.activeKey);
  if (!s || s.content === state.dirty) return;
  const content = s.content || '';
  try {
    const r = await call('save_section', state.current.id, s.key, content);
    s.savedAt = r.saved_at;
    state.dirty = content;
    $('saveState').textContent = '已保存 ' + (r.saved_at || '');
    state.current.done = r.done;
    $('workPct').textContent = r.done + ' / ' + r.total;
    $('workKicker').textContent = 'PROJECT · ' + r.done + '/' + r.total;
    renderSections();
  } catch (e) {
    $('saveState').textContent = '保存失败';
    toast(e.message, true);
  }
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
      '<p>改动：' + esc(it.change || '—') + '<br>依据：' + esc(it.evidence || '—') + '</p></div>' +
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
  try {
    await call('add_iteration', state.current.id,
      $('itGoal').value, $('itChange').value, $('itEvidence').value, '');
    $('itGoal').value = '';
    $('itChange').value = '';
    $('itEvidence').value = '';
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
    if (!ai.status.configured || ai.status.done) {
      ai.question = null;
    } else {
      const q = await call('ai_question', state.current.id);
      ai.question = q.done ? null : q;
      if (ai.status) ai.status.done = !!q.done;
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
    w.textContent = '还没有配置 API Key，AI 功能暂不可用。你可以手动填写八项设计。';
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
    d.textContent = '三问已完成。可以点上方「让 AI 起草这一栏」，也可以继续手动写。';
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
    step.textContent = '第 ' + (ai.question.index + 1) + ' / ' + ai.status.total + ' 问';
    box.appendChild(step);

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
  ai.busy = true; ai.wording = ''; renderAi();
  try {
    const q = await call('ai_answer', state.current.id, text);
    ai.status.answered = (ai.status.answered || 0) + 1;
    if (q.done) {
      ai.status.done = true;
      ai.question = null;
      toast('三问完成，可以让 AI 起草了');
    } else {
      ai.question = q;
    }
  } catch (e) {
    ai.error = e;
  }
  ai.busy = false;
  renderAi();
}

async function draftCurrent() {
  const key = state.activeKey;
  ai.busy = true; ai.error = null; renderAi();
  $('saveState').textContent = 'AI 起草中…';
  try {
    const r = await call('ai_draft', state.current.id, key);
    const sec = state.current.sections.find((x) => x.key === key);
    sec.content = r.content;
    $('editor').value = r.content;
    $('saveState').textContent = 'AI 已起草';
    const p = await call('get_project', state.current.id);
    state.current.done = p.done;
    $('workPct').textContent = p.done + ' / ' + p.total;
    $('workKicker').textContent = 'PROJECT · ' + p.done + '/' + p.total;
    renderSections();
    toast('已起草，可直接修改');
  } catch (e) {
    ai.error = e;
    $('saveState').textContent = '起草失败';
    toast(aiErrText(e), true);
  }
  ai.busy = false;
  renderAi();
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

async function openExport() {
  $('expMsg').textContent = '';
  $('expMsg').className = '';
  showView('export');
  try {
    if (!exp.dirLoaded) {
      const s = await call('get_settings');
      $('expDir').value = s.export_dir || '';
      exp.dirLoaded = true;
    }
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
  $('btnNew').onclick = openNew;
  $('btnNew2').onclick = openNew;
  $('btnCreate').onclick = createProject;
  $('btnBack1').onclick = () => { showView('list'); loadProjects(); };
  $('btnBack2').onclick = () => { flushSave(); showView('list'); loadProjects(); };
  $('btnBack3').onclick = () => openProject(state.current.id);
  $('btnIter').onclick = openIter;
  $('btnAddIter').onclick = addIter;
  $('btnAi').onclick = () => {
    if ($('aiPanel').hidden) openAi();
    else { $('aiPanel').hidden = true; }
  };
  $('aiClose').onclick = () => { $('aiPanel').hidden = true; };
  $('btnDraft').onclick = draftCurrent;
  $('btnExportView').onclick = openExport;
  $('btnBack4').onclick = () => showView('work');
  $('btnExport').onclick = doExport;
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
      if (a.dataset.view === 'settings') {
        loadSettings();
        showView('settings');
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
