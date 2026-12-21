const demo = false;
async function loadData() {
  const res = await fetch('./reports', {
    cache: 'no-store',
    headers: { 'X-AgentGate': 'dashboard' },
  });
  if (!res.ok) throw new Error('无法读取报告');
  return res.json();
}
function workspace() {
  return `<span class="env">${icon(
    'lock'
  )}仅本机</span><a class="button primary" href="/demo.html" target="_blank" rel="noopener noreferrer">${icon(
    'play'
  )}查看演示版</a>`;
}
function sharing() {
  return `<a class="button" href="/demo.html" download="AgentGate-演示版.html">${icon(
    'download'
  )}保存离线演示版</a>`;
}
