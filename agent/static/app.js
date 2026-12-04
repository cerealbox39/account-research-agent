// Local presentation only. Core owns research, routing, persistence and checks.
const $ = (selector, parent = document) => parent.querySelector(selector);
const $$ = (selector, parent = document) => [...parent.querySelectorAll(selector)];
const escape = value => String(value ?? '').replace(/[&<>"']/g, character => ({
  '&': '&amp;',
  '<': '&lt;',
  '>': '&gt;',
  '"': '&quot;',
  "'": '&#39;'
} [character]));
const researchTerms = new Map([
  'Chief Information Officer', 'Chief Technology Officer', 'Chief Executive Officer',
  'Chief Operating Officer', 'Chief Financial Officer', 'Chief Information Security Officer',
  'Chief Digital Officer', 'Chief Data Officer', 'Chief AI Officer', 'Chief Data and AI Officer',
  'Group CIO', 'Group CTO', 'Deputy CIO', 'Deputy CTO',
  'CIO', 'CTO', 'CEO', 'COO', 'CFO', 'CISO', 'CDO',
  'AI', 'GenAI', 'API', 'APIs', 'ARR', 'EBITDA', 'SaaS', 'MLOps',
].map(term => [term.toLowerCase(), term]));

const researchTermPattern = [...researchTerms.keys()]
  .sort((a, b) => b.length - a.length)
  .map(term => term.replaceAll(' ', '\\s+'))
  .join('|');
// Match links, email addresses and inline code before looking for terms in prose.
const researchTermOrLiteral = new RegExp(
  String.raw`\x60[^\x60\n]*\x60|(?:https?://|www\.)[^\s<>]+|[^\s<>@]+@[^\s<>@]+|(?<![\p{L}\p{N}_./@])(?:` +
  researchTermPattern + String.raw`)(?![\p{L}\p{N}_/@]|\.[\p{L}\p{N}])`, 'giu');

const currencyPrefixes = {USD:['US$'], SGD:['S$', 'SG$'], AUD:['A$', 'AU$'], CAD:['C$', 'CA$'],
  HKD:['HK$'], NZD:['NZ$'], GBP:['£'], EUR:['€'], INR:['₹'], JPY:['JP¥'], CNY:['CN¥']};

const prefixedAmount = /([A-Z]{1,3}\$|[£€₹]|[A-Z]{2}¥)\s*[\d,.]+(?:\s+(?:thousand|million|billion|trillion|[MBT]))?\s*\(([A-Z]{3})\)/gi;

function withoutRepeatedCurrency(value) {
  return value.replace(prefixedAmount, (text, symbol, code) =>
    (currencyPrefixes[code.toUpperCase()] || []).some(prefix => prefix.toUpperCase() === symbol.toUpperCase())
      ? text.slice(0, text.lastIndexOf('(')).trimEnd() : text);
}

