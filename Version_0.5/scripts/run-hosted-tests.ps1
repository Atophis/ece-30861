<#
.SYNOPSIS
Run hosted AIMArk/companion tests with one terminal command. No backend checkout needed.
.EXAMPLE
powershell.exe -NoProfile -File .\run-hosted-tests.ps1 -Mode companion
.EXAMPLE
powershell.exe -NoProfile -File .\run-hosted-tests.ps1 -Mode reverse -TesterUrl https://CONFIRMED-PEER-TESTER
.EXAMPLE
powershell.exe -NoProfile -File .\run-hosted-tests.ps1 -Resume .\saved-run\session.json
.NOTES
PowerShell 5.1/7. stdout is final JSON; diagnostics go to stderr. Exit 0: passing;
1: failed/errored/skipped API cases; 2: usage, transport, protocol or runner error.
Mode all uses AIMArk's existing combined regression endpoint (intentional skips
are permitted by that suite). Other modes use setup, one run POST, report GETs.
Resume only retrieves a saved API report and never sends another POST.
#>
[CmdletBinding()]
param(
    [ValidateSet('self','companion','reverse','custom','all')][string]$Mode = 'self',
    [string]$TesterUrl,
    [string]$TargetUrl,
    [string]$Profile,
    [string]$OutputDirectory,
    [string]$Resume,
    [ValidateRange(1,3600)][int]$TimeoutSeconds = 660
)

$ErrorActionPreference = 'Stop'

function Get-HostedBase([string]$Value) {
    $value = $Value.Trim().TrimEnd('/')
    $uri = $null
    if (-not $value -or $value -match '[\s\\?#]' -or
        -not [Uri]::TryCreate($value, [UriKind]::Absolute, [ref]$uri) -or
        $uri.Scheme -notin @('http','https') -or -not $uri.Host -or $uri.UserInfo -or $uri.Port -lt 1) {
        throw 'Supply an absolute HTTP(S) base URL without credentials, whitespace, query or fragment.'
    }
    $decoded = [Uri]::UnescapeDataString(($value -split '://',2)[1])
    if ($decoded -match '\\|[\x00-\x20\x7f]' -or ($decoded -split '/') -ccontains '.' -or ($decoded -split '/') -ccontains '..') {
        throw 'Base URLs must not contain encoded whitespace, backslashes or dot path components.'
    }
    $hostName = $uri.DnsSafeHost.TrimEnd('.')
    if ($uri.IsLoopback -or $hostName -ieq 'localhost' -or $hostName -ilike '*.localhost' -or $hostName -in @('0.0.0.0','::','[::]')) {
        throw 'Use a public deployment URL, not a loopback or unspecified address.'
    }
    return $uri.AbsoluteUri.TrimEnd('/')
}

function Write-HostedJson([string]$Path, $Value) {
    $json = ConvertTo-Json -InputObject $Value -Depth 64
    [IO.File]::WriteAllText($Path, $json + [Environment]::NewLine, [Text.UTF8Encoding]::new($false))
}

function Read-HostedJson([string]$Text) {
    if (-not $Text.Trim().StartsWith('{')) { throw 'Expected a JSON object, not HTML or an empty response.' }
    $parsed = ConvertFrom-Json -InputObject $Text -ErrorAction Stop
    if ($parsed -isnot [pscustomobject]) { throw 'Expected a JSON object.' }
    return $parsed
}

function Request-HostedHttp($Client, [string]$Method, [string]$Url, [int]$Seconds, $Body, [string]$Evidence) {
    $request = [Net.Http.HttpRequestMessage]::new([Net.Http.HttpMethod]::new($Method), $Url)
    $request.Headers.Accept.ParseAdd('application/json')
    $request.Headers.AcceptEncoding.ParseAdd('identity')
    if ($null -ne $Body) {
        $request.Content = [Net.Http.StringContent]::new((ConvertTo-Json -InputObject $Body -Compress -Depth 16), [Text.Encoding]::UTF8, 'application/json')
    }
    $cancel = [Threading.CancellationTokenSource]::new()
    $cancel.CancelAfter([TimeSpan]::FromSeconds($Seconds))
    $response = $null
    $record = [ordered]@{method=$Method; url=$Url; status=0; body=''; error=$null}
    try {
        $response = $Client.SendAsync($request, $cancel.Token).GetAwaiter().GetResult()
        $record.status = [int]$response.StatusCode
        $record.body = $response.Content.ReadAsStringAsync().GetAwaiter().GetResult()
    } catch { $record.error = $_.Exception.GetBaseException().Message }
    finally {
        if ($null -ne $response) { $response.Dispose() }
        $request.Dispose()
        $cancel.Dispose()
    }
    Write-HostedJson $Evidence $record
    return [pscustomobject]$record
}

