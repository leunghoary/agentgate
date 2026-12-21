const replayOnly = typeof standalone !== 'undefined' && standalone;
const $ = (id) => document.getElementById(id);
const esc = (value) =>
  String(value ?? '').replace(
    /[&<>"']/g,
    (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c])
  );
const paths = {
  home: 'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
  list: 'M6 3h12a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2 M8 8h8 M8 12h8 M8 16h5',
  shield: 'M12 2 3.5 5.6v6c0 5 4 8.1 8.5 10.4 4.5-2.3 8.5-5.4 8.5-10.4v-6z M12 7.6v5 M12 16h.01',
  guide: 'M12 6Q7 3 2 5v14q5-2 10 1 5-3 10-1V5q-5-2-10 1v14',
  lock: 'M6 10h12q2 0 2 2v7q0 2-2 2H6q-2 0-2-2v-7q0-2 2-2 M7 10V7a5 5 0 0 1 10 0v3 M12 14v3',
  play: 'M8 4 20 12 8 20z',
  box: 'm12 2 9 5v10l-9 5-9-5V7z M3 7l9 5 9-5 M12 12v10 M8 4.3l9 5',
  arrow: 'M5 12h14m-6-6 6 6-6 6',
  next: 'm9 6 6 6-6 6',
  prev: 'm15 6-6 6 6 6',
  down: 'm6 9 6 6 6-6',
  repo: 'M4 6a2 2 0 0 1 2-2h13v16H6a2 2 0 0 1-2-2V6 M4 18q0-2 2-2h13 M9 7h5',
  calendar:
    'M5 5h14q2 0 2 2v12q0 2-2 2H5q-2 0-2-2V7q0-2 2-2 M7 3v4 M17 3v4 M3 10h18 M8 14h.1 M12 14h.1 M8 17h.1',
  refresh: 'M20 10a8 8 0 1 0-.8 6 M20 4v6h-6',
  check: 'm5 12 4 4 10-10',
  ok: 'M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0 M7.5 12l3 3 6-6',
  pulse: 'M2 12h5l3-9 4 18 3-9h5',
  warn: 'M10.3 4q1.7-3 3.4 0l8 14q1.6 3-1.7 3H4q-3.3 0-1.7-3z M12 9v5 M12 17h.01',
  scan: 'M8 3H5q-2 0-2 2v3 M16 3h3q2 0 2 2v3 M8 21H5q-2 0-2-2v-3 M16 21h3q2 0 2-2v-3 M3 12h18',
  search: 'M17 10a7 7 0 1 1-14 0 7 7 0 0 1 14 0 M15 15l6 6',
  code: 'm8 7-5 5 5 5 M16 7l5 5-5 5 M14 4l-4 16',
  history: 'M3 12a9 9 0 1 1 2 6 M3 5v7h6 M12 7v5l4 2',
  download: 'M12 3v12m-5-5 5 5 5-5 M4 16v3q0 2 2 2h12q2 0 2-2v-3',
  copy: 'M10 8h9q2 0 2 2v9q0 2-2 2h-9q-2 0-2-2v-9q0-2 2-2 M15 5q0-2-2-2H5q-2 0-2 2v8q0 2 2 2',
  x: 'm6 6 12 12M18 6 6 18',
  filter: 'M3 5h18l-7 8v6l-4 2v-8z',
  file: 'M5 3h9l5 5v13H5z M14 3v6h5 M9 13h6 M9 17h4',
  info: 'M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0 M12 11v5 M12 7h.01',
};
function icon(key, size = 17) {
  return `<svg aria-hidden="true" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="${paths[key]}"/></svg>`;
}
const logo = `<svg width="36" height="38" viewBox="0 0 36 38" aria-hidden="true"><path fill="#5648ed" d="M18 1 34 7v11Q34 29 18 37 2 29 2 18V7Z"/><path fill="#8980ff" d="M18 1 2 7v11q0 11 16 19Z"/><path stroke="white" stroke-width="3.8" fill="none" stroke-linecap="round" stroke-linejoin="round" d="m10 19 5 5 11-12"/></svg>`;
const pad = (n) => String(n).padStart(2, '0');
const dayKey = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
const statuses = {
  NO_FINDINGS: ['未命中规则', '#14af8b', 'ok'],
  REVIEW: ['需复核', '#f3a524', 'warn'],
  HIGH_RISK: ['高风险', '#f26472', 'shield'],
  INCOMPLETE: ['检查不完整', '#99a4ba', 'info'],
};
const views = [
  ['home', '概览', '质量概览'],
  ['list', '检查记录', '检查记录'],
  ['shield', '风险清单', '风险清单'],
  ['guide', '使用指南', '使用指南'],
];
const state = { view: 0, group: 'all', days: 7, status: 'all', source: 'all', q: '', page: 1 };
let data = [],
  current = [],
  loaded = '',
  selected = null,
  noticeTimer;
