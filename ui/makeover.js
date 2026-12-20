'use strict';
// Visual layer: home screen, step sidebar, icons and tax-themed watermarks.
// It reuses the question, estimate and filing views from guided.js, so all
// calculation and validation logic stays where it is tested.
screen = 'home';
const legacyRender = render;

const ICONS = {
  home: '<path d="M3 11l9-7 9 7"/><path d="M5 10v10h14V10"/><path d="M10 20v-6h4v6"/>',
  sources: '<path d="M8 6h13M8 12h13M8 18h13"/><circle cx="4" cy="6" r="1"/><circle cx="4" cy="12" r="1"/><circle cx="4" cy="18" r="1"/>',
  freelance: '<rect x="4" y="5" width="16" height="11" rx="1.5"/><path d="M2 19h20"/>',
  business: '<path d="M4 9l1.5-5h13L20 9"/><path d="M4 9a2.7 2.7 0 0 0 5.3 0 2.7 2.7 0 0 0 5.4 0 2.7 2.7 0 0 0 5.3 0"/><path d="M5 11v9h14v-9"/><path d="M10 20v-5h4v5"/>',
  salary: '<rect x="3" y="7" width="18" height="13" rx="2"/><path d="M8 7V5a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/><path d="M3 13h18"/>',
  india: '<path d="M3 3v18h18"/><path d="M7 15l4-4 3 3 6-6"/><path d="M16 8h4v4"/>',
  foreign: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18"/><path d="M12 3a14 14 0 0 1 0 18a14 14 0 0 1 0-18"/>',
  assets: '<rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="12" cy="12" r="3.5"/><path d="M12 7.5v1M12 15.5v1M16.5 12h-1M8.5 12h-1"/>',
  interest: '<path d="M3 10l9-6 9 6"/><path d="M5 10v8M9 10v8M15 10v8M19 10v8"/><path d="M3 20h18"/>',
  trading: '<path d="M7 4v16M17 4v16"/><rect x="5" y="8" width="4" height="7" rx="1"/><rect x="15" y="6" width="4" height="9" rx="1"/>',
  losses: '<path d="M3 3v18h18"/><path d="M7 8l4 4 3-3 6 6"/><path d="M16 15h4v-4"/>',
  payments: '<path d="M6 3h12v18l-3-2-3 2-3-2-3 2z"/><path d="M9 8h6M9 12h6"/>',
  deductions: '<path d="M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z"/><path d="M9 12l2 2 4-4"/>',
  sales: '<path d="M4 20V9l8-5 8 5v11"/><path d="M9 20v-6h6v6"/><path d="M16 4l4 0 0 4"/><path d="M20 4l-5 5"/>',
  property: '<path d="M3 11l9-7 9 7"/><path d="M5 10v10h14V10"/><circle cx="12" cy="14" r="2"/><path d="M12 16v3"/>',
  other: '<circle cx="5" cy="12" r="1.3"/><circle cx="12" cy="12" r="1.3"/><circle cx="19" cy="12" r="1.3"/>',
  finish: '<path d="M5 21V4"/><path d="M5 4h11l-2 4 2 4H5"/>',
  result: '<rect x="5" y="2.5" width="14" height="19" rx="2"/><rect x="8" y="5.5" width="8" height="4" rx="1"/><path d="M8.5 13h.01M12 13h.01M15.5 13h.01M8.5 16.5h.01M12 16.5h.01M15.5 16.5h.01"/>',
  file: '<path d="M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9z"/><path d="M14 3v6h6"/><path d="M9 15l2 2 4-4"/>',
  doc: '<path d="M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9z"/><path d="M14 3v6h6"/><path d="M12 18v-6M9.5 14.5L12 12l2.5 2.5"/>',
  rules: '<path d="M12 4v16M7 20h10M5 8h14"/><path d="M5 8l-3 6a3 3 0 0 0 6 0zM19 8l-3 6a3 3 0 0 0 6 0z"/>',
  lock: '<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/>',
  calendar: '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M3 10h18M8 3v4M16 3v4"/>',
  spark: '<path d="M12 3v4M12 17v4M3 12h4M17 12h4M6 6l2.5 2.5M15.5 15.5L18 18M18 6l-2.5 2.5M8.5 15.5L6 18"/>',
  returns: '<path d="M4 7h16M4 12h16M4 17h10"/>',
  check: '<path d="M5 12l4 4 10-10"/>',
  arrow: '<path d="M5 12h14M13 6l6 6-6 6"/>',
};
function ic(name, cls = '') {
  return `<svg class="ic ${cls}" viewBox="0 0 24 24" aria-hidden="true" focusable="false">${ICONS[name] || ICONS.other}</svg>`;
}

