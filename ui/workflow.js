'use strict';
// Small primary workflow; specialist screens remain available under More.
const originalBindView=bindView, originalReviewView=reviewView;
const quickFields=['freelance_receipts','stcg_111a','ltcg_112a','foreign_stcg','foreign_ltcg','dividends','foreign_dividends','savings_interest','tds','tcs'];
const exampleFiles=[['freelance-14-lakh.csv','Freelance receipts'],['broker-gains.csv','Indian + US gains'],['dividends.csv','Dividends + FX'],['salary-and-interest.txt','Labelled text'],['portal-comparison-sample.json','Portal comparison fixture']];

render=function(){
 if(!state.data)return;
 const p=state.data.profile,primary=[['income','1  Inputs'],['review','2  Documents'],['overview','3  Computation']];
 app.innerHTML=`<div class="minimal-shell"><header class="simple-header"><a class="simple-brand" href="/">TaxoraX</a><select id="return-select" aria-label="Choose return">${samples.map(([id,label])=>`<option value="${id}" ${id===p.id?'selected':''}>${esc(label)}</option>`).join('')}${state.returns.map(x=>`<option value="${esc(x.id)}" ${x.id===p.id?'selected':''}>${esc(x.name)}</option>`).join('')}</select><span class="local-status">${isSample(p.id)?'Sample · temporary':'Encrypted local vault'}</span>${state.session.unlocked?btn('Lock','lock','compact'):btn('Open vault','vault','compact')}${state.session.unlocked?btn('New return','new-profile','compact'):''}</header><nav class="simple-nav" aria-label="Main navigation">${primary.map(([view,label])=>`<button data-action="nav" data-view="${view}" class="${state.view===view?'active':''}">${label}</button>`).join('')}<details class="more-menu"><summary>More</summary><div>${navs.filter(([id])=>!primary.some(([v])=>v===id)).map(([id,i,label])=>btn(label,'nav','subtle',`data-view="${id}"`)).join('')}</div></details>${btn('Profile & year','nav','subtle','data-view="profile"')}</nav><main class="page" id="main" tabindex="-1">${viewContent()}<footer class="footer"><span>Offline computation draft · check all inputs and compare with the portal before filing.</span><span>AY-specific rules · no automatic filing</span></footer></main></div>`;
 bindView();
};

incomeView=function(){
 const entries=state.data.entries.filter(e=>e.role==='input');
 return header('Your income','Enter gross receipts, gains and dividends separately. Review each amount before it counts.',btn('Add amount','entry','primary'))+
 (isSample(state.data.profile.id)?`<div class="notice">This is an illustrative sample. ${btn('Create your return','new-profile','compact')} to enter and encrypt your own records. For temporary experiments, use ${btn('Tax planner','nav','compact','data-view="planner"')}.</div>`:'')+
 `<div class="quick-add" aria-label="Common income types">${quickFields.map(k=>btn(fieldLabel(k),'quick-entry','compact',`data-category="${k}"`)).join('')}</div>`+
 panel('Amounts',entries.length?`<div class="table-wrap"><table><thead><tr><th>Income / payment</th><th class="numeric">INR</th><th>Source & review</th><th></th></tr></thead><tbody>${entries.map(e=>`<tr><td><strong>${esc(fieldLabel(e.category))}</strong><br><span class="small muted">${esc(e.label)}</span></td><td class="numeric">${inr(e.amount)}</td><td>${esc(e.evidence.source)}<br>${tag(e.evidence.confirmed?'Confirmed':'Not counted yet',e.evidence.confirmed?'green':'amber')}</td><td><div class="head-actions">${!e.evidence.confirmed?btn('Confirm','confirm-entry','primary compact',`data-id="${e.id}"`):''}${btn('Edit','entry','compact',`data-id="${e.id}"`)}</div></td></tr>`).join('')}</tbody></table></div>`:empty('Start with one amount','For freelance work, enter gross professional receipts before fees or withholding.',btn('Add amount','entry','primary')))+
 `<p class="small muted" style="margin-top:18px">Broker P&L supplies gains/losses; dividends are separate. Do not enter sale proceeds as gains, subtract the 112A annual exemption yourself, or count both detailed trades and their summary. Foreign amounts need reviewed INR conversion.</p><div class="form-actions">${btn('Review documents','nav','','data-view="review"')}${btn('See computation','nav','primary','data-view="overview"')}</div>`;
};

