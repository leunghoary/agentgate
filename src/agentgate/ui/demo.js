const demo = true;
function workspace() {
  return `<span class="env sample">${icon(
    'box'
  )}虚构数据</span><button class="primary" data-act="tour">${icon('play')}体验检查流程</button>`;
}
function sharing() {
  return '';
}
async function loadData() {
  // Independent, deterministic fixtures. Dates are relative to the viewer's local clock.
  const projects = ['orbit-shop', 'lumen-api', 'atlas-worker'];
  const tasks = [
    '优化订单服务查询性能',
    '优化商品搜索结果排序',
    '修复优惠券过期时间判断',
    '更新仓库同步任务',
    '重构支付回调处理逻辑',
    '新增会员积分明细查询',
    '拆分订单导出任务',
    '调整库存扣减策略',
    '修复物流状态同步',
    '优化批量导入校验',
    '增加门店地址筛选',
    '重试异常退款任务',
    '统一结算金额精度',
    '调整订单列表分页',
    '更新库存预警通知',
  ];
  const modules = [
    'Orders',
    'Search',
    'Coupons',
    'Sync',
    'Payment',
    'Points',
    'Export',
    'Stock',
    'Logistics',
    'Import',
    'Stores',
    'Refund',
    'Billing',
    'Query',
    'Alerts',
  ];
  const counts = [
    12, 18, 10, 21, 17, 9, 14, 19, 23, 12, 16, 20, 15, 9, 12, 17, 8, 19, 15, 13, 21, 17, 11, 15, 9,
    15, 11, 17, 10, 9,
  ];
  const rows = [];
  let i = 0;
  for (let day = 0; day < counts.length; day++) {
    for (let n = 0; n < counts[day]; n++, i++) {
      const date = new Date();
      date.setDate(date.getDate() - day);
      const mins = Math.max(0, (day ? 1230 : date.getHours() * 60 + date.getMinutes()) - n * 43);
      date.setHours(Math.floor(mins / 60), mins % 60, 0, 0);
      const m = i % tasks.length,
        name = modules[m],
        repo = projects[m % 3],
        id = `sample-${501 + i}`;
      const historical = i % 9 === 5,
        base = (0xab271b35 + i * 19331).toString(16),
        file = `src/${name}/${name}Service.cs`,
        test = `tests/${name}Tests.cs`;
      let risk =
        i === 0
          ? 'high'
          : i === 1
          ? 'clean'
          : i === 2
          ? 'review'
          : i === 3
          ? 'partial'
          : i % 17 === 0
          ? 'high'
          : i % 13 === 0
          ? 'partial'
          : i % 4 === 0
          ? 'review'
          : 'clean';
      const findings = [],
        files = [file, test],
        passed = 8 + ((i * 13) % 79);
      function add(rule, level, message, advice, path, line) {
        findings.push({
          rule,
          level,
          message,
          advice,
          path,
          line,
          id: `${id}-${findings.length}`,
          layer: historical ? '历史快照' : '工作区',
        });
      }
      if (risk === 'high') {
        files.push('src/Host/Program.cs');
        add(
          'dotnet.global_behavior',
          'H',
          `移除了 ${name} 服务的全局依赖注册`,
          `先核对所有使用 I${name}Service 的服务和后台任务。若是误删，恢复注册；若是有意调整，拆分变更并执行全量回归。`,
          files[2],
          48
        );
        if (!historical)
          add(
            'scope.outside',
            'M',
            '启动配置不在本次声明的范围内',
            '将公共配置单独提交，或确认改动必要性后补充扩展理由。',
            files[2],
            48
          );
      } else if (risk === 'review') {
        if (i % 3 === 2 || historical)
          add(
            'test.removed',
            'M',
            '删除了边界条件断言',
            '恢复断言或补充等价用例，重新运行测试。',
            test,
            92
          );
        else
          add(
            'evidence.missing',
            'M',
            '未找到与本次改动匹配的测试证据',
            '在任务工作区运行相关测试并重新检查。'
          );
      } else if (risk === 'partial')
        add(
          'incomplete.parse',
          'M',
          '变更文件未能完整解析',
          '确认文件编码和语法后重新检查，不能按通过处理。',
          file
        );
      const evidence =
        historical || findings.some((f) => f.rule === 'evidence.missing')
          ? {}
          : { test: { passed, failed: 0, skipped: 0, exit_code: 0 } };
      rows.push({
        id,
        repo,
        group: m % 3,
        task_id: historical ? 'replay-' + base : id,
        title: historical ? '历史回放 ' + base : tasks[m],
        checked_at: dayKey(date) + ' ' + [date.getHours(), date.getMinutes(), 0].map(pad).join(':'),
        base,
        changed_files: files,
        findings,
        evidence,
        complete: risk !== 'partial',
        result: { high: 'HIGH_RISK', partial: 'INCOMPLETE', review: 'REVIEW', clean: 'NO_FINDINGS' }[
          risk
        ],
        scope: historical ? {} : { paths: [`src/${name}/**`, test] },
        extensions: [],
        delta: { 新增: findings.map((x) => x.id), 已解决: [], 仍存在: [] },
      });
    }
  }
  return rows;
}

function walkthrough(step) {
  const fixed = step === 'fixed';
  return `<div class="walk"><b>${fixed ? '第 2 步 · 复查结果' : '第 1 步 · 找到越界改动'}</b>
    <p>${
      fixed
        ? '模拟撤回越界的全局配置修改，保留订单服务和测试。两项提示消失，仍需人工验收业务。此操作不修改任何文件。'
        : '假设你只让 AI 修改订单服务。8 项测试都通过了，但它还移除了全局注册。其他模块可能无法启动。'
    }</p>
    <button class="primary" data-act="${fixed ? 'tour' : 'fix'}">${
    fixed ? '对比修复前' : '模拟修复并复查'
  } ${icon(fixed ? 'history' : 'arrow', 15)}</button></div>`;
}
function repaired(r) {
  return {
    ...r,
    id: 'sample-recheck',
    title: r.title + ' · 模拟复查',
    findings: [],
    changed_files: r.changed_files.slice(0, 2),
    result: 'NO_FINDINGS',
    delta: { 新增: [], 仍存在: [], 已解决: r.findings.map((f) => f.id) },
  };
}