// Faint, decorative tax motifs in the page margins (hidden on small screens and in print).
const WATERMARKS = `<div class="tx-watermarks" aria-hidden="true">
 <svg class="wm wm-sheet" viewBox="0 0 160 210"><path d="M10 6h104l36 36v160a6 6 0 0 1-6 6H10a6 6 0 0 1-6-6V12a6 6 0 0 1 6-6z"/><path d="M114 6v36h36"/><text x="22" y="46">ITR</text><path d="M22 70h110M22 88h110M22 106h80M22 136h50M92 136h40M22 154h50M92 154h40M22 172h50M92 172h40"/><rect x="22" y="186" width="12" height="12" rx="2"/><path d="M25 192l3 3 5-6"/></svg>
 <svg class="wm wm-rupee" viewBox="0 0 100 120"><text x="50" y="100" text-anchor="middle">₹</text></svg>
 <svg class="wm wm-calc" viewBox="0 0 120 160"><rect x="6" y="6" width="108" height="148" rx="12"/><rect x="20" y="20" width="80" height="30" rx="5"/><text x="94" y="43" text-anchor="end">₹ 0</text><g>${[0, 1, 2].map(r => [0, 1, 2, 3].map(c => `<rect x="${20 + c * 21}" y="${64 + r * 27}" width="15" height="19" rx="4"/>`).join('')).join('')}</g><rect x="20" y="145" width="0" height="0"/></svg>
 <svg class="wm wm-coins" viewBox="0 0 120 120"><ellipse cx="60" cy="96" rx="44" ry="13"/><path d="M16 96v-12M104 96v-12"/><ellipse cx="60" cy="84" rx="44" ry="13"/><path d="M16 84v-12M104 84v-12"/><ellipse cx="60" cy="72" rx="44" ry="13"/><path d="M16 72v-12M104 72v-12"/><ellipse cx="60" cy="60" rx="44" ry="13"/><text x="60" y="66" text-anchor="middle">₹</text></svg>
 <svg class="wm wm-percent" viewBox="0 0 100 100"><path d="M78 18L22 82"/><circle cx="28" cy="28" r="12"/><circle cx="72" cy="72" r="12"/></svg>
 <svg class="wm wm-rupee2" viewBox="0 0 100 120"><text x="50" y="100" text-anchor="middle">₹</text></svg>
</div>`;

function heroArt(figure = '₹0', caption = '') {
  const size = figure.length > 9 ? 11 : figure.length > 7 ? 13 : 15;
  return `<svg viewBox="0 0 300 230" class="hero-art">
  <defs><linearGradient id="hg1" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#ffffff"/><stop offset="1" stop-color="#eaf3ec"/></linearGradient>
  <linearGradient id="hg2" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#f6d488"/><stop offset="1" stop-color="#e2b04f"/></linearGradient></defs>
  <ellipse cx="150" cy="212" rx="128" ry="12" fill="#1d5d3c" opacity=".08"/>
  <g transform="rotate(-7 110 110)"><rect x="52" y="38" width="128" height="164" rx="10" fill="url(#hg1)" stroke="#bcd3c2"/><rect x="66" y="56" width="52" height="10" rx="5" fill="#256b5b"/><path d="M66 82h98M66 98h98M66 114h70M66 140h40M118 140h46M66 156h40M118 156h46M66 172h40M118 172h46" stroke="#c9dacd" stroke-width="5" stroke-linecap="round"/></g>
  <g><rect x="150" y="60" width="96" height="128" rx="12" fill="#14283e"/><rect x="162" y="73" width="72" height="26" rx="6" fill="#71dcc0" opacity=".9"/><text x="226" y="91" text-anchor="end" font-family="Segoe UI,Arial" font-size="${size}" font-weight="700" fill="#14283e">${esc(figure)}</text>${caption ? `<text x="198" y="56" text-anchor="middle" font-family="Segoe UI,Arial" font-size="9" font-weight="700" fill="#256b5b" letter-spacing=".6">${esc(caption.toUpperCase())}</text>` : ''}
  ${[0, 1, 2].map(r => [0, 1, 2].map(c => `<rect x="${163 + c * 24}" y="${110 + r * 24}" width="18" height="17" rx="4" fill="${c === 2 && r === 2 ? '#f2c46d' : '#2c4560'}"/>`).join('')).join('')}</g>
  <g><ellipse cx="92" cy="196" rx="30" ry="9" fill="url(#hg2)" stroke="#c99a3a"/><ellipse cx="92" cy="186" rx="30" ry="9" fill="url(#hg2)" stroke="#c99a3a"/><ellipse cx="92" cy="176" rx="30" ry="9" fill="url(#hg2)" stroke="#c99a3a"/><text x="92" y="181" text-anchor="middle" font-family="Segoe UI,Arial" font-size="11" font-weight="800" fill="#8a6418">₹</text></g>
  <g><circle cx="246" cy="58" r="22" fill="#256b5b"/><path d="M235 58l8 8 14-15" stroke="#fff" stroke-width="5" fill="none" stroke-linecap="round" stroke-linejoin="round"/></g>
 </svg>`;
}