function Test-HostedSuite($Report, $Session) {
    if ($Report.session_id -isnot [string] -or $Report.session_id -cne $Session.session_id -or
        $Report.target_url -isnot [string] -or (Get-HostedBase $Report.target_url) -cne $Session.target_url) {
        throw 'Report session or target does not match saved session.json.'
    }
    if ($Session.profile -and $Report.profile -cne $Session.profile) { throw 'Report does not confirm the requested profile.' }
    if ($Report.results -isnot [array] -or $Report.results.Count -eq 0) { throw 'Report has no test results array.' }
    $seen = [Collections.Generic.HashSet[string]]::new([StringComparer]::Ordinal)
    foreach ($item in $Report.results) {
        if ($item.test_id -isnot [string] -or [string]::IsNullOrWhiteSpace($item.test_id) -or -not $seen.Add($item.test_id) -or
            $item.message -isnot [string] -or [string]::IsNullOrWhiteSpace($item.message) -or
            $item.outcome -cnotin @('pass','fail','error','skip') -or
            ($item.outcome -ceq 'error' -and $item.source -cnotin @('tester','system','communication','unknown'))) {
            throw 'Report contains duplicate IDs or invalid case outcomes/messages/error sources.'
        }
    }
    foreach ($key in @('code','component','system')) {
        $measure = $Report.coverage.$key
        if ($null -eq $measure -or $measure.basis -isnot [string] -or [string]::IsNullOrWhiteSpace($measure.basis) -or
            $measure.PSObject.Properties.Name -cnotcontains 'covered' -or $measure.PSObject.Properties.Name -cnotcontains 'total') {
            throw "Missing coverage.$key measure."
        }
        if ($null -eq $measure.covered -and $null -eq $measure.total) { continue }
        if (($measure.covered -isnot [int] -and $measure.covered -isnot [long]) -or
            ($measure.total -isnot [int] -and $measure.total -isnot [long]) -or
            $measure.covered -lt 0 -or $measure.total -lt $measure.covered) { throw "Invalid coverage.$key counts." }
    }
    if (@($Report.results | Where-Object { $_.outcome -cne 'pass' }).Count) { return 1 }
    return 0
}

function Test-HostedAll($Report) {
    if ($Report.mode -cne 'all' -or $Report.id -isnot [string] -or $Report.id -cnotmatch '^[0-9a-f]{32}$' -or
        $Report.message -isnot [string] -or [string]::IsNullOrWhiteSpace($Report.message) -or
        $Report.status -cnotin @('passed','failed','error')) { throw 'Not a terminal AIMArk combined-suite report.' }
    if ($Report.status -ceq 'error') { return 2 }
    $r = $Report.report
    if ($null -eq $r -or $r.successful -isnot [bool] -or
        ($r.tests_run -isnot [int] -and $r.tests_run -isnot [long]) -or $r.tests_run -le 0 -or
        ($r.failures -isnot [int] -and $r.failures -isnot [long]) -or $r.failures -lt 0 -or
        ($r.errors -isnot [int] -and $r.errors -isnot [long]) -or $r.errors -lt 0) {
        throw 'Combined report is missing test counts or a Boolean successful verdict.'
    }
    if ($Report.status -ceq 'passed') {
        if (-not $r.successful -or $r.failures -ne 0 -or $r.errors -ne 0) { throw 'Combined report has an inconsistent passing verdict.' }
        return 0
    }
    return 1
}

