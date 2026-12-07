import fs from 'node:fs';

const recentSource = new URL('../../recent5_20261120/results/benchmark01/recent_summary.json', import.meta.url);
const recent = JSON.parse(fs.readFileSync(recentSource, 'utf8'));
const panelKeys = ['PDPCDPG-D100', 'XTW-p100', 'GH-p100'];
const methodKeys = ['PyVRP', 'MVMoE', 'CaDA', 'RouteFinder', 'RRNCO'];
const methodNames = {PyVRP: 'PyVRP-HGS', MVMoE: 'MVMoE', CaDA: 'CaDA', RouteFinder: 'RouteFinder', RRNCO: 'RRNCO'};
const P = {
  blue: '#2C6E9F', red: '#D55E00', amber: '#C28A3A', ink: '#263445',
  gray: '#7F8C98', muted: '#667683', line: '#DCE2E7', pale: '#EAF2F8',
  light: '#F5F7F9', white: '#FFFFFF', gray2: '#B1BAC2'
};
const fmt = v => Math.abs(v).toLocaleString('en-US', {minimumFractionDigits: 2, maximumFractionDigits: 2});
const signed = v => (v >= 0 ? '+' : '−') + fmt(v);

function blend(a, b, fraction) {
  const aa = a.slice(1).match(/../g).map(v => parseInt(v, 16));
  const bb = b.slice(1).match(/../g).map(v => parseInt(v, 16));
  return '#' + aa.map((v, i) => Math.round(v + (bb[i] - v) * fraction).toString(16).padStart(2, '0')).join('');
}

function kit(s, c) {
  const t = (v, x, y, w, h = 31, z = 23, color = P.ink, bold = false, align = 'left', font = c.FONT) => c.text(s, v, x, y, w, h, z, color, bold, align, font);
  const box = (x, y, w, h, fill = P.white, stroke = 'none', geom = 'rect') => c.shape(s, x, y, w, h, fill, stroke, geom);
  const line = (x1, y1, x2, y2, color = P.line, width = 1, arrow = false, dash = false) => {
    const a = box(x1, y1, .1, .1, 'none'), b = box(x2, y2, .1, .1, 'none');
    const edge = s.shapes.connect(a, b, {kind: 'straight', line: {fill: color, width, style: dash ? 'dashed' : 'solid'}, ...(arrow ? {tail: {type: 'triangle', width: 'sm', length: 'sm'}} : {})});
    edge.bringToFront();
    return edge;
  };
  const node = (value, x, y, r = 17, color = P.blue, fill = P.white, size = 20) => {
    box(x - r, y - r, r * 2, r * 2, fill, color, 'ellipse');
    if (value !== '') t(String(value), x - r, y - r, r * 2, r * 2, size, color, true, 'center', c.NUM);
  };
  const panel = (label, x, y, w) => {
    t(label, x, y, w, 34, 25, P.ink, true);
    line(x, y + 42, x + w, y + 42, P.line, .9);
  };
  return {t, box, line, node, panel, NUM: c.NUM};
}

function note(s, value) {
  s.speakerNotes.append('\n' + value);
}

function smallRoute(k, x, y, w, h, color, variant = 0) {
  const points = [[0, .70], [.30, .18], [.63, .46], [1, .13]].map(([a, b]) => [x + a * w, y + b * h]);
  const orders = [[0, 1, 2, 3], [0, 2, 1, 3], [0, 1, 3, 2]];
  const order = orders[variant % orders.length];
  order.slice(1).forEach((n, i) => k.line(...points[order[i]], ...points[n], color, 1.6));
  points.forEach(p => k.node('', ...p, 3.5, color, P.white));
}