// Format prose for display while retaining the original source text and identifier casing.
function normalizeResearchText(value) {
  const text = withoutRepeatedCurrency(String(value ?? '').trim()).replace(researchTermOrLiteral,
    match => researchTerms.get(match.toLowerCase().replace(/\s+/g,' ')) ?? match);
  return text.replace(/^((?:\d{4}-\d{2}-\d{2}\s*[—–:]\s*)?[“"‘'«(\[–—-]*\s*)(\p{Ll})([^\s]*)/u,
    (match, prefix, first, rest) => /[\p{Lu}@_\/]|\.\p{L}/u.test(rest) ? match : prefix + first.toLocaleUpperCase() + rest);
}

const inlineSourceLinks = /\[[^\]\n]*\]\((https?:\/\/(?:[^\s<>()]|\([^\s<>()]*\))+)\)|(https?:\/\/[^\s<>()\[\]"']+)/giu;

function researchProse(value) {
  const text = normalizeResearchText(value);
  let result = '', end = 0;
  for (const match of text.matchAll(inlineSourceLinks)) {
    const target = match[1] || match[2].replace(/[.,;:!?]+$/u, '');
    result += escape(text.slice(end, match.index));
    result += safeURL(target) ? link(target, sourceLabel(target), 'source') +
      (match[2] ? escape(match[2].slice(target.length)) : '') : escape(match[0]);
    end = match.index + match[0].length;
  }
  return result + escape(text.slice(end));
}
const capitalize = value => String(value ?? '').replace(/\S/u, character => character.toLocaleUpperCase());
const label = value => capitalize(String(value ?? '').replaceAll('_', ' ').replaceAll('-', ' '));
const evidenceHeadlines = new Map([
  ['legacy_stack_hiring', 'The company is hiring people to work on older systems.'],
  ['named_migration', 'Upcoming or ongoing migration effort'],
  ['missing_role', 'A job posting suggests a need for developer support.'],
  ['dependency_maintenance', 'A public project lists a software dependency that may need updating.'],
  ['eng_hiring', 'The company is hiring engineers.'],
  ['funding', 'A public source reports a funding round.'],
  ['new_tech_eng_leader', 'The company appointed a new technology leader.'],
]);
const evidenceHeadline = signal => evidenceHeadlines.get(signal) ?? 'This item describes another possible buying signal.';
const tag = (text, color = '') => `<span class="tag ${escape(color)}">${escape(text)}</span>`;
const icon =
  '<svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.5" aria-hidden="true"><path d="M4 3.5h12a1 1 0 0 1 1 1v8a1 1 0 0 1-1 1h-6l-4.5 3v-3H4a1 1 0 0 1-1-1v-8a1 1 0 0 1 1-1Z"/></svg>';
const searchIcon =
  '<svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="9" cy="9" r="5.5"/><path d="m13.2 13.2 3.3 3.3"/></svg>';
const noCompanyMatch = 'No matching company domains. Try the full company name or enter its website.';
const collapsedSectionsKey = 'account-cracker.collapsed-report-sections';
function readCollapsedSections() {
  try {
    const rows = JSON.parse(globalThis.localStorage?.getItem(collapsedSectionsKey) || '[]');
    return Array.isArray(rows) ? rows.filter(row => typeof row === 'string') : [];
  } catch {
    return [];
  }
}
function saveCollapsedSections() {
  try {
    globalThis.localStorage?.setItem(collapsedSectionsKey, JSON.stringify([...state.collapsedReportSections]));
  } catch {}
}
const state = {
  view: null,
  settings: {},
  researchWatch: null,
  screen: 'start',
  editingDraft: null,
  draftEdit: {},
  outreachHistory: {entries: [], reply_tags: []},
  outreachHistoryRecipient: '',
  outreachHistoryVersion: 0,
  outreachHistoryLoading: false,
  outreachHistoryError: '',
  gmailSyncError: '',
  report: 'summary',
  contact: null,
  contactGroup: 'all-contacts',
  outreachPath: null,
  introductionNames: {},
  introductionKinds: {},
  touch: null,
  channel: null,
  checks: null,
  approval: {},
  review: null,
  approved: false,
  recipients: {},
  selection: null,
  notesDraft: null,
  interestDraft: null,
  candidates: [],
  runs: [],
  historyLoading: false,
  historyQuery: "",
  expandedHistoryCompanies: new Set(),
  trackedAccounts: null,
  trackedAccountsVersion: 0,
  historyError: '',
  historyVersion: 0,
  gtmDashboard: {runs: [], requests: []},
  gtmAccount: '',
  gtmHistoryCollapsed: false,
  gtmLoading: false,
  gtmError: '',
  query: '',
  searchVersion: 0,
  searchController: null,
  headerQuery: '',
  headerLastQuery: '',
  headerCandidates: [],
  headerSearchOpen: false,
  headerDropdownOpen: false,
  headerSearchStatus: '',
  headerSearchError: '',
  headerSearchVersion: 0,
  headerSearchController: null,
  busy: new Set(),
  panelOrder: [],
  feedbackCategory: 'drafts',
  feedbackExcerpt: null,
  commentsOpen: false,
  collapsedReportSections: new Set(readCollapsedSections()),
};
let noticeTimer;
let searchTimer;
let headerSearchTimer;
let checksTimer;
let checksVersion = 0;
let checksRequest;
let lastHash = '';
let selectionAnchor = null;

function safeURL(value) {
  try {
    const url = new URL(value);
    return ['http:', 'https:'].includes(url.protocol) && !url.username && !url.password ? url.href : null;
  } catch {
    return null;
  }
}

function link(value, text, className = '', ariaLabel = '') {
  const url = safeURL(value);
  if (url && (safeURL(text) || String(text).toLowerCase().replace(/^www\./, '') === new URL(url).hostname.replace(/^www\./, ''))) text = sourceLabel(url);
  const aria = ariaLabel ? ` aria-label="${escape(ariaLabel)}"` : '';
  return url ?
    `<a href="${escape(url)}" target="_blank" rel="noopener noreferrer" class="${escape(className)}"${aria}>${escape(text)}</a>` :
    `<span class="${escape(className)}">${escape(text)}</span>`;
}

function sourceLabel(value) {
  const {hostname, pathname} = new URL(value);
  const domain = (trace().input?.domain || '').toLowerCase().replace(/^www\./, '').replace(/\.$/, '');
  const site = hostname.replace(/^www\./, '');
  if (domain && (site === domain || site.endsWith(`.${domain}`))) {
    const company = state.view?.company;
    const brand = company?.abbreviation || company?.display_name || trace().input?.name || '';
    const shortName = brand && brand.length <= 28 && !/[./]/u.test(brand)
      ? capitalize(brand) : capitalize(domain.split('.')[0]);
    const careers = /^(?:careers?|jobs)\./i.test(site) || /(?:^|\/)(?:careers?|jobs?)(?:[/.]|$)/i.test(pathname);
    return `${shortName} ${careers ? 'Careers' : 'Site'}`;
  }
  if (/(^|\.)linkedin\.com$/i.test(site)) return 'LinkedIn';
  const publisher = state.view?.report_summary?.publisher_names?.[site];
  if (typeof publisher === 'string' && publisher) return publisher;
  const parts = site.split('.');
  const countrySuffix = /^(co|com|net|org|gov|edu)$/.test(parts.at(-2)) && parts.at(-1).length === 2;
  const brand = parts.at(countrySuffix ? -3 : -2) || site;
  if (['uob', 'mas', 'dbs', 'cnbc', 'bbc'].includes(brand)) return brand.toUpperCase();
  return brand.split('-').map(capitalize).join(' ');
}

function source(value, date, recency) {
  const url = safeURL(value);
  const status = recency ? ` · ${label(recency)}` : '';
  return url ? link(url, `${sourceLabel(url)}${date ? ` · ${date}` : ''}${status}`, 'source') : '';
}

function linkedinProfile(value) {
  const url = safeURL(value);
  if (!url) return null;
  const {hostname, pathname} = new URL(url);
  return /(^|\.)linkedin\.com$/.test(hostname) && /^\/(in|pub)\/[^/]+/.test(pathname) ? url : null;
}

function contactLinkedIn(contact) {
  return linkedinProfile(contact?.linkedin_url) || linkedinProfile(contact?.profile_url);
}

function contactProfileLink(contact, nameLabel = false) {
  const profile = contactLinkedIn(contact);
  if (profile) return link(profile, nameLabel ? contact.name : 'LinkedIn profile', nameLabel ? 'contact-profile-name' : 'source', contact.name + ' on LinkedIn');
  const query = [contact.name, trace().input?.name].filter(Boolean).join(' ');
  return link('https://www.linkedin.com/search/results/people/?keywords=' + encodeURIComponent(query), nameLabel ? contact.name : 'Search LinkedIn',
    nameLabel ? 'contact-profile-name' : 'source', nameLabel ? 'Search LinkedIn for ' + query : '');
}

function personSource(value, date) {
  const url = safeURL(value);
  if (!url) return '';
  if (/(^|\.)(linkedin\.com|lnkd\.in)$/.test(new URL(url).hostname) && !linkedinProfile(url)) return '';
  return source(url, date);
}
const trace = () => state.view?.trace || {};
const runID = () => trace().run_id;
const isRepliesPage = screen => ['outreach', 'outreach-history'].includes(screen);
const showsOutreachHistory = screen => isRepliesPage(screen) || screen === 'drafts';
const contacts = () => {
  const annotated = new Map(Object.values(state.view?.contacts?.buying_centres || {}).flat().map(row => [row.id,row]));
  return (trace().contacts || []).map(row => ({...row,...annotated.get(row.id)}));
};
const selected = () => contacts().filter(contact => contact.include_in_plan);
const crmPartner = id => state.view?.company?.crm?.partner_contacts?.find(row => row.id === id);
const person = id => contacts().find(contact => contact.id === id) || crmPartner(id);
const contactId = row => row ? (row.contact ?? row.contact_id) : null;
const contactRank = row => row.reach_out_rank ?? row.rank ?? Infinity;
const orderedContacts = () => contacts().sort((a, b) => contactRank(a) - contactRank(b));
const evidence = () => state.view?.evidence?.cards || trace().evidence || [];
const linkedIntroId = id => person(id)?.linked_intro?.draft_id || state.view?.next_steps?.[id] || null;
const draftsFor = id => {
  const direct = (trace().drafts || []).filter(draft => contactId(draft) === id);
  if (direct.length) return direct.sort((a, b) => a.touch - b.touch);
  const contact = person(id);
  if (contact?.centre !== 'connector') return [];
  const introId = linkedIntroId(id);
  if (!introId) return [];
  return (trace().drafts || []).filter(draft => draft.id === introId).sort((a, b) => a.touch - b.touch);
};
const sequenceFor = id => {
  const direct = (state.view?.sequence || []).filter(step => contactId(step) === id);
  if (direct.length) return direct;
  const contact = person(id);
  if (contact?.centre !== 'connector') return [];
  const ids = new Set([linkedIntroId(id), ...draftsFor(id).map(draft => draft.id)].filter(Boolean));
  return (state.view?.sequence || []).filter(step => ids.has(step.id));
};
const unavailable = name => state.view?.unavailable?.includes(name);
const timestamp = value => value && !Number.isNaN(Date.parse(value)) ? new Date(value).toLocaleString([], {
  dateStyle: 'medium',
  timeStyle: 'short'
}) : 'Timestamp unavailable';

async function api(path, {
  method = 'GET',
  data,
  pdf,
  signal,
  asText = false
} = {}) {
  const response = await fetch(path, {
    method,
    signal,
    credentials: 'same-origin',
    headers: pdf ? {'Content-Type': 'application/pdf'} : data === undefined ? {} : {
      'Content-Type': 'application/json'
    },
    body: pdf || (data === undefined ? undefined : JSON.stringify(data)),
  });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    const detail = Array.isArray(body.detail) ? body.detail.map(item => item.msg).join('; ') : body.detail;
    const error = new Error(response.status === 503 ? 'This action is not available in the shared core yet.' :
      detail || `Request failed (${response.status})`);
    error.runId = body.run_id;
    error.status = response.status;
    throw error;
  }
  return asText ? response.text() : response.json();
}

function notice(message, kind = 'info', persistent = false) {
  clearTimeout(noticeTimer);
  const modalNotice = $('#dialog-notice');
  if ($('#dialog').open && modalNotice) {
    $('#notice').hidden = true;
    modalNotice.textContent = message;
    modalNotice.hidden = false;
    modalNotice.dataset.kind = kind;
    modalNotice.scrollIntoView({
      block: 'nearest'
    });
    return;
  }
  const target = $('#notice');
  target.hidden = false;
  target.dataset.kind = kind;
  target.innerHTML =
    `${kind === 'progress' ? '<span class="notice-spinner" aria-hidden="true"></span>' : ''}<span class="message">${escape(message)}</span><button class="icon" data-action="dismiss-notice" aria-label="Dismiss message">×</button>`;
  if (!persistent) noticeTimer = setTimeout(() => {
    target.hidden = true;
  }, 6500);
}
async function work(key, callback, button) {
  if (state.busy.has(key)) return;
  state.busy.add(key);
  if (button) button.disabled = true;
  try {
    return await callback();
  } catch (error) {
    if (error.name === 'AbortError') return;
    notice(error.message, 'error', true);
    if (error.runId) {
      await loadRun(error.runId).then(loaded => { if (loaded !== false) navigate('research'); }).catch(() => {});
    }
  } finally {
    state.busy.delete(key);
    if (button?.isConnected) button.disabled = false;
    updateSendGate();
  }
}
function resetHeaderSearch() {
  if (typeof clearTimeout === 'function') clearTimeout(headerSearchTimer);
  state.headerSearchController?.abort();
  state.headerSearchController = null;
  state.headerSearchVersion += 1;
  state.headerQuery = '';
  state.headerLastQuery = '';
  state.headerCandidates = [];
  state.headerSearchOpen = false;
  state.headerDropdownOpen = false;
  state.headerSearchStatus = '';
  state.headerSearchError = '';
}
function resetRunState() {
  state.outreachHistory = {entries: [], reply_tags: []};
  state.outreachHistoryRecipient = '';
  state.outreachHistoryVersion += 1;
  state.outreachHistoryLoading = false;
  state.outreachHistoryError = '';
  state.gmailSyncError = '';
  state.approval = {};
  const review = state.review;
  state.review = null;
  if (review && $('#dialog')?.open && $('#review-draft')) closeDialog();
  state.checks = null;
  state.approved = false;
  state.recipients = {};
  state.commentsOpen = false;
  state.contact = null;
  state.contactGroup = 'all-contacts';
  state.outreachPath = null;
  state.introductionNames = {};
  state.introductionKinds = {};
  state.touch = null;
  state.channel = null;
  state.selection = null;
  state.report = 'summary';
  state.notesDraft = null;
  state.interestDraft = null;
  resetHeaderSearch();
}
async function loadRun(id = runID()) {
  const screen = state.screen;
  const currentRun = runID();
  let view = await api(`/api/runs/${encodeURIComponent(id)}`);
  if (view.trace?.research_execution?.state === 'running') {
    notice('Researching the account…', 'progress', true);
    try {
      const job = await waitForResearch(id, () => state.screen === screen && runID() === currentRun);
      if (!job) {
        clearResearchNotice();
        return false;
      }
      view = job.view;
      showResearchResult(job);
    } catch (error) {
      if (error.status !== 404) throw error;
      view.trace.research_execution.state = 'interrupted';
      notice('Research was interrupted. Showing the saved findings.', 'info');
    }
  }
  if (id !== runID()) resetRunState();
  state.view = view;
  if (!person(state.contact)) state.contact = orderedContacts()[0]?.id || null;
}

async function loadRunHistory() {
  const version = ++state.historyVersion;
  state.historyLoading = true;
  state.historyError = '';
  if (accountScreens.includes(state.screen)) render();
  try {
    const runs = await api('/api/runs');
    if (version === state.historyVersion) state.runs = runs;
  } catch (error) {
    if (version === state.historyVersion) state.historyError = error.message;
  } finally {
    if (version === state.historyVersion) {
      state.historyLoading = false;
      if (accountScreens.includes(state.screen)) render();
    }
  }
}

function accountKey(company, domain) {
  return (domain || '').trim().toLowerCase().replace(/\.+$/, '').replace(/^www\./, '') ||
    (company || '').trim().toLowerCase().replace(/\s+/g, ' ');
}

const accountScreens = ['history', 'accounts'];
const standaloneScreens = ['start', 'settings', ...accountScreens, 'feedback', 'gtm-engineer'];

async function loadTrackedAccounts() {
  const version = ++state.trackedAccountsVersion;
  try {
    const accounts = await api('/api/tracked-accounts');
    if (version !== state.trackedAccountsVersion) return;
    state.trackedAccounts = accounts;
  } catch (error) {
    if (state.screen === 'accounts') notice(error.message, 'error');
  }
  if (['accounts', 'history', 'research'].includes(state.screen)) render();
}

async function trackAccount(id, tracked) {
  ++state.trackedAccountsVersion;
  state.trackedAccounts = await api(`/api/runs/${encodeURIComponent(id)}/track-account`, {
    method:'POST', data:{tracked},
  });
  render();
  notice(tracked ? 'Added to Accounts.' : 'Account untracked.');
}

function trackButton(id, key) {
  if (!id || !key) return '';
  const tracked = Object.hasOwn(state.trackedAccounts || {}, key);
  return `<button type="button" data-action="track-account" data-id="${escape(id)}" aria-pressed="${tracked}">${tracked ? 'Untrack account' : 'Track account'}</button>`;
}

function rememberPage() {
  if (!globalThis.history?.replaceState) return;
  const params = new URLSearchParams((window.location?.hash || '').slice(1));
  if (params.has('run') && params.get('run') !== runID()) return;
  history.replaceState?.({...history.state, accountCrackerDepth: history.state?.accountCrackerDepth || 0,
    position: {y: window.scrollY || 0, report: state.report, contactGroup: state.contactGroup,
      touch: state.touch, channel: state.channel, outreachPath: state.outreachPath}}, '');
}

function goBack() {
  if (history.state?.accountCrackerDepth > 0) {
    rememberPage();
    history.back();
  } else if (state.screen !== 'start') {
    history.replaceState(null, '', '#screen=start');
    return readRoute();
  }
}

async function loadGtmEngineer() {
  if (state.gtmLoading) return;
  state.gtmLoading = true;
  state.gtmError = '';
  if (state.screen === 'gtm-engineer') render();
  try {
    state.gtmDashboard = await api('/api/gtm-engineer');
  } catch (error) {
    state.gtmError = error.message;
  } finally {
    state.gtmLoading = false;
    if (state.screen === 'gtm-engineer') render();
  }
}

async function openSavedRun(id, screen = 'research') {
  rememberPage();
  if (await loadRun(id) !== false) navigate(screen);
}
async function action(operation, data = {}, refresh = true) {
  const result = await api(`/api/runs/${encodeURIComponent(runID())}/${operation}`, {
    method: 'POST',
    data: {
      data
    }
  });
  if (refresh) await loadRun();
  return result;
}
async function setting(data) {
  const result = await api('/api/settings', {
    method: 'POST',
    data: {
      data
    }
  });
  state.settings = await api('/api/settings');
  return result;
}

function navigate(screen, contact = state.contact, {feedbackExcerpt = null} = {}) {
  rememberPage();
  if (!state.view && !standaloneScreens.includes(screen)) screen = 'start';
  if (screen !== 'sequence' || screen !== state.screen || contact !== state.contact) state.outreachPath = null;
  state.screen = screen;
  state.contact = contact;
  state.feedbackExcerpt = feedbackExcerpt;
  state.feedbackCategory = feedbackExcerpt ? 'research' : 'drafts';
  if (feedbackExcerpt) window.getSelection()?.removeAllRanges();
  state.selection = null;
  $('#selection-tools').hidden = true;
  const params = new URLSearchParams({
    screen
  });
  if (runID() && !['start', ...accountScreens, 'gtm-engineer'].includes(screen)) params.set('run', runID());
  if (screen === 'sequence' && contact) params.set('contact', contact);
  lastHash = `#${params}`;
  history.pushState({accountCrackerDepth: (history.state?.accountCrackerDepth || 0) + 1}, '', lastHash);
  if (showsOutreachHistory(screen)) void loadOutreachHistory({sync: isRepliesPage(screen)});
  render();
  if (accountScreens.includes(screen)) void loadRunHistory();
  if (accountScreens.includes(screen) || screen === 'research') void loadTrackedAccounts();
  if (screen === 'gtm-engineer') void loadGtmEngineer();
  window.scrollTo(0, 0);
  $('#main').focus({
    preventScroll: true
  });
}

function accountHeading({showRoute = false, showRerun = false, displayName = '', action = ''} = {}) {
  const account = trace().input || {};
  const demoLabel = trace().source_run_id ? 'Saved demo' : (trace().demo_fixture || account.domain?.endsWith('.example')) ? 'Fictional demo' : '';
  const hq = state.view?.company?.account_details?.hq_location?.value;
  const route = state.view?.company?.route_display || {};
  const routeText = [route.label, route.detail].filter(Boolean).join(' · ') || 'Cold outreach';
  return `<div class="heading"><div><h1 data-commentable data-section="account">${escape(displayName || state.view?.company?.display_name || account.name || account.domain || 'Account')}${demoLabel ? `<span class="fictional">${demoLabel}</span>` : ''}</h1><p class="subtitle">${escape(account.domain || 'Domain not resolved')}${showRoute && hq ? ` · ${escape(hq)}` : ''}${showRoute && trace().research_date ? ` · Last run ${escape(trace().research_date)}` : ''}</p></div><div class="spacer"></div>${showRoute ? `<div class="account-route"><p><strong>Route:</strong> ${escape(routeText)}</p>${showRerun ? '<button data-action="rerun-research">Re-run</button>' : ''}${action}</div>` : action && `<div class="actions account-heading-actions">${action}</div>`}</div>`;
}

function accountDetailValue(key, fallback, prefix = '', suffix = '') {
  const detail = state.view?.company?.account_details?.[key];
  const value = detail?.value ?? fallback ?? 'Unknown';
  const text = typeof value === 'number' ? value.toLocaleString('en-US') : value;
  const day = datedDay(detail?.event_date) ? detail.event_date : null;
  return `<span data-commentable data-section="account-details:${escape(key)}">${escape(prefix)}${prefix ? escape(text) : researchProse(text)}${escape(suffix)}${detail?.url ? source(detail.url,day,day ? undefined : 'undated') : ''}</span>`;
}

function renderHeaderSearchResults() {
  if (state.headerSearchStatus === 'loading') {
    return '<div class="header-search-status progress">Finding accounts…</div>';
  }
  if (state.headerSearchStatus === 'error') {
    return `<div class="header-search-status">${escape(state.headerSearchError || 'Search failed.')}</div>`;
  }
  if (state.headerSearchStatus === 'empty') {
    return `<div class="header-search-status">${noCompanyMatch}</div>`;
  }
  return state.headerCandidates.map((candidate, index) =>
    `<button type="button" class="header-search-item" data-action="header-start-run" data-index="${index}"><span><strong>${escape(candidate.display_name || candidate.name)}</strong><span class="sub">${escape(candidate.domain)}</span></span><span class="chevron" aria-hidden="true">↗</span></button>`
  ).join('');
}

function headerSearchDropdownVisible() {
  return Boolean(state.headerDropdownOpen && (state.headerCandidates.length || state.headerSearchStatus));
}

function renderHeaderSearch() {
  if (state.settings.offline || !state.view || ['start', 'history'].includes(state.screen)) return '';
  const visible = headerSearchDropdownVisible();
  const classes = ['header-search'];
  if (state.headerSearchOpen) classes.push('mobile-expanded');
  if (visible) classes.push('has-results');
  return `<form id="header-search-form" class="${classes.join(' ')}" role="search">${searchIcon.replace('<svg ', '<svg class="header-search-icon" ')}<input id="header-company-search" name="query" type="search" aria-label="Search another company" autocomplete="off" maxlength="300" placeholder="Search another company…" value="${escape(state.headerQuery)}"><button type="button" class="header-search-close" data-action="close-header-search" aria-label="Close search">×</button><div id="header-search-results" class="header-search-dropdown" aria-live="polite" ${visible ? '' : 'hidden'}>${renderHeaderSearchResults()}</div></form>`;
}

function updateHeaderSearchUI() {
  const form = $('#header-search-form');
  const results = $('#header-search-results');
  if (!form || !results) return;
  const visible = headerSearchDropdownVisible();
  results.innerHTML = renderHeaderSearchResults();
  results.hidden = !visible;
  form.classList.toggle('has-results', visible);
}

async function searchHeaderCompanies() {
  const query = state.headerQuery.trim();
  if (!query) {
    state.headerSearchVersion += 1;
    state.headerSearchController?.abort();
    state.headerLastQuery = '';
    state.headerCandidates = [];
    state.headerSearchStatus = '';
    state.headerSearchError = '';
    state.headerDropdownOpen = false;
    updateHeaderSearchUI();
    return;
  }
  if (query === state.headerLastQuery && (state.headerCandidates.length || state.headerSearchStatus === 'empty' || state.headerSearchStatus === 'loading')) {
    state.headerDropdownOpen = true;
    updateHeaderSearchUI();
    return;
  }
  const version = ++state.headerSearchVersion;
  state.headerSearchController?.abort();
  state.headerSearchController = new AbortController();
  state.headerLastQuery = query;
  state.headerSearchStatus = 'loading';
  state.headerSearchError = '';
  state.headerDropdownOpen = true;
  updateHeaderSearchUI();
  try {
    const results = await api('/api/companies', {
      method: 'POST',
      data: {q: query},
      signal: state.headerSearchController.signal
    });
    if (version !== state.headerSearchVersion || !state.view || state.screen === 'start') return;
    state.headerCandidates = results;
    state.headerSearchStatus = results.length ? '' : 'empty';
    state.headerDropdownOpen = true;
    updateHeaderSearchUI();
  } catch (error) {
    if (error.name !== 'AbortError' && version === state.headerSearchVersion) {
      state.headerLastQuery = '';
      state.headerCandidates = [];
      state.headerSearchStatus = 'error';
      state.headerSearchError = error.message;
      state.headerDropdownOpen = true;
      updateHeaderSearchUI();
    }
  }
}

function openResearchView(view) {
  resetRunState();
  if ($('#dialog')?.open) closeDialog();
  state.view = view;
  state.contact = orderedContacts()[0]?.id;
  navigate('research');
}

async function waitForResearch(jobId, isCurrent) {
  while (isCurrent()) {
    const job = await api(`/api/research-jobs/${encodeURIComponent(jobId)}?final_only=true`);
    if (job.state !== 'running') return isCurrent() ? job : null;
    await new Promise(resolve => setTimeout(resolve, 1200));
  }
  return null;
}

function clearResearchNotice() {
  const target = $('#notice');
  if (target?.dataset?.kind === 'progress') target.hidden = true;
}

function showResearchResult(job, section) {
  if (job.error) notice(job.error, 'error', true);
  else if (section) {
    const ready = job.view?.trace?.research_execution?.sections?.[section] === 'ready';
    notice(ready ? 'Report section updated.' : 'This section still has no new supported findings.', 'info');
  } else clearResearchNotice();
}

async function watchResearch(jobId, {run = null, section = null} = {}) {
  const watch = {run, screen: state.screen, previousRun: runID()};
  state.researchWatch = watch;
  const isCurrent = () => state.researchWatch === watch &&
    (run ? runID() === run : state.screen === watch.screen && runID() === watch.previousRun);
  try {
    const job = await waitForResearch(jobId, isCurrent);
    if (!job) {
      if (state.researchWatch === watch) clearResearchNotice();
      return;
    }
    if (job.view && !run) openResearchView(job.view);
    else if (job.view) {
      state.view = job.view;
      if (!person(state.contact)) state.contact = orderedContacts()[0]?.id || null;
      if (['research', 'contacts'].includes(state.screen) && !$('#dialog')?.open) render();
    }
    showResearchResult(job, section);
  } finally {
    if (state.researchWatch === watch) state.researchWatch = null;
  }
}

async function startCandidateRun(candidate, accountView = 'ae') {
  if (!candidate) return;
  rememberPage();
  $$('.candidate, .header-search-item').forEach(button => button.disabled = true);
  notice('Researching the account…', 'progress', true);
  const request = {method: 'POST', data: {company: candidate.name, domain: candidate.domain, view: accountView}};
  if (state.settings.offline === false) {
    const job = await api('/api/research-jobs', request);
    await watchResearch(job.job_id);
  } else {
    openResearchView(await api('/api/runs', request));
    $('#notice').hidden = true;
  }
}

async function retryResearchSection(section) {
  const run = runID();
  if (trace().research_execution?.state === 'running') return;
  const job = await api(`/api/runs/${encodeURIComponent(run)}/retry-section/${encodeURIComponent(section)}`, {method: 'POST'});
  if (runID() !== run) return;
  notice(`Retrying ${section === 'ai_overview' ? 'AI Overview' : label(section)}…`, 'progress', true);
  await watchResearch(job.job_id, {run, section});
}

function renderChrome() {
  const active = ['sequence', 'approve', 'drafts'].includes(state.screen) ? 'contacts' :
    state.screen === 'outreach-history' ? 'outreach' : state.screen;
  const showHeaderSearch = Boolean(!state.settings.offline && state.view && !['start', ...accountScreens, 'gtm-engineer'].includes(state.screen));
  const pages = state.view ? ['research', 'contacts', 'outreach', 'history'] : ['history'];
  const viewSelector = ['start', 'gtm-engineer'].includes(state.screen)
    ? `<label class="view-selector">View as <select id="view-as"><option value="start" ${state.screen === 'start' ? 'selected' : ''}>Sales Rep</option><option value="gtm-engineer" ${state.screen === 'gtm-engineer' ? 'selected' : ''}>GTM Engineer</option></select></label>`
    : '';
  const pageNames = {research: 'Research', contacts: 'Draft outreach', outreach: 'Outreach results', history: 'Search history'};
  const navigation = pages.map(screen =>
    `<button data-action="navigate" data-screen="${screen}" class="${active === screen ? 'active' : ''}" ${active === screen ? 'aria-current="page"' : ''}>${pageNames[screen]}</button>`).join('');
  $('#header').innerHTML =
    `<button class="brand" data-action="new-search" aria-label="Account Cracker, new search"><img class="logo" src="/static/cracker.svg" alt="" width="29" height="29">Account Cracker</button><nav class="nav" aria-label="Main navigation">${navigation}${viewSelector}</nav><div class="spacer"></div>${showHeaderSearch ? renderHeaderSearch() : ''}<div class="tools">${showHeaderSearch ? `<button type="button" class="mobile-search-toggle${state.headerSearchOpen ? ' active' : ''}" data-action="toggle-header-search" aria-label="Search another company" aria-expanded="${state.headerSearchOpen ? 'true' : 'false'}">${searchIcon}</button>` : ''}<button class="primary" data-action="navigate" data-screen="accounts" ${active === 'accounts' ? 'aria-current="page"' : ''}>Tracked accounts</button><button data-action="navigate" data-screen="feedback">Feedback</button><button data-action="navigate" data-screen="settings">API Keys</button></div>`;
  if (typeof window !== 'undefined') $('#header').classList.toggle('scrolled', window.scrollY > 4);
  $('#footer').innerHTML = state.view && !['start', ...accountScreens, 'gtm-engineer'].includes(state.screen) ?
    `<span>${escape(trace().input?.name)}${trace().input?.domain?.endsWith('.example') ? ' · Fictional demo' : ''}</span><span>Routing thresholds are placeholders.</span>` :
    '<span>Account Cracker · Local</span><span>No login. No enrichment.</span>';
  $('#mobile-notes-button').hidden = !state.view || !['research','contacts'].includes(state.screen);
}

function render() {
  renderChrome();
  const screens = {
    start: renderStart,
    history: renderHistory,
    accounts: renderAccounts,
    'gtm-engineer': renderGtmEngineer,
    research: renderResearch,
    contacts: renderContacts,
    outreach: renderOutreachHistory,
    drafts: renderOutreachDrafts,
    'outreach-history': renderOutreachHistory,
    sequence: renderSequence,
    approve: renderApprove,
    feedback: renderFeedback,
    sources: renderSources,
    settings: renderSettings,
    trace: renderTrace
  };
  const canGoBack = state.screen !== 'start' || (globalThis.history?.state?.accountCrackerDepth || 0) > 0;
  const back = canGoBack ? '<div class="page-back"><button type="button" data-action="go-back">← Back</button></div>' : '';
  $('#main').innerHTML = back + (screens[state.screen] || renderStart)();
  renderComments();
  if (state.screen === 'research') {
    markDisputedResearch();
    attachCommentPins();
  }
  updateSendGate();
}

function renderStart() {
  const demo = Boolean(state.settings.offline);
  const research = demo
    ? `<div class="demo-actions"><strong>DBS Group Holdings (DBS)</strong><button type="button" class="primary" data-action="open-dbs-demo">Open DBS demo</button></div>`
    : `<form id="search-form" class="search-form" role="search"><input id="company-search" name="query" type="search" aria-label="Company name or domain" autocomplete="off" maxlength="300" placeholder="Company or website, e.g. DBS" value="${escape(state.query)}" required><button class="primary" type="submit">Search</button></form>
      <p class="small muted">Go to '<a href="#screen=settings">API Keys</a>' page to submit your keys for a live run</p>
      <div id="search-results" class="search-results" aria-live="polite">${renderCandidates()}</div>`;
  return `<section class="start">
    <div class="start-heading"><h1>Crack your next account</h1><p class="intro">Research an account, draft outreach and send it.</p></div>
    <div class="start-workspace">
      <div class="start-toolbar"><div class="research-mode" role="group" aria-label="Research mode"><button type="button" data-action="start-demo-research" aria-pressed="${demo}">Demo</button><button type="button" data-action="start-live-research" aria-pressed="${!demo}">Live</button></div>
      <button class="start-history" type="button" data-action="navigate" data-screen="history">Search history</button></div>
      ${research}
    </div></section>`;
}

function renderCandidates() {
  return state.candidates.map((candidate, index) =>
    `<button class="candidate" data-action="start-run" data-index="${index}"><span class="avatar" aria-hidden="true">${escape(candidate.name?.slice(0,2).toUpperCase())}</span><span><strong>${escape(candidate.display_name || candidate.name)}</strong><span class="small">${escape(candidate.domain)}</span></span><span class="chevron" aria-hidden="true">↗</span></button>`
    ).join('');
}

// Illustrative activity is rendered only in Demo and never posted to a history or delivery API.
const demoAccounts = [
  {name: 'Meridian Bank', domain: 'meridian.example', tracked: true, searches: [
    {date: '2026-11-27', updated_at: '2026-11-27T06:20:00Z', signal_count: 3, contact_count: 4, draft_count: 3, deal_band: 'enterprise', route: 'cold outreach', note: 'Reviewed the platform team’s payments migration and identified the engineering sponsor.'},
    {date: '2026-11-24', updated_at: '2026-11-24T02:45:00Z', signal_count: 1, contact_count: 2, draft_count: 1, deal_band: 'enterprise', route: 'cold outreach', note: 'Researched the bank’s technology priorities before the account review.'},
  ]},
  {name: 'Harbour Systems', domain: 'harbour.example', tracked: true, searches: [
    {date: '2026-11-25', updated_at: '2026-11-25T07:10:00Z', signal_count: 2, contact_count: 3, draft_count: 2, deal_band: 'enterprise', route: 'warm introduction', note: 'Identified a platform lead and a possible introduction through the account owner.'},
  ]},
];

function demoAccountExamples(screen) {
  if (!state.settings.offline) return '';
  const accounts = demoAccounts.filter(account => screen === 'accounts' ? account.tracked :
    (account.name + ' ' + account.domain).toLowerCase().includes(state.historyQuery.trim().toLowerCase()));
  if (!accounts.length) return '';
  if (screen === 'accounts') return accounts.map(account => renderTrackedCard(account, account.domain, account.searches, true)).join('');
  const cards = accounts.map(account =>
    `<article class="tracked-account"><div class="panel-head"><h3>${escape(account.name)}</h3>${tag('Example')}</div>
      <p class="small muted">${escape(account.domain)}</p>
      <details><summary>${account.searches.length} saved ${account.searches.length === 1 ? 'run' : 'runs'}</summary>
      ${account.searches.map(row => `<div class="row"><div class="row-body">
        <time datetime="${row.date}">${escape(row.date)}</time><p>${escape(row.note)}</p></div></div>`).join('')}
      </details></article>`).join('');
  return `<section class="panel history-list"><h2>Demo examples</h2>${cards}</section>`;
}

const demoOutreachResults = [
  {sample: true, recipient: 'Jamie Lin (demo)', channel: 'email', touch: 1, status: 'manual_sent',
   to: 'jamie@example.com', subject: 'Regression tests for a payments change',
   body: 'Hi Jamie, would it help to walk through a sample payment API change and the regression tests your team would review?',
   confirmed_at: '2026-11-25T02:00:00Z', replies: [{tag: 'Interested', received_at: '2026-11-26T03:00:00Z',
     text: 'Yes, please bring the sample API change and show us the test diff.'}]},
  {sample: true, recipient: 'Morgan Teo (demo)', channel: 'linkedin', touch: 2, status: 'manual_sent',
   body: 'Hi Morgan, would you be the right person to include in the platform walkthrough?',
   confirmed_at: '2026-11-24T04:00:00Z', replies: []},
];

function groupedRuns(rows) {
  const groups = new Map();
  for (const row of rows) {
    const name = row.company || row.domain || 'Unnamed account';
    const key = row.account_key || accountKey(name, row.domain);
    if (!groups.has(key)) groups.set(key, {key, name, domain:row.domain, runs:[]});
    groups.get(key).runs.push(row);
  }
  return groups;
}

function historyRun(row) {
  return `<button class="row history-run" ${row.example ? 'disabled' : `data-action="open-run" data-id="${escape(row.run_id)}"`}>
    <span class="row-body"><strong>${escape(row.mode === 'offline' ? 'Demo run' : 'Live run')} · ${escape(label(row.view || 'ae'))}</strong>
      <span class="small muted">${escape(row.signal_count || 0)} signals · ${escape(row.contact_count || 0)} contacts · ${escape(row.draft_count || 0)} drafts</span>
      <span class="small muted">${escape(label(row.deal_band || 'Unknown'))} deal band · ${escape(label(row.route || 'Not routed'))}</span>
      <time class="small muted" datetime="${escape(row.updated_at)}">${escape(timestamp(row.updated_at))}</time>
    </span><span aria-hidden="true">↗</span></button>`;
}

function visibleHistoryRuns() {
  return state.runs.filter(row => !row.history_cleared);
}

async function clearHistory(key) {
  const groups = groupedRuns(visibleHistoryRuns());
  const group = groups.get(key);
  const rows = key === undefined ? visibleHistoryRuns() : group?.runs || [];
  if (!rows.length) return;
  const question = group ? `Clear search history for ${group.name}?` : 'Clear search history for all accounts?';
  if (!window.confirm(question + ' Saved reports and tracked accounts will remain available.')) return;
  await api('/api/history/clear', {method:'POST', data:{run_ids:rows.map(row => row.run_id)}});
  if (group) state.expandedHistoryCompanies.delete(key);
  else state.expandedHistoryCompanies.clear();
  await loadRunHistory();
}

function renderHistoryGroups() {
  if (state.historyLoading) return '<p class="empty" role="status">Loading saved research…</p>';
  if (state.historyError) return `<p role="alert">${escape(state.historyError)}</p><button data-action="refresh-history">Try again</button>`;
  const historyRuns = visibleHistoryRuns();
  const examples = demoAccountExamples('history');
  if (!historyRuns.length && state.settings.offline && !examples) return '<p class="empty">No saved companies match this search.</p>';
  if (!historyRuns.length) return examples || '<p class="empty">No search history yet. Search for a company to get started.</p>';
  const query = state.historyQuery.trim().toLowerCase();
  const groups = [...groupedRuns(historyRuns).values()].filter(group => group.runs.some(row =>
    [row.company, row.domain].some(value => value?.toLowerCase().includes(query))) || !query);
  return groups.map(({key,name,domain,runs}) => `<article class="tracked-account">
    <div class="panel-head"><div><h2>${escape(name)}</h2>${domain ? `<p class="small muted">${escape(domain)}</p>` : ''}</div>
      <div class="actions">${trackButton(runs[0].run_id, key)}
        <button class="icon" type="button" data-action="clear-history" data-key="${escape(key)}" aria-label="Clear search history for ${escape(name)}" title="Clear history"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" aria-hidden="true"><path d="M3 6h18M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7m4-7v7"/></svg></button></div></div>
    <details data-history-company="${escape(key)}"${state.expandedHistoryCompanies.has(key) ? ' open' : ''}>
      <summary aria-label="Saved runs for ${escape(name)}">${runs.length} saved ${runs.length === 1 ? 'run' : 'runs'}</summary>
      ${runs.map(historyRun).join('')}</details></article>`).join('') + examples ||
    '<p class="empty">No saved companies match this search.</p>';
}

function renderHistory() {
  return `<section class="compact"><div class="heading"><div><h1>Search history</h1><p class="subtitle">Saved on this computer · newest first</p></div></div>
    <div class="actions history-search"><input type="search" id="history-query" aria-label="Search saved companies" placeholder="Search by company or domain" value="${escape(state.historyQuery)}"><button type="button" data-action="clear-history" ${state.historyLoading || !visibleHistoryRuns().length ? 'disabled' : ''}>Clear all</button></div>
    <section class="panel history-list" id="history-results" aria-label="Saved research" aria-busy="${state.historyLoading}">${renderHistoryGroups()}</section></section>`;
}

function renderTrackedCard(account, key, runs, example = false) {
  const latest = runs[0];
  const button = (screen, title) => latest ? `<button ${example ? 'disabled' : `data-action="open-run" data-id="${escape(latest.run_id)}" data-screen="${screen}"`}>${title}</button>` : '';
  return `<article class="panel tracked-account"><div class="panel-head"><div><h2>${escape(account.name || account.domain)}</h2>
    ${account.domain ? `<p class="small muted">${escape(account.domain)}</p>` : ''}
    ${latest ? `<p class="small muted">Latest activity · ${escape(timestamp(latest.updated_at))}</p>
      <p class="small">${escape(latest.contact_count || 0)} contacts · ${escape(latest.draft_count || 0)} saved drafts</p>` : ''}</div>
    ${example ? `<div class="example-track-controls">${tag('Example')}<button class="primary" disabled>Untrack account</button></div>` : trackButton(latest?.run_id || account.run_id, key)}</div>
    ${latest ? `<div class="actions">${button('research','Open latest report')}${button('contacts','Draft outreach')}${button('drafts','Drafts')}${button('outreach','Outreach results')}</div>
      <details><summary>Saved runs (${runs.length})</summary>${runs.map(row => historyRun(example ? {...row, example:true, mode:'offline'} : row)).join('')}</details>` : '<p class="small muted">No saved runs are available for this account.</p>'}
  </article>`;
}

function renderAccounts() {
  const grouped = groupedRuns(state.runs);
  const tracked = Object.entries(state.trackedAccounts || {}).sort(([a], [b]) => {
    const recent = key => grouped.get(key)?.runs[0]?.updated_at || '';
    return recent(b).localeCompare(recent(a));
  });
  const content = tracked.map(([key, account]) => renderTrackedCard(account, key, grouped.get(key)?.runs || [])).join('');
  return `<section class="compact"><div class="heading"><h1>Tracked accounts</h1></div>
    ${state.historyError ? `<p role="alert">${escape(state.historyError)}</p><button data-action="refresh-history">Try again</button>` : ''}
    ${state.historyLoading ? '<p role="status">Loading accounts…</p>' : content + demoAccountExamples('accounts') ||
      '<p class="empty">No tracked accounts yet. Choose Track account in Search history or on a research report.</p>'}</section>`;
}

const stageNames = {
  early_ai: 'Early company AI research', company_news: 'Company news searches', overview_discovery: 'AI profile discovery', account_lookup: 'Company search and domain lookup', company: 'Company facts', contacts: 'Contacts', evidence: 'Evidence', route: 'Outreach plan',
  drafts: 'Drafts', detailed_retrieval: 'Company Overview retrieval', detailed_report: 'Company Overview', ai_overview: 'AI Overview',
  synthesis: 'Synthesis', product_sources: 'Devin product sources',
};

function renderResearchTiming(metrics) {
  if (!metrics) return '';
  const duration = value => Number.isFinite(value) ? `${(value / 1000).toFixed(1)} s` : '—';
  const rows = stages => Object.entries(stages || {}).map(([stage, value]) => {
    const calls = Object.entries(value.calls || {}).map(([provider, count]) => `${provider} ${count}`).join(', ');
    const retries = Object.entries(value.retries || {}).map(([provider, count]) => `${provider} ${count}`).join(', ');
    return `<tr><td>${escape(stageNames[stage] || label(stage))}</td><td>${duration(value.elapsed_ms)}</td>
      <td>${escape(calls || '—')}</td><td>${escape(retries || '—')}</td><td>${value.reused_pages || 0}</td></tr>`;
  });
  const overviewCalls = ['overview_discovery', 'early_ai', 'ai_overview'].flatMap(stage => metrics.stages?.[stage]?.call_timings || [])
    .sort((a, b) => a.start_ms - b.start_ms)
    .map(call => `<tr><td>${escape(call.provider)}</td><td>${escape(call.purpose)}</td><td>${duration(call.start_ms)}</td><td>${duration(call.elapsed_ms)}</td></tr>`);
  const timings = [`First findings ${duration(metrics.first_result_ms)}`,
    Number.isFinite(metrics.full_report_ms) ? `Full report ${duration(metrics.full_report_ms)}`
      : Number.isFinite(metrics.settled_ms) ? `Run finished ${duration(metrics.settled_ms)}` : ''].filter(Boolean);
  return `<details class="research-timing"><summary>${timings.join(' · ')}</summary>
    ${reportDetailTable('Stage timings', ['Stage', 'Time', 'Provider calls', 'Retries', 'Reused pages'], rows(metrics.stages), 'Timings are still being recorded.')}
    ${overviewCalls.length ? reportDetailTable('AI Overview calls', ['Provider', 'Operation', 'Start after selection', 'Duration'], overviewCalls, '') : ''}
    ${(metrics.section_retries || []).map(attempt => `<p>Retry · ${escape(stageNames[attempt.section] || label(attempt.section))} · ${duration(attempt.elapsed_ms)} ·
      ${attempt.result === 'ready' ? 'Found evidence' : 'Still missing evidence'}</p>
      ${reportDetailTable('Retry timings', ['Stage', 'Time', 'Provider calls', 'Retries', 'Reused pages'], rows(attempt.stages), '')}`).join('')}
    </details>`;
}

const exampleGtmRequests = [
  {company:'Meridian Bank', category:'research', kind:'wrong', section:'Buying centre',
   text:'The cited announcement names the former CIO.', quote:'The previous CIO still leads the payments programme.'},
  {company:'Harbour Systems', category:'draft', contact:'Platform lead',
   text:'Keep the first email under 60 words and lead with the migration.'},
  {company:'Meridian Bank', category:'bug', section:'Company Overview', status:'approved',
   text:'The source link in the technology section opens the wrong article.'},
];

const exampleGtmRuns = [
  {company:'Meridian Bank', domain:'meridian.example', updated_at:'2026-11-27T06:20:00Z',
   status:'success', timing:{settled_ms:72000, sections:{company:'ready', contacts:'ready', evidence:'ready'}}},
  {company:'Harbour Systems', domain:'harbour.example', updated_at:'2026-11-25T07:10:00Z',
   status:'partial', status_detail:'Research did not find supported findings for Financial.',
   timing:{settled_ms:94000}},
];

function renderGtmEngineer() {
  const {runs, requests} = state.gtmDashboard;
  const accounts = new Map();
  for (const row of runs) {
    if (!accounts.has(row.account)) accounts.set(row.account, row.company || row.domain || 'Unnamed account');
  }
  const account = accounts.has(state.gtmAccount) ? state.gtmAccount : '';
  const historyRows = runs.filter(row => !account || row.account === account);
  const inbox = requests.filter(row => !account || row.account === account);
  const live = historyRows.filter(row => row.mode === 'live');
  const outcomes = Object.fromEntries(['success', 'partial', 'failed', 'unfinished']
    .map(status => [status, live.filter(row => row.status === status).length]));
  const finished = outcomes.success + outcomes.partial + outcomes.failed;
  const rate = finished ? `${Math.round(100 * outcomes.success / finished)}%` : '—';
  const usableRate = finished ? `${Math.round(100 * (outcomes.success + outcomes.partial) / finished)}%` : '—';
  const statusLabels = {success:'Completed', partial:'Usable with gaps', failed:'Failed', unfinished:'Unfinished'};
  const pending = inbox.filter(item => item.status !== 'approved').length;
  const categoryLabels = {draft:'Draft', research:'Research', bug:'App bug'};
  const showExamples = !account && !state.gtmLoading && !state.gtmError;
  const exampleInbox = showExamples && !requests.length;
  const exampleHistory = showExamples && !runs.length;
  const inboxHTML = (exampleInbox ? exampleGtmRequests : inbox).map(item => {
    const text = item.text || (item.tags || []).join(', ') || 'Feedback on a saved edit';
    const context = [item.contact, item.kind === 'wrong' ? 'Marked wrong' : label(item.kind), item.section]
      .filter(Boolean).map(escape);
    if (item.timestamp) context.push(`<time datetime="${escape(item.timestamp)}">${escape(timestamp(item.timestamp))}</time>`);
    const feedback = exampleInbox ? escape(text) :
      `<a class="gtm-request-link" href="#${escape(new URLSearchParams({screen:'feedback', run:item.run_id}).toString())}">${escape(text)}</a>`;
    const reviewed = item.status === 'approved';
    return `<tr><td><strong>${escape(item.company || item.domain || 'Unnamed account')}</strong>
        ${tag(categoryLabels[item.category] || 'Feedback', {research:'blue', draft:'gtm-draft'}[item.category])}</td>
      <td>${feedback}
        <small>${context.join(' · ')}</small>
        ${item.quote || item.source_url ? `<details class="gtm-evidence"><summary>Evidence</summary>
          ${item.quote ? `<blockquote>${escape(item.quote)}</blockquote>` : ''}${item.source_url ? source(item.source_url) : ''}</details>` : ''}</td>
      <td>${tag(reviewed ? 'Reviewed' : 'Needs review', reviewed ? 'green' : 'amber')}</td></tr>`;
  }).join('');
  const historyHTML = (exampleHistory ? exampleGtmRuns : historyRows).map(row => {
    const demo = row.mode === 'offline';
    const timing = row.timing || {};
    const sections = Object.entries(timing.sections || {});
    const gaps = sections.filter(([, status]) => status === 'gap').map(([section]) => stageNames[section] || label(section));
    const reportedGaps = row.status_detail?.match(/^Research did not find supported findings for (.+?)\.?$/i)?.[1];
    const missingSections = new Set([...(reportedGaps?.split(', ') || []), ...gaps]);
    const missing = [...missingSections].join(', ') || (sections.length && sections.every(([, status]) => status === 'ready') ? 'None' : '—');
    const runtime = timing.settled_ms ?? timing.full_report_ms;
    return `<details class="gtm-run"><summary><span class="gtm-run-identity">
        <strong>${escape(row.company || row.domain || 'Unnamed account')}</strong>
        <small>${escape(row.domain || 'Domain unknown')}${row.updated_at ? ` · Updated <time datetime="${escape(row.updated_at)}">${escape(timestamp(row.updated_at))}</time>` : ''}</small></span>
        ${exampleHistory ? tag('Example') : tag(demo ? 'Demo' : 'Live', demo ? '' : 'green')}<span class="gtm-chevron" aria-hidden="true"></span></summary>
      <div class="gtm-run-body"><dl class="gtm-run-stats">
        <div><dt>Result</dt><dd>${escape(demo ? 'Demo run' : statusLabels[row.status] || 'Unfinished')}</dd></div>
        <div><dt>Missing</dt><dd>${escape(missing)}</dd></div>
        <div><dt>Run time</dt><dd>${Number.isFinite(runtime) ? `${Math.round(runtime / 1000)} s` : '—'}</dd></div></dl>
        ${row.status_detail && !reportedGaps ? `<p class="small">${escape(row.status_detail)}</p>` : ''}
        ${exampleHistory ? '' : renderResearchTiming(row.timing)}
        ${exampleHistory ? '' : `<button type="button" class="gtm-open-run" data-action="open-run" data-id="${escape(row.run_id)}">Open report ↗</button>`}
      </div></details>`;
  }).join('');
  return `<section class="gtm-engineer">
    <div class="heading"><div><h1>GTM Engineer</h1><p class="subtitle">Feedback requests and research history</p></div>
      <div class="spacer"></div><button data-action="refresh-gtm-engineer" ${state.gtmLoading ? 'disabled' : ''}>Refresh</button></div>
    ${state.gtmError ? `<p role="alert">${escape(state.gtmError)}</p>` : ''}
    <label class="field gtm-account-filter">Account<select id="gtm-account" aria-label="Account">
      <option value="">All accounts</option>${[...accounts.entries()].map(([id, name]) =>
        `<option value="${escape(id)}"${id === account ? ' selected' : ''}>${escape(name)}</option>`).join('')}
    </select></label>
    <div class="metrics report-metrics gtm-metrics" aria-busy="${state.gtmLoading}">
      <div class="metric"><div class="eyebrow">Live research success rate</div><strong>${rate}</strong>
        <p>${outcomes.success} of ${finished} finished Live runs completed</p>
        <p>${usableRate} usable, including runs with gaps</p></div>
      <div class="metric"><div class="eyebrow">Live run outcomes</div><strong>${outcomes.success} completed</strong>
        <p>${outcomes.partial} usable with gaps · ${outcomes.failed} failed</p>
        <p>${outcomes.unfinished} unfinished · ${historyRows.length - live.length} demo</p></div>
      <div class="metric"><div class="eyebrow">Feedback requests</div><strong>${inbox.length}</strong>
        <p>${pending} need review</p></div>
    </div>
    <div class="detail-card-pair gtm-columns">
      <section class="panel" aria-busy="${state.gtmLoading}"><div class="panel-head"><h2>Request inbox</h2>${exampleInbox ? tag('Examples') : tag(`${pending} new`)}</div>
        <div class="gtm-scroll" role="region" aria-label="Feedback requests" tabindex="0">${inboxHTML ?
          `<div class="gtm-table-wrap"><table class="gtm-requests" aria-label="Request inbox"><thead><tr><th scope="col">Account</th><th scope="col">Feedback</th><th scope="col">Status</th></tr></thead><tbody>${inboxHTML}</tbody></table></div>` :
          `<p class="empty">${state.gtmLoading ? 'Loading feedback…' : 'No feedback requests for this view.'}</p>`}</div></section>
      <section class="panel history-list" data-collapsed="${state.gtmHistoryCollapsed}" aria-busy="${state.gtmLoading}">
        <div class="panel-head"><h2>Account history</h2><button class="icon collapse-toggle" data-action="toggle-gtm-history"
          aria-expanded="${!state.gtmHistoryCollapsed}" aria-controls="gtm-history-body" aria-label="${state.gtmHistoryCollapsed ? 'Expand' : 'Collapse'} account history">›</button></div>
        <div id="gtm-history-body" class="gtm-scroll" role="region" aria-label="Saved runs" tabindex="0"${state.gtmHistoryCollapsed ? ' hidden' : ''}>${historyHTML ||
          `<p class="empty">${state.gtmLoading ? 'Loading account history…' : 'No saved runs for this view.'}</p>`}</div></section>
    </div></section>`;
}

async function searchCompanies() {
  const query = state.query.trim();
  if (!query || state.screen !== 'start' || !$('#search-results')) return;
  const version = ++state.searchVersion;
  state.searchController?.abort();
  state.searchController = new AbortController();
  state.candidates = [];
  $('#search-results').innerHTML = '<p class="empty progress">Finding accounts…</p>';
  try {
    const results = await api('/api/companies', {
      method: 'POST',
      data: {q: query},
      signal: state.searchController.signal
    });
    if (version !== state.searchVersion || state.screen !== 'start' || !$('#search-results')) return;
    state.candidates = results;
    $('#search-results').innerHTML = results.length ? renderCandidates() :
      `<p class="empty">${noCompanyMatch}</p>`;
  } catch (error) {
    if (error.name !== 'AbortError' && version === state.searchVersion && $('#search-results')) {
      state.candidates = [];
      $('#search-results').innerHTML = `<p class="empty">${escape(error.message)}</p>`;
    }
  }
}

function factURL(fact) {
  const record = (trace().sources || []).find(item => item.id === fact.source);
  return safeURL(fact.url) || safeURL(record?.url) || safeURL(fact.source);
}

function sourceForFact(fact, recency = fact.recency) {
  return source(factURL(fact), fact.event_date, recency);
}

// One render owns this ledger. Other screens and standalone renderers stay independent.
let researchClaims = null;
const researchSentences = new Intl.Segmenter('en', {granularity:'sentence'});
const researchClaimKey = text => text.replace(/^\d{4}-\d{2}-\d{2}\s*[—–:]\s*/u,'').trim().replace(/\s+/gu,' ').toLocaleLowerCase();

function researchSegments(value) {
  const text = String(value ?? '');
  const links = [...text.matchAll(inlineSourceLinks)];
  const segments = [];
  let start = 0;
  for (const {segment, index} of researchSentences.segment(text)) {
    const end = index + segment.length;
    if (links.some(link => link.index < end && link.index + link[0].length > end)) continue;
    const sentence = text.slice(start, end);
    if (sentence.trim()) segments.push(sentence);
    start = end;
  }
  return segments;
}

function claimPoints(sentence) {
  const points = sentence.split(/(?<=;)\s+/u);
  return points.map(point => `<span class="point">${researchProse(point)}</span>`).join(' ');
}

function researchText(text, section, points = false) {
  const segmentHTML = segment => points ? claimPoints(segment.trim()) : researchProse(segment);
  const segments = researchSegments(text);
  if (!researchClaims) return segments.map(segmentHTML).join(' ');
  const names = {'brief-description':'Brief description','why-now':'Why now','suggested-play':'Key insight',
    summary:'A less obvious angle',detail:'Company Overview','recent-news':'News and activity',
    'tech-stack':'Tech stack','tech-stack-lifecycle':'Tech stack','competitive-intel':'Competitive intel',
    metrics:'Account summary',internal:'Internal Data',partners:'Existing partners','similar-accounts':'Similar won accounts',
    'inactive-evidence':'Inactive evidence','regulatory-context':'Regulatory context'};
  const name = section.startsWith('evidence:') ? 'Buying signals' : names[section] || 'Summary';
  return segments.map(segment => {
    const key = researchClaimKey(segment);
    const home = researchClaims.get(key);
    if (home) {
      const params = new URLSearchParams({run:runID() || '',screen:'research',fact:home.id});
      const label = home.name === 'Key insight' && home.pilot ? home.pilot : `See ${home.name}`;
      const reference = `<a class="report-reference" href="#${escape(params.toString())}" data-research-fact="${home.id}">${escape(label)} ↗</a>`;
      return points ? `<span class="point">${reference}</span>` : reference;
    }
    const id = `research-claim-${researchClaims.size + 1}`;
    researchClaims.set(key,{id,name,pilot:section === 'suggested-play' ? normalizeResearchText(segment) : null});
    return `<span id="${id}" tabindex="-1">${segmentHTML(segment)}</span>`;
  }).join(' ');
}

function expandCollapsedReportSection(element) {
  let section = element.closest?.('.report-section');
  while (typeof section?.id === 'string' && section.id.startsWith('report-')) {
    setReportSectionCollapsed(section.id.slice('report-'.length), false);
    section = section.parentElement?.closest('.report-section');
  }
}

function focusResearchFact(id) {
  const target = document.getElementById(id);
  if (!target) return;
  expandCollapsedReportSection(target);
  for (let parent = target.parentElement; parent; parent = parent.parentElement) {
    if (parent.tagName === 'DETAILS') parent.open = true;
  }
  target.scrollIntoView({block:'center'});
  target.focus({preventScroll:true});
}

function claimTextHTML(text, section, points) {
  return `<p${points ? ' class="points"' : ''}>${researchText(text, section, points)}</p>`;
}

function claimHTML(fact, section, className = '', recency, points = false) {
  return `<div class="claim ${className}" data-commentable data-fact-id="${escape(fact.id)}" data-section="${escape(section)}">${claimTextHTML(fact.claim, section, points)}<div>${sourceForFact(fact, recency)}</div></div>`;
}

function railHTML() {
  const notes = state.view.notes || [];
  const sources = trace().sources || [];
  const panels = {
    section_nav: `<section class="rail-section"><div class="rail-head"><span class="eyebrow">In this report</span><button class="icon" data-action="panel-order" aria-label="Reorder panels">≡</button></div><nav class="rail-nav" aria-label="Research sections">${[
      ['summary','Summary',''], ['detail','Company Overview',''], ['ai-overview','AI Overview',''],
      ['internal','Internal Data','']
    ].map(([id,text,count])=>`<button data-action="report-section" data-section="${id}" class="${state.report === id ? 'selected' : ''}"><span>${text}</span>${count !== '' ? `<span>${escape(count)}</span>` : ''}</button>`).join('')}</nav></section>`,
    my_notes: `<section class="rail-section my-notes-panel"><div class="rail-head"><h3>My notes</h3><button class="icon" data-action="focus-notes" aria-label="Edit my notes">✎</button></div>${notepadHTML()}<button class="wide" data-action="view-comments">View comments${notes.length ? ` · ${notes.length}` : ''}</button>${unavailable('list_research_notes') ? '<p class="note-hint">Notes are awaiting the shared core.</p>' : ''}</section>`,
    source_health: `<section class="rail-section"><div class="eyebrow">Source health</div><div class="source-status"><span>Public sources</span><span class="green">${sources.filter(item => item.status === 'ok').length} available</span></div><div class="source-status"><span>Blocked / skipped</span><span>${sources.filter(item => item.status !== 'ok').length}</span></div><button class="wide" data-action="navigate" data-screen="sources">View sources</button></section>`,
  };
  return `<aside class="rail">${(state.view.panel_order || ['section_nav','my_notes']).filter(id => id !== 'source_health').map(id => panels[id] || '').join('')}</aside>`;
}

function renderEvidenceContext(rows, title, section) {
  return `<details><summary>${title} (context only)</summary><div class="detail-body">${rows?.length ? newestFirst(rows).map(row => summaryClaimHTML(row, section)).join('') : '<p>No context supplied for this run.</p>'}</div></details>`;
}

function relevanceBadge(rating) {
  if (!['yes', 'weak', 'unrated'].includes(rating)) return '';
  return tag(rating === 'unrated' ? 'Devin relevance: Unrated' : `Devin relevance: ${label(rating)}`,
    rating === 'yes' ? 'green' : rating === 'weak' ? 'amber' : '');
}

function renderEvidenceCard(card, heading, compact = false) {
  const facts = newestFirst((card.facts || []).map(id => (trace().facts || []).find(fact => fact.id === id)).filter(Boolean));
  const names = (card.contacts || []).map(id => person(id)?.name || id).join(' · ');
  const ratings = trace().evidence_relevance;
  return `<article class="evidence-card">
    <header class="evidence-card-head"><${heading}>${escape(evidenceHeadline(card.signal))}</${heading}>${tag(`${label(card.tier)}${card.independent_sources ? ` · ${card.independent_sources} sources` : ''}`,card.tier === 'top' ? 'green' : '')}${relevanceBadge(card.devin_relevance)}</header>
    <p class="evidence-claim" data-commentable data-section="evidence:${escape(card.id)}">${researchText(card.why_it_matters,`evidence:${card.id}`)}</p>
    ${facts.length ? `<div class="evidence-sources">${facts.map(fact => sourceForFact(fact)).join('')}</div>` : ''}
    ${compact ? '<details><summary>Signal details</summary>' : ''}<dl class="evidence-details">
      <div><dt>Suggested pilot</dt><dd><p data-commentable data-section="evidence:${escape(card.id)}">${researchText(card.suggested_pilot,`evidence:${card.id}`) || 'No suggested pilot supplied.'}</p></dd></div>
      <div><dt>People</dt><dd><p>${escape(names || 'No linked people supplied.')}</p></dd></div>
      <div><dt>Supporting claims</dt><dd>${facts.map(fact => `${claimHTML(fact, `evidence:${card.id}`)}${ratings ? relevanceBadge(ratings[fact.id] || 'unrated') : ''}`).join('') || '<p>No supporting claims supplied.</p>'}</dd></div>
    </dl>${compact ? '</details>' : ''}
  </article>`;
}

function renderEvidence(embedded = false) {
  const element = embedded ? 'div' : 'section';
  const heading = embedded ? 'h3' : 'h2';
  const summary = state.view.evidence || {};
  const dates = new Map((trace().facts || []).map(fact => [fact.id, reportDate(fact)]));
  const cardDate = card => (card.facts || []).reduce((latest, id) => (dates.get(id) || '') > latest ? dates.get(id) : latest, '');
  const rows = newestFirst(evidence(), cardDate);
  const cards = embedded && rows.length
    ? `<ul class="report-bullets">${rows.map(card => `<li class="report-bullet">${renderEvidenceCard(card, 'h4', trace().mode === 'offline')}</li>`).join('')}</ul>`
    : rows.map(card => renderEvidenceCard(card, 'h3')).join('');
  const leads = !cards && embedded ? newestFirst((summary.fallback_signals ?? trace().evidence_fallback ?? [
    ...(state.view.company?.sections?.['Current pressure'] || []),
    ...(whyNowRows() || []),
  ]).filter(row => row.devin_relevance !== 'no' && row.recency === 'current' && row.claim && safeURL(row.url))).slice(0, 3) : [];
  const fallback = leads.length
    ? `<p class="small muted">Recent research signals · No ranked evidence cards yet</p><ul>${leads.map(row =>
        `<li><p>${researchProse(row.claim)}</p>${relevanceBadge(row.devin_relevance)}${source(row.url, row.event_date, row.recency)}</li>`).join('')}</ul>`
    : '<p class="empty">No strong, sourced evidence found.</p>';
  const inactive = renderEvidenceContext(summary.inactive_evidence || trace().inactive_evidence, 'Inactive evidence', 'inactive-evidence');
  const regulation = renderEvidenceContext(summary.regulatory_context, 'Regulatory context', 'regulatory-context');
  return `<${element} class="${embedded ? 'report-subsection' : 'panel'}" id="evidence"><div class="panel-head"><${heading}>${embedded ? 'Top pain points and signals' : 'Evidence to act on'}</${heading}>${cards ? '<span class="small muted">Newest sources first</span>' : ''}</div>${cards || fallback}${inactive}${regulation}<details><summary>Dropped evidence</summary><ul class="plain-list detail-body">${(state.view.evidence?.dropped || trace().dropped_evidence || []).map(item => `<li><strong>${escape(label(item.signal))}</strong><br>${researchProse(item.reason)}</li>`).join('') || '<li>Nothing dropped.</li>'}</ul></details></${element}>`;
}

function findSummaryFact(row) {
  const url = safeURL(row.url);
  return url ? (trace().facts || []).find(item =>
    [row.claim, row.quote].some(claim => claim && researchClaimKey(item.claim) === researchClaimKey(claim)) && item.event_date === row.event_date && factURL(item) === url) : undefined;
}

function summaryClaimHTML(row, section, points = false) {
  const fact = findSummaryFact(row);
  return fact ? claimHTML({...fact,claim:row.quote ? row.claim : fact.claim.replace(/^\d{4}-\d{2}-\d{2}\s*[—–:]\s*/u,'')}, section, '', row.recency, points) : `<div class="claim" data-commentable data-section="${escape(section)}">${claimTextHTML(row.claim, section, points)}<div>${source(row.url, row.event_date, row.recency)}</div></div>`;
}

function renderLookalike() {
  const match = state.view?.evidence?.lookalike;
  if (!match) return '<p>No similar customer supplied by research.</p>';
  return `<section class="customer-similarity"><h3>Similar Devin customer</h3><div class="tags">${tag('Similarity heuristic','amber')}</div>
    <p>${link(match.url, match.name)}${match.strength ? ` · ${escape(label(match.strength))} similarity` : ''}</p>
    ${match.why ? `<p>${escape(match.why)}</p>` : ''}${match.label ? `<p class="small muted">${escape(match.label)}</p>` : ''}</section>`;
}

function renderReportingLines(includeMissing = true) {
  const rows = orderedContacts();
  const summary = state.view?.contacts || {};
  const firstTarget = rows.find(row => row.centre !== 'connector' && (!summary.possible_reports || row.centre !== 'security_risk'));
  const visited = new Set();
  const named = row => `${escape(row.name)} — ${researchProse(row.title || 'Role not supplied')}`;
  const centreName = row => Object.entries(summary.buying_centres || {}).find(([,items]) => items.some(item => item.id === row.id))?.[0];
  function branch(row, ancestors = new Set()) {
    if (ancestors.has(row.id) || visited.has(row.id)) return '';
    visited.add(row.id);
    const next = new Set([...ancestors, row.id]);
    const ids = summary.direct_reports?.[row.id];
    const children = (ids || []).map(person).filter(child => child && !next.has(child.id));
    const possible = (summary.possible_reports?.[row.id] || []).map(person).filter(Boolean);
    return `<li><article class="hierarchy-person ${firstTarget?.id === row.id ? 'first-target' : ''}">
      ${centreName(row) ? `<div class="eyebrow">${escape(centreName(row))}</div>` : ''}
      <header class="contact-card-head"><div><h4>${escape(row.name)}</h4><p class="hierarchy-title">${researchProse(row.title || 'Role not supplied')}</p></div>
      <div class="tags">${contactBadges(row)}${row.relationship_label ? tag(row.relationship_label,'amber') : ''}</div></header>
      <p>${researchText(row.reason,'detail') || 'No selection reason supplied.'}</p>${source(row.profile_url)}
      ${row.reports_to && person(row.reports_to) ? `<p class="small muted">Reports to: ${named(person(row.reports_to))}${row.reporting_evidence ? '.' : ' (predicted from title hierarchy).'}</p>${source(row.reporting_evidence?.url, row.reporting_evidence?.event_date)}` : ''}
      ${possible.length ? `<p class="small muted">Possible next-level contacts (title match): ${possible.map(named).join(', ')}</p>` : ''}
      ${children.length ? `<p class="small muted">${summary.possible_reports ? 'Source-backed direct reports:' : 'Direct reports (predicted from title hierarchy):'}</p>` :
        `<p class="small muted">${ids?.length === 0 ? 'No named direct reports in this research.' : 'Direct-report names are not available in this research.'}</p>`}
      </article>${children.length ? `<ul class="report-children">${children.map(child => branch(child,next)).join('')}</ul>` : ''}</li>`;
  }
  const roots = rows.filter(row => !person(row.reports_to));
  const tree = roots.map(row => branch(row)).join('') + rows.filter(row => !visited.has(row.id)).map(row => branch(row)).join('');
  const reportLinks = Object.entries(summary.direct_reports || {}).flatMap(([manager, ids]) =>
    ids.map(id => [id, manager]));
  const reportManagers = new Map([...reportLinks, ...rows.filter(row => row.reports_to).map(row => [row.id, row.reports_to])]);
  const nextLevel = [...new Set([...(summary.next_level_contacts || []), ...reportManagers.keys()])]
    .map(person).filter(Boolean);
  const nextLevelIDs = new Set(nextLevel.map(row => row.id));
  const keyIds = state.view?.ai_overview?.key_contact_ids;
  const primary = rows.filter(row => (keyIds ? keyIds.includes(row.id) : !nextLevelIDs.has(row.id) && !row.reports_to) &&
    row.centre !== 'connector' && row.centre !== 'security_risk' && !row.deprioritised_reason);
  const nextLevelRows = nextLevel.map(row => {
    const manager = person(row.reports_to || reportManagers.get(row.id) || row.possible_reports_to);
    const reportsTo = manager && (row.reports_to || reportManagers.has(row.id));
    const relationship = reportsTo
      ? `${summary.possible_reports ? 'Reports to' : 'Predicted to report to'} ${named(manager)}`
      : manager ? `Possible next-level contact for ${named(manager)} · title match`
        : 'Next-level role · reporting line unverified';
    const profile = personSource(row.profile_url);
    return `<tr><td><strong>${escape(row.name)}</strong><p class="small muted">${researchProse(row.title || 'Role not supplied')}</p></td>
      <td>${relationship}</td><td>${source(row.reporting_evidence?.url, row.reporting_evidence?.event_date) ||
        (profile ? `${profile} <span class="small muted">Profile only</span>`
          : '<span class="small muted">No reporting source supplied.</span>')}</td></tr>`;
  });
  return `<section class="detail-card" id="report-contacts"><h3>Key Contacts · Who to reach first</h3>
    ${reportDetailTable('Key Contacts', ['Priority','Person / role','Sponsor status','Evidence'], primary.map(row =>
      `<tr><td>${Number.isFinite(contactRank(row)) ? escape(contactRank(row)) : '—'}</td>
        <td><strong>${escape(row.name)}</strong><p class="small muted">${researchProse(row.title || 'Role not supplied')}</p>
          ${centreName(row) ? `<p class="small muted">${escape(centreName(row))}</p>` : ''}</td>
        <td><div class="tags">${contactCardBadges(row)}</div></td>
        <td>${personSource(row.profile_url) || '<span class="small muted">Source not supplied.</span>'}</td></tr>`),
      'No named buying-centre contacts in this research.')}
    <div class="detail-inset"><h4>Minus-one contacts</h4>
      ${reportDetailTable('Minus-one contacts', ['Person / role','Relationship','Evidence'], nextLevelRows,
        'No named minus-one contacts found.')}</div>
    <details><summary>${includeMissing ? 'Reporting lines and missing roles' : 'Reporting lines'}</summary><div class="detail-body">
      ${tree ? `<ul class="report-hierarchy">${tree}</ul>` : ''}
      ${includeMissing ? renderMissingRoles() : ''}</div></details></section>`;
}

function renderMissingRoles() {
  const missing = state.view?.contacts?.missing_roles;
  return `<div class="missing-roles" id="missing-roles"><h3>Missing roles</h3><ul class="plain-list">${missing?.map(role => `<li>${escape(role)} — no named lead identified.</li>`).join('') || `<li>${missing ? 'No unfilled roles identified.' : 'Missing-role research is not available for this saved run.'}</li>`}</ul></div>`;
}

function reportPanel(id, title, content, {copy = true, meta = ''} = {}) {
  const collapsed = state.collapsedReportSections.has(id);
  const action = collapsed ? 'Expand' : 'Collapse';
  return `<section class="panel report-section" id="report-${id}" aria-labelledby="heading-${id}" data-collapsed="${collapsed}"><div class="panel-head"><h2 id="heading-${id}" tabindex="-1">${title}</h2><div class="panel-actions">${meta}${copy ? `<button data-action="copy-report-section" data-section="${id}">Copy</button>` : ''}<button class="icon collapse-toggle" data-action="toggle-report-section" data-section="${id}" aria-expanded="${!collapsed}" aria-controls="report-${id}-body" aria-label="${action} ${escape(title)}">›</button></div></div><div class="report-section-body" id="report-${id}-body"${collapsed ? ' hidden' : ''}>${content}</div></section>`;
}

function updateReportSectionCollapse(section, id, collapsed) {
  if (!section) return;
  if (section.dataset) section.dataset.collapsed = String(collapsed);
  const body = $(`#report-${CSS.escape(id)}-body`, section);
  if (body) body.hidden = collapsed;
  const button = $('.collapse-toggle', section);
  if (button?.setAttribute) {
    const title = $('h2', section)?.textContent || id;
    button.setAttribute('aria-expanded', String(!collapsed));
    button.setAttribute('aria-label', `${collapsed ? 'Expand' : 'Collapse'} ${title}`);
  }
}

function setReportSectionCollapsed(id, collapsed) {
  collapsed ? state.collapsedReportSections.add(id) : state.collapsedReportSections.delete(id);
  saveCollapsedSections();
  if (typeof document !== 'undefined') updateReportSectionCollapse($(`#report-${CSS.escape(id)}`), id, collapsed);
}

function toggleReportSection(id) {
  setReportSectionCollapsed(id, !state.collapsedReportSections.has(id));
}

async function copyReportSection(id) {
  const section = $(`#report-${id}`);
  if (!section) return;
  const text = [...section.children].map(node => reportCopyText(node.classList.contains('panel-head') ? $('h2',node) : node))
    .join('\n\n').replace(/[ \t]*\n[ \t]*/g,'\n').replace(/\n{3,}/g,'\n\n').trim();
  const sources = [...new Set([...section.querySelectorAll('a[href]')].map(node => safeURL(node.getAttribute('href'))).filter(Boolean))];
  await copyText([text, sources.length ? `Sources:\n${sources.join('\n')}` : ''].filter(Boolean).join('\n\n'));
}

function reportCopyText(node) {
  const home = node.dataset?.researchFact && document.getElementById(node.dataset.researchFact);
  if (home) return reportCopyText(home);
  if (node.nodeType === 3) return node.textContent;
  if (node.tagName === 'BR') return '\n';
  if (['BUTTON','SVG'].includes(node.tagName)) return '';
  if (node.tagName === 'SELECT') return node.selectedOptions?.[0]?.textContent || '';
  if (!node.childNodes) return node.innerText || node.textContent || '';
  const text = [...node.childNodes].map(reportCopyText).join('');
  if (['TD','TH'].includes(node.tagName)) return `${text.replace(/\s+/gu,' ').trim()}\t`;
  if (node.classList?.contains('why-now-index')) return `${text}. `;
  if (node.classList?.contains('point')) return `- ${text}\n`;
  if (node.classList?.contains('eyebrow')) return `${text}\n`;
  return /^(?:DIV|SECTION|ARTICLE|P|H[1-6]|UL|OL|LI|DL|DT|DD|TR|TABLE|THEAD|TBODY|DETAILS|SUMMARY)$/.test(node.tagName) ? `${text}\n` : text;
}

function datedDay(value) {
  if (typeof value !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
  const day = new Date(`${value}T00:00:00Z`);
  return !Number.isNaN(day.valueOf()) && day.toISOString().slice(0, 10) === value;
}

const reportDate = row => datedDay(row.event_date) ? row.event_date : '';
function newestFirst(rows, date = reportDate) {
  return [...rows].sort((a, b) => date(b).localeCompare(date(a)));
}

function annualRevenueRow() {
  const row = state.view?.company?.annual_revenue;
  return row && Number.isFinite(row.value) && row.value >= 0 && row.currency && row.period && safeURL(row.url) ? row : null;
}

function annualRevenueAmount(row) {
  const value = withoutRepeatedCurrency((row.display || row.value.toLocaleString('en-US')).trim());
  const currency = row.currency;
  const codeValue = currency.toUpperCase();
  const prefix = (currencyPrefixes[codeValue] || []).some(prefix => value.toUpperCase().startsWith(prefix));
  const code = value.toUpperCase().startsWith(codeValue + ' ') || value.toUpperCase().endsWith(' ' + codeValue);
  return prefix || code ? value : `${value} (${currency})`;
}

function annualRevenueText(row) {
  return `Annual revenue: ${annualRevenueAmount(row)} for ${row.period}${row.estimated === true ? ' (estimated)' : ''}.`;
}

function annualRevenueMetricText() {
  const row = annualRevenueRow();
  if (!row) return 'Unknown';
  const code = row.currency.toUpperCase();
  const prefix = currencyPrefixes[code]?.[0] || code + ' ';
  const compact = new Intl.NumberFormat('en-US', {notation:'compact', maximumFractionDigits:2}).format(row.value);
  return prefix + compact;
}

function renderAnnualRevenue(inFactBox = false) {
  const row = annualRevenueRow();
  if (!row) return inFactBox ? '<span class="detail-value">Unknown</span>' : '<p>Annual revenue was not found in the sourced research.</p>';
  if (researchClaims && row.claim) {
    for (const {segment} of researchSentences.segment(row.claim)) {
      researchClaims.set(researchClaimKey(segment),{id:'research-revenue',name:'Annual revenue'});
    }
  }
  const day = datedDay(row.event_date) ? row.event_date : null;
  return `<div class="annual-revenue" id="research-revenue" tabindex="-1"><p data-commentable data-section="annual-revenue"${inFactBox ? ' class="detail-value"' : ''}>${escape(inFactBox ? annualRevenueMetricText() : annualRevenueText(row))}</p>${source(row.url,day,day ? row.recency : 'undated')}</div>`;
}

const noWhyNow = '<p class="muted">No dated trigger events found in the sourced research.</p>';

function whyNowRows() {
  const supplied = state.view?.company?.why_now;
  if (!Array.isArray(supplied)) return null;
  const reference = datedDay(trace().research_date) ? trace().research_date : new Date().toISOString().slice(0,10);
  return supplied.filter(row => (row.text || row.claim) && safeURL(row.url) && datedDay(row.event_date) && row.event_date <= reference);
}

function whyNowListHTML(rows, body) {
  return rows.length ? `<ol class="plain-list numbered why-now-list">${newestFirst(rows).map((row, index) => `<li><span class="gap-index why-now-index" aria-hidden="true">${index + 1}</span><div class="why-now-body">${row.label || row.trigger ? `<span class="eyebrow">${escape(row.label || label(row.trigger))}</span>` : ''}${body({...row,claim:row.text || row.claim,...(row.text && row.claim && {quote:row.claim})})}</div></li>`).join('')}</ol>` : noWhyNow;
}

function renderWhyNow() {
  const rows = whyNowRows() || state.view?.company?.sections?.['Current pressure'] || [];
  const visible = newestFirst(rows.filter(row => row.devin_relevance !== 'no')).slice(0, 3);
  if (trace().mode === 'offline') {
    return reportBullets(visible.map(row => ({...row, claim: row.text || row.claim})), 'why-now') || noWhyNow;
  }
  return whyNowListHTML(visible, row => summaryClaimHTML(row,'why-now',true));
}

function renderDraftWhyNow() {
  const rated = state.view?.evidence?.fallback_signals ?? trace().evidence_fallback;
  const rows = rated ?? whyNowRows() ?? state.view?.company?.sections?.['Current pressure'] ?? [];
  const visible = newestFirst(rows.filter(row => row.devin_relevance !== 'no')).slice(0, 3);
  return whyNowListHTML(visible, row => `${claimTextHTML(row.claim, 'why-now', true)}${relevanceBadge(row.devin_relevance)}${source(row.url, reportDate(row))}`);
}

function whyNowReport(fallback) {
  const reasons = state.view?.report_summary?.why_now?.slice(0, 3) || [];
  return reasons.length ? reportBullets(reasons.map(row => ({...row, claim: row.reason})), 'why-now') : fallback();
}

function renderUsefulInformation(contact) {
  const curated = state.view?.report_summary?.pain_points || [];
  const cards = evidence().filter(card => card.devin_relevance !== 'no' && card.why_it_matters);
  const linked = cards.filter(card => card.contacts?.includes(contact.id));
  const facts = new Map((trace().facts || []).map(fact => [fact.id, fact]));
  const pains = curated.length ? curated : (linked.length ? linked : cards).map(card => {
    const fact = newestFirst((card.facts || []).map(id => facts.get(id)).filter(Boolean))[0];
    return {claim: card.why_it_matters, url: fact ? factURL(fact) : '', event_date: fact?.event_date};
  });
  return `<aside class="panel draft-why-now" aria-label="Useful Information"><h2>Useful Information</h2>
    <section class="business-group"><h3>Why now</h3>${whyNowReport(renderDraftWhyNow)}</section>
    <section class="business-group"><h3>Top pain points and signals</h3>
      ${reportBullets(pains.filter(row => row.devin_relevance !== 'no'), 'outreach-pain-points', 'No sourced pain points found.')}</section></aside>`;
}

function formatRuns(editor) {
  const runs = [];
  function read(node, marks) {
    if (node.nodeType === 3 || node.nodeName === 'BR') {
      const text = node.nodeType === 3 ? node.nodeValue : '\n';
      if (text) runs.push({...marks, text});
      return;
    }
    const next = {...marks};
    if (['B','STRONG'].includes(node.nodeName)) next.bold = true;
    if (['I','EM'].includes(node.nodeName)) next.italic = true;
    if (node.nodeName === 'U') next.underline = true;
    const url = node.nodeName === 'A' && safeURL(node.getAttribute('href'));
    if (url) next.href = url;
    if (['DIV','P'].includes(node.nodeName) && node !== editor && node.previousSibling) runs.push({text:'\n'});
    for (const child of node.childNodes) read(child, next);
  }
  read(editor, {});
  return runs;
}

function formattedBody(runs, html) {
  let result = '', label = '', content = '', url = null;
  function finish() {
    if (html) result += url ? '<a href="' + escape(url) + '" target="_blank" rel="noopener noreferrer">' + content + '</a>' : content;
    else result += url && label !== url ? label + ' (' + url + ')' : label;
    label = content = '';
  }
  for (const run of runs) {
    const href = safeURL(run.href);
    if (href !== url) { finish(); url = href; }
    label += run.text;
    let part = escape(run.text);
    for (const [key, tag] of [['bold','strong'],['italic','em'],['underline','u']]) {
      if (run[key]) part = '<' + tag + '>' + part + '</' + tag + '>';
    }
    content += part;
  }
  finish();
  return result;
}

function initialEditorBody(draft, text, formatting) {
  if (formatting !== undefined) return formatting.length ? formattedBody(formatting, true) : escape(text);
  if (draft.formatting && text === draft.text) return formattedBody(draft.formatting, true);
  const proof = draft.proof;
  const anchor = proof?.name && safeURL(proof.url) && proof.name + ' (' + proof.url + ')';
  return anchor ? text.split(anchor).map(escape).join(link(proof.url, proof.name)) : escape(text);
}

function richEditor(draft, text, formatting, id) {
  const controls = [['bold','Bold','<strong>B</strong>'],['italic','Italic','<em>I</em>'],
    ['underline','Underline','<u>U</u>'],['createLink','Add link','Link']];
  return `<div class="field"><span id="${id}-label">Draft</span><div class="draft-editor-frame">
    <div class="draft-toolbar" role="group" aria-label="Text formatting">${controls.map(([cmd,label,icon]) =>
      `<button type="button" data-action="format-draft" data-command="${cmd}" aria-label="${label}" title="${label}">${icon}</button>`).join('')}</div>
    <div id="${id}" class="rich-body" role="textbox" aria-multiline="true" aria-labelledby="${id}-label" contenteditable="true">${initialEditorBody(draft,text,formatting)}</div></div></div>`;
}

function renderEditDraft(draft) {
  const {subject = draft.subject || '', text = draft.text || draft.body || ''} = state.draftEdit;
  return `<form id="edit-draft-form">${draft.channel === 'whatsapp' ? '' : `<label class="field">Subject<input name="subject" maxlength="500" value="${escape(subject)}"></label>`}
    ${richEditor(draft, text, state.draftEdit.formatting, 'draft-rich-body')}
    <div class="form-actions">${typeof draft.original?.text === 'string' ? '<button type="button" data-action="revert-edit-draft">Revert to original</button>' : ''}<button type="button" data-action="cancel-edit-draft">Cancel</button><button class="primary" type="submit">Save draft</button></div></form>`;
}

function applyDraftFormat(command, control) {
  const editor = control.closest('.draft-editor-frame').querySelector('.rich-body');
  const selection = window.getSelection();
  if (!editor || !selection.rangeCount || !editor.contains(selection.anchorNode) || !editor.contains(selection.focusNode)) {
    notice('Select the draft text to format.', 'info');
    return;
  }
  const range = selection.getRangeAt(0).cloneRange();
  let url;
  if (command === 'createLink') {
    const supplied = window.prompt('Link URL', 'https://');
    if (!supplied) return;
    url = safeURL(supplied);
    if (!url) { notice('Enter a valid HTTP or HTTPS link.', 'error'); return; }
  }
  editor.focus();
  selection.removeAllRanges();
  selection.addRange(range);
  document.execCommand('styleWithCSS', false, false);
  if (url && range.collapsed) document.execCommand('insertHTML', false, '<a href="' + escape(url) + '">' + escape(url) + '</a>');
  else document.execCommand(command, false, url);
  editor.dispatchEvent(new Event('input', {bubbles:true}));
}

const buyingSignalSummaries = {
  ai_investment: 'The company is investing in AI',
  dependency_maintenance: 'Public dependencies may need an update',
  eng_hiring: 'The company is hiring engineering staff',
  funding: 'Recent funding may support new priorities',
  funding_round: 'Recent funding may support new priorities',
  leadership_change: 'The company appointed a technology leader',
  legacy_migration_hiring: 'Hiring to modernise older technology systems',
  legacy_stack_hiring: 'Hiring to modernise older technology systems',
  missing_role: 'Hiring points to developer support needs',
  named_migration: 'A migration project is underway or planned',
  new_tech_eng_leader: 'The company appointed a technology leader',
  outage_incident: 'Reported disruption may prompt reliability work',
};

function buyingSignalSummary() {
  const signals = evidence().filter(card => card.devin_relevance !== 'no').map(card => card.signal);
  const triggers = (whyNowRows() || []).filter(row => row.devin_relevance !== 'no').map(row => row.trigger);
  const descriptions = [...new Set([...signals, ...triggers].map(signal => buyingSignalSummaries[signal]).filter(Boolean))].slice(0, 2);
  if (!descriptions.length) {
    const hasReasons = state.view?.report_summary?.why_now?.some(row => row.devin_relevance !== 'no' && (row.reason || row.claim));
    return hasReasons ? '<p>See sourced developments under Why now</p>' : '<p>No buying signals in saved research</p>';
  }
  return descriptions.length === 1 ? `<p>${escape(descriptions[0])}</p>`
    : `<ul class="metric-signals">${descriptions.map(text => `<li>${escape(text)}</li>`).join('')}</ul>`;
}

function compactHeadcount(value) {
  return String(value).replace(/^(?:more than|over)\s+([\d,]+)(?:\s+employees)?$/i,
    (_, count) => count.replaceAll(',', '') + '+');
}

function renderResearchMetrics() {
  const summary = state.view?.evidence || {};
  const employeeInput = (trace().deal_size?.inputs || []).find(item => item.name === 'employees');
  const snapshotEmployee = state.view?.ai_overview?.snapshot_metrics?.find(row => row.label === 'Employees')?.value;
  const employeeValue = /\d/.test(String(snapshotEmployee ?? '')) ? snapshotEmployee
    : state.view?.company?.account_details?.employee_count?.value ?? employeeInput?.value;
  const employees = employeeValue == null ? 'Unknown' : typeof employeeValue === 'number' ? employeeValue.toLocaleString('en-US') : employeeValue;
  const industry = state.view?.company?.account_details?.industry;
  const peers = lookalikeRows();
  return `<div class="metrics report-metrics account-summary-metrics" role="group" aria-label="Account summary metrics">
    <div class="metric"><div class="eyebrow">Company size</div><div class="metric-facts"><p>Employees <strong>${escape(compactHeadcount(employees))}</strong></p><p>Annual revenue <strong>${escape(annualRevenueMetricText())}</strong></p></div></div>
    <div class="metric metric-industry"><div class="eyebrow">Industry</div><strong>${escape(normalizeResearchText(safeURL(industry?.url) && industry.value || 'Unknown'))}</strong>
      ${source(industry?.url, industry?.event_date)}</div>
    <div class="metric"><div class="eyebrow">Buying signals</div><strong class="buying-signal-strength">${summary.drafts_enabled_by_default === undefined ? 'Not assessed' : summary.drafts_enabled_by_default ? 'Strong' : 'Light-touch'}</strong>${buyingSignalSummary()}</div>
    <div class="metric"><div class="eyebrow">ICP match</div><strong>${escape(label(summary.icp_strength || 'Unknown'))}</strong><p>${peers.length ? peers.map(row => link(row.url, row.name)).join(', ') : 'No close customer match.'}</p></div>
  </div>`;
}

function renderKeyInsight() {
  const cards = evidence().filter(card => card.devin_relevance !== 'no');
  const saved = cards.find(card => card.suggested_pilot && card.devin_relevance === 'yes');
  const pilots = [
    [/\bintegrat\w*|\bconnectors?\b|\bAPIs?\b/i, 'Have Devin reproduce one recurring integration issue, add a regression test, and prepare a fix for review.'],
    [/\bmigrat\w*|\bmoderni[sz]\w*|\blegacy\b|\bupgrad\w*|\bdependenc\w*/i, 'Have Devin upgrade one component, add tests for its existing behaviour, and prepare the change for review.'],
    [/\bflaky\b|\bregression\b|\btests?\b|\btest coverage\b/i, 'Have Devin add regression tests for one critical workflow and submit them for an engineer to review.'],
    [/\bdocumentation\b|\brunbooks?\b|\bonboarding\b/i, 'Have Devin update one developer setup guide and add a working example an engineer can verify.'],
    [/\bincidents?\b|\breliability\b|\bon.call\b|\boutages?\b/i, 'Have Devin reproduce one recurring failure and add a test that catches it before deployment.'],
    [/\bhiring\b|\bcapacity\b|\bbacklog\b|\bmaintenance\b/i, 'Have Devin take one maintenance ticket from the engineering backlog and submit a tested fix for review.'],
  ];
  const pains = (state.view?.report_summary?.pain_points || []).filter(row => row.devin_relevance !== 'no');
  const reasons = (state.view?.report_summary?.why_now || whyNowRows() || []).filter(row => row.devin_relevance !== 'no');
  const facts = [...pains.map(row => ({text: [row.claim, row.inference].join(' '), source: row})),
    ...cards.map(card => ({
      text: [card.suggested_pilot, card.why_it_matters, label(card.signal), ...(card.sources || []).map(row => row.claim)].join(' '),
      source: card.sources?.[0],
    })),
    ...reasons.map(row => ({text: [row.reason, row.claim, row.text].join(' '), source: row}))];
  let proposal = saved?.suggested_pilot;
  let citation = saved?.sources?.[0];
  if (!proposal) {
    for (const row of facts) {
      const match = pilots.find(([pattern]) => pattern.test(row.text));
      if (!match) continue;
      proposal = match[1];
      citation = row.source;
      break;
    }
  }
  if (!proposal) proposal = 'Have Devin take one recurring maintenance task identified by the engineering owner and submit a tested change for review.';
  return renderUseCase(proposal, source(citation?.linked_url || citation?.url, citation?.event_date));
}

function renderUseCase(proposal, citation) {
  const task = plainPilotProposal(proposal).replace(/^Have Devin\s+/i, '');
  return `<div class="use-case-heading"><h4>Top Devin use case</h4><span class="hypothesis-label">Hypothesis</span></div>
    <p data-commentable data-section="suggested-play">${researchProse(capitalize(task))}</p>${citation}`;
}

function plainPilotProposal(task) {
  return String(task ?? '')
    .replace(/^In (?:the )?developer documentation repository,\s*add a worked example\b/i,
      'Have Devin add a step-by-step example to the developer docs')
    .replace(/\bworked example\b/gi, 'step-by-step example')
    .replace(/\bone existing coding-agent connector accesses\b/gi, 'an existing AI coding tool connects to')
    .replace(/\bthe sandbox\b/gi, 'the test environment')
    .replace(/Deliver the change as a pull request for an engineer to review\./gi, 'An engineer would review the proposed change.');
}

// Older reports repeat the company name before each sourced profile fact.
function briefSentence(text) {
  const first = /^(.+?) (?:was founded in|operates in|offers|is headquartered in) /.exec(text);
  if (!first) return text;
  const clauses = text.split('. ' + first[1] + ' ');
  if (clauses.length < 2) return text;
  const joined = clauses.length === 2 ? clauses.join(' and ')
    : clauses.slice(0, -1).join(', ') + ', and ' + clauses.at(-1);
  return joined.replace(/operates in financial platform\b/i, 'operates a financial platform');
}

function renderAccountOverview() {
  const overview = state.view?.company?.account_overview;
  if (!overview?.text) return '';
  const citations = (overview.sources || []).map(row => {
    const text = `${row.label || 'Source'}${datedDay(row.event_date) ? `, ${row.event_date}` : ''}`;
    return link(row.url, text, 'source');
  }).join('');
  return `<div class="claim account-overview" data-commentable data-section="brief-description"><p>${researchText(briefSentence(overview.text),'brief-description')}</p><div>${citations}</div></div>`;
}

function quickAnswer(claim) {
  const pair = /^([^?]+\?)\s+(.+)$/su.exec(claim.trim());
  if (pair) return [pair[1].replace(/^(?:Q|Question):\s*/i, ''), pair[2].replace(/^(?:A|Answer):\s*/i, '')];
  const topics = [
    [/deployment velocity|productivity|time sav|faster|measured impact/i, 'What impact has AI had on delivery?'],
    [/governance|human review|permissions|controls/i, 'How is AI use governed?'],
    [/employee|engineer|staff|internal|workforce/i, 'How do employees use AI?'],
    [/customer|merchant|customer-facing/i, 'How do customers use AI?'],
    [/model|platform|tool/i, 'What AI tools does the company use?'],
  ];
  const heading = topics.find(([pattern]) => pattern.test(claim))?.[1];
  return [heading || 'What has the company reported about AI?', claim];
}

// Compare destinations per finding, keeping article paths and meaningful query parameters.
function citationKey(value) {
  const href = safeURL(value);
  if (!href) return null;
  const url = new URL(href);
  for (const key of [...url.searchParams.keys()]) {
    if (/^utm_|^(?:trk|fbclid|gclid)$/i.test(key)) url.searchParams.delete(key);
  }
  url.pathname = url.pathname.replace(/\/$/, '');
  return url.href;
}

function withoutRepeatedLinks(text, cited) {
  return text.replace(inlineSourceLinks, (match, markdownURL, plainURL) => {
    const url = markdownURL || plainURL.replace(/[.,;:!?]+$/u, '');
    if (!cited.has(citationKey(url))) return match;
    if (!markdownURL) return plainURL.slice(url.length);
    const caption = match.slice(1, match.indexOf('](')).trim();
    const host = new URL(url).hostname.replace(/^www\./i, '');
    return /^(?:https?:\/\/|www\.)/i.test(caption) || caption.toLowerCase() === host ||
      caption === sourceLabel(url) ? '' : caption;
  }).replace(/\s*\(\s*\)/gu, '').replace(/\s+([.,;!?])/gu, '$1').trim();
}

function reportBullets(rows, section, empty = '', date = reportDate) {
  const items = newestFirst((rows || []).filter(row => row.claim), date).map(row => {
    const profile = row.source_kind?.startsWith('Imagine.ai profile');
    const linked = safeURL(row.linked_url);
    const original = linked && !/(^|\.)imagine\.ai$/i.test(new URL(linked).hostname) ? linked : '';
    const primary = original || (profile ? '' : row.url);
    const cited = new Set();
    const citation = [primary, ...(row.citations || [])].map((url, index) => {
      const key = citationKey(url);
      if (!key || cited.has(key)) return '';
      cited.add(key);
      return source(url, index === 0 ? row.event_date : null,
        index === 0 && row.source_kind === 'Tavily search excerpt' ? 'search excerpt' : null);
    }).join('');
    const text = withoutRepeatedLinks(row.claim, cited);
    const when = !citation && datedDay(row.event_date) ? `<time datetime="${escape(row.event_date)}">${escape(row.event_date)}</time>` : '';
    const id = findSummaryFact(row)?.id;
    let content;
    if (section === 'ai-answers') {
      const [question, answer] = quickAnswer(text);
      content = `<p><strong>${escape(question)}</strong></p><p>${researchProse(answer)}</p>`;
    } else if (section === 'partners' && row.partner_name) {
      const relationship = row.relationship_label ? ` — ${escape(row.relationship_label)}` : '';
      content = `<p><strong>${escape(row.partner_name)}</strong>${relationship}</p>`;
    } else {
      const claim = section === 'ai-intro' ? researchProse(text) : researchText(text, section);
      content = `<p>${claim}</p>`;
    }
    return `<li class="report-bullet" data-commentable data-section="${escape(section)}"${id ? ` data-fact-id="${escape(id)}"` : ''}>
      ${content}${citation}${when}</li>`;
  });
  return items.length ? `<ul class="report-bullets">${items.join('')}</ul>` : empty ? `<p class="muted">${escape(empty)}</p>` : '';
}

function lintReportCoverage() {
  if (trace().mode !== 'live') return [];
  const overview = state.view?.ai_overview || {};
  const {keys, reports} = reportContacts(overview, overview.sections || {});
  const people = reportChartRows(overview, [...keys, ...reports]);
  const gaps = [];
  if (!annualRevenueRow()) gaps.push('Annual revenue has no verified figure.');
  if (!aiPartners().length) gaps.push('No cited AI provider relationship was identified.');
  if (!lookalikeRows().length) gaps.push('No documented client match was identified.');
  if (!people.some(person => people.some(manager => manager.id !== person.id &&
      (person.reports_to === manager.id || person.possible_reports_to === manager.id)))) {
    gaps.push('No reporting relationship between two named people was identified.');
  }
  return gaps;
}

function renderSummarySection() {
  const sections = state.view?.company?.sections || {};
  const overview = state.view?.ai_overview;
  const summary = state.view?.report_summary;
  const intro = overview?.sections?.intro?.filter(row => row.quote || ['Imagine.ai profile excerpt', 'OpenAI web search'].includes(row.source_kind));
  const brief = reportBullets(intro?.map(row => ({...row, claim: briefSentence(row.claim || '')})), 'brief-description') || renderAccountOverview()
    || (sections['What they build'] || []).slice(0, 1).map(row => summaryClaimHTML(row, 'brief-description')).join('')
    || '<p class="muted">No sourced company description found.</p>';
  const whyNow = whyNowReport(renderWhyNow);
  const task = summary?.devin_use_case?.task ? summary.devin_use_case : null;
  const pains = summary?.pain_points?.length
    ? reportCard('Top pain points and signals', summary.pain_points, 'inferred-pain-points', '')
    : `<div class="detail-card">${renderEvidence(true)}</div>`;
  const gaps = lintReportCoverage();
  return renderAccountNextStep(task, !Array.isArray(summary?.pain_points)) + renderResearchMetrics()
    + reportPanel('summary', '1. Summary', `
      <div class="summary-description">${brief}</div>
      ${gaps.length ? `<details class="small"><summary>Research gaps (${gaps.length})</summary><ul>${gaps.map(gap => `<li>${escape(gap)}</li>`).join('')}</ul></details>` : ''}
      <div class="summary-card-grid">
        <section class="detail-card"><h3>Why now</h3>${whyNow}</section>
        ${pains}
        <section class="detail-card"><h3>Similarity to current clients</h3>${renderSimilarAccounts()}</section>
        ${renderAIPartners()}
      </div>`);
}

function renderAccountNextStep(task, useSavedPilot) {
  const eligible = orderedContacts().filter(row => row.name && !row.deprioritised_reason && !['connector', 'security_risk'].includes(row.centre));
  const owner = eligible.find(row => row.include_in_plan !== false) || eligible[0];
  const signal = useSavedPilot && evidence().find(row => row.devin_relevance === 'yes' && row.suggested_pilot);
  const pilot = task?.task || signal?.suggested_pilot;
  const conditionalPilot = !pilot && evidence().find(card => card.devin_relevance !== 'no' && card.suggested_pilot)?.suggested_pilot;
  const route = state.view?.company?.route_display;
  const warm = route?.category === 'warm_intro' && route.detail?.startsWith('via ');
  const clientSource = trace().client_evidence_url;
  const company = trace().input?.name || state.view?.company?.display_name || 'This account';
  const action = clientSource ? `${company} is an existing client. Check the CRM for account details before reaching out.`
    : pilot && owner
    ? `${warm ? `Ask for an introduction to ${owner.name} ${route.detail}` : `Contact ${owner.name}`} about the proposed pilot.`
    : owner ? `Confirm engineering priority with ${owner.name}`
      : pilot ? 'Identify the owner of the proposed pilot before drafting outreach.'
        : 'Identify the engineering owner and confirm a priority before drafting outreach.';
  const citation = task?.url ? source(task.url, task.event_date)
    : signal?.sources?.[0]?.url ? source(signal.sources[0].url, signal.sources[0].event_date) : '';
  return `<section class="detail-card summary-next-step" data-commentable data-section="next-action">
    <div><h3 class="next-step-label">Next step</h3><p class="next-step-action">${escape(action)}</p>${clientSource ? link(clientSource, 'Client evidence', 'source') : ''}</div>
    ${owner ? outreachButton(owner, 'primary next-step-cta') : ''}
    <div class="next-step-use-case">
        ${pilot || conditionalPilot ? renderUseCase(pilot || conditionalPilot, citation) : renderKeyInsight()}
        ${task?.example && safeURL(task.example.url) ? link(task.example.url, `Devin customer example · ${task.example.name}`, 'source') : ''}
        ${task?.capability && safeURL(task.capability.url) ? link(task.capability.url, task.capability.label, 'source') : ''}
    </div></section>`;
}

function renderTechStack() {
  const rows = state.view?.company?.tech_stack ?? trace().tech_stack ?? [];
  const lifecycle = state.view?.evidence?.tech_stack || [];
  if (!rows.length) {
    return lifecycle.length ? `<h4>Published lifecycle context</h4>${reportBullets(lifecycle, 'tech-stack')}`
      : '<p class="muted">No technology mentions supplied for this research.</p>';
  }
  return `<ul class="report-bullets">${rows.map(row => {
    const url = factURL(row);
    const reference = row.lifecycle && factURL(row.lifecycle);
    return `<li>${link(url, row.name)}${reference && reference !== url ? ' · ' + link(reference, 'Lifecycle reference', 'source') : ''}</li>`;
  }).join('')}</ul>`;
}

function lookalikeRows() {
  return state.view?.evidence?.lookalike_rows ?? (state.view?.evidence?.lookalike ? [state.view.evidence.lookalike] : []);
}

function fixtureNote(rows) {
  return (rows || []).some(row => row.mock_label) ?
    '<p class="small muted">Includes demo fixture data — verify before use.</p>' : '';
}

function renderSimilarAccounts() {
  const rows = lookalikeRows();
  if (!rows.length) return '<p class="muted">No won-account records available for this research.</p>';
  return `<ul class="report-bullets">${rows.map(row => `<li class="report-bullet"><strong>${link(row.url,row.name)}.</strong> ${researchText(row.work_summary,'similar-accounts') || 'No completed play supplied.'}
      ${datedDay(row.work_date) ? `<time class="small muted" datetime="${escape(row.work_date)}">${escape(row.work_date)}</time>` : ''}
      ${row.label === 'Published Devin customer story' ? `<span class="small muted">${escape(row.why)}</span>` : ''}</li>`).join('')}</ul>
    ${fixtureNote(rows)}`;
}

function crmItems(items, empty) {
  return items?.length ? `<ul class="plain-list">${items.map(item => `<li>${researchProse(item)}</li>`).join('')}</ul>` : `<p class="muted">${empty}</p>`;
}

function crmFixtureNote() {
  const crm = state.view?.company?.crm || {};
  const mock = crm.notes_label === 'Mock fixture'
    || (crm.relationships || []).some(row => row.label === 'Mock fixture')
    || (crm.prior_touches || []).some(row => row.label === 'Mock fixture');
  return mock ? '<p class="small muted">Includes demo fixture data — verify before use.</p>' : '';
}

function renderInternalInfo() {
  const notes = state.view?.company?.proprietary_info;
  const touches = state.view?.company?.crm?.prior_touches || [];
  return `<div class="detail-report-grid internal-data-grid">${crmFixtureNote()}
    ${notes ? `<section class="detail-card"><h3>Private CRM notes</h3><p class="crm-notes">${escape(notes)}</p></section>` : ''}
    <section class="detail-card"><h3>Prior touches</h3>${touches.length ? `<div class="table-wrap report-table-wrap" role="region" aria-label="Prior touches" tabindex="0"><table class="report-table"><thead><tr>${['Date','Type','Owner','What','Outcome'].map(text => `<th scope="col">${text}</th>`).join('')}</tr></thead><tbody>
      ${touches.map(row => `<tr><td>${escape(row.date)}</td><td>${escape(row.type)}</td><td>${escape(row.owner)}</td><td>${escape(row.what)}${row.contact ? `<p class="small">Contact: ${escape(row.contact)}</p>` : ''}</td><td>${escape(row.outcome)}</td></tr>`).join('')}
      </tbody></table></div>` : '<p class="muted">No prior-touch records supplied by the CRM.</p>'}</section>
    <section class="detail-card"><h3>Existing CRM relationships</h3>${crmRelationships().length ? renderCRMRelationships() : '<p class="muted">No CRM relationships supplied for this research.</p>'}</section>
  </div>`;
}

function crmRelationships(contact) {
  const rows = state.view?.company?.crm?.relationships || [];
  return contact ? rows.filter(row => row.name.trim().toLocaleLowerCase() === contact.name.trim().toLocaleLowerCase()) : rows;
}

function renderCRMRelationships() {
  const rows = crmRelationships();
  const showNotes = trace().demo_fixture && rows.some(row => row.rep_notes?.length);
  const columns = ['Name', 'Role', 'Status', 'Owner'];
  if (showNotes) columns.push('Rep notes');
  return `<div class="table-wrap report-table-wrap" role="region" aria-label="CRM relationships" tabindex="0"><table class="report-table"><thead><tr>${columns.map(text => `<th scope="col">${text}</th>`).join('')}</tr></thead><tbody>
    ${rows.map(row => `<tr><td>${escape(row.name)}</td><td>${researchProse(row.role)}</td><td>${escape(label(row.status))}</td><td>${escape(row.owner)}</td>${showNotes ? `<td>${escape((row.rep_notes || []).join(' '))}</td>` : ''}</tr>`).join('') || '<tr><td colspan="4">No CRM relationships supplied for this research.</td></tr>'}</tbody></table></div>`;
}

function draftFailureNotice() {
  const status = trace().pipeline_status?.drafts;
  if (!status || status === 'complete' || status === 'pending') return '';
  if (status === 'deferred') return `<p class="panel" role="status">AI analysis could not finish. Available
    research is saved. Start a new run to retry the unfinished steps.</p>`;
  return `<p class="panel" role="status">Outreach drafts are unavailable. Your account research is saved.
    Choose <strong>Draft outreach</strong> on a contact card to retry.</p>`;
}

function renderResearch() {
  const previous = researchClaims;
  researchClaims = new Map();
  try {
    return `${accountHeading({showRoute:true, showRerun:true, displayName:state.view?.company?.display_name,
      action:trackButton(runID(), trace().company_identity?.account_key || accountKey(trace().input?.name, trace().input?.domain))})}<div class="layout">${railHTML()}<section id="research-content">
    ${draftFailureNotice()}
    ${trace().synthesis_status ? `<div class="research-part-status"><p class="muted">${escape(trace().synthesis_status)}</p>${researchPartStatus('summary', 'Summary')}</div>` : ''}
    ${renderSummarySection()}
    ${reportPanel('detail','2. Company Overview',renderDetailedReport())}
    ${reportPanel('ai-overview','3. AI Overview',renderAIOverview())}
    ${reportPanel('internal','4. Internal Data',renderInternalInfo())}
    ${sourcesTable(true)}
    <p class="report-help">Highlight information to add a note or send feedback.</p></section></div>`;
  } finally {
    researchClaims = previous;
  }
}

function reportDetailTable(title, columns, rows, empty) {
  return `<div class="table-wrap report-table-wrap" role="region" aria-label="${escape(title)}" tabindex="0">
    <table class="report-table"><thead><tr>${columns.map(name => `<th scope="col">${escape(name)}</th>`).join('')}</tr></thead>
    <tbody>${rows.join('') || `<tr><td colspan="${columns.length}">${escape(empty)}</td></tr>`}</tbody></table></div>`;
}

function reportCard(title, rows, section, empty, extra = '') {
  return `<section class="detail-card"><h3>${escape(title)}</h3>${reportBullets(rows, section, extra ? '' : empty)}${extra}</section>`;
}

const snapshotLabels = ['Employees', 'Technology spend', 'AI/ML headcount', 'Who owns AI', 'Platform', 'Models', 'Reach', 'Use cases'];

function snapshotText(value) {
  return String(value ?? '').replace(inlineSourceLinks, (_, markdownURL, plainURL) =>
    markdownURL ? '' : (plainURL.match(/[.!?]$/)?.[0] || ''))
    .replace(/\(\s*\)|\[\s*\]/g, '').replace(/\s+([.,])/g, '$1').trim();
}

function renderReportSnapshot(rows) {
  const byLabel = new Map(rows.map(row => [row.label, row]));
  const partners = aiPartners();
  for (const [label, field] of [['Platform', 'platforms'], ['Models', 'models']]) {
    const saved = byLabel.get(label)?.value;
    if (saved && !/^(?:unknown|no sourced value|not disclosed|not reported|not confirmed|n\/a)[. ]*$/i.test(String(saved).trim())) continue;
    const names = [...new Set(partners.flatMap(row => row[field]))];
    if (names.length) byLabel.set(label, {value:names.join(', '), context:'Reported use and integrations from AI partners'});
  }
  return `<section class="detail-card report-snapshot" id="report-snapshot" aria-labelledby="heading-snapshot">
    <h3 id="heading-snapshot">Snapshot</h3>
    <dl class="snapshot-grid">${snapshotLabels.map(label => {
      const row = byLabel.get(label);
      const value = snapshotText(row?.value);
      const undisclosed = /^not disclosed(?:\s*est)?\.?$/i.test(value);
      const context = snapshotText(row?.context);
      return `<div class="snapshot-metric"><dt>${escape(label)}</dt>
        <dd class="snapshot-value">${undisclosed ? 'Not disclosed' : escape((label === 'Employees' ? compactHeadcount(value) : value) || 'No sourced value')}${!undisclosed && row?.badge ? tag(row.badge) : ''}</dd>
        ${context ? `<dd class="snapshot-context">${escape(context)}</dd>` : ''}
      </div>`;
    }).join('')}</dl></section>`;
}

const businessGroups = {
  company: [
    ['Company at a glance', /\b(?:founded|established|headquartered|based in)\b/i, 1],
    ['Main value proposition', /\b(?:helps?|enables?|lets?|allows?|designed to|value proposition)\b/i, 1],
    ['Key products and metrics', /\b(?:products?|services?|platform|payments|accounts|customers|transactions?|merchants|users|employees)\b/i, 2],
    ['Business model', /\b(?:business model|revenue model|earn(?:s|ed)? fees|subscription|pricing|moneti[sz]|transaction fees?|interchange)\b/i, 1],
    ['Main leaders', /\b(?:leadership|CEO|CFO|COO|CTO|CIO|chief|co-founder|executive officer)\b/i, 1],
  ],
  industry: [
    ['Key competitors', /\b(?:compet\w*|rivals?|peers?|similar valuation|alternative providers?)\b/i, 3],
    ['Market position', /\b(?:market share|position\w*|leading|largest|rank\w*|segment|serves|market leader)\b/i, 2],
    ['Industry-wide news', /\b(?:industry-wide|sector-wide|regulat\w*|adoption|trends?|market growth|policy|headwinds?|tailwinds?|forecast\w*)\b/i, 2],
  ],
  financial: [
    ['Latest funding round', /\b(?:series\s+[A-Z]|funding (?:round|stage)|financing round|seed round|venture round|initial public offering)\b/i, 1],
    ['Latest revenue growth', /\b(?:revenue|income|sales|ARR)\b.*\b(?:grew|growth|up|down|rose|increased|fell|YoY|year[- ]on[- ]year|year[- ]over[- ]year)\b|\b(?:growth|increase|decline)\b.*\b(?:revenue|income|sales|ARR)\b/i, 1],
    ['Other financial metrics', /./, 4],
  ],
  news: [
    ['Market expansion', /\b(?:enter(?:s|ed|ing)?|expand\w*|new market|market launch|new office|cross-border expansion|licen[cs]e)\b/i, 2],
    ['Product expansions', /\b(?:launch\w*|roll(?:ed|s)? out|unveil\w*|introduc\w*|release\w*|feature|product expansion)\b/i, 2],
    ['AI news', /\b(?:AI|artificial intelligence|agentic|machine learning|Claude|Gemini)\b/i, 2],
    ['New or key partnerships', /\b(?:partner\w*|collaborat\w*|joint venture|teamed up|agreement|alliance)\b/i, 2],
  ],
};

function financialPeriod(row) {
  const claim = row.claim;
  const fiscal = /\b(?:FY\s*|fiscal(?: year)?\s+)(20\d{2})\b/i.exec(claim);
  const quarter = /\bQ([1-4])\s*(?:FY\s*)?(20\d{2})\b/i.exec(claim);
  const half = /\bH([12])\s*(?:FY\s*)?(20\d{2})\b/i.exec(claim);
  if (quarter) return `${quarter[2]}-${String(Number(quarter[1]) * 3).padStart(2, '0')}-28`;
  if (half) return `${half[2]}-${half[1] === '1' ? '06-30' : '12-30'}`;
  return fiscal ? `${fiscal[1]}-12-31` : datedDay(row.event_date) ? row.event_date.slice(0, 10) : '';
}

function researchPartStatus(part, title) {
  const execution = trace().research_execution;
  let status = execution?.sections?.[part];
  if (execution?.state === 'interrupted' && status !== 'ready') status = 'gap';
  if (!status) {
    if (part === 'summary') {
      status = trace().synthesis_status ? 'gap' : 'ready';
    } else if (part === 'ai_overview') {
      const overview = trace().ai_overview;
      const available = overview?.snapshot_metrics?.length || Object.entries(overview?.sections || {})
        .some(([key, rows]) => key !== 'questions' && rows?.length);
      status = available && !overview?.status ? 'ready' : 'gap';
    } else {
      status = state.view?.business_report?.sections?.[part]?.length ? 'ready' : 'gap';
    }
  }
  if (state.settings.offline || trace().mode !== 'live' || !trace().input?.domain || status !== 'gap') return '';
  const busy = execution?.state === 'running';
  return `<button class="retry-report-part" data-action="retry-report-section" data-section-id="${escape(part)}"
    ${busy ? 'disabled' : ''}>Retry ${escape(title)}</button>`;
}

function groupedBusinessCard(id, title, rows) {
  const definitions = businessGroups[id];
  if (!definitions) return reportCard(title, rows, `detailed-${id}`, 'No sourced findings for this section.');
  const priorities = {company:[0, 4, 3, 1, 2], industry:[0, 2, 1], financial:[0, 1, 2], news:[3, 2, 0, 1]}[id];
  const groups = definitions.map(() => []);
  const ungrouped = [];
  for (const row of rows) {
    if (!row.claim || (id === 'news' && /\b(?:series\s+[A-Z]|funding round|valuation)\b/i.test(row.claim.split(/(?<=\.)\s+/)[0]))) continue;
    const group = priorities.find(index => definitions[index][1].test(row.claim));
    if (group !== undefined) groups[group].push(row);
    else if (id === 'company') groups[2].push(row);
    else ungrouped.push(row);
  }
  const content = definitions.map(([heading, , limit], index) => {
    const date = row => id === 'financial' && index !== 0 ? financialPeriod(row) :
      reportDate(row) || (id === 'financial' ? financialPeriod(row) : '');
    let items = newestFirst(groups[index], date);
    if (id === 'financial' && index === 2) {
      const seen = new Set();
      items = items.filter(row => {
        const kind = /\b(?:net income|net profit|total income|net interest margin|capital ratio|EBITDA|annualized revenue|annualised revenue|ARR|revenue|profit|assets|deposits|dividends?|cash flow)\b/i.exec(row.claim)?.[0].toLowerCase();
        if (kind && seen.has(kind)) return false;
        if (kind) seen.add(kind);
        return true;
      });
    }
    return items.length ? `<section class="business-group"><h4>${heading}</h4>${reportBullets(items.slice(0, limit), `detailed-${id}`, '', date)}</section>` : '';
  }).join('');
  return `<section class="detail-card"><h3>${title}</h3>
    ${content || reportBullets(ungrouped, `detailed-${id}`, 'No sourced findings for this section.')}
    ${researchPartStatus(id, title)}</section>`;
}

function renderDetailedReport() {
  const report = state.view?.business_report;
  const headings = [['company', 'Company'], ['industry', 'Industry'], ['financial', 'Financial'], ['news', 'News']];
  const status = report?.status || (!report ? 'Re-run in Live mode to generate the Tavily report.' : '');
  const details = state.view?.company?.account_details || {};
  const coreFacts = (fields) => fields.flatMap(([key, title]) => {
    const row = details[key];
    if (!safeURL(row?.url) || row.value == null) return [];
    const value = typeof row.value === 'number' ? row.value.toLocaleString() : row.value;
    return [{...row, claim: `${title}: ${value}`}];
  });
  const fallback = {
    company: coreFacts([['hq_location', 'Headquarters'], ['employee_count', 'Employees'], ['founded', 'Founded'], ['ceo', 'CEO']]),
    industry: coreFacts([['industry', 'Industry'], ['market_position', 'Market position']]),
    financial: coreFacts([['funding_stage', 'Funding stage']]),
  };
  const overview = state.view?.company?.account_overview;
  const headquarters = details.hq_location;
  const overviewSources = (overview?.sources || []).map(row => safeURL(row.url)).filter(Boolean);
  const atGlance = overview?.founded_year && overview?.services && overview.services.length <= 115
    && headquarters?.value && safeURL(headquarters.url) && overviewSources.length
    ? {claim:`Founded in ${overview.founded_year} and based in ${headquarters.value}, the company offers ${overview.services.replace(/[.!?]+$/, '')}.`,
      url:overviewSources[0], citations:[...new Set([...overviewSources.slice(1), headquarters.url])].filter(url => url !== overviewSources[0])}
    : null;
  return `<div class="detail-report-grid">${status ? `<p class="muted">${escape(status)}</p>` : ''}
    <div class="detail-card-pair">${headings.map(([id, title]) => {
      const rows = report?.sections?.[id]?.length ? report.sections[id] : fallback[id] || [];
      const revenue = id === 'financial' && !report?.sections?.financial?.length && annualRevenueRow();
      const additions = id === 'company' && atGlance ? [atGlance] : revenue ? [{...revenue, claim:annualRevenueText(revenue)}] : [];
      return groupedBusinessCard(id, title, [...additions, ...rows]);
    }).join('')}</div></div>`;
}

function reportContacts(overview, sections) {
  const listed = new Set(overview?.key_contact_ids || []);
  const named = (sections.leadership || []).map(row => row.claim || '').join(' ').toLowerCase();
  const rows = orderedContacts().filter(row => !['connector', 'security_risk'].includes(row.centre) && !row.deprioritised_reason);
  const keys = rows.filter(row => listed.has(row.id) || (
    !Array.isArray(overview?.key_contact_ids) && row.name.includes(' ') && named.includes(row.name.toLowerCase())));
  const reports = new Set(overview?.next_level_contact_ids || state.view?.contacts?.next_level_contacts || []);
  return {keys, reports: rows.filter(row => !keys.includes(row) && reports.has(row.id))};
}

function renderOrgChart(rows) {
  const people = new Set(rows.map(row => row.id));
  const parents = new Map(rows.map(row => {
    const parent = [row.reports_to, row.possible_reports_to].find(id => id !== row.id && people.has(id));
    return [row.id, parent];
  }));
  const visited = new Set();
  function branch(row, hasParent = false) {
    if (visited.has(row.id)) return '';
    visited.add(row.id);
    const children = rows.filter(child => parents.get(child.id) === row.id)
      .map(child => branch(child, true)).join('');
    const inferred = hasParent && !(row.reports_to === parents.get(row.id) && row.reporting_evidence?.url);
    return `<li${inferred ? ' class="inferred-line" title="Inferred reporting line"' : ''}><div class="reporting-node"${row.profileReported ? ' title="Profile-reported role, awaiting verification"' : ''}>
      <strong>${contactProfileLink(row, true)}</strong><p>${escape(normalizeResearchText(row.title))}</p>
      </div>${children ? `<ul class="reporting-tree">${children}</ul>` : ''}</li>`;
  }
  const roots = rows.filter(row => !parents.get(row.id)).map(row => branch(row)).join('');
  const remaining = rows.filter(row => !visited.has(row.id)).map(row => branch(row)).join('');
  return roots || remaining ? `<ul class="reporting-tree">${roots}${remaining}</ul>` : '';
}

// Reconcile the displayed roster with the profile tree before declaring a reporting gap.
function reportChartRows(overview, verified) {
  const rows = new Map(verified.map(person => [person.name.trim().toLowerCase(), {...person, profileReported:person.profile_reported && person.role_status === 'predicted'}]));
  if (!safeURL(overview?.imagine_url)) return [...rows.values()];
  const excluded = new Set(overview.excluded_profile_names || []);
  function visit(node, parent) {
    const name = (node.person || node.name || '').replace(/,\s*(?:(?:group |global )?(?:C[A-Z]{1,3}O|chief\b.*))$/i, '').trim();
    const key = name.toLowerCase();
    let person = rows.get(key);
    // Profile exports can put entire paragraphs or workforce metrics in person fields.
    const title = (node.role || node.detail || '').trim();
    const personLabel = /^(?:[\p{L}\p{M}’'-]+\.?)(?:\s+[\p{L}\p{M}’'-]+\.?){0,7}$/u.test(name)
      && !/\p{L}{2,}\.(?:\s|$)/u.test(name)
      && !/\b(?:employees?|workforce|committee|staff|teams?|managers|workers|officers|roles|identified|given)\b/i.test(name);
    const roleLabel = title && title.length <= 120 && title.split(/\s+/).length <= 16
      && !/(?:https?:|www\.|\]\(|[;%!?]|\.\s+[A-Z]|\b(?:reported|announced|rolled out|retired|had started)\b)/i.test(title);
    if (!excluded.has(key) && (person || (personLabel && roleLabel))) {
      if (!person) {
        person = {id:'profile:' + key, name, title,
          linkedin_url:linkedinProfile(node.url), profileReported:true};
        rows.set(key, person);
      }
      if (!contactLinkedIn(person) && linkedinProfile(node.url)) person.linkedin_url = linkedinProfile(node.url);
      if (parent && !person.reports_to && !person.possible_reports_to) person.possible_reports_to = parent.id;
    }
    for (const child of node.children || []) visit(child, person);
  }
  for (const node of overview.reporting_lines || []) visit(node);
  // Leadership lists can name additional people without specifying their manager.
  for (const node of overview.leadership_people || []) visit(node);
  for (const group of overview.org_groups || []) {
    for (const node of group.people || []) visit(node);
  }
  return [...rows.values()];
}

function renderAIOrgMap(overview, sections) {
  const {keys, reports} = reportContacts(overview, sections);
  const rows = reportChartRows(overview, [...keys, ...reports]);
  const chart = renderOrgChart(rows);
  const organisation = sections.org?.length ? sections.org : (overview?.org_groups || [])
    .filter(group => group.context).map(group => ({claim: group.context, url: group.url}));
  return `<section class="detail-card ai-org-map"><h3>AI Org Map</h3>
    <div class="org-map-columns"><section class="org-map-block"><h4>How engineering is organised</h4>
      ${reportBullets(organisation, 'ai-org', 'No sourced organisation details.')}</section>
    ${chart ? `<section class="org-map-block"><div class="reporting-lines-heading"><h4>Reporting lines</h4><button class="primary" type="button" data-action="navigate" data-screen="contacts">Draft outreach</button></div>
      <p class="small muted">${rows.some(row => row.reports_to || row.possible_reports_to) ? 'Dashed lines show inferred reporting relationships.' : 'No reporting relationship was established between the listed contacts.'}${rows.some(row => row.profileReported) ? ' Additional roles are reported by ' + link(overview.imagine_url, 'Imagine.ai') + ' and await current-role verification.' : ''}</p>${chart}</section>` : ''}</div>
    </section>`;
}

function renderRecentJobPostings() {
  const jobs = newestFirst((state.view?.report_jobs || []).filter(row => safeURL(row.url) && row.title && row.title !== 'View careers page'));
  return `<section class="detail-card"><h3>Recent Job Postings</h3>
    ${jobs.length ? `<ul class="report-bullets">${jobs.map(row => `<li class="report-bullet">${link(row.url, row.title)}
      ${datedDay(row.event_date) ? `<time datetime="${escape(row.event_date)}">${escape(row.event_date)}</time>` : ''}</li>`).join('')}</ul>`
      : '<p class="muted">No matching engineering openings found.</p>'}</section>`;
}

function renderAIOverview() {
  const overview = state.view?.ai_overview;
  const sections = overview?.sections || {};
  const employee = state.view?.company?.account_details?.employee_count;
  const metrics = overview?.snapshot_metrics?.length ? overview.snapshot_metrics
    : (employee?.url && employee.value != null ? [{label: 'Employees',
      value: typeof employee.value === 'number' ? employee.value.toLocaleString() : employee.value, context: employee.event_date}] : []);
  const headings = [
    ['use-cases', 'Internal AI Use Cases'], ['signals', 'Recent Signals'],
  ];
  const internalCases = (sections['use-cases'] || []).filter(row =>
    !/\b(?:customer-facing|for (?:customers|merchants)|(?:customers|merchants) (?:can|use))\b/i.test(row.claim || ''));
  const externalSources = [...new Map((overview?.original_sources || []).filter(row => safeURL(row.url))
    .map(row => [row.url, row])).values()];
  return `<div class="detail-report-grid">
    ${overview?.provider === 'OpenAI web search' ? '<p class="muted">Based on public sources found with OpenAI web search.</p>' : !overview?.imagine_url ? '<p class="muted">Based on available account research.</p>' : ''}
    ${overview?.status ? `<p class="muted">${escape(overview.status)}</p>` : ''}
    ${researchPartStatus('ai_overview', 'AI Overview')}
    ${renderReportSnapshot(metrics)}
    ${reportCard('How They Deploy', sections.deploy, 'ai-deploy', 'No sourced deployment details.')}
    ${renderAIOrgMap(overview, sections)}
    <div class="detail-card-pair">${headings.map(([id, title]) =>
      reportCard(title, id === 'use-cases' ? internalCases : sections[id], `ai-${id}`, 'No sourced findings for this section.')).join('')}
    </div>
    ${renderRecentJobPostings()}
    <section class="detail-card"><h3>Tech stack</h3>${renderTechStack()}</section>
    ${renderMeetingPointers(sections)}
    ${externalSources.length ? `<details class="detail-card detail-disclosure"><summary>Original sources</summary>
      <div class="detail-body"><ul>${externalSources.map(row => `<li>${link(row.url, row.label || sourceLabel(row.url))}</li>`).join('')}</ul></div></details>` : ''}
  </div>`;
}

function renderMeetingPointers(sections) {
  const questionByGap = {
    'what they build': 'Which products or platforms are the biggest engineering priorities right now?',
    'how engineering is organised': 'How are your engineering teams organised, and who owns platform work?',
    'current pressure': 'Which engineering deadlines or backlogs are putting the most pressure on your team?',
    'non-obvious hook': 'What recurring engineering task would you most like to take off your team’s plate?',
  };
  const questions = (sections.questions || []).flatMap(row => {
    const claim = (row.claim || '').trim();
    if (claim.endsWith('?')) return [{...row, claim}];
    const gap = /^No dated source found for:\s*(.+?)\.?$/i.exec(claim);
    const opener = gap && questionByGap[gap[1].toLowerCase()];
    return opener ? [{...row, claim: opener}] : [];
  });
  return `<section class="detail-card meeting-pointers"><h3>Meeting Pointers</h3>
    <div class="meeting-pointer-sections">
      <details class="meeting-pointer-segment" open><summary>Quick Answers</summary>${reportBullets(sections.answers, 'ai-answers', 'No sourced answers for this section.')}</details>
      <details class="meeting-pointer-segment" open><summary>Open Questions</summary>${reportBullets(questions, 'ai-questions', 'No conversation openers surfaced in this research.')}</details>
    </div></section>`;
}

function existingPartners() {
  const supplied = state.view?.company?.partners;
  return Array.isArray(supplied) ? supplied.filter(row => row.name && row.claim && safeURL(row.url)) : [];
}

function aiPartners() {
  const vendors = [
    ['Google Cloud (Gemini)', /\bGemini\b/i],
    ['Google Cloud', /\b(?:Vertex AI|Google Cloud AI)\b/i],
    ['Anthropic (Claude)', /\b(?:Anthropic|Claude(?: Code)?)\b/i],
    ['OpenAI', /\b(?:OpenAI|ChatGPT|GPT-[\w.]+)\b/i],
    ['Microsoft', /\b(?:Azure OpenAI|Azure AI|Microsoft Copilot|GitHub Copilot)\b/i],
    ['NVIDIA', /\bNVIDIA\b/i],
    ['IBM watsonx', /\bwatsonx\b/i],
    ['AWS', /\b(?:Amazon Bedrock|AWS Bedrock|Amazon Q)\b/i],
    ['Cognition (Devin)', /\b(?:Cognition|Devin)\b/i],
  ];
  const partners = new Map();
  const add = (row, label, relationship) => {
    const url = safeURL(row.linked_url) || safeURL(factURL(row));
    if (!url) return;
    const day = datedDay(row.event_date) ? row.event_date : null;
    const prior = partners.get(label);
    const evidence = `${row.name || ''} ${row.claim || ''}`;
    const models = [
      ['Gemini', /\bGemini\b/i], ['Claude', /\bClaude\b/i],
      ['GPT', /\bGPT-[\w.]+\b/i],
    ].filter(([, pattern]) => pattern.test(evidence)).map(([name]) => name);
    const platforms = [
      ['Vertex AI', /\bVertex AI\b/i], ['Azure AI', /\bAzure (?:AI|OpenAI)\b/i],
      ['Amazon Bedrock', /\bBedrock\b/i], ['GitHub Copilot', /\bGitHub Copilot\b/i],
      ['ChatGPT', /\bChatGPT\b/i], ['Claude Code', /\bClaude Code\b/i],
    ].filter(([, pattern]) => pattern.test(evidence)).map(([name]) => name);
    if (relationship === 1 && /\bClaude\b/i.test(evidence) && /\b(?:connector|plugin)\b/i.test(evidence)) {
      platforms.push(/\bconnector\b/i.test(evidence) ? 'Claude connector' : 'Claude plugin');
    }
    const names = {models:[...new Set([...(prior?.models || []), ...models])],
      platforms:[...new Set([...(prior?.platforms || []), ...platforms])]};
    if (prior && (prior.priority > relationship || (prior.priority === relationship && (prior.event_date || '') >= (day || '')))) {
      Object.assign(prior, names);
      return;
    }
    const relationshipLabel = ['Reported technology use', 'Product integration', 'Sourced partnership'][relationship];
    partners.set(label, {...row, url, linked_url:url, event_date:day, priority:relationship,
      ...names, partner_name:label, relationship_label:relationshipLabel, claim:`${label} — ${relationshipLabel}`});
  };
  for (const row of existingPartners()) {
    const vendor = vendors.find(([, pattern]) => pattern.test(row.name));
    if (vendor || /\b(?:artificial intelligence|generative AI|AI platform|AI partner|language model)\b/i.test(row.claim)) {
      add(row, vendor?.[0] || row.name, 2);
    }
  }
  for (const row of state.view?.company?.tech_stack ?? trace().tech_stack ?? []) {
    const vendor = vendors.find(([, pattern]) => pattern.test(row.name || ''));
    if (vendor && row.usage_status === 'confirmed_engineering_use') add(row, vendor[0], 0);
  }
  const profile = state.view?.ai_overview || {};
  // A source-labelled Models snapshot is evidence of reported use, never of a partnership.
  for (const metric of profile.snapshot_metrics || []) {
    if (metric.label !== 'Models' || !metric.value || /\b(?:unknown|unspecified|evaluat\w*|potential|may|plans?|consider\w*|no|not)\b/i.test(metric.value + ' ' + (metric.context || ''))) continue;
    for (const [label, pattern] of vendors) {
      if (pattern.test(metric.value + ' ' + (metric.context || ''))) add({...metric,
        url:metric.url || profile.imagine_url, claim:metric.value + ' ' + (metric.context || '')}, label, 0);
    }
  }
  const overview = profile.sections || {};
  const business = state.view?.business_report?.sections || {};
  for (const row of [...(overview.deploy || []), ...(overview['use-cases'] || []), ...(overview.signals || []),
    ...(business.news || []), ...(business.company || []), ...(overview.answers || []), ...(profile.provider_evidence || [])]) {
    if (!row.claim || /\b(?:evaluat\w*|consider\w*|plans? to|could use|may use|no longer|does not|do not|did not|never)\b/i.test(row.claim)) continue;
    for (const [label, pattern] of vendors) {
      const match = pattern.exec(row.claim);
      if (!match) continue;
      if (label === 'Google Cloud' && /\bGemini\b/i.test(row.claim)) continue;
      const before = row.claim.slice(0, match.index).slice(-120);
      const after = row.claim.slice(match.index + match[0].length);
      const partnership = /\b(?:partner(?:s|ed|ship)? with|collaborat\w+ with)\s+(?:the\s+)?$/i.test(before)
        || /^\s+(?:(?:has|have)\s+)?(?:partner(?:s|ed)?|collaborat\w+) with\b/i.test(after);
      const integration = /\b(?:connector|plugin|available (?:in|through)|product integration)\b/i.test(row.claim);
      const use = /\b(?:uses?|using|powered by|built (?:with|on)|run(?:s|ning)? on|deploy\w*|integrat\w+)\b/i.test(row.claim);
      if (partnership || integration || use) add(row, label, partnership ? 2 : integration ? 1 : 0);
    }
  }
  return [...partners.values()].sort((a, b) => b.priority - a.priority);
}

function renderAIPartners() {
  return `<section class="detail-card" id="report-partners" tabindex="-1"><h3>AI partners</h3>
    ${reportBullets(aiPartners(), 'partners', 'No sourced AI partnerships, integrations, or technology use found.')}</section>`;
}



function renderPartnerEvidence() {
  const partners = state.view.contacts?.partner_evidence || [];
  const findings = partners.filter(row => ['confirmed-with-source', 'possible-unconfirmed'].includes(row.status));
  const crm = state.view.company?.crm || {};
  const partnersInTouch = crm.partner_contacts || [];
  const directory = partnersInTouch.map(partner => `<article class="contact-card contact-row">
    <header><h3>${escape(partner.name)}</h3><p class="contact-title">${escape(partner.company)} · ${escape(partner.role)}</p></header>
    ${contactActions(partner)}
  </article>`).join('');
  const account = trace().input?.name || trace().input?.domain || 'this account';
  const published = existingPartners();
  const publishedList = published.length ? `<details><summary>Published partnerships</summary>
    <div class="detail-body">${reportBullets(published.map(row => ({...row, claim:row.name, partner_name:row.name})), 'partners')}</div></details>` : '';
  const empty = partners.length ?
    `No public sources in this research confirm a partner working with ${account}.` :
    'Partner evidence is not available for this saved research.';
  return `<article class="panel partner-evidence" aria-labelledby="partner-evidence-title">
    <h2 id="partner-evidence-title">Partner evidence</h2>
    ${directory}
    ${publishedList}
    ${findings.length ? `<ul class="partner-list">${findings.map(row => {
      const confirmed = row.status === 'confirmed-with-source';
      const date = confirmed && row.event_date ? new Date(`${row.event_date}T00:00:00Z`) : null;
      const eventDate = date && !Number.isNaN(date.valueOf()) ?
        `<time datetime="${escape(row.event_date)}">${escape(date.toLocaleDateString('en-GB', {
          day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC'
        }))}</time>` : '';
      return `<li class="partner-row">
        <div class="partner-row-heading"><h3>${escape(row.partner)}</h3>${tag(confirmed ? 'Confirmed with source' : 'Possible, not confirmed', confirmed ? 'blue' : 'amber')}</div>
        ${confirmed ? `${row.summary ? `<p>${researchProse(row.summary)}</p>` : ''}
          <div class="partner-source">${safeURL(row.source_url) ? link(row.source_url, 'View source', 'source') : '<span class="small muted">Source unavailable.</span>'}${eventDate}</div>` :
          '<p>A possible link was found, but the work is not confirmed by a dated public source.</p>'}
      </li>`;
    }).join('')}</ul>` : directory || published.length ? '' : `<p>${escape(empty)}</p>`}
  </article>`;
}

function contactBadges(contact) {
  const first = orderedContacts().find(row => row.centre !== 'connector');
  const roleNames = new Map([['economic_buyer','Economic buyer'],['champion','Champion'],['connector','Connector']]);
  const role = roleNames.get(contact.buyer_role) || (contact.centre === 'connector' ? 'Connector' : '');
  const relationship = contact.relationship !== undefined ? contact.relationship : crmRelationships(contact)[0]?.status;
  return `${role ? tag(role) : ''}${tag(label(contact.role_status || 'Role status not supplied'),contact.role_status === 'predicted' ? 'amber' : '')}
    ${contact.centre === 'connector' || relationship ? tag('Existing connection') : ''}
    ${first?.id === contact.id ? tag('Reach out first','green') : ''}`;
}

function contactCardBadges(contact) {
  const predicted = contact.role_status === 'predicted';
  const verification = contact.linkedin_check_inconclusive && contact.role_status !== 'rep-confirmed' ? tag('Company-sourced') : predicted ?
    `<select class="tag amber contact-verification" data-contact-verification="${escape(contact.id)}" aria-label="Role status for ${escape(contact.name)}">
      <option value="predicted">Predicted</option><option value="verified">Verified</option>
    </select>` : ['rep-confirmed', 'confirmed'].includes(contact.role_status) ? tag('Verified','green') : '';
  const sponsor = contact.potential_sponsor ?? (contact.centre === 'executive_sponsor');
  return `${sponsor ? tag('Potential sponsor') : ''}${verification}`;
}

function renderDirectReports(contact) {
  const ids = state.view?.contacts?.direct_reports?.[contact.id];
  const rows = (ids || []).map(person).filter(Boolean);
  const possible = (state.view?.contacts?.possible_reports?.[contact.id] || []).map(person).filter(Boolean);
  const named = row => `${escape(row.name)} — ${researchProse(row.title)}`;
  const count = rows.length + possible.length;
  if (!count) return '';
  return `<details class="contact-card-details contact-direct-reports"><summary>${possible.length ? 'Direct and possible reports' : 'Direct reports'}${ids || count ? ` (${count})` : ''}</summary>
    <div class="detail-body">${rows.length ? `<p>${state.view?.contacts?.possible_reports ? 'Source-backed reporting lines.' : 'Predicted from title hierarchy.'}</p>
      <ul class="plain-list">${rows.map(row => `<li>${named(row)} ${source(row.reporting_evidence?.url, row.reporting_evidence?.event_date)}</li>`).join('')}</ul>` :
      ''}
      ${possible.length ? `<p>Possible next-level contacts (title match)</p><ul class="plain-list">${possible.map(row => `<li>${named(row)}</li>`).join('')}</ul>` : ''}</div></details>`;
}

function outreachButton(contact, className = '') {
  if (contact.deprioritised_reason || contact.centre === 'connector') return '';
  return `<button type="button"${className ? ` class="${className}"` : ''} data-action="send-outreach" data-id="${escape(contact.id)}"${trace().input?.view === 'abm' ? ' disabled' : ''}>Draft outreach</button>`;
}

function contactActions(contact) {
  const id = escape(contact.id);
  const deprioritised = Boolean(contact.deprioritised_reason);
  return `${deprioritised ? `<p class="contact-deprioritised"><strong>Deprioritised:</strong> ${escape(contact.deprioritised_reason)}</p>` : ''}
    <div class="actions contact-actions">
      ${outreachButton(contact, 'primary')}
      ${deprioritised ? `<button data-action="restore-contact" data-id="${id}">Restore</button>` :
        `<button data-action="deprioritise-contact" data-id="${id}" aria-controls="deprioritise-contact-${id}">Deprioritise</button>`}
    </div>
    ${deprioritised ? '' : `<form class="contact-deprioritise-form" id="deprioritise-contact-${id}" data-form="deprioritise-contact-form" data-id="${id}" hidden>
      <label class="field">Reason<input name="reason" required maxlength="1000"></label>
      <div class="actions"><button class="primary" type="submit">Save</button><button type="button" data-action="cancel-deprioritise">Cancel</button></div>
    </form>`}`;
}

function renderContactCard(contact, {id: group, hidden} = {}) {
  const id = escape(contact.id);
  const rank = contactRank(contact);
  const manager = person(contact.reports_to || contact.possible_reports_to);
  return `<article class="contact-card contact-row"${group ? ` data-contact-group="${escape(group)}"` : ''}${hidden ? ' hidden' : ''}>
    <header class="contact-card-head"><div>
    <div class="contact-name">${Number.isFinite(rank) ?
      `<button class="contact-rank" data-action="rank-contact" data-id="${id}" aria-label="Change reach-out rank for ${escape(contact.name)}, currently ${escape(rank)}">${escape(rank)}</button>` : ''}<h3>${contactProfileLink(contact, true)}</h3></div>
    <p class="contact-title">${researchProse(contact.title)}</p></div><div class="tags">${contactCardBadges(contact)}</div></header>
    <p class="small contact-reason">${researchProse(contact.reason || 'No selection reason supplied.')}</p>
    ${manager ? `<p class="small contact-reason">${contact.reports_to && contact.reporting_evidence?.url ? 'Reports to' : 'Possible report to'} <strong>${escape(manager.name)}</strong></p>` : ''}
    ${contactActions(contact)}
    <details class="contact-card-details"><summary>Details</summary><div class="detail-body">${renderContactDetails(contact)}</div></details>
    ${renderDirectReports(contact)}
    </article>`;
}

function renderConnectorPath(contact) {
  const paths = (trace().paths?.connectors || []).filter(row => row.target_id === contact.id ||
    (contact.centre === 'connector' && row.id === contact.id));
  if (paths.length) return paths.map(row => `<h4>${escape(row.name)} can connect us</h4><p>${escape(row.name)} → ${escape(person(row.target_id)?.name || 'Target not supplied')}. ${row.intro_gate ? 'Cleared by Core for an introduction.' : 'Not cleared for an introduction.'}</p>
    <p class="small muted">${escape(row.evidence || 'No path evidence supplied.')}${row.level ? ` · ${escape(row.level)}` : ''}</p>${personSource(row.source,row.event_date) || personSource(row.profile_url)}
    ${!contact.deprioritised_reason && !person(row.target_id)?.deprioritised_reason && !person(row.id)?.deprioritised_reason ?
      renderConnectorMessage(row) : ''}
    `).join('');
  const intro = draftsFor(contact.id).find(row => row.kind === 'intro_note' && !row.collapsed);
  return intro ? `<h4>${escape(intro.recipient)} can connect us</h4><p>Planned introduction via ${escape(intro.recipient)} to ${escape(contact.name)}.</p>` : '';
}

function renderConnectorMessage(path) {
  const draft = sendDraft(path.target_id, path.id);
  if (draft) return `<div class="actions"><button data-action="message-connector" data-id="${escape(path.target_id)}" data-via="${escape(path.id)}">Message ${escape(path.name.trim().split(/\s+/)[0])}</button></div>`;
  return path.intro_gate && !outreachDrafts(path.target_id, path.id).length ?
    '<p class="small muted">No intro drafted for this connector</p>' : '';
}

function renderContactDetails(contact) {
  const related = evidence().filter(card => card.contacts?.includes(contact.id));
  const relationship = contact.relationship !== undefined ? contact.relationship : crmRelationships(contact)[0]?.status;
  const relationshipLabel = contact.relationship_label || crmRelationships(contact)[0]?.label;
  const manager = person(contact.reports_to || contact.possible_reports_to);
  return `<h4>Why this person</h4><ul class="plain-list"><li>${researchProse(contact.reason || 'No reason supplied.')}${personSource(contact.role_source || contact.profile_url || contact.linkedin_url) || '<p class="small muted">Public source not supplied.</p>'}</li>
    ${related.map(card => `<li><p>${escape(evidenceHeadline(card.signal))}</p>${card.why_it_matters ? `<p>${researchProse(card.why_it_matters)}</p>` : ''}${(card.facts || []).map(id => (trace().facts || []).find(fact => fact.id === id)).filter(Boolean).map(fact => sourceForFact(fact)).join('')}</li>`).join('')}</ul>
    <h4>What they likely care about</h4>${crmItems(contact.likely_cares,'No person-specific priorities supplied.')}
    ${renderConnectorPath(contact)}
    <h4>Additional contact context</h4>
    <p class="small muted">Relationship: ${relationship ? escape(label(relationship)) : contact.centre === 'connector' ? 'Existing connection' : 'Not supplied'}${relationshipLabel ? ` · ${escape(relationshipLabel)}` : ''}</p>
    <p class="small muted">Channel: ${contact.channel ? `${escape(label(contact.channel))} (recommended)` : 'Not supplied'}</p>
    <p class="small muted">Last touch: ${contact.last_touch ? [contact.last_touch.date, contact.last_touch.type, contact.last_touch.label, contact.last_touch.owner].filter(Boolean).map(escape).join(' · ') : 'Not supplied by CRM'}</p>
    ${contact.last_touch ? `<p>${escape(contact.last_touch.what)}</p><p>Outcome: ${escape(contact.last_touch.outcome)}</p>` : ''}
    <p class="small">Reporting line: ${manager ? `${contact.reports_to && contact.reporting_evidence?.url ? 'Reports to' : 'Possible report to'} ${escape(manager.name)}.` : 'No named manager supplied.'}</p>
    <p class="small muted">Email: not enriched · Phone: not enriched</p>`;
}

function contactGroups() {
  const groups = Object.fromEntries(Object.entries(state.view?.contacts?.buying_centres || {}).map(([name,rows]) => [name,[...rows]]));
  const connectors = groups.Connectors || [];
  if (connectors.length) groups['Engineering / platform'] = [...(groups['Engineering / platform'] || []),...connectors];
  delete groups.Connectors;
  return groups;
}

function renderContacts() {
  const ae = state.view?.company?.crm?.account_ae;
  const groups = Object.entries(contactGroups()).map(([name, rows], index) => ({id:`group-${index}`, name, rows}));
  const missing = state.view?.contacts?.missing_roles || [];
  const navigation = [['all-contacts','All contacts',contacts().length],
    ...groups.map(({id,name,rows}) => [id,name,rows.length || 'None']),
    ['missing-roles','Missing roles',missing.length]];
  const activeGroup = navigation.some(([id]) => id === state.contactGroup) ? state.contactGroup : 'all-contacts';
  const centre = groups.find(group => group.id === activeGroup);
  const cards = groups.flatMap(group => group.rows.map(contact => ({contact, group})))
    .sort((a, b) => contactRank(a.contact) - contactRank(b.contact));
  return `${accountHeading({showRoute:true})}<div class="contacts-layout">
    <aside class="rail"><section class="rail-section"><h3>Buying centres</h3><nav class="rail-nav" aria-label="Buying centres">
      ${navigation.map(([id,name,count]) => `<button data-action="scroll-group" data-group="${id}"${id === activeGroup ? ' class="selected" aria-current="location"' : ''}>${escape(name)} <span>${escape(count)}</span></button>`).join('')}
    </nav><button data-action="add-contact">Add contact</button></section>
    <section class="rail-section my-notes-panel"><h3>My notes</h3>${notepadHTML()}</section></aside>
    <section id="all-contacts"><section id="contact-list">
    ${cards.map(({contact,group}) => renderContactCard(contact, {
      id:group.id, hidden:Boolean(centre && group !== centre)
    })).join('')}
    <p id="empty-contact-centre" class="empty"${(centre ? centre.rows.length : cards.length) ? ' hidden' : ''}>${centre ? 'No contacts in this buying centre.' : 'No named outreach contacts in this report.'}</p></section>
    ${crmRelationships().length ? `<article class="panel existing-crm-contacts"><h2>Existing CRM Contacts</h2>
      ${crmRelationships().some(row => row.label === 'Mock fixture') ? '<p class="small muted">Includes fictional CRM data.</p>' : ''}
      ${renderCRMRelationships()}
      ${ae ? `<p class="crm-conclusion"><strong>Conclusion</strong> · Ping ${escape(ae)} (AE) for warm intro or collaboration opportunity.</p>` : ''}</article>` : ''}
    ${renderPartnerEvidence()}
    ${renderMissingRoles()}</section>
  </div>`;
}

function routeBanner() {
  const route = trace().route || {};
  const display = state.view?.company?.route_display || {};
  const displayText = [display.label, display.detail].filter(Boolean).join(' · ') || 'Cold outreach';
  return `<div class="route"><strong>${escape(displayText)}</strong><span>${escape(route.reason || '')}</span><span class="muted">Placeholder thresholds</span></div>`;
}

function outreachTarget(contact) {
  return contact?.centre === 'connector' ? person(contactId(nextStep(contact.id) || {}) || contact.linked_intro?.target_contact_id) : contact;
}

function openContactRankDialog(id) {
  const contact = person(id);
  if (!contact) return;
  const options = contacts().map((_, index) => index + 1)
    .map(rank => `<option value="${rank}"${rank === contactRank(contact) ? ' selected' : ''}>${rank}</option>`).join('');
  openDialog('Change reach-out rank',
    `<form id="rank-contact-form" data-id="${escape(id)}"><label class="field">Move ${escape(contact.name)} to rank<select name="rank" required>${options}</select></label>
    <div class="form-actions"><button type="button" data-action="close-dialog">Cancel</button><button class="primary" type="submit">Save</button></div></form>`);
}

const approvalContactIDs = () => [...new Set(selected().map(contact => contact.id))];

function nextStep(id) {
  const contact = person(id);
  const steps = contact?.centre === 'connector' ? state.view.sequence || [] : sequenceFor(id);
  const next = state.view.next_steps?.[id];
  return steps.find(step => step.id === next) || (contact?.centre === 'connector' ? null : steps.find(step => !step.collapsed) || steps[0]);
}

function outreachDrafts(id, via) {
  const path = connectorPath(id, via);
  return draftsFor(id).filter(draft => path?.intro_gate && trace().route?.name === 'partner_or_warm_intro' &&
    draft.channel === 'email' && draft.kind === 'intro_note' &&
    draft.route === 'warm_intro' && draft.recipient === path.name);
}

function sendDraft(id, via) {
  const steps = sequenceFor(id);
  return outreachDrafts(id, via).find(draft => {
    const step = steps.find(row => row.id === draft.id);
    return !step || ['draft', 'scheduled'].includes(step.status);
  });
}

function connectorPath(id, via) {
  return (trace().paths?.connectors || []).find(row => row.id === via && row.target_id === id);
}

async function prepareContactDrafts(contact, run) {
  const id = contact.id;
  const message = `Preparing outreach for ${contact.name}…`;
  notice(message, 'progress', true);
  try {
    await action('regenerate', {contact_id: id, only_if_missing: true}, false);
    if (run !== runID()) return;
    const view = await api(`/api/runs/${encodeURIComponent(run)}`);
    if (run !== runID()) return;
    state.view = view;
  } finally {
    const target = $('#notice');
    if (target?.dataset?.kind === 'progress' && $('.message', target)?.textContent === message) target.hidden = true;
  }
}

async function openContactOutreach(id) {
  const contact = person(id);
  if (!contact || contact.deprioritised_reason || contact.centre === 'connector' || trace().input?.view === 'abm') return;
  if (crmPartner(id)) {
    navigate('sequence', id);
    return;
  }
  const run = runID();
  const drafts = () => draftsFor(id).filter(row => ['email', 'linkedin'].includes(row.channel));
  if (!drafts().length || state.view?.stale_openers?.[id]) {
    await prepareContactDrafts(contact, run);
    if (run !== runID()) return;
  }
  const rows = drafts();
  const direct = rows.filter(row => !row.route || row.route === 'direct');
  const next = nextStep(id);
  const open = new Set(sequenceFor(id).filter(row => ['draft', 'scheduled'].includes(row.status)).map(row => row.id));
  const draft = direct.find(row => row.id === next?.id && open.has(row.id)) || direct.find(row => open.has(row.id)) ||
    rows.find(row => row.id === next?.id && open.has(row.id)) || rows.find(row => open.has(row.id)) || direct[0] || rows[0];
  state.touch = draft?.touch ?? null;
  state.channel = draft?.channel ?? null;
  navigate('sequence', id);
}

function toggleDeprioritise(control, open) {
  const row = control.closest('.contact-row');
  const form = $('form', row);
  const button = $('[data-action="deprioritise-contact"]', row);
  form.hidden = !open;
  button.hidden = open;
  if (open) {
    $('[name="reason"]', form).focus();
  } else {
    form.reset();
    button.focus();
  }
}

function signalStrengthTag(draft) {
  if (!draft) return '';
  const strength = draft.signal_strength ?? 'strong';
  return tag(draft.signal_strength_label || (strength === 'strong' ? 'Strong signal' : 'Light-touch opener'),
    strength === 'strong' ? 'green' : 'amber');
}

function renderOutreachDrafts() {
  const pending = state.outreachHistory.entries.filter(entry => entry.can_confirm);
  return `${accountHeading({action:'<button type="button" data-action="navigate" data-screen="outreach">Outreach results</button>'})}
    ${routeBanner()}${draftFailureNotice()}<section class="compact plan-list">
    ${pending.length ? `<article class="panel"><h2>Gmail messages to confirm</h2>
      ${pending.map(entry => `<div class="pending-approval"><h3>${escape(entry.recipient)}</h3>${renderOutreachHistoryEntry(entry)}</div>`).join('')}</article>` : ''}
    ${selected().length ? selected().map(contact => {
    const step = nextStep(contact.id);
    const connector = contact.centre === 'connector';
    const drafts = connector ? draftsFor(outreachTarget(contact)?.id).filter(draft => draft.id === step?.id) : draftsFor(contact.id);
    return `<article class="panel"><div class="row"><span class="avatar">${escape(contact.name.split(' ').map(part=>part[0]).slice(0,2).join(''))}</span><div class="row-body"><h2>${escape(contact.name)}</h2><p>${researchProse(contact.title)}</p>${connector ? `<p class="small">${step ? `Introduction for ${escape(outreachTarget(contact)?.name || contact.linked_intro?.target_name || 'a contact')}.` : 'No open introduction is available for this connector.'}</p>` : ''}<div class="tags">${connector ? tag('Connector') : ''}${tag(label(drafts[0]?.route || trace().route?.name || 'Not routed'))}${tag(step?.status || (drafts.length ? 'Draft' : 'No draft'), step?.status === 'paused' ? 'amber' : '')}${signalStrengthTag(drafts.find(draft => draft.id === step?.id) || drafts[0] || step)}</div></div><div class="next-step">Next step<strong>${step ? `Day ${escape(step.day)} · ${escape(channelName(step.channel))}` : connector ? 'No linked intro ready' : drafts.length ? `${drafts.length} drafts ready` : 'Awaiting drafts'}</strong></div><button data-action="open-contact" data-id="${escape(contact.id)}" ${connector && !step ? 'disabled' : ''}>Open ↗</button></div></article>`;
  }).join('') : '<p class="empty">Select at least one contact to build a plan.</p>'}<div class="actions"><button data-action="navigate" data-screen="contacts">Change contacts</button><button data-action="navigate" data-screen="feedback">Feedback & rules</button></div><details><summary>Sequence settings · Proof · Rules · Talk tracks · Focus signal</summary><div class="detail-body"><p>Choose a contact to edit its draft, focus signal and use of notes.</p>${renderLookalike()}<p>Active rules version: ${escape(state.view.rules?.version || trace().versions?.rules || 'Unknown')}</p><p>Talk tracks are grounded in each contact’s saved evidence.</p><pre>${escape(JSON.stringify(state.view.sequence || [],null,2))}</pre></div></details></section>`;
}

async function loadOutreachHistory({sync = false} = {}) {
  const version = ++state.outreachHistoryVersion;
  const run = encodeURIComponent(runID());
  state.outreachHistoryLoading = true;
  state.outreachHistoryError = '';
  if (sync) state.gmailSyncError = '';
  try {
    if (sync && !trace().demo_fixture && isRepliesPage(state.screen)) {
      try {
        const history = await api(`/api/runs/${run}/gmail-replies`, {method:'POST', data:{}});
        if (version === state.outreachHistoryVersion) state.outreachHistory = history;
        return;
      } catch (error) {
        if (version !== state.outreachHistoryVersion) return;
        state.gmailSyncError = error.message;
      }
    }
    const history = await api(`/api/runs/${run}/outreach-history`);
    if (version === state.outreachHistoryVersion) state.outreachHistory = history;
  } catch (error) {
    if (version === state.outreachHistoryVersion) state.outreachHistoryError = error.message;
  } finally {
    if (version === state.outreachHistoryVersion) {
      state.outreachHistoryLoading = false;
      if (state.view?.pending_gmail_compose_ids && encodeURIComponent(runID()) === run) {
        const confirmed = new Set(state.outreachHistory.entries.filter(entry =>
          entry.run_id === runID() && !entry.can_confirm).map(entry => entry.id));
        state.view.pending_gmail_compose_ids = state.view.pending_gmail_compose_ids.filter(id => !confirmed.has(id));
      }
      if (showsOutreachHistory(state.screen)) render();
    }
  }
}

async function updateOutreachHistory(run, id, data) {
  await api(`/api/runs/${encodeURIComponent(run)}/outreach-history/${encodeURIComponent(id)}`, {
    method: 'POST', data
  });
  if (run === runID()) {
    if (data.operation === 'reply') await loadRun(run);
    else if (data.operation === 'confirm' && state.view.pending_gmail_compose_ids) {
      state.view.pending_gmail_compose_ids = state.view.pending_gmail_compose_ids.filter(pending => pending !== id);
    }
  }
  if (showsOutreachHistory(state.screen)) await loadOutreachHistory();
}

function renderOutreachHistoryEntry(entry) {
  const statuses = {
    sent: ['Sent', 'green'], compose_prepared: ['Gmail compose prepared', 'amber'],
    dry_run: ['Dry run · not sent', ''], bounced: ['Bounce recorded', 'amber'],
    unverified: ['Delivery unverified', 'amber'], manual_sent: ['Manually marked sent', 'green'],
  };
  const actionData = `data-history-run="${escape(entry.run_id)}" data-history-id="${escape(entry.id)}"`;
  const confirmation = entry.confirmed_at ? ` · <time datetime="${escape(entry.confirmed_at)}">${escape(timestamp(entry.confirmed_at))}</time>` : '';
  const gmailSent = entry.gmail_sent_at;
  const replies = entry.replies.map(reply => `<div class="history-reply">
    <strong>${reply.source === 'gmail' ? 'Gmail reply' : reply.text ? 'Reply' : 'Reply outcome only'}</strong> ${reply.tag ? tag(reply.tag) : ''}
    ${reply.received_at ? `<time class="small muted" datetime="${escape(reply.received_at)}">${escape(timestamp(reply.received_at))}</time>` : ''}
    ${reply.recorded_at ? `<time class="small muted" datetime="${escape(reply.recorded_at)}">Logged ${escape(timestamp(reply.recorded_at))}</time>` : ''}
    ${reply.text ? `<p class="history-message">${escape(reply.text)}</p>` : ''}
  </div>`).join('');
  return `<div class="history-entry">
    <div class="panel-head"><h3>${escape(channelName(entry.channel))} · Step ${escape(entry.touch)}</h3>${tag(...(statuses[entry.status] || statuses.unverified))}</div>
    ${entry.to ? `<p class="small muted">To: ${escape(entry.to)}</p>` :
      entry.channel === 'email' ? '<p class="small muted">Recipient address not recorded.</p>' : ''}
    ${gmailSent ? `<p class="small muted">Confirmed in Gmail · <time datetime="${escape(gmailSent)}">${escape(timestamp(gmailSent))}</time></p>` : confirmation ? `<p class="small muted">${entry.sample ? 'Example send' : 'Marked sent by you'}${confirmation}</p>` : ''}
    <details><summary>${entry.subject ? escape(entry.subject) : 'Message text'}</summary>
      ${entry.prepared_copy ? '<p class="small muted">Original compose text. Edits made in Gmail aren’t captured.</p>' : ''}
      <p class="detail-body history-message">${entry.body == null ? 'Message text was not saved.' : escape(entry.body)}</p>
    </details>
    ${replies || (entry.can_reply ? '<p class="small muted">No replies logged.</p>' : '')}
    ${entry.can_confirm ? `<button type="button" data-action="confirm-history-sent" ${actionData}>Confirm sent in Gmail</button>` : ''}
    ${entry.can_reply ? `<button type="button" data-action="log-history-reply" ${actionData}>Log a reply</button>` : ''}
  </div>`;
}

function renderOutreachHistory() {
  const account = trace().input || {};
  const groups = new Map();
  const entries = trace().demo_fixture === 'dbs'
    ? [...state.outreachHistory.entries, ...demoOutreachResults] : state.outreachHistory.entries;
  for (const entry of entries) {
    if (!['sent', 'manual_sent'].includes(entry.status) && !entry.replies?.length) continue;
    if (!groups.has(entry.recipient)) groups.set(entry.recipient, []);
    groups.get(entry.recipient).push(entry);
  }
  const recipients = [...groups.keys()].sort((a, b) => a.localeCompare(b));
  const recipient = groups.has(state.outreachHistoryRecipient) ? state.outreachHistoryRecipient : '';
  const list = recipients.filter(name => !recipient || name === recipient).map(name => `
    <article class="panel history-person">
      <h2>${escape(name)}</h2>
      ${groups.get(name).map(renderOutreachHistoryEntry).join('')}
    </article>`).join('');
  return `<section class="compact outreach-history">
    <div class="heading"><div><div class="eyebrow">${escape(account.name || account.domain || 'Account')}</div>
      <h1>Outreach results</h1><p class="subtitle">${trace().demo_fixture ? 'Includes fictional outreach examples and activity recorded in this demo run.' : 'Review outreach and replies for this account.'}</p></div>
      <button type="button" data-action="refresh-outreach-history" ${state.outreachHistoryLoading ? 'disabled' : ''}>Refresh</button></div>
    ${state.gmailSyncError ? `<p role="alert">${escape(state.gmailSyncError)}</p>` : ''}
    ${state.outreachHistoryLoading ? '<p class="empty" role="status">Loading outreach history…</p>' :
      state.outreachHistoryError ? `<p role="alert">${escape(state.outreachHistoryError)}</p><button data-action="refresh-outreach-history">Try again</button>` :
      recipients.length ? `${recipients.length > 1 ? `<label class="field history-filter">Recipient
        <select id="outreach-history-recipient"><option value="">All recipients</option>
        ${recipients.map(name => `<option value="${escape(name)}" ${name === recipient ? 'selected' : ''}>${escape(name)}</option>`).join('')}
        </select></label>` : ''}${list}` :
      '<p class="empty">No sent messages or replies for this account yet.</p>'}
  </section>`;
}

function stopEditingDraft() {
  state.editingDraft = null;
  state.draftEdit = {};
}

function stopEditingDraftFor(contact) {
  const [, editing] = state.editingDraft ? JSON.parse(state.editingDraft) : [];
  if (state.editingDraft && (!editing || editing === contact)) stopEditingDraft();
}

const draftKey = draft => JSON.stringify([trace().run_id, contactId(draft), draft.channel, draft.touch, draft.subject, draft.text || draft.body]);

function sequenceDrafts() {
  const drafts = draftsFor(state.contact).filter(row => row.channel !== 'whatsapp');
  return state.outreachPath === 'direct' ?
    drafts.filter(row => row.kind !== 'intro_note' && (!row.route || row.route === 'direct')) : drafts;
}

function activeDraft() {
  const drafts = sequenceDrafts();
  return drafts.find(draft => Number(draft.touch) === Number(state.touch) && (!state.channel || draft.channel === state
    .channel)) || drafts.find(draft => !draft.collapsed) || drafts[0];
}

async function regenerateContactDraft(contact, choices = {}) {
  const before = activeDraft();
  await action('regenerate', {contact_id: contact, ...choices});
  stopEditingDraftFor(contact);
  render();
  const after = activeDraft();
  if (!after) notice('No draft is available for this step.');
  else if (before?.subject === after.subject && before?.text === after.text)
    notice('The wording of this draft is unchanged.');
  else notice('Draft regenerated.');
}

function needsLinkedInReview(draft) {
  return draft?.channel === 'linkedin' && state.view?.pending_linkedin_review?.includes(draft.id);
}

function canCopyDraft(draft = activeDraft()) {
  if (!draft || needsLinkedInReview(draft)) return false;
  if (draft.channel !== 'whatsapp') return true;
  const step = sequenceFor(contactId(draft)).find(row => row.id === draft.id);
  return ['copy_ready', 'sent', 'opened', 'replied', 'bounced'].includes(step?.status);
}

const whatsappEligibility = () => state.view?.whatsapp_eligibility?.[state.contact];
const channelName = channel => ({email:'Email', linkedin:'LinkedIn', whatsapp:'WhatsApp'}[channel] || label(channel));

function reachDraft(contact, channel) {
  const candidates = draftsFor(contact.id).filter(row =>
    (contact.centre === 'connector' || (!row.route || row.route === 'direct') && row.kind !== 'intro_note') &&
    (row.channel === channel || channel === 'email' && row.channel === 'forwardable'));
  return candidates.find(row => Number(row.touch) === Number(state.touch)) ||
    candidates.find(row => row.id === state.view?.next_steps?.[contact.id]) || candidates[0];
}

function reachSelector(contact, active) {
  const introOnly = Boolean(crmPartner(contact.id));
  const methods = [['introduction', 'Warm intro'], ['email', 'Email'], ['linkedin', 'LinkedIn']];
  return `<div class="reach-method"><span id="reach-method-label">Reach out by</span>
    <div class="segmented" role="group" aria-labelledby="reach-method-label">${methods
      .filter(([value]) => value !== 'introduction' || contact.centre !== 'connector')
      .map(([value, text]) => `<button type="button" data-action="select-reach" data-method="${value}"
        aria-pressed="${value === active}" ${(introOnly ? value !== 'introduction' : value === 'linkedin' && !reachDraft(contact, value) && value !== active) ? 'disabled' : ''}>${text}</button>`).join('')}</div></div>`;
}

function selectReach(method) {
  const contact = person(state.contact);
  if (!contact || !['introduction', 'email', 'linkedin'].includes(method)) return;
  if (crmPartner(contact.id)) return;
  const draft = reachDraft(contact, method);
  if (method === 'linkedin' && !draft || method === 'introduction' && contact.centre === 'connector') return;
  stopEditingDraft();
  state.outreachPath = method === 'introduction' ? 'introduction' : contact.centre === 'connector' ? null : 'direct';
  if (method !== 'introduction') {
    state.touch = draft?.touch ?? null;
    state.channel = draft?.channel ?? method;
  }
  render();
  document.querySelector('[data-action="select-reach"][aria-pressed="true"]')?.focus();
}

function pendingGmailCompose(step) {
  if (step?.channel !== 'email' || step.status !== 'sent' || !state.view?.pending_gmail_compose_ids?.length) return;
  const outcome = (trace().outcomes || []).findLast(item =>
    contactId(item) === contactId(step) && Number(item.touch) === Number(step.touch) &&
    item.channel === 'email' && item.status === 'sent');
  return outcome?.compose_url && state.view.pending_gmail_compose_ids.includes(outcome.id) ? outcome : undefined;
}

function renderTimeline(steps, draft) {
  return `<div class="timeline" aria-label="Sequence timeline">${steps.map(item =>
    `<button class="step ${Number(item.touch) === Number(draft?.touch) && item.channel === draft?.channel ? 'active' : ''}"
      data-action="select-step" data-touch="${escape(item.touch)}" data-channel="${escape(item.channel)}"${item.status === 'blocked' ? ' disabled' : ''}>
      <strong>Day ${escape(item.day)}</strong>${escape(channelName(item.channel))}<br>${tag(pendingGmailCompose(item) ? 'Gmail draft ready' : label(item.status))}
      ${item.status === 'blocked' && item.reason ? `<br><span class="small">${escape(item.reason)}</span>` : ''}
    </button>`).join('')}</div>`;
}

function firstTouchContext(draft) {
  if (!draft.first_touch) return '';
  const {angle, why} = draft.first_touch;
  const proof = draft.proof;
  const shown = proof?.published_metric && draft.text?.includes(proof.published_metric) && safeURL(proof.url);
  return `<div class="first-touch-context small">
    <p><strong>Proof used</strong> ${shown
      ? `${escape(proof.name)} · ${escape(proof.published_metric)} ${link(proof.url, 'Case study', 'source')}`
      : 'No matching case study cited.'}</p>
    <p><strong>${escape(angle)}</strong> ${escape(why)}</p>
  </div>`;
}

function introductionMessage(contact, acquaintance = '', kind = state.introductionKinds[contact.id] || 'Personal Connection') {
  const company = state.view?.company?.display_name || trace().input?.name;
  const template = state.view?.introduction_templates?.[kind] || '';
  const opener = draftsFor(contact.id).find(row => row.kind === 'first_email');
  const topic = opener?.writing_pass?.intro_topic || draftsFor(contact.id).find(row => row.guide)?.guide?.work || 'recurring engineering work';
  const values = {Connector:acquaintance.trim() || '[first name]', Contact:contact.name, Company:company || 'your account',
    'specific engineering task':topic};
  return template.replace(/\[([^\]]+)\]/g, (match, key) => values[key] ?? match);

}

function renderIntroduction(contact) {
  const heading = '<div class="panel-head"><h2>Ask for an introduction</h2></div>';
  if (crmPartner(contact.id)) return `<article class="panel">${heading}${partnerIntroductionForm(contact)}</article>`;
  const profile = contactLinkedIn(contact);
  const routes = (trace().paths?.connectors || []).filter(row => row.target_id === contact.id && row.intro_gate);
  const saved = routes.map(path => ({path, draft: sendDraft(contact.id, path.id)})).find(row => row.draft);
  const name = state.introductionNames[contact.id] ?? saved?.path.name.split(/\s+/)[0] ?? '';
  return `<article class="panel">${heading}
    <p class="note-hint">Find existing warm connections to introduce us on LinkedIn.
      ${profile ? link(profile, `${contact.name} on LinkedIn`, 'source') : 'No LinkedIn profile verified for this contact.'}</p>
    <form id="introduction-form" data-id="${escape(contact.id)}">
      <div class="segmented" role="group" aria-label="Introduction type">${['Cognition Partner','Personal Connection'].map(kind =>
        `<button type="button" data-action="intro-kind" data-kind="${kind}" aria-pressed="${(state.introductionKinds[contact.id] || 'Personal Connection') === kind}" class="${(state.introductionKinds[contact.id] || 'Personal Connection') === kind ? 'active' : ''}">${kind}</button>`).join('')}</div>
      <label class="field">Introducer’s first name<input name="acquaintance" value="${escape(name)}" maxlength="100" required autocomplete="off"></label>
      <div class="draft" id="introduction-message">${escape(introductionMessage(contact, name))}</div>
      <div class="actions"><button class="primary" type="submit">Copy introduction request</button>
        ${saved ? `<button type="button" data-action="message-connector" data-id="${escape(contact.id)}" data-via="${escape(saved.path.id)}">Review saved introduction</button>` : ''}</div>
    </form></article>`;
}

function draftBody(draft) {
  if (draft.formatting) return formattedBody(draft.formatting, true);
  const body = draft.text || draft.body || '';
  const url = draft.proof?.url;
  if (!url || !/^https:\/\/devin\.ai\/customers\/[\w-]+$/.test(url)) return escape(body);
  const name = draft.proof.name;
  const anchor = name && name + ' (' + url + ')';
  if (anchor && body.includes(anchor)) return body.split(anchor).map(escape).join(link(url, name, '', name + ' case study'));
  return body.split(url).map(escape).join(link(url, (draft.proof.name || 'Customer') + ' case study', 'source'));
}

function partnerIntroductionForm(partner) {
  const targets = orderedContacts().filter(row => row.centre !== 'connector' && !row.deprioritised_reason);
  const target = targets[0];
  return partner.deprioritised_reason ? '<p>This partner has been deprioritised.</p>' : !target ? '<p>Add an account contact to request an introduction.</p>' :
      `<form id="copy-partner-intro"><label class="field">Request introduction to<select name="target" data-partner="${escape(partner.id)}">
        ${targets.map(row => `<option value="${escape(row.id)}">${escape(row.name)}</option>`).join('')}</select></label>
        <label class="field">Message to ${escape(partner.name)}<textarea name="message" rows="8" required>${escape(introductionMessage(target, partner.given_name || partner.name, 'Cognition Partner'))}</textarea></label>
        <div class="form-actions"><button type="submit" class="primary">Copy introduction request</button></div></form>`;
}

function renderSequence() {
  const contact = person(state.contact);
  if (!contact) return '<p class="empty">Select a contact from the outreach plan.</p>';
  const partner = crmPartner(contact.id);
  const steps = sequenceFor(contact.id).filter(row => row.channel !== 'whatsapp' && (state.outreachPath !== 'direct' || !row.route || row.route === 'direct'));
  const draft = activeDraft();
  const step = steps.find(item => Number(item.touch) === Number(draft?.touch) && item.channel === draft?.channel) ||
    nextStep(contact.id);
  const recipients = draft?.recipient ? contacts().filter(row => row.name === draft.recipient) : [contact];
  const recipientProfile = recipients.length === 1 ? contactLinkedIn(recipients[0]) : null;
  const paused = ['paused', 'stopped', 'replied', 'bounced'].includes(step?.status);
  const outcomeContactId = contact.centre === 'connector' ? (contactId(draft) || contact.linked_intro?.target_contact_id || contact.id) : contact.id;
  const outcomes = (trace().outcomes || []).filter(item =>
    contactId(item) === outcomeContactId && (contact.centre !== 'connector' || !draft || Number(item.touch) === Number(draft.touch))
  );
  const reply = [...outcomes].reverse().find(item => item.reply_tag || item.status === 'replied');
  const gmailCompose = draft && step?.id === draft.id && pendingGmailCompose(step);
  const canReview = draft && !paused && !needsLinkedInReview(draft) &&
    (gmailCompose || !step || ['draft', 'scheduled'].includes(step.status));
  const editing = Boolean(draft) && state.editingDraft === draftKey(draft);
  const canRegenerate = !['sent', 'opened', 'replied', 'bounced'].includes(step?.status) && (draft || steps.some(item => item.status === 'blocked') ||
    (state.outreachPath === 'direct' && trace().input?.view !== 'abm' && !contact.deprioritised_reason));
  const intro = Boolean(partner) || (state.outreachPath === 'introduction' && contact.centre !== 'connector');
  const role = label(contact.role_status);
  const active = intro ? 'introduction' : draft?.channel === 'linkedin' ? 'linkedin' : 'email';
  const header = `<header class="outreach-identity"><h1>${!partner && (!draft?.recipient || draft.recipient === contact.name) ? contactProfileLink(contact, true) : escape(contact.name)}</h1>
    <p>${partner ? escape(partner.company + ' · ' + partner.role) : researchProse(contact.title)}</p><div class="tags">${partner ? tag('Cognition Partner') : tag(label(draft?.route || trace().route?.name || 'Not routed'))}
    ${partner ? '' : tag(['confirmed','rep-confirmed'].includes(contact.role_status) ? '✓ ' + role : role)}${paused ? tag('Auto-paused', 'amber') : ''}</div></header>`
    + reachSelector(contact, active);
  if (intro) return header + `<section class="sequence-layout"><div class="sequence-main">${renderIntroduction(contact)}</div>${renderUsefulInformation(contact)}</section>`;
  return header + `<section class="sequence-layout"><div class="sequence-main">${renderTimeline(steps.filter(item => !item.collapsed), draft)}${steps.some(item => item.collapsed) ? `<details class="cold-backup"><summary>Cold backup · fallback only</summary>${renderTimeline(steps.filter(item => item.collapsed), draft)}</details>` : ''}<article class="panel"><div class="panel-head"><h2>${draft ? `Step ${escape(draft.touch)} · ${escape(channelName(draft.channel))}` : 'Next-step draft'}</h2>${draft && !editing ? `<button class="icon" data-action="edit-draft" aria-label="Edit draft" ${!gmailCompose && ['sent','opened','replied','bounced'].includes(step?.status) ? 'disabled title="Delivered drafts are read-only"' : ''}>✎</button>` : ''}</div>${editing ? renderEditDraft(draft) : `${draft ? `<div class="tags">${signalStrengthTag(draft)}</div>${draft.preference_notice ? `<p class="note-hint">${escape(draft.preference_notice)}</p>` : ''}${draft.subject ? `<div class="subject">Subject: ${escape(draft.subject)}</div>` : ''}${draft.writing_notice && !draft.edit_diff ? `<p class="small">Awaiting AI approval · ${escape(draft.writing_notice)}</p>` : ''}<div class="draft">${needsLinkedInReview(draft) ? 'Regenerate this note for AI approval.' : draftBody(draft)}</div>${firstTouchContext(draft)}` : `<p class="empty">${unavailable('load_sequence') ? 'Drafting and sequences are awaiting the shared core.' : 'No draft for this contact yet.'}</p>`}<div class="actions"><button class="primary" data-action="approve-contact" ${!canReview ? 'disabled' : ''}>${draft?.channel === 'whatsapp' ? 'Review WhatsApp draft' : `Review step ${escape(draft?.touch || 1)}`}</button>${gmailCompose && canReview ? '<button data-action="retry-gmail">Send email</button>' : ''}${canRegenerate ? (needsLinkedInReview(draft) || (draft?.writing_notice && !draft.edit_diff && draft.channel === 'linkedin')
    ? '<button data-action="retry-linkedin">Retry LinkedIn rewrite</button>' : '<button data-action="regenerate-contact">Regenerate</button>') : draft ? '' : '<button data-action="navigate" data-screen="contacts">Go to Draft outreach</button>'}${canCopyDraft(draft) ? '<button data-action="copy-draft">Copy</button>' : ''}${draft?.channel === 'linkedin' ? (recipientProfile ? link(recipientProfile,'Open profile ↗','secondary-link') : '<span class="small muted">Recipient profile not supplied.</span>') : ''}</div>${gmailCompose ? `<p class="note-hint">Send the email in Gmail, then use Review to mark it as sent.</p>` : ''}`}${paused ? '<p class="note-hint">Later steps stay paused after a reply. Nothing will be sent.</p>' : ''}${canRegenerate ? `<details><summary>Customise Draft</summary><form id="regenerate-form" class="detail-body"><label class="field">Focus signal<select name="focus_signal"><option value="">Use current focus</option>${evidence().map(card=>`<option value="${escape(card.id)}">${escape(label(card.signal))}</option>`).join('')}</select></label><label class="check-label" style="margin-top:15px"><input type="checkbox" name="use_notes">Use My notes when regenerating</label><div class="form-actions"><button type="submit">Regenerate with choices</button></div></form></details>` : ''}</article><article class="panel reply"><div class="panel-head"><h2>Latest reply</h2>${reply ? tag(label(reply.reply_tag || reply.status),'amber') : ''}</div>${reply ? `<p>${escape(reply.text || reply.reply || label(reply.reply_tag))}</p><p class="small muted" style="margin-top:13px">${escape(reply.next_action || 'Remaining steps are paused after a reply.')}</p>${reply.suggested_referral ? `<button style="margin-top:14px" data-action="open-contact" data-id="${escape(reply.suggested_referral)}">View ${escape(person(reply.suggested_referral)?.name || 'suggested referral')} ↗</button>` : ''}` : '<p class="empty">No reply recorded.</p>'}<details><summary>Record an outcome · Simulate a reply</summary><form id="outcome-form" class="detail-body"><div class="form-row"><label class="field">Outcome<select name="status"><option value="replied">Replied</option><option value="sent">Sent</option><option value="bounced">Bounced</option></select></label><label class="field">Reply tag<select name="reply_tag"><option value="Interested">Interested</option><option value="Not now">Not now</option><option value="Wrong person">Wrong person</option><option value="Unsubscribe">Unsubscribe</option></select></label></div><p class="note-hint">Save an outcome manually, or use <button type="button" data-action="navigate" data-screen="outreach">Outreach results</button> to sync Gmail replies.</p><div class="form-actions"><button type="submit" ${!draft ? 'disabled' : ''}>Save outcome</button></div></form></details></article></div>${renderUsefulInformation(contact)}</section>`;
}

const checkNames = {
  disputed_fact: 'Flagged research in this draft',
  sourced_claims: 'Every claim has a source',
  verified_numbers: 'Numbers verified',
  domain_match: 'Company and email domain',
  role_status: 'Contact roles verified',
  swap_the_name: 'Recipient-specific message',
};
const checkName = check => checkNames[check.id] || label(check.id);
function checkDetail(check) {
  let detail = check.detail || (check.id === 'swap_the_name' ? 'Account-specific detail unavailable' : '');
  for (const draft of trace().drafts || []) {
    detail = detail.replaceAll(draft.id, `${person(contactId(draft))?.name || 'Contact'}, step ${draft.touch}`);
  }
  return check.id === 'sourced_claims' && check.result === 'fail'
    ? 'Substantive claims need a source; safe boilerplate is exempt. ' + detail : detail;
}
const approvalCheckCategories = [
  ['Claims & facts sourced', ['disputed_fact', 'sourced_claims', 'verified_numbers', 'swap_the_name']],
  ['Right person & company', ['domain_match', 'role_status']],
];
const composeBlockingChecks = new Set(['disputed_fact', 'hard_rules', 'length', 'whatsapp_warm', 'warm_path_checked', 'route_current', 'sequence']);

function groupApprovalChecks(checks) {
  return approvalCheckCategories.flatMap(([name, ids]) => {
    const rows = checks.filter(check => ids.includes(check.id));
    if (!rows.length) return [];
    const details = rows.filter(check => check.result !== 'pass');
    const result = details.some(check => check.result === 'fail') ? 'fail' : details.length ? 'warn' : 'pass';
    const needsPersonalisation = details.some(check => check.id === 'swap_the_name' && check.result === 'warn');
    return [{name, result, details: rows.filter(check => check.result !== 'pass' || check.id === 'swap_the_name'
      || (needsPersonalisation && check.id === 'sourced_claims'))}];
  });
}

function checkBlocksSend(check, whatsappOnly) {
  return check.result === 'fail' && (whatsappOnly || composeBlockingChecks.has(check.id));
}

function approvalBlockersHTML(checks, whatsappOnly) {
  return checks.filter(check => checkBlocksSend(check, whatsappOnly))
    .map(check => `<p class="small amber">${escape(checkDetail(check))}</p>`).join('');
}

function approvalCheckSummary(groups, whatsappOnly, unavailable = false) {
  if (!groups.length) return unavailable ? 'Pre-send checks unavailable' : 'Checking selected drafts…';
  const passed = groups.filter(group => group.result === 'pass').length;
  const blocked = groups.filter(group => group.details.some(check => checkBlocksSend(check, whatsappOnly))).length;
  const review = groups.length - passed - blocked;
  return `${passed} passed · ${review} to look over${blocked ? ` · ${blocked} blocked` : ''}`;
}

function approvalChecksHTML(groups, whatsappOnly, unavailable = false) {
  if (!groups.length) {
    return `<p>Recipient-specific message: ${unavailable ? 'Unavailable' : 'Checking…'}</p>`;
  }
  return groups.map(group => {
    const blocks = group.details.some(check => checkBlocksSend(check, whatsappOnly));
    const issues = group.details.filter(check => check.result !== 'pass');
    const reviewLabel = issues.length === 1
      ? ({swap_the_name:'Review personalisation', domain_match:'Check email domain', role_status:'Check role'}[issues[0].id] || 'Look over')
      : 'Look over';
    return `<div class="row"><div class="row-body"><h3>${escape(group.name)}</h3>${group.details.map(check =>
      `<p>${escape(checkName(check))}: ${escape(check.id === 'role_status' && check.result === 'warn' ? 'Some contact roles are predicted.' : checkDetail(check))}</p>`).join('')}</div>${blocks ? tag('Blocked','red') : group.result === 'pass' ? tag('Passed','green') : tag(reviewLabel,'amber')}</div>`;
  }).join('');
}

const validRecipientEmail = value => /^[^\s@]+@(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,}$/i.test(value || '');

function canAddressInGmail() {
  const draft = state.review?.draft;
  return draft?.channel === 'email' && draft.kind !== 'intro_note';
}

function canSend(ignorePending = false) {
  const scope = approvalScope();
  const whatsappOnly = isWhatsAppApproval(scope);
  const recipients = approvalRecipientFields(scope);
  const review = state.review;
  return scope.length > 0 && (state.approved || review?.draft.channel === 'email') && (ignorePending || !state.busy.has('send')) &&
    (!review || (!review.result && state.checks &&
      (review.draft.channel !== 'email' || recipients.length === 1))) &&
    (!whatsappOnly || Boolean(state.checks)) &&
    !state.checks?.some(check => checkBlocksSend(check, whatsappOnly)) &&
    recipients.every(({id}) => validRecipientEmail(state.recipients[id]) || (canAddressInGmail() && !state.recipients[id]));
}

function updateSendGate() {
  const button = $('#send-button');
  if (!button) return;
  button.disabled = !canSend();
  const hint = $('#review-send-hint');
  if (!hint || !state.review) return;
  let message = '';
  if (button.disabled) {
    const recipients = approvalRecipientFields(approvalScope());
    if (state.review.draft.channel === 'email' && recipients.length !== 1) message = 'Check the recipient on this draft.';
    else if (recipients.some(({id}) => !validRecipientEmail(state.recipients[id]) && (state.recipients[id] || !canAddressInGmail()))) message = 'Enter a valid recipient email address.';
    else if (state.review.error) message = state.review.error;
    else if (state.review.draft.channel !== 'email' && !$('#human-approval')?.checked) message = 'Select “I’ve reviewed the draft”.';
    else if (state.checks?.some(check => checkBlocksSend(check, isWhatsAppApproval(approvalScope())))) message = 'Resolve the flagged pre-send checks below.';
    else if (!state.busy.has('send')) message = 'Checking the reviewed draft…';
  }
  hint.textContent = message;
  hint.hidden = !message;
}

function updateApprovalChecks(unavailable = false) {
  const badges = $('#email-check-badges');
  if (badges) badges.innerHTML = emailCheckBadges(unavailable);
  const panel = $('#approval-checks');
  if (panel) {
    const groups = groupApprovalChecks(state.checks || []);
    const whatsappOnly = isWhatsAppApproval(approvalScope());
    panel.innerHTML = approvalChecksHTML(groups, whatsappOnly, unavailable);
    $('#approval-check-summary').textContent = approvalCheckSummary(groups, whatsappOnly, unavailable);
    $('#approval-blockers').innerHTML = approvalBlockersHTML(state.checks || [], whatsappOnly);
  }
  if (badges) $('#approval-blockers').innerHTML = approvalBlockersHTML(state.checks || [], false);
  updateSendGate();
}

async function runChecks(version = ++checksVersion, afterSend = false) {
  const approval = state.approval;
  const id = runID();
  const current = () => checksVersion === version && state.approval === approval && runID() === id;
  if (checksRequest) await checksRequest.catch(() => {});
  if (!current() || (!afterSend && state.busy.has('send')) ||
      state.review?.result) return;
  const request = action('checks', approvalPayload(), false);
  checksRequest = request;
  try {
    const result = await request;
    if (!current()) return;
    state.checks = Array.isArray(result) ? result : result.checks;
    if (state.review) state.review.error = '';
    updateApprovalChecks();
  } catch {
    if (current()) {
      state.checks = null;
      if (state.review) state.review.error = state.review.draft.channel === 'email'
        ? 'Pre-send checks could not finish. Retry the checks.' : 'Pre-send checks could not finish. Select the review checkbox again to retry.';
      updateApprovalChecks(true);
    }
  } finally {
    if (checksRequest === request) checksRequest = null;
  }
}
async function enterApproval() {
  state.approval = {contact_ids: approvalContactIDs()};
  state.checks = null;
  state.approved = false;
  state.recipients = {};
  navigate('approve');
  await runChecks();
}

function approvalScope() {
  const ids = state.approval.contact_ids || approvalContactIDs();
  return contacts().filter(contact => ids.includes(contact.id));
}

function isWhatsAppApproval(scope) {
  return scope.length > 0 && state.approval.touch != null && scope.every(contact =>
    draftsFor(contact.id).some(draft => Number(draft.touch) === Number(state.approval.touch) && draft.channel === 'whatsapp'));
}

function approvalRecipientFields(scope, whatsappOnly = isWhatsAppApproval(scope)) {
  return whatsappOnly ? [] : composeRecipientFields(scope);
}

function approvalRecipientPayload() {
  const entries = approvalRecipientFields(approvalScope())
    .filter(({id}) => state.recipients[id])
    .map(({id}) => [id, state.recipients[id]]);
  return entries.length ? {recipient_emails: Object.fromEntries(entries)} : {};
}

function approvalPayload() {
  return {contact_ids: approvalContactIDs(), ...state.approval, prefer_email: !isWhatsAppApproval(approvalScope()),
    ...approvalRecipientPayload()};
}

function emailCheckBadges(unavailable = false) {
  const groups = groupApprovalChecks(state.checks || []);
  if (!groups.length) return unavailable ? '<button data-action="retry-email-checks">Retry checks</button>' :
    '<span class="small muted">Checking draft…</span>';
  return groups.map(group => {
    const passed = group.result === 'pass';
    const blocked = group.details.some(check => checkBlocksSend(check, false));
    const name = group.name.replace(' & ', ' and ');
    return `<details><summary>${tag((passed ? '✓ ' : blocked ? 'Blocked · ' : 'Review · ') + name, passed ? 'green' : blocked ? 'red' : 'amber')}</summary>
      <div class="small">${group.details.map(check => `<p>${escape(checkName(check))}: ${escape(checkDetail(check))}</p>`).join('') || 'Passed'}</div></details>`;
  }).join('');
}

function emailReviewHTML(draft, recipients) {
  const contact = recipients[0];
  const company = state.view?.company?.display_name || trace().input?.name;
  const subtitle = [contact?.title, company].filter(Boolean).join(' · ');
  return `<div id="review-draft" class="review-draft email-review">
    ${subtitle ? `<p class="email-review-role">${escape(subtitle)}</p>` : ''}
    <div id="email-check-badges" aria-label="Pre-send checks" aria-live="polite">${emailCheckBadges()}</div>
    <section class="email-sheet" aria-label="Email draft">
      ${recipients.map(row => `<label class="email-envelope-row"><span>To</span><input type="email" aria-label="Recipient email · ${escape(row.name)}" data-recipient="${escape(row.id)}" value="${escape(state.recipients[row.id] || '')}" placeholder="${canAddressInGmail() ? 'Add in Gmail (optional)' : 'Enter email address'}"${canAddressInGmail() ? '' : ' required'}></label>`).join('')}
      <div class="email-envelope-row"><span>Subject</span><div>${escape(draft.subject)}</div></div>
      <div class="draft">${draftBody(draft)}</div>
    </section>
    <div id="approval-blockers" role="status">${approvalBlockersHTML(state.checks || [], false)}</div>
    <p class="small muted" id="review-send-hint" role="status" hidden></p>
    <div class="email-review-actions"><span>Sending confirms you reviewed the draft.</span>
      ${state.review?.composeOutcome && draft.formatting?.length ? '<button type="button" data-action="copy-review">Copy formatted draft</button>' : ''}
      ${state.review?.composeOutcome ? '<form id="confirm-review-sent"><button type="submit">Mark as sent</button></form>' : ''}
      <button id="send-button" class="primary" data-action="send" aria-describedby="review-send-hint" disabled>Send email</button></div></div>`;
}

function reviewDialogHTML(review) {
  const {draft} = review;
  const scope = approvalScope();
  const whatsappOnly = isWhatsAppApproval(scope);
  const recipients = approvalRecipientFields(scope, whatsappOnly);
  if (draft.channel === 'email') return emailReviewHTML(draft, recipients);
  const groups = groupApprovalChecks(state.checks || []);
  const fields = recipients.map(contact => `<label class="field">Recipient email · ${escape(contact.name)}<input type="email" data-recipient="${escape(contact.id)}" value="${escape(state.recipients[contact.id] || '')}" autocomplete="off" placeholder="${canAddressInGmail() ? 'Optional — add in Gmail' : 'Enter email address'}"${canAddressInGmail() ? '' : ' required'}></label>`).join('');
  const action = whatsappOnly ? 'Prepare WhatsApp copy' : draft.channel === 'linkedin' ? 'Prepare LinkedIn copy' : 'Send via email';
  return `<div id="review-draft" class="review-draft">
    ${fields}
    <div class="field"><span>Draft</span><div class="draft">${draftBody(draft)}</div></div>
    <label class="check-label"><input id="human-approval" type="checkbox" data-action="human-approval">I've reviewed the draft</label>
    <details open><summary>Pre-send checks · <span id="approval-check-summary" aria-live="polite">${escape(approvalCheckSummary(groups, whatsappOnly))}</span></summary><div id="approval-checks" class="detail-body">${approvalChecksHTML(groups, whatsappOnly)}</div></details>
    <p class="small muted" id="review-send-hint" role="status">Select “I’ve reviewed the draft”.</p>
    <div class="sendbar"><button id="send-button" aria-describedby="review-send-hint" class="primary" data-action="send" disabled>${action}</button></div>
    <div id="approval-blockers" role="status">${approvalBlockersHTML(state.checks || [], whatsappOnly)}</div>
  </div>`;
}

async function openReviewDialog(id, touch, {via} = {}) {
  const contact = person(id);
  const candidates = (via ? outreachDrafts(id, via) : draftsFor(id)).filter(draft =>
    draft.kind !== 'forwardable' && ['email', 'linkedin'].includes(draft.channel) &&
    Number(draft.touch) === Number(touch));
  const active = state.contact === id && activeDraft();
  const draft = candidates.find(row => row.id === active?.id) || candidates[0];
  const step = (state.view?.sequence || []).find(row => row.id === draft?.id);
  const pending = pendingGmailCompose(step);
  if (!contact || !draft || (step && !pending && !['draft', 'scheduled'].includes(step.status))) {
    throw new Error(via ? 'No open introduction is available for this connector.' : 'No open draft is available for this step.');
  }
  state.approval = {contact_ids: [contactId(draft)], touch: draft.touch};
  state.checks = null;
  state.approved = false;
  state.recipients = {};
  const review = {draft, run: runID(), composeOutcome: pending?.id};
  state.review = review;
  const [addressField] = approvalRecipientFields(approvalScope());
  if (pending?.to && addressField) state.recipients[addressField.id] = pending.to;
  if (via) {
    const recipient = approvalRecipientFields(approvalScope()).find(row => row.id === via);
    const email = (person(via)?.email || connectorPath(id, via)?.email || '').trim();
    if (recipient && email) state.recipients[recipient.id] = email;
  }
  openDialog(`${draft.channel === 'email' ? 'Step' : 'Review Step'} ${draft.touch} · ${draft.recipient || contact.name}`, reviewDialogHTML(review), true);
  await runChecks();
}

if (globalThis.window) window.openReviewDialog = openReviewDialog;

function saveDraft(draft, text, subject, formatting) {
  return action('edit-draft', {contact_id: contactId(draft) || state.contact, channel: draft.channel,
    touch: draft.touch, text, subject, ...(formatting !== undefined ? {formatting} : {})});
}

async function approveReviewDraft(review) {
  await runChecks();
  if (state.review === review) {
    state.approved = $('#human-approval').checked;
    updateSendGate();
  }
}

function showReviewResult(review, result) {
  const compose = result.compose?.find(row => row.id === review.draft.id);
  if (!compose && !result.outcomes?.length) return false;
  review.result = result;
  const outcome = compose && result.outcomes?.find(row => row.compose_url === compose.url &&
    contactId(row) === contactId(review.draft) && Number(row.touch) === Number(review.draft.touch));
  review.composeOutcome = outcome?.id;
  $('#dialog-notice').hidden = true;
  const editor = $('#review-draft');
  if (compose) {
    $('#dialog').className = 'gmail-handoff';
    const recipient = review.draft.recipient || person(contactId(review.draft))?.name;
    $('#dialog-title').textContent = `Step ${review.draft.touch}${recipient ? ` · ${recipient}` : ''}`;
    editor.innerHTML = `<p class="gmail-handoff-recipient">${compose.to ? 'To ' + escape(compose.to) : 'Enter the recipient address in Gmail.'}</p>
      <p class="gmail-handoff-instruction">${outcome?.id ? 'Send the email in Gmail, then mark it as sent here.' : 'Send the email in Gmail.'}</p>
      ${review.draft.formatting?.length ? '<div><p>Paste the formatted draft into Gmail to keep its styling.</p><button type="button" data-action="copy-review">Copy formatted draft</button></div>' : ''}
      <form id="confirm-review-sent" class="form-actions gmail-handoff-actions">
        <button class="gmail-handoff-later" type="button" data-action="close-dialog">Send later</button>
        ${outcome?.id ? '<button type="submit">Mark as sent</button>' : ''}
        ${link(compose.url, 'Open in Gmail ↗', 'gmail-handoff-open')}
      </form>`;
    $('#review-draft a.gmail-handoff-open')?.focus();
    return true;
  }
  const recipient = contacts().find(row => row.name === review.draft.recipient);
  const profile = contactLinkedIn(recipient);
  editor.innerHTML = `<p class="note-hint">Copy the approved draft. Nothing was delivered.</p>
      <label class="field">Draft<textarea rows="8" readonly>${escape(review.draft.text || review.draft.body)}</textarea></label>
      <div class="form-actions"><button data-action="copy-review">Copy</button>${review.draft.channel === 'linkedin' && profile ? link(profile, 'Open profile ↗', 'secondary-link') : ''}<button data-action="close-dialog">Done</button></div>`;
  $('#review-draft .form-actions a, #review-draft .form-actions button')?.focus();
  return true;
}

function renderApprove() {
  const scope = approvalScope();
  const whatsappOnly = isWhatsAppApproval(scope);
  const recipients = approvalRecipientFields(scope, whatsappOnly);
  const groups = groupApprovalChecks(state.checks || []);
  const people = scope.map(contact => `<div class="row"><div class="row-body"><h3>${escape(contact.name)}</h3><p>${researchProse(contact.title)}</p></div>${tag(label(contact.role_status), contact.role_status === 'predicted' ? 'amber' : '')}</div>`).join('');
  const fields = recipients.map(contact => `<label class="field" style="margin-top:15px">${escape(contact.name)} · recipient email<input type="email" data-recipient="${escape(contact.id)}" value="${escape(state.recipients[contact.id] || '')}" autocomplete="off" placeholder="Enter email address" required></label>`).join('');
  const hint = whatsappOnly ? 'Copy the approved draft and send it yourself in WhatsApp. Nothing is delivered.' :
    "Open each approved email in its own Gmail tab. Click Send in Gmail; the app can't confirm delivery.";
  return `${accountHeading()}<section class="narrow">
    <div class="heading"><div><h1>Review & approve</h1><p class="subtitle">${state.approval.touch ? `Step ${escape(state.approval.touch)}` : 'Selected outreach'} · ${scope.length} contacts</p></div></div>
    <article class="panel">
      ${people || '<p class="empty">No contacts selected.</p>'}
      <div class="approval-options"><label class="check-label"><input id="human-approval" type="checkbox" data-action="human-approval" ${state.approved ? 'checked' : ''}>I reviewed the selected drafts.</label></div>
      ${fields}
      <details><summary>Pre-send checks · <span id="approval-check-summary" aria-live="polite">${escape(approvalCheckSummary(groups, whatsappOnly))}</span></summary><div id="approval-checks" class="detail-body">${approvalChecksHTML(groups, whatsappOnly)}</div></details>
      <div class="sendbar"><button id="send-button" class="primary" data-action="send"${canSend() ? '' : ' disabled'}>${whatsappOnly ? 'Prepare WhatsApp copy' : 'Open in Gmail'}</button></div>
      <div id="approval-blockers" role="status">${approvalBlockersHTML(state.checks || [], whatsappOnly)}</div>
      <p class="note-hint">${hint}</p>
    </article>
    ${renderSendLog()}<div class="actions"><button data-action="navigate" data-screen="drafts">Back to plan</button><button data-action="navigate" data-screen="feedback">Feedback & rules</button></div></section>`;
}

function composeRecipientFields(scope) {
  const recipients = new Map();
  const touch = state.approval.touch;
  const paths = trace().paths?.connectors || [];
  const people = contacts();
  const steps = new Map((state.view?.sequence || []).map(step => [step.id, step]));
  const nameKey = name => (name?.toLowerCase().match(/[\p{L}\p{N}_]+/gu) || []).join(' ');
  for (const contact of scope) {
    const next = touch == null ? nextStep(contact.id) : null;
    for (const draft of draftsFor(contact.id)) {
      const step = steps.get(draft.id);
      if (draft.channel !== 'email' || draft.kind === 'forwardable' ||
          (step?.status && !['draft', 'scheduled'].includes(step.status) &&
            !(state.review?.draft.id === draft.id && pendingGmailCompose(step))) ||
          !(touch == null ? next && Boolean(draft.collapsed) === Boolean(next.collapsed) &&
            Number(draft.day) === Number(next.day) : Number(draft.touch) === Number(touch))) continue;
      if (draft.kind !== 'intro_note') {
        recipients.set(contact.id, contact);
        continue;
      }
      const target = contactId(draft);
      const matched = new Map(draft.route === 'warm_intro' ? paths
        .filter(row => row.id && row.id !== target && row.intro_gate &&
          row.target_id === target && row.name === draft.recipient)
        .map(row => [row.id,row]) : []);
      const recipientName = nameKey(draft.recipient);
      const named = recipientName ? people.filter(row => nameKey(row.name) === recipientName) : [];
      const connector = matched.size === 1 ? matched.values().next().value :
        named.length === 1 && named[0].id !== target ? named[0] : null;
      if (connector) recipients.set(connector.id, connector);
    }
  }
  return [...recipients.values()];
}

function renderSendLog() {
  const outcomes = trace().outcomes || [];
  const rows = outcomes.map(outcome => {
    const mode = outcome.send_mode;
    const compose = mode === 'gmail_compose' && outcome.channel === 'email' && outcome.status === 'sent';
    const gmailLink = compose && outcome.compose_url
      ? link(outcome.compose_url, 'Open in Gmail ↗', 'secondary-link', `Open in Gmail: step ${outcome.touch} to ${outcome.to}`)
      : '';
    return `<div class="row"><div class="row-body"><h3>${escape(person(contactId(outcome))?.name || contactId(outcome))}</h3><p>${escape(channelName(outcome.channel || ''))}${outcome.touch ? ` · Step ${escape(outcome.touch)}` : ''} · ${escape(mode === 'gmail_compose' ? 'Open in Gmail' : label(mode || outcome.mode || ''))}${compose && outcome.to ? ` · ${escape(outcome.to)}` : ''}</p><p>${escape(outcome.detail || outcome.reason || '')}</p></div>${tag(compose ? 'Compose prepared' : label(outcome.reply_tag || outcome.status))}${gmailLink}</div>`;
  });
  return `<article class="panel"><h2>After-send log</h2>${rows.join('') || '<p class="empty">Nothing sent by this run yet.</p>'}</article>`;
}

function renderFeedbackForm() {
  const category = state.feedbackCategory;
  const excerpt = state.feedbackExcerpt;
  const tags = ['Too long', 'Wrong person', 'Weak evidence', 'Wrong angle', 'Don’t lead with security'];
  return `<h2>Give feedback</h2><form id="feedback-form">
    <p class="note-hint">Feedback goes to the GTM Engineer inbox.</p>
    <label class="field">Feedback type<select name="category">
      ${Object.entries({drafts:'Drafts & rules',research:'Research',bug:'App bug'}).map(([value, text]) => `<option value="${value}"${value === category ? ' selected' : ''}>${escape(text)}</option>`).join('')}
    </select></label>
    <div data-feedback-fields="drafts"${category === 'drafts' ? '' : ' hidden'}>
      <p class="note-hint">Draft feedback proposes rules for your approval. You can use text, tags, or a saved draft edit.</p>
      <div class="feedback-tags">${tags.map(text => `<label><input type="checkbox" name="tags" value="${escape(text)}">${escape(text)}</label>`).join('')}</div>
    </div>
    <div data-feedback-fields="research"${category === 'research' ? '' : ' hidden'}>
      <p class="note-hint">${excerpt ? 'Add a correction if needed.' : 'Describe what should change.'}</p>
      ${excerpt ? `<blockquote>“${escape(excerpt.quote)}”</blockquote>` : '<label class="field">Passage to flag · optional<textarea name="quote" rows="2" placeholder="Paste the wording from the report"></textarea></label>'}
      <fieldset class="type-chips" aria-label="Research issue">${['outdated', 'wrong', 'missing', 'suggestion'].map(kind => `<label><input type="radio" name="kind" value="${kind}" ${kind === 'outdated' ? 'checked' : ''}><span>${escape(label(kind))}</span></label>`).join('')}</fieldset>
      <label class="field">Source URL · optional<input name="source_url" type="url" placeholder="https://"${category === 'research' ? '' : ' disabled'}></label>
    </div>
    <p class="note-hint" data-feedback-fields="bug"${category === 'bug' ? '' : ' hidden'}>Include what happened and what you expected.</p>
    <label class="field">Your feedback<textarea name="text" maxlength="10000"${feedbackTextRequired(category) ? ' required' : ''}></textarea></label>
    <div class="form-actions"><button class="primary" type="submit">Send feedback</button></div>
  </form>`;
}

function feedbackTextRequired(category) {
  return category === 'bug' || (category === 'research' && !state.feedbackExcerpt);
}

function selectFeedbackCategory(form, category) {
  state.feedbackCategory = category;
  for (const group of form.querySelectorAll('[data-feedback-fields]')) {
    group.hidden = group.dataset.feedbackFields !== category;
  }
  form.elements.source_url.disabled = category !== 'research';
  form.elements.text.required = feedbackTextRequired(category);
}

async function submitFeedback(data) {
  const category = data.get('category');
  const text = data.get('text');
  if (feedbackTextRequired(category) && !text.trim()) throw new Error('Enter your feedback before sending.');
  switch (category) {
    case 'drafts': {
      const candidates = await action('feedback', {
        contact_id: state.contact,
        tags: data.getAll('tags'),
        text
      });
      return candidates.length ? 'Sent to GTM Engineer. Candidate rules saved for your review.' : 'Sent to the GTM Engineer inbox.';
    }
    case 'research': {
      const sourceUrl = data.get('source_url');
      await action('research-feedback', {
        ...(state.feedbackExcerpt || {section: 'General research', ...(data.get('quote') ? {quote: data.get('quote')} : {})}),
        kind: data.get('kind'),
        text,
        ...(sourceUrl ? {source_url: sourceUrl} : {})
      });
      state.feedbackExcerpt = null;
      return 'Sent to the GTM Engineer inbox.';
    }
    case 'bug':
      await action('bug-feedback', {text});
      return 'Sent to the GTM Engineer inbox.';
    default:
      throw new Error('Choose a feedback type.');
  }
}

function activeRulesEditor(book) {
  if (!book || !Array.isArray(book.rules)) return '';
  const lines = book.rules.filter(rule => rule.enabled !== false).map(rule => rule.text).join('\n');
  return `<details class="panel active-rules"><summary>Active rules</summary>
    <form id="active-rules-form" data-version="${escape(book.version)}">
      <label class="field">One rule per line<textarea name="rules" rows="10">${escape(lines)}</textarea></label>
      <button class="primary" type="submit">Save rules</button>
    </form></details>`;
}

function renderFeedbackLog(items) {
  const entries = items.map(item => {
    const flagged = ['wrong', 'outdated'].includes(item.kind);
    const canApprove = item.status !== 'approved' && item.section !== 'Application bug';
    return `<article class="feedback-entry">
      <div class="feedback-entry-tags">${tag(label(item.status))}${tag(flagged ? 'Marked ' + item.kind : label(item.kind), item.kind === 'wrong' ? 'red' : '')}
        ${flagged && (item.quote || item.fact_id) ? tag('Excluded from outreach', 'amber') : ''}</div>
      ${item.quote ? `<blockquote>“${escape(item.quote)}”</blockquote>` : ''}
      ${item.text ? `<div><span class="feedback-comment-label">Reviewer comment</span><p>${escape(item.text)}</p></div>` : ''}
      <div class="feedback-entry-footer"><code>${escape(item.section)}</code>
        ${canApprove ? `<div class="actions">${item.source_url ? `<button data-action="refresh-research-source" data-id="${escape(item.id)}">Approve &amp; refresh source</button>` : ''}
          <button class="primary" data-action="approve-research-feedback" data-id="${escape(item.id)}">Approve review</button></div>` : ''}</div>
    </article>`;
  }).join('');
  return `<section class="panel feedback-queue"><div class="feedback-log-heading"><h2>Research and app feedback</h2>
    ${tag(items.length + (items.length === 1 ? ' item' : ' items'))}</div>
    ${entries || '<p class="empty">No queued reviews.</p>'}
    <p class="feedback-log-link">See requests across all accounts in the <a href="#screen=gtm-engineer">GTM Engineer inbox ↗</a></p></section>`;
}

function renderFeedback() {
  const runRules = state.view?.rules;
  const ruleBook = Array.isArray(runRules?.rules) && runRules.version != null
    ? runRules : state.settings.active_rules || runRules;
  const editor = activeRulesEditor(ruleBook);
  if (!state.view) return `<section class="compact"><div class="heading"><h1>Feedback & rules</h1></div>
    ${renderDraftPreferences()}${editor}<p class="note-hint">Open a research run to give feedback on its drafts.</p></section>`;
  const rules = state.view.rules || {};
  const candidateRows = (rules.candidates || trace().rule_candidates || []).filter(rule => rule.status === 'pending').map(rule => {
    return `<article class="row rule-row"><div class="row-body"><p>${escape(rule.text)}</p>
      <div class="actions"><button class="primary" data-action="approve-rule" data-id="${escape(rule.id)}">Approve rule</button>
      <button class="icon" data-action="edit-rule" data-id="${escape(rule.id)}" aria-label="Edit candidate rule">✎</button>
      <button class="danger" data-action="delete-rule" data-id="${escape(rule.id)}">Reject</button></div></div></article>`;
  }).join('');
  return `${accountHeading()}<section class="compact"><div class="heading"><div><h1>Feedback & rules</h1><p class="subtitle">Candidates need your approval before they affect drafts.</p></div><div class="spacer"></div>${tag(`Version ${rules.version || trace().versions?.rules || 'Unknown'}`)}</div><section class="panel">${renderFeedbackForm()}${candidateRows ? `<details><summary>Review suggested rules</summary>${candidateRows}</details>` : ''}<details><summary>Saved draft edits</summary><div class="detail-body">${(trace().drafts || []).filter(draft=>draft.diff || draft.edit_diff).map(draft=>`<h3>${escape(person(contactId(draft))?.name || contactId(draft))}</h3><pre>${escape(typeof (draft.diff || draft.edit_diff) === 'string' ? draft.diff || draft.edit_diff : JSON.stringify(draft.diff || draft.edit_diff,null,2))}</pre>`).join('') || '<p>No saved draft edits.</p>'}</div></details></section>
    ${renderDraftPreferences()}
    ${editor}${renderFeedbackLog(state.view.research_feedback || [])}</section>`;
}

function sourcesTable(inReport = false) {
  const analysis = trace().model_fallback ? '<p class="note-hint">Gemini was used as the analysis fallback.</p>'
    : trace().versions?.model === 'gpt-6.1-terra' ? '<p class="note-hint">Analysis model · GPT-6.1 Terra</p>' : '';
  const table = `<div class="table-wrap" role="region" aria-label="Source health">
    <table class="source-table" role="table">
      <thead><tr role="row"><th scope="col">Source</th><th scope="col">Status</th><th scope="col">Notes</th><th scope="col">Fetched</th></tr></thead>
      <tbody>${(trace().sources || []).map(item=>`<tr role="row">
        <td role="cell"><strong>${escape(label(item.type))}</strong><br>${source(item.url)}</td>
        <td role="cell">${tag(label(item.status), item.status === 'ok' ? 'green' : item.status === 'blocked' ? 'amber' : '')}</td>
        <td role="cell">${researchProse(item.reason)}</td>
        <td role="cell"><span class="mobile-label" aria-hidden="true">Fetched </span>${escape(timestamp(item.fetched_at))}</td>
      </tr>`).join('')}</tbody>
    </table>
  </div>`;
  const meta = tag(`${(trace().sources || []).length} sources`);
  if (inReport) return `<details class="detail-card detail-disclosure" id="report-sources">
    <summary>Sources and research notes</summary><div class="detail-body">
      <div class="panel-head"><h4>Source health</h4>${meta}<button data-action="view-comments">View comments</button></div>
      ${analysis}${table}</div></details>`;
  return `<section class="panel"><div class="panel-head"><h2>Source health</h2>${meta}</div>${analysis}${table}</section>`;
}

function renderSources() {
  const canAdd = !state.settings.offline && trace().mode === 'live' && trace().input?.domain;
  return `${accountHeading()}${canAdd ? `<section class="panel"><h2>Add source</h2>
    <form id="add-source-form"><label class="field">Public source URL<input name="url" type="url" required maxlength="2048" placeholder="https://example.com/annual-report.pdf"></label>
    <label class="field">Public PDF (optional, up to 20 MB)<input name="pdf" type="file" accept="application/pdf,.pdf"></label>
    <p class="note-hint">Attach a PDF if the URL can’t be read automatically. The app uses the URL as a citation and creates a new research run.</p>
    <div class="form-actions"><button type="submit" class="primary">Add source and rerun</button></div></form></section>` : ''}${sourcesTable()}`;
}

function connectorFields() {
  const form = $('#connectors-form');
  return (state.settings.connectors?.connectors || []).map((row, index) => {
    const data = form ? new FormData(form) : null;
    return data ? {...row, ...Object.fromEntries(
      ['name','title','account_domain','path_type','relationship'].map(key => [key, String(data.get(`${key}-${index}`) || '').trim()])
    )} : row;
  });
}

function providerKeys(data) {
  return Object.fromEntries([...data.entries()].filter(([name, value]) =>
    ['TAVILY_API_KEY', 'OPENROUTER_API_KEY', 'OPENAI_API_KEY'].includes(name) && String(value).trim()));
}

function providerField(name, text, placeholder) {
  const status = state.settings.key_status?.[name];
  const badge = {env:'Set in environment', local:'Saved on this computer', missing:'Not added'}[status?.source] || 'Not added';
  const environmentKey = status?.source === 'env';
  return `<label class="field"><span class="provider-label">${escape(text)} ${tag(badge, status?.present ? 'green' : '')}</span><input name="${name}" type="password" autocomplete="off" spellcheck="false" placeholder="${escape(environmentKey ? 'Managed by your environment' : placeholder)}" ${environmentKey ? 'disabled' : ''}>${environmentKey ? '<span class="note-hint">The environment key takes priority. No replacement is saved here.</span>' : ''}</label>`;
}

function liveResearchReady() {
  const keys = state.settings.key_status;
  return Boolean(keys?.TAVILY_API_KEY?.present && (keys.OPENAI_API_KEY?.present || keys.OPENROUTER_API_KEY?.present));
}

function renderProviderSettings() {
  if (state.settings.provider_error) {
    const offlineHint = 'The DBS demo is available from the home screen.';
    return `<article class="panel provider-setup"><h2>Research tools</h2><p class="note-hint" role="alert">${escape(state.settings.provider_error)} Check config/local-keys.yml, then reload. ${offlineHint}</p></article>`;
  }
  return `<article class="panel provider-setup"><div class="panel-head"><h2>Research tools</h2><button type="button" class="key-instructions-toggle" data-action="toggle-key-instructions" aria-expanded="${state.keyInstructionsOpen ? 'true' : 'false'}">How to get your keys</button></div>
    ${state.keyInstructionsOpen ? `<div class="key-instructions">
      <p>Create keys in ${link('https://app.tavily.com', 'Tavily')} and
      ${link('https://platform.openai.com/api-keys', 'OpenAI')}. Paste both keys below.</p>
      <p>You can use ${link('https://openrouter.ai/keys', 'OpenRouter')}’s free models if you don’t have an OpenAI key. Do note that this can significantly reduce the quality of the research output.</p>
    </div>` : ''}
    <p class="small muted">Keys are saved on this computer.</p>
    ${state.settings.offline ? '<p class="note-hint">This session is using the offline demo.</p>' : ''}
    <form id="provider-keys-form" class="detail-body">
      ${providerField('TAVILY_API_KEY', 'Tavily API key', 'Paste your Tavily key')}
      ${providerField('OPENAI_API_KEY', 'OpenAI API key (primary model)', 'Paste your OpenAI key')}
      ${providerField('OPENROUTER_API_KEY', 'OpenRouter API key (alternative)', 'Paste your OpenRouter key')}
      <p class="note-hint">API keys are required for Live mode to power research analysis and outreach drafts.</p>
      <div class="form-actions"><button class="primary" type="submit">Save keys</button></div>
    </form></article>`;
}

function storedTone(value) {
  const original = state.settings.drafts?.tone || 'conversational';
  return value === capitalize(original) ? original : value;
}

function renderSettings() {
  return `<section class="compact"><div class="heading"><h1>API Keys</h1></div>
    ${renderProviderSettings()}
  </section>`;
}

function renderDraftPreferences() {
  const drafts = state.settings.drafts || {};
  return `<article class="panel"><h2>Draft preferences</h2>
      <form id="draft-preferences-form" class="detail-body">
        <div class="form-row">
          <label class="field">Tone<input name="tone" required value="${escape(capitalize(drafts.tone || 'conversational'))}"></label>
          <label class="field">Length<select name="length">${['short','standard'].map(value=>`<option value="${value}" ${drafts.length === value ? 'selected' : ''}>${label(value)}</option>`).join('')}</select></label>
        </div>
        <div class="form-row">
          <label class="field">Language<select name="language">${Object.entries({en:'English',id:'Indonesian',vi:'Vietnamese'}).map(([value,text])=>`<option value="${value}" ${drafts.language === value ? 'selected' : ''}>${text}</option>`).join('')}</select></label>
          <label class="field">Subject lines<select name="subject_mode"><option value="ai" ${drafts.subject_mode === 'ai' ? 'selected' : ''}>Generate</option><option value="templated" ${drafts.subject_mode === 'templated' ? 'selected' : ''}>Use template</option></select></label>
        </div>
        <div class="form-row">
          <label class="field">Signals in opening email<select name="email_signals">${[1,2].map(n=>`<option value="${n}" ${(drafts.email_signals || 1) === n ? 'selected' : ''}>${n}</option>`).join('')}</select></label>
          <label class="field">Customer case studies<select name="include_case_studies"><option value="yes">Include when relevant</option><option value="no" ${drafts.include_case_studies === false ? 'selected' : ''}>Omit from outreach</option></select></label>
        </div>
        <details><summary>Per-step instructions</summary><div class="detail-body">
          ${[[1,0],[3,3],[4,7]].map(([touch,day])=>`<label class="field">Day ${day} email<textarea name="instruction-${touch}" maxlength="5000">${escape(drafts.instructions?.[String(touch)] || '')}</textarea></label>`).join('')}
        </div></details>
        <p class="note-hint">Preferences apply to new drafts. Regenerate an existing draft to use them.</p>
        <div class="form-actions"><button class="primary" type="submit">Save preferences</button></div>
      </form>
    </article>`;
}

function renderTrace() {
  return `${accountHeading()}<section class="panel"><div class="panel-head"><h2>Saved trace</h2><a href="/api/runs/${encodeURIComponent(runID())}/trace" download>Download JSON ↗</a></div><pre>${escape(JSON.stringify(trace(),null,2))}</pre></section>`;
}

function openDialog(title, body, wide = false, selection = false) {
  const dialog = $('#dialog');
  if (dialog.open) dialog.close();
  dialog.className = selection ? 'selection-dialog' : wide ? 'wide-dialog' : '';
  dialog.innerHTML =
    `<div class="panel-head"><h2 id="dialog-title">${escape(title)}</h2><button class="icon" data-action="close-dialog" aria-label="Close dialog">×</button></div><p id="dialog-notice" role="alert" hidden></p>${body}`;
  dialog.showModal();
  if (selection) positionSelectionDialog();
}

async function resumeEmailReview(afterSend = false) {
  const review = state.review;
  delete review.result;

  state.checks = null;
  openDialog(`Step ${review.draft.touch} · ${review.draft.recipient || person(contactId(review.draft))?.name}`,
    reviewDialogHTML(review), true);
  await runChecks(++checksVersion, afterSend);
}

function closeDialog() {
  $('#dialog').close();
}

function positionSelectionDialog() {
  const dialog = $('#dialog');
  if (!dialog.open || !dialog.classList.contains('selection-dialog')) return;
  const viewport = window.visualViewport;
  const height = viewport?.height || innerHeight;
  const top = viewport?.offsetTop || 0;
  dialog.style.setProperty('--selection-max-height', `${Math.max(180, height - 32)}px`);
  dialog.style.setProperty('--sheet-bottom', `${Math.max(16, innerHeight - height - top + 16)}px`);
  if (innerWidth <= 760) return;
  const rect = selectionAnchor || {left: 16, bottom: 16};
  dialog.style.setProperty('--selection-left', `${Math.max(16, Math.min(rect.left, innerWidth - dialog.offsetWidth - 16))}px`);
  dialog.style.setProperty('--selection-top', `${Math.max(16, Math.min(rect.bottom + 10, innerHeight - dialog.offsetHeight - 16))}px`);
}

function commentDialog() {
  if (!state.selection?.quote) return;
  openDialog('Add note',
    `<blockquote>“${escape(state.selection.quote)}”</blockquote><form id="comment-form"><label class="field">Your note<textarea name="text" required maxlength="10000" placeholder="Add context for your outreach"></textarea></label><div class="form-actions"><button type="button" data-action="close-dialog">Cancel</button><button class="primary" type="submit">Save note</button></div></form>`, false, true);
  $('#selection-tools').hidden = true;
  $('#comment-form textarea').focus({preventScroll: true});
}

function notepadHTML(mobile = false) {
  const latest = [...(state.view?.notes || [])].reverse().find(note => ['account', 'my_notes'].includes(note.section));
  const interest = state.interestDraft ?? [...(state.view?.notes || [])].reverse().find(note => note.section === 'interest')?.text ?? 'Not specified';
  const options = [...new Set(['Not specified', 'Strategic named account', 'Inbound interest', 'Outbound research', 'Other', interest])];
  return `<form id="${mobile ? 'mobile-notes-form' : 'notes-form'}"><label class="field">Reason for interest<select name="interest">${options.map(value => `<option value="${escape(value)}" ${value === interest ? 'selected' : ''}>${escape(capitalize(value || 'Not specified'))}</option>`).join('')}</select></label><label class="field">Notepad<textarea name="text" aria-label="My notes" maxlength="10000" placeholder="Additional notes on the account">${escape(state.notesDraft ?? latest?.text ?? '')}</textarea></label>${mobile ? '<div class="form-actions"><button class="primary" type="submit">Save note</button></div>' : '<button class="wide" type="submit">Save note</button>'}</form>`;
}

async function saveAccountNotes(text, interest) {
  const id = runID();
  const quote = trace().input?.name || trace().input?.domain;
  const notes = [...(state.view?.notes || [])].reverse();
  const latestInterest = notes.find(note => note.section === 'interest')?.text || 'Not specified';
  const latestNote = notes.find(note => ['account','my_notes'].includes(note.section))?.text || '';
  const save = (section, value) => api(`/api/runs/${encodeURIComponent(id)}/comment`, {
    method:'POST', data:{data:{quote,section,author:'Rep',text:value}}
  });
  if (interest && interest !== latestInterest) await save('interest',interest);
  if (text.trim() && text !== latestNote) await save('account',text);
  if (runID() !== id) return false;
  const view = await api(`/api/runs/${encodeURIComponent(id)}`);
  if (runID() !== id) return false;
  state.view = view;
  if (state.notesDraft === text) state.notesDraft = null;
  if (state.interestDraft === interest) state.interestDraft = null;
  return true;
}

function showReportSection(id) {
  state.report = id;
  setReportSectionCollapsed(id, false);
  render();
  const target = $(`#report-${CSS.escape(id)}`);
  target?.scrollIntoView({block:'start'});
  const heading = target?.querySelector('h2, h3');
  if (heading) {
    heading.tabIndex = -1;
    heading.focus({preventScroll:true});
  }
}

function showContactGroup(id) {
  const buttons = $$('.contacts-layout [data-action="scroll-group"]');
  if (!buttons.some(button => button.dataset.group === id)) return;
  state.contactGroup = id;
  for (const button of buttons) {
    const active = button.dataset.group === id;
    button.classList.toggle('selected', active);
    if (active) button.setAttribute('aria-current', 'location');
    else button.removeAttribute('aria-current');
  }
  const cards = $$('#contact-list [data-contact-group]');
  const filter = id !== 'all-contacts' && id !== 'missing-roles';
  for (const card of cards) card.hidden = filter && card.dataset.contactGroup !== id;
  const empty = $('#empty-contact-centre');
  if (empty) empty.hidden = cards.some(card => !card.hidden);
  $(`#${filter ? 'contact-list' : id}`)?.scrollIntoView({behavior:'smooth',block:'start'});
}

function mobileNotesDialog(comments = false) {
  const count = state.view?.notes?.length || 0;
  openDialog(comments ? 'Comments' : 'My notes', comments ?
    `<button data-action="mobile-notes">‹ My notes</button>${commentsHTML()}` :
    `${notepadHTML(true)}<button class="wide" data-action="view-comments">View comments${count ? ` · ${count}` : ''}</button>`, false, true);
  $('#dialog').classList.add('notes-dialog');
}

function commentsHTML() {
  const notes = state.view?.notes || [];
  return `${notes.map(note=>`<button class="comment-item" data-action="jump-comment" data-id="${escape(note.id)}"><time datetime="${escape(note.timestamp)}">${escape(timestamp(note.timestamp))}</time><p>${escape(note.text)}</p>${note.quote ? `<blockquote>“${escape(note.quote)}”</blockquote>` : tag('My notes')}<span class="small" style="color:var(--blue)">${note.quote ? 'Jump to comment ↗' : 'View note ↗'}</span></button>`).join('') || '<p class="empty">No comments yet. Highlight information on the report to add one.</p>'}`;
}

function renderComments() {
  const sidebar = $('#comments');
  sidebar.hidden = !state.commentsOpen;
  document.body.classList.toggle('comments-open', state.commentsOpen);
  const notes = state.view?.notes || [];
  sidebar.innerHTML =
    `<div class="panel-head"><h2>Comments <span class="muted small">${notes.length}</span></h2><button class="icon" data-action="close-comments" aria-label="Close comments">×</button></div>${commentsHTML()}`;
}

function quoteRange(element, quote) {
  const walker = document.createTreeWalker(element, NodeFilter.SHOW_TEXT, {
    acceptNode: node => node.parentElement.closest('button') ? NodeFilter.FILTER_REJECT : NodeFilter
      .FILTER_ACCEPT,
  });
  const positions = [];
  let fullText = '';
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    // Selection text includes layout line breaks absent from DOM text nodes.
    // Preserve the saved quote, but match its characters back to real offsets.
    for (let offset = 0; offset < node.length; offset++) {
      if (/\s/.test(node.textContent[offset])) continue;
      fullText += node.textContent[offset];
      positions.push({node, offset});
    }
  }
  let needle = quote.replace(/\s/g, '');
  if (!needle) return null;
  let start = fullText.indexOf(needle);
  if (start < 0) {
    // Older annotations can include a date prefix or predate display capitalization.
    const withoutDate = quote.replace(/^\d{4}-\d{2}-\d{2}\s*[—–:]\s*/u,'');
    for (const variant of [quote, withoutDate]) {
      needle = normalizeResearchText(variant).replace(/\s/g,'');
      if (!needle) continue;
      const literal = needle.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
      const match = new RegExp(literal, 'iu').exec(fullText);
      if (match) {
        start = match.index;
        break;
      }
    }
  }
  if (start < 0) return null;
  const first = positions[start];
  const last = positions[start + needle.length - 1];
  if (!first || !last) return null;
  const range = document.createRange();
  range.setStart(first.node, first.offset);
  range.setEnd(last.node, last.offset + 1);
  return range;
}

function markDisputedResearch() {
  const exclusions = state.view?.outreach_exclusions;
  if (!exclusions?.fact_ids?.length && !exclusions?.quotes?.length) return;
  for (const node of $$('[data-commentable]')) {
    const words = (node.textContent || '').toLowerCase().match(/[\p{L}\p{N}_]+/gu) || [];
    const passage = ` ${words.join(' ')} `;
    if (exclusions.fact_ids.includes(node.dataset.factId) || exclusions.quotes.some(q => passage.includes(` ${q} `))) {
      node.insertAdjacentHTML('beforeend', tag('Excluded from outreach', 'amber'));
    }
  }
}

function anchorFor(note) {
  const targets = $$('[data-commentable]');
  const direct = targets.find(target => target.dataset.section === note.section && (!note.fact_id || target.dataset.factId === note.fact_id) && quoteRange(target,note.quote)) ||
    targets.find(target => note.fact_id && target.dataset.factId === note.fact_id && quoteRange(target, note
      .quote)) ||
    targets.find(target => target.dataset.section === note.section && quoteRange(target, note.quote));
  if (direct) return direct;
  const fact = (trace().facts || []).find(row => row.id === note.fact_id);
  const quote = researchClaimKey(note.quote);
  if (!fact || !quote || !researchClaimKey(fact.claim).includes(quote)) return;
  // Derived trigger IDs can differ from the original evidence ID. Require unchanged
  // source prose as well as the exact quote before moving a pin to its canonical home.
  return targets.find(target => [...target.querySelectorAll('[id^="research-claim-"]')].some(span => {
    const text = researchClaimKey(span.textContent);
    return text && researchClaimKey(fact.claim).includes(text) && text.includes(quote);
  }) && quoteRange(target,note.quote));
}

function attachCommentPins() {
  for (const note of state.view?.notes || []) {
    if (!note.quote) continue;
    const target = anchorFor(note);
    const range = target && quoteRange(target, note.quote);
    if (!range) continue;
    const pin = document.createElement('button');
    pin.className = 'note-pin';
    pin.dataset.action = 'open-comment';
    pin.dataset.id = note.id;
    pin.setAttribute('aria-label', `View comment: ${note.text}`);
    pin.innerHTML = icon;
    const citation = range.endContainer?.parentElement?.closest('a[href]');
    if (citation) citation.after(pin);
    else {
      range.collapse(false);
      range.insertNode(pin);
    }
  }
}

function captureSelection(event) {
  if (state.screen !== 'research' || $('#dialog').open || event?.target.closest(
      '#selection-tools,.comment-sidebar,button,input,textarea,select')) return;
  const selection = window.getSelection();
  if (!selection?.rangeCount || selection.isCollapsed || !selection.toString().trim()) {
    $('#selection-tools').hidden = true;
    return;
  }
  const range = selection.getRangeAt(0);
  const start = (range.startContainer.nodeType === Node.ELEMENT_NODE ? range.startContainer : range.startContainer
    .parentElement).closest('[data-commentable]');
  const end = (range.endContainer.nodeType === Node.ELEMENT_NODE ? range.endContainer : range.endContainer
    .parentElement).closest('[data-commentable]');
  if (!start || start !== end || !$('#main').contains(start)) {
    $('#selection-tools').hidden = true;
    state.selection = null;
    return;
  }
  state.selection = {
    quote: selection.toString().trim(),
    section: start.dataset.section || 'summary',
    fact_id: start.dataset.factId || null
  };
  const rects = range.getClientRects();
  const rect = rects[rects.length - 1] || range.getBoundingClientRect();
  selectionAnchor = range.getBoundingClientRect();
  const toolbar = $('#selection-tools');
  toolbar.hidden = false;
  toolbar.style.left = `${Math.max(10,Math.min(rect.left,innerWidth-toolbar.offsetWidth-10))}px`;
  // Above the selection keeps phone selection handles free.
  toolbar.style.top = `${Math.max(8,Math.min(rect.top-toolbar.offsetHeight-8,innerHeight-toolbar.offsetHeight-10))}px`;
}

function jumpToComment(id) {
  const note = state.view.notes.find(item => item.id === id);
  if (!note) return;
  if ($('#dialog').open && $('#dialog').classList.contains('notes-dialog')) closeDialog();
  const openResearch = () => state.screen === 'research' ? render() : navigate('research');
  if (!note.quote) {
    state.commentsOpen = false;
    openResearch();
    if (innerWidth <= 760) return mobileNotesDialog();
    $('#notes-form textarea')?.scrollIntoView({
      block: 'center',
      behavior: 'smooth'
    });
    $('#notes-form textarea')?.focus({
      preventScroll: true
    });
    return;
  }
  state.commentsOpen = innerWidth > 760;
  // Try the original section before the full report, where every sourced fact
  // can be located. Never attach a comment to an unrelated, changed passage.
  state.report = note.section === 'detail' ? 'detail' : note.section?.startsWith('evidence:') ? 'evidence' : 'summary';
  openResearch();
  let pin = $(`.note-pin[data-id="${CSS.escape(id)}"]`);
  if (!pin && note.fact_id) {
    state.report = 'detail';
    render();
    pin = $(`.note-pin[data-id="${CSS.escape(id)}"]`);
  }
  if (!pin) {
    notice('This passage has changed. Its original quote is saved in Comments.');
    state.commentsOpen = true;
    renderComments();
    return;
  }
  expandCollapsedReportSection(pin);
  for (let parent = pin.parentElement; parent; parent = parent.parentElement)
    if (parent.tagName === 'DETAILS') parent.open = true;
  pin.scrollIntoView({
    behavior: 'smooth',
    block: 'center'
  });
  const target = pin.closest('[data-commentable]');
  target.classList.remove('comment-flash');
  requestAnimationFrame(() => target.classList.add('comment-flash'));
  pin.focus({
    preventScroll: true
  });
}
async function copyDraft(draft) {
  if (draft?.formatting && navigator.clipboard?.write && globalThis.ClipboardItem) {
    const html = formattedBody(draft.formatting, true).replace(/\n/g, '<br>');
    try {
      await navigator.clipboard.write([new ClipboardItem({
        'text/plain': new Blob([draft.text], {type:'text/plain'}),
        'text/html': new Blob([html], {type:'text/html'}),
      })]);
      notice('Copied.');
      return;
    } catch { /* Fall back to plain text on browsers without rich clipboard access. */ }
  }
  await copyText(draft?.text || draft?.body || '');
}

async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text);
    notice('Copied.');
  } catch {
    openDialog('Copy text',
      `<p class="intro">Clipboard access is unavailable. Select and copy the text below.</p><textarea id="copy-fallback" readonly aria-label="Text to copy">${escape(text)}</textarea><div class="form-actions"><button data-action="close-dialog">Done</button></div>`,
      true);
    $('#copy-fallback').select();
  }
}
function showPanelOrder() {
  state.panelOrder = [...(state.view?.panel_order || state.settings.rep_prefs?.panel_order || ['section_nav',
    'my_notes', 'source_health'
  ])];
  renderPanelOrder();
}

