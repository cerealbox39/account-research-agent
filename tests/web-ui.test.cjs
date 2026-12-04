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

test('the landing screen offers DBS only in Demo and company search only in Live', () => {
  const run = browser();
  const html = run('state.settings.offline=true; renderStart()');
  assert.match(html, /aria-pressed="true">Demo/);
  assert.doesNotMatch(html, /United Overseas Bank \(UOB\)/);
  assert.doesNotMatch(html, /No keys needed/);
  assert.doesNotMatch(html, /Connect keys/);
  assert.doesNotMatch(html, /data-action="open-uob-demo">Open UOB demo/);
  assert.match(html, /data-action="open-dbs-demo">Open DBS demo/);
  assert.doesNotMatch(html, /id="search-form"/);
  assert.match(html, /data-action="navigate" data-screen="history">Search history/);
  const live = run('state.settings.offline=false; renderStart()');
  assert.match(live, /aria-pressed="true">Live/);
  assert.match(live, /id="search-form"/);
  assert.match(live, /placeholder="Company or website, e.g. DBS"/);
  assert.doesNotMatch(live, /company-search-hint|No keys needed/);
  assert.doesNotMatch(live, /open-uob-demo/);
});

test('Outreach shows sent messages and replies while Drafts holds Gmail confirms', () => {
  const run = browser();
  assert.match(run('renderOutreachHistory()'), /No sent messages or replies/);
  run(`state.view={trace:{input:{name:'UOB'}}};
    state.outreachHistory.entries=[
      {id:'outbound-1',run_id:'current',recipient:'Alice <img>',to:'alice@example.test',channel:'email',touch:1,
        status:'compose_prepared',subject:'Intro & pilot',body:'Hello <script>',prepared_copy:true,replies:[],can_confirm:true},
      {id:'outbound-1',run_id:'previous',recipient:'Ben',channel:'email',touch:2,
        status:'sent',subject:'Follow-up',body:'Hello!',replies:[{tag:'Not now',text:'<b>Next quarter</b>'}],can_reply:true},
      {id:'dry',run_id:'current',recipient:'Test Only',channel:'email',touch:1,status:'dry_run',replies:[]}
    ];`);
  const html = run('renderOutreachHistory()');
  assert.match(html, /Outreach results/);
  assert.doesNotMatch(html, /Test Only|Alice|Gmail compose prepared|confirm-history-sent/);
  const drafts = run('renderOutreachDrafts()');
  assert.match(drafts, /Alice &lt;img&gt;/);
  assert.match(drafts, /Intro &amp; pilot/);
  assert.match(drafts, /Hello &lt;script&gt;/);
  assert.match(drafts, /data-action="confirm-history-sent" data-history-run="current"/);
  assert.match(html, /data-action="log-history-reply" data-history-run="previous"/);
  assert.match(html, /&lt;b&gt;Next quarter&lt;\/b&gt;/);
  assert.doesNotMatch(html, /<script>|<img>|<b>Next quarter/);
  run(`state.outreachHistoryRecipient='Ben'`);
  const filtered = run('renderOutreachHistory()');
  assert.match(filtered, /<h2>Ben<\/h2>/);
  assert.doesNotMatch(filtered, /<h2>Alice/);
});

test('the Drafts heading links to Outreach without a bulk review button', () => {
  const run = browser();
  run(`state.view={trace:{input:{name:'UOB'},contacts:[]}};`);
  const html = run('renderOutreachDrafts()');
  assert.match(html, /class="heading">[\s\S]*class="spacer"><\/div><div class="actions account-heading-actions"><button [^>]*data-screen="outreach"/);
  assert.equal((html.match(/data-screen="outreach"/g) || []).length, 1);
  assert.doesNotMatch(html, /approve-all|Review &amp; approve/);
});