export function drawTaskObjective(s, c) {
  const k = kit(s, c), {t, box, line, node, NUM} = k;
  t('max U =', 77, 110, 180, 52, 36, P.ink, true, 'left', NUM);
  t('Σᵢ mᵢ P qᵢ', 265, 110, 295, 52, 36, P.blue, true, 'center', NUM);
  t('−', 570, 110, 50, 52, 36, P.ink, false, 'center', NUM);
  t('c', 681, 110, 28, 52, 36, P.gray, true, 'left', NUM);
  t('d', 705, 133, 20, 28, 22, P.gray, true, 'left', NUM);
  t('Σᵣ dᵣ', 731, 110, 141, 52, 36, P.gray, true, 'left', NUM);
  t('−', 883, 110, 50, 52, 36, P.ink, false, 'center', NUM);
  t('c', 1006, 110, 28, 52, 36, P.amber, true, 'left', NUM);
  t('f', 1030, 133, 20, 28, 22, P.amber, true, 'left', NUM);
  t('Σᵣ τᵣ', 1056, 110, 139, 52, 36, P.amber, true, 'left', NUM);
  [[265, 295, '品质折算交付价值', P.blue], [627, 245, '里程费用', P.gray], [940, 255, '制冷费用', P.amber]].forEach(([x, w, label, col]) => {
    line(x + 10, 169, x + w - 10, 169, col, 2);
    t(label, x, 177, w, 35, 25, col, false, 'center');
  });
  line(75, 231, 1200, 231, P.line);
  t('单仓、多车与客户归属', 75, 242, 510, 34, 25, P.ink, true);
  const points = [[155, 411], [245, 313], [376, 296], [504, 355], [475, 460], [345, 495], [252, 460], [323, 385], [411, 390]];
  const routes = [[0, 1, 2, 3, 0], [0, 7, 8, 4, 0], [0, 6, 5, 0]];
  const colors = [P.blue, P.red, P.amber];
  routes.forEach((route, r) => route.slice(1).forEach((v, j) => line(...points[route[j]], ...points[v], colors[r], 2, j === route.length - 2)));
  points.slice(1).forEach(([x, y], i) => node(i + 1, x, y, 17, colors[routes.findIndex(r => r.includes(i + 1))]));
  box(137, 393, 36, 36, P.ink, P.ink, 'diamond');
  t('仓库', 77, 439, 132, 30, 22, P.ink, true, 'center');
  t('100 客户 · K ≤ 100 · 空间结构示意', 75, 517, 510, 32, 22, P.muted, false, 'center');
  t('五类硬约束', 650, 242, 550, 34, 25, P.ink, true);
  const constraints = [
    ['容量', '每车总载重 ≤ 20 t'],
    ['时窗', '服务开始时刻位于客户时间窗'],
    ['品质', '服务完成时 qᵢ ≥ 0.8'],
    ['覆盖', '每个客户恰好服务一次'],
    ['回仓', '全部路线由原仓出发并合法回仓']
  ];
  constraints.forEach(([name, detail], i) => {
    const y = 287 + i * 48;
    t(name, 650, y, 90, 33, 24, P.blue, true);
    t(detail, 752, y, 448, 33, 23, P.ink);
    if (i < 4) line(650, y + 41, 1200, y + 41, P.line, .65);
  });
  line(75, 556, 1200, 556, P.line);
  t('qᵢ = 1 − k(T) · (tᵢˢ − tᵣᴰ)', 75, 565, 520, 37, 27, P.blue, false, 'left', NUM);
  t('P = 5/3 U/kg；里程 1 U/km；制冷 0.0972 U/(车·min)', 625, 567, 575, 35, 20, P.muted);
  note(s, '业务模型：publication_model_v1.json。品质龄以出库至服务完成计，t_i^s 为服务完成时刻；硬时间窗约束服务开始时刻。τ_r 为出库至回仓的总历时，含等待和服务。T=275 K，车辆启用费为0。空间网络为机制示意，不是实验案例坐标。');
}

