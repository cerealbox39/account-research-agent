# Account Cracker agent instructions

## Local startup

- Read [STARTUP.md](STARTUP.md) before giving build, launch, or restart commands. Verify the entry point and flags against the CLI parser and `agent serve --help`, or `python -m agent.cli serve --help` when the entry point is unavailable.
- The local web subcommand is `serve`. Match the browser URL to the port in the command, and update the startup guide and README if the entry point or defaults change.
- After completing each run, include copy-and-paste commands in the final reply so the user can test the result locally. Verify the commands against the current checkout. Include the pull command for published changes, dependency setup when needed, the launch or test command, and the URL or in-app steps needed to check the result.
- When the user confirms they're satisfied with the build and finished with the current revisions, check the [sign-off follow-ups](TODO.md#after-build-sign-off) and remind them about the Quick Tour page.

## Git updates and merge conflicts

- Before editing, check the working tree and fetch the tracked branch. Work from the latest shared commit when possible, and preserve any local edits and commits.
- Own conflict resolution when you have access to the affected checkout. Inspect the merge base and both sides, combine compatible changes, and resolve equivalent edits once. Reuse a previously reviewed Git resolution when available and inspect the result.
- Check for remaining unmerged files and conflict markers, review the staged diff, and finish the merge when the update is authorized. Resolve any divergence you can access before asking the user to pull or restart.
- Avoid force pushes, hard resets, or accepting an entire side by default. Ask the user only if the conflicting changes require a product decision or if the conflict exists in a checkout you cannot access. In that case, request the smallest relevant diff and provide a resolution they can run directly.

## Frontend design

Apply the global UI design requirements to this project. Follow [DESIGN.md](DESIGN.md) for Account Cracker’s palette, wallpaper, typography, component dimensions and review criteria. Shared values live in `agent/static/tokens.css`.
