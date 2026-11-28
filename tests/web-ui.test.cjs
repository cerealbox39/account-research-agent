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

test('evidence headlines and related signals use the same plain sentences', () => {
  const headlines = {
    legacy_stack_hiring: 'The company is hiring people to work on older systems.',
    named_migration: 'A source names a system involved in a migration or upgrade.',
    missing_role: 'A job posting suggests a need for developer support.',
    dependency_maintenance: 'A public project lists a software dependency that may need updating.',
    eng_hiring: 'The company is hiring engineers.',
    funding: 'A public source reports a funding round.',
    new_tech_eng_leader: 'The company appointed a new technology leader.',
    constructor: 'This item describes another possible buying signal.',
  };
  const run = browser({signals:Object.keys(headlines)});
  run(`state.contact = 'james';
    state.view = {trace:{contacts:[{id:'james',name:'James'}]},contacts:{},
      evidence:{cards:signals.map(signal=>({id:signal,signal,contacts:['james']}))}};`);
  const evidence = run('renderEvidence()');
  const contacts = run('renderContacts()');
  for (const headline of Object.values(headlines)) {
    assert.ok(evidence.includes(`<h3>${headline}</h3>`), headline);
    assert.ok(contacts.includes(`<p>${headline}</p>`), headline);
  }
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