function renderPanelOrder() {
  const panels = state.panelOrder.map((id,index) => ({id,index})).filter(row => row.id !== 'source_health');
  const names = {
    section_nav: 'Report navigation',
    my_notes: 'My notes',
    source_health: 'Source health'
  };
  openDialog('Arrange research panels',
    `<div class="panel-order">${panels.map(({id,index},position)=>`<div class="row"><span class="row-body">${escape(names[id] || label(id))}</span><button class="icon" data-action="move-panel" data-index="${index}" data-direction="${(panels[position-1]?.index ?? index)-index}" ${position===0 ? 'disabled' : ''} aria-label="Move ${escape(names[id])} up">↑</button><button class="icon" data-action="move-panel" data-index="${index}" data-direction="${(panels[position+1]?.index ?? index)-index}" ${position===panels.length-1 ? 'disabled' : ''} aria-label="Move ${escape(names[id])} down">↓</button></div>`).join('')}</div><div class="form-actions"><button data-action="reset-panels">Reset</button><button class="primary" data-action="save-panels">Save order</button></div>`
    );
}

document.addEventListener('click', async event => {
  const reference = event.target.closest('a[data-research-fact]');
  if (reference) {
    if (event.button > 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    focusResearchFact(reference.dataset.researchFact);
    return;
  }
  if (event.target.closest('a[href]')) return;
  const control = event.target.closest('[data-action]');
  if (!control || control.disabled) return;
  const name = control.dataset.action;
  const busyKey = ['start-demo-research', 'start-live-research'].includes(name) ? 'research-mode' : name;
  await work(busyKey, async () => {
    switch (name) {
      case 'retry-report-section':
        await retryResearchSection(control.dataset.sectionId);
        break;
      case 'dismiss-notice':
        $('#notice').hidden = true;
        break;
      case 'close-dialog':
        if (state.review?.result?.compose?.length) await resumeEmailReview();
        else closeDialog();
        break;
      case 'start-live-research':
      case 'start-demo-research':
      case 'new-search':
        if (name === 'start-live-research' && !liveResearchReady()) {
          navigate('settings');
          break;
        }
        if (name !== 'new-search') {
          await setting({operation: name === 'start-demo-research' ? 'enable-demo-research' : 'enable-live-research'});
        }
        state.researchWatch = null;
        clearResearchNotice();
        rememberPage();
        resetRunState();
        state.searchVersion += 1;
        state.searchController?.abort();
        state.view = null;
        state.query = '';
        state.candidates = [];
        navigate('start');
        $(state.settings.offline ? '[data-action="open-dbs-demo"]' : '#company-search')?.focus();
        break;
      case 'open-dbs-demo':
        await startCandidateRun({name:'DBS', domain:'dbs.com'});
        break;
      case 'navigate':
        navigate(control.dataset.screen, state.contact, {
          feedbackExcerpt: control.dataset.feedbackContext === 'selection' ? state.selection : null
        });
        break;
      case 'refresh-history':
        await loadRunHistory();
        break;
      case 'toggle-gtm-history':
        state.gtmHistoryCollapsed = !state.gtmHistoryCollapsed;
        render();
        $('[data-action="toggle-gtm-history"]').focus();
        break;
      case 'refresh-gtm-engineer':
        await loadGtmEngineer();
        break;
      case 'refresh-outreach-history':
        await loadOutreachHistory({sync: isRepliesPage(state.screen)});
        break;
      case 'confirm-history-sent':
        await updateOutreachHistory(control.dataset.historyRun, control.dataset.historyId, {operation:'confirm'});
        notice('Marked sent. No message was sent by the app.');
        break;
      case 'log-history-reply': {
        const {historyRun, historyId} = control.dataset;
        const entry = state.outreachHistory.entries.find(row => row.run_id === historyRun && row.id === historyId);
        if (!entry?.can_reply) break;
        openDialog(`Log a reply from ${entry.recipient}`, `<form id="history-reply-form" data-history-run="${escape(historyRun)}" data-history-id="${escape(historyId)}">
          <label class="field">Reply type<select name="reply_tag" required><option value="">Choose a type</option>${state.outreachHistory.reply_tags.map(value => `<option>${escape(value)}</option>`).join('')}</select></label>
          <label class="field">Reply<textarea name="text" required maxlength="10000" placeholder="Paste the reply or summarize it"></textarea></label>
          <p class="note-hint">This is saved on this computer. It won’t send a message.</p>
          <div class="form-actions"><button type="button" data-action="close-dialog">Cancel</button><button class="primary" type="submit">Save reply</button></div>
        </form>`);
        break;
      }
      case 'go-back':
        await goBack();
        break;
      case 'clear-history':
        await clearHistory(control.dataset.key);
        break;
      case 'track-account':
        await trackAccount(control.dataset.id, control.getAttribute('aria-pressed') !== 'true');
        break;
      case 'open-run':
        await openSavedRun(control.dataset.id, control.dataset.screen || 'research');
        break;
      case 'view-contacts':
        navigate('contacts');
        break;
      case 'start-run':
        await startCandidateRun(state.candidates[Number(control.dataset.index)]);
        break;
      case 'header-start-run':
        await startCandidateRun(state.headerCandidates[Number(control.dataset.index)]);
        break;
      case 'toggle-key-instructions':
        state.keyInstructionsOpen = !state.keyInstructionsOpen;
        render();
        break;
      case 'toggle-header-search':
        state.headerSearchOpen = !state.headerSearchOpen;
        if (!state.headerSearchOpen) resetHeaderSearch();
        renderChrome();
        if (state.headerSearchOpen) $('#header-company-search')?.focus();
        break;
      case 'close-header-search':
        resetHeaderSearch();
        renderChrome();
        break;
      case 'report-section':
        showReportSection(control.dataset.section);
        break;
      case 'toggle-report-section':
        toggleReportSection(control.dataset.section);
        break;
      case 'copy-report-section': {
        await copyReportSection(control.dataset.section);
        break;
      }
      case 'rerun-research':
        await startCandidateRun(state.view.rerun_target || trace().input, trace().input?.view || 'ae');
        break;
      case 'focus-notes':
        if (innerWidth <= 760) {
          mobileNotesDialog();
          break;
        }
        $('#notes-form textarea')?.focus();
        break;
      case 'mobile-notes':
        mobileNotesDialog();
        break;
      case 'view-comments':
        if (innerWidth <= 760) {
          mobileNotesDialog(true);
          break;
        }
        state.commentsOpen = true;
        renderComments();
        $('#comments button')?.focus();
        break;
      case 'close-comments':
        state.commentsOpen = false;
        renderComments();
        break;
      case 'open-comment':
        state.commentsOpen = true;
        renderComments();
        $(`.comment-item[data-id="${CSS.escape(control.dataset.id)}"]`)?.focus();
        break;
      case 'jump-comment':
        jumpToComment(control.dataset.id);
        break;
      case 'comment-selection':
        commentDialog();
        break;
      case 'panel-order':
        showPanelOrder();
        break;
      case 'move-panel': {
        const from = Number(control.dataset.index),
          to = from + Number(control.dataset.direction);
        [state.panelOrder[from], state.panelOrder[to]] = [state.panelOrder[to], state.panelOrder[from]];
        renderPanelOrder();
        break;
      }
      case 'save-panels':
        await setting({
          operation: 'panel-order',
          panel_order: state.panelOrder
        });
        if (runID()) await loadRun();
        closeDialog();
        render();
        notice('Panel order saved.');
        break;
      case 'reset-panels':
        await setting({
          operation: 'reset-panels'
        });
        if (runID()) await loadRun();
        closeDialog();
        render();
        notice('Default order restored.');
        break;
      case 'deprioritise-contact':
      case 'cancel-deprioritise':
        toggleDeprioritise(control, name === 'deprioritise-contact');
        break;
      case 'restore-contact':
        await action('restore-contact', {
          contact_id: control.dataset.id
        });
        state.checks = null;
        render();
        break;
      case 'send-outreach':
        await openContactOutreach(control.dataset.id);
        break;
      case 'message-connector': {
        const {id, via} = control.dataset;
        const draft = sendDraft(id, via);
        if (!draft) throw new Error('No open introduction is available for this connector.');
        state.contact = id;
        state.touch = draft.touch;
        state.channel = draft.channel;
        await openReviewDialog(id, draft.touch, {via});
        break;
      }
      case 'scroll-group':
        showContactGroup(control.dataset.group);
        break;
      case 'rank-contact':
        openContactRankDialog(control.dataset.id);
        break;
      case 'add-contact':
        openDialog('Add a contact',
          `<form id="add-contact-form"><label class="field">Name<input name="name" required maxlength="200"></label><label class="field">Role / title<input name="title" required maxlength="300"></label><label class="field">Public profile URL (optional)<input name="url" type="url" placeholder="https://"></label><label class="check-label" style="margin-top:16px"><input type="checkbox" name="connector">A connector I know</label><p class="note-hint">Starts as predicted until you verify the role. No email or phone lookup.</p><div class="form-actions"><button class="primary" type="submit">Add contact</button></div></form>`
          );
        break;
      case 'retry-linkedin':
        await action('regenerate', {contact_id:state.contact, retry_note:activeDraft().id});
        render();
        break;
      case 'regenerate-contact':
        await regenerateContactDraft(state.contact);
        break;
      case 'open-contact': {
        const step = nextStep(control.dataset.id);
        const target = outreachTarget(person(control.dataset.id));
        if (!target) return;
        if (state.view?.stale_openers?.[target.id]) {
          const run = runID();
          await prepareContactDrafts(target, run);
          if (run !== runID()) return;
        }
        state.touch = step?.touch || null;
        state.channel = step?.channel || null;
        navigate('sequence', target.id);
        break;
      }
      case 'select-step':
        state.touch = Number(control.dataset.touch);
        state.channel = control.dataset.channel;
        render();
        break;
      case 'intro-kind':
        state.introductionKinds[state.contact] = control.dataset.kind;
        render();
        break;
      case 'select-reach':
        selectReach(control.dataset.method);
        break;
      case 'format-draft':
        applyDraftFormat(control.dataset.command, control);
        break;
      case 'edit-draft': {
        const draft = activeDraft();
        if (!draft) return;
        state.editingDraft = draftKey(draft);
        state.draftEdit = {};
        render();
        document.querySelector('#draft-rich-body')?.focus();
        break;
      }
      case 'revert-edit-draft': {
        const draft = activeDraft();
        if (!draft || state.editingDraft !== draftKey(draft) || typeof draft.original?.text !== 'string') break;
        state.draftEdit = {subject: draft.original.subject || '', text: draft.original.text, formatting: []};
        render();
        $('#draft-rich-body')?.focus();
        break;
      }
      case 'cancel-edit-draft':
        stopEditingDraft();
        render();
        break;
      case 'copy-draft':
        if (!canCopyDraft()) return;
        await copyDraft(activeDraft());
        break;
      case 'approve-all':
        await enterApproval();
        break;
      case 'approve-contact':
        if (activeDraft()) await openReviewDialog(state.contact, activeDraft().touch);
        break;
      case 'human-approval':
        if (state.review) {
          state.approved = false;
          updateSendGate();
          if (control.checked) {
            const review = state.review;
            review.error = '';
            try {
              await approveReviewDraft(review);
            } catch (error) {
              if (state.review === review) {
                review.error = error.message;
                control.checked = false;
              }
              throw error;
            }
            if (state.review === review && review.error) control.checked = false;
          }
          break;
        }
        state.approved = control.checked;
        updateSendGate();
        break;
      case 'copy-review':
        if (state.review?.result || state.review?.composeOutcome) await copyDraft(state.review.draft);
        break;
      case 'retry-email-checks':
        await runChecks();
        break;
      case 'retry-gmail':
      case 'send': {
        let reservedTab;
        if (name === 'retry-gmail') {
          const draft = activeDraft();
          if (!draft || !pendingGmailCompose(state.view.sequence.find(row => row.id === draft.id))) return;
          reservedTab = globalThis.window?.open?.('about:blank', '_blank') || null;
          if (reservedTab) reservedTab.opener = null;
          try {
            await openReviewDialog(state.contact, draft.touch);
          } finally {
            if (state.review?.draft.id !== draft.id || !canSend(true)) reservedTab?.close();
          }
          if (state.review?.draft.id !== draft.id) return;
        }
        if (!canSend(true)) return;
        const approval = state.approval;
        const review = state.review;
        const whatsappOnly = isWhatsAppApproval(approvalScope());
        const data = {
          ...approvalPayload(),
          send_mode: whatsappOnly ? 'dry_run' : 'gmail_compose',
          ...(canAddressInGmail() && !Object.keys(approvalRecipientPayload()).length ? {address_in_gmail:true} : {}),
          approved: review?.draft.channel === 'email' || state.approved,
          ...(whatsappOnly ? {acknowledged_warnings: state.checks.filter(check => check.result === 'warn').map(check => check.id)} : {})
        };
        // Reserve the tab during the click so the browser allows it after the checks and request.
        const gmailTab = name === 'retry-gmail' ? reservedTab : review?.draft.channel === 'email' ? globalThis.window?.open?.('about:blank', '_blank') : null;
        if (gmailTab) gmailTab.opener = null;
        let gmailOpened = false;
        ++checksVersion;
        let editor;
        let result;
        try {
          if (checksRequest) await checksRequest.catch(() => {});
          if (state.approval !== approval) return;
          editor = review && $('#review-draft');
          if (editor) editor.inert = true;
          result = await action('send', data);
          const compose = review && result.compose?.find(row => row.id === review.draft.id);
          const url = compose && safeURL(compose.url);
          if (state.approval === approval && gmailTab && !gmailTab.closed && url &&
              new URL(url).origin === 'https://mail.google.com') {
            gmailTab.location.replace(url);
            gmailOpened = true;
          }
        } finally {
          if (gmailTab && !gmailOpened) gmailTab.close();
          if (editor) editor.inert = false;
        }
        if (state.approval !== approval) {
          if (review && runID() === review.run) render();
          return;
        }
        state.approved = false;
        state.checks = Object.keys(result.exports || {}).length ? null : result.checks || null;
        render();
        if (review) {
          if (gmailOpened && result.outcomes?.length) {
            review.composeOutcome = result.outcomes.find(row => row.compose_url && contactId(row) === contactId(review.draft) && Number(row.touch) === Number(review.draft.touch))?.id;
            await resumeEmailReview(true);
          } else if (!showReviewResult(review, result)) {
            if ($('#human-approval')) $('#human-approval').checked = false;
            updateApprovalChecks();
            notice('Preparation blocked. See the reasons by the send button.', 'error', true);
          }
          break;
        }
        const ready = result.compose?.length || 0;
        if (ready) {
          notice(`${ready} email${ready === 1 ? '' : 's'} ready to open in Gmail. Use the links in the After-send log, then click Send in Gmail.`);
        } else if (Object.keys(result.exports || {}).length) {
          if (result.outcomes?.length && result.outcomes.every(row => row.channel === 'whatsapp')) {
            const copied = result.outcomes.map(outcome => draftsFor(contactId(outcome))
              .find(draft => Number(draft.touch) === Number(outcome.touch))?.text || '').join('\n\n');
            await copyText(copied);
            notice('WhatsApp draft ready. Nothing was delivered.');
          } else if (result.send_mode === 'gmail_compose') {
            notice('No emails to open in Gmail. Non-email drafts are ready to copy.');
          }
        } else {
          notice('Preparation blocked. See the reasons by the send button.', 'error', true);
        }
        if (!state.checks && state.screen === 'approve') await runChecks(++checksVersion, true);
        break;
      }
      case 'approve-rule':
        await action('approve-rule', {
          candidate_id: control.dataset.id
        });
        render();
        notice('Rule approved. Regenerate to use it.');
        break;
      case 'toggle-rule':
        await action('edit-rule', {
          rule_id: control.dataset.id,
          enabled: control.checked
        });
        render();
        break;
      case 'edit-rule': {
        const rule = [...state.view.rules.rules, ...(state.view.rules.candidates || [])].find(item => item.id === control.dataset.id);
        openDialog('Edit rule',
          `<form id="edit-rule-form" data-rule-id="${escape(rule.id)}"><label class="field">Rule<textarea name="text" required maxlength="10000">${escape(rule.text)}</textarea></label><div class="form-actions"><button class="danger" type="button" data-action="delete-rule" data-id="${escape(rule.id)}">Delete rule</button><button class="primary" type="submit">Save rule</button></div></form>`
          );
        break;
      }
      case 'delete-rule':
        await action('edit-rule', {
          rule_id: control.dataset.id,
          delete: true
        });
        closeDialog();
        render();
        break;
      case 'approve-research-feedback':
      case 'refresh-research-source':
        await action('approve-research-feedback', {
          item_id: control.dataset.id,
          refresh_source: name === 'refresh-research-source'
        });
        render();
        notice('Review approved.');
        break;
      case 'add-connector': {
        state.settings.connectors.connectors = [...connectorFields(), {
          name:'', title:'', account_domain:trace().input?.domain || '',
          path_type:'former_teammate', relationship:'',
        }];
        render();
        const fields = $$('.connector-fields').at(-1);
        fields?.scrollIntoView({block:'center'});
        fields?.querySelector('input')?.focus({preventScroll:true});
        break;
      }
      case 'remove-connector':
        state.settings.connectors.connectors = connectorFields().filter((_,index)=>index !== Number(control.dataset.index));
        render();
        break;
      case 'refresh-positioning': {
        const proposal = await setting({
          operation: 'refresh-positioning'
        });
        if (proposal.status === 'no_changes') {
          notice('Positioning is already up to date.');
          break;
        }
        openDialog('Proposed positioning update',
          `<p class="intro">Review this diff. Active positioning has not changed.</p><pre>${escape(typeof proposal.diff === 'string' ? proposal.diff : JSON.stringify(proposal.diff,null,2))}</pre><div class="form-actions"><button data-action="close-dialog">Cancel</button><button class="primary" data-action="approve-positioning" data-id="${escape(proposal.id)}">Approve update</button></div>`,
          true);
        break;
      }
      case 'approve-positioning':
        await setting({
          operation: 'approve-positioning',
          proposal_id: control.dataset.id
        });
        closeDialog();
        render();
        notice('Positioning version approved.');
        break;
    }
  }, control.tagName === 'BUTTON' ? control : null);
});

document.addEventListener('submit', async event => {
  const form = event.target;
  event.preventDefault();
  const data = new FormData(form);
  const name = form.dataset?.form || form.id;
  await work(name, async () => {
    switch (name) {
      case 'copy-partner-intro':
        await copyText(String(data.get('message')).trim());
        break;
      case 'introduction-form': {
        const contact = person(form.dataset.id);
        const acquaintance = String(data.get('acquaintance') || '').trim();
        if (!acquaintance) throw new Error('Enter the first name of your mutual acquaintance.');
        if (contact && state.outreachPath === 'introduction') await copyText(introductionMessage(contact, acquaintance));
        break;
      }
      case 'add-source-form': {
        const current = runID();
        const url = String(data.get('url') || '').trim();
        const file = data.get('pdf');
        if (file?.size > 20_000_000) throw new Error('Choose a PDF file up to 20 MB.');
        notice('Running research with the added source…', 'info', true);
        const view = await api(`/api/runs/${encodeURIComponent(current)}/research-source?${new URLSearchParams({url})}`, {
          method: 'POST', pdf: file?.size ? file : undefined,
        });
        if (runID() !== current) break;
        resetRunState();
        state.view = view;
        navigate('sources');
        const sourceRow = trace().sources.find(row => row.type === 'manual_source' && row.url === url.split('#')[0]);
        if (sourceRow?.status === 'ok') notice('Source added. The updated report is under Research.');
        else notice(sourceRow?.reason || 'The added source could not be read. Try attaching a public PDF.', 'error', true);
        break;
      }
      case 'confirm-review-sent': {
        const review = state.review;
        if (!review?.composeOutcome || review.run !== runID()) break;
        await updateOutreachHistory(review.run, review.composeOutcome, {operation:'confirm'});
        if (state.review === review) closeDialog();
        notice('Email sent');
        break;
      }
      case 'search-form':
        clearTimeout(searchTimer);
        state.query = data.get('query');
        await searchCompanies();
        break;
      case 'header-search-form':
        clearTimeout(headerSearchTimer);
        state.headerQuery = data.get('query');
        await searchHeaderCompanies();
        break;
      case 'notes-form':
      case 'mobile-notes-form':
        if (!await saveAccountNotes(data.get('text'), data.get('interest'))) break;
        render();
        if (form.id === 'mobile-notes-form') mobileNotesDialog();
        notice('Note saved in this run.');
        break;
      case 'comment-form':
        await action('comment', {
          ...state.selection,
          author: 'Rep',
          text: data.get('text')
        });
        closeDialog();
        state.selection = null;
        window.getSelection()?.removeAllRanges();
        render();
        notice('Comment pinned.');
        break;
      case 'deprioritise-contact-form':
        await action('deprioritise-contact', {
          contact_id: form.dataset.id,
          reason: String(data.get('reason') || '').trim()
        });
        state.checks = null;
        render();
        break;
      case 'rank-contact-form':
        await action('rank-contact', {contact_id: form.dataset.id, rank: Number(data.get('rank'))});
        closeDialog();
        render();
        break;
      case 'add-contact-form':
        await action('add-contact', {
          name: data.get('name'),
          title: data.get('title'),
          url: data.get('url') || null,
          connector: data.has('connector')
        });
        closeDialog();
        render();
        notice('Predicted contact added.');
        break;
      case 'edit-draft-form': {
        const draft = activeDraft();
        const runs = formatRuns($('#draft-rich-body'));
        const text = formattedBody(runs, false);
        if (!text.trim()) throw new Error('Enter draft text before saving.');
        await saveDraft(draft, text, data.get('subject'), runs.some(r => Object.keys(r).length > 1) ? runs : []);
        stopEditingDraft();
        state.checks = null;
        render();
        notice('Draft and edit diff saved.');
        break;
      }
      case 'regenerate-form': {
        const contact = contactId(activeDraft()) || person(state.contact)?.linked_intro?.target_contact_id || state.contact;
        await regenerateContactDraft(contact, {
          focus_signal: data.get('focus_signal') || null,
          use_notes: data.has('use_notes')
        });
        break;
      }
      case 'outcome-form':
        await action('outcome', {
          contact_id: contactId(activeDraft()) || state.contact,
          touch: activeDraft()?.touch || 1,
          status: data.get('status'),
          reply_tag: data.get('status') === 'replied' ? data.get('reply_tag') : null
        });
        render();
        notice('Outcome saved.');
        break;
      case 'history-reply-form':
        await updateOutreachHistory(form.dataset.historyRun, form.dataset.historyId, {
          operation:'reply', reply_tag:data.get('reply_tag'), text:data.get('text')
        });
        closeDialog();
        notice('Reply logged.');
        break;
      case 'active-rules-form':
        await setting({section:'active_rules', changes:{text:String(data.get('rules') || ''), version:Number(form.dataset.version)}});
        if (state.view) state.view.rules = {...state.view.rules, ...state.settings.active_rules};
        render();
        notice('Active rules saved.');
        break;
      case 'draft-preferences-form': {
        const instructions = {...(state.settings.drafts?.instructions || {})};
        for (const touch of [1,3,4]) {
          const value = String(data.get(`instruction-${touch}`) || '').trim();
          if (value) instructions[String(touch)] = value;
          else delete instructions[String(touch)];
        }
        await setting({section:'drafts',changes:{
          tone:storedTone(data.get('tone')), length:data.get('length'), language:data.get('language'),
          subject_mode:data.get('subject_mode'), email_signals:Number(data.get('email_signals')), include_case_studies:data.get('include_case_studies') === 'yes',
          instructions,
        }});
        if (runID()) await loadRun();
        render();
        notice('Draft preferences saved. Regenerate to apply them.');
        break;
      }
      case 'feedback-form': {
        const message = await submitFeedback(data);
        render();
        notice(message);
        break;
      }
      case 'edit-rule-form':
        await action('edit-rule', {
          rule_id: form.dataset.ruleId,
          text: data.get('text')
        });
        closeDialog();
        render();
        notice('Rule version saved.');
        break;
      case 'provider-keys-form': {
        const keys = providerKeys(data);
        try {
          await setting({operation:'local-keys', keys});
        } finally {
          $$('input[type="password"]', form).forEach(input => { input.value = ''; });
        }
        render();
        notice('Keys checked with the provider and saved. API keys stay hidden.');
        break;
      }
      case 'connectors-form':
        await setting({section:'connectors',changes:{connectors:connectorFields()}});
        if (runID()) await action('reroute');
        state.checks = null;
        render();
        notice('Connectors saved. Regenerate drafts to use the updated route.');
        break;
    }
  }, $('button[type="submit"]', form));
});
document.addEventListener('toggle', event => {
  const group = event.target;
  const key = group.dataset?.historyCompany;
  if (!key || !group.isConnected) return;
  if (group.open) state.expandedHistoryCompanies.add(key);
  else state.expandedHistoryCompanies.delete(key);
}, true);

document.addEventListener('input', event => {
  if (event.target.id === 'history-query') {
    state.historyQuery = event.target.value;
    $('#history-results').innerHTML = renderHistoryGroups();
  }
  if (event.target.matches('#feedback-form select[name="category"]')) {
    selectFeedbackCategory(event.target.form, event.target.value);
  }
  if (event.target.matches('#notes-form textarea, #mobile-notes-form textarea')) state.notesDraft = event.target.value;
  if (event.target.matches('#notes-form select, #mobile-notes-form select')) state.interestDraft = event.target.value;
  if (event.target.id === 'draft-rich-body') state.draftEdit.formatting = formatRuns(event.target);
  if (event.target.matches('#edit-draft-form [name]')) state.draftEdit[event.target.name] = event.target.value;
  if (event.target.matches('#introduction-form [name="acquaintance"]')) {
    const id = event.target.form.dataset.id;
    state.introductionNames[id] = event.target.value;
    $('#introduction-message').textContent = introductionMessage(person(id), event.target.value);
  }
  if (event.target.id === 'company-search') {
    state.query = event.target.value;
    clearTimeout(searchTimer);
    state.searchVersion += 1;
    state.searchController?.abort();
    state.candidates = [];
    $('#search-results').innerHTML = '';
    if (state.query.trim().length >= 2) searchTimer = setTimeout(searchCompanies, 350);
  }
  if (event.target.id === 'header-company-search') {
    state.headerQuery = event.target.value;
    clearTimeout(headerSearchTimer);
    headerSearchTimer = setTimeout(searchHeaderCompanies, 300);
  }
  if (event.target.dataset.recipient) {
    const id = event.target.dataset.recipient;
    const value = event.target.value.trim();
    if ((state.recipients[id] || '') === value) return;
    if (value) state.recipients[id] = value;
    else delete state.recipients[id];
    if (state.review?.draft.channel === 'email') {
      state.checks = null;
      updateApprovalChecks();
    }
    const version = ++checksVersion;
    clearTimeout(checksTimer);
    checksTimer = setTimeout(() => runChecks(version), 350);
    updateSendGate();
  }
});
document.addEventListener('change', async event => {
  const control = event.target;
  if (control.matches?.('select[data-partner]')) {
    const partner = crmPartner(control.dataset.partner);
    const target = person(control.value);
    if (partner && target) control.form.elements.message.value = introductionMessage(target, partner.given_name || partner.name, 'Cognition Partner');
    return;
  }
  if (control.id === 'view-as') {
    navigate(control.value);
    return;
  }
  if (control.id === 'gtm-account') {
    state.gtmAccount = control.value;
    render();
    $('#gtm-account')?.focus();
    return;
  }
  if (control.dataset?.contactVerification && control.value === 'verified') {
    control.value = 'predicted';
    await work(`verify-contact:${control.dataset.contactVerification}`, async () => {
      await action('verify-contact', {contact_id:control.dataset.contactVerification});
      render();
      notice('Role verified.');
    }, control);
    return;
  }
  if (event.target.id !== 'outreach-history-recipient') return;
  state.outreachHistoryRecipient = event.target.value;
  render();
  $('#outreach-history-recipient')?.focus();
});
// Keep the chosen excerpt when pressing a selection action with a mouse.
$('#selection-tools').addEventListener('mousedown', event => event.preventDefault());
$('#dialog').addEventListener('click', event => {
  const dialog = $('#dialog');
  if (event.target !== dialog || !dialog.classList.contains('selection-dialog')) return;
  const rect = dialog.getBoundingClientRect();
  if (event.clientX < rect.left || event.clientX > rect.right || event.clientY < rect.top || event.clientY > rect.bottom)
    closeDialog();
});
$('#dialog').addEventListener('cancel', event => {
  if (state.review?.result?.compose?.length) {
    event.preventDefault();
    resumeEmailReview();
  }
});
$('#dialog').addEventListener('close', () => {
  if ($('#dialog').open) return;
  const review = state.review;
  if (review) {
    state.review = null;
    state.approval = {};
    state.checks = null;
    state.approved = false;
    state.recipients = {};
    ++checksVersion;
    if (state.screen === 'contacts' && review.result?.compose?.some(row => row.id === review.draft.id && row.url)) {
      navigate('sequence', contactId(review.draft));
    } else {
      render();
    }
  }
  if (!$('#dialog').classList.contains('selection-dialog')) return;
  state.selection = null;
  selectionAnchor = null;
  window.getSelection()?.removeAllRanges();
  $('#selection-tools').hidden = true;
});
window.visualViewport?.addEventListener('resize', positionSelectionDialog);
window.visualViewport?.addEventListener('scroll', positionSelectionDialog);
document.addEventListener('mouseup', captureSelection);
document.addEventListener('touchend', event => setTimeout(() => captureSelection(event), 150), {
  passive: true
});
document.addEventListener('selectionchange', () => {
  // iOS/Android adjust native selection handles without a mouseup.
  if (!$('#dialog').open && !window.getSelection()?.isCollapsed) captureSelection();
});
document.addEventListener('focusin', event => {
  if (event.target.id === 'header-company-search' && (state.headerCandidates.length || state.headerSearchStatus)) {
    state.headerDropdownOpen = true;
    updateHeaderSearchUI();
  }
});
document.addEventListener('mousedown', event => {
  if (state.headerDropdownOpen && !event.target.closest('.header-search')) {
    state.headerDropdownOpen = false;
    updateHeaderSearchUI();
  }
});
document.addEventListener('keydown', event => {
  if (event.key === 'Escape') {
    $('#selection-tools').hidden = true;
    state.commentsOpen = false;
    renderComments();
    if (state.headerDropdownOpen) {
      state.headerDropdownOpen = false;
      updateHeaderSearchUI();
    } else if (state.headerSearchOpen) {
      resetHeaderSearch();
      renderChrome();
    }
  }
});
window.addEventListener('scroll', () => {
  $('#selection-tools').hidden = true;
  $('#header')?.classList.toggle('scrolled', window.scrollY > 4);
}, {
  passive: true
});
window.addEventListener('resize', () => {
  $('#selection-tools').hidden = true;
  positionSelectionDialog();
});
async function readRoute() {
  const params = new URLSearchParams(location.hash.slice(1));
  const id = params.get('run');
  state.screen = params.get('screen') || 'start';
  if (state.screen === 'start' && !id && state.view) {
    resetRunState();
    state.view = null;
  }
  state.feedbackExcerpt = null;
  state.feedbackCategory = 'drafts';
  const contact = params.get('contact');
  if (id && ![...accountScreens, 'gtm-engineer'].includes(state.screen) && id !== runID()) {
    try { if (await loadRun(id) === false) return; } catch (error) {
      state.view = null;
      state.screen = 'start';
      render();
      throw error;
    }
  }
  if (contact && person(contact) && contact !== state.contact) {
    state.contact = contact;
    state.outreachPath = null;
  }
  if (state.screen === 'sequence' && contact && state.view?.stale_openers?.[contact]) {
    try {
      await prepareContactDrafts(person(contact), id);
    } catch (error) {
      notice(error.message, 'error', true);
    }
    if (runID() !== id || state.contact !== contact || state.screen !== 'sequence') return;
  }
  if (!state.view && !standaloneScreens.includes(state.screen)) state.screen = 'start';
  const position = globalThis.history?.state?.position;
  if (position) {
    state.report = position.report;
    state.contactGroup = position.contactGroup;
    state.touch = position.touch;
    state.channel = position.channel;
    state.outreachPath = position.outreachPath;
  }
  if (showsOutreachHistory(state.screen)) {
    const loading = loadOutreachHistory({sync: isRepliesPage(state.screen)});
    render();
    await loading;
    if (position) window.scrollTo(0, position.y);
    return;
  }
  render();
  if (accountScreens.includes(state.screen)) await Promise.all([loadRunHistory(), loadTrackedAccounts()]);
  if (state.screen === 'research') await loadTrackedAccounts();
  if (state.screen === 'gtm-engineer') await loadGtmEngineer();
  if (state.screen === 'approve') await runChecks();
  if (position) window.scrollTo(0, position.y);
  else if (state.screen === 'research' && params.has('fact')) focusResearchFact(params.get('fact'));
}
document.addEventListener('mousedown', event => {
  if (event.target.closest('[data-action="format-draft"]')) event.preventDefault();
});
document.addEventListener('paste', event => {
  if (!event.target.closest('.rich-body')) return;
  event.preventDefault();
  document.execCommand('insertText', false, event.clipboardData.getData('text/plain'));
});
document.addEventListener('drop', event => {
  if (event.target.closest('.rich-body')) event.preventDefault();
});
document.addEventListener('beforeinput', event => {
  if (event.target.classList.contains('rich-body') && ['insertParagraph','insertLineBreak'].includes(event.inputType)) {
    event.preventDefault();
    document.execCommand('insertText', false, '\n');
  }
});

history.scrollRestoration = 'manual';
window.addEventListener('popstate', () => work('navigation', readRoute));
new ResizeObserver(() => {
  document.documentElement.style.setProperty('--header-height', `${$('#header').offsetHeight}px`);
}).observe($('#header'));
await work('open', async () => {
  state.settings = await api('/api/settings');
  await readRoute();
});
