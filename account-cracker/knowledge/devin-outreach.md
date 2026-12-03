# Devin outreach guide

Source of truth, copied from `config/devin-outreach.md` on `landing-design-pilot`.
Draft Outreach and Crack an Account follow this file. The lint script checks the executable parts (sourced claims and their source labels, dates kept out of openers, personal-observation openers, sponsor outcome questions, length caps from preferences, banned words, no exclamation marks, the fit branch, live customer proof, case-study scope). Cadence and tone are instructions the bot follows.

## Brie's decisions, 3 Dec 2026 (these win over anything below)

- Exclamation marks were removed from every template. "Congrats on the new role." keeps the congratulation without one.
- Lengths come from `state/preferences.yml` `lengths`: first email 60 to 90 words, Day 3 at most 70, Day 7 at most 60, LinkedIn message at most 70 words, connection note at most 300 characters. Brie can change them.
- Keep the "15 minutes this week" ask, including the Day 3 close.
- Line 2 names one recurring piece of work the person likely owns. It does not have to be framed as a guess, but it must be supported or asked as a question.
- Customer proof is fetched live every run (devin.ai/customers, the case-study pages, and a web search for "Devin <prospect company>"). Pick the figure that matches the contact's work and quote it exactly with the URL and the page's scope. For EBANX that is either "92% of merged PRs in its core payments platform" or "a payment provider integration scoped at six weeks, delivered in about 12 hours".
- Strong-fit accounts (regulated legacy, a named migration, or close to a current public customer) may lead with the matched proof. Mid- or weak-fit accounts lead with the focus signal and a pilot task, and carry no case-study figure.
- Banned words: `knowledge/banned-words.yml`.
- The sequence (how many emails and LinkedIn messages, the gaps, what each covers) comes from `state/preferences.yml` `sequence`. The steps below are the suggested default.

# Devin cold email sequences

Prefer the newest eligible event tied to the recipient’s sourced work. When there is no personal match, lead with the newest eligible, sourced account event by event date. A recent Why Now finding can outrank an older role change, funding round, launch or expansion. Use the template that fits the selected event. For events on the same day, prefer a specific event template. Try to match client example by similar industry and use case first. If not, similar use case comes first, then industry.

The selected event owns the first sentence of the opening email and LinkedIn note. Keep its specific congratulations after the greeting. For general news, introduce the event as a personal observation. Keep the exact event date in the source record for ranking and omit it from the opening email and LinkedIn note. Role and ICP guidance shape the consequence and question that follow. Use only details the source supports.

For every recipient, connect the signal to their documented remit or product. Ask about a plausible priority when ownership is unclear. Two executives can share the same news, but swapping their names must never produce identical messages.

## 1. New role

### Day 0 · LinkedIn connection note

Hi [Name], congrats on your new role as [Role] at [Company]. Saw you’re focused on [priority]. [Client] used Devin to [verified result] on a similar initiative. [role-specific question]

### Day 0 · Email 1

**Subject — Congrats on the new role**

Hi [Name],

Congrats on your new role as [Role] at [Company].

I saw [publicly stated priority]. If [specific engineering task] is part of that work, [Customer] used Devin to [similar task] and [verified result].

Open to 15 minutes this week to see if it fits your plans?

Best,


## 2. Funding round

### Day 0 · LinkedIn connection note

Hi [Name], congrats on [round]. Saw you’re investing in [growth priority]. Devin helped [Client] [verified result] as they scaled. [role-specific question]

### Day 0 · Email 1

**Subject — Congrats on the [Series B]**

Hi [Name],

Congrats on [round]. I saw you’re using it to [stated plan].

If that means shipping [new capability] while keeping up with [existing engineering work], [Customer] used Devin to handle [similar task] and [verified result].

Open to 15 minutes to see where Devin could help?

Best,


## 3. New product launch

### Day 0 · LinkedIn connection note

Hi [Name], congrats on launching [Product]. [Feature] caught my eye. After a similar launch, [Client] used Devin to [verified result]. [role-specific question]

### Day 0 · Email 1

**Subject — Congrats on launching [Product]**

Hi [Name],

Congrats on launching [Product]. I noticed [specific feature or detail from the launch].

If the team is now working through [related post-launch work], [Customer] used Devin to [similar task] and [verified result].

Open to 15 minutes to see if Devin could take some of that work off the team’s plate?

Best,


## 4. New market expansion

### Day 0 · LinkedIn connection note

Hi [Name], congrats on expanding into [Market]. Saw you’re starting with [rollout detail]. Devin helped [Client] [verified result] during a similar rollout. [role-specific question]

### Day 0 · Email 1

**Subject — Congrats on the [Market] expansion**

Hi [Name],

Congrats on expanding into [Market]. I saw you’re [specific detail from the announcement].

If [local integration or rollout task] is on the critical path, [Customer] used Devin to [similar task] and [verified result].

Open to 15 minutes to see if Devin could help with the rollout?

