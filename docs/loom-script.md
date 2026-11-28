# Loom narration — draft

**Voiceover runtime: 7:35.** Headings use cumulative clip times rounded to the nearest second. Approach → agent in action → build walkthrough. Read only the prose under the timed headings; use the [shot list](loom-shotlist.md) for screen direction. This is narration for the intended demo, not evidence that it already runs. Rehearse against the final build before recording; use the shot list’s readiness gates. Brie records the Loom herself.

## 01 · Approach — 0:00–1:14

I started with the decision a rep needs to make, not with the report an agent could generate. If I’m looking at one account, I want to know who owns a problem Devin can help with, what changed that makes it worth reaching out now, and what I could offer that would be credible to that person. A long list of signals doesn’t answer any of those questions on its own.

So the unit of work here is one account and one defensible point of view. For each useful signal, I want to see where it came from, when it happened, who it matters to, and what it suggests we could actually try. A weak signal can stay out of the pitch. A predicted contact should still look predicted.

I also separated the reason to reach out from the route we take. On a larger opportunity, it’s worth checking for a credible introduction before going direct. If we don’t find one, that’s not a reason to invent a relationship or abandon a good account. Let me show you both outcomes, then a smaller account where I’d go direct from the start.

## 02 · Large account, warm path — 1:14–2:37

This is Meridian Bank, a fictional account. The names, connection, and account sources on screen are demo data. I’ll start on the evidence rather than the draft. The sample annual report names a core ledger migration, and the hiring and engineering material makes that programme concrete. The interest-posting batch service is one slice a rep could ask about. I wouldn’t pitch a replacement for the whole core. I’d ask whether that one service and its tests would make a useful pilot.

The buying centre helps me distinguish the person who might own that work from someone who might control the budget. Linh is the modernisation lead in this fixture. The route says large, using the demo thresholds, and there’s a warm path to Linh through Maya, a fictional connection in the local CSV. I’m showing why the path qualified, not treating the fact that someone appears in a CSV as permission to ask.

The draft has two pieces: a short note to Maya asking for the introduction, and a separate blurb she can forward without rewriting it. I’ll read the evidence, review the recipient and send checks, and choose dry-run send. Here’s the local outbox and the send log. The loop has reached the send step, but nobody has received a message.

## 03 · Large account, no path — 2:37–3:51

Now I’ll show the same fictional account in a no-path variation. I’m keeping the research and the deal-size band fixed so you can see what changes when the route loses a credible connector and there’s no confirmed Cognition partner on the account.

Instead of pretending we know someone, I get a short find-a-path list. I can review what the agent checked, ask the account team about an overlap, then add a connector and rerun the route if we find one. Northstar Digital is the fictional delivery partner named on the programme. It’s marked partner to recruit. That means there’s something to investigate, not that Northstar is already a Cognition partner or has agreed to introduce us. There’s no draft addressed to Northstar.

The clearly labelled cold fallback is still there for Linh. It keeps the interest-posting service as the reason to write, and drops any suggestion of an introduction. I can keep looking for a path or review that direct draft now. The fact that it’s a large account doesn’t make cold outreach forbidden.

## 04 · Smaller account, feedback, and offline replay — 3:51–6:00

For the smaller fictional account, I’ll go straight to the direct route. Here are the email and LinkedIn versions. They use the same focus signal and bounded offer, but the LinkedIn draft reads like a short note, not an email pasted into another box. I’ll edit the email so the ask comes earlier. That edit makes this draft better, but it doesn’t mean every future draft should change.

I’ll add feedback that the email buried the ask, and request that direct emails put the pilot question before optional proof. The proposed rule is visible before it has any effect. I can check that it applies to direct email, rather than to every channel or every note. I’ll approve that as a drafting preference, then regenerate the direct email. Compare the new draft with the original: the pilot question moves up, but the source and the account-specific reason to reach out stay the same. I’ll check the rule version so I can tell what changed and what governed the new draft.

Finally, I’ll switch to the terminal and run the smaller account with dash dash offline. For this comparison I’m using the same starting snapshot and the same approved rule version, with the cached responses for that state. I’m not comparing a before-approval run with an after-approval run and calling those the same. With the inputs pinned, I can compare the route and the final draft with the matching saved result. The rules hash should agree even though the run IDs differ. If a required snapshot or cached response is missing, the replay should stop instead of quietly calling a live service. Offline is about where the research and model results come from; dry run is about whether email gets delivered. Those are separate decisions.

## 05 · Build walkthrough — 6:00–7:35

Underneath this is a local Python agent. The command line and the web UI are two ways into the same pipeline. I’ll start with the run trace because that’s where I’d go first if a rep asked why a draft was written, or why the agent recommended one path over another.

The code and config own the decisions we need to be able to explain and repeat: evidence scoring and ranking, deal-size routing, and the pre-send checks. The model extracts structured facts and drafts copy; it doesn’t choose whether to send. The trace shows the sources, what got dropped, the route and its reason, the draft checks, and the versions of the rules and positioning in effect. The product positioning is a versioned file that a human can review. A draft generator shouldn’t silently rewrite that guidance.

I deliberately left enrichment, LinkedIn scraping, CRM sync, and pushing to a sequencing tool out of the core workflow. BuiltWith is optional and stays off by default. I’d start with reps reviewing dry-run results, check which sources and drafts they trust enough to use, and learn from the edits they actually approve. Later, Slack could be where reps ask for research and review it, and Salesforce could be where approved activity and outcomes live. The goal is a rep who can explain why we chose this person, this evidence, and this ask before any message goes out.