function ring(pct) {
  const c = 2 * Math.PI * 22, off = c * (1 - pct);
  return `<svg class="ring" viewBox="0 0 54 54" aria-hidden="true"><circle cx="27" cy="27" r="22" class="ring-bg"/><circle cx="27" cy="27" r="22" class="ring-fg" stroke-dasharray="${c.toFixed(1)}" stroke-dashoffset="${off.toFixed(1)}"/></svg><span class="ring-label">${Math.round(pct * 100)}%</span>`;
}

function statusOf(r) {
  const actions = r.actions || r.blockers, cautions = r.cautions || [];
  return actions.length ? ['todo', `${actions.length} thing${actions.length === 1 ? '' : 's'} to finish`] : cautions.length ? ['draft', 'All answers in · draft'] : ['ready', 'Ready to file'];
}

// Income by head: fixed colour per head (validated categorical set), never re-assigned by rank.
const HEADS = [['business', 'Business & freelance', '#257de0', '#ffffff'], ['salary', 'Salary', '#f47230', '#1f1f1f'],
  ['gains', 'Capital gains', '#00b894', '#1f1f1f'], ['special', 'Crypto & winnings', '#f2a600', '#1f1f1f'],
  ['other', 'Dividends & interest', '#ee7fac', '#1f1f1f'], ['house', 'House property', '#008a17', '#ffffff']];

function glanceView(n) {
  const rows = (state.result?.plan?.statement || []).filter(r => r.section === 'income' && r.kind === 'item' && r.head && Number(r.amount) > 0);
  const by = {};
  rows.forEach(r => { by[r.head] = (by[r.head] || 0) + Number(r.amount); });
  const parts = HEADS.filter(([k]) => by[k] > 0).map(([k, label, color, ink]) => ({ k, label, color, ink, v: by[k] }));
  if (!parts.length) return '';
  const sum = parts.reduce((t, p) => t + p.v, 0), pct = v => v / sum * 100, fmt = v => v >= 1 ? Math.round(v) + '%' : '<1%';
  const paid = Number(n.payments) + Number(n.foreign_credit), bal = Number(n.estimated_balance);
  const flow = [['Total income', n.total_income, 'after losses and deductions'], ['Tax for the year', n.annual_tax, 'slab tax, special rates, rebate, cess'],
    ['Already paid & credits', paid, 'TDS, TCS, advance tax, foreign credit'], [bal < 0 ? 'Refund' : 'To pay', Math.abs(bal), Number(n.interest) + Number(n.fees) ? 'includes interest and fees' : 'rounded to ₹10']];
  return `<section class="home-panel glance" aria-labelledby="glance-title">
   <div class="panel-head"><h2 id="glance-title">Your year at a glance</h2><button class="text-button" data-guide="result">See the full computation →</button></div>
   <p class="panel-sub">Where your income comes from</p>
   <div class="seg-wrap"><div class="seg-bar" role="img" aria-label="Income by type: ${parts.map(p => `${p.label} ${fmt(pct(p.v))}`).join(', ')}">${parts.map(p => `<span class="seg" tabindex="0" style="flex:${p.v} 1 0;background:${p.color};color:${p.ink}" data-tip="${esc(p.label)} · ${inr(p.v)} · ${fmt(pct(p.v))} of income">${pct(p.v) >= 9 ? fmt(pct(p.v)) : ''}</span>`).join('')}</div><div class="seg-tip" role="tooltip" hidden></div></div>
   <ul class="seg-legend">${parts.map(p => `<li><i style="background:${p.color}"></i><span>${esc(p.label)}</span><b>${inr(p.v)}</b></li>`).join('')}</ul>
   <details class="seg-table"><summary>Show as a table</summary><table><thead><tr><th>Income type</th><th class="numeric">Amount</th><th class="numeric">Share</th></tr></thead><tbody>${parts.map(p => `<tr><td>${esc(p.label)}</td><td class="numeric">${inr(p.v)}</td><td class="numeric">${fmt(pct(p.v))}</td></tr>`).join('')}</tbody></table></details>
   <ol class="flow">${flow.map(([label, v, note], i) => `<li class="${i === 3 ? (bal < 0 ? 'refund' : bal > 0 ? 'due' : 'zero') : ''}"><span>${label}</span><strong>${inr(v)}</strong><small>${note}</small></li>`).join('')}</ol>
  </section>`;
}

