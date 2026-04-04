/* ══════════════════════════════════════════════════════
   全网内容下载器 - 前端逻辑
   ══════════════════════════════════════════════════════ */

// ── 状态 ──────────────────────────────────────────────
let currentType = 'image';
let currentCount = 10;
let pollingTimers = {};

// 类型对应的图标和标签
const TYPE_META = {
  image:    { icon: '🖼️', label: '图片' },
  music:    { icon: '🎵', label: '音乐' },
  video:    { icon: '🎬', label: '视频' },
  document: { icon: '📄', label: '文档' },
};

// 状态对应的 badge 类
const STATUS_BADGE = {
  pending:     ['badge-pending',     '等待中'],
  searching:   ['badge-searching',   '搜索中'],
  downloading: ['badge-downloading', '下载中'],
  completed:   ['badge-completed',   '已完成'],
  error:       ['badge-error',       '出错'],
  cancelled:   ['badge-cancelled',   '已取消'],
};

// ── 粒子背景 ──────────────────────────────────────────
(function initParticles() {
  const container = document.getElementById('particles');
  for (let i = 0; i < 25; i++) {
    const p = document.createElement('div');
    p.className = 'particle';
    const size = Math.random() * 6 + 2;
    p.style.cssText = `
      width:${size}px; height:${size}px;
      left:${Math.random() * 100}%;
      animation-duration:${Math.random() * 15 + 10}s;
      animation-delay:${Math.random() * 10}s;
      opacity:${Math.random() * 0.5 + 0.1};
    `;
    container.appendChild(p);
  }
})();

// ── Toast 提示 ─────────────────────────────────────────
let toastTimer;
function showToast(msg, type = 'info', duration = 3000) {
  const el = document.getElementById('toast');
  el.textContent = msg;
  el.className = `toast show ${type}`;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { el.className = 'toast'; }, duration);
}

// ── 类型标签切换 ──────────────────────────────────────
document.querySelectorAll('.tab-btn').forEach(btn => {
  btn.addEventListener('click', () => {
    document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
    currentType = btn.dataset.type;
  });
});

// ── 数量选择 ──────────────────────────────────────────
document.querySelectorAll('.count-btn').forEach(btn => {
  btn.addEventListener('click', () => {
    document.querySelectorAll('.count-btn').forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
    currentCount = parseInt(btn.dataset.count);
  });
});

// ── 回车触发搜索 ──────────────────────────────────────
document.getElementById('keywordInput').addEventListener('keydown', e => {
  if (e.key === 'Enter') document.getElementById('downloadBtn').click();
});

// ── 预览按钮 ──────────────────────────────────────────
document.getElementById('previewBtn').addEventListener('click', async () => {
  const keyword = document.getElementById('keywordInput').value.trim();
  if (!keyword) { showToast('请先输入搜索关键词', 'error'); return; }

  const btn = document.getElementById('previewBtn');
  btn.disabled = true;
  btn.textContent = '🔄 搜索中...';

  try {
    const resp = await fetch('/api/search', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ keyword, type: currentType, count: currentCount }),
    });
    const data = await resp.json();
    if (data.error) { showToast(data.error, 'error'); return; }
    renderPreview(data.results, keyword);
  } catch (e) {
    showToast('搜索请求失败，请检查网络', 'error');
  } finally {
    btn.disabled = false;
    btn.textContent = '🔍 预览';
  }
});

// ── 渲染预览结果 ──────────────────────────────────────
function renderPreview(items, keyword) {
  const section = document.getElementById('previewSection');
  const grid = document.getElementById('resultsGrid');
  const title = document.getElementById('previewTitle');

  title.textContent = `"${keyword}" 的搜索结果（共 ${items.length} 项）`;
  grid.innerHTML = '';

  if (!items.length) {
    grid.innerHTML = '<p class="empty-hint">未找到相关内容，请尝试其他关键词</p>';
  } else {
    items.forEach(item => grid.appendChild(createResultItem(item)));
  }

  section.style.display = 'block';
  section.classList.add('fade-in');
  section.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
}

