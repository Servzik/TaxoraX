'use strict';
// Illustrations for each question step, and the documents each step needs.
// Pure decoration (aria-hidden); every fact on the page is also in text.

const C = { green: '#256b5b', deep: '#1d4f44', mint: '#cfe8dc', aqua: '#71dcc0', paper: '#ffffff', edge: '#bcd3c2', line: '#c9dacd',
  navy: '#14283e', navy2: '#1f3a57', gold: '#f2c46d', gold2: '#f6d488', goldEdge: '#c99a3a', goldInk: '#8a6418',
  sand: '#fbf3df', coral: '#f08a6b', sky: '#d7e8f6', blue: '#257de0', leaf: '#9cc7a8', pink: '#f6b8c6', pinkEdge: '#d97a92' };

const ground = '<ellipse cx="120" cy="121" rx="98" ry="6" fill="#1d5d3c" opacity=".08"/>';
const rupeeCoin = (x, y, r = 18) => `<circle cx="${x}" cy="${y}" r="${r}" fill="${C.gold}" stroke="${C.goldEdge}" stroke-width="2"/><circle cx="${x}" cy="${y}" r="${r - 5}" fill="none" stroke="${C.goldEdge}" stroke-width="1.2" opacity=".6"/><text x="${x}" y="${y + r * .38}" text-anchor="middle" font-size="${r * 1.05}" font-weight="800" fill="${C.goldInk}">₹</text>`;
const lines = (x, ys, w, color = C.line, sw = 4) => ys.map((y, i) => `<path d="M${x} ${y}h${Array.isArray(w) ? w[i] : w}" stroke="${color}" stroke-width="${sw}" stroke-linecap="round"/>`).join('');
const house = (x, y, s = 1, fill = C.mint) => `<g transform="translate(${x} ${y}) scale(${s})"><path d="M0 34l46-34 46 34" fill="none" stroke="${C.green}" stroke-width="4" stroke-linejoin="round" stroke-linecap="round"/><rect x="10" y="30" width="72" height="50" rx="2" fill="${fill}" stroke="${C.green}" stroke-width="2.5"/><rect x="38" y="52" width="16" height="28" fill="${C.green}"/><rect x="18" y="40" width="14" height="12" rx="1.5" fill="#fff" stroke="${C.green}" stroke-width="2"/><rect x="60" y="40" width="14" height="12" rx="1.5" fill="#fff" stroke="${C.green}" stroke-width="2"/></g>`;
const candle = (x, top, bottom, o, c) => { const up = c < o; return `<path d="M${x} ${top}V${bottom}" stroke="${up ? C.green : C.coral}" stroke-width="2"/><rect x="${x - 5}" y="${Math.min(o, c)}" width="10" height="${Math.abs(o - c)}" rx="2" fill="${up ? C.green : C.coral}"/>`; };