const replay = (r) => r.task_id.startsWith('replay-');
const title = (r) => (replay(r) ? '历史回放 · ' + r.task_id.slice(7, 17) : r.title);
const missing = (r) => !replay(r) && r.changed_files.length && !r.evidence.test;
const outcome = (r) =>
  r.result === 'HIGH_RISK' ? 'HIGH_RISK' : r.complete === false ? 'INCOMPLETE' : r.result;
const badge = (r) =>
  `<span class="badge ${outcome(r)}"><i></i>${statuses[outcome(r)][0]}</span>${
    !r.complete && r.result === 'HIGH_RISK' ? '<small class="partial">检查不完整</small>' : ''
  }`;
function dayList() {
  return Array.from({ length: state.days }, (_, i) => {
    let d = new Date();
    d.setDate(d.getDate() - state.days + 1 + i);
    return dayKey(d);
  });
}
function scope() {
  let days = dayList();
  return data.filter(
    (r) =>
      (state.group === 'all' || String(r.group) === state.group) &&
      days.includes(r.checked_at.slice(0, 10)) &&
      (state.source === 'all' || replay(r) === (state.source === 'replay'))
  );
}
function unique(rows) {
  let seen = new Set();
  return rows.filter((r) => {
    let k = JSON.stringify([r.group, r.task_id]);
    if (seen.has(k)) return false;
    seen.add(k);
    return true;
  });
}
function dropdown(id, label, items, ic) {
  return `<label class="select">${icon(ic, 16)}<select aria-label="${label}" id="${id}">${items
    .map(
      ([k, v]) =>
        `<option value="${esc(k)}" ${String(state[id]) === String(k) ? 'selected' : ''}>${esc(
          v
        )}</option>`
    )
    .join('')}</select>${icon('down', 14)}</label>`;
}
function nav() {
  $('mast').innerHTML = `<button class="brand" data-view="0">${logo}AgentGate</button><nav>${views
    .map(
      ([ic, label], i) =>
        `<button data-view="${i}" ${i === state.view ? 'aria-current="page"' : ''}>${icon(
          ic
        )}${label}</button>`
    )
    .join('')}</nav><div class="space controls">${workspace()}</div>`;
  $('foot').innerHTML = `<span>${icon('lock', 14)}${
    demo ? '离线演示 · 全部项目与结果均为虚构' : '本机只读 · 报告不上传'
  }</span><span>AgentGate &nbsp; / &nbsp; v0.2</span>`;
}
function head() {
  const groups = Array.from(new Map(data.map((r) => [r.group, r.repo])));
  const repos = groups.map(([id, name], i) => [
    id,
    name + (groups.filter((a) => a[1] === name).length > 1 ? ` · ${i + 1}` : ''),
  ]);
  const captions = [
    '按任务或回放提交去重，保留最近一次结果',
    '包含每次检查与重复回放，可搜索文件名和提交号',
    '仅显示最新结果仍需处理的任务与回放，按风险优先级排序',
    replayOnly ? '从桌面窗口选择项目，检查最近一次提交' : '从桌面检查提交，或在已接入的助手中完成一次代码修改',
  ];
  $('head').innerHTML =
    `<div><h1>${demo && !state.view ? 'AI 编码质量概览' : views[state.view][2]}</h1><p>${
      demo && !state.view
        ? '测试通过了，AI 却改了不该改的文件。点「体验检查流程」查看原因。'
        : captions[state.view]
    }${
      loaded && state.view !== 3
        ? `<span class="updated">${demo ? '示例数据' : loaded + ' 更新'}</span>`
        : ''
    }</p></div>` +
    (state.view === 3
      ? sharing()
      : `<div class="controls filters">${dropdown(
          'group',
          '仓库',
          [['all', '全部仓库'], ...repos],
          'repo'
        )}${dropdown(
          'source',
          '检查来源',
          [
            ['all', '全部来源'],
            ['live', '开发任务'],
            ['replay', '历史回放'],
          ],
          'filter'
        )}${dropdown(
          'days',
          '时间范围',
          [
            [7, '近 7 天'],
            [14, '近 14 天'],
            [30, '近 30 天'],
          ],
          'calendar'
        )}${
          demo
            ? ''
            : `<button class="square" title="刷新报告" aria-label="刷新报告" data-act="refresh">${icon(
                'refresh'
              )}</button>`
        }</div>`);
}
function draw() {
  nav();
  head();
  if (state.view === 3) return guide();
  const all = scope(),
    rows = unique(all);
  if (!state.view) {
    $('content').innerHTML = `<section class="metrics">${metrics(
      all,
      rows
    )}</section><section class="charts">${trend(all)}${distribution(
      rows
    )}</section><div id="table"></div>`;
  } else {
    const filters = Object.entries(statuses)
      .map(([k, v]) => [k, v[0]])
      .filter(([k]) => k !== 'NO_FINDINGS' || state.view === 1);
    $('content').innerHTML = `<div class="tools"><label class="search">${icon(
      'search'
    )}<input type="search" id="query" value="${esc(
      state.q
    )}" placeholder="搜索任务、语言、文件、规则或提交号" aria-label="搜索记录"></label>${dropdown(
      'status',
      '检查结果',
      [['all', '全部结果'], ...filters, ['missing', '缺测试证据']],
      'filter'
    )}</div><div id="table"></div>`;
  }
  table();
}
function metrics(all, rows) {
  const entries = [
    ['scan', '检查次数', all, '#6058ed', '', `${rows.length} 个独立检查对象`],
    [
      'shield',
      '高风险',
      rows.filter((r) => r.result === 'HIGH_RISK'),
      '#eb5363',
      'HIGH_RISK',
      '需专项评审',
    ],
    [
      'warn',
      '需复核',
      rows.filter((r) => outcome(r) === 'REVIEW'),
      '#e69115',
      'REVIEW',
      '建议人工确认',
    ],
    ['file', '缺测试证据', rows.filter(missing), '#168eae', 'missing', '仅统计有变更的开发任务'],
  ];
  return entries
    .map(
      ([ic, label, items, color, status, help]) =>
        `<button class="panel metric" data-metric="${status}" style="--hue:${color}"><div class="m-top"><span class="tile">${icon(
          ic,
          19
        )}</span>${label}${icon('next', 15)}</div><div class="num">${
          items.length
        }</div><small>${help}</small></button>`
    )
    .join('');
}
function trend(all) {
  const days = dayList(),
    counts = days.map((d) => all.filter((r) => r.checked_at.startsWith(d)).length);
  const step = Math.max(1, Math.ceil(Math.max(...counts) / 4)),
    max = step * 4;
  const dots = counts.map((n, i) => [(i * 600) / (counts.length - 1), 154 - (144 * n) / max]);
  let line = `M0 ${dots[0][1]}`;
  for (let i = 1; i < dots.length; i++) {
    let [x, y] = dots[i],
      [a, b] = dots[i - 1],
      mid = (a + x) / 2;
    line += ` C${mid} ${b} ${mid} ${y} ${x} ${y}`;
  }
  return `<article class="panel graph"><div class="bar"><h2>检查趋势</h2><span class="legend"><i></i>检查次数</span></div><div class="plot"><div class="ticks">${[
    4, 3, 2, 1, 0,
  ]
    .map((t) => `<span>${t * step}</span>`)
    .join(
      ''
    )}</div><div class="canvas"><svg viewBox="0 0 600 164" preserveAspectRatio="none" aria-label="每天的检查次数 ${counts.join(
    ','
  )}"><defs><linearGradient id="wash" x1="0" x2="0" y1="0" y2="1"><stop stop-color="#7365ff" stop-opacity=".22"/><stop offset="1" stop-color="#7262ff" stop-opacity=".015"/></linearGradient></defs>${[
    10, 46, 82, 118, 154,
  ]
    .map((y) => `<path d="M0 ${y}H600" stroke="#e5e8f2" stroke-dasharray="4 4"/>`)
    .join(
      ''
    )}<path fill="url(#wash)" d="${line} V154 H0 Z"/><path fill="none" stroke="#6858ee" stroke-width="3" vector-effect="non-scaling-stroke" d="${line}"/></svg>${dots
    .map(
      ([x, y], i) =>
        `<button class="dot ${counts.length > 14 ? 'dense' : ''}" aria-label="${days[i]}：${
          counts[i]
        } 次" style="left:${x / 6}%;top:${y / 1.64}%" data-day="${days[i]}"><span>${days[i].slice(
          5
        )} · ${counts[i]} 次</span></button>${
          i === 0 ||
          i === days.length - 1 ||
          (i % Math.ceil(days.length / 7) === 0 && days.length - i > Math.ceil(days.length / 7))
            ? `<small style="left:${x / 6}%">${days[i].slice(5).replace('-', '/')}</small>`
            : ''
        }`
    )
    .join('')}</div></div></article>`;
}
function distribution(rows) {
  let offset = 0,
    arcs = '',
    legend = '';
  for (const [key, [label, color]] of Object.entries(statuses)) {
    const count = rows.filter((r) => outcome(r) === key).length,
      part = (100 * count) / (rows.length || 1),
      gap = part === 100 ? 0 : Math.min(0.8, part / 5);
    if (part)
      arcs += `<circle cx="60" cy="60" r="50" fill="none" stroke="${color}" stroke-width="13" pathLength="100" stroke-dasharray="${
        part - gap
      } ${100 - part + gap}" stroke-dashoffset="${-offset}"/>`;
    offset += part;
    legend += `<button data-slice="${key}"><i style="background:${color}"></i>${label}<b>${count}</b><small>${Math.round(
      part
    )}%</small></button>`;
  }
  return `<article class="panel dist"><div class="bar"><h2>结果分布</h2><small>按最新结果</small></div><div class="split"><div class="ring"><svg viewBox="0 0 120 120">${
    arcs || '<circle cx="60" cy="60" r="50" stroke="#eef0f6" fill="none" stroke-width="13"/>'
  }</svg><div><strong>${
    rows.length
  }</strong><small>检查对象</small></div></div><div class="legendlist">${legend}</div></div></article>`;
}
function testLabel(r) {
  if (replay(r)) return '静态回放';
  if (r.findings.some((f) => f.rule === 'evidence.partial')) return '仅 .NET 证据';
  const { test: t } = r.evidence;
  if (t)
    return t.exit_code === 0 && t.passed && !t.failed && !t.skipped
      ? `${t.passed} 项通过`
      : '需核对测试';
  return missing(r) ? '缺少证据' : '无变更';
}
function table() {
  const overview = state.view === 0,
    risk = state.view === 2;
  let list = scope();
  if (overview || risk || state.latest) list = unique(list);
  if (risk) {
    let priority = { HIGH_RISK: 0, INCOMPLETE: 1, REVIEW: 2 };
    list = list
      .filter((r) => outcome(r) !== 'NO_FINDINGS' || missing(r))
      .sort((a, b) => (priority[outcome(a)] ?? 3) - (priority[outcome(b)] ?? 3));
  }
  if (state.status !== 'all')
    list = list.filter((r) =>
      state.status === 'missing' ? missing(r) : outcome(r) === state.status
    );
  if (state.day) list = list.filter((r) => r.checked_at.startsWith(state.day));
  if (state.q.trim())
    list = list.filter((r) =>
      [
        r.title,
        r.id,
        r.repo,
        r.task_id,
        r.base,
        r.coverage?.summary,
        ...r.changed_files,
        ...r.findings.flatMap((f) => [f.message, f.rule]),
      ]
        .join('\n')
        .toLowerCase()
        .includes(state.q.trim().toLowerCase())
    );
  const size = overview ? 5 : 10,
    max = Math.max(1, Math.ceil(list.length / size));
  state.page = Math.min(max, Math.max(1, state.page));
  current = list.slice((state.page - 1) * size, state.page * size);
  const heading = overview ? '最近检查' : `${list.length} 条${risk ? '待关注记录' : '检查记录'}`;
  $('table').innerHTML = `<section class="panel records"><div class="bar"><h2>${heading}</h2>${
    overview
      ? `<button class="text" data-view="1">全部记录 ${icon('arrow', 15)}</button>`
      : state.day || state.latest || state.q || state.status !== 'all'
      ? `<button class="text" data-act="reset">${
          state.day || (state.latest ? '仅最新 · ' : '')
        } 清除筛选 ${icon('x', 14)}</button>`
      : ''
  }</div>
 ${
   !list.length
     ? `<div class="empty">${icon('scan', 32)}<h3>${
         data.length ? '没有符合条件的记录' : '还没有检查报告'
       }</h3><button class="text" ${data.length ? 'data-act="reset"' : 'data-view="3"'}>${
         data.length ? '重置筛选' : '查看首次检查步骤'
       } ${icon('arrow')}</button></div>`
     : `<div class="grid tr"><span>${
         risk ? '待处理问题' : '任务 / 提交'
       }</span><span>仓库</span><span>检查结果</span><span>变更文件</span><span>测试证据</span><span>检查时间</span><span></span></div>${current
         .map(
           (r, i) =>
             `<button class="grid row" data-row="${i}"><span class="task"><span class="tile">${icon(
               replay(r) ? 'history' : 'code',
               17
             )}</span><span><b>${esc(
               risk ? r.findings[0]?.message || '缺测试证据' : title(r)
             )}</b><small>${esc(
               risk ? title(r) : [replay(r) ? '历史回放' : '开发任务', r.coverage?.summary].filter(Boolean).join(' · ')
             )}</small></span></span><span class="repo">${esc(r.repo)}</span><span>${badge(
               r
             )}</span><span class="files">${r.changed_files.length} 个</span><span class="tests ${
               missing(r) ? 'orange' : ''
             }">${esc(testLabel(r))}</span><span class="time">${esc(
               r.checked_at.slice(5, 16)
             )}</span>${icon('next', 15)}</button>`
         )
         .join('')}`
 }
 ${
   !overview && max > 1
     ? `<div class="pages"><button class="square" data-page="-1" aria-label="上一页" ${
         state.page === 1 ? 'disabled' : ''
       }>${icon('prev')}</button>${
         state.page
       } / ${max}<button class="square" data-page="1" aria-label="下一页" ${
         state.page === max ? 'disabled' : ''
       }>${icon('next')}</button></div>`
     : ''
 }</section>`;
}
const instructions =
  '请在当前项目的实际工作区使用 AgentGate，首次改动前登记任务范围，使用同一会话运行相关测试并在交付前检查。请给出风险位置、修复建议、测试证据和中文报告链接。';