Best,


## 5. Recent Why Now news

In the opening email and LinkedIn connection note, follow the greeting with a personal observation about the sourced news (“I see that …”, “I noticed …”, or “[specific development] caught my eye”). Attribute company activity to the company unless the source identifies the recipient’s own role. Keep the congratulations starter for matching milestones.

### Day 0 · LinkedIn connection note

Hi [Name], [news] [proof] [role-specific question]

### Day 0 · Email 1

**Subject — Engineering priorities at [Company]**

Hi [Name],

[news]

If [specific engineering task] is on your backlog, Devin could take on a scoped ticket for review.

[proof]

Would a small test be useful?

Best,


## Warm introductions

### Cognition Partner

Hi [Connector],

Would you be comfortable introducing me to [Contact] at [Company] through our Cognition partnership? I'd like to ask whether Devin could help their team with [specific engineering task]. Happy to send a short note you can forward.

Thanks,

### Personal Connection

Hi [Connector],

Would you be comfortable introducing me to [Contact] at [Company]? I'd like to ask about [specific engineering task] and whether a small test with Devin would be useful. No worries if the timing isn't right.

Thanks,

## Additional emails

### Follow-up

Hi [Name],

Would a worked example of [specific engineering task] help your team decide whether to try Devin?

Best,

## Personalisation rules

Use the recipient’s current role to choose the scope of the proposed work and closing question in emails, LinkedIn notes and warm introductions. Ask executives about priorities or capacity, engineering leads about a specific workflow, transformation leads about pilot outcomes, and risk leads about review and controls. Phrase ownership and priorities as questions unless sourced.

For executive sponsors, follow the event starter with the broader outcome and ask about their priority. A customer pilot can support the claim. Reject a scoped pilot or single ticket as the proposed next step. Distinguish measured results from projections.

Use a dated source for the event. Use a recipient's own appointment for new-role outreach.
If no event matches, use the latest sourced Why Now news. Omit unsupported specifics.
If no usable news is available, open with the work question alone.
Preserve the published figure, scope and attribution when expressing a customer result in prose. Choose a new problem or a different relevant customer result for the second email.
Additional emails are optional and editable. A reply pauses later steps.

### Grounded substitutions

When the source does not establish the exact priority, plan or feature, use the sourced news sentence.
For example, write “EBANX had Devin deliver a payment provider integration scoped at six weeks in about 12 hours.” for integration work, or “EBANX reports that 92% of merged PRs in its core payments platform are created with Devin.” for delivery capacity. Use these only when EBANX is the selected case study and the live page still says so. Do not write “92% of its merged PRs” without the core-payments scope.

### Sponsor first email

Hi [Name],

[news]

If [specific engineering task] is taking time from roadmap work, Devin could help free up engineering capacity.

[proof]

[role-specific question]

Best,

### Sponsor follow-up

Hi [Name],

If [specific engineering task] is competing with planned releases, would freeing up engineering time there help your teams deliver the roadmap?

Best,

### Sponsor work hypothesis

If [specific engineering task] is taking time from roadmap work, Devin could help free up engineering capacity.

### Work hypothesis

If [specific engineering task] is on your backlog, Devin could take one ticket for review.

### Client-ready copy

Review a Day 0 LinkedIn invitation independently of email. The recipient may see it first.

Use a known given name in full, including both syllables of Kian Tiong in Soh Kian Tiong. If name order is uncertain, address the person by their full name.

For a LinkedIn connection note, fit one specific account fact and one verified customer result into 300 characters when both are available. Trim greetings and filler first.

Read each email aloud. The opener, proposed work and peer example should lead naturally to one question the recipient can answer. Identify what the customer actually did, especially when their work differs from the proposed task. Revise copy that reads like a list of facts or a generic pilot pitch.

## Cold email cadence

The first email is sent on Day 0. For a sponsor, link the account trigger to a business or engineering outcome across teams and ask about priorities. Keep projections distinct from measured customer results.
Reply with the same subject. Include the greeting and sign-off on both follow-ups, outside the body length.
On Day 3 write two or three short body lines. Introduce a different problem or case from the opener. When available, link the verified case inside the result sentence. Always close by asking for 15 minutes this week.
On Day 7 ask one short priority or referral question the reader can answer in a word. Leave out proof, meeting requests and additional pitches.

### Day 3 · Email 2

Hi [Name],

[customer result and case study]

If [specific engineering task] is competing with roadmap work, Devin could help free up engineering time.

Would you be free for 15 minutes this week to compare approaches?

Best,

### Day 7 · Email 3

Hi [Name],

Is [specific engineering task] a priority this year, or should I leave it here?

Best,

## Saved rep preferences

Use the signal count selected in Feedback for the opening email. When two are requested, include two distinct, current, sourced account developments if available. Keep the follow-up cadence. When the rep omits case studies, leave customer proof and case links out of email and LinkedIn. Exclude evidence flagged as wrong or outdated from draft facts and review.
