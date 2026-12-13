param([string]$ScriptPath = (Join-Path (Split-Path -Parent $PSScriptRoot) 'scripts/run-hosted-tests.ps1'))
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Net.Http
$tokens = $null; $errors = $null
$ast = [Management.Automation.Language.Parser]::ParseFile((Resolve-Path -LiteralPath $ScriptPath).Path, [ref]$tokens, [ref]$errors)
if ($errors.Count) { throw ($errors | Out-String) }
foreach ($statement in $ast.EndBlock.Statements) {
    if ($statement -is [Management.Automation.Language.FunctionDefinitionAst]) { . ([scriptblock]::Create($statement.Extent.Text)) }
}
# No requests leave this process. The production transport still serializes the
# HttpRequestMessage, reads the response and writes its evidence normally.
function Start-Sleep { param([int]$Seconds) }
function Assert($Condition, [string]$Label) { if (-not $Condition) { throw "Assertion failed: $Label" } }
$script:checks = 0
function Equal($Actual, $Expected, [string]$Label) { Assert ($Actual -ceq $Expected) "$Label (received '$Actual', wanted '$Expected')"; $script:checks++ }
$root = Join-Path $PSScriptRoot ('.ps-test-' + [Guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $root | Out-Null
$schema = '{"paths":{"/test/setup":{"post":{"requestBody":{"content":{"application/json":{"schema":{"properties":{"profile":{"enum":["text-v1","companion-survey-v1"]}}}}}}}}}}'
$target = 'http://aimark-env.eba-vhpawqa3.us-east-2.elasticbeanstalk.com/system'
$peer = 'https://watermarking-photos.yawvjzrj1m7q6.us-east-2.cs.amazonlightsail.com/system'
$coverage = @{code=@{covered=$null;total=$null;basis='unavailable'};component=@{covered=1;total=1;basis='test'};system=@{covered=1;total=1;basis='test'}}
function Report([string]$Outcome='pass', [string]$Target=$target, [string]$Profile='text-v1') {
    $case = @{test_id='case';outcome=$Outcome;message='checked'}
    if ($Outcome -ceq 'error') { $case.source = 'system' }
    return @{session_id='session &1';target_url=$Target;profile=$Profile;results=@($case);coverage=$coverage}
}
function New-Fake($Responses) {
    $fake = [pscustomobject]@{Responses=[Collections.Generic.Queue[object]]::new(); Requests=[Collections.Generic.List[object]]::new()}
    foreach ($item in $Responses) { $fake.Responses.Enqueue($item) }
    $fake | Add-Member -MemberType ScriptMethod -Name SendAsync -Value {
        param($request,$cancel)
        $body = if ($request.Content) { $request.Content.ReadAsStringAsync().GetAwaiter().GetResult() } else { $null }
        $this.Requests.Add([pscustomobject]@{Method=$request.Method.Method;Url=$request.RequestUri.AbsoluteUri;Body=$body})
        if ($this.Responses.Count -eq 0) { throw 'Unexpected extra request' }
        $next = $this.Responses.Dequeue()
        if ($next.status -eq 0) { throw 'Simulated lost response' }
        $response = [Net.Http.HttpResponseMessage]::new([Net.HttpStatusCode]$next.status)
        $content = if ($next.body -is [string]) { $next.body } else { ConvertTo-Json -InputObject $next.body -Depth 32 -Compress }
        $response.Content = [Net.Http.StringContent]::new($content)
        $task = [Threading.Tasks.TaskCompletionSource[Net.Http.HttpResponseMessage]]::new()
        $task.SetResult($response)
        return $task.Task
    }
    return $fake
}
function Invoke-Case($Fake,[string]$Name,[string]$Mode='self',[string]$Tester='', [string]$Target='', [string]$Profile='') {
    return Invoke-HostedTests $Fake $Mode $Tester $Target $Profile (Join-Path $root $Name) '' 5
}
function ApiResponses($Final) { return @(@{status=200;body=$schema},@{status=201;body=@{session_id='session &1'}},@{status=200;body=$Final},@{status=200;body=$Final}) }

$fake = New-Fake (ApiResponses (Report))
$result = Invoke-Case $fake 'self'
Equal $result.ExitCode 0 'API self all-pass'
Equal $fake.Requests.Count 4 'schema/setup/run/report request count'
Equal $fake.Requests[1].Method 'POST' 'setup method'
Equal (ConvertFrom-Json $fake.Requests[1].Body).target_url $target 'target supplied literally through preset'
Equal (ConvertFrom-Json $fake.Requests[1].Body).profile 'text-v1' 'self profile'
Equal $fake.Requests[3].Url "http://aimark-env.eba-vhpawqa3.us-east-2.elasticbeanstalk.com/tester/test/report?session_id=session%20%261" 'session query encoded'
Equal (Test-Path -LiteralPath (Join-Path $result.Folder 'session.json')) $true 'context saved'
Equal (Test-Path -LiteralPath (Join-Path $result.Folder 'run-post-attempted.txt')) $true 'attempt marker saved'

$fake = New-Fake (ApiResponses (Report 'pass' $peer 'companion-survey-v1'))
Equal (Invoke-Case $fake 'companion' 'companion').ExitCode 0 'companion preset'
Equal (ConvertFrom-Json $fake.Requests[1].Body).target_url $peer 'companion target'
Equal (ConvertFrom-Json $fake.Requests[1].Body).profile 'companion-survey-v1' 'companion profile'

$final = Report
$fake = New-Fake @(@{status=201;body=@{session_id='session &1'}},@{status=200;body=$final},@{status=200;body=$final})
Equal (Invoke-Case $fake 'reverse' 'reverse' 'https://peer.example/team/tester').ExitCode 0 'reverse with confirmed address'
Equal ((ConvertFrom-Json $fake.Requests[0].Body).PSObject.Properties.Name -contains 'profile') $false 'reverse omits profile'

$fake = New-Fake @(@{status=200;body=$schema},@{status=201;body=@{session_id='session &1'}},@{status=0;body=''},@{status=409;body=@{message='pending'}},@{status=503;body='proxy'},@{status=200;body=$final})
Equal (Invoke-Case $fake 'recover').ExitCode 0 'lost response recovered'
Equal @($fake.Requests | Where-Object Method -eq 'POST').Count 2 'setup/run each once during recovery'
Equal $fake.Requests.Count 6 'pending and 503 report retries'

$fake = New-Fake @(@{status=200;body=$final})
$resumed = Invoke-HostedTests $fake 'self' '' '' '' '' (Join-Path $root 'recover/session.json') 5
Equal $resumed.ExitCode 0 'resume final result'
Equal $fake.Requests.Count 1 'resume only one GET'
Equal $fake.Requests[0].Method 'GET' 'resume never posts'

foreach ($outcome in @('fail','error','skip')) {
    Equal (Invoke-Case (New-Fake (ApiResponses (Report $outcome))) $outcome).ExitCode 1 "$outcome exits one"
}
foreach ($name in @('wrong-session','wrong-target','wrong-profile','duplicate-id','missing-source','bad-coverage','empty-cases','unknown-outcome')) {
    $bad = Report
    switch ($name) {
        'wrong-session' { $bad.session_id='different' }
        'wrong-target' { $bad.target_url='https://other.example/system' }
        'wrong-profile' { $bad.profile='companion-survey-v1' }
        'duplicate-id' { $bad.results=@($bad.results[0],$bad.results[0]) }
        'missing-source' { $bad.results[0].outcome='error' }
        'bad-coverage' { $bad.coverage=@{code=@{covered=0;total=$null;basis='invalid'}} }
        'empty-cases' { $bad.results=@() }
        'unknown-outcome' { $bad.results[0].outcome='maybe' }
    }
    $threw=$false
    try { Invoke-Case (New-Fake (ApiResponses $bad)) $name | Out-Null } catch { $threw=$true }
    Equal $threw $true "reject $name"
}
$fake=New-Fake @(@{status=200;body=$schema},@{status=403;body='{"message":"not approved","source":"tester"}'})
$threw=$false; try { Invoke-Case $fake 'blocked' | Out-Null } catch { $threw=$true }
Equal $threw $true '403 stops'
Equal $fake.Requests.Count 2 'blocked setup never runs'
$fake=New-Fake @(@{status=200;body='{"paths":{}}'})
$threw=$false; try { Invoke-Case $fake 'old-schema' | Out-Null } catch { $threw=$true }
Equal $threw $true 'missing advertised profile stops'
Equal $fake.Requests.Count 1 'no setup after schema failure'
foreach ($url in @($peer,'https://watermarking-photos.yawvjzrj1m7q6.us-east-2.cs.amazonlightsail.com:443/system/','http://aimark-env.eba-vhpawqa3.us-east-2.elasticbeanstalk.com/tester')) {
    $fake=New-Fake @();$threw=$false
    try { Invoke-Case $fake ('bad-runner-'+[Guid]::NewGuid().ToString('N')) 'reverse' $url | Out-Null } catch {$threw=$true}
    Equal $threw $true 'reject system or self as reverse runner'
    Equal $fake.Requests.Count 0 'rejected runner sends no HTTP'
}
foreach ($url in @('http://127.0.0.1/system','http://localhost./system','https://user@peer.example/system','ftp://peer.example','https://peer.example/system?','https://peer.example/a/../system','https://peer.example/%2e%2e/system')) {
    $threw=$false;try {Get-HostedBase $url | Out-Null}catch{$threw=$true}
    Equal $threw $true "reject malformed/nonpublic URL $url"
}
$all=@{id=('a'*32);mode='all';status='passed';message='done';report=@{successful=$true;tests_run=4;failures=0;errors=0;skipped=1}}
$fake=New-Fake @(@{status=200;body=("`n`n"+(ConvertTo-Json $all -Depth 32))})
Equal (Invoke-Case $fake 'all' 'all').ExitCode 0 'combined passes with intentional skip'
Equal $fake.Requests.Count 1 'combined uses one POST'
Equal $fake.Requests[0].Body $null 'combined POST empty'
Equal $fake.Requests[0].Url 'http://aimark-env.eba-vhpawqa3.us-east-2.elasticbeanstalk.com/tester/run-all' 'combined route'
$all.status='failed';$all.report.successful=$false;$all.report.failures=1
Equal (Test-HostedAll (Read-HostedJson (ConvertTo-Json $all -Depth 32))) 1 'combined failed'
$all.status='error';$all.report=$null
Equal (Test-HostedAll (Read-HostedJson (ConvertTo-Json $all -Depth 32))) 2 'combined runner error'
Assert ($ast.Extent.Text -match '\$handler.AllowAutoRedirect = \$false') 'production redirects disabled'
Write-Output "PowerShell launcher: $script:checks offline checks passed. Artifacts: $root"
