# Start Account Cracker locally

Run these commands from the `account-research-agent` repository root. Use Python 3.10 or newer. Account Cracker serves its frontend through the Python CLI.

## First launch on this computer

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[serve]'
agent serve --help
agent serve --port 8173
```

Keep that terminal running. Open [Account Cracker on port 8173](http://127.0.0.1:8173).

- **Live research** uses provider keys saved under **Connections**. Use the [Tavily report setup](README.md#tavily-report-and-ai-overview) when setting up the Detailed Report backend on a new machine.
- **Offline demos** start with `agent serve --offline --port 8173`. Choose **Open DBS demo** or **Open UOB demo**. Each DBS launch starts a fresh editable copy of the bundled example. To walk through it, open Research → Internal Data, Draft outreach → Jamie Lin (demo), then Outreach results for Morgan’s simulated reply. Search history and tracked accounts reflect activity on this computer.
- **Gmail reply sync** requires `python -m pip install -e '.[serve,gmail]'` and a Google Desktop OAuth client. Then open **Connections → Connect Gmail**. [Gmail setup guide](docs/gmail-setup.md)

## Pull an update and restart

Stop the running app with **Ctrl+C** in its server terminal. Then run:

```bash
git switch account-cracker-source-preferences && git pull --ff-only origin account-cracker-source-preferences
```

After the pull succeeds, activate the environment and start the server:

```bash
source .venv/bin/activate
agent serve --port 8173
```

If Git reports local changes or a diverged branch, run `git status -sb` before proceeding. Preserve local edits and commits while resolving the update.

## Startup state chart

```mermaid
stateDiagram-v2
    [*] --> Checkout
    Checkout --> PythonEnvironment: Open the Account Cracker repo
    PythonEnvironment --> VerifyCLI: Activate venv and install serve extra
    VerifyCLI --> PythonEnvironment: Agent missing or CLI points to another checkout
    VerifyCLI --> Starting: agent serve --port 8173
    Starting --> PortInUse: Address already in use
    PortInUse --> Starting: Stop own server or choose a free port
    Starting --> Ready: Server listening on loopback
    Ready --> Demo: Open UOB or DBS demo
    Ready --> Live: Select Live and choose a company
    Ready --> Stopped: Ctrl+C in server terminal
    Demo --> Stopped: Ctrl+C in server terminal
    Live --> Stopped: Ctrl+C in server terminal
    Stopped --> Checkout: Pull update if needed
```

## From research to replies

```mermaid
stateDiagram-v2
    [*] --> Landing
    Landing --> Researching: Run Live research or replay UOB
    Landing --> SavedReport: Open a run from History
    Researching --> SavedReport: Open the completed report
    SavedReport --> Draft: Send outreach from a contact
    Draft --> Review: Review and approve a draft
    Review --> GmailCompose: Open in Gmail
    GmailCompose --> Sent: Rep sends from Gmail
    Sent --> Replies: Open Sent and replies
    Replies --> GmailSync: Open page or click Refresh with Gmail connected
    GmailSync --> Replies: Save matched sends and replies
```

## Diagnose startup issues

| Symptom | Check |
| --- | --- |
| `agent: command not found` | Activate `.venv`, then install `.[serve]` with `python -m pip`. |
| `invalid choice: 'web'` | The CLI subcommand is `serve`. Run `agent serve --help` to check the installed command. |
| Web dependencies are missing | Run `python -m pip install -e '.[serve]'` in the active environment. |
| `Address already in use` | Run `lsof -nP -iTCP:8173 -sTCP:LISTEN` on macOS to identify the listener. Stop your old app from its terminal, or start with a different port and use that port in the browser. |
| The browser shows an older build or another app | Check `git status -sb`, then run `python -c 'import agent.cli; print(agent.cli.__file__)'`. Restart from the intended checkout and open the address printed by the server. |
| Offline demo or configuration issues | Run `agent doctor` and check its fixture, configuration, and web dependency results. |

## Rules for startup instructions

- Verify the subcommand, flags, and defaults against [the CLI parser](agent/cli.py) and `agent serve --help` in the checkout. If the installed `agent` command is unavailable, use `python -m agent.cli serve --help` from the repository root to check the source CLI.
- Use `agent serve` for Account Cracker. The default port is 8000. Pass `--port 8173` when giving the 8173 browser address.
- Distinguish first-time installation, restart, and optional backend or Gmail setup. For a restart, stop the existing app before reusing its port.
- Keep this guide and the README aligned with CLI changes.
