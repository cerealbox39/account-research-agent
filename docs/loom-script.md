# Loom narration — draft

**Voiceover runtime: 7:52.** Headings use cumulative clip times rounded to the nearest second. Approach → agent in action → build walkthrough. Read only the prose under the timed headings; use the [shot list](loom-shotlist.md) for screen direction and reproducible setup. Meridian Bank and Ternwheel Logistics are fictional fixtures. Brie records the Loom herself.

## 01 · Approach — 0:00–1:42

I started with the decision a rep needs to make, not with the report an agent could generate. If I’m looking at one account, I want to know who owns a problem Devin can help with, what changed that makes it worth reaching out now, and what I could offer that would be credible to that person. A long list of signals doesn’t answer any of those questions on its own.

So the unit of work here is one account and one defensible point of view. For each useful signal, I want to see where it came from, when it happened, who it matters to, and what it suggests we could actually try. A weak signal can stay out of the pitch. A predicted contact should still look predicted.

That’s what I built into Account Cracker. The account details row links back to sources and leaves missing fields as unknown. If I highlight a line in Research, I can add a note or send it to the local feedback queue. On a phone, the floating notebook button opens My notes in a bottom sheet.

I also separated the reason to reach out from the route we take. On a larger opportunity, it’s worth checking for a credible introduction before going direct. If we don’t find one, that’s not a reason to invent a relationship or abandon a good account. I’ll show both outcomes, then show how the route changes for the small band.

## 02 · Large account, warm path — 1:42–3:10

This is Meridian Bank, a fictional account. The names, connection, and account sources on screen are demo data. I’ll start on the evidence rather than the draft. The sample annual report names a core ledger migration, and the hiring and engineering material makes that programme concrete. The interest-posting batch service is one slice a rep could ask about. I wouldn’t pitch a replacement for the whole core. I’d ask whether that one service and its tests would make a useful pilot.

The buying centre helps me distinguish the person who might own that work from someone who might control the budget. Linh is the modernisation lead in this fixture. The deal band is large, using placeholder thresholds, and there’s a warm path to Linh through Maya. It’s backed by a rep-confirmed former-teammate relationship, not just a name in the local connections export.

In Linh’s sequence there are two separate drafts: a note asking Maya for the introduction and a blurb she can forward. I’ll return to step one, review the pre-send checks, acknowledge the warning, and confirm that I reviewed the draft. Send, dry run, writes Markdown and CSV and updates the after-send log. The log is local. Nobody receives a message.

## 03 · Large account, no path — 3:10–4:28

Now I’ll show the same fictional account in a no-path variation. I’m keeping the research and the deal-size band fixed so you can see what changes when the route loses a credible connector and there’s no confirmed Cognition partner on the account.

Outreach now says Find a path. In the terminal, the route output shows what was checked and what to do next: add a connector if the rep can verify one, then reuse the research to rerun routing. Northstar Digital is the fictional delivery partner named on the programme. It’s flagged as partner to recruit, not as a confirmed Cognition partner or a recipient.

The route labels cold outreach as a fallback. The shipped cache can regenerate James’s direct fallback, which leads with the core-systems hiring signal and doesn’t imply an introduction. The no-path run is missing Linh’s draft snapshot, so offline stops rather than calling a service. I wouldn’t present that as a completed run. The route and the separate fallback to James still show the decision.

## 04 · Small account, feedback, and offline replay — 4:28–6:08

Now I’ll run Ternwheel Logistics offline. It’s a separate fictional account. The fixture gives the router eighty-six employees and an engineering estimate of eighteen. Under the demo thresholds, that lands in Small without any override, so the agent routes direct to Mara Ellis, the Head of Platform. Her first email leads with the billing migration and how Ternwheel will compare invoices from both versions. The separate LinkedIn touch mentions test invoices for return shipments. LinkedIn is copy-only here.

I’ll move “Could we scope a pilot?” right after the greeting and save the draft. Under Feedback and rules, I’ll write: “Put the pilot question before the supporting detail in direct first emails.” The saved edit is separate from the proposed rule, which is still pending. I’ll approve the rule, then return to Mara and regenerate. With rule version two active, the generated email keeps the sourced billing hook but moves the pilot question above it. The LinkedIn draft stays the same.

For the replay, I’ll run Ternwheel Logistics twice with dash dash offline and the same approved rulebook. The run IDs differ. Diff runs shows that the route, drafts, and rules hashes match. Mara’s email still puts the pilot question first, without another edit. Offline controls where the research and model results come from. Dry run controls whether email gets delivered. Those are separate decisions.

## 05 · Build walkthrough — 6:08–7:52

Underneath this is a local Python agent. The command line and the web UI are two ways into the same pipeline. I’ll start with the run trace because that’s where I’d go first if a rep asked why a draft was written, or why the agent recommended one path over another.

The code and config own evidence scoring and ranking, deal-size routing, and the pre-send checks. The weights are set by hand; feedback doesn’t retune them. The model extracts structured facts, drafts copy, and proposes rules for review. It doesn’t choose whether to send or approve a rule. The saved trace shows the sources, what got dropped, the route and its reason, and the rules and positioning versions. Review and approve shows the checks. The product positioning is a versioned file that a human can review before applying an update.

I deliberately left enrichment, LinkedIn scraping, CRM sync, and pushing to a sequencing tool out of the core workflow. I didn’t integrate BuiltWith; there’s only an unused setting for it. I’d start with reps reviewing dry-run results, check which sources and drafts they trust enough to use, and learn from the edits they actually approve. Later, Slack could be where reps ask for research and review it, and Salesforce could be where approved activity and outcomes live. The goal is a rep who can explain why we chose this person, this evidence, and this ask before any message goes out.