function Invoke-HostedTests($Client, [string]$Mode, [string]$TesterUrl, [string]$TargetUrl, [string]$Profile,
    [string]$OutputDirectory, [string]$Resume, [int]$TimeoutSeconds) {
    $Mode = $Mode.ToLowerInvariant()
    $aimark = 'http://aimark-env.eba-vhpawqa3.us-east-2.elasticbeanstalk.com'
    $peer = 'https://watermarking-photos.yawvjzrj1m7q6.us-east-2.cs.amazonlightsail.com/system'
    if ($Resume) {
        if ($TesterUrl -or $TargetUrl -or $Profile -or $OutputDirectory -or $Mode -cne 'self') { throw 'Use -Resume by itself (optionally -TimeoutSeconds); saved URLs/profile are used.' }
        $path = (Resolve-Path -LiteralPath $Resume -ErrorAction Stop).Path
        $folder = Split-Path -Parent $path
        $session = Read-HostedJson ([IO.File]::ReadAllText($path))
        if ($session.format -cne 'aimark-hosted-session-v1' -or $session.session_id -isnot [string] -or
            [string]::IsNullOrWhiteSpace($session.session_id) -or $session.session_id.Length -gt 200 -or
            ($null -ne $session.profile -and $session.profile -isnot [string])) { throw 'Invalid saved API session context.' }
        $TesterUrl = Get-HostedBase $session.tester_url
        $TargetUrl = Get-HostedBase $session.target_url
        $session.tester_url = $TesterUrl
        $session.target_url = $TargetUrl
    } else {
        if ($Mode -in @('self','companion','all')) {
            if ($TesterUrl -or $TargetUrl -or $Profile) { throw 'Presets fix URLs/profile. Use -Mode custom for explicit URLs.' }
            $TesterUrl = "$aimark/tester"
            $TargetUrl = "$aimark/system"
            if ($Mode -ceq 'companion') { $TargetUrl = $peer; $Profile = 'companion-survey-v1' }
            elseif ($Mode -ceq 'self') { $Profile = 'text-v1' }
        } elseif ($Mode -ceq 'reverse') {
            if (-not $TesterUrl -or $TargetUrl) { throw 'Reverse requires -TesterUrl with the confirmed companion runner; target is AIMArk /system.' }
            $TargetUrl = "$aimark/system"
        } elseif ($Mode -cne 'custom' -or -not $TesterUrl -or -not $TargetUrl) { throw 'Custom mode requires -TesterUrl and -TargetUrl.' }
        $TesterUrl = Get-HostedBase $TesterUrl
        $TargetUrl = Get-HostedBase $TargetUrl
        if ($Mode -ceq 'reverse') {
            $runner = [Uri]$TesterUrl
            if (($runner.DnsSafeHost.TrimEnd('.') -ieq ([Uri]$peer).Host -and $runner.AbsolutePath.TrimEnd('/') -ceq '/system') -or
                $runner.DnsSafeHost.TrimEnd('.') -ieq ([Uri]$aimark).Host) {
                throw 'Reverse needs the companion runner, not its known /system base or AIMArk itself.'
            }
        }
        if (-not $OutputDirectory) { $OutputDirectory = Join-Path (Get-Location) ('hosted-test-' + [Guid]::NewGuid().ToString('N')) }
        $folder = [IO.Path]::GetFullPath($OutputDirectory)
        if (Test-Path -LiteralPath $folder) { throw 'OutputDirectory must be a new directory; use -Resume for recovery.' }
        New-Item -ItemType Directory -Path $folder -ErrorAction Stop | Out-Null
        [Console]::Error.WriteLine("Saved data: $folder")
        if ($Mode -ceq 'all') {
            $http = Request-HostedHttp $Client 'POST' "$TesterUrl/run-all" $TimeoutSeconds $null (Join-Path $folder 'run-all-http.json')
            if ($http.status -ne 200) { throw "Combined suite HTTP $($http.status): $($http.body) $($http.error). POST was not retried; run may still be active." }
            $report = Read-HostedJson $http.body
            Write-HostedJson (Join-Path $folder 'report.json') $report
            return [pscustomobject]@{Report=$report; ExitCode=(Test-HostedAll $report); Folder=$folder}
        }
        if ($Profile) {
            $http = Request-HostedHttp $Client 'GET' "$TesterUrl/openapi.json" 30 $null (Join-Path $folder 'schema-http.json')
            if ($http.status -ne 200) { throw "Schema HTTP $($http.status): cannot confirm requested profile." }
            $schema = Read-HostedJson $http.body
            if (@($schema.paths.'/test/setup'.post.requestBody.content.'application/json'.schema.properties.profile.enum) -cnotcontains $Profile) {
                throw 'Deployed tester does not advertise the requested profile; no setup sent.'
            }
        }
        $body = @{target_url=$TargetUrl}
        if ($Profile) { $body.profile = $Profile }
        $http = Request-HostedHttp $Client 'POST' "$TesterUrl/test/setup" 30 $body (Join-Path $folder 'setup-http.json')
        if ($http.status -ne 201) { throw "Setup HTTP $($http.status): $($http.body) $($http.error). No run sent. Setup was not retried." }
        $setup = Read-HostedJson $http.body
        if ($setup.session_id -isnot [string] -or [string]::IsNullOrWhiteSpace($setup.session_id) -or $setup.session_id.Length -gt 200) { throw 'Setup did not return a valid session_id.' }
        $session = [pscustomobject]@{format='aimark-hosted-session-v1'; mode=$Mode; tester_url=$TesterUrl; target_url=$TargetUrl; profile=$Profile; session_id=$setup.session_id}
        Write-HostedJson (Join-Path $folder 'session.json') $session
        # Commit the marker before the POST. Recovery is always GET-only.
        $marker = [IO.File]::Open((Join-Path $folder 'run-post-attempted.txt'), [IO.FileMode]::CreateNew)
        $marker.Dispose()
        $http = Request-HostedHttp $Client 'POST' "$TesterUrl/test/run" $TimeoutSeconds @{session_id=$session.session_id} (Join-Path $folder 'run-http.json')
        if ($http.status -ne 200) { [Console]::Error.WriteLine("Run HTTP $($http.status); recovering with GET only. $($http.body) $($http.error)") }
    }
    [Console]::Error.WriteLine("GET-only recovery context: $(Join-Path $folder 'session.json')")
    $deadline = [DateTime]::UtcNow.AddSeconds($TimeoutSeconds)
    $prefix = 'report-' + [Guid]::NewGuid().ToString('N')
    $attempt = 0
    while ($true) {
        $left = [int][Math]::Ceiling(($deadline - [DateTime]::UtcNow).TotalSeconds)
        if ($left -le 0) { throw 'Report deadline exceeded. Keep session.json and use -Resume later; do not repeat setup/run.' }
        $attempt++
        $url = "$TesterUrl/test/report?session_id=$([Uri]::EscapeDataString($session.session_id))"
        $http = Request-HostedHttp $Client 'GET' $url ([Math]::Min(30,$left)) $null (Join-Path $folder ("$prefix-$attempt-http.json"))
        if ($http.status -eq 200) {
            $report = Read-HostedJson $http.body
            $exitCode = Test-HostedSuite $report $session
            Write-HostedJson (Join-Path $folder 'report.json') $report
            return [pscustomobject]@{Report=$report; ExitCode=$exitCode; Folder=$folder}
        }
        if ($http.status -notin @(0,409) -and $http.status -lt 500) { throw "Report HTTP $($http.status): $($http.body). Keep saved session context." }
        Start-Sleep -Seconds 2
    }
}

$client = $null
try {
    Add-Type -AssemblyName System.Net.Http
    $handler = [Net.Http.HttpClientHandler]::new()
    $handler.AllowAutoRedirect = $false
    $client = [Net.Http.HttpClient]::new($handler)
    $client.Timeout = [Threading.Timeout]::InfiniteTimeSpan
    $result = Invoke-HostedTests $client $Mode $TesterUrl $TargetUrl $Profile $OutputDirectory $Resume $TimeoutSeconds
    [Console]::Error.WriteLine("Report: $(Join-Path $result.Folder 'report.json'); exit code $($result.ExitCode)")
    Write-Output (ConvertTo-Json -InputObject $result.Report -Depth 64)
    exit $result.ExitCode
} catch {
    [Console]::Error.WriteLine($_.Exception.GetBaseException().Message)
    exit 2
} finally { if ($null -ne $client) { $client.Dispose() } }