function docsView() {
  const sel = new Set(state.guide.selected), g = state.data.guide, src = state.data.entries.map(e => e.evidence?.source || '').join(' | ');
  const stepDone = k => g.completed.includes(k);
  const items = [['AIS', 'Annual Information Statement: every income and TDS reported against your PAN', /Annual Information Statement|\bAIS\b/.test(src), 'ais']];
  if (sel.has('salary')) items.push(['Form 16', 'Salary and TDS, from each employer', /Form 16/.test(src), 'form16']);
  if (sel.has('india') || sel.has('trading') || sel.has('foreign')) items.push(['Broker & exchange reports', 'Gains, dividends, crypto and US stocks (Groww, INDmoney, CoinSwitch…)', / report/i.test(src), 'broker']);
  if (sel.has('foreign')) items.push(['Form 1042-S / Form 67 sheet', 'US tax on your dividends, for Form 67', ['yes', 'no'].includes(g.answers.form67), null]);
  if (sel.has('interest')) items.push(['Bank interest certificates', 'Savings and deposit interest', stepDone('interest'), null]);
  if (sel.has('freelance')) items.push(['Invoices & bank statements', 'What clients paid you in the year', stepDone('freelance'), null]);
  if (sel.has('business')) items.push(['Sales records / GST returns', 'Turnover, split into digital and cash', stepDone('business'), null]);
  if (sel.has('sales')) items.push(['Sale & purchase deeds', 'For each property or asset you sold', stepDone('sales'), null]);
  if (sel.has('property')) items.push(['Rent agreement / loan certificate', 'Rent received and home-loan interest', stepDone('property'), null]);
  items.push(['Form 26AS', 'Tax deducted and paid, to cross-check before filing', stepDone('payments'), null]);
  const done = items.filter(x => x[2]).length;
  return `<section class="home-panel docs" aria-labelledby="docs-title"><div class="panel-head"><h2 id="docs-title">Documents for this return</h2><span class="muted small">${done} of ${items.length} done</span></div>
   <ul class="doc-list">${items.map(([name, why, ok, read]) => `<li class="${ok ? 'ok' : ''}"><span class="doc-state" aria-hidden="true">${ok ? ic('check') : ''}</span><span class="doc-text"><strong>${name}</strong><small>${why}</small></span>${ok ? `<span class="doc-tag">${read ? 'Read' : 'Entered'}</span>` : read ? `<button class="btn compact" data-guide="doc" data-kind="${read}">Read it</button>` : '<span class="doc-tag todo">To do</span>'}</li>`).join('')}</ul></section>`;
}

