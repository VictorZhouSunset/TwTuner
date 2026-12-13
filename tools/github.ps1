#requires -Version 7.0
# Project-local GitHub CLI and Git credential helper. See README.md.
$ErrorActionPreference = 'Stop'
$requestedArguments = @($args)
$credentialMode = $requestedArguments.Count -gt 0 -and $requestedArguments[0] -eq '__git-credential'
$credentialOperation = if ($requestedArguments.Count -gt 1) { $requestedArguments[1] } else { '' }
$savedEnvironment = @{}
$resultCode = 1

try {
    $projectRoot = Split-Path -Parent $PSScriptRoot
    $workingRoot = & git rev-parse --show-toplevel 2>$null
    if ($LASTEXITCODE -ne 0 -or
        -not [string]::Equals([IO.Path]::GetFullPath($workingRoot),
            [IO.Path]::GetFullPath($projectRoot), [StringComparison]::OrdinalIgnoreCase)) {
        throw 'Run this entry point from the TwTuner checkout containing this script.'
    }
    $commonDirectory = & git rev-parse --path-format=absolute --git-common-dir
    if ($LASTEXITCODE -ne 0) { throw 'Cannot locate the repository Git directory.' }
    $expectedLogin = 'VictorZhouSunset'
    $requiredScopes = @('repo', 'read:org', 'gist', 'workflow', 'project',
        'read:packages', 'write:packages', 'notifications')
    $configuredLogin = & git config --local --get twtuner.githubLogin
    if ($LASTEXITCODE -ne 0 -or $configuredLogin -cne $expectedLogin) {
        throw 'Project GitHub identity is missing or differs from VictorZhouSunset.'
    }
    $ghExecutable = @(Get-Command gh.exe -CommandType Application -ErrorAction Stop)[0].Source

    # Override only this process; restore the caller environment even on failure.
    $authenticationDirectory = Join-Path $commonDirectory 'twtuner-github'
    $tokenFile = Join-Path $authenticationDirectory 'token.dpapi'
    $ghConfigDirectory = Join-Path $authenticationDirectory 'gh'
    $environmentOverrides = @{
        GH_CONFIG_DIR = $ghConfigDirectory
        GH_HOST = 'github.com'
        GH_TOKEN = $null
        GITHUB_TOKEN = $null
        GH_ENTERPRISE_TOKEN = $null
        GITHUB_ENTERPRISE_TOKEN = $null
        GH_REPO = $null
        GH_DEBUG = $null
        DEBUG = $null
        GH_PROMPT_DISABLED = '1'
        GH_NO_UPDATE_NOTIFIER = '1'
        GH_NO_EXTENSION_UPDATE_NOTIFIER = '1'
        # Never open a browser, including the native CLI device-login flow.
        GH_BROWSER = 'cmd.exe /d /c exit 1'
        BROWSER = 'cmd.exe /d /c exit 1'
    }
    foreach ($environmentName in $environmentOverrides.Keys) {
        $savedEnvironment[$environmentName] = [Environment]::GetEnvironmentVariable($environmentName, 'Process')
        [Environment]::SetEnvironmentVariable($environmentName, $environmentOverrides[$environmentName], 'Process')
    }

    if ($credentialMode) {
        if ($credentialOperation -notin @('get', 'store', 'erase')) {
            throw 'Unsupported Git credential-helper operation.'
        }
        $credentialRequest = [Console]::In.ReadToEnd()
        $credentialFields = @{}
        foreach ($requestLine in ($credentialRequest -split "`r?`n")) {
            if ($requestLine -match '^([^=]+)=(.*)$') {
                $credentialFields[$Matches[1]] = $Matches[2]
            }
        }
        if ($credentialFields['protocol'] -ne 'https' -or $credentialFields['host'] -ne 'github.com') {
            throw 'This credential helper serves only https://github.com.'
        }
        if ($credentialOperation -eq 'get' -and $credentialFields.ContainsKey('username') -and
            $credentialFields['username'] -cne $expectedLogin) {
            throw 'Git requested a different GitHub account.'
        }
        if ($credentialOperation -ne 'get') {
            # gh owns the login. Do not copy, erase or revoke credentials here.
            $resultCode = 0
        }
    } else {
        if ($requestedArguments.Count -eq 0) {
            throw 'Usage: ./tools/github.ps1 <gh arguments>; use login for CLI device authentication.'
        }
        if ($requestedArguments[0] -eq 'browse' -or
            @($requestedArguments | Where-Object { $_ -match '^(--web(?:=.*)?|-w)$' }).Count -gt 0) {
            throw 'GitHub web operations require explicit user authorization; this entry point does not open a browser.'
        }
        if ($requestedArguments[0] -eq 'auth' -and
            ($requestedArguments.Count -lt 2 -or $requestedArguments[1] -ne 'status')) {
            throw 'Use the project login command for authentication. Other auth mutations and token output are disabled.'
        }
    }

    if (-not $credentialMode -and $requestedArguments[0] -eq 'login') {
        if ($requestedArguments.Count -ne 1) { throw 'The login command takes no extra arguments.' }
        [Environment]::SetEnvironmentVariable('GH_PROMPT_DISABLED', $null, 'Process')
        $loginHostsFile = Join-Path $ghConfigDirectory 'hosts.yml'
        try {
            # Do not update gh's shared Windows credential-store entries. Native gh
            # temporarily writes only this checkout's hosts.yml, then we protect
            # the token with Windows DPAPI and remove the temporary plaintext.
            & $ghExecutable auth login --hostname github.com --git-protocol https --web --skip-ssh-key --insecure-storage --scopes ($requiredScopes -join ',')
            if ($LASTEXITCODE -ne 0) { throw 'Project login has not completed. No global-account fallback was attempted.' }
            if (-not (Test-Path -LiteralPath $loginHostsFile)) {
                throw 'The project-local login configuration was not created.'
            }
            $loginToken = & $ghExecutable auth token --hostname github.com 2>$null
            if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrWhiteSpace($loginToken)) {
                throw 'The project-local login did not return a credential.'
            }
            $env:GH_TOKEN = $loginToken
            $loginAccount = & $ghExecutable api --hostname github.com user --jq .login 2>$null
            if ($LASTEXITCODE -ne 0 -or $loginAccount -cne $expectedLogin) {
                throw 'Login was not verified as VictorZhouSunset; the new credential was not saved.'
            }
            $scopeResponse = & $ghExecutable api --include --hostname github.com user --jq .login 2>$null
            if ($LASTEXITCODE -ne 0) { throw 'Could not verify granted OAuth scopes; the new credential was not saved.' }
            $scopeHeader = @($scopeResponse | Where-Object { $_ -match '^X-OAuth-Scopes:' })
            if ($scopeHeader.Count -ne 1) { throw 'GitHub omitted the OAuth scope header; the new credential was not saved.' }
            $grantedScopes = @(($scopeHeader[0] -replace '^X-OAuth-Scopes:\s*', '') -split ',' |
                ForEach-Object { $_.Trim() } | Where-Object { $_ })
            $missingScopes = @($requiredScopes | Where-Object {
                $_ -notin $grantedScopes -and
                -not ($_ -eq 'read:packages' -and 'write:packages' -in $grantedScopes)
            })
            if ($missingScopes.Count -ne 0) {
                throw ('Required OAuth scopes were not granted: ' + ($missingScopes -join ', ') + '. The new credential was not saved.')
            }
            $protectedToken = ConvertTo-SecureString -String $loginToken -AsPlainText -Force |
                ConvertFrom-SecureString
            Set-Content -LiteralPath $tokenFile -Value $protectedToken -Encoding utf8 -NoNewline
            Write-Output ('Verified project OAuth scopes: ' + ($grantedScopes -join ', '))
        } finally {
            # This is a known, checkout-owned file, never a shared CLI config.
            if (Test-Path -LiteralPath $loginHostsFile) {
                Set-Content -LiteralPath $loginHostsFile -Encoding utf8 -Value @(
                    'github.com:', '    git_protocol: https', '    user: VictorZhouSunset'
                )
            }
            $loginToken = $null
            $protectedToken = $null
        }
    }

    if (-not $credentialMode -or $credentialOperation -eq 'get') {
        if (-not (Test-Path -LiteralPath $tokenFile)) {
            throw 'Project GitHub login is missing. Use the project login command; no system credential-store fallback is allowed.'
        }
        $secureToken = Get-Content -LiteralPath $tokenFile -Raw | ConvertTo-SecureString
        $projectCredential = [System.Management.Automation.PSCredential]::new($expectedLogin, $secureToken)
        $env:GH_TOKEN = $projectCredential.GetNetworkCredential().Password
        $secureToken.Dispose()
        $projectCredential = $null
        $actualLogin = & $ghExecutable api --hostname github.com user --jq .login 2>$null
        if ($LASTEXITCODE -ne 0) {
            throw 'Cannot verify the project GitHub login. Authentication or network access is missing; no fallback is allowed.'
        }
        if ($actualLogin -cne $expectedLogin) {
            throw "Project GitHub account mismatch: expected $expectedLogin, received $actualLogin. Operation refused."
        }

        if ($credentialMode) {
            # Credential output goes directly to Git; never call this mode in logs.
            $credentialRequest | & $ghExecutable auth git-credential get
            $resultCode = $LASTEXITCODE
        } elseif ($requestedArguments[0] -eq 'login') {
            Write-Output "Project GitHub authentication verified: $actualLogin"
            $resultCode = 0
        } else {
            & $ghExecutable @requestedArguments
            $resultCode = $LASTEXITCODE
        }
    }
} catch {
    [Console]::Error.WriteLine($_.Exception.Message)
    if ($credentialMode -and $credentialOperation -eq 'get') {
        # Stop Git rather than trying another helper or prompting for an account.
        [Console]::Out.WriteLine("quit=true`n")
    }
    $resultCode = 1
} finally {
    foreach ($environmentName in $savedEnvironment.Keys) {
        [Environment]::SetEnvironmentVariable($environmentName, $savedEnvironment[$environmentName], 'Process')
    }
}
exit $resultCode
