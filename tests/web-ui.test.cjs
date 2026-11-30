const {test} = require('node:test');
const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const {join} = require('node:path');
const vm = require('node:vm');

// Exercise the real presentation functions without starting browser event wiring.
const source = readFileSync(join(__dirname, '../agent/static/app.js'), 'utf8');
const functions = source.slice(0, source.indexOf("document.addEventListener('click'"));
const route = source.match(/^async function readRoute\(\) \{[\s\S]*?^\}/m)[0];
function browser(data = {}) {
  const context = vm.createContext({URL, URLSearchParams, ...data});
  vm.runInContext(functions + '\n' + route, context);
  return code => vm.runInContext(code, context);
}

test('the landing screen offers UOB only in Demo and company search only in Live', () => {
  const run = browser();
  const html = run('state.settings.offline=true; renderStart()');
  assert.match(html, /aria-pressed="true">Demo/);
  assert.match(html, /data-action="open-uob-demo">Open UOB demo/);
  assert.doesNotMatch(html, /id="search-form"/);
  assert.match(html, /data-action="navigate" data-screen="history">View history/);
  const live = run('state.settings.offline=false; renderStart()');
  assert.match(live, /aria-pressed="true">Live/);
  assert.match(live, /id="search-form"/);
  assert.doesNotMatch(live, /open-uob-demo/);
});

test('account outreach history groups recipients and distinguishes prepared and sent copy', () => {
  const run = browser();
  assert.match(run('renderOutreachHistory()'), /Nothing to review yet/);
  run(`state.view={trace:{input:{name:'UOB'}}};
    state.outreachHistory.entries=[
      {id:'outbound-1',run_id:'current',recipient:'Alice <img>',to:'alice@example.test',channel:'email',touch:1,
        status:'compose_prepared',subject:'Intro & pilot',body:'Hello <script>',prepared_copy:true,replies:[],can_confirm:true},
      {id:'outbound-1',run_id:'previous',recipient:'Ben',channel:'email',touch:2,
        status:'sent',subject:'Follow-up',body:'Hello!',replies:[{tag:'Not now',text:'<b>Next quarter</b>'}],can_reply:true}
    ];`);
  const html = run('renderOutreachHistory()');
  assert.match(html, /Sent &amp; replies/);
  assert.match(html, /All recipients/);
  assert.match(html, /Alice &lt;img&gt;/);
  assert.match(html, /Intro &amp; pilot/);
  assert.match(html, /Hello &lt;script&gt;/);
  assert.match(html, /Gmail compose prepared/);
  assert.match(html, /data-action="confirm-history-sent" data-history-run="current"/);
  assert.match(html, /data-action="log-history-reply" data-history-run="previous"/);
  assert.match(html, /&lt;b&gt;Next quarter&lt;\/b&gt;/);
  assert.doesNotMatch(html, /<script>|<img>|<b>Next quarter/);
  run(`state.outreachHistoryRecipient='Ben'`);
  const filtered = run('renderOutreachHistory()');
  assert.match(filtered, /<h2>Ben<\/h2>/);
  assert.doesNotMatch(filtered, /<h2>Alice/);
});

test('the Outreach heading has Sent & replies without a bulk review button', () => {
  const run = browser();
  run(`state.view={trace:{input:{name:'UOB'},contacts:[]}};`);
  const html = run('renderOutreach()');
  assert.match(html, /class="heading">[\s\S]*class="spacer"><\/div><div class="actions account-heading-actions"><button [^>]*data-screen="outreach-history"/);
  assert.equal((html.match(/data-screen="outreach-history"/g) || []).length, 1);
  assert.doesNotMatch(html, /approve-all|Review &amp; approve/);
});

test('filtering by recipient name includes addressless history without assuming its mailbox', () => {
  const run = browser();
  run(`const apiSend = {id:'one',run_id:'previous',recipient:'Avery',channel:'email',touch:1,status:'sent',
    subject:'API message',replies:[]};
    const compose = {...apiSend,id:'two',to:'avery@example.test',status:'compose_prepared',subject:'Compose message'};
    state.outreachHistory.entries=[apiSend,compose,{...compose,to:'another@example.test',subject:'Other mailbox'},
      {...apiSend,recipient:'Blair',subject:'Blair message'}];
    state.outreachHistoryRecipient='Avery';`);
  const grouped = run('renderOutreachHistory()');
  assert.equal(grouped.match(/class="panel history-person"/g).length, 1);
  assert.match(grouped, /API message/);
  assert.match(grouped, /Recipient address not recorded/);
  assert.match(grouped, /Compose message/);
  assert.match(grouped, /To: avery@example.test/);
  assert.match(grouped, /To: another@example.test/);
  assert.doesNotMatch(grouped, /Blair message/);
});

test('both dropdowns and the research heading render the sourced company name', () => {
  const run = browser();
  run(`const candidate={name:'UOB',domain:'uob.com.sg',display_name:'United Overseas Bank Limited (UOB)'};
    state.candidates=state.headerCandidates=[candidate,{name:'UOB Group',domain:'uobgroup.com'}];
    state.view={trace:{input:{name:candidate.name,domain:candidate.domain},facts:[],contacts:[]},
      company:{display_name:candidate.display_name},evidence:{},contacts:{}};`);
  for (const render of ['renderCandidates()', 'renderHeaderSearchResults()']) {
    assert.match(run(render), /<strong>United Overseas Bank Limited \(UOB\)<\/strong>/);
    assert.match(run(render), /<strong>UOB Group<\/strong>/);
  }
  assert.match(run('renderResearch()'), /<h1[^>]*>United Overseas Bank Limited \(UOB\)<\/h1>/);
  assert.match(run('accountHeading()'), /<h1[^>]*>UOB<\/h1>/);
  run('delete state.view.company.display_name');
  assert.match(run('renderResearch()'), /<h1[^>]*>UOB<\/h1>/);
});

test('UOB claims have one home, safe references, and no duplicate-only detail blocks', () => {
  const run = browser();
  run(`const claim='UOB announced an investment in its regional banking platforms.';
    const about='UOB provides banking services across its key markets.';
    const row={claim,url:'https://www.uob.com.sg/newsroom',event_date:'2026-05-29'};
    state.view={trace:{run_id:'uob-offline',research_date:'2026-11-29',facts:[],contacts:[]},
      company:{sections:{'What they build':[{...row,claim:about}], 'Current pressure':[row], 'Non-obvious hook':[row]},
        why_now:[{...row,text:claim}],recent_news:[row],tech_stack:[{...row,name:'Regional platforms'}]},
      evidence:{cards:[{id:'uob-investment',signal:'funding',why_it_matters:claim,facts:[],suggested_pilot:'Start with a bounded platform pilot.'}]},contacts:{}};`);
  const html = run('renderResearch()');
  assert.equal(html.split('UOB announced an investment in its regional banking platforms.').length - 1,1,'news must refer back to the first home instead of repeating the claim');
  const news = html.split('id="report-news"')[1].split('id="report-internal"')[0];
  assert.match(news, /class="news-headline"><a [^>]*data-research-fact="research-claim-\d+">See Why now ↗<\/a>/);
  assert.match(news, /<time datetime="2026-05-29">2026-05-29<\/time>/);
  assert.match(news, /href="https:\/\/www\.uob\.com\.sg\/newsroom"/);
  assert.equal(html.split('UOB provides banking services across its key markets.').length - 1,1);
  assert.match(html,/See Why now ↗/);
  assert.match(html,/href="#run=uob-offline&amp;screen=research&amp;fact=research-claim-\d+"/);
  const detail = html.split('id="report-detail"')[1].split('id="report-news"')[0];
  assert.doesNotMatch(detail,/<h4>What they build|<h4>Current pressure|A less obvious angle/);
  for (const [,id] of html.matchAll(/data-research-fact="([^"]+)"/g)) {
    assert.ok(html.includes(`id="${id}"`),id);
  }
  assert.equal(run('renderResearch()'),html,'The ledger must reset between renders');
  assert.match(run('renderNews()'),/UOB announced an investment/,'Other screens must remain self-contained');
  assert.equal(run('researchClaims'),null);
});

test('research references share sentences, not whole paragraphs, and never turn data into markup', () => {
  const run = browser();
  run(`researchClaims=new Map();`);
  const first = run(`researchText('UOB operates regional platforms. Its source contains <script>alert(1)</script>.','why-now')`);
  assert.match(first,/&lt;script&gt;alert\(1\)&lt;\/script&gt;/);
  const next = run(`researchText('2026-05-29 — UOB operates regional platforms. A new platform detail adds depth.','detail')`);
  assert.match(next,/See Why now ↗/);
  assert.match(next,/A new platform detail adds depth/);
  assert.doesNotMatch(next,/UOB operates regional platforms/);
  run(`researchClaims=null;`);
});

test('UOB existing partners uses sourced Core rows and explicit Yes/No membership', () => {
  const run = browser();
  run(`state.view={company:{partners:[{name:'FPT',role:'Technology delivery partner',
    claim:'UOB and FPT signed a memorandum of understanding.',
    url:'https://www.uob.com.sg/uobgroup/newsroom/news-releases/2026/uob-fpt-mou.page',
    event_date:'2026-05-29',on_devin_partner_list:false,devin_partner_id:null}]}};`);
  const html = run('renderExistingPartners()');
  for (const heading of ['Partner','What they do for the company','Source + date','On Devin&#39;s partner list']) {
    assert.ok(html.includes(`<th scope="col">${heading}</th>`),heading);
  }
  assert.match(html,/<td>FPT<\/td>/);
  assert.match(html,/Technology delivery partner/);
  assert.match(html,/UOB and FPT signed/);
  assert.match(html,/2026-05-29/);
  assert.match(html,/<td>No<\/td>/);
  run('state.view.company.partners[0].on_devin_partner_list=true');
  assert.match(run('renderExistingPartners()'),/<td>Yes<\/td>/);
  run('delete state.view.company.partners[0].on_devin_partner_list');
  assert.match(run('renderExistingPartners()'),/<td>Not supplied<\/td>/);
  run('state.view.company.partners=[]');
  assert.match(run('renderExistingPartners()'),/No sourced existing partners supplied/);
});

test('partner rows escape text, reject unsafe sources and label missing or invalid dates', () => {
  const run = browser();
  run(`state.view={company:{partners:[{name:'Partner <script>',role:'SI & cloud',claim:'Sourced <img> claim.',
    url:'https://example.test/partnership',event_date:'2026-02-30',on_devin_partner_list:false},
    {name:'Unsafe',claim:'Bad source.',url:'javascript:alert(1)'},
    {name:'Credentials',claim:'Private source.',url:'https://user:password@example.test'},
    {name:'Protocol relative',claim:'No scheme.',url:'//example.test'}]}};`);
  const html = run('renderExistingPartners()');
  assert.match(html,/Partner &lt;script&gt;/);
  assert.match(html,/SI &amp; cloud/);
  assert.match(html,/Sourced &lt;img&gt; claim/);
  assert.match(html,/Undated/i);
  assert.doesNotMatch(html,/<script>|<img>|Unsafe|Credentials|Protocol relative|password|2026-02-30/);
});

test('the real click handler lets native card Details toggle without re-rendering', async () => {
  const handlers = {};
  const calls = [];
  const run = browser({document:{addEventListener:(type,handler)=>{handlers[type]=handler;}},calls});
  const start = source.indexOf("document.addEventListener('click'");
  run(source.slice(start,source.indexOf("\ndocument.addEventListener(",start + 1)));
  run('work=async name=>calls.push(name)');
  assert.doesNotMatch(run('renderContactCard({id:"uob-contact",name:"UOB contact"})'), /<article[^>]+data-action/);
  const card = {dataset:{action:'draft-and-send',id:'uob-contact'}};
  const event = {target:{closest:selector=>selector === 'details' ? {} : null}};
  await handlers.click(event);
  assert.deepEqual(calls,[]);
  await handlers.click({target:{closest:selector=>selector === '[data-action]' ? card : null}});
  assert.deepEqual(calls,['draft-and-send']);
});

test('research links open a collapsed home and focus it without changing the run route', async () => {
  const handlers = {};
  const calls = [];
  const details = {tagName:'DETAILS',open:false,parentElement:null};
  const target = {parentElement:details,scrollIntoView:()=>calls.push('scroll'),focus:()=>calls.push('focus')};
  const run = browser({document:{addEventListener:(type,handler)=>{handlers[type]=handler;},getElementById:()=>target}});
  const start = source.indexOf("document.addEventListener('click'");
  run(source.slice(start,source.indexOf("\ndocument.addEventListener(",start + 1)));
  await handlers.click({preventDefault:()=>calls.push('prevent'),target:{closest:selector=>
    selector === 'a[data-research-fact]' ? {dataset:{researchFact:'research-claim-1'}} : null}});
  assert.equal(details.open,true);
  assert.deepEqual(calls,['prevent','scroll','focus']);
  await handlers.click({ctrlKey:true,preventDefault:()=>calls.push('prevent'),target:{closest:()=>
    ({dataset:{researchFact:'research-claim-1'}})}});
  assert.deepEqual(calls,['prevent','scroll','focus'],'Modified clicks keep native open-in-new-tab behavior');
});

test('Detailed report shows named buying-centre contacts and predicted reports with roles', () => {
  const run = browser();
  run(`state.report='detail'; state.view={company:{sections:{}}, trace:{contacts:[
    {id:'lead',name:'Priya Example',title:'Chief Technology Officer'},
    {id:'report',name:'Linh Example',title:'Head of Modernisation',reports_to:'lead',rank:1,include_in_plan:true,role_status:'confirmed'}
  ]},contacts:{buying_centres:{'Executive sponsor':[{id:'lead',name:'Priya Example',title:'Chief Technology Officer'}],
    'Modernisation programme':[{id:'report',name:'Linh Example',title:'Head of Modernisation',reports_to:'lead',role_status:'confirmed'}]},
    direct_reports:{lead:['report'],report:[]}}};`);
  const html = run('renderResearch()');
  assert.match(html, /Key contacts · Who to reach first/);
  assert.doesNotMatch(html, /Buying-centre leads and reporting lines/);
  assert.match(html, /Executive sponsor/);
  assert.match(html, /<h4>Priya Example<\/h4><p class="hierarchy-title">Chief Technology Officer<\/p>/);
  assert.match(html, /Direct reports \(predicted from title hierarchy\):/);
  assert.match(html, /<ul class="report-children"><li><article[\s\S]*<h4>Linh Example<\/h4><p class="hierarchy-title">Head of Modernisation<\/p>/);
  assert.match(html, /Reports to: Priya Example — Chief Technology Officer \(predicted from title hierarchy\)/);
  assert.match(html, /No named direct reports in this research/);
  assert.match(html, /Reach out first/);
  assert.match(html, /<span class="tag ">Confirmed<\/span>/);
  run("state.report='summary'");
  assert.match(run('renderResearch()'), /Key contacts · Who to reach first/);
});

test('reporting lines escape names and roles and never invent missing reports', () => {
  const run = browser();
  run(`state.view={trace:{contacts:[{id:'child',name:'Child <script>',title:'Head of "platform"',reports_to:'lead'},
    {id:'lead',name:'Lead <img>',title:'CTO & director'}]},contacts:{
    buying_centres:{'<Executive>':[{id:'lead',name:'Lead <img>',title:'CTO & director'}],
      Connectors:[{id:'connector',name:'External Connector',centre:'connector'}]},
    direct_reports:{lead:['child','missing']}}};`);
  const html = run('renderReportingLines()');
  assert.match(html, /&lt;Executive&gt;/);
  assert.match(html, /<h4>Lead &lt;img&gt;<\/h4><p class="hierarchy-title">CTO &amp; director<\/p>/);
  assert.match(html, /<h4>Child &lt;script&gt;<\/h4><p class="hierarchy-title">Head of &quot;platform&quot;<\/p>/);
  assert.doesNotMatch(html, /<img>|<script>|External Connector|<li>missing/);
  run("state.view.contacts.direct_reports.lead=['missing']");
  assert.match(run('renderReportingLines()'), /Direct-report names are not available/);
  run('delete state.view.contacts.direct_reports');
  assert.match(run('renderReportingLines()'), /Direct-report names are not available/);
  run('state.view={}');
  assert.match(run('renderReportingLines()'), /No named buying-centre contacts/);
});

test('key contacts show named minus ones with unverified reporting lines', () => {
  const run = browser();
  run(`state.view={trace:{contacts:[
    {id:'cio',name:'Example CIO',title:'Group CIO'},
    {id:'deputy',name:'Example Deputy',title:'Deputy CIO',possible_reports_to:'cio'},
    {id:'chapter',name:'Example Lead',title:'Chapter Lead'}]},
    contacts:{direct_reports:{cio:[]},possible_reports:{cio:['deputy']},
      next_level_contacts:['deputy','chapter']}};`);
  const html = run('renderReportingLines()').split('<h4>Minus-one contacts</h4>')[1];
  assert.match(html, /Example Deputy/);
  assert.match(html, /Possible next-level contact for Example CIO/);
  assert.match(html, /Example Lead/);
  assert.match(html, /reporting line unverified/);
});

test('Research groups detailed cards and disclosures in reading order', () => {
  const run = browser();
  run('state.view={trace:{},company:{account_details:{funding_stage:{value:"Public"}}},contacts:{},evidence:{cards:[{suggested_pilot:"Try a bounded pilot."}]}}');
  const html = run('renderResearch()');
  const titles = ['1. Summary','2. Detailed report','3. Recent news and activity','Tech stack','4. Internal proprietary info'];
  for (const title of titles) assert.ok(html.includes(title), title);
  assert.equal((html.match(/class="panel report-section"/g) || []).length, 5);
  assert.match(html, /id="report-sources">\s*<summary>Sources and research notes<\/summary>[\s\S]*Source health/);
  const detail = html.split('id="report-detail-body"')[1].split('id="report-news"')[0];
  const cards = ['Account information and market position','How engineering is organised','Current pressure',
    'Key contacts · Who to reach first','Minus-one contacts','Tech stack','Existing partners','Macro News',
    'Latest sourced financing','Deal band inputs','Sources and research notes'];
  let previous = -1;
  for (const card of cards) {
    const index = detail.indexOf(card);
    assert.ok(index > previous, card);
    previous = index;
  }
  for (const id of ['summary','detail','contacts','news','tech','internal','sources']) {
    if (id !== 'sources') assert.ok(html.includes(`data-section="${id}"`), id);
    assert.ok(html.includes(`id="report-${id}"`), id);
  }
  for (const title of ['Brief description','Why now','Top pain points and signals',
    'Similarity to current clients','What we don’t know','Account information and market position',
    'Key contacts · Who to reach first','Missing roles',
    'Prior touches','Reason for interest','Notepad']) assert.ok(html.includes(title), title);
  assert.ok(!html.includes('Competitive intel — AI coding tools'), 'empty competitive intel stays hidden');
  assert.match(html, /<section class="key-insight"[\s\S]*Key insight/);
  assert.doesNotMatch(html, /Suggested play for Cognition/);
  assert.match(html, /No won-account records available/);
  assert.match(html, /No prior-touch records supplied/);
  assert.match(html, /Technology<\/th>[\s\S]*Status<\/th>[\s\S]*Details<\/th>/);
  assert.doesNotMatch(html, /How we know/);
  assert.match(html, /Date<\/th>[\s\S]*Type<\/th>[\s\S]*Owner<\/th>[\s\S]*What<\/th>[\s\S]*Outcome/);
});

test('report sections have distinct semantic boundaries and the opening angle uses plain language', () => {
  const run = browser();
  run(`state.view={company:{sections:{'Non-obvious hook':[
    {claim:'A batch job runs at <night>.',url:'https://example.test/engineering',event_date:'2026-05-01'}]}},trace:{}};`);
  const html = run('renderResearch()');
  const boundaries = [...html.matchAll(/<section class="panel report-section" id="report-([^"]+)" aria-labelledby="heading-\1" data-collapsed="(?:true|false)">/g)].map(match => match[1]);
  assert.deepEqual(boundaries,['summary','detail','tech','news','internal']);
  assert.match(html, /id="report-sources">\s*<summary>Sources and research notes/);
  assert.equal((html.match(/<h3>A less obvious angle<\/h3>/g) || []).length,1);
  assert.doesNotMatch(html, /A sourced detail to help start the conversation/);
  assert.match(html, /A batch job runs at &lt;night&gt;/);
  assert.match(html, /href="https:\/\/example.test\/engineering"/);
  assert.doesNotMatch(html, /Non-obvious hook|<night>/);
});

test('report sections collapse accessibly and remember the preference', () => {
  const storage = new Map();
  const localStorage = {
    getItem:key=>storage.get(key) ?? null,
    setItem:(key,value)=>storage.set(key,String(value)),
  };
  const run = browser({localStorage});
  run('state.view={trace:{},company:{},contacts:{},evidence:{cards:[]}}');
  let html = run('renderResearch()');
  assert.equal((html.match(/data-action="toggle-report-section"/g) || []).length,5);
  assert.equal((html.match(/data-action="copy-report-section"/g) || []).length,5);
  assert.match(html,/id="report-detail"[\s\S]*aria-expanded="true" aria-controls="report-detail-body"/);
  assert.doesNotMatch(html,/id="report-detail-body" hidden/);
  run(`toggleReportSection('detail')`);
  assert.equal(run(`state.collapsedReportSections.has('detail')`),true);
  assert.equal(storage.get('account-cracker.collapsed-report-sections'),'["detail"]');
  html = run('renderResearch()');
  const detail = html.slice(html.indexOf('id="report-detail"'),html.indexOf('id="report-news"'));
  assert.match(detail,/data-collapsed="true"/);
  assert.match(detail,/aria-expanded="false" aria-controls="report-detail-body" aria-label="Expand 2\. Detailed report"/);
  assert.match(detail,/id="report-detail-body" hidden/);
  run(`setReportSectionCollapsed('detail',false)`);
  assert.equal(storage.get('account-cracker.collapsed-report-sections'),'[]');
  assert.doesNotMatch(run('renderResearch()'),/id="report-detail-body" hidden/);
});

test('Research follows the key-insight, stat-card, rail and report hierarchy', () => {
  const run = browser();
  run(`state.view={trace:{},company:{},contacts:{},panel_order:['section_nav','my_notes','source_health'],
    evidence:{cards:[{id:'play',signal:'eng_hiring',tier:'top',why_it_matters:'A hiring gap.',suggested_pilot:'Propose a <bounded> pilot.'}]}};`);
  const html = run('renderResearch()');
  const keyIndex = html.indexOf('class="key-insight"');
  const metricsIndex = html.indexOf('class="metrics report-metrics"');
  const summaryIndex = html.indexOf('id="report-summary"');
  assert.ok(keyIndex > -1 && keyIndex < metricsIndex && metricsIndex < summaryIndex,'Key insight must lead the report before the slim cards and Summary');
  const keyInsight = html.slice(keyIndex,metricsIndex);
  assert.match(keyInsight, /Key insight/);
  assert.match(keyInsight, /Propose a &lt;bounded&gt; pilot\./);
  assert.doesNotMatch(keyInsight, /<bounded>|report-section|data-action="copy-report-section"/);
  const summary = html.slice(summaryIndex,html.indexOf('id="report-detail"'));
  const headings = ['Brief description','Why now','Top pain points and signals',
    'Similarity to current clients','What we don’t know'];
  for (let i=1;i<headings.length;i++) assert.ok(summary.indexOf(headings[i-1]) < summary.indexOf(headings[i]),headings[i]);
  assert.doesNotMatch(summary, /Suggested play for Cognition/);
  assert.doesNotMatch(summary, /See Key insight ↗/);
  // The deduplicated reference names the pilot itself instead of repeating the claim as prose.
  assert.match(summary, /class="report-reference"[^>]*>Propose a &lt;bounded&gt; pilot\. ↗/);
  assert.equal((html.match(/id="evidence"/g) || []).length,1);
  assert.equal((html.match(/data-action="copy-report-section"/g) || []).length,5);
  const rail = run('railHTML()');
  assert.match(rail, /In this report[\s\S]*My notes[\s\S]*Reason for interest[\s\S]*Notepad/);
  assert.doesNotMatch(rail, /Source health/);
  const internal = run('renderInternalInfo()');
  const crmHeadings = ['Prior touches','Existing CRM relationships'];
  for (let i=1;i<crmHeadings.length;i++) assert.ok(internal.indexOf(crmHeadings[i-1]) < internal.indexOf(crmHeadings[i]),crmHeadings[i]);
});

test('sidebar arrangement hides the standalone Source health but preserves its shared preference slot', () => {
  const run = browser();
  run(`let dialogHTML='';openDialog=(_title,html)=>{dialogHTML=html};
    state.view={panel_order:['section_nav','source_health','my_notes']};showPanelOrder();`);
  const html = run('dialogHTML');
  assert.doesNotMatch(html,/Source health/);
  assert.match(html,/data-index="0" data-direction="2"  aria-label="Move Report navigation down"/);
  assert.match(html,/data-index="2" data-direction="-2"  aria-label="Move My notes up"/);
  assert.equal(run('JSON.stringify(state.panelOrder)'), '["section_nav","source_health","my_notes"]');
});