function createResultItem(item) {
  const div = document.createElement('div');
  div.className = 'result-item';

  let mediaHtml = '';
  if (item.type === 'image' && item.preview) {
    mediaHtml = `<img src="${item.preview}" alt="${escHtml(item.title)}" loading="lazy"
      onerror="this.style.display='none'; this.nextSibling.style.display='flex'">
      <div class="item-icon" style="display:none">🖼️</div>`;
  } else {
    const icons = { music:'🎵', video:'🎬', document:'📄', other:'📦' };
    mediaHtml = `<div class="item-icon">${icons[item.type] || '📦'}</div>`;
  }

  let extra = '';
  if (item.artist) extra = `<span style="color:#64748b"> · ${escHtml(item.artist)}</span>`;
  if (item.duration) extra += ` <span style="color:#475569">${item.duration}s</span>`;

  div.innerHTML = `
    ${mediaHtml}
    <div class="item-info">
      <div class="item-title" title="${escHtml(item.title)}">${escHtml(item.title)}</div>
      <div class="item-source">${escHtml(item.source)}${extra}</div>
    </div>`;
  div.title = item.url;
  return div;
}

// ── 关闭预览 ──────────────────────────────────────────
document.getElementById('closePreview').addEventListener('click', () => {
  document.getElementById('previewSection').style.display = 'none';
});

// ── 下载按钮 ──────────────────────────────────────────
document.getElementById('downloadBtn').addEventListener('click', startDownload);
document.getElementById('downloadAllBtn').addEventListener('click', startDownload);

async function startDownload() {
  const keyword  = document.getElementById('keywordInput').value.trim();
  const dirValue = document.getElementById('dirInput').value.trim();
  if (!keyword) { showToast('请先输入搜索关键词', 'error'); return; }

  const resp = await fetch('/api/download', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      keyword,
      type: currentType,
      count: currentCount,
      directory: dirValue,
    }),
  });
  const data = await resp.json();
  if (data.error) { showToast(data.error, 'error'); return; }

  showToast(`✅ 下载任务已启动！任务ID: ${data.task_id.slice(0,8)}...`, 'success');
  document.getElementById('previewSection').style.display = 'none';
  document.getElementById('taskPanel').style.display = 'block';
  addTaskCard(data.task_id);
  startPolling(data.task_id);
  refreshHistory();
}

// ── 任务卡片 ──────────────────────────────────────────
function addTaskCard(taskId) {
  const list = document.getElementById('taskList');
  const card = document.createElement('div');
  card.id = `task-${taskId}`;
  card.className = 'task-card active fade-in';
  card.innerHTML = `
    <div class="task-header">
      <span class="task-name" id="tname-${taskId}">加载中...</span>
      <span class="task-badge badge-pending" id="tbadge-${taskId}">等待中</span>
    </div>
    <div class="progress-wrap"><div class="progress-bar" id="tprog-${taskId}" style="width:0%"></div></div>
    <div class="task-stats" id="tstats-${taskId}">初始化...</div>
    <div class="task-log" id="tlog-${taskId}"></div>
    <div class="task-actions">
      <button class="task-action-btn" onclick="openFolder('${taskId}')">📁 打开目录</button>
      <button class="task-action-btn cancel" id="tcancel-${taskId}" onclick="cancelTask('${taskId}')">⛔ 取消</button>
    </div>
  `;
  list.prepend(card);
}

