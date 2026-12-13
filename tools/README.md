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

## Permission bundle

Login requests and verifies this bundle for development, automation and releases:

| Scope | Purpose |
| --- | --- |
| `repo` | Code, PRs, issues, releases, commit statuses, deployment status and repository administration/hooks |
| `read:org` | Organization and team membership lookup; retained from native gh defaults |
| `gist` | Retained from native gh defaults |
| `workflow` | Add or update versioned GitHub Actions workflows |
| `project` | Read and update user/organization Projects v2 boards |
| `read:packages`, `write:packages` | Package metadata, download and publishing capabilities |
| `notifications` | Read/manage notifications and repository subscriptions |

The wrapper checks the actual granted scope header before replacing the encrypted
credential; an incomplete grant leaves the previous credential in place.
An older login missing this bundle must be renewed through the project entry point.
Scope possession does not bypass service-specific token requirements or resource
roles. These are account-level OAuth scopes: project-local routing does not restrict
the credential's server-side access to this one repository.

Organization administration, account SSH/GPG key administration, repository/package
deletion, Codespaces and enterprise/billing administration are not requested.
`repo` already covers repository hooks and security-event access; redundant narrower
scopes are unnecessary. CI uses its separate repository job token; its workflow
permissions must be specified when adding a publishing or write operation.

## Credential isolation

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