export function drawReconstructionCombined(s, c) {
  const k = kit(s, c), {t, box, line, node, panel, NUM} = k;
  panel('(a) 普通重插：六种经济试选', 75, 111, 535);
  panel('(b) 跨车重构：顺序与分车', 665, 111, 535);
  line(635, 163, 635, 555, P.line, .9);
  box(122, 172, 438, 54, P.pale, P.blue);
  t('一次掩码预测 → 共享边分数 H', 132, 180, 418, 37, 26, P.blue, true, 'center');
  const xs = [201, 337, 473], cols = [P.gray, P.blue, P.red];
  ['距离排序', '原始热图', '校准热图'].forEach((v, i) => t(v, xs[i] - 10, 248, 132, 32, 22, cols[i], true, 'center'));
  ['贪心', 'regret-2'].forEach((v, row) => {
    const y = 297 + row * 75;
    t(v, 77, y + 12, 112, 35, row ? 21 : 23, P.ink, true, 'center', row ? NUM : c.FONT);
    xs.forEach((x, col) => {
      box(x - 9, y, 129, 64, P.light, P.line);
      smallRoute(k, x + 5, y + 15, 99, 36, cols[col], col + row);
    });
  });
  xs.forEach(x => line(x + 55, 438, x + 55, 454, P.gray, 1));
  line(xs[0] + 55, 454, xs[2] + 55, 454, P.gray, 1);
  line(xs[1] + 55, 454, xs[1] + 55, 469, P.blue, 1.6, true);
  box(105, 477, 480, 50, P.white, P.blue);
  t('arg max U(s) 选择重插组合', 115, 485, 460, 34, 26, P.blue, true, 'center');
  t('各试选 0.04 s；其余时段复用所选组合', 77, 537, 533, 29, 21, P.muted, false, 'center');

  const depot = [691, 225], rr = [[[739, 185], [802, 204]], [[745, 231], [809, 247]], [[729, 271], [785, 282]]];
  rr.forEach((ps, i) => {
    const color = [P.blue, P.red, P.gray][i];
    line(...depot, ...ps[0], color, 1.5);
    line(...ps[0], ...ps[1], color, 1.5);
    line(...ps[1], ...depot, color, 1.5);
    ps.forEach(p => node('', ...p, 5, color, P.white));
  });
  box(depot[0] - 7, depot[1] - 7, 14, 14, P.ink, P.ink, 'diamond');
  t('每 3 轮选取相近完整路线', 845, 177, 350, 35, 24, P.ink, true);
  t('2–4 条路线 · 客户总数 ≤24', 845, 217, 350, 34, 23, P.red);
  t('掩码补齐 40 客，预测边分数', 845, 257, 350, 32, 21, P.muted);
  t('拼接 / 反向 → 边分引导反转与搬移', 665, 309, 535, 34, 23, P.ink, true, 'center');
  const seqX = [710, 792, 874, 956, 1038, 1120];
  [[1, 2, 3, 4, 5, 6], [1, 2, 5, 6, 3, 4]].forEach((values, row) => {
    const y = 371 + row * 67;
    for (let i = 0; i < 5; i++) line(seqX[i] + 18, y, seqX[i + 1] - 18, y, P.gray2, 1.2, true);
    values.forEach((v, j) => node(v, seqX[j], y, 18, row ? [P.blue, P.blue, P.red, P.red, P.gray, P.gray][j] : P.blue));
  });
  line(1163, 371, 1179, 371, P.red, 1.5);
  line(1179, 371, 1179, 438, P.red, 1.5);
  line(1179, 438, 1150, 438, P.red, 1.5, true);
  box(682, 477, 507, 50, P.white, P.red);
  t('候选顺序 → 经济分车 → 最大 U', 692, 485, 487, 34, 24, P.red, true, 'center');
  t('可行连续分段；动态规划恢复路线', 665, 537, 535, 29, 21, P.muted, false, 'center');
  line(75, 575, 1200, 575, P.line);
  t('统一冷链约束与净效益评价，保留历史最好可行车队', 75, 582, 1125, 28, 24, P.ink, false, 'center');
  note(s, '机制来源：academic_frameworks.mjs、maskco_perishable_external_20261119/总报告.md。普通重构时段≤1.6秒；距离/原始热图/校准热图与贪心/regret-2组合成六种试选，各0.04秒。每3轮启动跨车重构，选择2–4条相近完整路线、至多24客；掩码补齐到40客后预测，候选访问顺序分别进行经济分车。图中节点和路线为机制示意。');
}

