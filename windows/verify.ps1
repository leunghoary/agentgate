[CmdletBinding()]
param(
    [string]$InstallDir = (Join-Path $env:LOCALAPPDATA 'Programs\AgentGate')
)

$ErrorActionPreference = 'Stop'
$originalLocalAppData = $env:LOCALAPPDATA
$originalPath = $env:PATH
$tempLocalAppData = $null
$consoleProcess = $null

function Fail([string]$Message) {
    throw "AgentGate 验收失败：$Message"
}

function Invoke-Bridge([string]$Action) {
    $info = New-Object System.Diagnostics.ProcessStartInfo
    $info.FileName = $script:Python
    $info.WorkingDirectory = $root
    $info.Arguments = '-ISB -X utf8 bridge.py ' + $Action
    $info.UseShellExecute = $false
    $info.CreateNoWindow = $true
    $info.StandardOutputEncoding = [Text.Encoding]::UTF8
    $info.RedirectStandardOutput = $true
    $info.RedirectStandardError = $true
    $process = [Diagnostics.Process]::Start($info)
    try {
        $process.BeginErrorReadLine()
        $first = $process.StandardOutput.ReadLineAsync()
        if (-not $first.Wait(30000)) { Fail '内置桥接命令超时。' }
        $row = $first.Result | ConvertFrom-Json
        if (-not $row.ok) { Fail '内置桥接命令失败。' }
        if ($Action -eq 'console') { $script:consoleProcess = $process }
        elseif (-not $process.WaitForExit(5000) -or $process.ExitCode -ne 0) { Fail '内置桥接命令未正常退出。' }
        return $row
    } finally {
        if ($script:consoleProcess -ne $process) {
            if (-not $process.HasExited) { $process.Kill(); $null = $process.WaitForExit(3000) }
            $process.Dispose()
        }
    }
}

try {
    $root = [IO.Path]::GetFullPath($InstallDir)
    $script:Python = Join-Path $root 'python\python.exe'
    $script:Bridge = Join-Path $root 'bridge.py'
    $runtime = Join-Path $root 'runtime'
    $runtimeDotnet = Join-Path $runtime 'dotnet.exe'
    $script:Git = $null

    $gitCandidates = @()
    $commandGit = Get-Command git.exe -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($commandGit -and $commandGit.Source) { $gitCandidates += $commandGit.Source }
    foreach ($programRoot in @($env:ProgramW6432, $env:ProgramFiles, $env:LOCALAPPDATA)) {
        if ($programRoot) { $gitCandidates += (Join-Path $programRoot 'Git\cmd\git.exe') }
    }
    $gitCandidates += (Join-Path $originalLocalAppData 'Programs\Git\cmd\git.exe')
    foreach ($candidate in $gitCandidates) {
        if ($candidate -and (Test-Path -LiteralPath $candidate -PathType Leaf)) {
            $script:Git = [IO.Path]::GetFullPath($candidate)
            break
        }
    }

    foreach ($required in @($script:Python, $script:Bridge, $runtimeDotnet, (Join-Path $root 'AgentGate.exe'))) {
        if (-not (Test-Path -LiteralPath $required -PathType Leaf)) {
            Fail ('安装包缺少文件：' + [IO.Path]::GetFileName($required))
        }
    }
    if (-not $script:Git) {
        Fail '未找到 Git for Windows。请先安装 Git for Windows，再运行本脚本。'
    }

    # Keep this acceptance run isolated from the user's real AgentGate reports.
    $tempLocalAppData = Join-Path ([IO.Path]::GetTempPath()) ('AgentGate-verify-' + [guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Force -Path $tempLocalAppData | Out-Null
    $env:LOCALAPPDATA = $tempLocalAppData
    $gitDir = Split-Path -Parent $script:Git
    $system32 = if ($env:SystemRoot) { Join-Path $env:SystemRoot 'System32' } else { $null }
    $env:PATH = (($runtime, $gitDir, $system32, $env:SystemRoot) | Where-Object { $_ -and (Test-Path -LiteralPath $_) }) -join [IO.Path]::PathSeparator

    $status = Invoke-Bridge 'status'
    if (-not $status.ok -or -not $status.git) { Fail '内置状态检查没有确认 Git 可用。' }

    $demo = Invoke-Bridge 'demo'
    if (-not $demo.ok -or $demo.result -ne 'HIGH_RISK') { Fail '多语言虚构示例没有返回预期的 HIGH_RISK。' }
    foreach ($label in @('Python AST','Java 词法','JavaScript 词法','TypeScript 词法','C# Roslyn')) {
        if (-not $demo.coverage -or -not $demo.coverage.Contains($label)) { Fail '示例没有返回完整覆盖摘要。' }
    }
    if (-not $demo.findings -or @($demo.findings).Count -lt 5) { Fail '多语言虚构示例没有返回至少 5 项风险提示。' }
    if (($demo | ConvertTo-Json -Depth 8) -match 'AgentGate-verify|Users|\\Users') { Fail '输出疑似包含本机路径。' }

    # Launch the local-only dashboard and verify its loopback endpoint without sharing it.
    $url = (Invoke-Bridge 'console').url
    if (-not $url -or $url -notmatch '^http://127\.0\.0\.1:\d+/[A-Za-z0-9_-]+/$') { Fail '控制台地址异常。' }
    $request = [Net.WebRequest]::Create($url + 'reports')
    $request.Proxy = $null
    $request.AllowAutoRedirect = $false
    $request.Timeout = 5000
    $request.Headers.Add('X-AgentGate','dashboard')
    $response = $request.GetResponse()
    try {
        $reader = New-Object IO.StreamReader($response.GetResponseStream())
        $rows = @($reader.ReadToEnd() | ConvertFrom-Json)
        if ($rows.Count -ne 1 -or $rows[0].result -ne 'HIGH_RISK' -or $rows[0].coverage.summary -ne $demo.coverage) {
            Fail '控制台报告与示例不一致。'
        }
    } finally { $response.Close() }
    Write-Output 'PASS: 安装目录、内置桥接、多语言示例和本机控制台通过检查，图形界面仍需手动验收。'
    Write-Output '说明：这是安装后只读验收，不会接入 Codex、不运行用户项目测试，也不会修改用户仓库。'
}
catch {
    Write-Error $_.Exception.Message
    exit 1
}
finally {
    if ($consoleProcess -and -not $consoleProcess.HasExited) {
        try {  $consoleProcess.Kill(); $null = $consoleProcess.WaitForExit(3000) } catch { }
    }
    if ($tempLocalAppData -and (Test-Path -LiteralPath $tempLocalAppData)) {
        Remove-Item -LiteralPath $tempLocalAppData -Recurse -Force -ErrorAction SilentlyContinue
    }
    $env:LOCALAPPDATA = $originalLocalAppData
    $env:PATH = $originalPath
}