test('report Copy preserves full safe citation URLs without copying its button label', async () => {
  let copied;
  const header = {classList:{contains:()=>true},querySelector:()=>({innerText:'3. Recent news and activity'})};
  const body = {classList:{contains:()=>false},innerText:'2026-05-01\nA sourced announcement.\nexample.test'};
  const urls = ['https://example.test/news?year=2026&view=full','https://example.test/news?year=2026&view=full',
    'https://example.test/results','javascript:alert(1)','https://user:pass@example.test/private'];
  const run = browser({document:{querySelector:selector=>selector === '#report-news' ? {children:[header,body],
    querySelectorAll:()=>urls.map(url=>({getAttribute:()=>url}))} : null},
    copyResult:text=>{copied=text}});
  run('copyText=async text=>copyResult(text)');
  await run('copyReportSection("news")');
  assert.equal(copied,'3. Recent news and activity\n\n2026-05-01\nA sourced announcement.\nexample.test\n\nSources:\nhttps://example.test/news?year=2026&view=full\nhttps://example.test/results');
  copied=null;
  await run('copyReportSection("missing")');
  assert.equal(copied,null);
});

test('copying News expands claim references without repeating prose on screen', async () => {
  let copied;
  const original = {textContent:'See Why now ↗',dataset:{researchFact:'research-claim-1'},classList:{contains:()=>false}};
  const section = {children:[original],querySelectorAll:()=>[]};
  const run = browser({document:{querySelector:()=>section,getElementById:()=>({textContent:'UOB announced its regional platform programme.'})},
    copyResult:text=>{copied=text;}});
  run('copyText=async text=>copyResult(text)');
  await run('copyReportSection("news")');
  assert.equal(copied,'UOB announced its regional platform programme.');
  assert.equal(original.textContent,'See Why now ↗');
});

test('report copy keeps table cells, rows, and paragraph boundaries without browser layout', () => {
  const run=browser();
  run(`const text=value=>({nodeType:3,textContent:value});
    const element=(tagName,...childNodes)=>({tagName,childNodes});
    const table=element('TABLE',element('TR',element('TH',text('Date')),element('TH',text('Activity'))),
      element('TR',element('TD',text('2026-05-29')),element('TD',element('P',text('UOB announced its programme.')),element('A',text('uob.com.sg')))),
      element('TR',element('TD',text('2026-04-01')),element('TD',text('Earlier activity.'))));`);
  assert.equal(run('reportCopyText(table)'),
    'Date\tActivity\t\n2026-05-29\tUOB announced its programme. uob.com.sg\t\n2026-04-01\tEarlier activity.\t\n\n');
});

test('connectors appear under Engineering and count as selected without changing Core grouping', () => {
  const run = browser();
  run(`const engineer={id:'engineer',name:'Engineer',centre:'engineering_platform',include_in_plan:true};
    const connector={id:'maya',name:'Maya <Chen>',title:'Staff engineer',centre:'connector',include_in_plan:true};
    state.contact='maya';state.view={trace:{contacts:[engineer,connector]},contacts:{buying_centres:{
      'Engineering / platform':[engineer],Connectors:[connector]},direct_reports:{}},rules:{}};`);
  const html = run('renderContacts()');
  assert.match(html, /Engineering \/ platform <span>2/);
  assert.doesNotMatch(html, />Connectors <span>|Connectors are considered by routing/);
  assert.match(html, /2 selected<\/strong> — Engineer, Maya &lt;Chen&gt;/);
  assert.match(html, /data-action="deprioritise-contact" data-id="maya"/);
  assert.doesNotMatch(html, /data-action="draft-and-send" data-id="maya"/);
  assert.doesNotMatch(html, /<span class="tag ">Connector<\/span>/);
  assert.equal(run('state.view.contacts.buying_centres.Connectors.length'),1);
  assert.equal(run('state.view.contacts.buying_centres["Engineering / platform"].length'),1);
  run('state.view.trace.contacts[1].include_in_plan=false; state.view.contacts.buying_centres.Connectors[0].include_in_plan=false');
  assert.match(run('renderContacts()'), /1 selected<\/strong> — Engineer/);
});

test('UOB buying-centre navigation has one current location without a selected-contact panel', () => {
  const run = browser();
  run(`const contact={id:'federico',name:'Federico Burgoni',title:'Head of Strategy',rank:1};
    state.contact=contact.id;state.view={trace:{input:{name:'UOB'},contacts:[contact]},
      contacts:{buying_centres:{'Executive sponsor':[], 'Modernisation programme':[contact]}},rules:{}};`);
  let html = run('renderContacts()');
  assert.match(html, /data-group="all-contacts" class="selected" aria-current="location">All contacts <span>1<\/span>/);
  assert.equal((html.match(/aria-current="location"/g) || []).length, 1);
  run(`state.contactGroup='group-1';state.contact='federico'`);
  html = run('renderContacts()');
  assert.match(html, /data-group="group-1" class="selected" aria-current="location">Modernisation programme <span>1<\/span>/);
  assert.equal((html.match(/aria-current="location"/g) || []).length, 1);
  assert.doesNotMatch(html, /Selected · Federico Burgoni|contact-detail|select-person/);
  run(`state.contactGroup='group-99'`);
  assert.match(run('renderContacts()'), /data-group="all-contacts" class="selected" aria-current="location"/);
  run('resetRunState()');
  assert.equal(run('state.contactGroup'), 'all-contacts');
});

test('changing buying-centre location updates the rail without redrawing unsaved notes or open Details', () => {
  const scrolls = [];
  const buttons = ['all-contacts','group-0','missing-roles'].map(group => ({
    dataset:{group}, attributes:{}, selected:false,
    classList:{toggle(name,value) {buttons.find(button => button.dataset.group === group).selected = value;}},
    setAttribute(name,value) {this.attributes[name]=value;},
    removeAttribute(name) {delete this.attributes[name];}
  }));
  const cards = ['group-0','group-1'].map(contactGroup=>({dataset:{contactGroup},hidden:false}));
  const openDetails = {open:true};
  cards[0].details = openDetails;
  const document = {
    querySelectorAll:selector=>selector === '#contact-list [data-contact-group]' ? cards : buttons,
    querySelector:selector=>({scrollIntoView:options=>scrolls.push([selector,options.block])}),
  };
  const run = browser({document,CSS:{escape:value=>value}});
  run(`render=()=>{throw new Error('Must not redraw contacts or the notepad');};state.notesDraft='Keep UOB note';showContactGroup('group-0')`);
  assert.equal(run('state.contactGroup'), 'group-0');
  assert.equal(run('state.notesDraft'), 'Keep UOB note');
  assert.deepEqual(buttons.map(button=>button.selected), [false,true,false]);
  assert.deepEqual(cards.map(card=>card.hidden), [false,true]);
  assert.equal(openDetails.open,true);
  assert.equal(buttons[1].attributes['aria-current'], 'location');
  run(`showContactGroup('missing-roles')`);
  assert.deepEqual(buttons.map(button=>button.selected), [false,false,true]);
  assert.equal(buttons[1].attributes['aria-current'], undefined);
  assert.equal(buttons[2].attributes['aria-current'], 'location');
  assert.deepEqual(cards.map(card=>card.hidden), [false,false]);
  assert.deepEqual(scrolls, [['#contact-list','start'],['#missing-roles','start']]);
  run(`showContactGroup('not-a-group')`);
  assert.equal(run('state.contactGroup'), 'missing-roles');
  assert.equal(scrolls.length, 2);
});

test('Contacts shows global rank buttons and a collapsed direct-reports disclosure', () => {
  const run = browser();
  run(`const first={id:'first',name:'First',rank:1,centre:'modernisation_programme',reports_to:'second'};
    const second={id:'second',name:'Second',rank:2,centre:'executive_sponsor'};
    const child={id:'third',name:'Third <rep>',title:'Lead & engineer',rank:3,centre:'executive_sponsor',reports_to:'second'};
    state.view={trace:{contacts:[second,child,first]},contacts:{buying_centres:{
      'Executive sponsor':[second,child],'Modernisation programme':[first]},direct_reports:{first:[],second:['first','third'],third:[]}}};`);
  const html = run('renderContacts()');
  const first = html.indexOf('data-action="rank-contact" data-id="first"');
  const second = html.indexOf('data-action="rank-contact" data-id="second"');
  const third = html.indexOf('data-action="rank-contact" data-id="third"');
  assert.ok(first >= 0 && first < second && second < third);
  assert.match(html, /data-id="first" aria-label="Change reach-out rank for First, currently 1">1<\/button>/);
  assert.match(html, /<div class="contact-name"><button class="contact-rank"[^>]*>1<\/button><h3>First<\/h3>/);
  assert.doesNotMatch(html, /class="eyebrow">(?:Executive sponsor|Modernisation programme)</);
  assert.match(html, /<details class="contact-card-details contact-direct-reports"><summary>Direct reports \(2\)<\/summary>[\s\S]*Third &lt;rep&gt; — Lead &amp; engineer/);
});

test('Build outreach plan reroutes without replacing existing drafts after a rank change', async () => {
  const calls = [], handlers = {};
  const run = browser({calls,document:{addEventListener:(type,handler)=>{handlers[type]=handler;}}});
  const start = source.indexOf("document.addEventListener('click'");
  run(source.slice(start,source.indexOf("document.addEventListener('submit'",start)));
  run(`work=async (_name,callback)=>callback();navigate=()=>{};render=()=>{};
    const paths=[{id:'maya',target_id:'old',intro_gate:true}];
    state.view={trace:{route:{name:'partner_or_warm_intro'},paths:{connectors:paths},drafts:[
      {contact:'old',kind:'intro_note',route:'warm_intro',recipient:'Maya',text:'Saved edit'}]}};
    action=async name=>calls.push(name);`);
  const build = () => handlers.click({target:{closest:selector=>selector === '[data-action]' ?
    {dataset:{action:'build-plan'}} : null}});
  await build();
  assert.deepEqual(calls, ['reroute']);
  assert.equal(run('trace().drafts[0].text'), 'Saved edit');
  run('trace().drafts=[]');
  await build();
  assert.deepEqual(calls, ['reroute','reroute','regenerate']);
});

test('Contacts rank button opens a move dialog and submits the chosen position to Core', async () => {
  const calls = [], handlers = {};
  const run = browser({calls,FormData:class { get() {return '1';} },
    document:{addEventListener:(type,handler)=>{handlers[type]=handler;}}});
  const start = source.indexOf("document.addEventListener('click'");
  run(source.slice(start,source.indexOf("document.addEventListener('input'",start)));
  run(`work=async (_name,callback)=>callback(); render=()=>{}; closeDialog=()=>calls.push('close');
    openDialog=(title,body)=>calls.push([title,body]);
    action=async (name,data)=>calls.push([name,data]);
    state.view={trace:{contacts:[{id:'a',name:'A',rank:1},{id:'b',name:'B',rank:2}]}};
  `);
  await handlers.click({target:{closest:selector=>selector === '[data-action]' ? {dataset:{action:'rank-contact',id:'b'}} : null}});
  assert.equal(calls[0][0],'Change reach-out rank');
  assert.match(calls[0][1], /Move B[\s\S]*value="1">1<\/option>[\s\S]*value="2" selected>2<\/option>/);
  await handlers.submit({target:{id:'rank-contact-form',dataset:{id:'b'},querySelector:()=>null},preventDefault(){}});
  assert.deepEqual(JSON.parse(JSON.stringify(calls.slice(1))), [['rank-contact',{contact_id:'b',rank:1}],'close']);
});

test('UOB report hierarchy separates name and title while preserving buyer, role and first-target badges', () => {
  const run = browser();
  run(`const lead={id:'federico',name:'Federico <Burgoni>',title:'Head of Strategy & Transformation',rank:1,
    buyer_role:'champion',role_status:'confirmed',relationship:'current_user',relationship_label:'Local CRM'};
    state.view={trace:{contacts:[lead]},contacts:{buying_centres:{'Modernisation programme':[lead]},direct_reports:{federico:[]}}};`);
  const html = run('renderReportingLines()');
  assert.match(html, /<header class="contact-card-head"><div><h4>Federico &lt;Burgoni&gt;<\/h4><p class="hierarchy-title">Head of Strategy &amp; Transformation<\/p><\/div>/);
  for (const badge of ['Champion','Confirmed','Existing connection','Reach out first','Local CRM']) {
    assert.ok(html.includes(`>${badge}</span>`), badge);
  }
  assert.equal((html.match(/first-target/g) || []).length, 1);
  assert.doesNotMatch(html, /Federico <Burgoni>|<h4>[^<]* — /);
});

test('a newly added connector explains why Open sequence is unavailable until an intro exists', () => {
  const run = browser();
  run(`const maya={id:'maya',name:'Maya',centre:'connector'};
    state.view={trace:{contacts:[maya]},contacts:{buying_centres:{Connectors:[maya]}},rules:{}};`);
  let html = run('renderContactCard(person("maya"))');
  assert.ok(/data-action="open-contact" data-id="maya" disabled/.test(html));
  assert.ok(html.includes('No open introduction is available for this connector.'));
  run(`state.view.trace.contacts.push({id:'linh',name:'Linh'});
    state.view.trace.drafts=[{id:'intro',contact:'linh',touch:1,channel:'email'}];
    state.view.next_steps={maya:'intro'};state.view.sequence=[{id:'intro',contact:'linh',touch:1,channel:'email'}];`);
  html = run('renderContactCard(person("maya"))');
  assert.ok(!/data-action="open-contact" data-id="maya" disabled/.test(html));
  run(`state.view.next_steps={};state.view.sequence[0].status='sent';
    state.view.trace.contacts[0].linked_intro={draft_id:'intro',target_contact_id:'linh'};`);
  assert.equal(run('nextStep("maya")'),null);
  html = run('renderContactCard(person("maya"))');
  assert.ok(!/data-action="open-contact" data-id="maya" disabled/.test(html), 'A saved introduction must still open its buyer sequence after sending');
});

test('connector plan rows use the existing intro and keep connector IDs for Core approval', async () => {
  const calls=[];
  const run = browser({calls});
  run(`const target={id:'linh',name:'Linh',include_in_plan:true};
    const connector={id:'maya',name:'Maya',title:'Staff engineer',centre:'connector',include_in_plan:true,
      linked_intro:{draft_id:'intro',target_contact_id:'linh',target_name:'Linh',channel:'email',status:'draft',day:1,touch:1}};
    state.view={trace:{contacts:[target,connector],drafts:[{id:'intro',contact:'linh',touch:1,channel:'email',route:'warm_intro'}]},
      contacts:{buying_centres:{Connectors:[connector]}},next_steps:{maya:'intro'},
      sequence:[{id:'intro',contact:'linh',touch:1,day:1,channel:'email',status:'draft'}],rules:{}};
    navigate=()=>{};runChecks=async()=>calls.push(JSON.stringify(state.approval));`);
  assert.equal(run('outreachTarget(person("maya")).id'),'linh');
  assert.equal(run('nextStep("maya").id'),'intro');
  assert.match(run('renderOutreach()'), /Introduction for Linh\.[\s\S]*Day 1 · Email[\s\S]*data-action="open-contact" data-id="maya" >Open/);
  await run('enterApproval()');
  assert.deepEqual(JSON.parse(calls[0]),{contact_ids:['linh','maya']});
  run('state.view.trace.contacts[0].include_in_plan=false');
  await run('enterApproval()');
  assert.deepEqual(JSON.parse(calls[1]),{contact_ids:['maya']});
  run('state.view.next_steps={};');
  assert.equal(run('nextStep("maya")'),null);
  assert.equal(run('JSON.stringify(approvalContactIDs())'),'["maya"]');
  run('state.view.contacts.buying_centres.Connectors[0].linked_intro=null;');
  const html = run('renderOutreach()');
  assert.match(html, /No open introduction is available for this connector/);
  assert.match(html, /No linked intro ready[\s\S]*data-id="maya" disabled/);
  assert.equal(run('JSON.stringify(approvalContactIDs())'),'["maya"]');
});

test('annual revenue is sourced, escaped and explicit about estimates and missing dates', () => {
  const run = browser();
  run(`state.view={company:{annual_revenue:{value:1840000000,display:'S$1.84 billion',currency:'SGD',period:'FY2026',
    url:'https://example.test/results',event_date:'2026-10-12',recency:'current',estimated:false}}};`);
  const metrics = run('renderResearchMetrics()');
  assert.match(metrics, /<strong>Annual revenue:<\/strong> S\$1.84 billion \(SGD\) for FY2026/);
  assert.doesNotMatch(metrics, /<a\s|href=|Engineers|deal band|inputs known/i);
  assert.match(run('renderAnnualRevenue()'), /href="https:\/\/example.test\/results"[\s\S]*2026-10-12 · Current/);
  assert.doesNotMatch(run('renderAnnualRevenue()'), /estimated|Undated/);
  run(`Object.assign(state.view.company.annual_revenue,{display:'<img>',currency:'S<script>',period:'FY<2026>',estimated:true,event_date:null})`);
  const estimated = run('renderAnnualRevenue()');
  for (const value of ['&lt;img&gt;','S&lt;script&gt;','FY&lt;2026&gt;','(estimated)','Undated']) assert.ok(estimated.includes(value),value);
  assert.doesNotMatch(estimated, /<img>|<script>|2026-10-12/);
  run('state.view.company.annual_revenue.event_date="2026-02-30"');
  assert.match(run('renderAnnualRevenue()'), /Undated/);
  run('state.view.company.annual_revenue.display=""');
  assert.match(run('renderAnnualRevenue()'), /1,840,000,000/);
  for (const url of ['javascript:alert(1)','//example.test/results','https://user:pass@example.test/results','not a URL']) {
    run(`state.view.company.annual_revenue.url=${JSON.stringify(url)}`);
    assert.match(run('renderAnnualRevenue()'), /Annual revenue was not found/);
    assert.doesNotMatch(run('renderAnnualRevenue()'), /href=|1,840,000,000/);
  }
  for (const revenue of [null,{}, {value:-1,currency:'SGD',period:'FY2026',url:'https://example.test'}]) {
    run(`state.view.company.annual_revenue=${JSON.stringify(revenue)}`);
    assert.match(run('renderAnnualRevenue()'), /Annual revenue was not found/);
  }
  assert.doesNotMatch(run('renderResearchMetrics()'), /undefined|null|NaN/);
});

test('Why now renders Core’s dated trigger sentences and does not fall back over an explicit empty list', () => {
  const run = browser();
  run(`state.view={trace:{research_date:'2026-11-29'},company:{why_now:[
    {text:'The company announced <AI> investment.',claim:'A longer original sentence.',trigger:'ai_investment',label:'AI <investment>',url:'https://example.test/news',event_date:'2026-11-20',recency:'current'},
    {claim:'The company faced an outage.',url:'https://example.test/outage',event_date:'2026-09-01',recency:'current'},
    {text:'Undated claim',url:'https://example.test/old',event_date:null},
    {text:'Invalid date',url:'https://example.test/old',event_date:'2026-02-30'},
    {text:'Unsafe source',url:'javascript:alert(1)',event_date:'2026-11-01'},
    {text:'Future claim',url:'https://example.test/future',event_date:'2027-01-01'}],
    sections:{'Current pressure':[{claim:'Legacy pressure.',url:'https://example.test/legacy',event_date:'2026-01-01'}]}}};`);
  const html = run('renderWhyNow()');
  assert.match(html, /^<ol class="plain-list numbered why-now-list"><li><span class="gap-index why-now-index" aria-hidden="true">1<\/span>/);
  assert.match(html, /<span class="gap-index why-now-index" aria-hidden="true">2<\/span>/);
  assert.match(html, /The company announced &lt;AI&gt; investment\./);
  assert.match(html, /AI &lt;investment&gt;/);
  assert.match(html, /The company faced an outage\./);
  assert.match(html, /href="https:\/\/example.test\/news"[\s\S]*2026-11-20 · Current/);
  assert.doesNotMatch(html, /<AI>|longer original|Undated claim|Invalid date|Unsafe source|Future claim|Legacy pressure/);
  run('state.view.company.why_now=[]');
  assert.match(run('renderWhyNow()'), /No dated trigger events/);
  assert.doesNotMatch(run('renderWhyNow()'), /Legacy pressure/);
  run('delete state.view.company.why_now');
  assert.match(run('renderWhyNow()'), /Legacy pressure/);
});

test('Brief description renders the sourced account overview with labeled citations', () => {
  const run = browser();
  run(`state.view={trace:{},company:{account_overview:{
    text:'United Overseas Bank (UOB) was founded in 1935 and offers banking products and services, including deposits, insurance, card, wealth management, investment, and loan products. It has 31,224 employees and annual revenue of S$13,808 million for FY2025.',
    sources:[
      {label:'Founded',url:'https://example.test/annual-report'},
      {label:'Services · Employees',url:'https://example.test/financials.pdf',event_date:'2025-12-31'},
      {label:'Annual revenue',url:'https://example.test/factsheet.pdf'},
      {label:'Unsafe',url:'javascript:alert(1)'}
    ]},sections:{}}};`);
  const html = run('renderAccountOverview()');
  assert.match(html,/United Overseas Bank \(UOB\) was founded in 1935/);
  assert.match(html,/It has 31,224 employees and annual revenue of S\$13,808 million for FY2025\./);
  assert.match(html,/Founded<\/a>/);
  assert.match(html,/Services · Employees, 2025-12-31<\/a>/);
  assert.match(html,/Annual revenue<\/a>/);
  assert.doesNotMatch(html,/javascript:|Unsafe<\/a>/);
  assert.match(run('renderResearch()'),/banking products and services, including deposits/);
  run('delete state.view.company.account_overview');
  assert.equal(run('renderAccountOverview()'),'');
});

test('Route header shows the plain-language route and never the unknown band', () => {
  const run = browser();
  run(`state.view={trace:{input:{name:'UOB'},deal_size:{band:'unknown'},route:{name:'direct'}},company:{route_display:{category:'crm_reengagement',label:'CRM re-engagement',detail:'Devon Lim · current user'}}};`);
  const html = run(`accountHeading({showRoute:true})`);
  assert.match(html,/Route:<\/strong> CRM re-engagement · Devon Lim · current user/);
  assert.doesNotMatch(html,/Unknown|Direct/);

  run(`state.view.company.route_display={category:'warm_intro',label:'Warm intro',detail:'via Cognizant'};`);
  assert.match(run(`accountHeading({showRoute:true})`),/Route:<\/strong> Warm intro · via Cognizant/);

  run(`state.view.company.route_display={category:'cold',label:'Cold outreach',detail:''};`);
  assert.match(run(`accountHeading({showRoute:true})`),/Route:<\/strong> Cold outreach/);

  run('delete state.view.company.route_display');
  assert.match(run(`accountHeading({showRoute:true})`),/Route:<\/strong> Cold outreach/);
});

