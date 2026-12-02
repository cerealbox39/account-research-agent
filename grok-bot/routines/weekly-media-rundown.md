# Weekly media rundown

This is a Grok Bot routine, not a skill. Skills and routines are stored separately.
https://docs.grok.com/grok-bot/skills-routines-and-automations

enabled: false

name: Weekly media rundown

schedule: not set

timezone: not set

destination: not set

list_source: not confirmed

## Do not enable yet

Leave this paused until the owner has done all of the following:

1. Run the Track Accounts skill manually on DBS and read the roundup.
2. Confirm the tracked-list source. The sample file is not a live list.
3. Choose the day and the time zone (Grok Bot uses Settings → Bot → Timezone).
4. Choose the private destination. It is a private chat or a private note, not a customer, not a prospect, and not a public channel.

A test run performs real work. Keep it on the sample or on DBS, and do not send outreach.

## Prompt to give the owning bot, after those confirmations

Run the Track Accounts skill for the confirmed tracked list. Use the saved industry, product category, signal definition, roles, and competitors. Route every new item through the same evidence, relevance, and expiry checks. Send one private roundup to the confirmed destination, with a section per account. If the scan was complete and nothing new was delivered, say so in one line. If a source was not checked, name the gap. Do not contact anyone. Do not enable sending.

When to run: the day and time zone the owner confirmed. A new routine waits for its next time. It does not run just because this file exists.