const SCENES = {
  sources: `${ground}
   <g transform="rotate(-11 78 72)"><rect x="40" y="26" width="72" height="88" rx="8" fill="${C.paper}" stroke="${C.edge}"/><rect x="50" y="36" width="34" height="8" rx="4" fill="${C.gold}"/>${lines(50, [56, 67, 78], [52, 52, 36])}</g>
   <g transform="rotate(10 168 72)"><rect x="130" y="28" width="72" height="88" rx="8" fill="${C.paper}" stroke="${C.edge}"/>${house(144, 52, .58)}</g>
   <g><rect x="84" y="16" width="72" height="96" rx="8" fill="${C.paper}" stroke="${C.edge}"/><path d="M96 92l14-16 12 9 22-28" stroke="${C.green}" stroke-width="4" fill="none" stroke-linecap="round" stroke-linejoin="round"/><circle cx="144" cy="57" r="4.5" fill="${C.green}"/>${lines(96, [102], 48, C.line, 3)}</g>`,
  freelance: `${ground}
   <circle cx="44" cy="30" r="15" fill="${C.sky}" stroke="${C.blue}" stroke-width="2"/><path d="M29 30h30M44 15c-7 9-7 21 0 30M44 15c7 9 7 21 0 30" stroke="${C.blue}" stroke-width="1.6" fill="none"/>
   <rect x="50" y="32" width="106" height="66" rx="6" fill="${C.navy}"/><rect x="57" y="39" width="92" height="52" rx="3" fill="${C.navy2}"/>
   <path d="M80 56l-9 9 9 9M126 56l9 9-9 9M108 52l-11 26" stroke="${C.aqua}" stroke-width="3.5" fill="none" stroke-linecap="round" stroke-linejoin="round"/>
   <path d="M40 100h126l-8 8H48z" fill="#c9d6de"/>
   <g transform="rotate(6 188 70)"><rect x="162" y="24" width="56" height="76" rx="6" fill="${C.paper}" stroke="${C.edge}"/><text x="172" y="46" font-size="16" font-weight="800" fill="${C.green}">₹</text>${lines(172, [58, 68, 78], [36, 36, 22], C.line, 3.5)}<rect x="192" y="84" width="18" height="8" rx="4" fill="${C.aqua}"/></g>`,
  business: `${ground}
   <path d="M44 52h132v62H44z" fill="${C.paper}" stroke="${C.edge}" stroke-width="2"/>
   <path d="M38 30h144l8 22H30z" fill="${C.green}"/>${[0, 1, 2, 3, 4, 5].map(i => `<path d="M${30 + i * 26.7} 52a13.3 10 0 0 0 26.7 0" fill="${i % 2 ? C.mint : '#fff'}" stroke="${C.green}" stroke-width="1.5"/>`).join('')}
   <rect x="56" y="70" width="40" height="44" rx="2" fill="${C.sky}" stroke="${C.blue}" stroke-width="2"/><path d="M76 70v44" stroke="${C.blue}" stroke-width="1.5"/>
   <rect x="108" y="68" width="56" height="26" rx="3" fill="${C.sand}" stroke="#e2b04f" stroke-width="1.5"/><text x="136" y="86" text-anchor="middle" font-size="11" font-weight="800" fill="${C.goldInk}">OPEN</text>
   <rect x="182" y="62" width="40" height="52" rx="6" fill="${C.navy}"/><rect x="188" y="68" width="28" height="18" rx="3" fill="${C.aqua}"/><text x="202" y="81" text-anchor="middle" font-size="8" font-weight="800" fill="${C.navy}">UPI</text>
   ${[0, 1].map(r => [0, 1, 2].map(c => `<rect x="${188 + c * 10}" y="${92 + r * 9}" width="7" height="6" rx="1.5" fill="#2c4560"/>`).join('')).join('')}`,
  salary: `${ground}
   <g transform="rotate(-8 46 92)"><rect x="16" y="76" width="62" height="32" rx="4" fill="${C.mint}" stroke="${C.green}" stroke-width="1.5"/><circle cx="47" cy="92" r="9" fill="none" stroke="${C.green}" stroke-width="1.5"/><text x="47" y="96" text-anchor="middle" font-size="11" font-weight="800" fill="${C.green}">₹</text></g>
   <rect x="66" y="14" width="88" height="104" rx="8" fill="${C.paper}" stroke="${C.edge}"/><path d="M66 22a8 8 0 0 1 8-8h72a8 8 0 0 1 8 8v16H66z" fill="${C.green}"/><text x="78" y="31" font-size="11" font-weight="800" fill="#fff" letter-spacing=".5">FORM 16</text>
   ${lines(78, [52, 64, 76], [62, 62, 40])}<path d="M78 98h30" stroke="${C.green}" stroke-width="4" stroke-linecap="round"/><path d="M118 98h24" stroke="${C.gold}" stroke-width="4" stroke-linecap="round"/>
   <g transform="rotate(8 186 74)"><rect x="162" y="40" width="50" height="66" rx="7" fill="${C.sand}" stroke="#e2b04f"/><rect x="180" y="44" width="14" height="4" rx="2" fill="#e2b04f"/><circle cx="187" cy="64" r="9" fill="${C.gold}"/><path d="M173 92c4-11 24-11 28 0z" fill="${C.gold}"/></g>`,
  india: `${ground}
   <rect x="30" y="16" width="154" height="98" rx="10" fill="${C.paper}" stroke="${C.edge}"/><path d="M42 42h130M42 66h130M42 90h130" stroke="#eef1ec" stroke-width="2"/>
   ${candle(54, 60, 96, 70, 86)}${candle(76, 54, 88, 78, 62)}${candle(98, 62, 94, 70, 84)}${candle(120, 44, 78, 68, 52)}${candle(142, 34, 66, 58, 42)}${candle(164, 24, 52, 46, 30)}
   <path d="M48 100L76 74 98 82 120 60 142 50 168 32" stroke="${C.green}" stroke-width="2" fill="none" stroke-dasharray="4 4" opacity=".6"/>
   ${rupeeCoin(204, 90, 20)}`,
  sales: `${ground}
   ${house(30, 34, 1)}
   <path d="M152 116V56" stroke="${C.goldInk}" stroke-width="4" stroke-linecap="round"/><rect x="128" y="30" width="78" height="28" rx="5" fill="${C.coral}"/><text x="167" y="50" text-anchor="middle" font-size="15" font-weight="800" fill="#fff" letter-spacing="2">SOLD</text>
   <path d="M166 116l6-14h28l6 14z" fill="${C.gold}" stroke="${C.goldEdge}" stroke-width="2"/><path d="M178 102l5-11h18l5 11z" fill="${C.gold2}" stroke="${C.goldEdge}" stroke-width="2"/>`,
  foreign: `${ground}
   <circle cx="92" cy="66" r="46" fill="${C.sky}" stroke="${C.blue}" stroke-width="3"/>
   <path d="M66 38c10-7 24-3 28 6-8 5-6 13-17 13-9 0-15-11-11-19zM102 76c11-5 24 1 24 13-6 11-19 13-26 4zM60 82c6-2 12 2 12 8-4 4-10 4-13 0z" fill="${C.leaf}"/>
   <path d="M46 66h92M92 20c-19 25-19 67 0 92M92 20c19 25 19 67 0 92" stroke="${C.blue}" stroke-width="1.6" fill="none" opacity=".7"/>
   <circle cx="176" cy="38" r="19" fill="${C.mint}" stroke="${C.green}" stroke-width="2"/><text x="176" y="45" text-anchor="middle" font-size="19" font-weight="800" fill="${C.green}">$</text>
   ${rupeeCoin(196, 96, 19)}
   <path d="M196 52c9 8 10 18 6 26" stroke="${C.navy}" stroke-width="2.5" fill="none" stroke-linecap="round"/><path d="M197 72l5 7 6-6" stroke="${C.navy}" stroke-width="2.5" fill="none" stroke-linecap="round" stroke-linejoin="round"/>
   <path d="M176 108c-9-6-12-16-8-26" stroke="${C.navy}" stroke-width="2.5" fill="none" stroke-linecap="round"/><path d="M164 88l4-7 7 5" stroke="${C.navy}" stroke-width="2.5" fill="none" stroke-linecap="round" stroke-linejoin="round"/>`,
  assets: `${ground}
   <path d="M38 34h44l10 10h90a6 6 0 0 1 6 6v58a6 6 0 0 1-6 6H38a6 6 0 0 1-6-6V40a6 6 0 0 1 6-6z" fill="${C.gold2}" stroke="${C.goldEdge}" stroke-width="2"/>
   <rect x="54" y="20" width="104" height="72" rx="5" fill="${C.paper}" stroke="${C.edge}"/><rect x="62" y="28" width="28" height="11" rx="2.5" fill="${C.green}"/><text x="76" y="37" text-anchor="middle" font-size="9" font-weight="800" fill="#fff">FA</text>
   ${lines(62, [52, 62, 72], 88, C.line, 3)}<path d="M96 46v30M126 46v30" stroke="#e3ebe3" stroke-width="2"/>
   <path d="M32 62h156v46a6 6 0 0 1-6 6H38a6 6 0 0 1-6-6z" fill="${C.gold}" stroke="${C.goldEdge}" stroke-width="2"/>
   <circle cx="196" cy="42" r="17" fill="${C.sky}" stroke="${C.blue}" stroke-width="2"/><path d="M179 42h34M196 25c-8 10-8 24 0 34M196 25c8 10 8 24 0 34" stroke="${C.blue}" stroke-width="1.5" fill="none"/>`,
  interest: `${ground}
   <path d="M36 46l54-28 54 28z" fill="${C.green}"/><rect x="40" y="46" width="100" height="7" fill="${C.deep}"/>
   ${[50, 72, 94, 116].map(x => `<rect x="${x}" y="56" width="12" height="42" rx="2" fill="${C.mint}" stroke="${C.green}" stroke-width="2"/>`).join('')}
   <rect x="34" y="100" width="112" height="11" rx="2" fill="${C.deep}"/>
   ${[104, 94, 84, 74].map(y => `<ellipse cx="184" cy="${y}" rx="24" ry="7" fill="${C.gold}" stroke="${C.goldEdge}" stroke-width="2"/>`).join('')}
   <path d="M160 74v30M208 74v30" stroke="${C.goldEdge}" stroke-width="2"/>
   <circle cx="206" cy="36" r="16" fill="${C.aqua}"/><text x="206" y="42" text-anchor="middle" font-size="17" font-weight="800" fill="${C.navy}">%</text>`,
  trading: `${ground}
   <circle cx="78" cy="66" r="40" fill="${C.gold}" stroke="${C.goldEdge}" stroke-width="3"/><circle cx="78" cy="66" r="31" fill="none" stroke="${C.goldEdge}" stroke-width="2" stroke-dasharray="3 4"/>
   <path d="M78 45l18 10.5v21L78 87 60 76.5v-21z" fill="none" stroke="${C.goldInk}" stroke-width="3.5" stroke-linejoin="round"/><path d="M78 45v42M60 55.5l36 21M96 55.5l-36 21" stroke="${C.goldInk}" stroke-width="1.5" opacity=".5"/>
   <rect x="132" y="20" width="84" height="92" rx="9" fill="${C.navy}"/>
   ${[[146, 64, 96, 72, 90], [162, 52, 86, 80, 60], [178, 58, 92, 66, 84], [194, 34, 70, 64, 42]].map(([x, t, b, o, c]) => `<path d="M${x} ${t}V${b}" stroke="${c < o ? C.aqua : C.coral}" stroke-width="2"/><rect x="${x - 5}" y="${Math.min(o, c)}" width="10" height="${Math.abs(o - c)}" rx="2" fill="${c < o ? C.aqua : C.coral}"/>`).join('')}
   <path d="M124 24l-10 18h9l-6 16 16-22h-9l6-12z" fill="${C.gold}" stroke="${C.goldEdge}" stroke-width="1.5" stroke-linejoin="round"/>`,
  losses: `${ground}
   <rect x="26" y="22" width="104" height="84" rx="9" fill="${C.paper}" stroke="${C.edge}"/><path d="M38 44h80M38 66h80M38 88h80" stroke="#eef1ec" stroke-width="2"/>
   <path d="M38 40l20 16 16-8 22 28 22 8" stroke="${C.coral}" stroke-width="3.5" fill="none" stroke-linecap="round" stroke-linejoin="round"/><circle cx="118" cy="84" r="4.5" fill="${C.coral}"/>
   <path d="M140 64h34" stroke="${C.green}" stroke-width="4" stroke-linecap="round"/><path d="M166 54l11 10-11 10" stroke="${C.green}" stroke-width="4" fill="none" stroke-linecap="round" stroke-linejoin="round"/>
   <rect x="184" y="32" width="42" height="56" rx="6" fill="${C.paper}" stroke="${C.green}" stroke-width="2.5"/><path d="M184 38a6 6 0 0 1 6-6h30a6 6 0 0 1 6 6v8h-42z" fill="${C.green}"/><text x="205" y="73" text-anchor="middle" font-size="12" font-weight="800" fill="${C.green}">+1 yr</text>`,
  property: `${ground}
   ${house(26, 34, 1)}<path d="M98 42V24h10v26" fill="${C.mint}" stroke="${C.green}" stroke-width="2.5"/>
   <circle cx="168" cy="44" r="13" fill="none" stroke="${C.goldEdge}" stroke-width="5"/><path d="M178 54l26 26M192 68l7-7M199 75l7-7" stroke="${C.goldEdge}" stroke-width="5" stroke-linecap="round"/>
   <g transform="rotate(-6 176 100)"><rect x="140" y="84" width="58" height="34" rx="4" fill="${C.paper}" stroke="${C.edge}"/><text x="148" y="99" font-size="8" font-weight="800" fill="${C.green}">RENT</text>${lines(148, [108], 40, C.line, 3)}</g>`,
  other: `${ground}
   <rect x="40" y="58" width="68" height="54" rx="4" fill="${C.coral}"/><rect x="34" y="46" width="80" height="16" rx="3" fill="#f6a58b"/><rect x="69" y="46" width="10" height="66" fill="${C.gold}"/>
   <path d="M74 46c-10-17-27-10-18 0M74 46c10-17 27-10 18 0" stroke="${C.gold}" stroke-width="5" fill="none" stroke-linecap="round"/>
   <path d="M142 26h52v18a26 26 0 0 1-52 0z" fill="${C.gold}" stroke="${C.goldEdge}" stroke-width="2"/><path d="M142 32h-10a11 11 0 0 0 13 15M194 32h10a11 11 0 0 1-13 15" stroke="${C.goldEdge}" stroke-width="3" fill="none"/>
   <rect x="162" y="69" width="12" height="17" fill="#e2b04f"/><rect x="149" y="86" width="38" height="11" rx="2" fill="${C.navy}"/><path d="M168 30l3.5 7 7.5 1-5.5 5 1.5 7.5-7-3.8-7 3.8 1.5-7.5-5.5-5 7.5-1z" fill="#fff" opacity=".85"/>`,
  payments: `${ground}
   <path d="M58 16h84v98l-10.5-6-10.5 6-10.5-6-10.5 6-10.5-6-10.5 6-10.5-6-10.5 6z" fill="${C.paper}" stroke="${C.edge}"/>
   <text x="70" y="36" font-size="10" font-weight="800" fill="${C.green}" letter-spacing=".5">CHALLAN</text>${lines(70, [50, 62, 74], [58, 58, 38])}
   <g transform="rotate(-14 164 76)"><rect x="128" y="60" width="72" height="32" rx="6" fill="rgba(255,255,255,.75)" stroke="${C.green}" stroke-width="3.5"/><text x="164" y="83" text-anchor="middle" font-size="17" font-weight="800" fill="${C.green}" letter-spacing="2.5">PAID</text></g>
   ${rupeeCoin(196, 30, 15)}`,
  deductions: `${ground}
   <circle cx="94" cy="24" r="10" fill="${C.gold}" stroke="${C.goldEdge}" stroke-width="2"/><text x="94" y="28.5" text-anchor="middle" font-size="11" font-weight="800" fill="${C.goldInk}">₹</text>
   <ellipse cx="94" cy="76" rx="48" ry="33" fill="${C.pink}" stroke="${C.pinkEdge}" stroke-width="2.5"/><path d="M74 48l8-14 10 14" fill="#f09bb0" stroke="${C.pinkEdge}" stroke-width="2"/>
   <ellipse cx="140" cy="74" rx="9" ry="12" fill="#f09bb0" stroke="${C.pinkEdge}" stroke-width="2"/><circle cx="137" cy="71" r="1.6" fill="${C.pinkEdge}"/><circle cx="143" cy="71" r="1.6" fill="${C.pinkEdge}"/>
   <circle cx="120" cy="64" r="3.2" fill="${C.navy}"/><rect x="84" y="45" width="22" height="4.5" rx="2" fill="${C.pinkEdge}"/>
   <rect x="66" y="100" width="11" height="15" rx="3" fill="#f09bb0"/><rect x="108" y="100" width="11" height="15" rx="3" fill="#f09bb0"/>
   <path d="M192 28l26 10v20c0 17-12 28-26 32-14-4-26-15-26-32V38z" fill="${C.mint}" stroke="${C.green}" stroke-width="3"/><path d="M181 58l8 8 15-16" stroke="${C.green}" stroke-width="4" fill="none" stroke-linecap="round" stroke-linejoin="round"/>`,
  finish: `${ground}
   <rect x="60" y="20" width="96" height="100" rx="9" fill="${C.sand}" stroke="#e2b04f" stroke-width="2"/><rect x="88" y="12" width="40" height="16" rx="5" fill="${C.navy}"/><rect x="70" y="32" width="76" height="80" rx="4" fill="#fff"/>
   ${[48, 68, 88].map(y => `<rect x="78" y="${y - 7}" width="13" height="13" rx="3" fill="${C.green}"/><path d="M81 ${y}l3 3 5-6" stroke="#fff" stroke-width="2.2" fill="none" stroke-linecap="round" stroke-linejoin="round"/><path d="M99 ${y}h38" stroke="${C.line}" stroke-width="4" stroke-linecap="round"/>`).join('')}
   <path d="M184 116V28" stroke="${C.navy}" stroke-width="4" stroke-linecap="round"/><path d="M186 30h38l-9 13 9 13h-38z" fill="${C.aqua}"/>`,
};