function datesView() {
  const pl = state.result?.plan, d = pl?.deadline;
  if (!d) return '';
  const today = state.session.today || new Date().toISOString().slice(0, 10);
  const ev = [[`${yr().fy1}-03-31`, 'Income year ends', 'All of the year’s income is in']];
  if (pl.advance?.needed) pl.advance.instalments.forEach(i => ev.push([i.due, `Advance tax: ${Math.round(Number(i.share) * 100)}% of the year’s tax`, i.status === 'done' ? 'Paid' : i.status === 'missed' ? 'Missed: interest applies' : `${inr(i.pay)} to pay`]));
  ev.push([d.due_date, 'Return due date', 'File by this date to keep every option']);
  ev.push([d.belated_end, 'Last date for a belated return', 'A late fee applies; after this only ITR-U']);
  if (d.stage === 'filed') ev.push([d.revised_end, 'Last date to revise', 'Fix a mistake in the filed return']);
  ev.sort((a, b) => a[0].localeCompare(b[0]));
  const days = iso => Math.round((new Date(iso + 'T00:00:00') - new Date(today + 'T00:00:00')) / 864e5);
  let html = '', marked = false;
  for (const [iso, label, note] of ev) {
    if (!marked && iso >= today) { html += `<li class="today"><span class="t-dot"></span><span class="t-date">Today</span><span class="t-text"><strong>${fmtDate(today)}</strong></span></li>`; marked = true; }
    const n = days(iso);
    html += `<li class="${n < 0 ? 'past' : n <= 30 ? 'soon' : ''}"><span class="t-dot"></span><span class="t-date">${fmtDate(iso)}</span><span class="t-text"><strong>${label}</strong><small>${n < 0 ? 'Passed · ' : n === 0 ? 'Today · ' : `In ${n} day${n === 1 ? '' : 's'} · `}${note}</small></span></li>`;
  }
  if (!marked) html += `<li class="today"><span class="t-dot"></span><span class="t-date">Today</span><span class="t-text"><strong>${fmtDate(today)}</strong></span></li>`;
  return `<section class="home-panel dates" aria-labelledby="dates-title"><div class="panel-head"><h2 id="dates-title">Key dates</h2><span class="muted small">${esc(yr().year_line)}</span></div><ol class="timeline">${html}</ol></section>`;
}

function ideasView() {
  const ideas = (state.result?.plan?.savings || []).filter(i => i.horizon !== 'info' && (i.saving === null || Number(i.saving) >= 100)).slice(0, 3);
  if (!ideas.length) return '';
  return `<section class="home-ideas" aria-labelledby="ideas-title"><div class="panel-head"><h2 id="ideas-title" class="home-h2">Ways to save</h2><button class="text-button" data-guide="result">All ideas →</button></div>
   <div class="idea-row">${ideas.map(i => `<button class="idea-card" data-guide="result"><span class="idea-when ${i.horizon}">${i.horizon === 'this_return' ? 'This return' : 'Next year'}</span><strong>${esc(i.title)}</strong>${i.saving ? `<span class="idea-save">Up to ${inr(i.saving)}</span>` : ''}</button>`).join('')}</div></section>`;
}

