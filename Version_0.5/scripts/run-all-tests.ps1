<#
.SYNOPSIS
Run the deployed AIMArk test suite with one HTTP request and print its JSON report.
.EXAMPLE
.\scripts\run-all-tests.ps1
.EXAMPLE
.\scripts\run-all-tests.ps1 > all-tests.json
.NOTES
Exit codes are 0 for a passing suite, 1 for failed tests, and 2 for a request
or runner error. Works with Windows PowerShell 5.1 and PowerShell 7.
#>
[CmdletBinding()]
param(
    [ValidateNotNullOrEmpty()][string]$BaseUrl = 'http://aimark-env.eba-vhpawqa3.us-east-2.elasticbeanstalk.com/system',
    [ValidateRange(1, 660)][int]$TimeoutSec = 660
)

$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Net.Http

function Get-AllTestsEndpoint([string]$DeploymentUrl) {
    $approvedHostname = 'aimark-env.eba-vhpawqa3.us-east-2.elasticbeanstalk.com'
    $deployment = $null
    if (-not [Uri]::TryCreate($DeploymentUrl, [UriKind]::Absolute, [ref]$deployment) -or
        $deployment.Scheme -notin @('http', 'https') -or
        $deployment.UserInfo -or $deployment.Query -or $deployment.Fragment) {
        throw 'Supply the public AIMArk /system URL as an absolute HTTP(S) address.'
    }

    $hostname = $deployment.DnsSafeHost.TrimEnd('.')
    if ($deployment.IsLoopback -or $hostname -ieq 'localhost' -or $hostname -ilike '*.localhost') {
        throw 'Loopback addresses are forbidden. Use the public AIMArk deployment.'
    }
    if ($hostname -ine $approvedHostname -or -not $deployment.IsDefaultPort) {
        throw 'Use the approved public AIMArk hostname and the default port for its scheme.'
    }

    $path = $deployment.AbsolutePath.TrimEnd('/')
    if ($path -cnotmatch '^(?:/[A-Za-z0-9_-]+)*/system$') {
        throw 'Use the AIMArk system base path ending in /system.'
    }
    $endpoint = [UriBuilder]::new($deployment)
    $endpoint.Host = $approvedHostname
    $endpoint.Path = $path.Substring(0, $path.Length - '/system'.Length) + '/tester/run-all'
    return $endpoint.Uri
}

function Invoke-AllTestsRequest([Uri]$Endpoint, $Client) {
    $request = [System.Net.Http.HttpRequestMessage]::new([System.Net.Http.HttpMethod]::Post, $Endpoint)
    $request.Headers.Accept.ParseAdd('application/json')
    $request.Headers.AcceptEncoding.ParseAdd('identity')
    $response = $null
    try {
        $response = $Client.SendAsync($request).GetAwaiter().GetResult()
        $body = if ($null -eq $response.Content) { '' } else {
            $response.Content.ReadAsStringAsync().GetAwaiter().GetResult().Trim()
        }
        return [pscustomobject]@{
            StatusCode = [int]$response.StatusCode
            Body = $body
        }
    }
    finally {
        if ($null -ne $response) { $response.Dispose() }
        $request.Dispose()
    }
}

function Read-AllTestsResult($Response) {
    $record = $null
    if ($Response.Body.StartsWith('{') -and $Response.Body.EndsWith('}')) {
        try { $record = ConvertFrom-Json -InputObject $Response.Body -ErrorAction Stop }
        catch { }
    }

    $json = if ($null -ne $record) { $Response.Body } else { $null }
    if ($Response.StatusCode -ne 200) {
        return [pscustomobject]@{
            ExitCode = 2
            Json = $json
            Error = "The tester returned HTTP $($Response.StatusCode). Check the deployed AIMArk endpoint."
        }
    }
    if ($null -eq $record -or $record.mode -cne 'all' -or
        $record.status -cnotin @('passed', 'failed', 'error') -or
        $record.id -isnot [string] -or [string]::IsNullOrWhiteSpace($record.id) -or
        $record.message -isnot [string] -or [string]::IsNullOrWhiteSpace($record.message) -or
        ($record.status -cne 'error' -and $null -eq $record.report)) {
        return [pscustomobject]@{ ExitCode = 2; Json = $json; Error = 'The deployment did not return a terminal test report.' }
    }

    $exitCode = switch -CaseSensitive ($record.status) {
        'passed' { 0 }
        'failed' { 1 }
        'error' { 2 }
    }
    return [pscustomobject]@{ ExitCode = $exitCode; Json = $json; Error = $null }
}

$client = $null
try {
    $endpoint = Get-AllTestsEndpoint $BaseUrl
    $handler = [System.Net.Http.HttpClientHandler]::new()
    $handler.AllowAutoRedirect = $false
    $handler.UseProxy = $false
    $client = [System.Net.Http.HttpClient]::new($handler)
    $client.Timeout = [TimeSpan]::FromSeconds($TimeoutSec)
    $result = Read-AllTestsResult (Invoke-AllTestsRequest $endpoint $client)
}
catch {
    [Console]::Error.WriteLine($_.Exception.GetBaseException().Message)
    exit 2
}
finally {
    if ($null -ne $client) { $client.Dispose() }
}
if ($null -ne $result.Json) { Write-Output $result.Json }
if ($result.Error) { [Console]::Error.WriteLine($result.Error) }
exit $result.ExitCode
