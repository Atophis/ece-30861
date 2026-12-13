param(
    [string]$ScriptPath = (Join-Path (Split-Path -Parent $PSScriptRoot) 'scripts/run-all-tests.ps1')
)

$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Net.Http

# Load the script functions without executing its terminal entry point.
$tokens = $null
$parseErrors = $null
$ast = [System.Management.Automation.Language.Parser]::ParseFile(
    (Resolve-Path -LiteralPath $ScriptPath).Path, [ref]$tokens, [ref]$parseErrors
)
if ($parseErrors.Count) { throw ($parseErrors | Out-String) }
foreach ($statement in $ast.EndBlock.Statements) {
    if ($statement -is [System.Management.Automation.Language.FunctionDefinitionAst]) {
        . ([scriptblock]::Create($statement.Extent.Text))
    }
}

function Assert-Equal($Actual, $Expected, [string]$Scenario) {
    if ($Actual -cne $Expected) { throw "$Scenario expected '$Expected' and received '$Actual'." }
}

$approved = 'aimark-env.eba-vhpawqa3.us-east-2.elasticbeanstalk.com'
$endpoint = Get-AllTestsEndpoint "http://$approved/system/"
Assert-Equal $endpoint.AbsoluteUri "http://$approved/tester/run-all" 'Public system URL'
$prefixed = Get-AllTestsEndpoint "https://$approved/team-a/system"
Assert-Equal $prefixed.AbsoluteUri "https://$approved/team-a/tester/run-all" 'HTTPS deployment prefix'

$forbidden = @(
    'http://localhost/system', 'http://localhost./system', 'http://127.0.0.1/system',
    'http://127.1/system', 'http://2130706433/system', 'http://[::1]/system',
    'http://[::ffff:127.0.0.1]/system', 'http://0.0.0.0/system',
    "http://$approved.evil.example/system", "http://${approved}:8080/system",
    "http://account@$approved/system", "http://$approved/system?route=elsewhere",
    "http://$approved/system/health", "ftp://$approved/system"
)
foreach ($url in $forbidden) {
    $rejected = $false
    try { Get-AllTestsEndpoint $url | Out-Null }
    catch { $rejected = $true }
    Assert-Equal $rejected $true "Rejected URL $url"
}

$fake = [pscustomobject]@{ Count = 0; Method = $null; Address = $null; Content = $null; Encoding = $null; Response = $null }
$fake | Add-Member -MemberType ScriptMethod -Name SendAsync -Value {
    param($request)
    $this.Count++
    $this.Method = $request.Method.Method
    $this.Address = $request.RequestUri.AbsoluteUri
    $this.Content = $request.Content
    $this.Encoding = [string]$request.Headers.AcceptEncoding
    $task = [System.Threading.Tasks.TaskCompletionSource[System.Net.Http.HttpResponseMessage]]::new()
    $task.SetResult($this.Response)
    return $task.Task
}

function Set-FakeResponse([int]$StatusCode, [string]$Body) {
    $fake.Response = [System.Net.Http.HttpResponseMessage]::new([System.Net.HttpStatusCode]$StatusCode)
    $fake.Response.Content = [System.Net.Http.StringContent]::new($Body)
}

$passed = '{"id":"run-id","mode":"all","status":"passed","message":"Done","report":{"tests_run":48}}'
Set-FakeResponse 200 ("`n `n" + $passed + "`n")
$result = Read-AllTestsResult (Invoke-AllTestsRequest $endpoint $fake)
Assert-Equal $fake.Count 1 'Exactly one request'
Assert-Equal $fake.Method 'POST' 'HTTP method'
Assert-Equal $fake.Address $endpoint.AbsoluteUri 'Requested route'
Assert-Equal $fake.Content $null 'Empty request body'
Assert-Equal $fake.Encoding 'identity' 'Heartbeat compression disabled'
Assert-Equal $result.ExitCode 0 'Passing suite'
Assert-Equal $result.Json $passed 'Whitespace heartbeat handling'

Set-FakeResponse 200 ($passed.Replace('"passed"', '"failed"'))
Assert-Equal (Read-AllTestsResult (Invoke-AllTestsRequest $endpoint $fake)).ExitCode 1 'Failed suite'
Set-FakeResponse 200 ($passed.Replace('"passed"', '"error"'))
Assert-Equal (Read-AllTestsResult (Invoke-AllTestsRequest $endpoint $fake)).ExitCode 2 'Runner error'
Set-FakeResponse 200 ($passed.Replace('"passed"', '"running"'))
Assert-Equal (Read-AllTestsResult (Invoke-AllTestsRequest $endpoint $fake)).ExitCode 2 'Nonterminal response'
Set-FakeResponse 303 '<html>Old tester redirect</html>'
$fake.Response.Headers.Location = [Uri]'http://127.0.0.1/'
$result = Read-AllTestsResult (Invoke-AllTestsRequest $endpoint $fake)
Assert-Equal $fake.Count 5 'The redirect did not cause a second request'
Assert-Equal $result.ExitCode 2 'Redirect response'
Assert-Equal $result.Json $null 'HTML response excluded from JSON output'
$fake.Response = [System.Net.Http.HttpResponseMessage]::new([System.Net.HttpStatusCode]::NoContent)
$result = Read-AllTestsResult (Invoke-AllTestsRequest $endpoint $fake)
Assert-Equal $result.ExitCode 2 'Empty response'
Assert-Equal $result.Json $null 'Empty response contains no JSON'

$source = $ast.Extent.Text
Assert-Equal ($source -match '\$handler\.AllowAutoRedirect = \$false') $true 'Redirects disabled in transport'
Assert-Equal ($source -match '\$handler\.UseProxy = \$false') $true 'Proxy disabled in transport'
Write-Output 'PowerShell single-request client checks passed without network access.'