// What to have open for each step (shown as chips above the questions)
const NEEDS = {
  sources: [['AIS (optional)', 'doc'], ['Last year’s ITR, for residency', 'file']],
  business: [['Sales register or GST returns', 'doc'], ['Digital vs cash split', 'payments'], ['31 March cash, bank, stock', 'calendar']],
  freelance: [['Invoices for the year', 'doc'], ['Bank statements', 'interest'], ['AIS', 'doc']],
  salary: [['Form 16 from each employer', 'salary'], ['Arrears statement, if any', 'doc']],
  india: [['Broker tax P&L (Excel)', 'india'], ['AIS, for dividends', 'doc']],
  sales: [['Sale & purchase deeds', 'property'], ['CAMS / KFintech statement', 'doc']],
  foreign: [['US broker tax report', 'foreign'], ['Form 1042-S', 'doc']],
  assets: [['Broker’s Schedule FA sheet', 'assets'], ['Calendar-year statement', 'calendar']],
  interest: [['Bank interest certificates', 'interest'], ['AIS', 'doc']],
  trading: [['Exchange tax report (Schedule VDA)', 'trading'], ['F&O / intraday P&L', 'india']],
  losses: [['Last year’s ITR (Schedule CFL)', 'file']],
  property: [['Rent agreement', 'property'], ['Home-loan interest certificate', 'interest']],
  other: [['Pension slips', 'doc'], ['Prize / winnings TDS certificate', 'doc'], ['Crop sale / farmland rent records', 'property']],
  payments: [['Form 26AS', 'doc'], ['Challan receipts', 'payments']],
  deductions: [['80C / 80D receipts', 'deductions'], ['Rent receipts', 'property']],
  finish: [['Nothing new: just your answers', 'check']],
};