test('Summary uses slim sizing cards and Detailed report keeps sizing inputs and sources', () => {
  const run = browser();
  run(`state.view={trace:{deal_size:{band:'large',total:8,known_inputs:2,inputs:[
      {name:'employees',value:12000,pts:2,url:'https://example.test/employees',event_date:'2026-05-28'},
      {name:'engineers',value:3000,label:'estimated',pts:3,source:'s1',event_date:'2026-05-29'}]},
    facts:[{id:'f1',claim:'They build <payments>.',source:'s1',event_date:'2026-05-29'}],
    sources:[{id:'s1',url:'https://example.test/news'}]},
    company:{annual_revenue:{value:500000000,display:'US$500 million',currency:'USD',period:'FY2026',
      url:'https://example.test/revenue',event_date:'2026-05-21'},
      account_details:{employee_count:{value:12000,url:'https://example.test/employees',event_date:'2026-05-28'},
      funding_stage:{value:'Series <C>',url:'https://example.test/stage',event_date:'2026-05-20'}},
      what_we_dont_know:['Who owns <pilot>?'],sections:{'What they build':[
      {claim:'They build <payments>.',url:'https://example.test/news',event_date:'2026-05-29'}]}},
    evidence:{icp_strength:'strong',lookalike:{name:'Comparable <bank>',why:'Comparable <bank>.'},cards:[
      {id:'one',signal:'eng_hiring',tier:'top',facts:['f1'],why_it_matters:'A named <capacity> gap.',suggested_pilot:'Try a <pilot>.'},
      {id:'two',signal:'funding',tier:'mid',facts:[]}]}};`);
  const metrics = run('renderResearchMetrics()');
  assert.match(metrics, /<div class="metric"><div class="eyebrow">Company size<\/div><div class="metric-facts"><p><strong>Employee(?:s| count)?:<\/strong> 12,000<\/p><p><strong>Annual revenue:<\/strong> US\$500 million \(USD\) for FY2026<\/p><\/div><\/div>/);
  for (const text of ['1 top · 1 mid','Comparable &lt;bank&gt;','Similarity heuristic']) assert.ok(metrics.includes(text), text);
  assert.doesNotMatch(metrics, /<a\s|href=|Engineers|Series|Large deal band|8 points|inputs known/i);
  const detail = run('renderDetailedReport()');
  for (const text of ['Account information and market position','Series &lt;C&gt;','US$500 million (USD) for FY2026',
    'Deal band inputs','Employees','12,000','Engineers','3,000','Estimated']) assert.ok(detail.includes(text), text);
  assert.doesNotMatch(detail, /deal band\.|inputs known|placeholder model/i);
  assert.match(detail, /href="https:\/\/example.test\/employees"/);
  assert.match(detail, /href="https:\/\/example.test\/stage"/);
  assert.match(detail, /href="https:\/\/example.test\/revenue"/);
  assert.match(detail, /href="https:\/\/example.test\/news"[\s\S]*2026-05-29/);
  assert.doesNotMatch(detail, /Series <C>/);
  const html = run('renderSummarySection()');
  for (const text of ['They build &lt;payments&gt;.','A named &lt;capacity&gt; gap.','Try a &lt;pilot&gt;.','Who owns &lt;pilot&gt;?']) {
    assert.ok(html.includes(text), text);
  }
  assert.match(html, /href="https:\/\/example.test\/news"[^>]*[\s\S]*2026-05-29/);
  assert.match(html, /data-fact-id="f1"/);
  assert.doesNotMatch(html, /<payments>|<pilot>|<capacity>|<bank>/);
});

test('Recent news validates dates and safe sources, deduplicates and sorts newest first', () => {
  const run = browser();
  run(`state.view={trace:{sources:[
      {id:'official',url:'https://example.test/news',type:'newsroom'},
      {id:'other',url:'https://independent.test/story',type:'exa_contents'}],facts:[
      {id:'old',claim:'An older update.',source:'official',event_date:'2026-01-01'},
      {id:'third',claim:'Third-party update.',source:'other',event_date:'2026-05-29'},
      {id:'new',claim:'Newest <update>.',source:'official',event_date:'2026-05-29'},
      {id:'duplicate',claim:'Newest <update>.',source:'official',event_date:'2026-05-29'},
      {id:'direct',claim:'Direct URL update.',url:'https://example.test/press',event_date:'2026-04-30'},
      {id:'undated',claim:'No date.',source:'official'},
      {id:'invalid',claim:'Not a real day.',source:'official',event_date:'2026-02-30'},
      {id:'bad-url',claim:'Unsafe.',url:'javascript:alert(1)',event_date:'2026-06-01'},
      {id:'credentials',claim:'Private URL.',url:'https://user:password@example.test',event_date:'2026-06-01'}]}};`);
  assert.equal(run('recentNews().map(row=>row.id).join(",")'), 'new,third,direct,old');
  const html = run('renderNews()');
  assert.equal((html.match(/Newest &lt;update&gt;/g) || []).length, 1);
  assert.ok(html.indexOf('2026-05-29') < html.indexOf('2026-04-30'));
  assert.match(html, /datetime="2026-05-29"/);
  assert.match(html, /target="_blank" rel="noopener noreferrer"/);
  assert.doesNotMatch(html, /<update>|No date\.|Not a real day|Unsafe\.|Private URL|password|javascript:/);
});

test('news categories are explicit, claims lead each row, and no filler rows render', () => {
  const run = browser();
  run(`state.view={trace:{facts:[
    {id:'f_funding_1',claim:'Raised funding.',url:'https://example.test/press',event_date:'2026-04-01'},
    {id:'f_aitool_1',claim:'Uses an assistant.',url:'https://example.test/press',event_date:'2026-04-02'},
    {id:'partner',claim:'Announced a partnership.',url:'https://example.test/press',event_date:'2026-04-03'},
    {id:'article',claim:'Published a build note.',url:'https://example.test/blog/post',event_date:'2026-04-04'},
    {id:'leader',claim:'Appointed a CTO.',url:'https://example.test/leadership/update',event_date:'2026-04-05'},
    {id:'hiring',claim:'Open positions.',url:'https://example.test/careers/open',event_date:'2026-04-06'},
    {id:'programme',claim:'A modernisation programme.',url:'https://example.test/press',event_date:'2026-04-07'}]}};`);
  const html = run('renderNews()');
  for (const category of ['Fundraising','Competitive landscape','Partnership','Article / engineering blog','Leadership','Hiring','Programme']) {
    assert.ok(html.includes(category), category);
  }
  for (const claim of ['Raised funding.','Announced a partnership.','A modernisation programme.']) {
    assert.ok(html.includes(claim), `claim must lead its row: ${claim}`);
  }
  assert.doesNotMatch(html, /No public items found|See Why now/);
  run('state.view.trace.facts=[]');
  assert.match(run('renderNews()'), /No dated, sourced news items found/);
  assert.doesNotMatch(run('renderNews()'), /No public items found/);
});

test('report hierarchy survives malformed cycles and labels connectors without inventing relationships', () => {
  const run = browser();
  run(`state.view={trace:{contacts:[
    {id:'a',name:'Leader',title:'CTO',reports_to:'b'},
    {id:'b',name:'Report',title:'Head of platform',reports_to:'a'},
    {id:'c',name:'Connector <rep>',title:'VP',centre:'connector',reason:'Rep connection.'}]},
    contacts:{direct_reports:{a:['b'],b:['a'],c:[]},missing_roles:['Security & risk']}};`);
  const html = run('renderReportingLines()');
  assert.equal((html.match(/<h4>Leader<\/h4>/g) || []).length, 1);
  assert.equal((html.match(/<h4>Report<\/h4>/g) || []).length, 1);
  assert.match(html, /Connector &lt;rep&gt;/);
  assert.match(html, /Existing connection/);
  assert.match(html, /Security &amp; risk — no named lead identified/);
  assert.doesNotMatch(html, /Economic buyer|Champion|<rep>/);
});

test('Contacts includes centre counts, safe sourced cards, collapsed details and plan footer', () => {
  const run = browser();
  run(`const lead={id:'a',name:'Lead <script>',title:'CTO',rank:1,role_status:'confirmed',include_in_plan:true,
    profile_url:'https://example.test/lead',reason:'Owns the <team>.',likely_cares:['Platform reliability']};
    const child={id:'b',name:'Child',title:'Head of platform',rank:2,role_status:'predicted',reports_to:'a'};
    state.contact='a'; state.view={trace:{contacts:[lead,child]},contacts:{buying_centres:{
      'Executive sponsor':[lead],'Engineering / platform':[child],'Modernisation programme':[],
      'Security / risk (supporting)':[]},direct_reports:{a:['b'],b:[]},missing_roles:['Security lead']}};`);
  const html = run('renderContacts()');
  for (const title of ['All contacts <span>2','Executive sponsor <span>1','Security / risk (supporting) <span>None',
    'Why this person','What they likely care about','Platform reliability','Suggested opener','<h4>Cold outreach</h4>',
    'Child — Head of platform','currently 1">1</button>','Relationship: Not supplied','Channel: Not supplied',
    'Last touch: Not supplied by CRM','Email: not enriched','1 selected','Lead &lt;script&gt;','Build outreach plan']) {
    assert.ok(html.includes(title), title);
  }
  assert.match(html, /href="https:\/\/example.test\/lead"/);
  assert.doesNotMatch(html, /Reach out first/);
  assert.match(html, /Predicted/);
  assert.doesNotMatch(html, /<script>|<team>|Economic buyer|Champion|Never contacted/);
  assert.match(html, /<details class="contact-card-details"><summary>Details<\/summary>/);
  assert.match(html, /data-contact-verification="b"/);
  assert.doesNotMatch(html, /contact-detail|Include in outreach plan|data-contact-verification="a"/);
});

