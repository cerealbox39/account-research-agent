const questions = [
  ["research-fields", "report_format", "How much detail do you want?", {tldr:"TL;DR", full:"Full account report"}],
  ["research-fields", "research", "Which research should come first?", ["Engineering", "AI adoption", "Recent news", "Buying centre"]],
  ["research-fields", "angle", "Which angle should lead when the evidence supports it?", ["Strongest evidence", "Engineering capacity", "Modernisation", "Reliability"]],
  ["outbound-fields", "channel", "Where do you reach out?", {both:"Email and LinkedIn", email:"Email", linkedin:"LinkedIn"}],
  ["outbound-fields", "length", "How long should the opening email be?", {short:"Short", standard:"Standard"}],
  ["outbound-fields", "include_case_studies", "Include a relevant customer case study?", {true:"Include when sourced", false:"Leave it out"}],
  ["outbound-fields", "language", "Which language do you write in?", {en:"English", id:"Indonesian", vi:"Vietnamese"}],
  ["feedback-fields", "reply_alerts", "Which replies should trigger a notification?", {actionable:"Replies needing action", all:"Every reply"}],
];
const form = document.getElementById("preferences");
const statusLine = document.getElementById("status");
let revision;

async function load() {
  const response = await fetch("/api/grok/profile");
  if (!response.ok) throw new Error("Could not load preferences. Reload to retry.");
  const saved = await response.json();
  revision = saved.revision;
  for (const [section, name, title, options] of questions) {
    const field = document.createElement("fieldset");
    const legend = document.createElement("legend");
    legend.textContent = title;
    const group = document.createElement("div");
    group.className = "choices";
    const pairs = Array.isArray(options) ? options.map(x => [x,x]) : Object.entries(options);
    for (const [value, description] of pairs) {
      const label = document.createElement("label");
      const input = document.createElement("input");
      input.name = name;
      input.type = name === "research" ? "checkbox" : "radio";
      input.value = value;
      input.checked = name === "research" ? saved.profile[name].includes(value) : String(saved.profile[name]) === value;
      label.append(input, description);
      group.append(label);
    }
    field.append(legend, group);
    document.getElementById(section).append(field);
  }
  form.criteria.value = saved.profile.criteria.join("\n");
  form.hidden = false;
  statusLine.textContent = revision ? "Your saved preferences are loaded." : "";
}
form.addEventListener("submit", async event => {
  event.preventDefault();
  const fields = new FormData(form);
  const profile = Object.fromEntries(fields);
  profile.research = fields.getAll("research");
  profile.include_case_studies = fields.get("include_case_studies") === "true";
  profile.criteria = form.criteria.value.split("\n").map(s => s.trim()).filter(Boolean);
  const button = form.querySelector("button");
  button.disabled = true;
  try {
    if (!profile.research.length) throw new Error("Choose at least one research focus.");
    const response = await fetch("/api/grok/profile", {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({revision, profile})});
    const result = await response.json();
    if (!response.ok) throw new Error(typeof result.detail === "string" ? result.detail : "Check your selections and use up to 20 distinct criteria of 300 characters each.");
    revision = result.revision;
    statusLine.textContent = "Preferences saved. Return to your bot to finish checking your connections.";
  } catch (error) { statusLine.textContent = error.message; }
  finally { button.disabled = false; }
});
load().catch(error => { statusLine.textContent = error.message; });
