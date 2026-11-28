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

test('warm follow-up takes precedence over a collapsed cold backup', () => {
  const run = browser();
  run(`state.view = {next_steps:{linh:'follow-up'},sequence: [
    {id:'intro', contact:'linh', status:'sent', collapsed:false},
    {id:'forwardable', contact:'linh', status:'copy_ready', collapsed:false},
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

test('current colleague option uses the shared routing contract key', () => {
  const run = browser();
  run('state.settings = {connectors:{connectors:[{}]}}');
  assert.match(run('renderSettings()'), /<option value="colleague"[^>]*>Current colleague<\/option>/);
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
  assert.equal((details.match(/Unknown/g) || []).length, 2);
  run('state.view.company = {}');
  assert.equal((run('accountDetailsHTML()').match(/Unknown/g) || []).length, 4);
});

test('notepad renders an unsaved draft across comments without leaking it to another run', () => {
  const run = browser();
  run("state.view={notes:[{section:'account',text:'Saved baseline'}]}; state.notesDraft='Saved baseline + UNSAVED suffix'");
  assert.match(run('notepadHTML(true)'), /UNSAVED suffix/);
  assert.match(run('notepadHTML()'), /UNSAVED suffix/);
  run('resetRunState()');
  assert.doesNotMatch(run('notepadHTML(true)'), /UNSAVED suffix/);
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