overviewView=function(){
 const r=state.result,n=r.regimes.new,keys=['business','salary','hp_allowed','other_sources','capital_gains','deductions','total_income','normal_tax','special_tax','rebate','surcharge','cess','annual_tax','foreign_credit','payments','interest_234a','interest_234b','interest_234c','fees','balance'];
 return header('Your computation','Every amount comes from confirmed inputs.',btn('Compare with portal','portal','primary')+btn('Worksheet','nav','','data-view="worksheet"'))+
 (isSample(state.data.profile.id)?`<p class="notice">Illustrative sample. ${state.data.profile.id==='demo-simple'?'₹14 lakh freelance receipts, 50% presumptive profit, resident individual, no other income and timely filing.':''} ${btn('Try other amounts','nav','compact','data-view="planner"')}</p>`:'')+
 `<div class="result-summary"><div><span class="small muted">New-regime annual tax</span><strong>${inr(n.annual_tax)}</strong></div><div><span class="small muted">Taxable income</span><strong>${inr(n.total_income)}</strong></div><div><span class="small muted">Filing route</span><strong>${esc(r.form)}</strong></div></div>`+
 `<details class="review-gaps"><summary>Draft · ${r.blockers.length} item(s) need review before final payable/refund</summary><ul>${r.blockers.map(x=>`<li>${esc(x)}</li>`).join('')}</ul>${btn('Review all checks','nav','compact','data-view="reconcile"')}${btn('Rules & sources','nav','compact','data-view="rules"')}</details>`+
 panel('Calculation',`<div class="table-wrap"><table><thead><tr><th>Step</th><th class="numeric">New regime</th><th class="numeric">Old regime</th><th></th></tr></thead><tbody>${keys.map(k=>{const a=n.trace.find(x=>x.id===k),b=r.regimes.old.trace.find(x=>x.id===k);if(!a)return'';return `<tr class="${['total_income','annual_tax','balance'].includes(k)?'total-row':''}"><td>${esc(a.label)}</td><td class="numeric">${inr(a.amount)}</td><td class="numeric">${inr(b?.amount)}</td><td>${btn('Why?','why','compact',`data-id="${k}"`)}</td></tr>`}).join('')}</tbody></table></div><div class="panel-foot">Annual tax is before payments, interest and fees. The estimated balance remains a draft. Old-regime election eligibility must be reviewed separately.</div>`)+
 `<div style="margin-top:22px">${portalPanel()}</div>`;
};

function portalPanel(){
 const comps=state.result.portal_comparisons||[];
 return panel('Compare with the ITR portal',comps.length?comps.map(c=>`<div class="panel-body"><div class="row"><strong>${esc(c.regime)} regime · ${c.matched}/${c.compared} totals match</strong>${tag(c.status,c.status==='differences'?'amber':'green')}</div><p class="small muted">${esc(c.source)} · ${esc(c.notice)}</p><div class="table-wrap"><table><thead><tr><th>Field</th><th class="numeric">App</th><th class="numeric">Portal</th><th class="numeric">App − portal</th></tr></thead><tbody>${c.rows.filter(x=>x.portal!==null).map(x=>`<tr><td>${esc(x.label)}</td><td class="numeric">${inr(x.app)}</td><td class="numeric">${inr(x.portal)}</td><td class="numeric">${x.status==='match'?tag('Match','green'):esc(inr(x.difference))}</td></tr>`).join('')}</tbody></table></div></div>`).join(''):`<div class="panel-body"><p>Enter totals from your portal computation, or load a prepared AY 2026–27 ITR-1 / ITR-3 JSON. We compare each available line without changing your income inputs.</p><p class="small muted">Start with total income, slab tax, special-rate tax, rebate, cess and credits. A matching final balance alone does not prove the return is correct.</p>${btn('Add portal totals','portal','primary')}</div>`,comps.length?btn('Update comparison','portal','compact'):'');
}

reviewView=function(){
 let view=originalReviewView();
 view=view.replace('<option value="trades">FIFO trades (canonical CSV)</option>','<option value="trades">FIFO trades (canonical CSV)</option>'+`<option value="local-ai" ${state.session.local_ai?.configured?'':'disabled'}>Local AI · PDF / TXT ${state.session.local_ai?.configured?'':'(not configured)'}</option>`);
 view=view.replace('No local LLM or OCR is enabled.','Local AI is optional and off by default. Scanned PDFs and images need OCR, which is not enabled.');
 const warnings=state.lastImport?.warnings||[];
 return header('Documents','Import a supported format, then check each extracted value.',btn('Add manually','entry','primary'))+
 panel('What can I upload?',`<div class="panel-body"><p><strong>Best supported:</strong> CSV or XLSX with our category/amount columns. Broker P&L and dividend exports can be copied into these templates. Unknown broker layouts are not guessed.</p><div class="example-links">${exampleFiles.map(([file,label])=>btn(label,'example','compact',`data-file="${file}"`)).join('')}</div><p class="small muted" style="margin-top:12px">All downloads are synthetic examples. PDF/TXT extraction supports a few exact labelled totals. AIS, 26AS and broker formats vary; an original report needs a tested adapter or manual review.</p><details><summary>Optional local AI</summary><p class="small">${state.session.local_ai?.configured?'Configured model: '+esc(state.session.local_ai.model)+'. Choose Local AI explicitly when importing.':'No model configured. Manual entry and standard imports work without it.'} It suggests categories and literal amounts from text; it never computes tax or confirms entries. Foreign-currency documents require manual INR/FX review.</p></details></div>`)+
 (warnings.length?`<p class="notice">${warnings.map(esc).join('<br>')}</p>`:'')+
 view.slice(view.indexOf('<div class="split">'));
};