test('filtering by recipient name includes addressless history without assuming its mailbox', () => {
  const run = browser();
  run(`const apiSend = {id:'one',run_id:'previous',recipient:'Avery',channel:'email',touch:1,status:'sent',
    subject:'API message',replies:[]};
    const compose = {...apiSend,id:'two',to:'avery@example.test',status:'sent',subject:'Compose message'};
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
  assert.match(run('accountHeading()'), /<h1[^>]*>United Overseas Bank Limited \(UOB\)<\/h1>/);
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
      business_report:{sections:{news:[row]}},evidence:{cards:[{id:'uob-investment',signal:'funding',why_it_matters:claim,facts:[],suggested_pilot:'Start with a bounded platform pilot.'}]},contacts:{}};`);
  const html = run('renderResearch()');
  assert.equal(html.split('UOB announced an investment in its regional banking platforms.').length - 1,1,'news must refer back to the first home instead of repeating the claim');
  assert.doesNotMatch(html, /id="report-news"/);
  const news = html.split('<h3>News</h3>')[1].split('id="report-ai-overview"')[0];
  assert.match(news, /<p><a [^>]*data-research-fact="research-claim-\d+">See Why now ↗<\/a>/);
  assert.match(news, /newsroom[\s\S]*2026-05-29/);
  assert.match(news, /href="https:\/\/www\.uob\.com\.sg\/newsroom"/);
  assert.equal(html.split('UOB provides banking services across its key markets.').length - 1,1);
  assert.match(html,/See Why now ↗/);
  assert.match(html,/href="#run=uob-offline&amp;screen=research&amp;fact=research-claim-\d+"/);
  const detail = html.split('id="report-detail"')[1].split('id="report-ai-overview"')[0];
  assert.doesNotMatch(detail,/<h4>What they build|<h4>Current pressure|A less obvious angle/);
  for (const [,id] of html.matchAll(/data-research-fact="([^"]+)"/g)) {
    assert.ok(html.includes(`id="${id}"`),id);
  }
  assert.equal(run('renderResearch()'),html,'The ledger must reset between renders');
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

test('Summary sources AI partnerships, product integrations and confirmed engineering use', () => {
  const run = browser();
  run(`state.view={company:{partners:[{name:'FPT',role:'Technology delivery partner',
    claim:'UOB and FPT signed a partnership for generative AI.',url:'https://uob.com.sg/fpt',event_date:'2026-05-29'}],
    tech_stack:[{name:'Gemini',usage_status:'confirmed_engineering_use',url:'https://cloud.google.com/customers/uob'}]},
    ai_overview:{provider_evidence:[{claim:'The developer connector brings account documentation into Claude.',
      url:'https://claude.com/connectors/example'},{claim:'The team is evaluating Devin.',
      url:'https://example.test/evaluation'}]}};`);
  const html = run('renderAIPartners()');
  assert.match(html, /<h3>AI partners<\/h3>/);
  assert.match(html, /<strong>FPT<\/strong> — Sourced partnership/);
  assert.match(html, /<strong>Anthropic \(Claude\)<\/strong> — Product integration/);
  assert.match(html, /<strong>Google Cloud \(Gemini\)<\/strong> — Reported technology use/);
  assert.doesNotMatch(html, /Devin|evaluation/);
  assert.match(html, /href="https:\/\/uob.com.sg\/fpt"[^>]*>UOB · 2026-05-29/);
  run('state.view={}');
  assert.match(run('renderAIPartners()'), /No sourced AI partnerships/);
});

test('partner rows escape names and reject unsafe sources and invalid dates', () => {
  const run = browser();
  run(`state.view={company:{partners:[{name:'Partner <script>',claim:'An AI platform partnership.',
    url:'https://example.test/partnership',event_date:'2026-02-30'},
    {name:'Unsafe',claim:'Bad source.',url:'javascript:alert(1)'},
    {name:'Credentials',claim:'Private source.',url:'https://user:password@example.test'},
    {name:'Protocol relative',claim:'No scheme.',url:'//example.test'}]}};`);
  const html = run('renderAIPartners()');
  assert.match(html,/Partner &lt;script&gt;/);
  assert.doesNotMatch(html,/<script>|Unsafe|Credentials|Protocol relative|password|2026-02-30/);
});

test('the real click handler lets native card Details toggle without re-rendering', async () => {
  const handlers = {};
  const calls = [];
  const run = browser({document:{addEventListener:(type,handler)=>{handlers[type]=handler;}},calls});
  const start = source.indexOf("document.addEventListener('click'");
  run(source.slice(start,source.indexOf("\ndocument.addEventListener(",start + 1)));
  run('work=async name=>calls.push(name)');
  assert.doesNotMatch(run('renderContactCard({id:"uob-contact",name:"UOB contact"})'), /<article[^>]+data-action/);
  const card = {dataset:{action:'send-outreach',id:'uob-contact'}};
  const event = {target:{closest:selector=>selector === 'details' ? {} : null}};
  await handlers.click(event);
  assert.deepEqual(calls,[]);
  await handlers.click({target:{closest:selector=>selector === '[data-action]' ? card : null}});
  assert.deepEqual(calls,['send-outreach']);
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

test('The contact reporting view shows buying-centre contacts and predicted reports with roles', () => {
  const run = browser();
  run(`state.report='detail'; state.view={company:{sections:{}}, trace:{contacts:[
    {id:'lead',name:'Priya Example',title:'Chief Technology Officer'},
    {id:'report',name:'Linh Example',title:'Head of Modernisation',reports_to:'lead',rank:1,include_in_plan:true,role_status:'confirmed'}
  ]},contacts:{buying_centres:{'Executive sponsor':[{id:'lead',name:'Priya Example',title:'Chief Technology Officer'}],
    'Modernisation programme':[{id:'report',name:'Linh Example',title:'Head of Modernisation',reports_to:'lead',role_status:'confirmed'}]},
    direct_reports:{lead:['report'],report:[]}}};`);
  const html = run('renderReportingLines()');
  assert.match(html, /Key Contacts · Who to reach first/);
  assert.doesNotMatch(html, /Buying-centre leads and reporting lines/);
  assert.match(html, /Executive sponsor/);
  assert.match(html, /<h4>Priya Example<\/h4><p class="hierarchy-title">Chief Technology Officer<\/p>/);
  assert.match(html, /Direct reports \(predicted from title hierarchy\):/);
  assert.match(html, /<ul class="report-children"><li><article[\s\S]*<h4>Linh Example<\/h4><p class="hierarchy-title">Head of Modernisation<\/p>/);
  assert.match(html, /Reports to: Priya Example — Chief Technology Officer \(predicted from title hierarchy\)/);
  assert.match(html, /No named direct reports in this research/);
  assert.match(html, /Reach out first/);
  assert.match(html, /<span class="tag ">Confirmed<\/span>/);
  assert.doesNotMatch(run('renderContacts()'), /View minus-one contacts/);
  assert.doesNotMatch(run('renderDetailedReport()'), /Key Contacts/);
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

test('Company Overview has four Tavily lanes and AI Overview uses the shared contact chart', () => {
  const run = browser();
  run(`const item={claim:'Acme published its results.',url:'https://example.test/results',event_date:'2026-10-31'};
    const profileLink='https://imagine.ai/research/acme';
    state.view={trace:{contacts:[{id:'cio',name:'CIO Test',title:'Chief Information Officer',centre:'executive_sponsor',
      role_since:'2026-04',linkedin_url:'https://www.linkedin.com/in/cio-test/'},
      {id:'child',name:'Engineering Test',title:'Engineering Manager',centre:'engineering_platform',
        possible_reports_to:'cio',reason:'Private role notes',linkedin_url:'https://www.linkedin.com/in/engineering-test'}]},
      company:{},contacts:{},business_report:{sections:{financial:[{...item,citations:['https://example.test/filing']}]}},
      ai_overview:{imagine_url:profileLink,
        key_contact_ids:['cio'],next_level_contact_ids:['child'],
        snapshot_metrics:[{label:'Employees',value:'39,892 FTE',context:'Jun 30, 2026',url:'https://example.test/snapshot'}],
        original_sources:[{label:'Annual report',url:'https://example.test/annual'}],
        sections:{intro:[{claim:'Acme develops software. Its teams build <internal> tools.',quote:'Acme develops software.'}],
          deploy:[{...item,claim:'Acme runs an in-house platform.'}],
          org:[{...item,claim:'Group Technology owns the platform.'}],
          answers:[{...item,claim:'How do employees use AI? Answer: Engineers use AI to draft tests.'},
            {...item,claim:'AI-assisted development increased deployment velocity.'}],
          signals:[{...item,url:profileLink+'#signals',source_kind:'Imagine.ai profile',linked_url:item.url}]}},
      report_jobs:[{title:'Platform engineer',url:'https://example.test/jobs/platform-engineer',event_date:'2026-10-20'}],
      report_careers_url:'https://example.test/jobs'};`);
  const html = run('renderResearch()');
  const boundaries = [...html.matchAll(/class="panel report-section" id="report-([^"]+)"/g)].map(match=>match[1]);
  assert.deepEqual(boundaries, ['summary', 'detail', 'ai-overview', 'internal']);
  assert.doesNotMatch(html, /<h3>Introduction<\/h3>/);
  assert.match(run('renderSummarySection()'), /Acme develops software/);
  const detail = run('renderDetailedReport()');
  assert.deepEqual([...detail.matchAll(/<h3[^>]*>([^<]+)<\/h3>/g)].map(match=>match[1]), ['Company','Industry','Financial','News']);
  assert.match(detail, /Acme published its results\.[\s\S]*href="https:\/\/example.test\/results"/);
  assert.match(detail, /href="https:\/\/example.test\/filing"/);
  const overview = run('renderAIOverview()');
  assert.deepEqual([...overview.matchAll(/<h3[^>]*>([^<]+)<\/h3>/g)].map(match=>match[1]), [
    'Snapshot', 'How They Deploy', 'AI Org Map', 'Internal AI Use Cases',
    'Recent Signals', 'Recent Job Postings', 'Tech stack', 'Meeting Pointers']);
  assert.equal((overview.match(/class="snapshot-metric"/g) || []).length, 8);
  assert.match(overview, /39,892 FTE[\s\S]*Jun 30, 2026/);
  assert.match(run('renderResearchMetrics()'), /Employees <strong>39,892 FTE/);
  assert.doesNotMatch(overview, /<h3>Key Contacts|Minus-one contacts/);
  const chart = overview.slice(overview.indexOf('<h3>AI Org Map</h3>'));
  assert.match(chart, /How engineering is organised[\s\S]*Group Technology owns the platform/);
  assert.match(chart, /Reporting lines[\s\S]*CIO Test[\s\S]*class="inferred-line"[\s\S]*<a href="https:\/\/www.linkedin.com\/in\/engineering-test"[^>]*>Engineering Test<\/a>[\s\S]*Engineering Manager/);
  assert.doesNotMatch(chart, /Private role notes|Send outreach/);
  assert.match(overview, /href="https:\/\/www.linkedin.com\/in\/cio-test\/"/);
  assert.match(overview, /href="https:\/\/example.test\/results"/);
  assert.match(overview, /href="https:\/\/example.test\/annual"/);
  assert.match(overview, /href="https:\/\/example.test\/jobs\/platform-engineer"[^>]*>Platform engineer/);
  assert.doesNotMatch(overview, /Browse company careers/);
  assert.match(overview, /<strong>How do employees use AI\?<\/strong><\/p><p>Engineers use AI to draft tests\.<\/p>/);
  assert.match(overview, /<strong>What impact has AI had on delivery\?<\/strong>/);
  assert.match(overview, /Tech stack[\s\S]*Meeting Pointers[\s\S]*Open Questions/);
  assert.match(overview, /class="meeting-pointer-sections">[\s\S]*<details class="meeting-pointer-segment" open><summary>Quick Answers<\/summary>[\s\S]*<details class="meeting-pointer-segment" open><summary>Open Questions<\/summary>/);
});

test('source labels shorten company URLs and inline Markdown citations', () => {
  const run = browser();
  run(`state.view={company:{display_name:'Airwallex'},trace:{input:{domain:'airwallex.com'}}};`);
  const site = 'https://www.airwallex.com/global/newsroom/company-results?trk=article-ssr-frontend-pulse_little-text-block';
  const careers = 'https://careers.airwallex.com/blog/how-airwallex-builds-fintech-ai-agents/';
  const text = `It published results ([airwallex.com](${site})). Find the engineering team at ${careers}.`;
  const display = run(`researchText(${JSON.stringify(text)}, 'detail')`);
  assert.match(display, /<a[^>]*>Airwallex Site<\/a>/);
  assert.match(display, /<a[^>]*>Airwallex Careers<\/a>\./);
  assert.ok(display.includes(`href="${site}"`));
  assert.ok(display.includes(`href="${careers}"`));
  assert.doesNotMatch(display, /\[airwallex\.com\]|>https?:\/\//);
  assert.match(run(`source(${JSON.stringify(careers)}, '2026-10-31')`), />Airwallex Careers · 2026-10-31</);
});

test('Company Overview groups current metrics and separates the four kinds of news', () => {
  const run = browser();
  run(`const row=(claim,event_date)=>({claim,event_date,url:'https://example.test/release'});
    state.view={trace:{},business_report:{sections:{
      company:[
        row('Acme was founded in 2014, is based in Singapore and builds payment tools.'),
        row('Acme helps merchants accept local payment methods.'),
        row('Acme offers business accounts and serves 50,000 merchants.'),
        row('Acme earns fees on transfers and currency conversion.'),
        row('Example Person is CEO and Another Person is CFO.'),
      ],
      industry:[
        row('Acme competes with Example Pay in payments and is close to its valuation.'),
        row('Acme holds a leading market share among regional providers.'),
        row('New regulations are changing adoption across the payments sector.'),
      ],
      financial:[
        row('Acme raised $100 million in a Series F funding round.','2025-03-01'),
        row('Acme raised $320 million in a Series H funding round.','2026-06-25'),
        row('Revenue grew 10% in FY2024.','2026-06-01'),
        row('Revenue grew 24% in FY2025.','2026-04-01'),
        row('Net profit was $80 million in FY2024.','2026-06-01'),
        row('Net profit was $100 million in FY2025.','2026-04-01'),
      ],
      news:[
        row('Acme expanded into Japan.','2026-11-02'),
        row('Acme launched its expense management product.','2026-09-01'),
        row('Acme rolled out its internal AI review tool.','2026-08-01'),
        row('Acme signed a new partnership with Partner Bank.','2026-07-01'),
        row('Acme raised $320 million in a Series H funding round.','2026-06-25'),
      ],
    }}};`);
  const html = run('renderDetailedReport()');
  for (const heading of ['Company at a glance', 'Main value proposition', 'Key products and metrics', 'Business model',
    'Key competitors', 'Market position', 'Industry-wide news',
    'Main leaders', 'Latest funding round', 'Latest revenue growth', 'Other financial metrics', 'Market expansion',
    'Product expansions', 'AI news', 'New or key partnerships']) assert.ok(html.includes(`<h4>${heading}</h4>`), heading);
  assert.match(html, /grew 24% in FY2025/);
  assert.match(html, /Net profit was \$100 million/);
  assert.doesNotMatch(html, /Series F|grew 10%|Net profit was \$80 million/);
  assert.equal((html.match(/Series H funding round/g) || []).length, 1);
});

test('Meeting Pointers turns saved evidence gaps into conversation questions', () => {
  const run = browser();
  const html = run(`renderMeetingPointers({questions:[
    {claim:'No dated source found for: current pressure.'}, {claim:'Who owns release approvals?'},
  ]})`);
  assert.match(html, /Which engineering deadlines or backlogs are putting the most pressure on your team\?/);
  assert.match(html, /Who owns release approvals\?/);
  assert.doesNotMatch(html, /No dated source found for/);
});

test('Summary presents customer examples as bullets and places the approach in the next step', () => {
  const run = browser();
  run(`state.view={trace:{},evidence:{cards:[{id:'pilot',devin_relevance:'weak',suggested_pilot:'If a suitable task comes up, propose a small pilot.'}],
    lookalike_rows:[{name:'Example customer',work_summary:'Migrated a service.',url:'https://example.test/case'}]}};`);
  const similar = run('renderSimilarAccounts()');
  assert.match(similar, /<li class="report-bullet"><strong>[\s\S]*Example customer[\s\S]*Migrated a service\./);
  assert.doesNotMatch(similar, /<table|Recommended approach|If a suitable task|Similarity heuristic/);
  assert.match(run('renderAccountNextStep(null, true)'), /Next step[\s\S]*If a suitable task comes up/);
});

test('AI Overview gives sourced fallback findings and identifies missing coverage', () => {
  const run = browser();
  run(`state.view={ai_overview:{sections:{deploy:[{claim:'A batch job runs at <night>.',
    url:'https://example.test/engineering'}]}},trace:{}};`);
  const html = run('renderAIOverview()');
  assert.match(html, /Based on available account research/);
  assert.match(html, /A batch job runs at &lt;night&gt;/);
  assert.match(html, /href="https:\/\/example.test\/engineering"/);
  assert.match(html, /No sourced findings for this section/);
  assert.doesNotMatch(html, /<night>/);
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
  assert.equal((html.match(/data-action="toggle-report-section"/g) || []).length,4);
  assert.equal((html.match(/data-action="copy-report-section"/g) || []).length,4);
  assert.match(html,/id="report-detail"[\s\S]*aria-expanded="true" aria-controls="report-detail-body"/);
  assert.doesNotMatch(html,/id="report-detail-body" hidden/);
  run(`toggleReportSection('detail')`);
  assert.equal(run(`state.collapsedReportSections.has('detail')`),true);
  assert.equal(storage.get('account-cracker.collapsed-report-sections'),'["detail"]');
  html = run('renderResearch()');
  const detail = html.slice(html.indexOf('id="report-detail"'),html.indexOf('id="report-ai-overview"'));
  assert.match(detail,/data-collapsed="true"/);
  assert.match(detail,/aria-expanded="false" aria-controls="report-detail-body" aria-label="Expand 2\. Company Overview"/);
  assert.match(detail,/id="report-detail-body" hidden/);
  run(`setReportSectionCollapsed('detail',false)`);
  assert.equal(storage.get('account-cracker.collapsed-report-sections'),'[]');
  assert.doesNotMatch(run('renderResearch()'),/id="report-detail-body" hidden/);
});

test('Summary concludes with one Devin task after the top pain points', () => {
  const run = browser();
  run(`state.view={trace:{contacts:[{id:'lead',name:'Engineering Lead',centre:'engineering_platform'}]},company:{},contacts:{},
    ai_overview:{sections:{intro:[{claim:'Acme processes payments.',quote:'Acme processes payments.',
      url:'https://imagine.ai/research/acme',source_kind:'Imagine.ai profile'}]}},
    report_summary:{why_now:[1,2,3,4].map(n=>({reason:'Signal '+n,url:'https://example.test/events'})),
      devin_use_case:{task:'Test the <bounded> ledger module.',url:'https://example.test/build'}},
    evidence:{cards:[]}};`);
  const html = run('renderSummarySection()');
  const headings = ['Next step','Top Devin use case','Why now','Top pain points and signals','Similarity to current clients','AI partners'];
  const titles = [...html.matchAll(/<h[2-4]\b[^>]*>([^<]+)<\/h[2-4]>/g)].map(match => match[1]);
  assert.deepEqual(titles.filter(title => headings.includes(title)), headings);
  assert.ok(html.indexOf('class="detail-card summary-next-step"') < html.indexOf('aria-label="Account summary metrics"'));
  for (const text of ['Acme processes payments.', 'Signal 1', 'Signal 2', 'Signal 3', 'Test the &lt;bounded&gt; ledger module.'])
    assert.ok(html.includes(text), text);
  assert.doesNotMatch(html, /Signal 4|<bounded>|Top Devin use cases|What we don’t know|Competitive intel|Review contacts/);
  assert.match(html, /href="https:\/\/example.test\/build"/);
  assert.match(html, /summary-next-step[\s\S]*data-action="send-outreach" data-id="lead"[^>]*>Draft outreach[\s\S]*Test the &lt;bounded&gt; ledger module\./);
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
  const header = {classList:{contains:()=>true},querySelector:()=>({innerText:'2. Company Overview'})};
  const body = {classList:{contains:()=>false},innerText:'2026-05-01\nA sourced announcement.\nexample.test'};
  const urls = ['https://example.test/news?year=2026&view=full','https://example.test/news?year=2026&view=full',
    'https://example.test/results','javascript:alert(1)','https://user:pass@example.test/private'];
  const run = browser({document:{querySelector:selector=>selector === '#report-detail' ? {children:[header,body],
    querySelectorAll:()=>urls.map(url=>({getAttribute:()=>url}))} : null},
    copyResult:text=>{copied=text}});
  run('copyText=async text=>copyResult(text)');
  await run('copyReportSection("detail")');
  assert.equal(copied,'2. Company Overview\n\n2026-05-01\nA sourced announcement.\nexample.test\n\nSources:\nhttps://example.test/news?year=2026&view=full\nhttps://example.test/results');
  copied=null;
  await run('copyReportSection("missing")');
  assert.equal(copied,null);
});

test('copying Company Overview expands claim references without repeating prose on screen', async () => {
  let copied;
  const original = {textContent:'See Why now ↗',dataset:{researchFact:'research-claim-1'},classList:{contains:()=>false}};
  const section = {children:[original],querySelectorAll:()=>[]};
  const run = browser({document:{querySelector:()=>section,getElementById:()=>({textContent:'UOB announced its regional platform programme.'})},
    copyResult:text=>{copied=text;}});
  run('copyText=async text=>copyResult(text)');
  await run('copyReportSection("detail")');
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
  assert.equal(run('selected().length'), 2);
  assert.match(html, /data-action="deprioritise-contact" data-id="maya"/);
  assert.doesNotMatch(html, /data-action="send-outreach" data-id="maya"/);
  assert.doesNotMatch(html, /<span class="tag ">Connector<\/span>/);
  assert.equal(run('state.view.contacts.buying_centres.Connectors.length'),1);
  assert.equal(run('state.view.contacts.buying_centres["Engineering / platform"].length'),1);
  run('state.view.trace.contacts[1].include_in_plan=false; state.view.contacts.buying_centres.Connectors[0].include_in_plan=false');
  assert.equal(run('selected().length'), 1);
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
  assert.doesNotMatch(html, /build-bar|Build outreach plan|No named direct reports in this research|Open drafts/);
  assert.ok(html.indexOf('id="missing-roles"') > html.lastIndexOf('class="contact-card contact-row"'));
  const first = html.indexOf('data-action="rank-contact" data-id="first"');
  const second = html.indexOf('data-action="rank-contact" data-id="second"');
  const third = html.indexOf('data-action="rank-contact" data-id="third"');
  assert.ok(first >= 0 && first < second && second < third);
  assert.match(html, /data-id="first" aria-label="Change reach-out rank for First, currently 1">1<\/button>/);
  assert.match(html, /<div class="contact-name"><button class="contact-rank"[^>]*>1<\/button><h3><a [^>]*>First<\/a><\/h3>/);
  assert.doesNotMatch(html, /class="eyebrow">(?:Executive sponsor|Modernisation programme)</);
  assert.match(html, /<details class="contact-card-details contact-direct-reports"><summary>Direct reports \(2\)<\/summary>[\s\S]*Third &lt;rep&gt; — Lead &amp; engineer/);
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

test('contact details omit draft previews and sequence controls for buyers and connectors', () => {
  const run = browser();
  run(`state.view={trace:{contacts:[], drafts:[{contact:'buyer',recipient:'Eugene',text:'Saved opener'}]}}`);
  for (const [id, centre] of [['buyer', 'executive_sponsor'], ['connector', 'connector']]) {
    const html = run(`renderContactCard({id:'${id}',centre:'${centre}',name:'Eugene'})`);
    assert.doesNotMatch(html, /Suggested opener|Saved opener|Cold outreach|No person-specific connector path|Open sequence/);
    if (id === 'buyer') assert.match(html, /data-action="send-outreach"/);
  }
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
  assert.match(run('renderOutreachDrafts()'), /Introduction for Linh\.[\s\S]*Day 1 · Email[\s\S]*data-action="open-contact" data-id="maya" >Open/);
  await run('enterApproval()');
  assert.deepEqual(JSON.parse(calls[0]),{contact_ids:['linh','maya']});
  run('state.view.trace.contacts[0].include_in_plan=false');
  await run('enterApproval()');
  assert.deepEqual(JSON.parse(calls[1]),{contact_ids:['maya']});
  run('state.view.next_steps={};');
  assert.equal(run('nextStep("maya")'),null);
  assert.equal(run('JSON.stringify(approvalContactIDs())'),'["maya"]');
  run('state.view.contacts.buying_centres.Connectors[0].linked_intro=null;');
  const html = run('renderOutreachDrafts()');
  assert.match(html, /No open introduction is available for this connector/);
  assert.match(html, /No linked intro ready[\s\S]*data-id="maya" disabled/);
  assert.equal(run('JSON.stringify(approvalContactIDs())'),'["maya"]');
});

test('annual revenue is sourced, escaped and explicit about estimates and missing dates', () => {
  const run = browser();
  run(`state.view={company:{annual_revenue:{value:1840000000,display:'S$1.84 billion',currency:'SGD',period:'FY2026',
    url:'https://example.test/results',event_date:'2026-10-12',recency:'current',estimated:false}}};`);
  const metrics = run('renderResearchMetrics()');
  assert.match(metrics, /Annual revenue <strong>S\$1.84B/);
  run("Object.assign(state.view.company.annual_revenue,{value:1056000000,currency:'USD'})");
  assert.equal(run('annualRevenueMetricText()'), 'US$1.06B');
  run("Object.assign(state.view.company.annual_revenue,{value:1840000000,currency:'SGD'})");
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
  assert.doesNotMatch(run('renderContacts()'), /data-action="rerun-research"/);
  assert.match(run('renderResearch()'), /data-action="rerun-research"/);

  run(`state.view.company.route_display={category:'warm_intro',label:'Warm intro',detail:'via Cognizant'};`);
  assert.match(run(`accountHeading({showRoute:true})`),/Route:<\/strong> Warm intro · via Cognizant/);

  run(`state.view.company.route_display={category:'cold',label:'Cold outreach',detail:''};`);
  assert.match(run(`accountHeading({showRoute:true})`),/Route:<\/strong> Cold outreach/);

  run('delete state.view.company.route_display');
  assert.match(run(`accountHeading({showRoute:true})`),/Route:<\/strong> Cold outreach/);
});

test('Summary uses slim sizing cards and Company Overview awaits Tavily on older runs', () => {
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
  assert.match(metrics, /<div class="metric"><div class="eyebrow">Company size<\/div><div class="metric-facts"><p>Employees <strong>12,000<\/strong><\/p><p>Annual revenue <strong>US\$500M<\/strong><\/p><\/div><\/div>\s*<div class="metric metric-industry"><div class="eyebrow">Industry<\/div><strong>Unknown<\/strong>/);
  for (const text of ['The company is hiring engineering staff','Recent funding may support new priorities','Comparable &lt;bank&gt;']) assert.ok(metrics.includes(text), text);
  assert.doesNotMatch(metrics, /Similarity heuristic|1 top · 1 mid/);
  assert.doesNotMatch(metrics, /<a\s|href=|Engineers|Series|Large deal band|8 points|inputs known/i);
  const detail = run('renderDetailedReport()');
  assert.match(detail, /Re-run in Live mode to generate the Tavily report/);
  assert.doesNotMatch(detail, /Deal band inputs/);
  const html = run('renderSummarySection()');
  for (const text of ['They build &lt;payments&gt;.','A named &lt;capacity&gt; gap.','Try a &lt;pilot&gt;.']) {
    assert.ok(html.includes(text), text);
  }
  assert.match(html, /href="https:\/\/example.test\/news"[^>]*[\s\S]*2026-05-29/);
  assert.match(html, /data-fact-id="f1"/);
  assert.doesNotMatch(html, /<payments>|<pilot>|<capacity>|<bank>/);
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

test('Contacts includes centre counts, safe sourced cards, and collapsed details', () => {
  const run = browser();
  run(`const lead={id:'a',name:'Lead <script>',title:'CTO',rank:1,role_status:'confirmed',include_in_plan:true,
    profile_url:'https://example.test/lead',reason:'Owns the <team>.',likely_cares:['Platform reliability']};
    const child={id:'b',name:'Child',title:'Head of platform',rank:2,role_status:'predicted',reports_to:'a'};
    state.contact='a'; state.view={trace:{contacts:[lead,child]},contacts:{buying_centres:{
      'Executive sponsor':[lead],'Engineering / platform':[child],'Modernisation programme':[],
      'Security / risk (supporting)':[]},direct_reports:{a:['b'],b:[]},missing_roles:['Security lead']}};`);
  const html = run('renderContacts()');
  for (const title of ['All contacts <span>2','Executive sponsor <span>1','Security / risk (supporting) <span>None',
    'Why this person','What they likely care about','Platform reliability',
    'Child — Head of platform','currently 1">1</button>','Relationship: Not supplied','Channel: Not supplied',
    'Last touch: Not supplied by CRM','Email: not enriched','Lead &lt;script&gt;']) {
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

test('Contacts show Predicted or Verified separately from Potential sponsor', () => {
  const run = browser();
  run(`state.view={trace:{contacts:[]}};`);
  const tags = contact => [...run(`renderContactCard(${JSON.stringify(contact)})`)
    .matchAll(/<span class="tag [^"]*">([^<]+)<\/span>/g)].map(match=>match[1]);
  const sponsor={id:'sponsor',name:'Sponsor',centre:'executive_sponsor',buyer_role:'economic_buyer',relationship:'current_user'};
  assert.deepEqual(tags({...sponsor,role_status:'predicted'}), ['Potential sponsor']);
  assert.deepEqual(tags({...sponsor,role_status:'confirmed'}), ['Potential sponsor', 'Verified']);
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
  assert.doesNotMatch(html, /data-action="send-outreach"/);
  assert.equal(run('selected().length'), 0);
  await click('restore-contact');
  assert.deepEqual(JSON.parse(JSON.stringify(calls)), ['reason focus','reset','button focus','reason focus',
    ['deprioritise-contact',{contact_id:'a',reason:'Revisit <next> quarter.'}],
    ['restore-contact',{contact_id:'a'}]]);
});

test('contact cards offer outreach directly without proposing a separate plan action', () => {
  const run = browser();
  run(`state.view={trace:{contacts:[{id:'a',name:'Added contact',include_in_plan:false}]}};`);
  const card = run("renderContactCard(person('a'))");
  assert.match(card, /data-action="send-outreach"/);
  assert.doesNotMatch(card, /Add to plan|include-contact/);
});

test('Send outreach drafts for just the contact and opens a saved LinkedIn draft on repeat', async () => {
  const calls = [], handlers = {};
  const run = browser({calls,document:{addEventListener:(type,handler)=>{handlers[type]=handler;}, querySelector:()=>null}});
  const start = source.indexOf("document.addEventListener('click'");
  run(source.slice(start,source.indexOf("document.addEventListener('submit'",start)));
  run(`work=async (_name,callback)=>callback(); notice=()=>{};
    state.view={trace:{run_id:'r1',contacts:[{id:'a',name:'Lead'}],drafts:[]},sequence:[]};
    const linkedin={id:'first',contact:'a',touch:1,channel:'linkedin'};
    action=async (name,data,refresh)=>calls.push([name,data,refresh]);
    api=async path=>{
      calls.push([path]);
      return {...state.view,trace:{...trace(),drafts:[linkedin]},sequence:[{...linkedin,status:'draft'}]};
    };
    navigate=(screen,id)=>calls.push([screen,id,state.channel]);`);
  const click = () => handlers.click({target:{closest:selector=>selector === '[data-action]' ? {
    dataset:{action:'send-outreach',id:'a'}
  } : null}});
  await click();
  await click();
  run("state.view.stale_openers={a:'first'}");
  await click();
  assert.deepEqual(JSON.parse(JSON.stringify(calls)), [
    ['regenerate',{contact_id:'a',only_if_missing:true},false],['/api/runs/r1'],
    ['sequence','a','linkedin'],['sequence','a','linkedin'],
    ['regenerate',{contact_id:'a',only_if_missing:true},false],['/api/runs/r1'],['sequence','a','linkedin']
  ]);
});

test('Contacts opens saved buyer drafts and reviews saved connector drafts without replacing them', async () => {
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
  await click('send-outreach');
  assert.equal(run('state.screen'), 'sequence');
  assert.equal(dialog.open, false);
  assert.equal(run('state.touch'), 4);
  assert.deepEqual(calls, []);
  await click('message-connector','c');
  assert.equal(run('state.screen'), 'sequence');
  assert.equal(dialog.open, true);
  assert.equal(run('state.review.draft.id'), 'warm');
  assert.equal(calls[0].touch, 1);
  assert.deepEqual({...calls[0].recipient_emails}, {c:'connector@example.test'});
  assert.equal(run("draftsFor('a').find(row=>row.id==='cold').text"), 'Saved edit');
  assert.match(dialog.innerHTML, /data-recipient="c" value="connector@example\.test"/);
  await run("intro.channel='whatsapp'; calls.length=0;");
  await assert.rejects(click('message-connector','c'), /No open introduction/);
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
  assert.doesNotMatch(run('renderOutreachDrafts()'), /Account &lt;owner&gt;|Head &amp; Lead/);
  assert.doesNotMatch(html+matched, /<owner>|<test>|<Tran>/);
});

test('customer examples appear as prose in Summary and are absent from internal CRM', () => {
  const run = browser();
  run(`state.view={trace:{},company:{},evidence:{lookalike_rows:[{name:'Example <bank>',url:'https://example.test/customer',
    work_summary:'Scoped a <pilot>.',work_date:'2026-05-12',mock_label:'Mock fixture'}],
    cards:[{suggested_pilot:'Try a <test>.'}]}};`);
  const html = run('renderSimilarAccounts()');
  assert.match(html, /<strong><a href="https:\/\/example.test\/customer"[^>]*>Example &lt;bank&gt;<\/a>/);
  assert.match(html, /Scoped a &lt;pilot&gt;\./);
  assert.match(html, /<time[^>]*datetime="2026-05-12">/);
  assert.match(html, /Includes demo fixture data — verify before use\./);
  assert.doesNotMatch(run('renderInternalInfo()'), /Similar customer examples|Example &lt;bank&gt;/);
  assert.match(run('renderAccountNextStep(null, true)'), /Try a &lt;test&gt;\./);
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
  assert.doesNotMatch(html, /Similar customer examples/);
});

test('technology bullets link names to public sources and retain lifecycle references', () => {
  const run = browser();
  run(`state.view={trace:{},company:{tech_stack:[{name:'Java <8>',claim:'A page mentions Java <8>.',
    url:'https://example.test/engineering',event_date:'2026-05-12',lifecycle:{claim:'Premier support ended.',
    url:'https://endoflife.date/oracle-jdk',event_date:'2022-03-01'}},{name:'COBOL',claim:'An undated mention.',
    url:'javascript:alert(1)',event_date:null,lifecycle:null}]}};`);
  const html = run('renderTechStack()');
  assert.match(html, /<ul[^>]*><li><a href="https:\/\/example.test\/engineering"[^>]*>Java &lt;8&gt;<\/a>/);
  assert.match(html, /href="https:\/\/endoflife.date\/oracle-jdk"[^>]*>Lifecycle reference<\/a>/);
  assert.match(html, /<li><span[^>]*>COBOL<\/span><\/li>/);
  assert.doesNotMatch(html, /<table|Undated public mention/);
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
  assert.doesNotMatch(run('renderOutreachDrafts()'), /Reply pending\./);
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
    '2026-08-12','Migration &lt;milestones&gt;','Connector &lt;one&gt; → Linh',
    '<h4>Connector &lt;one&gt; can connect us</h4>','Cleared by Core for an introduction.',
    'Private touch detail.','Follow-up sent.']) assert.ok(html.includes(text), text);
  assert.doesNotMatch(html, /Saved &lt;opener&gt;|Connector-only email\.|planning suggestions|From the current saved draft|<opener>|<milestones>|<one>/);
  assert.doesNotMatch(run('renderOutreachDrafts()'), /Private touch detail\./);
});

test('LinkedIn follow-ups open the actual recipient’s profile, never the underlying buyer’s', () => {
  const run = browser();
  run(`state.contact='linh';state.touch=2;state.channel='linkedin';state.view={trace:{contacts:[
    {id:'linh',name:'Linh',profile_url:'https://www.linkedin.com/in/linh'},
    {id:'maya',name:'Maya',centre:'connector',profile_url:'https://www.linkedin.com/in/maya'}],
    drafts:[{id:'followup',contact:'linh',touch:2,channel:'linkedin',recipient:'Maya',text:'A connector follow-up.'}]},
    sequence:[{id:'followup',contact:'linh',touch:2,channel:'linkedin',status:'scheduled',day:3}],rules:{}};`);
  assert.ok(run('renderSequence()').includes('href="https://www.linkedin.com/in/maya"'));
  assert.doesNotMatch(run('renderSequence()'), /href="https:\/\/www.linkedin.com\/in\/linh"/);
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

test('outreach separates a mutual acquaintance introduction from the contact’s direct message', () => {
  const run = browser();
  run(`state.contact='target'; state.touch=1; state.channel='email'; state.view={company:{display_name:'Acme'}, trace:{
    contacts:[{id:'target',name:'Dana Test',title:'CTO',linkedin_url:'https://www.linkedin.com/in/dana-test'}],
    drafts:[{id:'intro', contact:'target', route:'warm_intro', kind:'intro_note', touch:1,channel:'email',
        recipient:'Morgan',text:'Existing warm message.'},
      {id:'direct',contact:'target',route:'direct',kind:'first_email',touch:2,channel:'email',
        recipient:'Dana Test',text:'Direct message to Dana.'}]}};`);
  run("state.outreachPath='introduction'; state.introductionNames.target='Morgan';state.view.introduction_templates={'Personal Connection':'Hi [Connector], would you be comfortable introducing me to [Contact] at [Company]?','Cognition Partner':'Hi [Connector], could we work through our Cognition partnership to reach [Contact]?'}");
  const intro = run('renderSequence()');
  assert.match(intro, /Find existing warm connections to introduce us on LinkedIn/);
  assert.match(intro, /href="https:\/\/www.linkedin.com\/in\/dana-test"[^>]*>Dana Test on LinkedIn/);
  assert.match(intro, /Hi Morgan,[\s\S]*introducing me to Dana Test at Acme/);
  assert.doesNotMatch(intro, /Direct message to Dana/);
  run("state.introductionKinds.target='Cognition Partner'");
  assert.match(run('renderSequence()'), /Hi Morgan, could we work through our Cognition partnership to reach Dana Test/);
  run("state.outreachPath='direct'");
  assert.match(run('renderSequence()'), /Direct message to Dana/);
  assert.doesNotMatch(run('renderSequence()'), /Existing warm message|Mutual acquaintance/);
});

test('Useful Information and report bullets sort dated findings newest first', () => {
  const run = browser();
  run(`const old = {claim:'Older pain point', reason:'Older reason', event_date:'2026-08-01', url:'https://example.test/older'};
    const recent = {claim:'Newest pain point', reason:'Newest reason', event_date:'2026-11-30', url:'https://example.test/recent'};
    const undated = {claim:'Undated pain point', url:'https://example.test/undated'};
    state.view = {report_summary:{why_now:[old,recent],pain_points:[old,undated,recent]}};
  `);
  const html = run("renderUsefulInformation({id:'exec'})");
  assert.match(html, /Useful Information[\s\S]*Why now[\s\S]*Newest reason[\s\S]*Older reason/);
  assert.match(html, /Top pain points and signals[\s\S]*Newest pain point[\s\S]*Older pain point[\s\S]*Undated pain point/);
  assert.match(run("reportBullets([undated,old,recent],'detailed-news')"), /Newest pain point[\s\S]*Older pain point[\s\S]*Undated pain point/);
  assert.equal(run("state.view.report_summary.pain_points[0].claim"), 'Older pain point');
});

test('warm connector follow-ups cannot be mistaken for an opener to the target', () => {
  const run=browser();
  run(`state.view={trace:{contacts:[{id:'target',name:'Target',title:'CTO'},{id:'via',name:'Connector',title:'Advisor',centre:'connector',linked_intro:{draft_id:'intro',target_contact_id:'target'}}],drafts:[
    {id:'intro',contact:'target',recipient:'Connector',kind:'intro_note',text:'Dear connector, intro please.',touch:1},
    {contact:'target',recipient:'Connector',kind:'linkedin_note',text:'Connector-only follow-up.',touch:2}]}};`);
  const target=run('renderContactCard(person("target"))');
  assert.doesNotMatch(target,/No saved opener supplied/);
  assert.doesNotMatch(target,/Connector-only follow-up|Dear connector/);
  assert.doesNotMatch(run('renderContactCard(person("via"))'),/Dear connector, intro please/);
});

test('report navigation scrolls and focuses the selected heading instead of hiding sections', () => {
  const calls = [];
  const heading = {focus:options=>calls.push(['focus',options]),tabIndex:null};
  const target = {scrollIntoView:options=>calls.push(['scroll',options]),querySelector:()=>heading};
  let expected = '#report-detail';
  const run = browser({CSS:{escape:value=>value},document:{querySelector:selector=>{
    assert.equal(selector, expected); return target;
  }}});
  run('render=()=>{}; showReportSection("detail")');
  assert.equal(run('state.report'), 'detail');
  assert.equal(heading.tabIndex, -1);
  assert.equal(calls[0][0], 'scroll');
  assert.equal(calls[1][0], 'focus');
  expected = '#report-ai-overview';
  calls.length = 0;
  run(`state.collapsedReportSections = new Set(['detail','ai-overview']);
    updateReportSectionCollapse = () => {}; showReportSection('ai-overview')`);
  assert.deepEqual([...run('state.collapsedReportSections')], ['detail']);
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
  assert.doesNotMatch(run('renderHistory()'), /No search history yet/);
  fail = false;
  await run('loadRunHistory()');
  assert.match(run('renderHistory()'), /No search history yet/);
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
  assert.deepEqual(requests, ['/api/runs','/api/tracked-accounts']);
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
  assert.deepEqual(requests, [{path:'/api/runs/saved',method:'GET'}, {path:'/api/tracked-accounts',method:'GET'}]);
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
  assert.match(run('renderOutreachDrafts()'), /Light-touch opener/);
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
  assert.doesNotMatch(run('renderOutreachDrafts()'), /Private &lt;note&gt;/);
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
  const html = run('renderOutreachDrafts()');
  assert.match(html, /<span class="tag amber">Similarity heuristic<\/span>/);
  assert.doesNotMatch(html, /Similarity heuristic only|not evidence of a relationship with this account/);
  assert.match(html, /href="https:\/\/cognition.com\/blog\/singapore"/);
  assert.match(html, /OCBC &lt;bank&gt;/);
  assert.match(html, /Shared industry &amp; region/);
  assert.match(html, /Strong similarity/);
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
  assert.match(html, /Example · Undated/);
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
  assert.match(html, />MAS · 2024-05-10 · Stale/);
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
  assert.match(html, /Example · 2024-11-12 · Stale/);
  assert.doesNotMatch(html, /data-fact-id/);

  run(`state.view.trace.sources.push({id:'s2', url:archived.url});
    state.view.trace.facts.push(
      {id:'same-url', source:'s2', claim:archived.claim, event_date:'2026-11-12'},
      {id:'same-date', source:'s1', claim:archived.claim, event_date:archived.event_date},
      {id:'stale-job', source:'s2', claim:archived.claim, event_date:archived.event_date}
    );`);
  html = run("summaryClaimHTML(archived, 'inactive-evidence')");
  assert.match(html, /Example · 2024-11-12 · Stale/);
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
    assert.match(html, /<\/p><div><a [^>]*class="source"[^>]*>Example · Undated<\/a><\/div>/);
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

test('UOB Contacts keeps published partners that are outside the AI partners summary', () => {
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
    assert.match(html, /<summary>Published partnerships<\/summary>/);
    assert.doesNotMatch(html, /No public sources|Partner evidence is not available/);
    if (partner_evidence[0]?.status === 'possible-unconfirmed') assert.match(html,/Another partner/);
    assert.match(html,/FPT[\s\S]*OurCrowd/);
    const report = run('renderAIPartners()');
    assert.match(report,/id="report-partners" tabindex="-1"/);
    assert.doesNotMatch(report,/FPT|OurCrowd/);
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
  run(`state.settings = {key_status:{TAVILY_API_KEY:{present:true,source:'env'},OPENROUTER_API_KEY:{present:true,source:'local'}}};`);
  const html = run('renderSettings()');
  assert.match(html, /Tavily API key/);
  assert.match(html, /OpenAI API key \(primary model\)/);
  assert.match(html, /Set in environment/);
  assert.match(html, /Saved on this computer/);
  assert.match(html, /name="TAVILY_API_KEY" type="password"[^>]+disabled/);
  assert.match(html, /No replacement is saved here/);
  assert.doesNotMatch(html, /type="password"[^>]*\bvalue=/);
  assert.doesNotMatch(html, /Gemini|Exa API key|SerpAPI/);
  assert.ok(html.includes("API keys are required for Live mode to power research analysis and outreach drafts."));
  assert.match(html, /<h1>API Keys<\/h1>/);
  assert.doesNotMatch(html, /start-live-research|draft-preferences-form/);
});

test('unreadable provider settings leave the offline start screen available without fake missing statuses', () => {
  const run = browser();
  run(`state.settings = {provider_error:'Saved provider settings could not be read.',offline:true};`);
  assert.match(run('renderStart()'), /open-dbs-demo/);
  const html = run('renderProviderSettings()');
  assert.match(html, /role="alert"/);
  assert.match(html, /Saved provider settings could not be read/);
  assert.match(html, /DBS demo is available/);
  assert.doesNotMatch(html, /type="password"|Not added/);
  run('state.settings.offline = false');
  const liveHTML = run('renderProviderSettings()');
  assert.match(liveHTML, /DBS demo is available/);
});

test('first-run setup is optional and disappears once both required keys are present', () => {
  const run = browser();
  assert.match(run('renderStart()'), /page to submit your keys for a live run/);
  assert.match(run('renderStart()'), /href="#screen=settings">API Keys/);
  assert.match(run('renderStart()'), /id="search-form"/);
  run(`state.settings.key_status = {TAVILY_API_KEY:{present:true,source:'local'},OPENROUTER_API_KEY:{present:true,source:'env'}};`);
  assert.doesNotMatch(run('renderStart()'), /Add keys for live research/);
});

test('provider form posts only new active credentials', () => {
  const run = browser();
  assert.equal(run(`JSON.stringify(providerKeys(new Map([
    ['TAVILY_API_KEY','test-key'],['EXA_API_KEY','hidden-key'],['OPENAI_MODEL','legacy-model']
  ])))`), '{"TAVILY_API_KEY":"test-key"}');
  assert.doesNotMatch(run('renderProviderSettings()'), /name="OPENAI_MODEL"/);
  assert.doesNotMatch(run('renderProviderSettings()'), /name="SERPAPI_API_KEY"/);
});

test('all dynamic choice labels are capitalized without changing stored values', () => {
  const run = browser();
  run(`state.settings = {drafts:{tone:'conversational',length:'short'}};`);
  const html = run('renderFeedback()');
  for (const option of html.matchAll(/<option[^>]*>([^<]+)<\/option>/g)) {
    assert.equal(option[1][0], option[1][0].toUpperCase());
  }
  assert.doesNotMatch(html, /Day 1 email and LinkedIn · Day 4 email · Day 7 email/);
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
  assert.doesNotMatch(run('renderSequence()'), /id="regenerate-form"/);
  run(`state.view.sequence=[{id:'first',contact:'james',touch:1,channel:'email',status:'blocked'}]`);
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
  assert.equal(await run("send({category:'research',kind:'wrong',text:'',source_url:'https://uob.com.sg'})"),'Sent to the GTM Engineer inbox.');
  assert.equal(run('state.feedbackExcerpt'),null);
  await run("send({category:'research',kind:'missing',text:'Add the announcement'})");
  assert.match(await run("send({category:'bug',text:'Layout issue',tags:['Wrong person']})"),/Sent to the GTM Engineer inbox/);
  await assert.rejects(run("send({category:'bug',text:'  '})"),/Enter your feedback/);
  assert.deepEqual(calls,[
    ['feedback',{contact_id:'uob-contact',tags:['Too long'],text:''}],
    ['research-feedback',{quote:'UOB claim',section:'why now',fact_id:'uob-claim',kind:'wrong',text:'',source_url:'https://uob.com.sg'}],
    ['research-feedback',{section:'General research',kind:'missing',text:'Add the announcement'}],
    ['bug-feedback',{text:'Layout issue'}]
  ]);
});

test('GTM Engineer shows fictional rows only in empty, unfiltered panels', () => {
  const run = browser();
  const render = () => run('renderGtmEngineer()');
  const fresh = render();
  assert.match(fresh, /Request inbox<\/h2>.*Examples/);
  assert.match(fresh, /The cited announcement names the former CIO/);
  assert.match(fresh, /harbour\.example/);
  assert.match(fresh, /0 of 0 finished Live runs completed/);
  assert.match(fresh, /0 need review/);
  assert.doesNotMatch(fresh, /data-action="open-run"|href="#screen=feedback/);

  run("state.gtmDashboard.runs.push({run_id:'r1',account:'real',company:'Real account',mode:'live',status:'success'})");
  assert.match(render(), /former CIO/);
  assert.doesNotMatch(render(), /harbour\.example/);
  run("state.gtmAccount='real'");
  assert.match(render(), /No feedback requests for this view/);
  run("state.gtmAccount=''; state.gtmDashboard.runs=[]; state.gtmLoading=true");
  assert.doesNotMatch(render(), /Meridian Bank/);
  run("state.gtmLoading=false; state.gtmError='Offline'");
  assert.doesNotMatch(render(), /Meridian Bank/);
});

test('GTM Engineer filters feedback and calculates success among finished live runs', () => {
  const run = browser();
  run(`state.gtmDashboard={
    runs:[
      {run_id:'acme-one',account:'acme.test',company:'Acme',mode:'live',status:'success'},
      {run_id:'acme-two',account:'acme.test',company:'Acme',mode:'live',status:'partial'},
      {run_id:'other',account:'other.test',company:'Other',mode:'live',status:'failed'},
      {run_id:'demo',account:'uob.com.sg',company:'UOB',mode:'offline',status:'success'},
      {run_id:'work',account:'acme.test',company:'Acme',mode:'live',status:'unfinished'},
    ],
    requests:[{run_id:'acme-one',account:'acme.test',company:'Acme',category:'research',text:'Clarify <pilot>'},
      {run_id:'other',account:'other.test',company:'Other',category:'bug',text:'Page error'}],
  };`);
  let html = run('renderGtmEngineer()');
  assert.match(html, /Live research success rate<\/div><strong>33%/);
  assert.match(html, /1 of 3 finished Live runs completed/);
  assert.match(html, /Clarify &lt;pilot&gt;/);
  assert.match(html, /#screen=feedback&amp;run=acme-one/);
  assert.match(html, /data-action="open-run" data-id="demo"/);
  html = run("state.gtmAccount='acme.test'; renderGtmEngineer()");
  assert.match(html, /Live research success rate<\/div><strong>50%/);
  assert.doesNotMatch(html, /Page error|data-id="demo"/);
});

test('Snapshot fills missing AI platforms and models from sourced partner evidence', () => {
  const run = browser();
  run(`state.view={company:{account_details:{industry:{value:'Fintech',url:'https://example.test/about'}},
    annual_revenue:{value:1000000000,display:'US$1 billion',currency:'USD',period:'Annual',url:'https://example.test/results'}},
    ai_overview:{provider_evidence:[
      {claim:'The company uses Gemini on Vertex AI to write tests.',url:'https://cloud.google.com/customers/example'},
      {claim:'The company offers a connector in Claude.',url:'https://claude.com/connectors/example'}
    ]}};`);
  const undisclosed = run("renderReportSnapshot([{label:'Employees',value:'Not disclosed',badge:'est.'}])");
  assert.match(undisclosed, /<dd class="snapshot-value">Not disclosed<\/dd>/);
  const saved = run("renderReportSnapshot([{label:'AI/ML headcount',value:'Not disclosedest.'}])");
  assert.match(saved, /<dd class="snapshot-value">Not disclosed<\/dd>/);
  const snapshot = run("renderReportSnapshot([{label:'Platform',value:'No sourced value'}])");
  assert.match(snapshot, /<dt>Platform<\/dt>\s*<dd[^>]*>Claude connector, Vertex AI/);
  assert.match(snapshot, /<dt>Models<\/dt>\s*<dd[^>]*>Claude, Gemini/);
  assert.doesNotMatch(snapshot, /href=/);
  const existing = run("renderReportSnapshot([{label:'Models',value:'Documented internal model'}])");
  assert.match(existing, /<dt>Models<\/dt>\s*<dd[^>]*>Documented internal model/);
  assert.match(run('renderResearchMetrics()'), /class="metric metric-industry"><div class="eyebrow">Industry<\/div><strong>Fintech/);
  assert.doesNotMatch(run('annualRevenueMetricText()'), /for Annual/i);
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

for (const mode of ['offline', 'live']) test('Review step prepares and confirms a single Gmail handoff in ' + mode, async () => {
  const handlers = {};
  const calls = [];
  const tab = {location:{replace:url=>calls.push({name:'navigate-gmail',url})},close:()=>assert.fail('Closed the Gmail tab')};
  const elements = {
    '#dialog': {},
    '#dialog-title': {},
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
  run('trace().mode=' + JSON.stringify(mode) + '; trace().run_id="review-run"');
  await click('approve-contact');
  assert.equal(run('state.screen'), 'sequence');
  assert.equal(calls[0].title, 'Step 1 · Mei Tan');
  const html = calls[0].html;
  assert.match(html, /data-recipient="mei"[\s\S]*Subject[\s\S]*Original[\s\S]*Draft copy[\s\S]*Send email/);
  assert.doesNotMatch(html, /Wei Lim|id="later"/);
  assert.doesNotMatch(html, /id="human-approval"/);
  assert.doesNotMatch(html, /Edit in Gmail/);
  assert.equal(run('canSend()'), true);
  run("state.recipients.mei='not-an-email'");
  assert.equal(run('canSend()'), false);
  run("state.recipients.mei='mei@uob.example'");
  assert.equal(run('canSend()'), true);
  assert.doesNotMatch(html, /name="subject"|contenteditable|format-draft/);
  await click('send');
  const refreshed = calls.filter(call => call.html).at(-1).html;
  assert.match(refreshed, /Mark as sent/);
  assert.match(refreshed, /Send email/);
  assert.doesNotMatch(refreshed, /gmail-handoff/);
  assert.equal(run('state.review.composeOutcome'), 'prepared');
  assert.equal(tab.opener, null);
  assert.deepEqual(calls.find(call=>call.name==='open-tab'), {name:'open-tab',url:'about:blank',target:'_blank'});
  assert.equal(calls.find(call=>call.name==='navigate-gmail').url, 'https://mail.google.com/mail/?view=cm&fs=1&to=mei%40uob.example&su=Edited');
  assert.equal(run('canSend()'), true);
  assert.deepEqual(calls.filter(call=>call.name).map(call=>call.name), ['checks','open-tab','send','navigate-gmail','checks']);
  for (const {data} of calls.filter(call=>['checks','send'].includes(call.name))) {
    assert.deepEqual(Array.from(data.contact_ids), ['mei']);
    assert.equal(data.touch, 1);
    assert.equal(data.prefer_email, true);
  }

  run(`notice=message=>{throw new Error(message)};state.review=null;
    state.view.sequence=[{...draft,status:'sent'}];
    state.view.pending_gmail_compose_ids=['prepared'];
    trace().outcomes=[{id:'prepared',contact:'mei',touch:1,channel:'email',status:'sent',
      to:'mei@uob.example',compose_url:'https://mail.google.com/mail/'}];`);
  await click('retry-gmail');
  assert.deepEqual(calls.filter(call=>call.name).slice(-5).map(call=>call.name),
    ['open-tab','checks','send','navigate-gmail','checks']);

  const submit = source.indexOf("document.addEventListener('submit'");
  run(source.slice(submit, source.indexOf("\ndocument.addEventListener(", submit + 1)));
  run(`globalThis.FormData = class {};
    state.review.run='stale-run';
    closeDialog=()=>{state.review=null;};notice=()=>{};
    updateOutreachHistory=async (id,outcome,data)=>calls.push({name:'confirm',id,outcome,...data});`);
  const form = {id:'confirm-review-sent',querySelector:()=>null};
  await handlers.submit({target:form,preventDefault(){}});
  assert.equal(calls.at(-1).name, 'checks');
  run("state.review.run='review-run'");
  await handlers.submit({target:form,preventDefault(){}});
  assert.deepEqual({...calls.at(-1)}, {name:'confirm',id:'review-run',outcome:'prepared',operation:'confirm'});
  assert.equal(run('state.review'), null);
});

test('reopening an unconfirmed email returns to review and reruns pre-send checks', async () => {
  const handlers = {};
  const dialog = {
    open:false,
    showModal(){this.open = true;},
    close(){this.open = false; handlers.close();},
    classList:{contains:()=>false},
    addEventListener:(type,handler)=>{handlers[type]=handler;},
  };
  const elements = {'#dialog':dialog,'#dialog-title':{},'#review-draft':{},'#dialog-notice':{}};
  const run = browser({document:{
    addEventListener:(type,handler)=>{handlers[type]=handler;},
    querySelector:selector=>elements[selector],
  }});
  run(source.match(/^\$\('#dialog'\)\.addEventListener\('close',[\s\S]*?^\}\);/m)[0]);
  run(`render=()=>{}; navigate=(screen,contact)=>{state.screen=screen;state.contact=contact;};
    const draft={id:'email',contact:'mei',touch:2,channel:'email',kind:'first_email',facts_used:['f_private_test']};
    const step={...draft,day:4,status:'draft'};
    const url='https://mail.google.com/mail/?view=cm&fs=1&to=mei%40uob.example';
    state.screen='contacts';
    state.view={trace:{run_id:'uob',contacts:[{id:'mei',name:'Mei Tan'}],
      drafts:[{id:'earlier',contact:'mei',touch:1,channel:'email',kind:'first_email'},draft],outcomes:[]},
      sequence:[{id:'earlier',contact:'mei',touch:1,channel:'email',day:1,status:'sent'},step]};
    let requests=0;
    action=async ()=>{requests++; return [];};`);
  await run("openContactOutreach('mei')");
  await run("openReviewDialog('mei',2)");
  run('closeDialog()');
  assert.equal(run('state.screen'), 'sequence');
  await run("openReviewDialog('mei',2)");
  assert.match(run('renderSequence()'), /<summary>Customise Draft<\/summary>[\s\S]*Regenerate with choices/);
  run(`step.status='sent';
    state.view.pending_gmail_compose_ids=['prepared'];
    trace().outcomes.push({id:'prepared',contact:'mei',touch:2,channel:'email',status:'sent',send_mode:'gmail_compose',compose_url:url,to:'mei@uob.example'},
      {contact:'other',touch:2,channel:'email',status:'sent',send_mode:'gmail_compose',compose_url:url+'&su=Other'});
    showReviewResult(state.review,{compose:[{id:'email',to:'mei@uob.example',url}]});
    closeDialog();`);
  assert.equal(run('state.screen'), 'sequence');
  assert.equal(run('state.contact'), 'mei');
  assert.equal(run('state.review'), null);
  const html = run('renderSequence()');
  assert.doesNotMatch(html, /regenerate-contact|Regenerate with choices/);
  assert.doesNotMatch(html, /Rules version|f_private_test/);
  assert.match(html, /data-action="approve-contact" *>Review step 2/);
  assert.match(html, /Gmail draft ready/);
  assert.match(html, /data-action="retry-gmail">Send email/);
  assert.doesNotMatch(html, /disabled title="Delivered drafts are read-only"/);
  assert.doesNotMatch(html, /Open in Gmail ↗/);
  assert.match(html, /use Review to mark it as sent/);
  assert.doesNotMatch(html, /su=Other/);
  assert.doesNotMatch(run("state.touch=1; renderSequence()"), /Open in Gmail ↗/);
  run('state.touch=2; requests=0;');
  await run("openReviewDialog('mei',2)");
  assert.equal(run('state.review.result'), undefined);
  assert.equal(run('requests'), 1);
  assert.match(elements['#dialog'].innerHTML, /Send email/);
  run('closeDialog(); state.view.pending_gmail_compose_ids=[];');
  const confirmed = run('renderSequence()');
  assert.match(confirmed, /data-action="approve-contact" disabled>Review step 2/);
  assert.doesNotMatch(confirmed, /Open in Gmail ↗|Gmail draft ready/);
  run("state.view.pending_gmail_compose_ids=['prepared'];");
  for (const status of ['replied', 'bounced', 'opened']) {
    const closed = run(`state.touch=2; step.status=${JSON.stringify(status)}; renderSequence()`);
    assert.doesNotMatch(closed, /Open in Gmail ↗|use Review to mark it as sent/, status);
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
  assert.match(calls[0].html, /Wei Lim"[^>]*data-recipient="wei"[^>]*value="wei@uob.example"/);
  assert.doesNotMatch(calls[0].html, /data-recipient="mei"/);
  assert.deepEqual({...calls[1].data.recipient_emails}, {wei:'wei@uob.example'});
  assert.equal(calls[1].data.touch, 2);
  run(`state.view.trace.drafts[1].channel='whatsapp';`);
  await assert.rejects(run('window.openReviewDialog("mei",2,{via:"wei"})'), /No open introduction/);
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
  for (const view of ['renderApprove()']) {
    run('state.checks=null');
    assert.match(run(view), /Recipient-specific message: Checking…/);
    run(`state.checks=[{id:'sourced_claims',result:'pass'},{id:'verified_numbers',result:'pass'},
      {id:'swap_the_name',result:'pass',detail:'Tailored to payments platform migration'}];`);
    const passed = run(view);
    assert.match(passed, /Recipient-specific message: Tailored to payments platform migration/);
    assert.match(passed, /class="tag green">Passed<\/span>/);
    assert.match(passed, /1 passed · 0 to look over/);
    run(`state.checks[0]={id:'sourced_claims',result:'fail',detail:'Missing or unsupported claims'};`);
    assert.match(run(view), /class="tag amber">Look over<\/span>/);
    run(`state.checks=[{id:'swap_the_name',result:'warn',detail:'No account-specific detail found'}];`);
    assert.match(run(view), /Recipient-specific message: No account-specific detail found/);
    assert.match(run(view), /class="tag amber">Review personalisation<\/span>/);
    run(`state.checks.push({id:'sourced_claims',result:'pass',detail:'Claims mapped to verified sources'},
      {id:'domain_match',result:'fail',detail:'The recipient’s email domain differs from dbs.com'});`);
    assert.match(run(view), /Every claim has a source: Claims mapped to verified sources/);
    assert.match(run(view), /Company and email domain: The recipient’s email domain differs from dbs.com/);
    assert.match(run(view), /class="tag amber">Check email domain<\/span>/);
    assert.doesNotMatch(run(view), /Generic sentences to review/);
  }
  assert.match(run('reviewDialogHTML(review)'), /Review · Right person and company/);
  assert.match(run('reviewDialogHTML(review)'), /differs from dbs.com/);
  run("state.checks=[{id:'sourced_claims',result:'pass'}]");
  assert.match(run('reviewDialogHTML(review)'), /✓ Claims and facts sourced/);
  assert.match(run('approvalChecksHTML([], false, true)'), /Recipient-specific message: Unavailable/);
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
  assert.match(html, /Recipient-specific message: Tailored to payments platform migration/);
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

test('key instructions show links for the visible providers', () => {
  const run = browser();
  run(`state.settings = {connectors:{connectors:[{}]},key_status:{}};`);
  const closed = run('renderSettings()');
  assert.match(closed, /How to get your keys/);
  assert.doesNotMatch(closed, /app\.tavily\.com/);
  run(`state.keyInstructionsOpen = true;`);
  const open = run('renderSettings()');
  for (const snippet of [
    'href="https://app.tavily.com/"',
    'href="https://openrouter.ai/keys"',
    'href="https://platform.openai.com/api-keys"',
    'Tavily API key',
    'OpenAI API key',
  ]) assert.ok(open.includes(snippet), snippet);
});

test('rejected candidates are read-only while pending ones remain actionable', () => {
  const run = browser();
  run(`state.view = {rules:{rules:[],candidates:[{id:'rc_demo',status:'rejected',text:'Be brief.'}]}}`);
  assert.doesNotMatch(run('renderFeedback()'), /data-action="(?:approve-rule|edit-rule|delete-rule)"/);
  run("state.view.rules.candidates[0].status = 'pending'");
  assert.match(run('renderFeedback()'), /data-action="approve-rule"/);
});

test('Feedback places pending suggestions beside feedback and groups active rules in one editor', () => {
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
  const html = run('renderFeedback()');
  assert.match(html, /Review suggested rules[\s\S]*Pending rule/);
  assert.match(html, /<details class="panel active-rules"><summary>Active rules/);
  assert.doesNotMatch(html, /<h2>Candidate rules|Disabled rule|Rejected rule/);
});

test('Live and Demo render the same collapsed active rules editor, including on a partial run', () => {
  const run = browser();
  run(`state.settings.active_rules = {version:3,rules:[{text:'Use recent sources',enabled:true}]};
    state.view = {trace:{mode:'offline'},rules:state.settings.active_rules}`);
  const section = () => run('renderFeedback()').match(/<details class="panel active-rules">[\s\S]*?<\/details>/)[0];
  const demo = section();
  run("state.view.trace.mode='live'");
  assert.equal(section(), demo);
  run('state.view.rules={rules:[], candidates:[]}');
  assert.equal(section(), demo);
  assert.match(section(), /data-version="3"[\s\S]*One rule per line[\s\S]*Use recent sources[\s\S]*Save rules/);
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

test('only email and LinkedIn can be selected for new outreach', async () => {
  const run = browser({document:{querySelector:()=>null}});
  run("render=()=>{};state.contact='lead';state.view={trace:{contacts:[{id:'lead',name:'Lead'}],drafts:[]}}");
  assert.doesNotMatch(run('renderSequence()'), /WhatsApp|whatsapp/);
  run("action=()=>{throw new Error('Retired channel called')}");
  await run("selectReach('whatsapp')");
  run("state.view.trace.drafts=[{id:'mail',contact:'lead',route:'direct',channel:'email',touch:1,text:'Email body.'},{id:'li',contact:'lead',route:'direct',channel:'linkedin',touch:2,text:'LinkedIn note.'}]");
  run("selectReach('linkedin')");
  assert.match(run('renderSequence()'), /data-method="linkedin"\s+aria-pressed="true"/);
  assert.equal(run('activeDraft().id'), 'li');
  run("selectReach('introduction')");
  assert.match(run('renderSequence()'), /Ask for an introduction/);
  run("selectReach('email')");
  assert.equal(run('activeDraft().id'), 'mail');
});

test('Legacy account figures appear in the Snapshot without source links', () => {
  const run=browser();
  run(`state.view={trace:{input:{name:'UOB'}},contacts:{},company:{account_details:{
    employee_count:{value:30000,url:'https://www.uob.com.sg/employees',event_date:'2026-05-29'}
  }}};`);
  const overview = run('renderAIOverview()');
  assert.match(overview, /<dt>Employees<\/dt>[\s\S]*30,000[\s\S]*2026-05-29/);
  assert.doesNotMatch(overview, /href=/);
  assert.match(run('renderDetailedReport()'), /href="https:\/\/www.uob.com.sg\/employees"/);
  run('state.view.company = {}');
  assert.equal((run('renderAIOverview()').match(/No sourced value/g) || []).length, 8);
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

test('partner claims in the AI Overview are commentable and shared with news', () => {
  const claim='UOB and FPT signed a technology partnership.';
  const run=browser();
  run(`const partner={name:'FPT',role:'Technology partner',claim:${JSON.stringify(claim)},
      url:'https://uob.com.sg/fpt',event_date:'2026-05-29'};
    state.view={trace:{run_id:'uob-notes',research_date:'2026-11-29',contacts:[],facts:[{...partner,id:'uob-partner'}]},
      ai_overview:{sections:{deploy:[partner]}},
      company:{partners:[partner],recent_news:[{...partner,fact_id:'uob-partner'}]},contacts:{},evidence:{}};`);
  const html=run('renderResearch()');
  assert.match(html, /class="report-bullet" data-commentable data-section="ai-deploy" data-fact-id="uob-partner"/);
  assert.equal(html.split(claim).length-1,1);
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
  assert.match(run('renderHeaderSearchResults()'), /No matching company domains/);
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

test('Summary proposes a bounded Devin pilot from the pain and labels it as a hypothesis', () => {
  const run = browser();
  run(`state.view={trace:{}, report_summary:{why_now:[],devin_use_case:null,
    pain_points:[{claim:'Recurring integration maintenance creates pressure.',url:'https://example.test/engineering'}]},
    evidence:{cards:[]}};`);
  const inferred = run('renderKeyInsight()');
  assert.match(inferred, /Top Devin use case[\s\S]*Hypothesis[\s\S]*Reproduce one recurring integration issue/);
  assert.match(inferred, /https:\/\/example.test\/engineering/);
  run(`state.view.report_summary.pain_points=[]; state.view.evidence.cards=[
    {signal:'named_migration',devin_relevance:'no'}]`);
  assert.match(run('renderSummarySection()'), /Take one recurring maintenance task/);
});

test('Summary reuses a positively rated saved pilot when synthesis has no proposed task', () => {
  const run = browser();
  run(`state.view={trace:{},company:{},contacts:{},evidence:{cards:[
    {id:'empty',signal:'eng_hiring'}, {id:'play',signal:'eng_hiring',devin_relevance:'yes',suggested_pilot:'Try the later pilot.'}]}};`);
  assert.match(run('renderKeyInsight()'), /Try the later pilot\./);
  run(`state.view.evidence.cards=[{id:'empty',signal:'eng_hiring'}]`);
  assert.match(run('renderKeyInsight()'), /one maintenance ticket from the engineering backlog/);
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
  assert.match(items[0], /href="https:\/\/uob\.example\/jobs"[^>]*>UOB · 2026-11-16</);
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
  assert.match(rerendered, /value="Unsaved subject"[\s\S]*>Unsaved &lt;body&gt;<\/div>/);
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
      'UOB is hiring a lead to modernise its JBoss platforms.',
      'Ms Gillian Chua, Head of Strategic Alliances, UOB and Mr David Nguyen, CEO of FPT Asia Pacific signed an MoU on 29 May 2026 to advance AI, technology transformation and financial innovation.',
      'The MoU covers a joint lab;', 'Teams start in 2027.']);
    assert.equal(html.replace(/<[^>]+>/g, '').includes(text.replace('; teams', '; Teams')), true, 'Only the bullet opening changes');
  }
  run('researchClaims=new Map()');
  const research = run('renderWhyNow()');
  assert.match(research, /<span id="research-claim-\d+" tabindex="-1"><span class="point">Ms Gillian Chua[^<]* to advance AI/);
  assert.match(run(`researchText(${JSON.stringify(text.split('. ')[0] + '.')}, 'detail')`), /See Why now ↗/);
  run('researchClaims=null');
});

test('research normalizes displayed facts, claims and roles while retaining original data', () => {
  const run = browser();
  run(`const note = 'expands APIs! hiring continues.';
    const url = 'https://example.test/CaseSensitive';
    const contact = {id:'lead', name:'iVan Example', title:'group chief information officer', reason:'the deputy cio leads ai adoption'};
    state.view = {trace:{contacts:[contact]}, business_report:{sections:{news:[{claim:'regional policy changed.',url}]}}, company:{
      account_details:{industry:{value:'financial services',url}},
      account_overview:{text:note},
      macro_news:[{claim:'regional policy changed.',event_date:'2026-11-01',url}],
      tech_stack:[{name:'iOS',claim:'runs payment workloads.',usage_status:'confirmed_engineering_use',url}]
    }};`);
  const html = run('renderResearch()+renderReportingLines()');
  for (const text of ['Expands APIs!', 'Hiring continues.', 'Industry: financial services', 'Regional policy changed.',
    'Group Chief Information Officer', 'The Deputy CIO leads AI adoption', 'iVan Example', 'iOS']) {
    assert.ok(html.includes(text), text);
  }
  assert.match(html, /href="https:\/\/example.test\/CaseSensitive"/);
  assert.equal(run('state.view.company.account_overview.text'), 'expands APIs! hiring continues.');
  assert.equal(run(`researchProse('"market & liquidity"')`), '&quot;Market &amp; liquidity&quot;');
  assert.equal(run('researchProse("eBay uses iOS.")'), 'eBay uses iOS.');
  assert.equal(run('researchProse("example.test hosts the report.")'), 'example.test hosts the report.');
  assert.equal(run('researchProse("the chief technology officer works with apis.")'), 'The Chief Technology Officer works with APIs.');
  assert.match(run('researchProse("email cio@example.test or visit https://example.test/?role=cio")'),
    /^Email cio@example\.test or visit <a href="https:\/\/example\.test\/\?role=cio"[^>]+>Example<\/a>$/);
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

test('a saved draft outage tells the user how to retry without rerunning research', () => {
  const run = browser();
  run(`state.view={trace:{pipeline_status:{drafts:'OpenAI extraction failed: HTTP 503'}},company:{},contacts:{}};`);
  assert.match(run('renderResearch()'), /Your account research is saved[\s\S]*Draft outreach[\s\S]*on a contact card/);
  assert.match(run('renderOutreachDrafts()'), /Outreach drafts are unavailable/);
  run("state.view.trace.pipeline_status.drafts='complete'");
  assert.doesNotMatch(run('renderResearch()'), /Outreach drafts are unavailable/);
});

test('report cards leave waiting to the research notice and preserve failed section retries', () => {
  const run = browser();
  run(`state.view={trace:{mode:'live',input:{domain:'acme.test'},research_execution:{
    state:'running',sections:{company:'ready',financial:'running',ai_overview:'running'}}},
    business_report:{sections:{company:[{claim:'Acme provides financial services.',url:'https://acme.test/about'}]}}};`);
  const running = run('renderDetailedReport()');
  assert.match(running, /Acme provides financial services/);
  assert.doesNotMatch(running, /Research in progress|notice-spinner/);
  assert.doesNotMatch(running, /Retry Financial/);
  const finished = run(`trace().research_execution.state='complete';
    trace().research_execution.sections.financial='gap'; renderDetailedReport()`);
  assert.match(finished, /data-section-id="financial"[^>]*>Retry Financial/);
  assert.doesNotMatch(finished, /Retry Company/);
});

test('research and section retries apply the report only after the job finishes', async () => {
  for (const section of [null, 'financial']) {
    let resume;
    let polling;
    const waiting = new Promise(resolve => { polling = resolve; });
    const requests = [];
    const run = browser({
      setTimeout: callback => { resume = callback; polling(); },
      document: {querySelector: () => ({})},
      fetch: async path => {
        requests.push(path);
        const running = requests.length === 1;
        return {ok: true, json: async () => ({
          state: running ? 'running' : 'complete', first_result: true,
          view: {trace: {run_id: 'saved', contacts: []}, payload: running ? 'partial' : 'final'},
        })};
      },
    });
    run(`state.screen='research'; state.view={trace:{run_id:'saved',contacts:[]},payload:'old'};
      state.renderCount=0;
      render=()=>{state.renderCount += 1};
      notice=()=>{};
      openResearchView=view=>{state.view=view; render()};`);
    const completed = run(`watchResearch('job', ${JSON.stringify(section ? {run:'saved', section} : {})})`);
    await waiting;
    assert.equal(run('state.view.payload'), 'old');
    assert.equal(run('state.renderCount'), 0);
    resume();
    await completed;
    assert.equal(run('state.view.payload'), 'final');
    assert.equal(run('state.renderCount'), 1);
    assert.deepEqual(requests, Array(2).fill('/api/research-jobs/job?final_only=true'));
  }
});

test('GTM Engineer timing shows provider calls, retries, cache reuse and first findings', () => {
  const run = browser();
  const report = run(`renderResearchTiming({first_result_ms:12500,full_report_ms:42000,stages:{
    detailed_report:{elapsed_ms:28000,calls:{Tavily:5,OpenAI:2},retries:{OpenAI:1},reused_pages:3}}})`);
  assert.match(report, /First findings 12\.5 s · Full report 42\.0 s/);
  assert.match(report, /Company Overview.*28\.0 s/);
  assert.match(report, /Tavily 5, OpenAI 2/);
  assert.match(report, /OpenAI 1<\/td><td>3/);
});

test('Reporting lines and recommendations prioritise engineering contacts', () => {
  const run = browser();
  run(`state.view={trace:{contacts:[
    {id:'c_cio',name:'Engineering Lead',title:'Chief Information Officer',centre:'executive_sponsor',rank:2},
    {id:'c_compliance',name:'Carolyn Renzin',title:'Chief Regulatory and Compliance Officer',centre:'security_risk',rank:1}
  ]},ai_overview:{key_contact_ids:['c_cio','c_compliance']}};`);
  assert.doesNotMatch(run('renderAIOrgMap(state.view.ai_overview, {})'), /Carolyn Renzin/);
  assert.match(run('renderAccountNextStep(null, false)'), /Confirm engineering priority with Engineering Lead/);
});

test('Sales Rep and GTM Engineer share a view switcher and Accounts sits beside Feedback', () => {
  const nodes = new Map();
  const run = browser({document:{querySelector:selector=>{
    if (!nodes.has(selector)) nodes.set(selector,{});
    return nodes.get(selector);
  }}});
  run("state.screen='start'; renderChrome()");
  const landing = nodes.get('#header').innerHTML;
  assert.match(landing, /value="start" selected>Sales Rep/);
  assert.match(landing, /class="tools">[^]*data-screen="accounts"[^<]*>Tracked accounts<\/button><button[^>]*data-screen="feedback"/);
  run("state.screen='gtm-engineer'; renderChrome()");
  assert.match(nodes.get('#header').innerHTML, /value="gtm-engineer" selected>GTM Engineer/);
  run("state.view={trace:{input:{}}}");
  for (const screen of ['research', 'contacts', 'outreach', 'history', 'accounts']) {
    run(`state.screen=${JSON.stringify(screen)}; renderChrome()`);
    assert.doesNotMatch(nodes.get('#header').innerHTML, /id="view-as"/, screen);
  }
});

test('first-touch context shows the exact proof and selected role outside the email body', () => {
  const run = browser();
  run(`state.view = {trace:{drafts:[]}}; state.firstTouchDraft = {
    first_touch:{angle:'Engineering owner',why:'The title suggests ownership of engineering work.'},
    proof:{name:'EBANX',published_metric:'92% Share of merged PRs authored by Devin',url:'https://devin.ai/customers/ebanx'},
    text:'EBANX reports “92% Share of merged PRs authored by Devin” in its Devin case study.'
  };`);
  const details = run('firstTouchContext(state.firstTouchDraft)');
  assert.match(details, /Proof used[\s\S]*EBANX · 92% Share of merged PRs authored by Devin/);
  assert.match(details, /href="https:\/\/devin.ai\/customers\/ebanx"/);
  assert.match(details, /Engineering owner[\s\S]*title suggests ownership/);
  assert.match(run("state.firstTouchDraft.text='Updated without proof'; firstTouchContext(state.firstTouchDraft)"), /No matching case study cited/);
});

test('Gmail only syncs on a connected Sent and replies visit or explicit refresh', async () => {
  const calls = [];
  const run = browser({calls});
  run(`render=()=>{};
    state.view={trace:{run_id:'run'}};
    state.screen='outreach';
    api=async (path, options)=>{
      calls.push([path, options?.method]);
      return {entries:[],reply_tags:[],gmail_sync:{checked:1,imported:1,unmatched:0}};
    };`);
  await run('loadOutreachHistory({sync:true})');
  assert.deepEqual(calls.map(([path,method])=>[path,method]), [
    ['/api/runs/run/gmail-replies','POST'],
  ]);
  assert.doesNotMatch(run('renderOutreachHistory()'), /Gmail reply sync|Connect Gmail|Desktop app OAuth/);
  assert.match(run('renderOutreachHistory()'), /data-action="refresh-outreach-history"/);
  assert.doesNotMatch(run('renderSettings()'), /Gmail reply sync|Reconnect Gmail|Disconnect/);
  calls.length=0;
  await run("state.screen='drafts'; loadOutreachHistory()");
  assert.deepEqual(calls.map(([path])=>path), ['/api/runs/run/outreach-history']);
  calls.length=0;
  await run("state.screen='outreach'; trace().demo_fixture='dbs'; loadOutreachHistory({sync:true})");
  assert.deepEqual(calls.map(([path])=>path), ['/api/runs/run/outreach-history']);
});

test('a Gmail sync error falls back to saved outreach history', async () => {
  const run = browser();
  run(`state.view={trace:{run_id:'run'}}; state.screen='outreach';
    render=()=>{}; api=async path=>{
      if(path.endsWith('/gmail-replies')) throw new Error('Mailbox unavailable');
      return {entries:[{id:'saved'}],reply_tags:[]};
    };`);
  await run('loadOutreachHistory({sync:true})');
  assert.equal(run('state.gmailSyncError'), 'Mailbox unavailable');
  assert.equal(run('state.outreachHistory.entries[0].id'), 'saved');
});

test('History groups runs by account and Accounts exposes the latest report and outreach', () => {
  const run = browser();
  run(`state.runs=[
    {company:'Acme',domain:'acme.example',run_id:'newer',updated_at:'2026-11-30T00:00:00Z'},
    {company:'Acme Co',domain:'www.Acme.example.',run_id:'older'},
    {company:'Another bank',domain:'other.example',run_id:'other'}
  ];
  state.trackedAccounts={'acme.example':{name:'Acme',domain:'acme.example',run_id:'older'}};
  state.historyQuery='acme co';`);
  const history = run('renderHistory()');
  assert.match(history, /Search saved companies/);
  assert.match(history, /<h2>Acme<\/h2>[\s\S]*Untrack account[\s\S]*data-id="newer"[\s\S]*data-id="older"/);
  assert.doesNotMatch(history, /Another bank|New research/);
  assert.match(history, /<details data-history-company="acme.example">/);
  assert.match(history, /Clear search history for Acme/);
  assert.match(history, />Clear all<\/button>/);
  run("state.expandedHistoryCompanies.add('acme.example'); state.historyQuery=''");
  const collapsed = run('renderHistory()');
  assert.match(collapsed, /<details data-history-company="acme.example" open>/);
  assert.match(collapsed, /<details data-history-company="other.example">/);
  const accounts = run('renderAccounts()');
  assert.match(accounts, /<h1>Tracked accounts<\/h1>/);
  assert.match(accounts, /data-id="newer" data-screen="outreach">Outreach results/);
  assert.doesNotMatch(accounts, /Another bank/);
});

test('Back restores the saved report selection and scroll position', async () => {
  const locations = [];
  const run = browser({location:{hash:'#screen=research&run=saved'},
    window:{scrollTo:(x,y)=>locations.push([x,y])},
    history:{state:{position:{y:420,report:'ai-overview',contactGroup:'group-0'}}}});
  run("state.view={trace:{run_id:'saved'}}; render=()=>{}; loadTrackedAccounts=async()=>{}");
  await run('readRoute()');
  assert.equal(run('state.report'), 'ai-overview');
  assert.deepEqual(locations, [[0,420]]);
});

test('The currency and buying-signal limits apply to the research display', () => {
  const run = browser();
  assert.equal(run("normalizeResearchText('Revenue reached US$1 billion (USD).')"), 'Revenue reached US$1 billion.');
  assert.equal(run("normalizeResearchText('Revenue reached $1 billion (USD).')"), 'Revenue reached $1 billion (USD).');
  run("state.view={evidence:{cards:[{signal:'eng_hiring'},{signal:'ai_investment'},{signal:'funding'}]}}");
  assert.equal((run('buyingSignalSummary()').match(/<li>/g) || []).length, 2);
});

test('saved research compacts repeated profile facts, headcount and embedded snapshot citations', () => {
  const run = browser();
  assert.equal(run("briefSentence('Acme was founded in 2015. Acme operates in financial platform. Acme is headquartered in Melbourne.')"),
    'Acme was founded in 2015, operates a financial platform, and is headquartered in Melbourne.');
  assert.equal(run("compactHeadcount('More than 2,000')"), '2000+');
  assert.equal(run("compactHeadcount('39,892 FTE')"), '39,892 FTE');
  assert.equal(run("snapshotText('Reported in March. ([example.com](https://example.com/article))')"), 'Reported in March.');
});

test('report bullets keep one dated citation per destination and preserve other articles', () => {
  const run = browser();
  const html = run(`reportBullets([{claim:'A finding. ([example.test](https://example.test/jobs/?utm_source=feed))',
    url:'https://example.test/jobs',event_date:'2026-09-19',citations:['https://example.test/jobs','https://example.test/another']}], 'ai-deploy')`);
  assert.equal((html.match(/href=/g) || []).length, 2);
  assert.match(html, /Example · 2026-09-19/);
  assert.match(html, /href="https:\/\/example.test\/another"/);
  assert.doesNotMatch(html, /utm_source|\(\s*\)/);
});

test('citation labels use saved publisher names and readable fallbacks for older reports', () => {
  const run = browser();
  run("state.view={trace:{},report_summary:{publisher_names:{'joinplank.com':'Plank'}}}");
  assert.equal(run("sourceLabel('https://joinplank.com/news')"), 'Plank');
  assert.equal(run("sourceLabel('https://www.forbes.com/article')"), 'Forbes');
});

test('Feedback loads saved writing preferences for all three email days', () => {
  const run = browser();
  run("state.settings={drafts:{tone:'direct',length:'short',language:'vi',subject_mode:'templated',instructions:{3:'Ask about API changes.'}}}");
  const html = run('renderDraftPreferences()');
  assert.match(html, /value="Direct"/);
  assert.match(html, /value="vi" selected/);
  assert.match(html, /value="templated" selected/);
  assert.match(html, /Day 3 email<textarea name="instruction-3"[^>]*>Ask about API changes\./);
  assert.match(html, /Day 7 email<textarea name="instruction-4"/);
});

test('report coverage lint reconciles the model snapshot and cited hierarchy before flagging gaps', () => {
  const run = browser();
  run("state.view={trace:{mode:'live',contacts:[]}}");
  assert.equal(run('lintReportCoverage().length'), 4);
  run(`state.view.ai_overview={imagine_url:'https://imagine.ai/research/dbs',
    snapshot_metrics:[{label:'Models',value:'US and Chinese models',context:'Microsoft Copilot for staff'}],
    reporting_lines:[{person:'Tan Su Shan',role:'CEO',children:[{person:'Eugene Huang',role:'CIO'}]}]}`);
  assert.equal(run('lintReportCoverage().length'), 2);
  const html = run('renderAIOrgMap(state.view.ai_overview,{})');
  assert.match(html, /Tan Su Shan[\s\S]+inferred-line[\s\S]+Eugene Huang/);
  assert.match(html, /linkedin.com\/search\/results\/people\/\?keywords=Eugene%20Huang[^"]*"[^>]*>Eugene Huang<\/a>/);
  assert.match(run('renderAIPartners()'), /Microsoft<\/strong> — Reported technology use/);
  assert.equal(run('trace().contacts.length'), 0);
});

test('saved reporting lines display only named people and compact roles', () => {
  const run = browser();
  const html = run(`state.view={trace:{contacts:[]}};
    renderAIOrgMap({imagine_url:'https://imagine.ai/research/dbs', reporting_lines:[
      {person:'DBS publishes its committee but no full reporting chart. Sameer Gupta',role:'Group Human Resources'},
      {person:'Employees given the agentic credit memo tool', role:'Relationship and credit risk managers; 1,500',
       children:[{person:'Soh Kian Tiong', role:'Risk Management',url:'https://www.linkedin.com/in/example'}]},
      {person:'Some Person', detail:'Read https://example.com for more information.'}
    ]},{})`);
  assert.match(html, /href="https:\/\/www.linkedin.com\/in\/example"[^>]*>Soh Kian Tiong<\/a><\/strong><p>Risk Management<\/p>/);
  assert.doesNotMatch(html, /DBS publishes|Employees given|Some Person|inferred-line| · Profile-reported/);
});

test('the case study opens from the customer name in the result sentence', () => {
  const run = browser();
  const html = run(`draftBody({text:'EBANX (https://devin.ai/customers/ebanx) reports 92%.',
    proof:{name:'EBANX',url:'https://devin.ai/customers/ebanx'}})`);
  assert.match(html, /href="https:\/\/devin\.ai\/customers\/ebanx"[^>]*>EBANX<\/a> reports 92%\./);
});

test('draft editor offers to restore a saved original when available', () => {
  const run = browser();
  run("const draft={channel:'email',text:'Edited',original:{text:'Original',subject:'Initial'}}");
  assert.match(run('renderEditDraft(draft)'), /data-action="revert-edit-draft">Revert to original/);
  assert.doesNotMatch(run('delete draft.original; renderEditDraft(draft)'), /revert-edit-draft/);
});

test('formatting part of a link keeps one destination in rich and plain copies', () => {
  const run = browser();
  run(`const runs = [{text:'Read '},{text:'the ',href:'https://example.org/story'},
    {text:'case',href:'https://example.org/story',bold:true,italic:true,underline:true},{text:'.'}]`);
  assert.equal(run('formattedBody(runs,false)'), 'Read the case (https://example.org/story).');
  assert.match(run('formattedBody(runs,true)'), /the <u><em><strong>case<\/strong><\/em><\/u><\/a>\./);
  assert.equal(run("initialEditorBody({},'New text',[])"), 'New text');
});

test('Contacts links the name to a known profile and keeps search available for unmatched people', () => {
  const run = browser();
  run(`state.view={trace:{contacts:[{id:'cam',name:'Cam Smith',title:'Engineering lead',
    linkedin_url:'https://www.linkedin.com/in/cam-example'}]}}`);
  assert.doesNotMatch(run('renderContacts()'), /Open drafts/);
  const html = run('renderContactCard(person("cam"))');
  assert.match(html, /<h3><a href="https:\/\/www.linkedin.com\/in\/cam-example"[^>]*>Cam Smith<\/a><\/h3>/);
  assert.doesNotMatch(html, />LinkedIn profile<|>Search LinkedIn</);
  run("delete state.view.trace.contacts[0].linkedin_url");
  assert.match(run('renderContactCard(person("cam"))'), /<h3><a href="https:\/\/www\.linkedin\.com\/search\/results\/people\/[^"]*"[^>]*aria-label="Search LinkedIn for Cam Smith"[^>]*>Cam Smith<\/a><\/h3>/);
});

test('a pending LinkedIn review withholds Copy only for the affected note', () => {
  const run = browser();
  run("state.view={pending_linkedin_review:['waiting']}");
  assert.equal(run("canCopyDraft({id:'waiting',channel:'linkedin'})"), false);
  assert.equal(run("canCopyDraft({id:'approved',channel:'linkedin'})"), true);
  assert.equal(run("canCopyDraft({id:'email',channel:'email'})"), true);
});

test('clearing a company or all history affects the requested runs even while filtering', async () => {
  const requests = [];
  const run = browser({window:{confirm:()=>true}, requests});
  run(`state.runs = [{run_id:'a',company:'Acme'},{run_id:'b',company:'Beta'}];
    state.historyQuery='Acme';
    state.trackedAccounts={acme:{name:'Acme', run_id:'a'}};
    api = async (_, options) => {
      requests.push(options.data.run_ids.join(','));
      state.runs.forEach(row => { if (options.data.run_ids.includes(row.run_id)) row.history_cleared=true; });
    };
    loadRunHistory = async () => {};`);
  await run("clearHistory('acme')");
  assert.doesNotMatch(run('renderHistoryGroups()'), /open-run/);
  assert.match(run('renderAccounts()'), /Open latest report/);
  await run('clearHistory()');
  assert.deepEqual(requests, ['a','b']);
  assert.match(run('renderHistoryGroups()'), /No search history yet/);
});

test('Demo examples populate account lists and outreach results without delivery controls', () => {
  const run = browser();
  run("state.settings.offline = true; state.view = {trace:{demo_fixture:'dbs',input:{name:'DBS'}}}");
  assert.match(run('renderAccounts()'), /Meridian Bank/);
  assert.match(run('renderHistoryGroups()'), /Harbour Systems/);
  assert.doesNotMatch(run("state.historyQuery='meridian'; renderHistoryGroups()"), /Harbour Systems/);
  const results = run('renderOutreachHistory()');
  assert.match(results, /Jamie Lin/);
  assert.match(results, /show us the test diff/);
  assert.doesNotMatch(results, /data-action="(?:log-history-reply|confirm-history-sent)"/);
  run("state.settings.offline=false; delete state.view.trace.demo_fixture");
  assert.doesNotMatch(run('renderAccounts()+renderHistoryGroups()+renderOutreachHistory()'), /Meridian Bank|Harbour Systems|Jamie Lin/);
});