function homeView() {
  const r = state.result, n = r.regimes[r.comparison_choice || 'new'], p = state.data.profile, sample = isSample(p.id);
  const steps = state.guide.steps, done = steps.filter(k => state.data.guide.completed.includes(k)).length;
  const next = steps.find(k => !state.data.guide.completed.includes(k));
  const bal = Number(n.estimated_balance), refund = bal < 0, d = r.plan?.deadline, status = statusOf(r);
  const started = state.data.guide.started, actions = (r.actions || r.blockers || []).length;
  const figure = inr(String(n.estimated_balance).replace(/^-/, '')), caption = refund ? 'Refund' : bal > 0 ? 'To pay' : 'Balance';
  const cta = sample
    ? `<button class="btn primary big" data-guide="start">Start my return ${ic('arrow')}</button><button class="btn big" data-guide="jump" data-key="sources">Explore the example</button>`
    : `<button class="btn primary big" ${next ? `data-guide="jump" data-key="${next}"` : 'data-guide="result"'}>${next ? (started ? 'Continue: ' : 'Start with: ') + esc(names[next]) : 'See my estimate'} ${ic('arrow')}</button>`;
  const facts = [refund ? `<b>${figure}</b> refund` : bal > 0 ? `<b>${figure}</b> to pay` : '<b>Nothing</b> more to pay',
    actions ? `<b>${actions}</b> thing${actions === 1 ? '' : 's'} to finish` : '<b>All answers in</b>',
    d && d.days_left !== null ? `<b>${d.days_left} days</b> to ${d.stage === 'belated' ? 'the belated deadline' : 'the due date'}` : d?.stage === 'filed' ? '<b>Filed</b>' : ''].filter(Boolean);
  const journey = [
    ['sources', 'Your details', 'Plain questions, one kind of income at a time, with help showing where each number is.', `${done} of ${steps.length} answered`, next ? `data-guide="jump" data-key="${next}"` : 'data-guide="questions"', done === steps.length],
    ['result', 'Your estimate', 'What you pay or get back, what is left to do, and ways to save tax.', status[1], 'data-guide="result"', status[0] === 'ready'],
    ['file', 'File it', 'The exact value for each portal schedule, and a checklist to file and e-verify.', (r.form || '').replace(' candidate', ''), 'data-guide="file"', false],
  ];
  return `<section class="home-hero">
   <div class="home-hero-text">
    <p class="eyebrow">${ic('spark')} ${esc(yr().year_line)}</p>
    <h1>${sample ? 'File your income-tax return with confidence' : `Your ${esc(yr().fy_label)} return`}</h1>
    <p class="lead">${sample ? 'Answer plain questions, see exactly what you owe or get back, then follow a step-by-step guide to file on the portal. Everything stays on this computer.' : `${p.name && p.name !== 'My return' ? esc(p.name) + ' · ' : ''}${done} of ${steps.length} steps answered. ${(r.form || '').replace(' candidate', '')} is the form for you.`}</p>
    ${sample ? '' : `<ul class="hero-facts">${facts.map(x => `<li>${x}</li>`).join('')}</ul>`}
    <div class="hero-actions">${cta}<button class="btn ghost big" data-guide="doc" data-kind="any">${ic('doc')} Read my documents</button></div>
   </div>
   <div class="home-hero-art" aria-hidden="true">${heroArt(figure, caption)}</div>
  </section>
  <section class="home-grid">
   <article class="home-card money ${refund ? 'refund' : bal > 0 ? 'due' : 'zero'}">
    <div class="home-card-top">${ic('result')}<span class="status-pill ${status[0]}">${status[1]}</span></div>
    <p class="home-card-label">${bal === 0 ? 'Nothing more to pay' : refund ? 'Estimated refund' : 'Still to pay'}</p>
    <p class="home-card-amount">${figure}</p>
    <p class="home-card-note">Tax for the year ${inr(n.annual_tax)} · paid ${inr(Number(n.payments) + Number(n.foreign_credit))}</p>
    <button class="text-button" data-guide="result">Open the estimate →</button>
   </article>
   <article class="home-card progress">
    <div class="home-card-top">${ic('sources')}<span class="muted small">Your details</span></div>
    <div class="ring-wrap">${ring(steps.length ? done / steps.length : 0)}</div>
    <p class="home-card-note">${done} of ${steps.length} question groups answered</p>
    <button class="text-button" ${next ? `data-guide="jump" data-key="${next}"` : 'data-guide="questions"'}>${next ? 'Next: ' + esc(names[next]) : 'Review answers'} →</button>
   </article>
   ${d ? `<article class="home-card deadline ${d.stage}">
    <div class="home-card-top">${ic('calendar')}<span class="muted small">Deadline</span></div>
    <p class="home-card-amount">${d.days_left === null ? (d.stage === 'filed' ? '✓' : '—') : d.days_left}<small>${d.days_left === null ? '' : ' days left'}</small></p>
    <p class="home-card-note">${esc(d.headline)}</p>
    <button class="text-button" data-guide="file">How to file →</button>
   </article>` : ''}
  </section>
  ${advanceView(true)}
  ${glanceView(n)}
  <div class="home-two">${docsView()}${datesView()}</div>
  ${ideasView()}
  <h2 class="home-h2">Three steps to filing</h2>
  <ol class="journey">${journey.map(([icon, title, text, meta, go, ok], i) => `<li class="${ok ? 'done' : ''}"><button ${go}><span class="journey-icon">${ic(icon)}<b>${i + 1}</b></span><strong>${title}</strong><span class="journey-text">${text}</span><span class="journey-meta">${ok ? ic('check', 'tick') : ''}${esc(meta || '')}</span></button></li>`).join('')}</ol>
  <h2 class="home-h2">Handy tools</h2>
  <div class="tools">
   <button class="tool" data-guide="doc" data-kind="any">${ic('doc')}<strong>Read documents & broker reports</strong><span>Form 16, AIS, and Groww / INDmoney / CoinSwitch reports, added up for you to check.</span></button>
   <button class="tool" data-guide="rules">${ic('rules')}<strong>Tax rules & updates</strong><span>Apply a due-date extension or a new rate.</span></button>
   <button class="tool" data-guide="manage">${ic('returns')}<strong>My returns</strong><span>Switch returns, start a new year, back up.</span></button>
   <button class="tool" data-guide="file">${ic('file')}<strong>What to type on the portal</strong><span>Schedule-by-schedule values and steps.</span></button>
  </div>
  <p class="trust">${ic('lock')} Stays on this computer · Encrypted vault · Rules checked against the Income Tax Department’s own calculator</p>`;
}