function openPortal(){
 const saved=state.data.portal_snapshots?.find(x=>x.regime==='new');
 modal('Compare portal totals',`<p class="small muted">Use the same AY, regime and calculation date. Leave unknown fields blank; enter 0 only when the portal shows zero. ${isSample(state.data.profile.id)?'Sample comparisons are temporary.':'Selected totals are saved encrypted in your vault.'}</p><div class="field"><label for="portal-json">Optional: prepared ITR-1 / ITR-3 JSON</label><input id="portal-json" type="file" accept=".json"><small>AY 2026–27 only. Original JSON and identity fields are discarded after reading selected totals.</small></div><p id="portal-file-status" class="small muted"></p><form id="portal-form"><div class="form-grid">${select('portal-regime','Regime shown in portal',[['','Choose regime'],['new','New regime'],['old','Old regime']],saved?.regime||'')}${input('portal-source','Source / calculation date',saved?.source||'','text','e.g. Portal draft summary, 27 Sep 2026','required maxlength="240"')}${Object.entries(state.session.comparison_fields).map(([id,label])=>input('portal-'+id,label,saved?.values[id]??'','number','','step="0.01"')).join('')}</div><p class="small muted">JSON extraction does not establish a valid or complete return. Review the filled totals and confirm the regime before comparing.</p><div class="form-actions"><button class="btn primary" type="submit">Compare totals</button></div></form>`);
 let digest=saved?.document_hash||'',fromFile=false;
 dialog.querySelector('#portal-regime').addEventListener('change',e=>{
  if(fromFile)return;
  const existing=state.data.portal_snapshots?.find(x=>x.regime===e.target.value);
  for(const id of Object.keys(state.session.comparison_fields))dialog.querySelector('#portal-'+id).value=existing?.values[id]??'';
  dialog.querySelector('#portal-source').value=existing?.source||'';digest=existing?.document_hash||'';
 });
 dialog.querySelector('#portal-json').addEventListener('change',async e=>dialogTask(async()=>{
  const file=e.target.files[0];if(!file)return;
  if(state.data.profile.period!=='ay2026-27')throw Error('Switch to AY 2026–27 before reading this JSON.');
  if(file.size>15*1024*1024)throw Error('Choose a file up to 15 MB.');
  const parsed=await json('/api/portal-extract',{method:'POST',headers:{'Content-Type':'application/octet-stream'},body:file});
  for(const id of Object.keys(state.session.comparison_fields))dialog.querySelector('#portal-'+id).value=parsed.values[id]??'';
  dialog.querySelector('#portal-source').value=file.name;
  dialog.querySelector('#portal-regime').value='';digest=parsed.document_hash;fromFile=true;
  dialog.querySelector('#portal-file-status').textContent=parsed.form+' · '+parsed.notice;
 }));
 dialog.querySelector('#portal-form').addEventListener('submit',async e=>{e.preventDefault();await dialogTask(async()=>{
  const f=new FormData(e.target),regime=f.get('portal-regime');if(!regime)throw Error('Select the regime from your portal computation.');
  const values={};for(const key of Object.keys(state.session.comparison_fields)){const value=f.get('portal-'+key);if(value!=='')values[key]=value;}
  if(!Object.keys(values).length)throw Error('Enter at least one portal amount.');
  const data=structuredClone(state.data),snapshot={period:data.profile.period,regime,source:f.get('portal-source'),captured_on:state.session.today,document_hash:digest,values};
  data.portal_snapshots=[...(data.portal_snapshots||[]).filter(x=>x.regime!==regime),snapshot];
  if(isSample(data.profile.id))adopt(await json('/api/preview',{method:'POST',body:JSON.stringify(data)}));else await save(data);
  dialog.close();state.view='overview';render();notice('Comparison updated. Income inputs were not changed.');
 })});
}

bindView=function(){originalBindView();};
document.addEventListener('click',async event=>{
 const target=event.target.closest('[data-action]');if(!target)return;
 try{
  if(target.dataset.action==='portal')openPortal();
  if(target.dataset.action==='quick-entry')openEntry(null,false,target.dataset.category);
  if(target.dataset.action==='example')await download('/api/examples/'+target.dataset.file,target.dataset.file);
 }catch(e){notice(e.message)}
});
start();
// Session reads do not keep a vault unlocked. Clear the screen after server expiry.
setInterval(async()=>{
 if(!state.session?.unlocked)return;
 try{
  const current=await(await fetch('/api/session')).json();
  if(!current.unlocked){state.session.unlocked=false;state.returns=[];state.lastImport=null;dialog.close();document.querySelector('#dialog-content').replaceChildren();state.view='overview';await loadReturn('demo-simple');notice('Vault locked after inactivity.');}
 }catch{/* A disconnected local server is reported on the next user action. */}
},30000);