export function drawRecentEffects(s, c) {
  const {t, box, line, panel, NUM} = kit(s, c);
  panel('(a) 五项近期对照的分来源差值', 75, 111, 535);
  panel('(b) 三来源等权差与 95% 区间', 665, 111, 535);
  t('ΔU = MASKCO − 对照 / U', 75, 163, 535, 32, 23, P.ink, false, 'center', NUM);
  t('同一行对应同一方法；几何整簇重采样', 665, 163, 535, 32, 21, P.muted, false, 'center');
  const cellX = 246, cw = 119, rowTop = 229, rh = 58;
  ['丹麦', 'XTW', 'GH'].forEach((label, i) => t(label, cellX + i * cw, 198, cw - 2, 29, 24, [P.blue, P.red, P.amber][i], true, 'center'));
  const plotX = 704, plotW = 282, valueX = 1001, valueW = 199, max = 6500;
  const xx = value => plotX + plotW * value / max;
  t('配对差 / U', plotX, 198, plotW, 29, 22, P.muted, false, 'center');
  t('均值 [描述区间]', valueX, 198, valueW, 29, 21, P.muted, false, 'center');
  line(plotX, rowTop, plotX, 520, P.gray2, 1, false, true);
  const maxDelta = Math.max(...methodKeys.flatMap(m => panelKeys.map(key => recent.panels[key].paired[m].mean)));
  methodKeys.forEach((method, i) => {
    const top = rowTop + i * rh, mid = top + rh / 2;
    const closest = method === 'PyVRP', color = closest ? P.blue : P.gray;
    t(methodNames[method], 77, top, 164, rh - 2, 22, closest ? P.blue : P.ink, closest, 'left', NUM);
    panelKeys.forEach((key, j) => {
      const value = recent.panels[key].paired[method].mean;
      box(cellX + j * cw, top, cw - 2, rh - 2, blend(P.white, P.blue, .07 + .29 * value / maxDelta));
      t(signed(value), cellX + j * cw, top, cw - 2, rh - 2, 22, P.ink, closest, 'center', NUM);
    });
    const d = recent.equal_source[method];
    line(xx(d.ci95[0]), mid, xx(d.ci95[1]), mid, color, 2.2);
    line(xx(d.ci95[0]), mid - 7, xx(d.ci95[0]), mid + 7, color, 1.3);
    line(xx(d.ci95[1]), mid - 7, xx(d.ci95[1]), mid + 7, color, 1.3);
    box(xx(d.mean) - 5, mid - 5, 10, 10, color, color, 'ellipse');
    t(signed(d.mean), valueX, top + 1, valueW, 29, 24, closest ? P.blue : P.ink, true, 'center', NUM);
    t('[' + fmt(d.ci95[0]) + ', ' + fmt(d.ci95[1]) + ']', valueX, top + 29, valueW, 26, 20, P.muted, false, 'center', NUM);
  });
  line(plotX, 531, plotX + plotW, 531, P.gray, 1);
  [0, 3000, 6000].forEach(v => {line(xx(v), 531, xx(v), 537, P.gray, 1); t(String(v), xx(v) - 35, 540, 70, 25, 20, P.muted, false, 'center', NUM);});
  t('底色共用尺度，数值均取两位小数', 75, 536, 535, 31, 21, P.muted, false, 'center');
  line(75, 578, 1200, 578, P.line);
  t('27 个案例 × 3 个种子；来源内按几何等权，三个来源各占 1/3。', 75, 583, 1125, 27, 23, P.ink, false, 'center');
  note(s, '数据来源：' + recentSource.pathname + '。近期同期六法实验：540总终点含低重叠复核，本页仅用27例主面板。区间按每个来源整个几何有放回重采样20000次，三个来源各1/3。图中区间为描述面板几何变异，不是训练随机性区间。正值表示完整MASKCO方法高于对应近期方法；不将全部差额归因于热图。');
}

