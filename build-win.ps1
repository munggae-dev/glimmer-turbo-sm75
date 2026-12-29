#requires -Version 5.1
<#
.SYNOPSIS
  Build glimmer-turbo-sm75 natively on Windows with MSVC, Ninja and CUDA.

.DESCRIPTION
  Starts from a prepared checkout. Before running this script, fetch and patch
  the pinned sources (for example with `./install.sh --prepare-only` from Git
  Bash) so that upstream/ and llama.cpp/ exist in the repository root.

  The script applies patches/msvc-tests.patch to the pinned llama.cpp checkout
  unless it is already applied, configures a Release build for sm_75, builds
  llama-server and the GPU test binaries, copies the CUDA runtime DLLs beside
  the server, and runs lightweight version/device checks.

.PARAMETER RepoRoot
  Repository root. Defaults to the directory containing this script.

.PARAMETER VsPath
  Visual Studio installation directory. By default vswhere is used, with a
  fallback to the standard Visual Studio 2022 Build Tools / Community /
  Professional / Enterprise locations.

.PARAMETER CudaHome
  CUDA Toolkit directory containing bin\nvcc.exe. Defaults to CUDA_PATH, then
  the newest installation under Program Files\NVIDIA GPU Computing Toolkit\CUDA.

.PARAMETER BuildDir
  Build directory. Defaults to build-win under the repository root.

.PARAMETER Jobs
  Build parallelism. Defaults to min(12, logical processor count).

.PARAMETER SkipTests
  Skip the GPU test binaries (test-smallops, test-tree, test-tree-sampling,
  test-tree-real and test-int4).

.PARAMETER SkipVerify
  Skip the final llama-server --version and --list-devices checks.

.EXAMPLE
  .\build-win.ps1

.EXAMPLE
  .\build-win.ps1 -CudaHome 'C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v13.5' -Jobs 8
#>
[CmdletBinding()]
param(
    [string]$RepoRoot = '',
    [string]$VsPath = '',
    [string]$CudaHome = '',
    [string]$BuildDir = '',
    [int]$Jobs = 0,
    [switch]$SkipTests,
    [switch]$SkipVerify
)

$ErrorActionPreference = 'Stop'

if (-not $RepoRoot) { $RepoRoot = $PSScriptRoot }
if (-not (Test-Path -LiteralPath $RepoRoot)) { throw "Repository root not found: $RepoRoot" }
$RepoRoot = (Resolve-Path -LiteralPath $RepoRoot).Path
$Source = Join-Path $RepoRoot 'llama.cpp'
if (-not (Test-Path -LiteralPath $Source)) {
    throw "llama.cpp not found at $Source. Prepare the sources first, for example from Git Bash: ./install.sh --prepare-only"
}

if (-not $BuildDir) {
    $BuildDir = Join-Path $RepoRoot 'build-win'
} elseif (-not [IO.Path]::IsPathRooted($BuildDir)) {
    $BuildDir = Join-Path $RepoRoot $BuildDir
}
if (-not $Jobs -or $Jobs -lt 1) {
    $Jobs = [Math]::Max(1, [Math]::Min(12, [Environment]::ProcessorCount))
}

New-Item -ItemType Directory -Force -Path $BuildDir | Out-Null
$BuildDir = (Resolve-Path -LiteralPath $BuildDir).Path
$LogFile = Join-Path $BuildDir ('build-win-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.log')

function Log([string]$Message) {
    $line = '[' + (Get-Date -Format 'yyyy-MM-dd HH:mm:ss') + '] ' + $Message
    Write-Host $line
    Add-Content -LiteralPath $LogFile -Value $line -Encoding ASCII
}

Log '=== glimmer-turbo-sm75 Windows build start ==='
Log "Repository=$RepoRoot  BuildDir=$BuildDir  Jobs=$Jobs"