function scene(key) {
  const body = SCENES[key];
  return body ? `<svg class="scene" viewBox="0 0 240 130" aria-hidden="true" focusable="false" font-family="Segoe UI,Arial,sans-serif">${body}</svg>` : '';
}

// Lift the step's title and subtitle into an illustrated header with "You'll need" chips.
function decorateStep() {
  const form = document.querySelector('#guide-form');
  if (!form || form.querySelector('.step-hero')) return;
  const h1 = form.querySelector('h1'), sub = form.querySelector('.question-subtitle');
  if (!h1) return;
  const steps = state.guide.steps, i = steps.indexOf(question), needs = NEEDS[question] || [];
  const hero = document.createElement('div');
  hero.className = 'step-hero step-' + question;
  hero.innerHTML = `<div class="step-hero-text"><span class="step-eyebrow">Step ${i + 1} of ${steps.length}</span></div><div class="step-hero-art">${scene(question)}</div>`;
  const text = hero.querySelector('.step-hero-text');
  text.appendChild(h1);
  if (sub) text.appendChild(sub);
  if (needs.length) {
    const box = document.createElement('div');
    box.className = 'needs';
    box.innerHTML = `<span class="needs-label">You’ll need</span>${needs.map(([label, icon]) => `<span class="need-chip">${ic(icon)}${esc(label)}</span>`).join('')}`;
    text.appendChild(box);
  }
  const banner = form.querySelector('.todo-banner');
  (banner || form.querySelector('input[name=step]')).after(hero);
}
