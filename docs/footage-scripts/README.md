# Record a single demo shot

These scripts document the original Loom takes, not the current UOB-only replay. They require a historical checkout with the original fixtures.

From the repository root, use a virtual environment and install the app and the capture-only dependencies. FFmpeg must be on PATH.

```sh
python -m pip install -e '.[serve]' playwright
python -m playwright install chromium --only-shell
python docs/footage-scripts/02-02-warm-send.py
```

Pick a filename from the [shot list](../loom-shotlist.md) to repeat just that shot. Each script starts a loopback-only server against its own disposable data, so edits, notes, approvals, and sends cannot change the checkout. The source/model snapshots are shared for read-only offline access. The browser blocks non-local HTTP requests, and no live send is used.

By default the 1920×1080 MP4 and its representative frame are written to `~/work/footage/` and `~/work/footage/frames/`. Override with `FOOTAGE_DIR`; if running a copy of the scripts outside the checkout, set `ACCOUNT_CRACKER_ROOT` to the repository root.