# ---------------------------------------------------------------- toolchain
if (-not $VsPath) {
    $vswhere = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio\Installer\vswhere.exe'
    if (Test-Path -LiteralPath $vswhere) {
        $found = & $vswhere -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
        if ($LASTEXITCODE -eq 0 -and $found) {
            $VsPath = ([string]($found | Select-Object -First 1)).Trim()
        }
    }
}
if (-not $VsPath) {
    foreach ($edition in @('BuildTools', 'Community', 'Professional', 'Enterprise')) {
        $candidate = Join-Path ${env:ProgramFiles(x86)} ('Microsoft Visual Studio\2022\' + $edition)
        if (Test-Path -LiteralPath (Join-Path $candidate 'VC\Auxiliary\Build\vcvars64.bat')) {
            $VsPath = $candidate
            break
        }
    }
}
if (-not $VsPath -or -not (Test-Path -LiteralPath (Join-Path $VsPath 'VC\Auxiliary\Build\vcvars64.bat'))) {
    throw 'Visual Studio 2022 C++ build tools were not found. Pass -VsPath or install the Desktop development with C++ workload.'
}
$VsPath = (Resolve-Path -LiteralPath $VsPath).Path
$vcvars = Join-Path $VsPath 'VC\Auxiliary\Build\vcvars64.bat'
$cmake = Join-Path $VsPath 'Common7\IDE\CommonExtensions\Microsoft\CMake\CMake\bin\cmake.exe'
$ninja = Join-Path $VsPath 'Common7\IDE\CommonExtensions\Microsoft\CMake\Ninja\ninja.exe'
if (-not (Test-Path -LiteralPath $cmake)) {
    $cmd = Get-Command cmake.exe -ErrorAction SilentlyContinue
    if ($cmd) { $cmake = $cmd.Source }
}
if (-not (Test-Path -LiteralPath $ninja)) {
    $cmd = Get-Command ninja.exe -ErrorAction SilentlyContinue
    if ($cmd) { $ninja = $cmd.Source }
}
if (-not (Test-Path -LiteralPath $cmake)) { throw "cmake.exe not found under Visual Studio or on PATH." }
if (-not (Test-Path -LiteralPath $ninja)) { throw "ninja.exe not found under Visual Studio or on PATH." }
$cmake = (Resolve-Path -LiteralPath $cmake).Path
$ninja = (Resolve-Path -LiteralPath $ninja).Path

if (-not $CudaHome -and $env:CUDA_PATH) {
    if (Test-Path -LiteralPath (Join-Path $env:CUDA_PATH 'bin\nvcc.exe')) {
        $CudaHome = $env:CUDA_PATH
    }
}
if (-not $CudaHome) {
    $root = Join-Path $env:ProgramFiles 'NVIDIA GPU Computing Toolkit\CUDA'
    if (Test-Path -LiteralPath $root) {
        $candidate = Get-ChildItem -LiteralPath $root -Directory |
            Sort-Object Name -Descending |
            ForEach-Object { $_.FullName } |
            Where-Object { Test-Path -LiteralPath (Join-Path $_ 'bin\nvcc.exe') } |
            Select-Object -First 1
        if ($candidate) { $CudaHome = $candidate }
    }
}
if (-not $CudaHome -or -not (Test-Path -LiteralPath (Join-Path $CudaHome 'bin\nvcc.exe'))) {
    throw 'CUDA Toolkit with bin\nvcc.exe was not found. Pass -CudaHome or set CUDA_PATH.'
}
$CudaHome = (Resolve-Path -LiteralPath $CudaHome).Path
$nvcc = Join-Path $CudaHome 'bin\nvcc.exe'

$msvcDir = Get-ChildItem -LiteralPath (Join-Path $VsPath 'VC\Tools\MSVC') -Directory |
    Sort-Object { try { [version]$_.Name } catch { [version]'0.0' } } -Descending |
    ForEach-Object { $_.FullName } |
    Select-Object -First 1
if (-not $msvcDir) { throw "MSVC toolset directory not found under $VsPath" }
$clDir = Join-Path $msvcDir 'bin\Hostx64\x64'
Log "Visual Studio=$VsPath"
Log "MSVC=$msvcDir"
Log "CUDA=$CudaHome"

$gpuCodes = & $nvcc --list-gpu-code
if (($gpuCodes | ForEach-Object { ([string]$_).Trim() }) -notcontains 'sm_75') {
    throw 'nvcc does not list sm_75 support.'
}
Log 'nvcc sm_75 support confirmed'

# ---------------------------------------------------------------- source check
$portFile = Join-Path $Source '.sm75-port'
if (-not (Test-Path -LiteralPath $portFile)) {
    throw "llama.cpp\.sm75-port missing. Prepare the sources first, for example from Git Bash: ./install.sh --prepare-only"
}
$upstreamSha = Join-Path $RepoRoot 'upstream.sha256'
$sm75Patch = Join-Path $RepoRoot 'patches\sm75.patch'
if (-not (Test-Path -LiteralPath $upstreamSha) -or -not (Test-Path -LiteralPath $sm75Patch)) {
    throw 'upstream.sha256 or patches\sm75.patch is missing.'
}
[byte[]]$digestBytes = [IO.File]::ReadAllBytes($upstreamSha) + [IO.File]::ReadAllBytes($sm75Patch)
$sha256 = [Security.Cryptography.SHA256]::Create()
try {
    $digest = -join ($sha256.ComputeHash($digestBytes) | ForEach-Object { $_.ToString('x2') })
} finally {
    $sha256.Dispose()
}
$portDigest = (Get-Content -LiteralPath $portFile -Raw).Trim()
if ($portDigest -ne $digest) {
    throw "Patch digest mismatch: .sm75-port=$portDigest computed=$digest. Prepare a fresh checkout."
}
Log "Patch digest verified: $digest"

$mustExist = @(
    'ggml\src\ggml-cuda\glimmer-tiled.cuh',
    'ggml\src\ggml-cuda\glimmer-prefill.cuh',
    'ggml\src\ggml-cuda\glimmer-copy.cuh',
    'src\llama-q4u.h',
    'common\spec-tree.cpp'
)
foreach ($relative in $mustExist) {
    $path = Join-Path $Source $relative
    if (-not (Test-Path -LiteralPath $path)) { throw "Patched source file missing: $path" }
}
Log 'Patched source tree looks complete'

# ---------------------------------------------------------------- MSVC test patch
$testPatch = Join-Path $RepoRoot 'patches\msvc-tests.patch'
if (-not (Test-Path -LiteralPath $testPatch)) {
    throw "Missing MSVC test patch: $testPatch"
}
$git = 'git'
$previousEap = $ErrorActionPreference
$ErrorActionPreference = 'Continue'
try {
    & $git -C $Source apply --reverse --check $testPatch 2>$null | Out-Null
    $alreadyApplied = ($LASTEXITCODE -eq 0)
} finally {
    $ErrorActionPreference = $previousEap
}
if ($alreadyApplied) {
    Log 'MSVC test patch already applied'
} else {
    & $git -C $Source apply --check $testPatch
    if ($LASTEXITCODE -ne 0) {
        throw 'patches\msvc-tests.patch does not apply cleanly to llama.cpp. Use the pinned llama.cpp commit.'
    }
    & $git -C $Source apply --whitespace=nowarn $testPatch
    if ($LASTEXITCODE -ne 0) { throw 'Failed to apply patches\msvc-tests.patch' }
    Log 'Applied patches\msvc-tests.patch to llama.cpp'
}

# ---------------------------------------------------------------- MSVC environment
$envBat = Join-Path $BuildDir '_msvc-env.bat'
$envBatBody = @(
    '@echo off',
    ('call "' + $vcvars + '"'),
    ('set "CUDA_PATH=' + $CudaHome + '"'),
    ('set "CUDA_HOME=' + $CudaHome + '"'),
    ('set "PATH=' + (Join-Path $CudaHome 'bin') + ';' + (Split-Path -Parent $cmake) + ';' + (Split-Path -Parent $ninja) + ';%PATH%"'),
    'set'
)
Set-Content -LiteralPath $envBat -Value $envBatBody -Encoding ASCII
$envDump = & cmd.exe /d /c ('"' + $envBat + '"')
foreach ($line in $envDump) {
    if ($line -match '^([^=]+)=(.*)$') {
        Set-Item -LiteralPath ('Env:' + $Matches[1]) -Value $Matches[2]
    }
}
if (-not (Get-Command cl.exe -ErrorAction SilentlyContinue)) {
    throw 'cl.exe is not available after importing the Visual Studio environment.'
}
Log 'MSVC environment imported (cl.exe available)'

# ---------------------------------------------------------------- configure
$cmakeArgs = @(
    '-S', $Source,
    '-B', $BuildDir,
    '-G', 'Ninja',
    '-DCMAKE_BUILD_TYPE=Release',
    '-DGGML_CUDA=ON',
    '-DCMAKE_CUDA_ARCHITECTURES=75-real',
    ('-DCMAKE_CUDA_COMPILER=' + $nvcc),
    '-DGGML_NATIVE=OFF',
    '-DGGML_AVX512=OFF',
    '-DGGML_AVX512_VBMI=OFF',
    '-DGGML_AVX512_VNNI=OFF',
    '-DGGML_AVX512_BF16=OFF',
    '-DGGML_AVX_VNNI=OFF',
    '-DLLAMA_BUILD_TESTS=ON',
    '-DLLAMA_BUILD_EXAMPLES=OFF',
    '-DLLAMA_BUILD_UI=OFF',
    '-DLLAMA_USE_PREBUILT_UI=OFF',
    '-DLLAMA_BUILD_SERVER=ON',
    '-DLLAMA_OPENSSL=OFF',
    '-DGGML_CUDA_FA_ALL_QUANTS=OFF'
)
Log 'Configuring CMake (Ninja, Release, CMAKE_CUDA_ARCHITECTURES=75-real)...'
& $cmake @cmakeArgs 2>&1 | Tee-Object -FilePath $LogFile -Append
$rc = $LASTEXITCODE
if ($rc -ne 0) {
    Log "Configure with 75-real failed (exit $rc); retrying with plain 75"
    $cmakeArgs = $cmakeArgs -replace '75-real', '75'
    & $cmake @cmakeArgs 2>&1 | Tee-Object -FilePath $LogFile -Append
    $rc = $LASTEXITCODE
    if ($rc -ne 0) { throw "CMake configure failed (exit $rc)" }
    Log 'Configure succeeded with CMAKE_CUDA_ARCHITECTURES=75 (no -real suffix)'
} else {
    Log 'Configure succeeded with CMAKE_CUDA_ARCHITECTURES=75-real'
}

# ---------------------------------------------------------------- build server
Log "Building llama-server (-j $Jobs)..."
& $cmake --build $BuildDir --target llama-server -j $Jobs 2>&1 | Tee-Object -FilePath $LogFile -Append
if ($LASTEXITCODE -ne 0) { throw "llama-server build failed (exit $LASTEXITCODE)" }
$exe = Join-Path $BuildDir 'bin\llama-server.exe'
if (-not (Test-Path -LiteralPath $exe)) {
    $fallback = Join-Path $BuildDir 'llama-server.exe'
    if (Test-Path -LiteralPath $fallback) { $exe = $fallback } else { throw "llama-server.exe not found under $BuildDir" }
}
Log "llama-server built: $exe"

# ---------------------------------------------------------------- tests
if (-not $SkipTests) {
    Log 'Building test targets...'
    & $cmake --build $BuildDir --target test-smallops test-tree test-tree-sampling test-tree-real -j $Jobs 2>&1 | Tee-Object -FilePath $LogFile -Append
    if ($LASTEXITCODE -ne 0) { throw "GPU test targets failed to build (exit $LASTEXITCODE). Pass -SkipTests to build only the server." }
    Log 'GPU test targets built'

    Log 'Building test-int4.exe via nvcc...'
    $int4Src = Join-Path $RepoRoot 'tests\test-int4.cu'
    if (-not (Test-Path -LiteralPath $int4Src)) {
        $int4Src = Join-Path $Source 'tests\test-int4.cu'
    }
    if (-not (Test-Path -LiteralPath $int4Src)) { throw 'test-int4.cu not found.' }
    $int4Out = Join-Path $BuildDir 'test-int4.exe'
    $nvccArgs = @(
        '-O3', '-std=c++17', '-arch=sm_75',
        ('-ccbin=' + $clDir),
        '--use_fast_math',
        ('-I' + (Join-Path $Source 'ggml\src\ggml-cuda')),
        ('-I' + (Join-Path $Source 'src')),
        ('-I' + (Join-Path $Source 'ggml\include')),
        $int4Src, '-o', $int4Out
    )
    & $nvcc @nvccArgs 2>&1 | Tee-Object -FilePath $LogFile -Append
    if ($LASTEXITCODE -ne 0) { throw "test-int4.exe build failed (exit $LASTEXITCODE)" }
    Log "test-int4.exe built: $int4Out"
}

# ---------------------------------------------------------------- CUDA DLLs
$binDir = Split-Path -Parent $exe
$dllDir = Join-Path $CudaHome 'bin\x64'
if (-not (Test-Path -LiteralPath $dllDir)) { $dllDir = Join-Path $CudaHome 'bin' }
$copied = @()
foreach ($pattern in @('cublas64_*.dll', 'cublasLt64_*.dll', 'cudart64_*.dll')) {
    Get-ChildItem -LiteralPath $dllDir -Filter $pattern -File -ErrorAction SilentlyContinue | ForEach-Object {
        Copy-Item -LiteralPath $_.FullName -Destination (Join-Path $binDir $_.Name) -Force
        $copied += $_.Name
    }
}
Log ('Copied CUDA runtime DLLs to ' + $binDir + ': ' + ($copied -join ', '))

# ---------------------------------------------------------------- verify
if (-not $SkipVerify) {
    Log 'Running llama-server.exe --version'
    & $exe --version 2>&1 | Tee-Object -FilePath $LogFile -Append
    if ($LASTEXITCODE -ne 0) { throw "llama-server.exe --version failed (exit $LASTEXITCODE)" }
    Log 'Running llama-server.exe --list-devices'
    & $exe --list-devices 2>&1 | Tee-Object -FilePath $LogFile -Append
    if ($LASTEXITCODE -ne 0) { throw "llama-server.exe --list-devices failed (exit $LASTEXITCODE)" }
}

$fi = Get-Item -LiteralPath $exe
$exeSha = (Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash.ToLowerInvariant()
Log '=== build summary ==='
Log "exe        : $exe"
Log "size bytes : $($fi.Length)"
Log "sha256     : $exeSha"
Log "log        : $LogFile"
Log '=== done ==='