test('Contacts card tags show only Potential sponsor and Predicted when applicable', () => {
  const run = browser();
  run(`state.view={trace:{contacts:[]}};`);
  const tags = contact => [...run(`renderContactCard(${JSON.stringify(contact)})`)
    .matchAll(/<span class="tag [^"]*">([^<]+)<\/span>/g)].map(match=>match[1]);
  const sponsor={id:'sponsor',name:'Sponsor',centre:'executive_sponsor',buyer_role:'economic_buyer',relationship:'current_user'};
  assert.deepEqual(tags({...sponsor,role_status:'predicted'}), ['Potential sponsor']);
  assert.deepEqual(tags({...sponsor,role_status:'confirmed'}), ['Potential sponsor']);
  assert.deepEqual(tags({id:'lead',name:'Lead',centre:'engineering_platform',buyer_role:'champion',role_status:'predicted'}), []);
  assert.deepEqual(tags({id:'connector',name:'Connector',centre:'connector',buyer_role:'connector',role_status:'rep-confirmed'}), ['Verified']);
  assert.deepEqual(tags({...sponsor,deprioritised_reason:'Later'}), ['Potential sponsor']);
});

test('Contacts verifies a role from its top-right status dropdown', async () => {
  const calls = [], handlers = {};
  const run = browser({calls,document:{addEventListener:(type,handler)=>{handlers[type]=handler;}}});
  const start = source.indexOf("document.addEventListener('change'");
  run(source.slice(start,source.indexOf('// Keep the chosen excerpt',start)));
  run(`work=async (_name,callback)=>callback();render=()=>{};notice=()=>{};
    const contact={id:'lead',name:'Lead',buyer_role:'champion',role_status:'predicted'};
    state.view={trace:{contacts:[contact]}};
    action=async (name,data)=>{calls.push([name,data]);contact.role_status='rep-confirmed';};`);
  const card = () => run('renderContactCard(contact)');
  const header = html => html.split('</header>')[0];
  assert.match(header(card()), /<select[^>]*data-contact-verification="lead"[\s\S]*<option value="predicted">Predicted<\/option><option value="verified">Verified/);
  await handlers.change({target:{value:'verified',dataset:{contactVerification:'lead'}}});
  assert.deepEqual(JSON.parse(JSON.stringify(calls)), [['verify-contact',{contact_id:'lead'}]]);
  assert.match(header(card()), /<div class="tags"><span class="tag green">Verified<\/span>/);
  assert.doesNotMatch(card(), /I verified this role|Rep confirmed|data-contact-verification/);
});

test('Contacts opens and cancels the inline reason, then saves and restores the row', async () => {
  const calls = [], handlers = {};
  const field = {focus:()=>calls.push('reason focus')};
  const form = {id:'deprioritise-contact-form',dataset:{id:'a'},hidden:true,
    reset:()=>calls.push('reset'),querySelector:selector=>selector === '[name="reason"]' ? field : {}};
  const toggle = {hidden:false,focus:()=>calls.push('button focus')};
  const row = {querySelector:selector=>selector === 'form' ? form : toggle};
  const run = browser({calls,FormData:class { get() {return '  Revisit <next> quarter.  ';} },
    document:{addEventListener:(type,handler)=>{handlers[type]=handler;}}});
  const start = source.indexOf("document.addEventListener('click'");
  run(source.slice(start,source.indexOf("document.addEventListener('input'",start)));
  run(`work=async (_name,callback)=>callback();render=()=>{};action=async (name,data)=>calls.push([name,data]);
    const lead={id:'a',name:'Lead',include_in_plan:true};
    state.view={trace:{contacts:[lead]},contacts:{buying_centres:{'Executive sponsor':[lead]}}};`);
  const click = action => handlers.click({target:{closest:selector=>selector === '[data-action]' ? {
    dataset:{action,id:'a'},closest:()=>row
  } : null}});
  assert.match(run('renderContacts()'), /id="deprioritise-contact-a"[^>]*hidden[\s\S]*name="reason" required/);
  await click('deprioritise-contact');
  assert.equal(form.hidden,false);
  assert.equal(toggle.hidden,true);
  await click('cancel-deprioritise');
  assert.equal(form.hidden,true);
  assert.equal(toggle.hidden,false);
  await click('deprioritise-contact');
  await handlers.submit({target:form,preventDefault(){}});
  run(`Object.assign(lead,{include_in_plan:false,deprioritised_reason:'Revisit <next> quarter.'})`);
  const html = run('renderContacts()');
  assert.match(html, />Deprioritised:<.*Revisit &lt;next&gt; quarter\./s);
  assert.match(html, /data-action="restore-contact" data-id="a">Restore/);
  assert.doesNotMatch(html, /data-action="draft-and-send"/);
  assert.match(html, /0 selected/);
  await click('restore-contact');
  assert.deepEqual(JSON.parse(JSON.stringify(calls)), ['reason focus','reset','button focus','reason focus',
    ['deprioritise-contact',{contact_id:'a',reason:'Revisit <next> quarter.'}],
    ['restore-contact',{contact_id:'a'}]]);
});

test('a non-included contact can be added directly to the outreach plan', async () => {
  const calls = [], handlers = {};
  const run = browser({calls,document:{addEventListener:(type,handler)=>{handlers[type]=handler;}}});
  const start = source.indexOf("document.addEventListener('click'");
  run(source.slice(start,source.indexOf("document.addEventListener('submit'",start)));
  run(`work=async (_name,callback)=>callback(); render=()=>{};
    state.view={trace:{contacts:[{id:'a',name:'Added contact',include_in_plan:false}]}};
    action=async (name,data)=>{calls.push([name,data]); trace().contacts[0].include_in_plan=data.included;};`);
  assert.match(run("renderContactCard(person('a'))"), /data-action="include-contact"[^>]*>Add to plan/);
  await handlers.click({target:{closest:selector=>selector === '[data-action]' ?
    {dataset:{action:'include-contact',id:'a'}} : null}});
  assert.deepEqual(JSON.parse(JSON.stringify(calls)), [['select-contact',{contact_id:'a',included:true}]]);
  assert.doesNotMatch(run("renderContactCard(person('a'))"), /Add to plan/);
  run("Object.assign(trace().contacts[0],{include_in_plan:false,deprioritised_reason:'Later'})");
  assert.doesNotMatch(run("renderContactCard(person('a'))"), /Add to plan/);
});

test('Draft & send regenerates only a missing draft before opening the shared review flow', async () => {
  const calls = [], handlers = {};
  const run = browser({calls,document:{addEventListener:(type,handler)=>{handlers[type]=handler;}}});
  const start = source.indexOf("document.addEventListener('click'");
  run(source.slice(start,source.indexOf("document.addEventListener('submit'",start)));
  run(`work=async (_name,callback)=>callback();
    state.view={trace:{contacts:[{id:'a',name:'Lead'}],drafts:[]},sequence:[]};
    action=async (name,data)=>{
      calls.push([name,data.contact_id]);
      trace().drafts=[{id:'first',contact:'a',touch:1,channel:'email'}];
      state.view.sequence=[{id:'first',contact:'a',touch:1,channel:'email',status:'draft'}];
    };
    openSendFlow=async (id,touch)=>calls.push(['review',id,touch]);`);
  const click = () => handlers.click({target:{closest:selector=>selector === '[data-action]' ? {
    dataset:{action:'draft-and-send',id:'a'}
  } : null}});
  await click();
  await click();
  assert.deepEqual(JSON.parse(JSON.stringify(calls)), [['regenerate','a'],['review','a',1],['review','a',1]]);
});

test('Contacts reviews saved buyer or connector drafts without replacing them', async () => {
  const calls = [], handlers = {};
  const dialog = {open:false,showModal(){this.open=true;},close(){this.open=false;}};
  const run = browser({calls,document:{addEventListener:(type,handler)=>{handlers[type]=handler;},
    querySelector:selector=>selector === '#dialog' ? dialog : null}});
  const start = source.indexOf("document.addEventListener('click'");
  run(source.slice(start,source.indexOf("document.addEventListener('submit'",start)));
  run(`work=async (_name,callback)=>callback();render=()=>{};navigate=screen=>{state.screen=screen;};
    state.screen='contacts';
    const buyer={id:'a',name:'Buyer'};
    const path={id:'c',target_id:'a',name:'Connector Rep',intro_gate:true,email:'connector@example.test'};
    const intro={id:'warm',contact:'a',touch:1,kind:'intro_note',route:'warm_intro',channel:'email',recipient:'Connector Rep'};
    const email={id:'cold',contact:'a',touch:4,kind:'first_email',route:'direct',channel:'email',recipient:'Buyer',collapsed:true,text:'Saved edit'};
    state.view={trace:{contacts:[buyer],paths:{connectors:[path]},drafts:[email],route:{name:'partner_or_warm_intro'}},
      sequence:[{id:'cold',status:'draft'}]};
    action=async (name,data)=>{
      if (name !== 'checks') throw new Error('Existing drafts must not regenerate');
      calls.push(data);
      return [];
    };`);
  const missing = run('renderContactCard(person("a"))');
  assert.match(missing, /Connector Rep can connect us[\s\S]*No intro drafted for this connector/);
  assert.doesNotMatch(missing, /data-action="message-connector"|Build the outreach plan to draft an intro/);
  run(`trace().drafts.push(intro);state.view.sequence.push({id:'warm',status:'draft'});path.intro_gate=false`);
  assert.doesNotMatch(run('renderContactCard(person("a"))'), /data-action="message-connector"/);
  run(`path.intro_gate=true`);
  assert.match(run('renderContactCard(person("a"))'), /data-via="c">Message Connector<\/button>/);
  const click = (action,via) => handlers.click({target:{closest:selector=>selector === '[data-action]' ? {
    dataset:{action,id:'a',via}
  } : null}});
  await click('draft-and-send');
  assert.equal(run('state.screen'), 'contacts');
  assert.equal(dialog.open, true);
  assert.match(dialog.innerHTML, /Review Step 4 · Buyer[\s\S]*Saved edit/);
  assert.equal(calls[0].touch, 4);
  await click('message-connector','c');
  assert.equal(run('state.screen'), 'contacts');
  assert.equal(dialog.open, true);
  assert.equal(run('state.review.draft.id'), 'warm');
  assert.equal(calls[1].touch, 1);
  assert.deepEqual({...calls[1].recipient_emails}, {c:'connector@example.test'});
  assert.equal(run("draftsFor('a').find(row=>row.id==='cold').text"), 'Saved edit');
  assert.match(dialog.innerHTML, /data-recipient="c" value="connector@example\.test"/);
  await run("intro.channel='whatsapp'; calls.length=0;");
  await click('message-connector','c');
  assert.equal(run('state.channel'), 'whatsapp');
  assert.match(dialog.innerHTML, /Prepare WhatsApp copy/);
  assert.equal(calls[0].prefer_email, false);
  run(`trace().drafts=[intro]; calls.length=0;`);
  await assert.rejects(click('draft-and-send'), /No open email draft is available/);
  assert.deepEqual(calls, []);
  assert.equal(run("draftsFor('a').find(row=>row.id==='warm').channel"), 'whatsapp');
});

test('reason for interest and notepad persist separately without crossing account boundaries', async () => {
  const sent = [];
  const run = browser({sent});
  run(`state.view={trace:{run_id:'r1',input:{name:'Account'}},notes:[]};
    api=async (url,options)=>{if(options){const payload=options.data.data;sent.push(payload);state.view.notes.push(payload)}else return state.view};
    state.notesDraft='Unsaved <note>';state.interestDraft='Inbound interest';`);
  assert.match(run('notepadHTML()'), /value="Inbound interest" selected/);
  assert.match(run('notepadHTML(true)'), /Unsaved &lt;note&gt;/);
  await run('saveAccountNotes(state.notesDraft,state.interestDraft)');
  assert.deepEqual(sent.map(row=>({section:row.section,text:row.text})), [
    {section:'interest',text:'Inbound interest'},{section:'account',text:'Unsaved <note>'}]);
  assert.equal(run('state.interestDraft'), null);
  assert.equal(run('state.notesDraft'), null);
  assert.match(run('notepadHTML()'), /Unsaved &lt;note&gt;/);
  await run('saveAccountNotes("Unsaved <note>","Inbound interest")');
  assert.equal(sent.length, 2);
  run('state.interestDraft="Other"; resetRunState(); state.view={trace:{},notes:[]}');
  assert.equal(run('state.interestDraft'), null);
  assert.doesNotMatch(run('notepadHTML()'), /value="Other" selected|Unsaved &lt;note&gt;/);
});

test('a notepad save stays on its starting account when navigation finishes between writes', async () => {
  const requests=[];
  let finishInterest;
  const pending=new Promise(resolve=>{finishInterest=resolve});
  const run=browser({requests,pending});
  run(`state.view={trace:{run_id:'old',input:{name:'Old account'}},notes:[]};
    api=async (url,options)=>{requests.push({url,options});if(requests.length===1)await pending;};`);
  const saved=run('saveAccountNotes("Old private note","Inbound interest")');
  run(`resetRunState();state.view={trace:{run_id:'new',input:{name:'New account'}},notes:[]};
    state.notesDraft='New unsaved note';state.interestDraft='Other';`);
  finishInterest();
  assert.equal(await saved,false);
  assert.deepEqual(requests.map(row=>row.url),['/api/runs/old/comment','/api/runs/old/comment']);
  assert.equal(requests[1].options.data.data.quote,'Old account');
  assert.equal(run('state.notesDraft'),'New unsaved note');
  assert.equal(run('state.interestDraft'),'Other');
  assert.equal(run('runID()'),'new');
});

test('CRM relationships stay private, contact matches are exact and positioning keeps its caveat', () => {
  const run = browser();
  run(`state.view={trace:{contacts:[]},company:{crm:{label:'proprietary',relationships:[
    {name:'Linh <Tran>',role:'Head & Lead',status:'past_champion',owner:'Account <owner>'}]}},
    evidence:{ai_footprint:{angle:'complement',tools:['Copilot <test>'],devin_position:'replaces',
      devin_position_basis:'No tools detected; not proof of absence.',sources:[]}}};`);
  const html = run('renderInternalInfo()');
  for (const text of ['Linh &lt;Tran&gt;','Head &amp; Lead','Past champion','Account &lt;owner&gt;']) {
    assert.ok(html.includes(text), text);
  }
  assert.doesNotMatch(html, /proprietary CRM context|Internal — from CRM/);
  const matched = run(`renderContactCard({id:'linh',name:'Linh <Tran>',title:'Lead'})`);
  assert.doesNotMatch(matched, /Existing connection/);
  assert.match(matched, /Relationship: Past champion/);
  assert.doesNotMatch(run(`renderContactCard({id:'other',name:'Linh',title:'Lead'})`), /Existing connection|Past champion/);
  const competitive = run('renderCompetitiveIntel()');
  assert.match(competitive, /Copilot &lt;test&gt;/);
  assert.match(competitive, /Devin position: Replaces/);
  assert.match(competitive, /not proof of absence/);
  assert.doesNotMatch(run('renderOutreach()'), /Account &lt;owner&gt;|Head &amp; Lead/);
  assert.doesNotMatch(html+matched+competitive, /<owner>|<test>|<Tran>/);
});

test('lookalikes use six sourced columns without per-row fixture tags', () => {
  const run = browser();
  run(`state.view={trace:{},evidence:{lookalike_rows:[{name:'Example <bank>',url:'https://example.test/customer',
    why:'Shared industry; not evidence of a relationship.',mock_why:'Similar <size>.',
    work_summary:'Scoped a <pilot>.',work_date:'2026-05-12',impact:'Faster <reviews>.',deal_size:'US$10k–25k',
    status:'paused',mock_label:'Mock fixture',label:'example — verify before use'}],
    cards:[{suggested_pilot:'Try a <test>.'}]}};`);
  const html = run('renderLookalikeTable()');
  assert.equal((html.match(/<th scope="col">/g)||[]).length, 6);
  for (const title of ['Client name','Why lookalike','What we did + when','Client impact','Deal size','Status',
    'Example &lt;bank&gt;','Similar &lt;size&gt;.','Scoped a &lt;pilot&gt;.','Faster &lt;reviews&gt;.',
    'US$10k–25k','Paused','not evidence of a relationship']) assert.ok(html.includes(title), title);
  assert.match(html, /<span class="tag amber">Similarity heuristic<\/span>/);
  assert.doesNotMatch(html, /Mock fixture|example — verify before use/);
  assert.match(run('renderSimilarAccounts()'), /Includes demo fixture data — verify before use\./);
  assert.doesNotMatch(run('renderSimilarAccounts()'), /<span class="tag amber">Mock fixture<\/span>/);
  assert.doesNotMatch(html, /fictional and are not supported by the public customer source|Similarity heuristic only|Public customer source\./);
  assert.match(html, /href="https:\/\/example.test\/customer" target="_blank" rel="noopener noreferrer"/);
  assert.match(html, /<time datetime="2026-05-12">/);
  assert.match(run('renderSimilarAccounts()'), /Try a &lt;test&gt;\./);
  assert.doesNotMatch(html, /<bank>|<size>|<pilot>|<reviews>/);
  run(`state.view.evidence.lookalike_rows=[{name:'Unlinked <example>',url:'javascript:alert(1)'}]`);
  assert.doesNotMatch(run('renderLookalikeTable()'), /javascript:|<example>|<a /);
  assert.match(run('renderLookalikeTable()'), /Date not supplied/);
  run('state.view.evidence.lookalike_rows=[]');
  assert.match(run('renderLookalikeTable()'), /No similar customer supplied/);
});

test('research report removes sentence-length explainers and per-row fixture tags', () => {
  const run = browser();
  run(`state.view={trace:{contacts:[]},company:{sections:{},crm:{relationships:[],prior_touches:[
    {date:'2026-08-12',type:'Event',owner:'Owner',what:'Discussed a pilot.',outcome:'Follow-up sent.',label:'Mock fixture'}]}},
    contacts:{},evidence:{cards:[],lookalike_rows:[{name:'Example bank',url:'https://example.test/customer',
      mock_label:'Mock fixture',why:'Similar industry.',work_summary:'Scoped a pilot.'}]}};`);
  const html = run('renderResearch()');
  for (const text of [
    'Buying-centre leads and reporting lines. Reporting lines are predicted from title hierarchy, not confirmed.',
    'A sourced detail to help start the conversation.',
    'Internal / sample comparison, not verified won-deal records.',
    'Mock fixture work is fictional; the public source confirms only the customer reference.',
    'Similarity heuristic only, not evidence of a relationship with this account.',
    'Public customer source.',
    'Internal — from CRM. Local context only. Not included in outreach or exports.',
    'Internal — proprietary CRM context, not public research.',
    'Public mentions do not confirm current usage. Lifecycle references describe published support dates, not the account’s support agreement.'
  ]) assert.ok(!html.includes(text),`removed explainer must not render: ${text}`);
  assert.doesNotMatch(html, /<span class="tag amber">Mock fixture<\/span>/);
  assert.doesNotMatch(html, /example — verify before use<\/span>/);
  assert.match(html, /Includes demo fixture data — verify before use\./);
  assert.match(html, /<span class="tag amber">Similarity heuristic<\/span>/);
});

test('technology rows use compact Details links for public and lifecycle sources', () => {
  const run = browser();
  run(`state.view={trace:{},company:{tech_stack:[{name:'Java <8>',claim:'A page mentions Java <8>.',
    url:'https://example.test/engineering',event_date:'2026-05-12',lifecycle:{claim:'Premier support ended.',
    url:'https://endoflife.date/oracle-jdk',event_date:'2022-03-01'}},{name:'COBOL',claim:'An undated mention.',
    url:'javascript:alert(1)',event_date:null,lifecycle:null}]}};`);
  const html = run('renderTechStack()');
  assert.match(html, /Technology<\/th><th scope="col">Status<\/th><th scope="col">Details<\/th>/);
  for (const text of ['Java &lt;8&gt;','Dated public mention','Undated public mention','Lifecycle reference available',
    'Public mention, 2026-05-12','Lifecycle reference, 2022-03-01','No source link supplied.']) assert.ok(html.includes(text), text);
  assert.match(html, /href="https:\/\/example.test\/engineering"[^>]*aria-label="Public mention for Java &lt;8&gt;"[^>]*>Public mention, 2026-05-12<\/a>/);
  assert.match(html, /href="https:\/\/endoflife.date\/oracle-jdk"[^>]*>Lifecycle reference, 2022-03-01<\/a>/);
  assert.doesNotMatch(html, /How we know|A page mentions Java|Premier support ended|Public mentions do not confirm current usage|support agreement|javascript:|<8>/);
});

test('rich CRM renders prior touches as internal data and never the per-contact detail fields', () => {
  const run = browser();
  run(`state.view={trace:{},company:{crm:{relationships:[{name:'Linh',role:'Lead',status:'past_champion',
    owner:'Owner <one>',label:'Mock fixture',flags:['Sponsor <candidate>'],event_attendance:['Engineering roundtable'],
    trials:['Sandbox walkthrough'],product_usage:'No production usage.',rep_notes:['Ask about <scope>.']}],prior_touches:[
    {date:'2026-08-12',type:'Event',owner:'Owner <one>',what:'Discussed <tests>.',outcome:'Follow-up sent.',
    contact:'Linh',label:'Mock fixture'},{date:'2026-08-01',type:'Email',owner:'Owner two',what:'Asked about a pilot.',
    outcome:'Reply pending.',contact:null,label:'Local CRM'}]}}};`);
  const html = run('renderInternalInfo()');
  for (const text of ['2026-08-12','Event','Discussed &lt;tests&gt;.',
    'Follow-up sent.','Contact: Linh','2026-08-01','Reply pending.']) assert.ok(html.includes(text), text);
  for (const removed of ['Owner and flags','Event attendance','Trials or product usage','Notes other reps have entered',
    'Sponsor &lt;candidate&gt;','Engineering roundtable','Sandbox walkthrough','No production usage.','Ask about &lt;scope&gt;.'])
    assert.ok(!html.includes(removed), `removed section must not render: ${removed}`);
  assert.doesNotMatch(html, /<span class="tag amber">Mock fixture<\/span>|<span class="tag amber">Local CRM<\/span>/);
  assert.match(html, /Includes demo fixture data — verify before use\./);
  assert.doesNotMatch(html, /Internal — from CRM|Local context only|Not included in outreach or exports/);
  assert.doesNotMatch(html, /<one>|<candidate>|<scope>|<tests>/);
  assert.doesNotMatch(run('renderOutreach()'), /Reply pending\./);
  assert.equal(run('trace().crm'), undefined);
});

test('contact annotations are consumed from the API view without mutating the saved trace', () => {
  const run = browser();
  run(`const base={id:'a',name:'Linh',title:'Lead',rank:5,centre:'modernisation_programme',role_status:'confirmed',include_in_plan:true};
    state.contact='a';state.view={trace:{contacts:[base],paths:{connectors:[{id:'c',name:'Connector <one>',target_id:'a',
      intro_gate:true,evidence:'Known overlap.',level:'Confirmed',source:'https://example.test/connection'}]},drafts:[
      {contact:'a',kind:'intro_note',recipient:'Connector <one>',text:'Connector-only email.',touch:1},
      {contact:'a',kind:'linkedin_note',recipient:'Linh',text:'Saved <opener>.',touch:2}]},contacts:{buying_centres:{Programme:[
      {...base,reach_out_rank:1,buyer_role:'champion',relationship:'past_champion',relationship_label:'Mock fixture',
       channel:'warm_intro',likely_cares:['Migration <milestones>'],last_touch:{date:'2026-08-12',type:'Event',
       owner:'Owner',what:'Private touch detail.',outcome:'Follow-up sent.',label:'Mock fixture'}}]},direct_reports:{a:[]}}};`);
  assert.equal(run('person("a").reach_out_rank'), 1);
  assert.equal(run('trace().contacts[0].relationship'), undefined);
  const html = run('renderContacts()');
  for (const text of ['Past champion','Mock fixture','Warm intro (recommended)',
    '2026-08-12','Migration &lt;milestones&gt;','Saved &lt;opener&gt;.','Connector &lt;one&gt; → Linh',
    '<h4>Connector &lt;one&gt; can connect us</h4>','Cleared by Core for an introduction.',
    'Private touch detail.','Follow-up sent.']) assert.ok(html.includes(text), text);
  assert.doesNotMatch(html, /Connector-only email\.|planning suggestions|From the current saved draft|<opener>|<milestones>|<one>/);
  assert.doesNotMatch(run('renderOutreach()'), /Private touch detail\./);
});

test('LinkedIn follow-ups open the actual recipient’s profile, never the underlying buyer’s', () => {
  const run = browser();
  run(`state.contact='linh';state.touch=2;state.channel='linkedin';state.view={trace:{contacts:[
    {id:'linh',name:'Linh',profile_url:'https://www.linkedin.com/in/linh'},
    {id:'maya',name:'Maya',centre:'connector',profile_url:'https://www.linkedin.com/in/maya'}],
    drafts:[{id:'followup',contact:'linh',touch:2,channel:'linkedin',recipient:'Maya',text:'A connector follow-up.'}]},
    sequence:[{id:'followup',contact:'linh',touch:2,channel:'linkedin',status:'scheduled',day:3}],rules:{}};`);
  assert.ok(run('renderSequence()').includes('href="https://www.linkedin.com/in/maya"'));
  assert.ok(!run('renderSequence()').includes('href="https://www.linkedin.com/in/linh"'));
  run('state.view.trace.contacts[1].profile_url="https://www.linkedin.com/company/example"');
  assert.ok(!run('renderSequence()').includes('Open profile'));
  assert.ok(!run('renderContactCard(person("maya"))').includes('href="https://www.linkedin.com/company/example"'));
  run('state.view.trace.contacts[1].profile_url="https://www.uob.com.sg/about"');
  assert.ok(!run('renderSequence()').includes('Open profile'));
  assert.ok(run('renderContactCard(person("maya"))').includes('href="https://www.uob.com.sg/about"'));
  run('state.view.trace.contacts[1].profile_url="javascript:alert(1)"');
  assert.ok(run('renderSequence()').includes('Recipient profile not supplied.'));
  assert.ok(!run('renderSequence()').includes('Open profile'));
  run('state.view.trace.drafts[0].recipient="Unknown person"');
  assert.ok(!run('renderSequence()').includes('Open profile'));
  run('delete state.view.trace.drafts[0].recipient');
  assert.ok(run('renderSequence()').includes('href="https://www.linkedin.com/in/linh"'));
});

test('warm connector follow-ups cannot be mistaken for an opener to the target', () => {
  const run=browser();
  run(`state.view={trace:{contacts:[{id:'target',name:'Target',title:'CTO'},{id:'via',name:'Connector',title:'Advisor',centre:'connector',linked_intro:{draft_id:'intro',target_contact_id:'target'}}],drafts:[
    {id:'intro',contact:'target',recipient:'Connector',kind:'intro_note',text:'Dear connector, intro please.',touch:1},
    {contact:'target',recipient:'Connector',kind:'linkedin_note',text:'Connector-only follow-up.',touch:2}]}};`);
  const target=run('renderContactCard(person("target"))');
  assert.match(target,/No saved opener supplied/);
  assert.doesNotMatch(target,/Connector-only follow-up|Dear connector/);
  assert.match(run('renderContactCard(person("via"))'),/Dear connector, intro please/);
});

test('an authoritative empty news list never resurrects unrelated lifecycle or future facts', () => {
  const run = browser();
  run(`state.view={trace:{research_date:'2026-05-29',facts:[{id:'old',claim:'Global lifecycle announcement.',
    url:'https://endoflife.date/java',event_date:'2022-03-01'},{id:'future',claim:'Future event.',
    url:'https://example.test/news',event_date:'2026-06-01'}]},company:{recent_news:[]}};`);
  assert.equal(run('recentNews().length'), 0);
  run(`state.view.company.recent_news=[{fact_id:'new',claim:'A company announcement.',
    url:'https://example.test/news',event_date:'2026-05-28'}]`);
  assert.equal(run('recentNews().map(row=>row.id).join(",")'), 'new');
  assert.doesNotMatch(run('renderNews()'), /Global lifecycle announcement|Future event/);
});

test('report navigation scrolls and focuses the selected heading instead of hiding sections', () => {
  const calls = [];
  const heading = {focus:options=>calls.push(['focus',options]),tabIndex:null};
  const target = {scrollIntoView:options=>calls.push(['scroll',options]),querySelector:()=>heading};
  let expected = '#report-news';
  const run = browser({CSS:{escape:value=>value},document:{querySelector:selector=>{
    if (expected === '#report-tech' && selector === '#report-detail') return null;
    assert.equal(selector, expected); return target;
  }}});
  run('render=()=>{}; showReportSection("news")');
  assert.equal(run('state.report'), 'news');
  assert.equal(heading.tabIndex, -1);
  assert.equal(calls[0][0], 'scroll');
  assert.equal(calls[1][0], 'focus');
  expected = '#report-tech';
  calls.length = 0;
  run(`state.collapsedReportSections = new Set(['detail','tech']);
    updateReportSectionCollapse = () => {}; showReportSection('tech')`);
  assert.equal(run('state.collapsedReportSections.size'), 0);
  assert.deepEqual(calls.map(([action]) => action), ['scroll','focus']);
});

test('public source links inside contact cards are not swallowed by card selection', async () => {
  let click;
  const context = vm.createContext({URL,document:{addEventListener:(_name,handler)=>{click=handler;}}});
  const clickCode = source.slice(source.indexOf("document.addEventListener('click'"), source.indexOf("document.addEventListener('submit'"));
  vm.runInContext(clickCode, context);
  const lookedUp = [];
  await click({target:{closest:selector=>{lookedUp.push(selector);return selector === 'a[href]' ? {href:'https://example.test'} : null;}}});
  assert.deepEqual(lookedUp, ['a[data-research-fact]', 'a[href]']);
});

test('history loads through GET, keeps Core ordering and escapes saved metadata', async () => {
  const requests = [];
  const rows = [
    {run_id:'new"<',company:'UOB <script>',domain:'uobgroup.com',mode:'offline',view:'ae',
      updated_at:'2026-11-28T12:00:00Z',deal_band:'large',route:'brief_only',signal_count:0,contact_count:2,draft_count:4},
    {run_id:'old',company:'UOB (older run)',mode:'offline',updated_at:null},
  ];
  let finish;
  const run = browser({fetch:(path,options) => {
    requests.push({path,method:options.method});
    return new Promise(resolve => { finish = () => resolve({ok:true,json:async()=>rows}); });
  }});
  run("state.screen='history'; render=()=>{}");
  const pending = run('loadRunHistory()');
  assert.match(run('renderHistory()'), /aria-busy="true"/);
  assert.match(run('renderHistory()'), /Loading saved research/);
  finish();
  await pending;
  const html = run('renderHistory()');
  assert.deepEqual(requests, [{path:'/api/runs',method:'GET'}]);
  assert.ok(html.indexOf('UOB &lt;script&gt;') < html.indexOf('UOB (older run)'));
  assert.match(html, /data-action="open-run" data-id="new&quot;&lt;"/);
  assert.match(html, /0 signals · 2 contacts · 4 drafts/);
  assert.match(html, /Large deal band · Brief only/);
  assert.match(html, /datetime="2026-11-28T12:00:00Z"/);
  assert.match(html, /Timestamp unavailable/);
  assert.doesNotMatch(html, /<script>/);
});

test('history errors offer retry, and an empty result never invents accounts', async () => {
  let fail = true;
  const run = browser({fetch:async() => fail ?
    {ok:false,status:500,json:async()=>({detail:'Cannot read <saved> runs'})} :
    {ok:true,json:async()=>[]}});
  run("state.screen='history'; render=()=>{}");
  await run('loadRunHistory()');
  assert.match(run('renderHistory()'), /role="alert">Cannot read &lt;saved&gt; runs/);
  assert.match(run('renderHistory()'), /data-action="refresh-history">Try again/);
  assert.doesNotMatch(run('renderHistory()'), /No saved research yet/);
  fail = false;
  await run('loadRunHistory()');
  assert.match(run('renderHistory()'), /No saved research yet/);
  assert.doesNotMatch(run('renderHistory()'), /role="alert"|data-action="open-run"/);
});

test('older history responses cannot replace a newer refresh or redraw another screen', async () => {
  const requests = [];
  const run = browser({fetch:() => new Promise(resolve => requests.push(resolve))});
  run("state.screen='history'; globalThis.renders=0; render=()=>{renders++}");
  const old = run('loadRunHistory()');
  const recent = run('loadRunHistory()');
  requests[1]({ok:true,json:async()=>[{run_id:'newest'}]});
  await recent;
  run("state.screen='research'; renders=0");
  requests[0]({ok:false,status:500,json:async()=>({detail:'Old failure'})});
  await old;
  assert.equal(run('state.runs[0].run_id'), 'newest');
  assert.equal(run('state.historyError'), '');
  assert.equal(run('state.historyLoading'), false);
  assert.equal(run('renders'), 0);
});

test('history is a standalone route and navigation drops the previous run', async () => {
  const hashes = [];
  const requests = [];
  const run = browser({
    document:{querySelector:()=>({hidden:false,focus(){}})}, window:{scrollTo(){}},
    history:{pushState:(_state,_title,hash)=>hashes.push(hash)},
    location:{hash:'#screen=history&run=not-needed'},
    fetch:async(path) => {requests.push(path);return {ok:true,json:async()=>[]};},
  });
  run('render=()=>{}');
  await run('readRoute()');
  assert.equal(run('state.screen'), 'history');
  assert.equal(run('state.view'), null);
  assert.deepEqual(requests, ['/api/runs']);
  run("state.view={trace:{run_id:'previous'}}; loadRunHistory=async()=>{}; navigate('history')");
  assert.equal(hashes.at(-1), '#screen=history');
  assert.equal(run('renderHeaderSearch()'), '');
});

test('opening history loads the selected saved run without starting research', async () => {
  const requests = [];
  const hashes = [];
  const run = browser({
    document:{querySelector:()=>({hidden:false,focus(){}})}, window:{scrollTo(){}},
    history:{pushState:(_state,_title,hash)=>hashes.push(hash)},
    fetch:async(path,options) => {
      requests.push({path,method:options.method});
      return {ok:true,json:async()=>({trace:{run_id:'saved',contacts:[{id:'contact'}]}})};
    },
  });
  run("render=()=>{};state.view={trace:{run_id:'previous'}};state.approved=true;state.notesDraft='Previous notes'");
  await run("openSavedRun('saved')");
  assert.deepEqual(requests, [{path:'/api/runs/saved',method:'GET'}]);
  assert.equal(hashes.at(-1), '#screen=research&run=saved');
  assert.equal(run('state.contact'), 'contact');
  assert.equal(run('state.approved'), false);
  assert.equal(run('state.notesDraft'), null);
});

test('light-touch drafts remain available on brief-only routes without a focus signal', () => {
  const run = browser();
  run(`state.contact='contact';state.view={company:{},evidence:{cards:[],drafts_enabled_by_default:false},
    trace:{route:{name:'brief_only'},contacts:[{id:'contact',name:'Contact',include_in_plan:true}],drafts:[
      {id:'draft',contact:'contact',touch:1,channel:'email',text:'A light-touch introduction.',
        signal_strength:'none',signal_strength_label:'Light-touch opener',focus_signal:null,outreach_angle:'generic_opener'}
    ]},sequence:[]};`);
  assert.match(run('renderOutreach()'), /Light-touch opener/);
  assert.match(run('renderSequence()'), /Light-touch opener/);
  assert.match(run('renderSequence()'), /A light-touch introduction/);
  run("trace().drafts[0].signal_strength='strong';trace().drafts[0].signal_strength_label='Strong signal'");
  assert.match(run('renderSequence()'), /Strong signal/);
  run("delete trace().drafts[0].signal_strength;delete trace().drafts[0].signal_strength_label");
  assert.match(run('renderSequence()'), /Strong signal/);
  assert.equal(run('signalStrengthTag(null)'), '');
});

test('research shows private CRM context separately from drafts and public facts', () => {
  const run = browser();
  run(`state.view={company:{sections:{},proprietary_info:'Private <note> & context',crm:{notes_label:'Mock fixture'}},evidence:{icp_strength:'strong'}};`);
  const html = run('renderResearch()');
  assert.match(html, /Private CRM notes/);
  assert.match(html, /Private &lt;note&gt; &amp; context/);
  assert.doesNotMatch(html, /Not included in outreach or exports|Internal — from CRM/);
  assert.match(html, /<p class="crm-notes">/);
  assert.doesNotMatch(html, /<span class="tag amber">Mock fixture<\/span>/);
  assert.match(html, /Includes demo fixture data — verify before use\./);
  assert.doesNotMatch(html, /<note>/);
  assert.doesNotMatch(run('renderOutreach()'), /Private &lt;note&gt;/);
  for (const strength of ['strong','mid','weak']) {
    run(`state.view.evidence.icp_strength=${JSON.stringify(strength)}`);
    assert.match(run('renderResearchMetrics()'), new RegExp(`<strong>${strength[0].toUpperCase()+strength.slice(1)}</strong>`));
  }
  run('state.view.company.proprietary_info=null');
  assert.doesNotMatch(run('renderInternalInfo()'), /Private CRM notes|Private &lt;note&gt;/);
  run('state.view={company:{},evidence:{}}');
  assert.doesNotMatch(run('renderInternalInfo()'), /class="crm-notes"/);
});

test('customer similarity is sourced and uses a compact heuristic label', () => {
  const run = browser();
  run(`state.view={evidence:{lookalike:{name:'OCBC <bank>',url:'https://cognition.com/blog/singapore',
    why:'Shared industry & region',label:'Verified Devin customer',strength:'strong'}}};`);
  for (const html of [run('renderLookalikeTable()'),run('renderOutreach()')]) {
    assert.match(html, /<span class="tag amber">Similarity heuristic<\/span>/);
    assert.doesNotMatch(html, /Similarity heuristic only|not evidence of a relationship with this account/);
    assert.match(html, /href="https:\/\/cognition.com\/blog\/singapore"/);
    assert.match(html, /OCBC &lt;bank&gt;/);
    assert.match(html, /Shared industry &amp; region/);
    assert.match(html, /Strong similarity/);
  }
  for (const url of ['javascript:alert(1)','https://user:password@example.com','https://user@example.com','//example.com',null]) {
    run(`state.view.evidence.lookalike.url=${JSON.stringify(url)}`);
    assert.doesNotMatch(run('renderLookalike()'), /href=/);
  }
  run('state.view.evidence.lookalike=null');
  assert.match(run('renderLookalike()'), /No similar customer supplied/);
});

test('the app background tint leaves the artwork visible', () => {
  const css = readFileSync(join(__dirname,'../agent/static/styles.css'),'utf8');
  const background = css.match(/^body\s*\{[^}]*\bbackground:\s*([^;]+);/m)?.[1];
  assert.ok(background);
  const tint = background.match(/^linear-gradient\(#ffffff([\da-f]{2}),\s*#ffffff([\da-f]{2})\) fixed,/i);
  assert.ok(tint);
  assert.ok(tint.slice(1).every(alpha => parseInt(alpha, 16) / 255 <= 0.25));
  assert.match(background, /url\('\.\/cracker-background\.jpg'\) center \/ cover no-repeat fixed/);
});

test('card headers cannot inherit the app navigation’s fixed mobile positioning', () => {
  const css = readFileSync(join(__dirname,'../agent/static/styles.css'),'utf8');
  assert.doesNotMatch(css,/^\s*header\b/m);
  assert.match(css,/#header\s*\{[^}]*position:\s*fixed/s);
});

test('each buying signal keeps its title, strength, sources and visible details together', () => {
  const run = browser();
  run(`state.view={trace:{contacts:[{id:'person',name:'Priya Example'}],
    facts:[{id:'fact',claim:'The bank is hiring platform engineers.',url:'https://example.test/careers',event_date:'2026-05-01'}]},
    evidence:{cards:[{id:'hiring',signal:'eng_hiring',tier:'top',independent_sources:2,
      why_it_matters:'A named capacity gap.',suggested_pilot:'Test a platform workflow.',contacts:['person'],facts:['fact']},
      {id:'funding',signal:'funding',tier:'mid',why_it_matters:'A recent funding round.',suggested_pilot:'Review a funding workflow.'}]}};`);
  const html = run('renderEvidence(true)');
  const cards = html.match(/<article class="evidence-card">[\s\S]*?<\/article>/g);
  assert.equal(cards.length, 2);
  assert.match(cards[0], /<header[^>]*><h4>[^<]+<\/h4><span class="tag green">Top · 2 sources<\/span><\/header>/);
  for (const text of ['A named capacity gap.','Test a platform workflow.','Priya Example',
    'The bank is hiring platform engineers.','Suggested pilot','People','Supporting claims']) assert.ok(cards[0].includes(text), text);
  assert.match(cards[0], /href="https:\/\/example.test\/careers"/);
  assert.match(cards[0], /data-fact-id="fact" data-section="evidence:hiring"/);
  assert.doesNotMatch(cards[0], /<details|class="num"|funding workflow/);
  assert.match(cards[1], /Mid/);
  assert.doesNotMatch(cards[1], /Priya Example|platform workflow|data-fact-id="fact"/);
  const context = html.slice(html.lastIndexOf('</article>'));
  assert.match(context, /<details><summary>Inactive evidence[\s\S]*<details><summary>Regulatory context[\s\S]*<details><summary>Dropped evidence/);
  assert.doesNotMatch(context, /<details[^>]*\bopen\b/);
});

test('signal cards keep untrusted content escaped and missing details truthful', () => {
  const run = browser();
  run(`state.view={trace:{contacts:[{id:'p',name:'Person <img>'}],facts:[
    {id:'f',claim:'Claim <script>',url:'javascript:alert(1)'}]},evidence:{cards:[
    {id:'x',signal:'custom <img>',tier:'top',why_it_matters:'Reason <script>',suggested_pilot:'Pilot <img>',contacts:['p'],facts:['f']},
    {id:'empty',signal:'funding',tier:'mid',facts:['missing']}]}};`);
  const html = run('renderEvidence()');
  for (const text of ['This item describes another possible buying signal.','Reason &lt;script&gt;','Pilot &lt;img&gt;','Person &lt;img&gt;','Claim &lt;script&gt;',
    'No suggested pilot supplied.','No linked people supplied.','No supporting claims supplied.']) assert.ok(html.includes(text), text);
  assert.doesNotMatch(html, /<img>|<script>|href="javascript:|undefined|null/);
});

test('rated evidence keeps weak claims visible and does not restore filtered fallback signals', () => {
  const run = browser();
  run(`state.view = {
    trace:{evidence_relevance:{yes:'yes',weak:'weak'},facts:[
      {id:'yes',claim:'Acme is migrating its ledger.',url:'https://example.test/migration'},
      {id:'weak',claim:'Acme is hiring engineers.',url:'https://example.test/hiring'}]},
    company:{why_now:[{claim:'A retail branch opened.',url:'https://example.test/office',event_date:'2026-11-01'}]},
    evidence:{cards:[{id:'migration',signal:'named_migration',tier:'mid',
      devin_relevance:'yes',facts:['yes','weak']}],fallback_signals:[]}
  };`);
  const active = run('renderEvidence(true)');
  assert.match(active, /Devin relevance: Yes/);
  assert.match(active, /Acme is hiring engineers\.[\s\S]*Devin relevance: Weak/);
  run('state.view.evidence.cards=[]');
  for (const html of [run('renderEvidence(true)'), run('renderDraftWhyNow()')]) {
    assert.doesNotMatch(html, /A retail branch opened/);
  }
  assert.match(run('renderWhyNow()'), /A retail branch opened/);
});

test('inactive evidence is labeled and kept out of ranked evidence', () => {
  const run = browser();
  run(`state.view = {evidence: {cards: [], inactive_evidence: [
    {claim:'Old migration', url:'https://example.test/report', event_date:'2025-01-01', recency:'stale'},
    {claim:'Undated job post', url:'https://example.test/jobs', event_date:null, recency:'undated'}
  ]}};`);
  const html = run('renderEvidence()');
  assert.match(html, /No strong, sourced evidence found/);
  assert.match(html, /Inactive evidence \(context only\)/);
  assert.match(html, /2025-01-01 · Stale/);
  assert.match(html, /example\.test · Undated/);
  assert.doesNotMatch(html, /evidence-card/);
});

test('the research report shows regulatory context with recency without ranking it', () => {
  const run = browser();
  run(`state.report = 'evidence';
    state.view = {
      company: {sections: {}},
      trace: {
        input: {name: 'UOB'},
        facts: [{id:'f_regulation_fixture', source:'s1', claim:'MAS Notice FSM-N05 (supporting context only).', event_date:'2024-05-10'}],
        sources: [{id:'s1', url:'https://www.mas.gov.sg/regulation'}]
      },
      evidence: {cards: [], regulatory_context: [
        {claim:'MAS Notice FSM-N05 (supporting context only).', url:'https://www.mas.gov.sg/regulation', event_date:'2024-05-10', recency:'stale'}
      ]}
    };`);
  const html = run('renderResearch()');
  assert.match(html, /Regulatory context \(context only\)/);
  assert.match(html, /MAS Notice FSM-N05/);
  assert.match(html, /www\.mas\.gov\.sg · 2024-05-10 · Stale/);
  assert.doesNotMatch(html, /evidence-row/);
  assert.equal(run('evidence().length'), 0);
});

test('shared wording does not change the source, date, or note target of an inactive claim', () => {
  const run = browser();
  run(`state.view = {trace: {
    facts: [{id:'current-job', source:'s1', claim:'Hiring a platform engineer.', event_date:'2026-11-12'}],
    sources: [{id:'s1', url:'https://example.test/jobs'}]
  }};
  const archived = {claim:'Hiring a platform engineer.', url:'https://archive.example.test/jobs', event_date:'2024-11-12', recency:'stale'};`);
  let html = run("summaryClaimHTML(archived, 'inactive-evidence')");
  assert.match(html, /archive\.example\.test · 2024-11-12 · Stale/);
  assert.doesNotMatch(html, /data-fact-id/);

  run(`state.view.trace.sources.push({id:'s2', url:archived.url});
    state.view.trace.facts.push(
      {id:'same-url', source:'s2', claim:archived.claim, event_date:'2026-11-12'},
      {id:'same-date', source:'s1', claim:archived.claim, event_date:archived.event_date},
      {id:'stale-job', source:'s2', claim:archived.claim, event_date:archived.event_date}
    );`);
  html = run("summaryClaimHTML(archived, 'inactive-evidence')");
  assert.match(html, /archive\.example\.test · 2024-11-12 · Stale/);
  assert.match(html, /data-fact-id="stale-job"/);
});

test('context sources stay on a separate line with or without a matching fact', () => {
  for (const matched of [false, true]) {
    const run = browser();
    run(`const context = {claim:'An undated account update.', url:'https://example.test/update', event_date:null, recency:'undated'};
      state.view = {trace: {
        facts: ${matched ? "[{id:'undated-update', source:'s1', claim:context.claim, event_date:null}]" : '[]'},
        sources: [{id:'s1', url:context.url}]
      }};`);
    const html = run("summaryClaimHTML(context, 'inactive-evidence')");
    assert.match(html, /<\/p><div><a [^>]*class="source"[^>]*>example\.test · Undated<\/a><\/div>/);
    assert.doesNotMatch(html, /<\/p><a /);
    assert.equal(html.includes('data-fact-id="undated-update"'), matched);
    assert.match(html, /data-section="inactive-evidence"/);
  }
});

function partnerContacts(partners) {
  const run = browser();
  run(`state.view = ${JSON.stringify({
    trace: {input: {name: 'UOB'}, contacts: []},
    contacts: {partner_evidence: partners},
  })};`);
  return run('renderContacts()');
}

test('UOB Contacts links to sourced existing partners instead of denying their relationships', () => {
  for (const partner_evidence of [[], [{partner:'Example Consulting',status:'none'}],
    [{partner:'Another partner',status:'possible-unconfirmed'}]]) {
    const run = browser();
    run(`state.view = ${JSON.stringify({
      trace:{run_id:'r_uob',input:{name:'UOB'},contacts:[]},
      company:{partners:[
        {name:'FPT',claim:'UOB signed a technology partnership with FPT.',url:'https://uob.com.sg/fpt',on_devin_partner_list:false},
        {name:'OurCrowd',claim:'UOB partnered with OurCrowd.',url:'https://uob.com.sg/ourcrowd',on_devin_partner_list:false},
      ]},contacts:{partner_evidence},
    })};`);
    const html = run('renderContacts()');
    assert.match(html, /href="#run=r_uob&amp;screen=research&amp;fact=report-partners"/);
    assert.match(html, /Existing partners table ↗/);
    assert.doesNotMatch(html, /No public sources|Partner evidence is not available/);
    if (partner_evidence[0]?.status === 'possible-unconfirmed') assert.match(html,/Another partner/);
    const report = run('renderExistingPartners()');
    assert.match(report,/id="report-partners" tabindex="-1"/);
    assert.match(report,/FPT/);
    assert.match(report,/OurCrowd/);
  }
});

test('unusable existing partners do not replace an honest Contacts empty state with an empty table link', () => {
  const run = browser();
  run(`state.view = {trace:{input:{name:'UOB'},contacts:[]},
    company:{partners:[{name:'Unsafe partner',claim:'Unverified.',url:'javascript:alert(1)'}]},
    contacts:{partner_evidence:[{partner:'Other partner',status:'none'}]}};`);
  const html = run('renderContacts()');
  assert.match(html,/No public sources in this research confirm a partner working with UOB\./);
  assert.doesNotMatch(html,/fact=report-partners|Existing partners table|Unsafe partner/);
});

test('Contacts shows a compact empty state rather than inventing partner relationships', () => {
  const html = partnerContacts([
    {id:'example', partner:'Example Consulting', status:'none', source_url:null, event_date:null, summary:null},
  ]);
  assert.match(html, /Partner evidence/);
  assert.match(html, /No public sources in this research confirm a partner working with UOB\./);
  assert.doesNotMatch(html, /Example Consulting|Confirmed with source|View source/);
  assert.ok(html.indexOf('Partner evidence') > html.indexOf('id="all-contacts"'));
});

test('legacy or incomplete research does not pretend that partner research found nothing', () => {
  for (const partners of [undefined, []]) {
    const html = partnerContacts(partners);
    assert.match(html, /Partner evidence is not available for this saved research\./);
    assert.doesNotMatch(html, /No public sources|Confirmed with source|View source/);
  }
});

test('confirmed partner evidence keeps its source, event day and escaped source sentence', () => {
  const html = partnerContacts([
    {id:'example', partner:'Example & Consulting', status:'confirmed-with-source',
      source_url:'https://example.com/work?a=1&b=2', event_date:'2026-06-14',
      summary:'The partner delivered <platform> work for this account.'},
  ]);
  assert.match(html, /Example &amp; Consulting/);
  assert.match(html, /Confirmed with source/);
  assert.match(html, /href="https:\/\/example\.com\/work\?a=1&amp;b=2" target="_blank" rel="noopener noreferrer"/);
  assert.match(html, /<time datetime="2026-06-14">14 June 2026<\/time>/);
  assert.match(html, /The partner delivered &lt;platform&gt; work for this account\./);
  assert.doesNotMatch(html, /<platform>|Possible, not confirmed/);
});

test('possible partner leads stay explicitly unconfirmed without invented evidence fields', () => {
  const html = partnerContacts([
    {id:'example', partner:'Example Technology', status:'possible-unconfirmed', source_url:null, event_date:null, summary:null},
    {id:'other', partner:'No evidence partner', status:'none', source_url:null, event_date:null, summary:null},
  ]);
  assert.match(html, /Example Technology/);
  assert.match(html, /Possible, not confirmed/);
  assert.match(html, /A possible link was found, but the work is not confirmed by a dated public source\./);
  assert.doesNotMatch(html, /Confirmed with source|View source|<time|No evidence partner/);
});

test('missing metadata and unsafe source URLs never become fabricated links or dates', () => {
  for (const source_url of [null, 'javascript:alert(1)', 'data:text/html,hello', '//example.com',
    'https://example-user:example-password@example.com/release',
    'https://example-user@example.com/release', 'https://:example-password@example.com/release']) {
    const html = partnerContacts([
      {id:'example', partner:'<img onerror=alert(1)>', status:'confirmed-with-source',
        source_url, event_date:null, summary:null},
    ]);
    assert.match(html, /&lt;img onerror=alert\(1\)&gt;/);
    assert.match(html, /Source unavailable\./);
    assert.doesNotMatch(html, /<a |<time|Invalid Date|<img |null|undefined/);
  }
});

test('provider setup shows presence and source but never credential values', () => {
  const run = browser();
  run(`state.settings = {key_status:{GEMINI_API_KEY:{present:true,source:'env'},EXA_API_KEY:{present:true,source:'local'}}};`);
  const html = run('renderSettings()');
  assert.match(html, /Gemini API key/);
  assert.doesNotMatch(html, /OpenAI API key/);
  assert.match(html, /Set in environment/);
  assert.match(html, /Saved on this computer/);
  assert.match(html, /name="GEMINI_API_KEY" type="password"[^>]+disabled/);
  assert.match(html, /No replacement is saved here/);
  assert.doesNotMatch(html, /type="password"[^>]*\bvalue=/);
  assert.match(html, /Optional provider settings/);
  assert.match(html, /data-action="start-live-research">Start live research/);
  run('state.settings.key_status.EXA_API_KEY.present = false');
  assert.doesNotMatch(run('renderProviderSettings()'), /start-live-research/);
});

test('unreadable provider settings leave the offline start screen available without fake missing statuses', () => {
  const run = browser();
  run(`state.settings = {provider_error:'Saved provider settings could not be read.',offline:true};`);
  assert.match(run('renderStart()'), /open-uob-demo/);
  const html = run('renderProviderSettings()');
  assert.match(html, /role="alert"/);
  assert.match(html, /Saved provider settings could not be read/);
  assert.match(html, /UOB demo is available/);
  assert.doesNotMatch(html, /type="password"|Not added/);
  run('state.settings.offline = false');
  const liveHTML = run('renderProviderSettings()');
  assert.match(liveHTML, /UOB demo is available/);
});

test('first-run setup is optional and disappears once both required keys are present', () => {
  const run = browser();
  assert.match(run('renderStart()'), /Ready to research live accounts/);
  assert.match(run('renderStart()'), /offline demo doesn’t need keys/);
  assert.match(run('renderStart()'), /id="search-form"/);
  run(`state.settings.key_status = {GEMINI_API_KEY:{present:true,source:'local'},EXA_API_KEY:{present:true,source:'env'}};`);
  assert.doesNotMatch(run('renderStart()'), /Ready to research live accounts/);
});

test('provider prefill includes only non-secret local settings and unchanged defaults are not posted', () => {
  const run = browser();
  let html = run('renderProviderSettings()');
  assert.match(html, /name="OPENAI_BASE_URL"[^>]*value="https:\/\/generativelanguage.googleapis.com\/v1beta\/openai\/"/);
  assert.match(html, /name="OPENAI_MODEL"[^>]*value="gemini-3.1-flash-lite"/);
  assert.equal(run(`JSON.stringify(providerKeys(new Map([
    ['GEMINI_API_KEY','dummy-key'],['EXA_API_KEY',''],
    ['OPENAI_BASE_URL',providerValue('OPENAI_BASE_URL')],['OPENAI_MODEL',providerValue('OPENAI_MODEL')]
  ])))`), '{"GEMINI_API_KEY":"dummy-key"}');
  run(`state.settings = {local_key_settings:{OPENAI_BASE_URL:'https://local.example/v1',OPENAI_MODEL:'saved-model'},
    key_status:{OPENAI_BASE_URL:{present:true,source:'env',local:true}}};`);
  html = run('renderProviderSettings()');
  assert.match(html, /name="OPENAI_BASE_URL"[^>]*value="https:\/\/local.example\/v1"/);
  assert.match(html, /name="OPENAI_MODEL"[^>]*value="saved-model"/);
  assert.doesNotMatch(html, /name="(?:GEMINI_API_KEY|EXA_API_KEY|SEC_USER_AGENT)"[^>]*\bvalue=/);
  assert.equal(run(`JSON.stringify(providerKeys(new Map([['OPENAI_MODEL','edited-model'],['OPENAI_BASE_URL','']])))`),
    '{"OPENAI_MODEL":"edited-model"}');
});

test('all dynamic choice labels are capitalized without changing stored values', () => {
  const run = browser();
  run(`state.settings = {drafts:{tone:'conversational',length:'short'}};`);
  const html = run('renderSettings()');
  for (const option of html.matchAll(/<option[^>]*>([^<]+)<\/option>/g)) {
    assert.equal(option[1][0], option[1][0].toUpperCase());
  }
  assert.match(html, /<option value="short" selected>Short<\/option>/);
  assert.match(html, /name="tone" required value="Conversational"/);
  assert.equal(run("storedTone('Conversational')"), 'conversational');
  assert.equal(run("storedTone('A warmer tone')"), 'A warmer tone');
  assert.equal(run("label('named_migration')"), 'Named migration');
  assert.equal(run("label('outdated')"), 'Outdated');
  assert.equal(run("label('English')"), 'English');
});

test('focus signal dropdown and feedback radios capitalize their displayed choices only', () => {
  const run = browser({document:{querySelector:()=>({hidden:false})}});
  run(`state.contact='james';state.view={rules:{},sequence:[],
    evidence:{cards:[{id:'signal-id',signal:'named_migration'}]},
    trace:{contacts:[{id:'james',name:'James'}],drafts:[]}};`);
  assert.match(run('renderSequence()'), /<option value="signal-id">Named migration<\/option>/);
  run(`state.feedbackCategory='research';`);
  assert.match(run('renderFeedbackForm()'), /name="kind" value="outdated" checked><span>Outdated<\/span>/);
  assert.match(run('renderFeedbackForm()'), /name="kind" value="suggestion" ><span>Suggestion<\/span>/);
});

test('a report highlight opens the shared feedback form with its research context', async () => {
  const handlers = {};
  const hashes = [];
  const run = browser({
    document:{addEventListener:(type,handler)=>{handlers[type]=handler;},querySelector:()=>({focus(){}})},
    history:{pushState:(_,__,hash)=>hashes.push(hash)},
    window:{getSelection:()=>({removeAllRanges(){}}),scrollTo(){}}
  });
  const start = source.indexOf("document.addEventListener('click'");
  run(source.slice(start,source.indexOf("\ndocument.addEventListener(",start + 1)));
  run(`state.view={trace:{run_id:'uob'}};
    state.selection={quote:'UOB <claim>',section:'why now',fact_id:'uob-claim'};
    work=async (_,callback)=>callback();render=()=>{};`);
  const navigate = async (feedbackContext) => {
    const control = {dataset:{action:'navigate',screen:'feedback',feedbackContext}};
    await handlers.click({target:{closest:selector=>selector === '[data-action]' ? control : null}});
    return run('renderFeedbackForm()');
  };
  const contextual = await navigate('selection');
  const general = await navigate();
  assert.deepEqual(hashes,['#screen=feedback&run=uob','#screen=feedback&run=uob']);
  for (const html of [contextual,general]) {
    assert.equal((html.match(/<form id="feedback-form">/g) || []).length,1);
    assert.match(html,/type="submit">Send feedback<\/button>/);
  }
  assert.match(contextual,/<option value="research" selected>/);
  assert.match(contextual,/UOB &lt;claim&gt;/);
  assert.doesNotMatch(contextual,/<textarea[^>]*required/);
  assert.match(general,/<option value="drafts" selected>/);
  assert.doesNotMatch(general,/UOB &lt;claim&gt;/);
});

test('changing feedback type updates required fields without replacing the message', () => {
  const groups = ['drafts','research','bug'].map(feedbackFields=>({dataset:{feedbackFields}}));
  const form = {elements:{source_url:{},text:{value:'Keep my feedback'}},querySelectorAll:()=>groups};
  const run = browser({form});
  run("selectFeedbackCategory(form, 'research')");
  assert.deepEqual(groups.map(group=>group.hidden),[true,false,true]);
  assert.equal(form.elements.source_url.disabled,false);
  assert.equal(form.elements.text.required,true);
  run("selectFeedbackCategory(form, 'drafts')");
  assert.deepEqual(groups.map(group=>group.hidden),[false,true,true]);
  assert.equal(form.elements.source_url.disabled,true);
  assert.equal(form.elements.text.required,false);
  assert.equal(form.elements.text.value,'Keep my feedback');
});

test('the shared feedback submission routes each type to its existing backend action', async () => {
  const calls = [];
  const run = browser({record:(operation,data)=>calls.push([operation,JSON.parse(JSON.stringify(data))])});
  run(`state.contact='uob-contact';
    action=async (operation,data)=>{record(operation,data);return [{}];};
    const send=values=>submitFeedback({get:key=>values[key],getAll:key=>values[key] || []});`);
  assert.match(await run("send({category:'drafts',tags:['Too long'],text:''})"),/Candidate rules saved/);
  run("state.feedbackExcerpt={quote:'UOB claim',section:'why now',fact_id:'uob-claim'}");
  assert.equal(await run("send({category:'research',kind:'wrong',text:'',source_url:'https://uob.com.sg'})"),'Research review queued.');
  assert.equal(run('state.feedbackExcerpt'),null);
  await run("send({category:'research',kind:'missing',text:'Add the announcement'})");
  assert.match(await run("send({category:'bug',text:'Layout issue',tags:['Wrong person']})"),/queued locally/);
  await assert.rejects(run("send({category:'bug',text:'  '})"),/Enter your feedback/);
  assert.deepEqual(calls,[
    ['feedback',{contact_id:'uob-contact',tags:['Too long'],text:''}],
    ['research-feedback',{quote:'UOB claim',section:'why now',fact_id:'uob-claim',kind:'wrong',text:'',source_url:'https://uob.com.sg'}],
    ['research-feedback',{section:'General research',kind:'missing',text:'Add the announcement'}],
    ['bug-feedback',{text:'Layout issue'}]
  ]);
});

test('warm follow-up takes precedence over a collapsed cold backup', () => {
  const run = browser();
  run(`state.view = {next_steps:{linh:'follow-up'},sequence: [
    {id:'intro', contact:'linh', status:'sent', collapsed:false},
    {id:'cold', contact:'linh', status:'draft', collapsed:true},
    {id:'follow-up', contact:'linh', status:'scheduled', collapsed:false}
  ]};`);
  assert.equal(run("nextStep('linh').id"), 'follow-up');
  run("state.view.next_steps.linh = 'cold'");
  assert.equal(run("nextStep('linh').id"), 'cold');
  run("state.view.sequence = [{id:'cold',contact:'james',status:'draft',collapsed:true}]");
  assert.equal(run("nextStep('james').id"), 'cold');
});

test('explicit approval does not depend on inclusion in the global plan', () => {
  const run = browser();
  run(`state.view = {trace: {contacts:[{id:'james',include_in_plan:false}]}};
    state.approval = {contact_ids:['james'],touch:1};
    state.checks = Array.from({length:6},(_,id)=>({id,result:'pass'}));
    state.approved = true;`);
  assert.equal(run('canSend()'), true);
  run('state.approval.contact_ids = []');
  assert.equal(run('canSend()'), false);
});

test('approval shows only Open in Gmail for email and removes manual review actions', () => {
  const run = browser();
  const compose = run('renderApprove()');
  assert.doesNotMatch(compose, /send-mode|Dry run|Gmail draft|Send live|Recheck|Export Markdown|>CSV<|>Copy<|acknowledge-warning/);
  assert.match(compose, /data-action="send" disabled>Open in Gmail/);
  assert.match(compose, /Click Send in Gmail.*can't confirm delivery/);
  assert.doesNotMatch(compose, /Open in Gmail ↗/);
});

test('Review step opens a single email dialog and saves edits before rechecking and preparing', async () => {
  const handlers = {};
  const calls = [];
  const tab = {location:{replace:url=>calls.push({name:'navigate-gmail',url})},close:()=>assert.fail('Closed the Gmail tab')};
  const elements = {
    '#human-approval': {checked:false},
    '#dialog-notice': {},
    '#review-draft': {},
  };
  const run = browser({window:{open:(url,target)=>{calls.push({name:'open-tab',url,target}); return tab;}},document:{
    addEventListener:(type,handler)=>{handlers[type]=handler;},
    querySelector:selector=>elements[selector],
  },calls});
  const start = source.indexOf("document.addEventListener('click'");
  run(source.slice(start, source.indexOf("\ndocument.addEventListener(", start + 1)));
  const input = source.indexOf("document.addEventListener('input'");
  run(source.slice(input, source.indexOf('// Keep the chosen excerpt', input)));
  run(`render=()=>{};updateApprovalChecks=()=>{};updateSendGate=()=>{};
    openDialog=(title,html)=>calls.push({title,html});
    const draft={id:'email',contact:'mei',touch:1,channel:'email',kind:'first_email',subject:'Original',text:'Draft copy'};
    state.screen='sequence';state.contact='mei';state.touch=1;
    state.view={trace:{contacts:[{id:'mei',name:'Mei Tan'},{id:'wei',name:'Wei Lim'}],
      drafts:[draft,{id:'later',contact:'mei',touch:2,channel:'linkedin'},
        {id:'other',contact:'wei',touch:1,channel:'email'}]}};
    action=async (name,data)=>{calls.push({name,data});
      if (name==='edit-draft') return {...draft,text:data.text,subject:data.subject};
      if (name==='send') return {exports:{md:'outbox.md'},compose:[{id:'email',to:'mei@uob.example',
        url:'https://mail.google.com/mail/?view=cm&fs=1&to=mei%40uob.example&su=Edited'}],
        outcomes:[{id:'prepared',contact:'mei',touch:1,compose_url:'https://mail.google.com/mail/?view=cm&fs=1&to=mei%40uob.example&su=Edited'}]};
      return [{id:'sequence',result:'pass'}];};`);
  const click = (action, control = {}) => handlers.click({target:{closest:s=>
    s === '[data-action]' ? {dataset:{action},...control} : null}});
  await click('approve-contact');
  assert.equal(run('state.screen'), 'sequence');
  assert.equal(calls[0].title, 'Review Step 1 · Mei Tan');
  const html = calls[0].html;
  assert.match(html, /data-recipient="mei"[\s\S]*name="subject"[\s\S]*<textarea name="text"[\s\S]*I've reviewed the draft[\s\S]*Pre-send checks[\s\S]*Send via email/);
  assert.doesNotMatch(html, /Wei Lim|id="later"/);
  assert.equal(run('canSend()'), false);
  elements['#human-approval'].checked = true;
  await click('human-approval', elements['#human-approval']);
  assert.equal(run('canSend()'), false);
  run("state.recipients.mei='not-an-email'");
  assert.equal(run('canSend()'), false);
  run("state.recipients.mei='mei@uob.example'");
  assert.equal(run('canSend()'), true);
  handlers.input({target:{matches:s=>s.startsWith('#review-draft'),dataset:{},name:'subject',value:'Edited'}});
  handlers.input({target:{matches:s=>s.startsWith('#review-draft'),dataset:{},name:'text',value:'Edited message'}});
  assert.equal(elements['#human-approval'].checked, false);
  assert.equal(run('canSend()'), false);
  elements['#human-approval'].checked = true;
  await click('human-approval', elements['#human-approval']);
  assert.equal(run('canSend()'), true);
  await click('send');
  assert.match(elements['#review-draft'].innerHTML, /target="_blank"[^>]*>Open in Gmail ↗/);
  assert.match(elements['#review-draft'].innerHTML, /can't confirm delivery/);
  assert.match(elements['#review-draft'].innerHTML, /type="checkbox" required>Confirm sent[\s\S]*>Send later</);
  assert.equal(run('state.review.composeOutcome'), 'prepared');
  assert.equal(tab.opener, null);
  assert.deepEqual(calls.at(-3), {name:'open-tab',url:'about:blank',target:'_blank'});
  assert.equal(calls.at(-1).url, 'https://mail.google.com/mail/?view=cm&fs=1&to=mei%40uob.example&su=Edited');
  assert.equal(run('canSend()'), false);
  assert.deepEqual(calls.slice(1).map(call=>call.name), ['checks','checks','edit-draft','checks','open-tab','send','navigate-gmail']);
  for (const {data} of calls.filter(call=>['checks','send'].includes(call.name))) {
    assert.deepEqual(Array.from(data.contact_ids), ['mei']);
    assert.equal(data.touch, 1);
    assert.equal(data.prefer_email, true);
  }
  assert.deepEqual({...calls[3].data}, {contact_id:'mei',channel:'email',touch:1,text:'Edited message',subject:'Edited'});

  const submit = source.indexOf("document.addEventListener('submit'");
  run(source.slice(submit, source.indexOf("\ndocument.addEventListener(", submit + 1)));
  run(`globalThis.FormData = class {};
    state.review.run='demo';
    closeDialog=()=>{state.review=null;};notice=()=>{};
    updateOutreachHistory=async (id,outcome,data)=>calls.push({name:'confirm',id,outcome,...data});`);
  const form = {id:'confirm-review-sent',querySelector:()=>null,reportValidity:()=>false};
  await handlers.submit({target:form,preventDefault(){}});
  assert.equal(calls.at(-1).name, 'navigate-gmail');
  form.reportValidity = () => true;
  await handlers.submit({target:form,preventDefault(){}});
  assert.deepEqual({...calls.at(-1)}, {name:'confirm',id:'demo',outcome:'prepared',operation:'confirm'});
  assert.equal(run('state.review'), null);
});

test('closing a prepared Contacts review leaves its saved Gmail link on the sequence step', async () => {
  const handlers = {};
  const dialog = {
    open:false,
    showModal(){this.open = true;},
    close(){this.open = false; handlers.close();},
    classList:{contains:()=>false},
    addEventListener:(type,handler)=>{handlers[type]=handler;},
  };
  const elements = {'#dialog':dialog,'#review-draft':{},'#dialog-notice':{}};
  const run = browser({document:{
    addEventListener:(type,handler)=>{handlers[type]=handler;},
    querySelector:selector=>elements[selector],
  }});
  run(source.match(/^\$\('#dialog'\)\.addEventListener\('close',[\s\S]*?^\}\);/m)[0]);
  run(`render=()=>{}; navigate=(screen,contact)=>{state.screen=screen;state.contact=contact;};
    const draft={id:'email',contact:'mei',touch:2,channel:'email',kind:'first_email'};
    const step={...draft,day:4,status:'draft'};
    const url='https://mail.google.com/mail/?view=cm&fs=1&to=mei%40uob.example';
    state.screen='contacts';
    state.view={trace:{run_id:'uob',contacts:[{id:'mei',name:'Mei Tan'}],
      drafts:[{id:'earlier',contact:'mei',touch:1,channel:'email',kind:'first_email'},draft],outcomes:[]},
      sequence:[{id:'earlier',contact:'mei',touch:1,channel:'email',day:1,status:'sent'},step]};
    action=async ()=>[];`);
  await run("openSendFlow('mei',2)");
  run('closeDialog()');
  assert.equal(run('state.screen'), 'contacts');
  await run("openSendFlow('mei',2)");
  run(`step.status='sent';
    trace().outcomes.push({contact:'mei',touch:2,channel:'email',status:'sent',send_mode:'gmail_compose',compose_url:url},
      {contact:'other',touch:2,channel:'email',status:'sent',send_mode:'gmail_compose',compose_url:url+'&su=Other'});
    showReviewResult(state.review,{compose:[{id:'email',to:'mei@uob.example',url}]});
    closeDialog();`);
  assert.equal(run('state.screen'), 'sequence');
  assert.equal(run('state.contact'), 'mei');
  assert.equal(run('state.review'), null);
  const html = run('renderSequence()');
  assert.match(html, /href="https:\/\/mail\.google\.com\/mail\/\?view=cm&amp;fs=1&amp;to=mei%40uob\.example"[^>]*>Open in Gmail ↗/);
  assert.match(html, /can't confirm delivery/);
  assert.doesNotMatch(html, /su=Other/);
  assert.doesNotMatch(run("state.touch=1; renderSequence()"), /Open in Gmail ↗/);
  for (const status of ['replied', 'bounced', 'opened']) {
    const closed = run(`state.touch=2; step.status=${JSON.stringify(status)}; renderSequence()`);
    assert.doesNotMatch(closed, /Open in Gmail ↗|Click Send in Gmail/, status);
  }
});

test('switching saved runs dismisses stale draft review without preparing any email', async () => {
  const handlers = {};
  const requests = [];
  const dialog = {
    open:false,
    showModal(){this.open = true;},
    close(){this.open = false;},
  };
  const location = {hash:'#screen=sequence&run=previous&contact=mei'};
  const contact = {id:'mei',name:'Mei Tan',include_in_plan:true};
  const saved = id => ({trace:{run_id:id,contacts:[contact],drafts:[
    {id:'email',contact:'mei',touch:1,channel:'email',kind:'first_email',subject:id,text:'Draft copy'},
  ]}});
  const run = browser({location,saved,document:{
    addEventListener:(type,handler)=>{handlers[type]=handler;},
    querySelector:selector=>selector === '#dialog' ? dialog :
      selector === '#review-draft' && dialog.innerHTML?.includes('id="review-draft"') ? {} : null,
  },fetch:async(path,options)=>{
    requests.push({path,method:options.method});
    return {ok:true,json:async()=>options.method === 'GET' ? saved(path.split('/').at(-1)) : []};
  }});
  const start = source.indexOf("document.addEventListener('click'");
  run(source.slice(start, source.indexOf("\ndocument.addEventListener(", start + 1)));
  run("render=()=>{}; notice=()=>{}; state.view=saved('previous'); state.contact='mei';");
  await run("openReviewDialog('mei',1)");
  assert.equal(dialog.open, true);
  await run("loadRun('previous')");
  assert.equal(dialog.open, true);

  location.hash = '#screen=sequence&run=next&contact=mei';
  await run('readRoute()');
  assert.equal(run('runID()'), 'next');
  assert.equal(run('state.contact'), 'mei');
  if (dialog.open) {
    run("state.recipients.mei='mei@uob.example'");
    for (const action of ['human-approval', 'send']) {
      await handlers.click({target:{closest:s=>s === '[data-action]' ? {dataset:{action},checked:true} : null}});
    }
  }
  assert.equal(requests.some(({path})=>path.endsWith('/send')), false);
  assert.equal(dialog.open, false);

  run("openDialog('Other dialog', '')");
  location.hash = '#screen=sequence&run=previous&contact=mei';
  await run('readRoute()');
  assert.equal(dialog.open, true);
});

test('Contacts can open a warm intro review with the matching connector email', async () => {
  const calls = [];
  const run = browser({calls,window:{}});
  run(`state.screen='contacts';
    state.view={trace:{route:{name:'partner_or_warm_intro'},
      contacts:[{id:'mei',name:'Mei Tan'},{id:'wei',name:'Wei Lim',email:'wei@uob.example'}],
      paths:{connectors:[{id:'wei',name:'Wei Lim',target_id:'mei',intro_gate:true}]},
      drafts:[{id:'direct',contact:'mei',touch:1,channel:'email',kind:'first_email'},
        {id:'warm',contact:'mei',touch:2,channel:'email',kind:'intro_note',route:'warm_intro',recipient:'Wei Lim'}]}};
    openDialog=(title,html)=>calls.push({title,html});updateApprovalChecks=()=>{};
    action=async (name,data)=>{calls.push({name,data});return [];};`);
  await assert.rejects(run('window.openReviewDialog("mei",1,{via:"wei"})'), /No open introduction/);
  await run('window.openReviewDialog("mei",2,{via:"wei"})');
  assert.equal(run('state.screen'), 'contacts');
  assert.match(calls[0].html, /Wei Lim<input[^>]*data-recipient="wei"[^>]*value="wei@uob.example"/);
  assert.doesNotMatch(calls[0].html, /data-recipient="mei"/);
  assert.deepEqual({...calls[1].data.recipient_emails}, {wei:'wei@uob.example'});
  assert.equal(calls[1].data.touch, 2);
  run(`state.view.trace.drafts[1].channel='whatsapp';`);
  await run('window.openReviewDialog("mei",2,{via:"wei"})');
  assert.match(calls[2].html, /Prepare WhatsApp copy/);
  assert.doesNotMatch(calls[2].html, /data-recipient|Open in Gmail/);
  assert.equal(calls[3].data.prefer_email, false);
});

test('WhatsApp-only approval still prepares copy without Gmail or a recipient address', async () => {
  const handlers = {};
  const calls = [];
  const run = browser({document:{addEventListener:(type,handler)=>{handlers[type]=handler;}},calls});
  const start = source.indexOf("document.addEventListener('click'");
  run(source.slice(start, source.indexOf("\ndocument.addEventListener(", start + 1)));
  run(`render=()=>{};notice=()=>{};updateSendGate=()=>{};
    state.view={trace:{contacts:[{id:'mei',name:'Mei Tan'}],
      drafts:[{id:'intro',contact:'mei',touch:1,channel:'whatsapp',kind:'intro_note',text:'WhatsApp copy'}]}};
    state.approval={contact_ids:['mei'],touch:1};state.approved=true;
    state.checks=[{id:'role_status',result:'warn'}];
    action=async (name,data)=>{calls.push({name,data});return {
      exports:{md:'outbox.md'},outcomes:[{contact:'mei',touch:1,channel:'whatsapp'}]};};
    copyText=async text=>calls.push(text);`);
  const html = run('renderApprove()');
  assert.match(html, /data-action="send">Prepare WhatsApp copy/);
  assert.doesNotMatch(html, /Open in Gmail|data-recipient/);
  await handlers.click({target:{closest:s=>s === '[data-action]' ? {dataset:{action:'send'}} : null}});
  assert.equal(calls[0].data.send_mode, 'dry_run');
  assert.equal(calls[0].data.recipient_emails, undefined);
  assert.equal(calls[1], 'WhatsApp copy');
});

test('a Gmail compose approval lets the rep enter the actual warm intro recipient', () => {
  const run = browser();
  run(`state.view={trace:{contacts:[{id:'mei',name:'Mei Tan'},{id:'wei',name:'Wei Lim',centre:'connector'}],
    drafts:[{id:'intro',contact:'mei',touch:1,day:0,channel:'email',kind:'intro_note',recipient:'Wei Lim'}]}};
    state.approval={contact_ids:['mei'],touch:1};`);
  const html = run('renderApprove()');
  assert.match(html.split('<details>')[0], /Wei Lim · recipient email<input.*data-recipient="wei"/);
  assert.doesNotMatch(html, /data-recipient="mei"/);
});

test('Gmail compose offers a recipient field for a warm connector saved only in Settings', () => {
  const run = browser();
  run(`state.view={trace:{contacts:[{id:'mei',name:'Mei Tan'}],
    paths:{connectors:[{id:'connector_kai',name:'Kai Goh',target_id:'mei',intro_gate:true},
      {id:'connector_other',name:'Kai Goh',target_id:'other',intro_gate:true}]},
    drafts:[{id:'intro',contact:'mei',touch:1,day:0,channel:'email',kind:'intro_note',route:'warm_intro',recipient:'Kai Goh'}]}};
    state.approval={contact_ids:['mei'],touch:1};`);
  const html = run('renderApprove()');
  assert.match(html, /Kai Goh · recipient email<input.*data-recipient="connector_kai"/);
  assert.doesNotMatch(html, /data-recipient="connector_other"/);
});

test('automatic checks omit a Settings connector recipient once its intro field disappears', async () => {
  const calls = [];
  const run = browser({calls});
  run(`updateApprovalChecks=()=>{};action=async (name,data)=>{calls.push(data);return [];};
    const intro={id:'intro',contact:'mei',touch:1,day:0,channel:'email',kind:'intro_note',route:'warm_intro',recipient:'Kai Goh'};
    const followUp={id:'follow',contact:'mei',touch:2,day:3,channel:'email',kind:'follow_up',route:'direct',recipient:'Mei Tan'};
    state.view={next_steps:{mei:'intro'},sequence:[intro,followUp],trace:{
      contacts:[{id:'mei',name:'Mei Tan'}],drafts:[intro,followUp],
      paths:{connectors:[{id:'connector_kai',name:'Kai Goh',target_id:'mei',intro_gate:true}]}
    }};
    state.approval={contact_ids:['mei']};
    state.recipients={mei:'mei@example.test',connector_kai:'kai@example.test'};`);
  await run('runChecks()');
  assert.equal(calls[0].recipient_emails.connector_kai, 'kai@example.test');
  run("state.view.next_steps.mei='follow'");
  assert.doesNotMatch(run('renderApprove()'), /data-recipient="connector_kai"/);
  await run('runChecks()');
  assert.equal(calls[1].recipient_emails.mei, 'mei@example.test');
  assert.equal(calls[1].recipient_emails.connector_kai, undefined);
  run('delete state.recipients.mei');
  await run('runChecks()');
  assert.equal(calls[2].recipient_emails, undefined);
});

test('bulk Gmail approval requires only the open primary recipients, not same-day backups', () => {
  const run = browser();
  run(`const intro={id:'intro',contact:'mei',touch:1,day:0,channel:'email',kind:'intro_note',route:'warm_intro',recipient:'Kai Goh'};
    const backup={id:'backup',contact:'mei',touch:2,day:0,channel:'email',kind:'first_email',collapsed:true};
    state.view={next_steps:{mei:'intro'},sequence:[intro,backup],trace:{
      contacts:[{id:'mei',name:'Mei Tan'}],drafts:[intro,backup],
      paths:{connectors:[{id:'connector_kai',name:'Kai Goh',target_id:'mei',intro_gate:true}]}
    }};
    state.approval={contact_ids:['mei']};
    state.approved=true;
    state.recipients={connector_kai:'kai@example.test'};`);
  assert.match(run('renderApprove()'), /data-recipient="connector_kai"/);
  assert.doesNotMatch(run('renderApprove()'), /data-recipient="mei"/);
  assert.equal(run('canSend()'), true);
  run("state.view.next_steps.mei='backup'");
  assert.match(run('renderApprove()'), /data-recipient="mei"/);
  assert.doesNotMatch(run('renderApprove()'), /data-recipient="connector_kai"/);
  assert.equal(run('canSend()'), false);
  run('state.approval.touch=2');
  assert.match(run('renderApprove()'), /data-recipient="mei"/);
});

test('recipient input rechecks automatically after a debounce and preserves approval', async () => {
  const handlers = {};
  const calls = [];
  const timers = new Set();
  const run = browser({document:{addEventListener:(type,handler)=>{handlers[type]=handler;}},calls,
    setTimeout:fn=>{timers.add(fn);return fn;},clearTimeout:fn=>timers.delete(fn)});
  const start = source.indexOf("document.addEventListener('input'");
  run(source.slice(start, source.indexOf('// Keep the chosen excerpt', start)));
  run(`updateApprovalChecks=()=>{};updateSendGate=()=>{};
    state.view={trace:{contacts:[{id:'mei',name:'Mei Tan'}],
      drafts:[{id:'email',contact:'mei',touch:1,channel:'email',kind:'first_email'}]}};
    state.approval={contact_ids:['mei'],touch:1};
    state.approved=true;
    action=async (name,data)=>{calls.push({name,data});return [{id:'domain_match',result:'fail'}];};`);
  const type = value => handlers.input({target:{matches:()=>false,dataset:{recipient:'mei'},value}});
  type('m');
  type('mei@uob..com');
  assert.equal(run('canSend()'), false);
  type('mei@elsewhere.example');
  assert.equal(calls.length, 0);
  assert.equal(timers.size, 1);
  assert.equal(run('canSend()'), true);
  await [...timers][0]();
  assert.equal(calls[0].name, 'checks');
  assert.equal(calls[0].data.recipient_emails.mei, 'mei@elsewhere.example');
  assert.equal(run('state.approved'), true);
  assert.equal(run('state.checks[0].result'), 'fail');
  assert.equal(run('canSend()'), true);
  run('action=async()=>{throw new Error("Unavailable");};updateApprovalChecks=failed=>calls.push(failed);');
  await run('runChecks()');
  assert.equal(calls[1], true);
  assert.equal(run('canSend()'), true);
});

test('bulk and single-draft review show account-specific detail while loading and after checks', () => {
  const run = browser();
  run(`const draft={id:'d_mei',contact:'mei',touch:1,channel:'email',kind:'first_email'};
    state.view={trace:{contacts:[{id:'mei',name:'Mei Tan'}],drafts:[draft]}};
    state.approval={contact_ids:['mei'],touch:1};
    const review={draft,subject:'Subject',text:'Draft text'};`);
  for (const view of ['renderApprove()', 'reviewDialogHTML(review)']) {
    run('state.checks=null');
    assert.match(run(view), /Account-specific sentences: Checking…/);
    run(`state.checks=[{id:'sourced_claims',result:'pass'},{id:'verified_numbers',result:'pass'},
      {id:'swap_the_name',result:'pass',detail:'Tailored to payments platform migration'}];`);
    const passed = run(view);
    assert.match(passed, /Account-specific sentences: Tailored to payments platform migration/);
    assert.match(passed, /class="tag green">Passed<\/span>/);
    assert.match(passed, /1 passed · 0 to look over/);
    run(`state.checks[0]={id:'sourced_claims',result:'fail',detail:'Missing or unsupported claims'};`);
    assert.match(run(view), /class="tag amber">Look over<\/span>/);
    run(`state.checks=[{id:'swap_the_name',result:'warn',detail:'No account-specific detail found'}];`);
    assert.match(run(view), /Account-specific sentences: No account-specific detail found/);
    assert.doesNotMatch(run(view), /Generic sentences to review/);
  }
  assert.match(run('approvalChecksHTML([], false, true)'), /Account-specific sentences: Unavailable/);
});

test('approval displays just two categories by worst result and puts blocking reasons by Send', () => {
  const run = browser();
  run(`state.view={trace:{contacts:[{id:'mei',name:'Mei Tan'}],drafts:[
      {id:'d_mei',contact:'mei',touch:1,channel:'email',kind:'first_email'}
    ]}};
    state.approval={contact_ids:['mei'],touch:1};
    state.approved=true;
    state.recipients={mei:'mei@example.test'};
    const advisory=[
      {id:'sourced_claims',result:'warn',detail:'Review the claim'},
      {id:'verified_numbers',result:'fail',detail:'Review the number'},
      {id:'role_status',result:'pass'},
      {id:'length',result:'warn',detail:'Long but allowed'},
      {id:'whatsapp_warm',result:'pass'}
    ];
    const blocking=[
      {id:'hard_rules',result:'fail',detail:'Active hard rule violated: d_mei'},
      {id:'length',result:'fail',detail:'Blurb exceeds the limit'},
      {id:'whatsapp_warm',result:'fail',detail:'WhatsApp requires a confirmed warm path'},
      {id:'warm_path_checked',result:'fail',detail:'Warm-path research must be recorded'},
      {id:'route_current',result:'fail',detail:'Regenerate the stale route'},
      {id:'sequence',result:'fail',detail:'Only open steps can be sent'}
    ];
    state.checks=advisory;`);
  assert.equal(run('groupApprovalChecks([]).length'), 0);
  const groups = JSON.parse(run('JSON.stringify(groupApprovalChecks(state.checks))'));
  assert.deepEqual(groups.map(({name,result})=>[name,result]), [
    ['Claims & facts sourced','fail'], ['Right person & company','pass'],
  ]);
  assert.deepEqual(groups[0].details.map(check=>check.id), ['sourced_claims','verified_numbers']);
  const ready = run('renderApprove()');
  assert.match(ready, /1 passed · 1 to look over/);
  assert.doesNotMatch(ready, /Rules &amp; length|Warm path|Sequence step open|Long but allowed/);
  assert.match(ready, /id="approval-blockers" role="status"><\/div>/);
  assert.equal(run('canSend()'), true);
  assert.equal(run('blocking.every(check=>{state.checks=[...advisory,check];return !canSend();})'), true);
  run('state.checks=[...advisory,...blocking]');
  const blocked = run('renderApprove()');
  const [checklist, sendArea] = blocked.split('<div class="sendbar">');
  assert.match(checklist, /1 passed · 1 to look over/);
  assert.doesNotMatch(checklist, /Active hard rule violated|Only open steps can be sent/);
  assert.match(sendArea, /data-action="send" disabled/);
  const reasons = Array.from(sendArea.matchAll(/<p class="small amber">([^<]+)<\/p>/g), match => match[1]);
  assert.deepEqual(reasons, [
    'Active hard rule violated: Mei Tan, step 1', 'Blurb exceeds the limit',
    'WhatsApp requires a confirmed warm path', 'Warm-path research must be recorded',
    'Regenerate the stale route', 'Only open steps can be sent',
  ]);
});

test('Open in Gmail uses the approval gates and renders one native link per approved email', async () => {
  const handlers = {};
  const calls = [];
  const notices = [];
  const run = browser({document:{addEventListener:(type,handler)=>{handlers[type]=handler;}},calls,notices});
  const start = source.indexOf("document.addEventListener('click'");
  run(source.slice(start, source.indexOf("\ndocument.addEventListener(", start + 1)));
  run(`render=()=>{}; notice=(...args)=>notices.push(args); updateSendGate=()=>{};
    state.view={trace:{contacts:[{id:'mei',name:'Mei Tan'},{id:'wei',name:'Wei Lim'}],
      drafts:['mei','wei'].map(contact=>({contact,touch:1,channel:'email',kind:'first_email'}))}};
    state.approval={contact_ids:['mei','wei'],touch:1};
    state.recipients={mei:'mei+uob@example.test',connector_kai:'kai@example.test'};
    state.checks=Array.from({length:6},(_,id)=>({id,result:'pass'}));
    state.checks[0]={id:'role_status',result:'warn'};
    action=async (name,data)=>{calls.push({name,data});const compose=[
      {id:'d_mei',contact:'mei',touch:1,to:state.recipients.mei,url:'https://mail.google.com/mail/?view=cm&fs=1&to=mei%2Buob%40example.test'},
      {id:'d_wei',contact:'wei',touch:1,to:state.recipients.wei,url:'https://mail.google.com/mail/?view=cm&fs=1&to=wei%40example.test'}
    ];
    state.view.trace.outcomes=compose.map(row=>({...row,compose_url:row.url,channel:'email',status:'sent',send_mode:'gmail_compose'}));
    return {checks:state.checks,compose};};`);
  const send = () => handlers.click({target:{closest:s=>s === '[data-action]' ? {dataset:{action:'send'}} : null}});
  await send();
  run('state.approved=true');
  await send();
  assert.equal(calls.length, 0);
  run("state.recipients.wei='wei@example.test';state.checks[1]={id:'sequence',result:'fail'}");
  await send();
  assert.equal(calls.length, 0);
  run("state.checks[1]={id:'whatsapp_warm',result:'fail'}");
  await send();
  assert.equal(calls.length, 0);
  run("state.checks[1]={id:'domain_match',result:'fail'}");
  await send();
  assert.equal(calls.length, 1);
  assert.equal(calls[0].name, 'send');
  assert.equal(calls[0].data.send_mode, 'gmail_compose');
  assert.equal(calls[0].data.acknowledged_warnings, undefined);
  assert.equal(calls[0].data.recipient_emails.mei, 'mei+uob@example.test');
  assert.equal(calls[0].data.recipient_emails.connector_kai, undefined);
  const html = run('renderApprove()');
  const links = Array.from(html.matchAll(/<a href="(https:\/\/mail\.google\.com\/mail\/\?[^"]+)" target="_blank" rel="noopener noreferrer"[^>]*>Open in Gmail ↗<\/a>/g), match => match[1]);
  assert.deepEqual(links, [
    'https://mail.google.com/mail/?view=cm&amp;fs=1&amp;to=mei%2Buob%40example.test',
    'https://mail.google.com/mail/?view=cm&amp;fs=1&amp;to=wei%40example.test',
  ]);
  assert.match(html, /mei\+uob@example\.test/);
  assert.match(notices[0][0], /2 emails ready to open in Gmail/);
  assert.equal(run('state.approved'), false);
  run(`action=async ()=>({send_mode:'gmail_compose',checks:state.checks,compose:[],exports:{md:'outbox.md'},
    outcomes:[{channel:'linkedin',status:'copy_ready'}]});state.approved=true;`);
  await send();
  assert.match(notices[1][0], /No emails to open in Gmail/);
  assert.equal((run('renderApprove()').match(/Open in Gmail ↗/g) || []).length, 2);
  run(`action=async ()=>{resetRunState();state.view={trace:{run_id:'other'}};return {compose:[
    {id:'d_mei',contact:'mei',touch:1,to:'mei@example.test',url:'https://mail.google.com/mail/?view=cm&fs=1'}
  ]};};state.approved=true;`);
  await send();
  assert.doesNotMatch(run('renderApprove()'), /Open in Gmail ↗/);
  assert.equal(notices.length, 2);
});

test('approval uses the same email scope for checks and compose, then refreshes the checks', async () => {
  const handlers = {};
  const calls = [];
  const run = browser({document:{addEventListener:(type,handler)=>{handlers[type]=handler;}},calls});
  const start = source.indexOf("document.addEventListener('click'");
  run(source.slice(start, source.indexOf("\ndocument.addEventListener(", start + 1)));
  run(`render=()=>{};notice=()=>{};updateApprovalChecks=()=>{};updateSendGate=()=>{};
    state.screen='approve';
    state.view={trace:{contacts:[{id:'mei',name:'Mei Tan',include_in_plan:true}],
      drafts:[{id:'first',contact:'mei',touch:1,channel:'email'},
        {id:'later',contact:'mei',touch:2,channel:'linkedin'}]}};
    state.approval={contact_ids:['mei'],touch:1};
    state.recipients={mei:'mei@uob.example'};
    state.approved=true;
    const emailCheck={id:'swap_the_name',result:'pass',detail:'Tailored to payments platform migration.'};
    action=async (name,data)=>{calls.push({name,data});return name==='send'
      ? {checks:[emailCheck],exports:{md:'outbox.md'},compose:[{id:'first'}]}
      : calls.length===1 ? [emailCheck] : [{id:'sequence',result:'fail',detail:'Only open steps can be sent'}];};`);
  await run('runChecks()');
  const html = run('renderApprove()');
  assert.match(html, /Account-specific sentences: Tailored to payments platform migration/);
  assert.doesNotMatch(html, /step 2/i);
  await handlers.click({target:{closest:s=>s === '[data-action]' ? {dataset:{action:'send'}} : null}});
  assert.deepEqual(calls.map(({name})=>name), ['checks', 'send', 'checks']);
  for (const {data} of calls) {
    assert.deepEqual(Array.from(data.contact_ids), ['mei']);
    assert.equal(data.touch, 1);
    assert.equal(data.prefer_email, true);
  }
  assert.doesNotMatch(run('renderApprove()'), /Tailored to payments platform migration/);
  assert.equal(run('canSend()'), false);
});

test('after-send log restores saved Gmail compose links when a run is reopened', async () => {
  const run = browser({
    fetch: async () => ({ok:true,json:async()=>({trace:{
      run_id:'uob',contacts:[{id:'mei',name:'Mei Tan'}],outcomes:[
        {id:'o_compose',contact:'mei',touch:1,channel:'email',status:'sent',send_mode:'gmail_compose',
          to:'mei+uob@example.test',compose_url:'https://mail.google.com/mail/?view=cm&fs=1&to=mei%2Buob%40example.test'},
        {id:'o_legacy',contact:'mei',touch:2,channel:'email',status:'sent',send_mode:'gmail_compose'},
        {id:'o_linkedin',contact:'mei',touch:3,channel:'linkedin',status:'copy_ready',send_mode:'gmail_compose'},
      ]
    }})}),
  });
  await run("loadRun('uob')");
  const html = run('renderApprove()');
  assert.match(html, /data-action="send" disabled>Open in Gmail/);
  assert.match(html, /<h2>After-send log<\/h2>.*mei\+uob@example\.test/);
  assert.match(html, /href="https:\/\/mail\.google\.com\/mail\/\?view=cm&amp;fs=1&amp;to=mei%2Buob%40example\.test" target="_blank"/);
  assert.equal((html.match(/Open in Gmail ↗/g) || []).length, 1);
});

test('sequence deep link preserves its requested contact after loading a run', async () => {
  const run = browser({
    location: {hash:'#screen=sequence&run=demo&contact=james'},
    fetch: async () => ({ok:true,json:async()=>({trace:{run_id:'demo',contacts:[
      {id:'linh',rank:1},{id:'james',rank:2}
    ]}})}),
  });
  run('render = () => {}');
  await run('readRoute()');
  assert.equal(run('state.contact'), 'james');
});

test('evidence-only supporting claims retain the evidence location for notes', () => {
  const run = browser();
  run(`state.view = {trace:{facts:[{id:'only-here',claim:'A sourced claim.',url:'https://example.com'}]},
    evidence:{cards:[{id:'card',signal:'hiring',facts:['only-here'],contacts:[],tier:'top'}]}}`);
  const claim = run('renderEvidence()').match(/<[^>]*data-fact-id="only-here"[^>]*>/)[0];
  assert.match(claim, /data-section="evidence:card"/);
});

test('evidence headlines and related signals use the same plain sentences', () => {
  const headlines = {
    legacy_stack_hiring: 'The company is hiring people to work on older systems.',
    named_migration: 'Upcoming or ongoing migration effort',
    missing_role: 'A job posting suggests a need for developer support.',
    dependency_maintenance: 'A public project lists a software dependency that may need updating.',
    eng_hiring: 'The company is hiring engineers.',
    funding: 'A public source reports a funding round.',
    new_tech_eng_leader: 'The company appointed a new technology leader.',
    constructor: 'This item describes another possible buying signal.',
  };
  const run = browser({signals:Object.keys(headlines)});
  run(`state.contact = 'james';
    const james = {id:'james',name:'James'};
    state.view = {trace:{contacts:[james]},contacts:{buying_centres:{'Engineering / platform':[james]}},
      evidence:{cards:signals.map(signal=>({id:signal,signal,contacts:['james']}))}};`);
  const evidence = run('renderEvidence()');
  const contacts = run('renderContacts()');
  for (const headline of Object.values(headlines)) {
    assert.ok(evidence.includes(`<h3>${headline}</h3>`), headline);
    assert.ok(contacts.includes(`<p>${headline}</p>`), headline);
  }
});

test('key instructions toggle reveals three steps each with links', () => {
  const run = browser();
  run(`state.settings = {connectors:{connectors:[{}]},key_status:{}};`);
  const closed = run('renderSettings()');
  assert.match(closed, /How to get your keys/);
  assert.doesNotMatch(closed, /aistudio\.google\.com/);
  run(`state.keyInstructionsOpen = true;`);
  const open = run('renderSettings()');
  for (const snippet of [
    'href="https://aistudio.google.com/apikey"',
    'href="https://dashboard.exa.ai/api-keys"',
    'Gemini API key',
    'Exa API key',
  ]) assert.ok(open.includes(snippet), snippet);
  const steps = open.match(/<li>/g) || [];
  assert.equal(steps.length, 6, 'three steps for each of the two keys');
});

test('rejected candidates are read-only while pending ones remain actionable', () => {
  const run = browser();
  run(`state.view = {rules:{rules:[],candidates:[{id:'rc_demo',status:'rejected',text:'Be brief.'}]}}`);
  assert.doesNotMatch(run('renderFeedback()'), /data-action="(?:approve-rule|edit-rule|delete-rule)"/);
  run("state.view.rules.candidates[0].status = 'pending'");
  assert.match(run('renderFeedback()'), /data-action="approve-rule"/);
});

test('candidate badges reflect whether each approved rule is enabled in the rulebook', () => {
  const run = browser();
  run(`state.view = {rules:{
    rules:[{id:'r_enabled',enabled:true},{id:'r_disabled',enabled:false}],
    candidates:[
      {id:'rc_enabled',status:'approved',rule_id:'r_enabled',text:'Enabled rule'},
      {id:'rc_disabled',status:'approved',rule_id:'r_disabled',text:'Disabled rule'},
      {id:'rc_removed',status:'approved',rule_id:'r_removed',text:'Removed rule'},
      {id:'rc_pending',status:'pending',text:'Pending rule'},
      {id:'rc_rejected',status:'rejected',text:'Rejected rule'}
    ]
  }}`);
  const panel = run('renderFeedback()').split('<h2>Candidate rules</h2>')[1].split('</section>')[0];
  const [header, ...rows] = panel.split('<article class="row rule-row">');
  assert.doesNotMatch(header, /class="tag/);
  assert.deepEqual(rows.map(row => row.match(/<span class="tag[^"]*">([^<]+)<\/span>/)?.[1]),
    ['Applied', 'Not applied', 'Not applied', 'Not applied', 'Not applied']);
});

test('delivered steps do not offer editing in the sequence view', () => {
  const run = browser();
  run(`state.contact='james';state.view={rules:{},sequence:[
    {contact:'james',channel:'email',touch:1,status:'sent'}
  ],trace:{contacts:[{id:'james',name:'James'}],drafts:[
    {id:'draft',contact:'james',touch:1,channel:'email',text:'Approved copy.'}
  ]}}`);
  const edit = run('renderSequence()').match(/<button[^>]*data-action="edit-draft"[^>]*>/)[0];
  assert.match(edit, /disabled/);
});

test('WhatsApp is visible but disabled with Core’s reason for cold contacts', async () => {
  const run = browser();
  run(`state.contact='james';state.view={rules:{},sequence:[],
    whatsapp_eligibility:{james:{eligible:false,reason:'A warm introduction is required.'}},
    trace:{contacts:[{id:'james',name:'James'}],drafts:[]}}`);
  const html = run('renderSequence()');
  const button = html.match(/<button[^>]*data-channel="whatsapp"[^>]*>/)?.[0];
  assert.ok(button, 'WhatsApp channel must be discoverable');
  assert.match(button, /disabled/);
  assert.match(button, /aria-describedby="channel-help"/);
  assert.match(html, /A warm introduction is required\./);
  run("action = () => { throw new Error('Cold contacts must not request WhatsApp'); }");
  await run("selectChannel('whatsapp')");
});

test('warm WhatsApp selects its own draft and keeps the review gate', async () => {
  const run = browser();
  run(`state.contact='linh';state.view={rules:{},sequence:[],
    whatsapp_eligibility:{linh:{eligible:true,reason:null}},trace:{run_id:'demo',
    contacts:[{id:'linh',name:'Linh'}],drafts:[
      {id:'email',contact:'linh',touch:1,channel:'email',text:'Email copy.'},
      {id:'whatsapp',contact:'linh',touch:8,channel:'whatsapp',text:'Warm copy.'}
    ]}};render=()=>{};
    action=async()=>trace().drafts.find(draft=>draft.channel==='whatsapp');`);
  await run("selectChannel('whatsapp')");
  assert.equal(run('activeDraft().id'), 'whatsapp');
  const html = run('renderSequence()');
  assert.match(html, /Review WhatsApp draft/);
  assert.match(html, /WhatsApp drafts are copy-only\. Nothing is delivered\./);
  assert.match(html, /data-action="approve-contact"/);
  await run("selectChannel('email')");
  assert.equal(run('activeDraft().id'), 'email');
});

test('WhatsApp fails closed without Core eligibility even on a warm route', () => {
  const run = browser();
  run(`state.contact='linh';state.view={rules:{},sequence:[],trace:{
    route:{name:'partner_or_warm_intro'},paths:{connectors:[{target_id:'linh',intro_gate:true}]},
    contacts:[{id:'linh',name:'Linh'}],drafts:[]}}`);
  const html = run('renderSequence()');
  assert.match(html.match(/<button[^>]*data-channel="whatsapp"[^>]*>/)?.[0] || '', /disabled/);
});

test('WhatsApp copy stays unavailable until Core approves the draft', () => {
  const run = browser();
  run(`state.contact='linh';state.view={rules:{},whatsapp_eligibility:{linh:{eligible:true}},
    sequence:[{id:'intro',contact:'linh',touch:1,channel:'whatsapp',status:'draft'}],
    trace:{contacts:[{id:'linh',name:'Linh'}],drafts:[
      {id:'intro',contact:'linh',touch:1,channel:'whatsapp',text:'Unsupported claim.'}
    ]}};`);
  assert.doesNotMatch(run('renderSequence()'), /data-action="copy-draft"/);
  assert.equal(run('canCopyDraft()'), false);
  run("state.view.sequence[0].status='copy_ready'");
  assert.match(run('renderSequence()'), /data-action="copy-draft"/);
  assert.equal(run('canCopyDraft()'), true);
});

test('choosing WhatsApp prepares the same Core intro rather than fabricating a draft', async () => {
  const calls = [];
  const run = browser({calls});
  run(`state.contact='linh';state.view={whatsapp_eligibility:{linh:{eligible:true}},
    trace:{run_id:'demo',contacts:[{id:'linh'}],drafts:[
      {id:'intro',contact:'linh',touch:1,channel:'email',text:'Sourced intro.'}
    ]}};render=()=>{};
    action=async(operation,data)=>{
      calls.push({operation,...data});
      const draft=trace().drafts[0];draft.channel='whatsapp';draft.subject='';return draft;
    };`);
  await run("selectChannel('whatsapp')");
  assert.deepEqual(JSON.parse(JSON.stringify(calls)), [{operation:'prepare-whatsapp',contact_id:'linh'}]);
  assert.equal(run('activeDraft().id'), 'intro');
  assert.equal(run('state.touch'), 1);
  assert.equal(run('state.channel'), 'whatsapp');
});

test('historical WhatsApp cannot hide the current connector’s new intro', async () => {
  const run = browser();
  run(`state.contact='linh';state.touch=1;state.view={whatsapp_eligibility:{linh:{eligible:true}},
    trace:{run_id:'demo',contacts:[{id:'linh'}],drafts:[
      {id:'old',contact:'linh',touch:1,channel:'whatsapp',recipient:'Maya',text:'Old intro.'},
      {id:'current',contact:'linh',touch:8,channel:'email',recipient:'New connector',text:'Current intro.'}
    ]}};render=()=>{};
    action=async()=>{const current=trace().drafts[1];current.channel='whatsapp';return current;};`);
  await run("selectChannel('whatsapp')");
  assert.equal(run('activeDraft().id'), 'current');
  assert.equal(run('state.touch'), 8);
});

test('account header uses sourced Core values and never guesses missing details', () => {
  const run = browser();
  run(`state.view={company:{account_details:{
    industry:{value:'Banking',url:'https://example.com/report',event_date:'2026-11-01'},
    employee_count:{value:14200,url:'https://example.com/report',event_date:'2026-11-01'},
    hq_location:null,funding_stage:null
  }}}`);
  const details = run('accountDetailsHTML()');
  assert.match(details, /Banking/);
  assert.match(details, /14,200/);
  assert.match(details, /href="https:\/\/example.com\/report"/);
  assert.match(details, /2026-11-01/);
  assert.equal((details.match(/Unknown/g) || []).length, 4);
  run('state.view.company = {}');
  assert.equal((run('accountDetailsHTML()').match(/Unknown/g) || []).length, 6);
});

test('UOB metadata keeps citations in Detailed report and out of the slim cards', () => {
  const run=browser();
  run(`state.view={trace:{input:{name:'UOB'}},contacts:{},company:{account_details:{
    industry:{value:'Banking',url:'https://www.uob.com.sg/industry',event_date:'2026-05-29'},
    employee_count:{value:30000,url:'https://www.uob.com.sg/employees',event_date:'2026-05-29'},
    hq_location:{value:'Singapore',url:'https://www.uob.com.sg/hq',event_date:'2026-05-29'}}}};`);
  const html=run('renderResearch()');
  const metrics=html.slice(html.indexOf('class="metrics report-metrics"'),html.indexOf('id="report-summary"'));
  assert.match(metrics,/<strong>Employee(?:s| count)?:<\/strong> 30,000<\/p><p><strong>Annual revenue:<\/strong> Unknown<\/p>/);
  assert.doesNotMatch(metrics,/<a\s|href=|Banking|Singapore|Industry|Funding|Engineers/);
  const detail=html.split('id="report-detail"')[1].split('id="report-news"')[0];
  for (const [key,path,value] of [['industry','industry','Banking'],['employee_count','employees','30,000'],['hq_location','hq','Singapore']]) {
    assert.equal(html.split(`data-section="account-details:${key}"`).length - 1,1,key);
    assert.equal(detail.split(`href="https://www.uob.com.sg/${path}"`).length - 1,1,path);
    assert.ok(detail.includes(value),value);
  }
  assert.match(detail,/<dt>Industry<\/dt><dd data-commentable data-section="account-details:industry"><span class="detail-value">Banking<\/span>/);
  assert.match(detail,/<dt>Employees<\/dt><dd data-commentable data-section="account-details:employee_count"><span class="detail-value">30,000<\/span>/);
});

test('notepad renders an unsaved draft across comments without leaking it to another run', () => {
  const run = browser();
  run("state.view={notes:[{section:'account',text:'Saved baseline'}]}; state.notesDraft='Saved baseline + UNSAVED suffix'");
  assert.match(run('notepadHTML(true)'), /UNSAVED suffix/);
  assert.match(run('notepadHTML()'), /UNSAVED suffix/);
  run('resetRunState()');
  assert.doesNotMatch(run('notepadHTML(true)'), /UNSAVED suffix/);
});

test('comment anchors prefer their saved section when a fact appears in multiple sections', () => {
  const summary={dataset:{section:'summary',factId:'f1'}};
  const detail={dataset:{section:'detail',factId:'f1'}};
  const run=browser({document:{querySelectorAll:()=>[summary,detail]}});
  run('quoteRange=()=>({})');
  assert.equal(run('anchorFor({section:"detail",fact_id:"f1",quote:"Repeated claim"})'),detail);
  assert.equal(run('anchorFor({section:"summary",fact_id:"f1",quote:"Repeated claim"})'),summary);
  assert.equal(run('anchorFor({section:"detail",quote:"Legacy section-only note"})'),detail);
  assert.equal(run('anchorFor({section:"old-location",fact_id:"f1",quote:"Moved claim"})'),summary);
});

test('saved evidence notes follow unchanged UOB prose to a derived trigger home', () => {
  const text='UOB announced its regional platform programme.';
  const home={dataset:{section:'why-now',factId:'derived-trigger'},querySelectorAll:()=>[{textContent:text}]};
  const run=browser({document:{querySelectorAll:()=>[home]}});
  run(`state.view={trace:{facts:[{id:'original-fact',claim:'2026-05-29 — UOB announced its regional platform programme.'}]}};
    quoteRange=()=>({});`);
  assert.equal(run('anchorFor({section:"evidence:old",fact_id:"original-fact",quote:"UOB announced its regional platform programme."})'),home);
  assert.equal(run('anchorFor({section:"evidence:old",fact_id:"missing",quote:"UOB announced its regional platform programme."})'),undefined);
  assert.equal(run('anchorFor({section:"evidence:old",fact_id:"original-fact",quote:"The programme changed."})'),undefined);
  run(`state.view.trace.facts[0].claim='The source now says something else.'`);
  assert.equal(run('anchorFor({section:"evidence:old",fact_id:"original-fact",quote:"UOB announced its regional platform programme."})'),undefined);
});

test('partner news keeps a commentable claim home and saved news pins follow it', () => {
  const claim='UOB and FPT signed a technology partnership.';
  const targets=[];
  const home={dataset:{section:'partners'},querySelectorAll:()=>[{textContent:claim}]};
  const news={dataset:{section:'recent-news',factId:'uob-partner'},querySelectorAll:()=>[]};
  const run=browser({document:{querySelectorAll:()=>targets},home});
  run(`const partner={name:'FPT',role:'Technology partner',claim:${JSON.stringify(claim)},
      url:'https://uob.com.sg/fpt',event_date:'2026-05-29'};
    state.view={trace:{run_id:'uob-notes',research_date:'2026-11-29',contacts:[],facts:[{...partner,id:'uob-partner'}]},
      company:{partners:[partner],recent_news:[{...partner,fact_id:'uob-partner'}]},contacts:{},evidence:{}};`);
  const html=run('renderResearch()');
  assert.match(html,/<p data-commentable data-section="partners"><span id="research-claim-\d+" tabindex="-1">UOB and FPT signed a technology partnership\.<\/span><\/p>/);
  assert.equal(html.split(claim).length-1,1);
  assert.match(html,/See Existing partners ↗/);
  targets.push(news,home);
  run('quoteRange=(target,quote)=>target===home && quote===partner.claim ? {} : null');
  assert.equal(run('anchorFor({section:"recent-news",fact_id:"uob-partner",quote:partner.claim})'),home);
});

test('Why now preserves its original evidence identity without restoring display-date prefixes', () => {
  const run=browser();
  run(`const row={claim:'UOB announced its regional platform programme.',url:'https://www.uob.com.sg/newsroom',event_date:'2026-05-29'};
    state.view={trace:{facts:[{...row,id:'original-uob-fact',claim:'2026-05-29 — '+row.claim}]}};`);
  const html=run('summaryClaimHTML(row,"why-now")');
  assert.match(html,/data-fact-id="original-uob-fact"/);
  assert.match(html,/<p>UOB announced/);
  assert.doesNotMatch(html,/2026-05-29 —/);
  run('row.claim=row.claim.toLowerCase()');
  const cleaned=run('summaryClaimHTML(row,"why-now")');
  assert.match(cleaned,/<p>UOB announced its regional platform programme\.<\/p>/);
  assert.match(cleaned,/data-fact-id="original-uob-fact"/);
});

test('dated legacy quote ranges match the unchanged prose, not an unrelated date', () => {
  const text='UOB announced its regional platform programme.';
  const node={textContent:text,length:text.length};
  const range={setStart(_node,offset){this.start=offset;},setEnd(_node,offset){this.end=offset;}};
  const run=browser({NodeFilter:{SHOW_TEXT:4},document:{
    createTreeWalker:()=>{let seen=false;return {nextNode:()=>seen ? null : (seen=true,node)};},
    createRange:()=>range}});
  assert.equal(run('quoteRange({},"2026-05-29 — UOB announced its regional platform programme.")'),range);
  assert.equal(range.start,0);
  assert.equal(range.end,text.length);
  assert.equal(run('quoteRange({},"On 2026-05-29, a different programme was announced.")'),null);
});

test('citation comment pins sit outside links so their clicks open the comment', () => {
  const target={dataset:{section:'account-details:industry'}};
  let placed;
  const citation={after:pin=>{placed=pin;}};
  const pin={dataset:{},setAttribute(){}};
  const range={endContainer:{parentElement:{closest:()=>citation}},
    collapse(){throw Error('Citation pins must not be inserted inside the link');},insertNode(){throw Error('Nested interactive content');}};
  const run=browser({document:{querySelectorAll:()=>[target],createElement:()=>pin},citationRange:range});
  run(`state.view={notes:[{id:'citation-note',section:'account-details:industry',quote:'2026-05-29',text:'Check date'}]};
    quoteRange=()=>citationRange;attachCommentPins();`);
  assert.equal(placed,pin);
  assert.equal(pin.dataset.action,'open-comment');
  assert.equal(pin.dataset.id,'citation-note');
});

test('opening a saved comment from Contacts adds Research to history for browser Back', () => {
  const historyEntries=['#screen=contacts&run=r1'];
  const node={open:false,parentElement:null,hidden:false,focus(){},scrollIntoView(){},
    classList:{contains(){return false},remove(){},add(){}}};
  node.closest=()=>node;
  const run=browser({document:{querySelector:()=>node},window:{scrollTo(){}},innerWidth:390,
    history:{pushState:(state,title,url)=>historyEntries.push(url)},CSS:{escape:value=>value},requestAnimationFrame:callback=>callback()});
  run(`render=()=>{};mobileNotesDialog=()=>{};state.view={trace:{run_id:'r1'},notes:[
    {id:'plain',quote:''},{id:'anchored',quote:'A claim',section:'detail'}]};state.screen='contacts';`);
  run('jumpToComment("plain")');
  assert.deepEqual(historyEntries,['#screen=contacts&run=r1','#screen=research&run=r1']);
  run('state.screen="contacts";jumpToComment("anchored")');
  assert.equal(historyEntries.length,3);
  assert.equal(historyEntries[2],'#screen=research&run=r1');
  run('jumpToComment("anchored")');
  assert.equal(historyEntries.length,3);
});

test('Contacts exposes the mobile notepad button when its desktop notes rail is hidden', () => {
  const nodes=new Map();
  const run=browser({document:{querySelector:selector=>{if(!nodes.has(selector))nodes.set(selector,{});return nodes.get(selector)}}});
  run('state.view={trace:{input:{}}};state.screen="contacts";renderChrome()');
  assert.equal(nodes.get('#mobile-notes-button').hidden,false);
  run('state.screen="research";renderChrome()');
  assert.equal(nodes.get('#mobile-notes-button').hidden,false);
  run('state.screen="outreach";renderChrome()');
  assert.equal(nodes.get('#mobile-notes-button').hidden,true);
});

test('source-date selections retain quote offsets across rendered whitespace', () => {
  const makeNode = (textContent, kind='') => ({textContent, length:textContent.length,
    parentElement:{closest: selector => selector.includes(kind) && kind ? {} : null}});
  const value=makeNode('Banking'), date=makeNode('2026-10-12','source'), button=makeNode('1','button');
  const run=browser({NodeFilter:{SHOW_TEXT:4,FILTER_REJECT:2,FILTER_ACCEPT:1},document:{
    createTreeWalker(element, _, filter) {
      const rows=element.nodes.filter(node=>filter.acceptNode(node)===1);
      let index=0; return {nextNode:()=>rows[index++]};
    },
    createRange() {return {setStart(node,offset){this.start={node,offset}},setEnd(node,offset){this.end={node,offset}}};}
  },element:{nodes:[value,date,button]}});
  const result=run("quoteRange(element,'Banking\\n2026-10-12')");
  assert.ok(result);
  assert.equal(result.start.node,value);
  assert.equal(result.start.offset,0);
  assert.equal(result.end.node,date);
  assert.equal(result.end.offset,10);
  assert.equal(run("quoteRange(element,'Banking2026-10-121')"),null);
  assert.equal(run("quoteRange(element,'Insurance 2026-10-12')"),null);
});

test('persistent header search renders only on loaded account screens and resets on run switch', () => {
  const run = browser({clearTimeout() {}});
  assert.equal(run('renderHeaderSearch()'), '');
  run("state.view={trace:{run_id:'r1',input:{name:'UOB'}}}; state.screen='start'");
  assert.equal(run('renderHeaderSearch()'), '');
  run("state.screen='research'");
  const resting = run('renderHeaderSearch()');
  assert.match(resting, /id="header-search-form"/);
  assert.match(resting, /id="header-company-search"/);
  assert.match(resting, /Search another company…/);
  assert.match(resting, /id="header-search-results"[^>]*hidden/);
  run("state.headerQuery='uob'; state.headerDropdownOpen=true; state.headerCandidates=[{name:'UOB',domain:'uobgroup.com'}]");
  const withResults = run('renderHeaderSearch()');
  assert.match(withResults, /data-action="header-start-run"/);
  assert.match(withResults, /UOB/);
  assert.match(withResults, /uobgroup\.com/);
  assert.doesNotMatch(withResults, /id="header-search-results"[^>]*hidden/);
  run('resetRunState()');
  assert.equal(run('state.headerQuery'), '');
  assert.equal(run('state.headerCandidates.length'), 0);
  assert.equal(run('state.headerSearchOpen'), false);
  assert.equal(run('state.headerDropdownOpen'), false);
});

test('header search results reflect loading, empty, and error states cleanly', () => {
  const run = browser();
  run("state.headerSearchStatus='loading'");
  assert.match(run('renderHeaderSearchResults()'), /Finding accounts…/);
  run("state.headerSearchStatus='empty'");
  assert.match(run('renderHeaderSearchResults()'), /No cached match/);
  run("state.headerSearchStatus='error'; state.headerSearchError='Offline cache miss'");
  assert.match(run('renderHeaderSearchResults()'), /Offline cache miss/);
});

test('starting the group candidate keeps its domain separate from its company name', async () => {
  const requests = [];
  const run = browser({
    document: {querySelectorAll: () => [], querySelector: () => ({})},
    fetch: async (path, options) => {
      requests.push([path, options.method, JSON.parse(options.body)]);
      return {ok: true, json: async () => ({trace: {contacts: []}})};
    },
  });
  run('notice=()=>{}; navigate=()=>{}');
  await run("startCandidateRun({name:'UOB',domain:'uobgroup.com'})");
  assert.deepEqual(requests, [['/api/runs', 'POST', {company:'UOB',domain:'uobgroup.com',view:'ae'}]]);
});

test('header search skips duplicate API requests when resubmitting an unchanged query', async () => {
  let calls = 0;
  const run = browser({
    AbortController,
    fetch: async () => {
      calls += 1;
      return {ok: true, json: async () => [{name: 'UOB', domain: 'uobgroup.com'}]};
    },
  });
  run("state.view={trace:{run_id:'r1'}}; state.screen='research'; updateHeaderSearchUI=()=>{}; state.headerQuery='UOB'");
  await run('searchHeaderCompanies()');
  assert.equal(calls, 1);
  run('state.headerDropdownOpen = false');
  await run('searchHeaderCompanies()');
  assert.equal(calls, 1);
  assert.equal(run('state.headerDropdownOpen'), true);
});

test('Competitive intel omits contradictory Approach line when devin_position is present', () => {
  const run = browser();
  run(`state.view = {
    trace: {input: {name: 'UOB'}, sources: []},
    evidence: {ai_footprint: {angle: 'complement', devin_position: 'unknown', devin_position_basis: 'Sources mention AI coding tools without clear current assistant use.',
      tools: ['GitHub Copilot'], sources: [{claim: 'Engineers use GitHub Copilot.', url: 'https://example.test/copilot', event_date: '2026-05-01'}]}},
  }`);
  const competitive = run('renderCompetitiveIntel()');
  assert.match(competitive, /Devin position: Unknown\./);
  assert.doesNotMatch(competitive, /Approach: Complement/);
});

test('Research gaps are numbered in order', () => {
  const run = browser();
  run(`state.view={trace:{},company:{what_we_dont_know:['No dated source found for: what they build.','Which engineering team owns the backlog?','What capacity is available?']}};`);
  const html = run('renderResearchGaps()');
  assert.match(html, /<span class="gap-index"[^>]*>1<\/span>No dated source found for: what they build\./);
  assert.match(html, /<span class="gap-index"[^>]*>2<\/span>Which engineering team owns the backlog\?/);
  assert.match(html, /<span class="gap-index"[^>]*>3<\/span>What capacity is available\?/);
  assert.match(html, /plain-list numbered/);
});

test('Competitive intel stays hidden when no tools or sources exist', () => {
  const run = browser();
  run(`state.view = {
    trace: {input: {name: 'UOB'}, sources: []},
    evidence: {ai_footprint: {angle: 'complement', devin_position: 'unknown', devin_position_basis: 'No AI coding tools detected.', tools: [], sources: []}},
  }`);
  assert.equal(run('renderCompetitiveIntel()'), '');
  run(`state.view.evidence.ai_footprint.tools=['Cursor'];`);
  assert.match(run('renderCompetitiveIntel()'), /Competitive intel — AI coding tools/);
});

function withFit(run, rows) {
  run(`state.view={trace:{run_id:'fit-test',research_date:'2026-11-29',facts:[],contacts:[]},
    company:{sections:{}},contacts:{},
    evidence:{cards:[],use_case_fit:${JSON.stringify(rows)}}};`);
}

test('top Devin use cases render the three highest scores without an SVG radar', () => {
  const run = browser();
  withFit(run, [
    {axis:'pr_review',label:'First-pass PR review',score:4,evidence_ids:[],evidence:[]},
    {axis:'backlog_features',label:'Backlog tickets and features',score:4,evidence_ids:['f4'],
     evidence:[{id:'f4',claim:'Jira backlog is growing.',url:'https://acme.example/eng',event_date:'2026-10-01'}]},
    {axis:'test_coverage_qa',label:'Test coverage and QA',score:5,evidence_ids:['f5'],
     evidence:[{id:'f5',claim:'Regression test coverage is falling behind.',url:'https://acme.example/tests',event_date:'2026-10-11'}]},
    {axis:'codebase_documentation',label:'Codebase documentation',score:1,evidence_ids:[],evidence:[]},
    {axis:'vulnerability_tech_debt',label:'Vulnerability and tech-debt fixes',score:3,evidence_ids:[],evidence:[]},
    {axis:'legacy_modernization',label:'Legacy code modernization',score:5,evidence_ids:['f1','f2','f3'],
     evidence:[{id:'f2',claim:'Hiring COBOL developers for the ledger migration.',url:'https://acme.example/jobs',event_date:'2026-11-08'},
               {id:'f1',claim:'Core migration is a multi-year programme.',url:'https://acme.example/annual',event_date:'2026-09-03'},
               {id:'f3',claim:'A third migration detail stays folded out of the compact list.',url:'https://acme.example/third',event_date:'2026-08-01'}]},
  ]);
  const html = run('renderSummarySection()');
  assert.match(html, /Top Devin use cases/);
  assert.doesNotMatch(html, /<svg|fit-chart|Use-case fit radar chart|Use-case fit/);
  assert.equal((html.match(/<details class="fit-row">/g) || []).length,3);
  assert.doesNotMatch(html, /<details class="fit-row" open/);
  const expected = ['Legacy code modernization','Test coverage and QA','Backlog tickets and features'];
  const order = expected.map(labelText => html.indexOf(`<span>${labelText}</span>`));
  assert.deepEqual(order, [...order].sort((a,b) => a-b),'ties keep the canonical axis order after score ordering');
  for (const labelText of expected) assert.ok(html.includes(labelText),labelText);
  for (const excluded of ['First-pass PR review','Vulnerability and tech-debt fixes','Codebase documentation']) {
    assert.ok(!html.includes(excluded),`only the top three render: ${excluded}`);
  }
  assert.match(html, /<span>Legacy code modernization<\/span><span>5 of 5<\/span>/);
  assert.match(html, /Hiring COBOL developers for the ledger migration\./);
  assert.match(html, /Core migration is a multi-year programme\./);
  assert.doesNotMatch(html, /A third migration detail stays folded out of the compact list/);
  const legacyRow = html.split('<span>Legacy code modernization</span>')[1].split('</details>')[0];
  assert.equal((legacyRow.match(/<li>/g) || []).length,2,'compact evidence shows at most two claims per use case');
  assert.match(html, /href="https:\/\/acme\.example\/jobs"/);
  assert.match(html, /Source, 2026-11-08/);
  assert.match(html, /<span>Test coverage and QA<\/span><span>5 of 5<\/span>/);
  assert.match(html, /Regression test coverage is falling behind\./);
});

test('top Devin use cases escape labels and evidence and reject unsafe links', () => {
  const run = browser();
  withFit(run, [
    {axis:'custom_axis',label:'Custom <use>',score:5,evidence_ids:['f1'],
     evidence:[{id:'f1',claim:'Migration with <script>alert(1)</script> inside.',url:'javascript:alert(1)',event_date:'2026-01-01'}]},
  ]);
  const html = run('renderSummarySection()');
  assert.doesNotMatch(html, /<svg|fit-chart|<script>alert|href="javascript:|Custom <use>/);
  assert.match(html, /Custom &lt;use&gt;/);
  assert.match(html, /&lt;script&gt;alert\(1\)&lt;\/script&gt;/);
  assert.match(html, /<span class="">Source, 2026-01-01<\/span>/);
});

test('use-case fit stays empty when the run has no scored fit rows', () => {
  const run = browser();
  run(`state.view={trace:{run_id:'no-fit',facts:[],contacts:[]},company:{sections:{}},evidence:{cards:[]},contacts:{}};`);
  assert.doesNotMatch(run('renderSummarySection()'), /use-case-fit|Top Devin use cases/);
  withFit(run, [
    {axis:'legacy_modernization',label:'Legacy code modernization',score:1,evidence_ids:[],evidence:[]},
    {axis:'test_coverage_qa',label:'Test coverage and QA',score:1,evidence_ids:[],evidence:[]},
  ]);
  assert.doesNotMatch(run('renderSummarySection()'), /use-case-fit|Top Devin use cases/);
});

test('use-case fit falls back to trace rows and hydrates evidence from trace facts', () => {
  const run = browser();
  run(`state.view={trace:{run_id:'trace-fit',facts:[{id:'f1',claim:'The ledger migration is active.',source:'s1',event_date:'2026-10-01'}],
    sources:[{id:'s1',url:'https://acme.example/source'}],contacts:[],
    use_case_fit:[{axis:'legacy_modernization',label:'Legacy code modernization',score:2,evidence_ids:['f1']}]},
    company:{sections:{}},contacts:{},evidence:{cards:[]}};`);
  const html = run('renderSummarySection()');
  assert.match(html, /Legacy code modernization/);
  assert.match(html, /The ledger migration is active\./);
  assert.match(html, /href="https:\/\/acme\.example\/source"/);
});

test('key insight uses the first available pilot and stays hidden without one', () => {
  const run = browser();
  run(`state.view={trace:{},company:{},contacts:{},evidence:{cards:[{id:'empty',signal:'eng_hiring'},{id:'play',signal:'funding',suggested_pilot:'Try the later pilot.'}]}};`);
  assert.match(run('renderKeyInsight()'), /Try the later pilot\./);
  run(`state.view.evidence.cards=[{id:'empty',signal:'eng_hiring'}]`);
  assert.equal(run('renderKeyInsight()'), '');
  assert.doesNotMatch(run('renderResearch()'), /key-insight|No suggested play supplied/);
});

test('the draft page and editor show the top three Why now signals beside the draft', () => {
  const run = browser();
  run(`state.contact='james';state.view={rules:{},sequence:[{contact:'james',channel:'email',touch:1,status:'draft'}],
    trace:{research_date:'2026-11-29',contacts:[{id:'james',name:'James'}],
      drafts:[{id:'draft',contact:'james',touch:1,channel:'email',subject:'Platforms',text:'Hi James.'}]},
    company:{why_now:[
      {trigger:'legacy_migration_hiring',label:'Legacy / migration hiring',text:'UOB is hiring a <platform> lead.',url:'https://uob.example/jobs',event_date:'2026-11-16'},
      {trigger:'ai_investment',label:'AI investment',text:'UOB and FPT signed an MoU.',url:'https://uob.example/fpt',event_date:'2026-05-29'},
      {trigger:'future',text:'A future item is excluded.',url:'https://uob.example/future',event_date:'2027-01-01'},
      {trigger:'undated',text:'An undated item is excluded.',url:'https://uob.example/undated'},
      {trigger:'funding_round',text:'UOB raised new capital.',url:'https://uob.example/funding',event_date:'2026-04-01'},
      {trigger:'leadership_change',text:'A fourth signal stays on the Research page.',url:'https://uob.example/leader',event_date:'2026-03-01'}]}};`);
  const page = run('renderSequence()');
  const [main, aside] = page.split('<aside class="panel draft-why-now"');
  assert.ok(aside, 'The page must place the Why now card after the draft column');
  assert.match(main, /class="sequence-main"/);
  assert.match(main, /data-action="edit-draft"/);
  const items = [...aside.matchAll(/<li>([\s\S]*?)<\/li>/g)].map(match => match[1]);
  assert.equal(items.length, 3);
  assert.match(items[0], /^<span class="gap-index why-now-index" aria-hidden="true">1<\/span><div class="why-now-body"><span class="eyebrow">Legacy \/ migration hiring<\/span><p class="points"><span class="point">UOB is hiring a &lt;platform&gt; lead\.<\/span><\/p>/);
  assert.match(items[0], /href="https:\/\/uob\.example\/jobs"[^>]*>uob\.example · 2026-11-16</);
  assert.match(items[1], /UOB and FPT signed an MoU\./);
  assert.match(items[2], /aria-hidden="true">3<\/span>[\s\S]*<span class="eyebrow">Funding round<\/span><p class="points"><span class="point">UOB raised new capital\./);
  assert.doesNotMatch(aside, /future item|undated item|fourth signal/);

  run('state.editingDraft=draftKey(activeDraft())');
  const [editMain, editAside] = run('renderSequence()').split('<aside class="panel draft-why-now"');
  assert.match(editMain, /class="sequence-main"[\s\S]*<form id="edit-draft-form">[\s\S]*value="Platforms"[\s\S]*data-action="cancel-edit-draft"[\s\S]*<\/form>/);
  assert.doesNotMatch(editMain, /data-action="edit-draft"|data-action="approve-contact"/);
  assert.equal([...editAside.matchAll(/<li>/g)].length, 3);
  run(`state.draftEdit={subject:'Unsaved subject',text:'Unsaved <body>'}`);
  const rerendered = run('renderSequence()');
  assert.match(rerendered, /value="Unsaved subject"[\s\S]*>Unsaved &lt;body&gt;<\/textarea>/);
  run(`stopEditingDraftFor('another-contact')`);
  assert.match(run('renderSequence()'), /Unsaved &lt;body&gt;/);
  run(`stopEditingDraftFor(contactId(activeDraft()) || state.contact)`);
  assert.doesNotMatch(run('renderSequence()'), /edit-draft-form|Unsaved/);
  run(`state.editingDraft=draftKey(activeDraft()); state.draftEdit={text:'Unsaved'}`);
  run(`activeDraft().text='Regenerated copy'`);
  assert.doesNotMatch(run('renderSequence()'), /edit-draft-form|Unsaved/);
  run('state.editingDraft=null; state.draftEdit={}');

  run(`state.view.company={sections:{'Current pressure':[{claim:'Net interest income eased 2%.',url:'https://uob.example/results',event_date:'2026-08-07'}]}}`);
  assert.match(run('renderDraftWhyNow()'), /<div class="why-now-body"><p class="points"><span class="point">Net interest income eased 2%\.<\/span><\/p><a href="https:\/\/uob\.example\/results"/);
  run(`state.view.company={why_now:[]}`);
  assert.match(run('renderDraftWhyNow()'), /No dated trigger events found in the sourced research\./);
});

test('Why now capitalizes bullet openings and preserves the rest of the sourced wording', () => {
  const run = browser();
  const text = 'Ms Gillian Chua, Head of Strategic Alliances, UOB and Mr David Nguyen, CEO of FPT Asia Pacific signed an MoU on 29 May 2026 to advance AI, technology transformation and financial innovation. The MoU covers a joint lab; teams start in 2027.';
  run(`state.view={trace:{run_id:'uob',research_date:'2026-11-29'},company:{why_now:[
    {trigger:'ai_investment',label:'AI investment',text:${JSON.stringify(text)},url:'https://www.uob.com.sg/fpt',event_date:'2026-05-29'},
    {trigger:'legacy_migration_hiring',label:'Legacy / migration hiring',text:'UOB is hiring a lead to modernise its JBoss platforms.',url:'https://uob.example/jobs',event_date:'2026-11-16'}]}};`);
  const points = html => [...html.matchAll(/<span class="point">(.*?)<\/span>/g)].map(match => match[1]);
  for (const html of [run('renderWhyNow()'), run('renderDraftWhyNow()')]) {
    assert.deepEqual(points(html), [
      'Ms Gillian Chua, Head of Strategic Alliances, UOB and Mr David Nguyen, CEO of FPT Asia Pacific signed an MoU on 29 May 2026 to advance AI, technology transformation and financial innovation.',
      'The MoU covers a joint lab;', 'Teams start in 2027.',
      'UOB is hiring a lead to modernise its JBoss platforms.']);
    assert.equal(html.replace(/<[^>]+>/g, '').includes(text.replace('; teams', '; Teams')), true, 'Only the bullet opening changes');
  }
  run('researchClaims=new Map()');
  const research = run('renderWhyNow()');
  assert.match(research, /<span id="research-claim-1" tabindex="-1"><span class="point">Ms Gillian Chua[^<]* to advance AI/);
  assert.match(run(`researchText(${JSON.stringify(text.split('. ')[0] + '.')}, 'detail')`), /See Why now ↗/);
  run('researchClaims=null');
});

test('research normalizes displayed facts, claims and roles while retaining original data', () => {
  const run = browser();
  run(`const note = 'expands APIs! hiring continues.';
    const url = 'https://example.test/CaseSensitive';
    const contact = {id:'lead', name:'iVan Example', title:'group chief information officer', reason:'the deputy cio leads ai adoption'};
    state.view = {trace:{contacts:[contact]}, company:{
      account_details:{industry:{value:'financial services',url}},
      account_overview:{text:note},
      macro_news:[{claim:'regional policy changed.',event_date:'2026-11-01',url}],
      tech_stack:[{name:'iOS',claim:'runs payment workloads.',usage_status:'confirmed_engineering_use',url}]
    }};`);
  const html = run('renderResearch()');
  for (const text of ['Expands APIs!', 'Hiring continues.', 'Financial services', 'Regional policy changed.',
    'Group Chief Information Officer', 'The Deputy CIO leads AI adoption', 'iVan Example', 'iOS', 'Runs payment workloads.']) {
    assert.ok(html.includes(text), text);
  }
  assert.match(html, /href="https:\/\/example.test\/CaseSensitive"/);
  assert.equal(run('state.view.company.account_overview.text'), 'expands APIs! hiring continues.');
  assert.equal(run(`researchProse('"market & liquidity"')`), '&quot;Market &amp; liquidity&quot;');
  assert.equal(run('researchProse("eBay uses iOS.")'), 'eBay uses iOS.');
  assert.equal(run('researchProse("example.test hosts the report.")'), 'example.test hosts the report.');
  assert.equal(run('researchProse("the chief technology officer works with apis.")'), 'The Chief Technology Officer works with APIs.');
  assert.equal(run('researchProse("email cio@example.test or visit https://example.test/?role=cio")'),
    'Email cio@example.test or visit https://example.test/?role=cio');
  assert.equal(run('state.view.trace.contacts[0].title'), 'group chief information officer');
});

test('Why now keeps committed to building in a single bullet', () => {
  const run = browser();
  const text = 'MIT Sloan Management Review reported in 2021 that Piyush Gupta was committed to building as many AI use cases internally as possible.';
  const html = run(`claimPoints(${JSON.stringify(text)})`);
  assert.equal((html.match(/class="point"/g) || []).length, 1);
  assert.match(html, /committed to building/);
});

test('Why now keeps its saved fact link when the cleaned text drops a photo note', () => {
  const run = browser();
  const quote = 'Ms Gillian Chua, UOB (seated right) and Mr David Nguyen, FPT (seated left) signed an MoU on 29 May 2026 to advance AI.';
  run(`state.view={trace:{run_id:'uob',research_date:'2026-11-29',facts:[{id:'f-mou',claim:${JSON.stringify(quote)},url:'https://www.uob.com.sg/fpt',event_date:'2026-05-29'}]},company:{why_now:[
    {trigger:'ai_investment',label:'AI investment',text:'Ms Gillian Chua, UOB and Mr David Nguyen, FPT signed an MoU on 29 May 2026 to advance AI.',claim:${JSON.stringify(quote)},url:'https://www.uob.com.sg/fpt',event_date:'2026-05-29'}]}};`);
  const html = run('renderWhyNow()');
  assert.match(html, /data-fact-id="f-mou"/);
  assert.match(html, /Ms Gillian Chua, UOB and Mr David Nguyen, FPT signed an MoU/);
  assert.doesNotMatch(html, /seated/);
});

test('copying Why now keeps each number, label and bullet on its own line', () => {
  const run = browser();
  run(`const text=value=>({nodeType:3,textContent:value});
    const element=(tagName,className,...childNodes)=>({tagName,classList:{contains:name=>name===className},childNodes});
    const item=element('LI','',element('SPAN','why-now-index',text('1')),element('DIV','why-now-body',
      element('SPAN','eyebrow',text('AI investment')),
      element('P','points',element('SPAN','point',text('UOB signed an MoU on 29 May 2026')),text(' '),element('SPAN','point',text('to advance AI.')))));`);
  assert.equal(run('reportCopyText(item).replace(/[ \\t]*\\n[ \\t]*/g,"\\n")'),
    '1. AI investment\n- UOB signed an MoU on 29 May 2026\n- to advance AI.\n\n\n\n');
});