function updateTaskCard(task) {
  const id = task.id;
  const card = document.getElementById(`task-${id}`);
  if (!card) return;

  // 名称
  const meta = TYPE_META[task.type] || { icon: '📦', label: '' };
  document.getElementById(`tname-${id}`).textContent =
    `${meta.icon} ${task.keyword} (${meta.label})`;

  // 状态 badge
  const [cls, label] = STATUS_BADGE[task.status] || ['badge-pending', task.status];
  const badge = document.getElementById(`tbadge-${id}`);
  badge.className = `task-badge ${cls}`;
  badge.textContent = label;

  // 进度条
  document.getElementById(`tprog-${id}`).style.width = `${task.progress}%`;

  // 统计
  document.getElementById(`tstats-${id}`).innerHTML =
    `<span>总计: <b>${task.total}</b></span>` +
    `<span class="stat-success">✅ ${task.downloaded}</span>` +
    `<span class="stat-fail">❌ ${task.failed}</span>` +
    `<span>进度: <b>${task.progress}%</b></span>`;

  // 日志（追加末尾差量，滚到底）
  const logEl = document.getElementById(`tlog-${id}`);
  const lines = (task.log || []).join('\n');
  logEl.textContent = lines;
  logEl.scrollTop = logEl.scrollHeight;

  // 完成状态处理
  if (['completed', 'error', 'cancelled'].includes(task.status)) {
    card.classList.remove('active');
    stopPolling(id);
    const cancelBtn = document.getElementById(`tcancel-${id}`);
    if (cancelBtn) cancelBtn.style.display = 'none';
    refreshHistory();
  }
}

// ── 轮询任务状态 ──────────────────────────────────────
function startPolling(taskId) {
  pollingTimers[taskId] = setInterval(async () => {
    try {
      const resp = await fetch(`/api/task/${taskId}`);
      const task = await resp.json();
      updateTaskCard(task);
    } catch (e) {
      stopPolling(taskId);
    }
  }, 1000);
}
function stopPolling(taskId) {
  clearInterval(pollingTimers[taskId]);
  delete pollingTimers[taskId];
}

// ── 取消任务 ──────────────────────────────────────────
async function cancelTask(taskId) {
  await fetch(`/api/task/${taskId}/cancel`, { method: 'POST' });
  showToast('已发送取消请求', 'info');
}

// ── 打开文件夹 ────────────────────────────────────────
async function openFolder(taskId) {
  const resp = await fetch(`/api/task/${taskId}`);
  const task = await resp.json();
  const path = task.dest_dir || '';
  if (!path) { showToast('目录信息不可用', 'error'); return; }
  await fetch('/api/open_folder', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ path }),
  });
}

// ── 清空任务记录 ──────────────────────────────────────
document.getElementById('clearTasks').addEventListener('click', () => {
  document.getElementById('taskList').innerHTML = '';
  document.getElementById('taskPanel').style.display = 'none';
});

// ── 历史记录 ──────────────────────────────────────────
async function refreshHistory() {
  const list = document.getElementById('historyList');
  const resp = await fetch('/api/tasks');
  const tasks = await resp.json();

  if (!tasks.length) {
    list.innerHTML = '<p class="empty-hint">暂无下载记录</p>';
    return;
  }

  list.innerHTML = tasks.map(task => {
    const meta = TYPE_META[task.type] || { icon: '📦', label: '' };
    const date = new Date(task.created_at * 1000).toLocaleString('zh-CN');
    const [, statusLabel] = STATUS_BADGE[task.status] || ['', task.status];
    return `
      <div class="history-item fade-in">
        <span class="history-icon">${meta.icon}</span>
        <div class="history-info">
          <div class="history-keyword">${escHtml(task.keyword)}</div>
          <div class="history-meta">
            ${meta.label} · ${statusLabel} · 下载 ${task.downloaded}/${task.total} · ${date}
          </div>
        </div>
        <button class="history-open" onclick="openFolderByPath('${escJs(task.dest_dir)}')">
          📁 打开
        </button>
      </div>`;
  }).join('');
}

async function openFolderByPath(path) {
  if (!path) return;
  await fetch('/api/open_folder', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ path }),
  });
}

document.getElementById('refreshHistory').addEventListener('click', refreshHistory);

// ── 工具函数 ──────────────────────────────────────────
function escHtml(s) {
  return String(s || '')
    .replace(/&/g, '&amp;').replace(/</g, '&lt;')
    .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}
function escJs(s) { return String(s || '').replace(/'/g, "\\'"); }

// ── 初始化 ─────────────────────────────────────────────
refreshHistory();