export function drawComponentEffects(s, c) {
  const {t, box, line, panel, NUM} = kit(s, c);
  const sources = ['丹麦', 'XTW', 'GH'];
  const splitHeat = [6.29, 96.04, 8.94], splitDistance = [29.76, 82.24, 26.64];
  const parts = [
    {name: '品质价值', values: [-14.05, 17.12, 3.32], color: P.blue},
    {name: '里程节省', values: [12.18, 10.57, 18.89], color: P.gray},
    {name: '制冷节省', values: [.92, 1.66, 8.02], color: P.amber}
  ];
  const totals = [-.95, 29.35, 30.22];
  panel('(a) 加入经济分车的版本增益', 75, 111, 535);
  panel('(b) 热图相对距离的收益构成', 665, 111, 535);
  t('热图：ORDER_SPLIT − HYBRID', 75, 163, 535, 29, 21, P.blue, false, 'left', NUM);
  t('距离：ORDER_SPLIT_D − HYBRID_D', 75, 196, 535, 29, 21, P.red, false, 'left', NUM);
  parts.forEach((part, i) => {
    const x = 666 + i * 176;
    box(x, 171, 18, 12, part.color);
    t(part.name, x + 25, 161, 149, 32, 21, P.ink);
  });
  t('各分项改善 / U', 747, 201, 344, 30, 22, P.muted, false, 'center');
  t('合计 / U', 1103, 201, 95, 30, 22, P.muted, false, 'center');

  const lx = 214, lw = 344, lmax = 110;
  sources.forEach((source, i) => {
    const y = 281 + i * 93;
    t(source, 78, y - 18, 108, 36, 25, P.ink, true, 'center');
    [[splitHeat[i], P.blue, -15], [splitDistance[i], P.red, 15]].forEach(([value, col, off]) => {
      box(lx, y + off - 9, value / lmax * lw, 18, col);
      t(signed(value), lx + value / lmax * lw + 8, y + off - 15, 84, 30, 22, col, true, 'left', NUM);
    });
  });
  line(lx, 244, lx, 508, P.gray2, .9);
  line(lx, 519, lx + lw, 519, P.gray, .9);
  [0, 50, 100].forEach(value => {
    const x = lx + value / lmax * lw;
    line(x, 519, x, 525, P.gray, .9);
    t(String(value), x - 30, 531, 60, 26, 20, P.muted, false, 'center', NUM);
  });

  const rx = 775, rw = 310, min = -20, max = 40;
  const xx = value => rx + (value - min) / (max - min) * rw;
  const zero = xx(0);
  line(zero, 244, zero, 508, P.gray2, 1, false, true);
  sources.forEach((source, i) => {
    const y = 281 + i * 93;
    t(source, 665, y - 14, 78, 29, 23, P.ink, true, 'center');
    parts.forEach((part, j) => {
      const value = part.values[i], yy = y + (j - 1) * 25;
      box(Math.min(zero, xx(value)), yy - 7, Math.abs(xx(value) - zero), 14, part.color);
      const labelX = value < 0 ? xx(value) - 84 : xx(value) + 7;
      t(signed(value), labelX, yy - 14, 78, 28, 20, part.color, true, value < 0 ? 'right' : 'left', NUM);
    });
    t(signed(totals[i]), 1095, y - 16, 105, 32, 24, P.ink, true, 'center', NUM);
  });
  line(rx, 519, rx + rw, 519, P.gray, .9);
  [-20, 0, 20, 40].forEach(value => {
    const x = xx(value);
    line(x, 519, x, 525, P.gray, .9);
    t(String(value), x - 30, 531, 60, 26, 20, P.muted, false, 'center', NUM);
  });
  line(635, 162, 635, 564, P.line, .9);
  line(75, 578, 1200, 578, P.line);
  t('历史同批三来源结果；版本增益与热图信息增量分别度量。', 75, 583, 1125, 27, 23, P.ink, false, 'center');
  note(s, '数据来源：maskco_perishable_external_20261119/reserved_validation/RESULTS.md；对应build_recent_deck.mjs的版本消融与成本分解页。左图ORDER_SPLIT−HYBRID为[6.29,96.04,8.94]U；距离版本为[29.76,82.24,26.64]U。右图各项为ORDER_SPLIT−ORDER_SPLIT_D的品质价值差、里程成本节省、制冷成本节省。分项显示两位小数，合计使用原始精度的总净效益差，GH显示分项相加可能差0.01U。全部为旧批同期结果，不与近期MASKCO重跑分数混算。');
}