function bindHome() {
  const wrap = document.querySelector('.seg-wrap');
  if (!wrap) return;
  const tip = wrap.querySelector('.seg-tip');
  const show = el => { tip.textContent = el.dataset.tip; tip.hidden = false; const w = wrap.getBoundingClientRect(), b = el.getBoundingClientRect(); tip.style.left = Math.min(Math.max(b.left - w.left + b.width / 2, 90), w.width - 90) + 'px'; };
  wrap.querySelectorAll('.seg').forEach(el => { el.addEventListener('mouseenter', () => show(el)); el.addEventListener('focus', () => show(el)); el.addEventListener('mouseleave', () => { tip.hidden = true; }); el.addEventListener('blur', () => { tip.hidden = true; }); });
}

function rail() {
  const steps = state.guide.steps, done = state.data.guide.completed, actions = (state.result?.actions || []).length, d = state.result?.plan?.deadline;
  const item = (key, label, num, extra = '') => `<button class="rail-item ${screen === key ? 'current' : ''}" data-guide="${key}" ${screen === key ? 'aria-current="page"' : ''}>${ic(key)}<span>${num ? `<b>${num}</b> ` : ''}${label}</span>${extra}</button>`;
  return `<aside class="tx-rail" aria-label="Your return">
   <nav>
    ${item('home', 'Home')}
    <p class="rail-label"><b>1</b> Your details <span>${steps.filter(k => done.includes(k)).length}/${steps.length}</span></p>
    <ol class="rail-steps">${steps.map(k => `<li><button class="rail-step ${screen === 'questions' && question === k ? 'current' : ''} ${done.includes(k) ? 'done' : ''}" data-guide="jump" data-key="${k}" ${screen === 'questions' && question === k ? 'aria-current="step"' : ''}>${ic(k)}<span>${esc(names[k])}</span>${done.includes(k) ? ic('check', 'tick') : ''}</button></li>`).join('')}</ol>
    ${item('result', 'Your estimate', 2, actions ? `<span class="tab-badge" aria-label="${actions} to do">${actions}</span>` : '')}
    ${item('file', 'File it', 3)}
   </nav>
   <div class="rail-tools">
    <button class="rail-tool" data-guide="doc" data-kind="any">${ic('doc')}<span>Read documents</span></button>
    <button class="rail-tool" data-guide="rules">${ic('rules')}<span>Tax rules & updates</span></button>
   </div>
   ${d && d.days_left !== null ? `<div class="rail-deadline ${d.stage}">${ic('calendar')}<span><strong>${d.days_left} days</strong> to ${d.stage === 'belated' ? 'the belated deadline' : 'the due date'}</span></div>` : ''}
  </aside>`;
}