function guide() {
  if (replayOnly) {
    $('content').innerHTML = `<section class="panel guide"><h2>Windows 本地代码复查</h2>
      <h3>01　先看示例</h3><p>回到 AgentGate 窗口，点击「体验示例」。正常情况下，虚构项目会出现 5 项提示。需要 Git for Windows，不需要连接 Codex。</p>
      <h3>02　检查自己的提交</h3><p>选择可信 Git 仓库根目录，点击「检查最近一次提交」。只比较最近一次提交和第一父提交，不包含未提交的改动，不运行测试。</p>
      <h3>Claude Code / Cursor · 桌面预览版</h3><p>从桌面窗口选择助手，确认接入并重启助手。提交提示时记录基线，任务结束后刷新检查记录。仅限选定的单仓库，不核对需求范围或执行测试。没有报告不等于通过。</p>
      <h3>03　查看风险</h3><p>在「检查记录」中点开报告，展开「变更文件」看每个文件的检查方式。仅路径表示没有分析内容，未命中规则也不保证业务正确。修复并提交后再检查。</p>
      <div class="actions"><button class="primary" data-view="1">查看检查记录</button></div></section>`;
    return;
  }
  $('content').innerHTML = `<section class="panel guide"><div class="intro"><div class="tile">${icon(
    'shield',
    26
  )}</div><div><h2>AgentGate · AI 编码质量检查</h2><p>检查改动有没有越界、公共配置是否影响其他模块、测试是否被削弱，以及测试证据是否还有效。</p></div></div>
 ${
   demo
     ? '<p class="callout">这是独立的交互样例，不连接你的仓库，也不代表真实客户数据。源码版使用说明见 README。</p>'
     : ''
 }
 <h3>Claude Code / Cursor · 桌面预览版</h3><p>从桌面窗口选择助手，确认接入并重启助手。提交提示时记录基线，任务结束后刷新检查记录。仅限选定的单仓库，不核对需求范围或执行测试。没有报告不等于通过。</p>
 <h3>01　Codex：选定项目和任务</h3><p>在已接入 AgentGate 的 Codex 项目里打开新对话。先说清需求和允许修改的范围，再附上下面这段话。</p>
 <div class="prompt"><p id="prompt">${instructions}</p><button data-act="copyPrompt">${icon(
    'copy'
  )}复制指令</button></div>
 <h3>02　核对改动与测试</h3><p>打开「检查记录」，点开报告，展开「变更文件」查看每个文件的检查方式。Python 使用语法树，C# 使用 Roslyn，Java、JavaScript 和 TypeScript 使用词法规则。仅路径表示没有分析文件内容。静态检查不会运行测试；测试证据目前只支持 .NET。</p>
 <h3>03　再决定能不能交付</h3><p>高风险先核对所有受影响调用方并专项回归；需复核由人判断；检查不完整先补查。未命中规则不保证业务正确。修复后在原会话和工作区重新检查，不要重建基线。</p>
 <div class="actions"><button class="primary" ${demo ? 'data-act="tour"' : 'data-view="2"'}>${
    demo ? '体验检查流程' : '查看风险清单'
  }${icon('arrow')}</button>${sharing()}</div></section>`;
}
const coverageSummary = (r) => r.coverage?.summary || (demo ? '示例未记录覆盖范围' : '旧报告未记录覆盖范围，请重新检查');
function coverageRows(r) {
  const files = new Map((r.coverage?.files || []).map((f) => [f.path, f]));
  return r.changed_files.map((path) => {
    const file = files.get(path);
    const label = file ? [file.language, file.method].filter(Boolean).join(' · ') : '未记录';
    return { path, label, checked: file?.status === 'checked' };
  });
}
function coveragePanel(r) {
  const rows = coverageRows(r);
  return `<h3>静态检查覆盖</h3><p>${esc(coverageSummary(r))}</p>
    <p>静态检查不代表测试通过。${rows.some((f) => !f.checked) ? '仅路径、未完成或未记录的文件需人工核对。' : ''}</p>
    ${rows.length ? `<details class="coverage"><summary>变更文件 · ${rows.length} 个</summary>${rows.map(
      (f) => `<code><span class="${f.checked ? '' : 'orange'}">${esc(f.label)}</span>${esc(f.path)}</code>`
    ).join('')}</details>` : ''}`;
}
function detail(r, tour = false) {
  if ($('toast')) document.body.append($('toast'));
  selected = r;
  const { test: t, build: b } = r.evidence,
    delta = r.delta,
    dlg = $('drawer');
  const explanation = {
    HIGH_RISK: '建议暂停交付，先评估影响范围并专项回归。',
    REVIEW: '请人工确认这些变更是否符合任务预期。',
    INCOMPLETE: '存在未完成的检查，请补查后再评估。',
    NO_FINDINGS: '已配置的规则没有命中，不代表业务验收通过。',
  };
  const deltas = ['新增', '仍存在', '已解决'].map((k) => `${k} ${delta[k].length}`).join('　');
  const scopeText = replay(r)
    ? '仅静态比较历史提交与第一父提交，不验证需求和测试。'
    : `声明范围：${(r.scope.paths || []).join('、') || '未登记'}${
        r.scope.exclude?.length ? '；排除：' + r.scope.exclude.join('、') : ''
      }`;
  dlg.innerHTML = `<div class="bar"><h2>${tour ? '体验检查流程' : '检查详情'}${
    demo ? ' · 演示' : ''
  }</h2><button class="square" data-act="close" aria-label="关闭详情">${icon(
    'x',
    19
  )}</button></div><section class="body">
 ${tour ? walkthrough(tour) : ''}
 ${badge(r)}<h2 class="dt">${esc(title(r))}</h2><p>${esc(r.repo)}　·　${esc(
    r.checked_at
  )}</p><p class="callout">${explanation[outcome(r)]}${
    !r.complete && r.result === 'HIGH_RISK' ? ' 同时存在检查遗漏，需要补查。' : ''
  }</p>
 ${coveragePanel(r)}
 <h3>风险与建议 · ${r.findings.length}</h3><p>${esc(deltas)}</p>
 ${r.findings
   .map(
     (f) =>
       `<article class="finding ${f.level === 'H' ? 'danger' : ''}"><small>${esc(f.level)} 级　${esc(
         f.rule
       )}　·　${esc(f.layer || '工作区')}</small><h4>${esc(f.message)}</h4>${
         f.path ? `<code>${esc(f.path)}${f.line ? ':' + esc(f.line) : ''}</code>` : ''
       }<p>${esc(f.advice)}</p></article>`
   )
   .join('')}
 <h3>测试证据</h3><p>${
   replay(r)
     ? '历史回放未执行测试。'
     : t
     ? `.NET：通过 ${esc(t.passed)}　失败 ${esc(t.failed)}　跳过 ${esc(t.skipped)}　退出码 ${esc(
         t.exit_code
       )}`
     : '本次报告无测试用例记录。'
 }${
    b ? ' 构建退出码 ' + esc(b.exit_code) : ''
  }</p>
 <h3>检查范围</h3><p>${esc(scopeText)}</p>${r.extensions
    .map((e) => `<p>扩展：${esc(e.paths.join('、'))} · ${esc(e.reason)}</p>`)
    .join('')}<p>基线：${esc(r.base.slice(0, 12))}</p>
 <p class="id">报告编号　${esc(
   r.id
 )}</p><div class="actions"><button class="primary" data-act="download">${icon(
    'download'
  )}保存报告</button><button data-act="copy">${icon('copy')}复制处理建议</button></div>
 ${
   tour
     ? '<button class="text" data-view="3">如何在自己的项目使用？ ' + icon('arrow') + '</button>'
     : ''
 }</section>`;
  if (!dlg.open) dlg.showModal();
  dlg.scrollTop = 0;
}
function reportText(r) {
  return [
    demo ? 'AgentGate · 虚构演示数据' : 'AgentGate · 本机报告，请勿公开转发',
    r.title,
    r.repo + ' · ' + r.checked_at,
    r.result + (!r.complete ? ' · 检查不完整' : ''),
    `静态检查覆盖：${coverageSummary(r)}（不代表测试通过）`,
    ...r.findings.map(
      (f) =>
        `[${f.level}] ${f.message} ${f.path || ''}${f.line ? ':' + f.line : ''}\n建议：${f.advice}`
    ),
    `测试：${testLabel(r)}`,
    JSON.stringify(r.evidence),
    `范围：${JSON.stringify(r.scope)}`,
    `扩展：${JSON.stringify(r.extensions)}`,
    `问题变化：${JSON.stringify(r.delta)}`,
    `编号：${r.id} · 基线：${r.base}`,
    '变更文件：',
    ...coverageRows(r).map((f) => `[${f.label}] ${f.path}`),
    '仅供复核，不代表业务验收通过。',
  ].join('\n');
}
function notify(text) {
  const node = $('toast');
  ($('drawer').open ? $('drawer') : document.body).append(node);
  node.textContent = text;
  node.classList.add('visible');
  clearTimeout(noticeTimer);
  noticeTimer = setTimeout(() => node.classList.remove('visible'), 2300);
}
async function copy(text) {
  try {
    await navigator.clipboard.writeText(text);
    notify('已复制');
  } catch {
    const ta = document.createElement('textarea');
    ta.value = text;
    ($('drawer').open ? $('drawer') : document.body).append(ta);
    ta.select();
    const ok = document.execCommand('copy');
    if (ok) ta.remove();
    notify(ok ? '已复制' : '请手动复制所选文本');
  }
}
function go(view, options = {}) {
  if ($('drawer').open) $('drawer').close();
  Object.assign(state, { view, q: '', page: 1, day: '', latest: false, status: 'all' }, options);
  draw();
  window.scrollTo(0, 0);
}
document.addEventListener('change', (e) => {
  if (e.target.tagName !== 'SELECT') return;
  const id = e.target.id;
  state[id] = id === 'days' ? Number(e.target.value) : e.target.value;
  state.page = 1;
  state.day = '';
  draw();
});
document.addEventListener('input', (e) => {
  if (e.target.id === 'query') {
    state.page = 1;
    state.q = e.target.value;
    table();
  }
});
$('drawer').addEventListener('close', () => {
  const node = $('toast');
  if (node) {
    node.classList.remove('visible');
    document.body.append(node);
  }
});
document.addEventListener('click', (e) => {
  if (e.target === $('drawer') && e.clientX < $('drawer').getBoundingClientRect().left)
    return $('drawer').close();
  const btn = e.target.closest('button');
  if (!btn) return;
  const d = btn.dataset;
  if ('view' in d) return go(Number(d.view));
  if ('row' in d) return detail(current[Number(d.row)]);
  if (d.page) {
    state.page += Number(d.page);
    table();
    return window.scrollTo(0, 0);
  }
  if (d.day) return go(1, { day: d.day });
  if ('metric' in d) return go(d.metric ? 2 : 1, { status: d.metric || 'all' });
  if (d.slice) return go(1, { latest: true, status: d.slice });
  switch (d.act) {
    case 'tour':
      return detail(data[0], true);
    case 'fix':
      if (demo) return detail(repaired(data[0]), 'fixed');
      return;
    case 'reset':
      return go(state.view, { group: 'all', days: 30, source: 'all' });
    case 'refresh':
      return refresh(true);
    case 'close':
      return $('drawer').close();
    case 'copyPrompt':
      return copy(instructions);
    case 'copy':
      return copy(
        [
          demo ? '虚构演示' : '本机检查',
          title(selected),
          `静态检查覆盖：${coverageSummary(selected)}（不代表测试通过）`,
          ...selected.findings.map(
            (f) => `${f.path || ''}${f.line ? ':' + f.line : ''} ${f.message}：${f.advice}`
          ),
          testLabel(selected),
          '请在原工作区复核，完成后重新检查。',
        ].join('\n')
      );
    case 'download': {
      const a = document.createElement('a');
      a.href = URL.createObjectURL(
        new Blob([reportText(selected)], { type: 'text/plain;charset=utf-8' })
      );
      a.download = `AgentGate-${selected.id}.txt`;
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 3000);
      break;
    }
  }
});
async function refresh(clicked = false) {
  try {
    const rows = await loadData();
    data = rows;
    if (!rows.some((r) => String(r.group) === state.group)) state.group = 'all';
    loaded = new Date().toTimeString().slice(0, 5);
    $('error').textContent = '';
    draw();
    if (clicked) notify('已刷新检查记录');
  } catch {
    if (!$('mast').childElementCount) {
      nav();
      head();
    }
    $('error').textContent = '更新失败，当前页面可能不是最新结果。请确认控制台正在运行，再点击刷新。';
  }
}
refresh();
