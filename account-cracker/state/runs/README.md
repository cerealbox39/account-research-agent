# Run logs

One file per run: `<date>-<account>.md`, written by `python -m lint.runlog state/<account>.yml`.
Each holds the inputs, sources and labels, signals, the contact list, drafts, lint results, what was sent
(with Gmail message and thread ids), and a full record snapshot for replay.
Private bot state. Export only when Brie asks.
