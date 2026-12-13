# Local GitHub access

This checkout uses **VictorZhouSunset**. GitHub connectors and browser-based
GitHub operations are prohibited unless the user explicitly authorizes the
specific browser operation. The wrapper never launches a browser.

Use PowerShell 7 (`pwsh`), without changing Windows execution-policy settings.
Run Git normally from the checkout. Its local HTTPS credential helper uses the
same isolated login as the CLI. Use the project entry point for GitHub CLI work:

```powershell
./tools/github.ps1 api user --jq .login
./tools/github.ps1 auth status
```

Before the first authenticated operation, the account owner must complete login:

```powershell
./tools/github.ps1 login
```

The CLI prints a one-time device code and the official device-login URL.
Manual use of that page requires explicit user authorization under this
project's policy; the wrapper does not open it. Confirm the account is
VictorZhouSunset before granting access. The wrapper verifies the resulting
account and refuses all normal operations if it differs.
Login also requests the `workflow` scope so the project can push its versioned
GitHub Actions configuration. An older login without that scope must be renewed
through this same entry point before pushing workflow files.

Authentication lives under the repository's Git common directory in
`twtuner-github`. The token is protected with Windows DPAPI for this Windows
user and machine in `token.dpapi`. The wrapper supplies it only to its child CLI
processes and never falls back to gh's shared system credential-store entries.
Login temporarily uses the project-local `gh/hosts.yml` to avoid changing those
shared entries; its plaintext credential is removed immediately in a finally
block after login. Never print tokens or commit credentials. If login is forcibly
terminated before cleanup, rerun login to complete cleanup before continuing.
Inherited GitHub tokens and repository/host selection are cleared only for the
wrapper invocation; the caller's environment is restored afterwards.

Git configuration is local to this repository, including its linked worktrees.
New clones and cloud environments require their own authenticated setup.
No remote repository, initial commit or push is created by this configuration.