render = function () {
  if (!state.data || !state.guide) return;
  if (!state.guide.period) return legacyRender();
  const p = state.data.profile, steps = state.guide.steps, idx = steps.indexOf(question), sample = isSample(p.id);
  if (screen === 'questions' && idx < 0) question = steps[0];
  const doneCount = steps.filter(k => state.data.guide.completed.includes(k)).length;
  const tabs = [['home', 'Home'], ['questions', 'Your details'], ['result', 'Your estimate'], ['file', 'File it']];
  const questions = `<div class="question-progress"><div class="progress-wrap"><span>Step ${steps.indexOf(question) + 1} of ${steps.length} · <strong>${esc(names[question])}</strong></span><div class="progress-track" role="progressbar" aria-label="Questions answered" aria-valuemin="0" aria-valuemax="${steps.length}" aria-valuenow="${doneCount}"><i style="width:${Math.round(doneCount / steps.length * 100)}%"></i></div></div><details class="jump-menu"><summary>All steps ▾</summary><div>${steps.map((k, i) => `<button type="button" data-guide="jump" data-key="${k}" class="${k === question ? 'current' : ''}" ${k === question ? 'aria-current="step"' : ''}><span class="step-mark ${state.data.guide.completed.includes(k) ? 'done' : ''}" aria-hidden="true">${state.data.guide.completed.includes(k) ? '✓' : i + 1}</span>${esc(names[k])}</button>`).join('')}</div></details></div>
   <form id="guide-form" class="question-card"><input type="hidden" name="step" value="${question}">${focusTodo&&todoKey(focusTodo)===question?`<div class="todo-banner" role="status"><strong>What to fix here</strong><span>${esc(focusTodo)}</span><small>The highlighted question below is the one. Change it and press Continue.</small></div>`:''}${stepBody()}<div class="question-error" role="alert" id="question-error"></div><p class="save-note">Continue saves the amounts you reviewed. Blank required amounts remain unanswered.</p><div class="question-actions">${steps.indexOf(question) ? '<button type="button" class="btn" data-guide="back">← Back</button>' : '<span></span>'}<button class="btn primary" type="submit">${question === 'finish' ? 'See my estimate' : 'Continue →'}</button></div></form>`;
  const view = screen === 'home' ? homeView() : screen === 'questions' ? questions : screen === 'file' ? filingView() : resultView();
  document.body.dataset.screen = screen;
  document.querySelector('#app').innerHTML = `${WATERMARKS}<div class="guided-shell tx-shell">
  <header class="guided-header"><a class="simple-brand" href="#" data-guide="home">TaxoraX<span class="brand-dot"></span></a><span class="year-pill">${esc(yr().short || '')}</span><span class="offline-label">${ic('lock')} On this computer</span><button class="btn compact" data-guide="manage">${sample ? 'My returns' : esc(p.name)}</button>${state.session.unlocked ? '<button class="text-button" data-guide="lock">Lock</button>' : ''}</header>
  <div class="tx-layout">${rail()}
   <main id="main" class="guided-main" tabindex="-1">
    ${screen === 'home' ? '' : `<div class="year-line">${esc(yr().year_line).replace(' · ', ' <span>·</span> ')} <span>·</span> ${(state.result?.comparison_choice || 'new') === 'old' ? 'Old' : 'New'} regime</div>`}
    ${yr().provisional ? `<div class="gentle-note provisional-year"><strong>${esc(yr().fy_label)} is under the new Income-tax Act 2025.</strong> The rules for this year are copied from the previous year and not yet verified, and the department has not published final forms. Help text still uses 1961 section numbers (87A is now 156, 44ADA is 58, 139 is 263, 234F is 428).</div>` : ''}
    ${sample && screen !== 'home' ? `<div class="sample-strip"><span><strong>Try the example.</strong> Your changes here are temporary.</span><button type="button" data-guide="start">Start my return →</button></div>` : ''}
    <nav class="guided-tabs" aria-label="Workspace">${tabs.map(([k, l], i) => `<button data-guide="${k}" class="${screen === k ? 'active' : ''}" ${screen === k ? 'aria-current="page"' : ''}>${k === 'home' ? ic('home') : `<span class="tab-num" aria-hidden="true">${i}</span>`}<span class="${k === 'home' ? 'sr-only' : ''}">${l}</span>${k === 'result' && (state.result?.actions || []).length && screen !== 'result' ? `<span class="tab-badge" aria-label="${state.result.actions.length} to do">${state.result.actions.length}</span>` : ''}</button>`).join('')}</nav>
    <div class="tx-view">${view}</div>
    <footer class="guided-footer"><span>${sample ? 'Example only · not saved' : state.session.unlocked ? 'Saved steps are encrypted locally' : 'Vault locked'}</span><span><button class="text-button" data-guide="rules">Tax rules & updates</button> · <button class="text-button" data-guide="asset-help">Where do asset details go?</button></span></footer>
    <p class="made-by">Developed by <a href="https://github.com/Servzik" target="_blank" rel="noopener noreferrer">Servzik</a> · <a href="https://github.com/Servzik/TaxoraX" target="_blank" rel="noopener noreferrer">Source code</a> · <a href="https://github.com/Servzik/TaxoraX/blob/main/LICENSE" target="_blank" rel="noopener noreferrer">AGPL-3.0</a></p>
   </main>
  </div></div>`;
  if (screen === 'questions') decorateStep();
  showUpdateBanner();
  bindGuide();
  if (screen === 'home') bindHome();
};
