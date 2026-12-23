# Run after a Release build. Pass Vulkan paths only if the SDK isn't discoverable.
param(
    [Parameter(Mandatory)][string]$Build,
    [string]$VulkanInclude,
    [string]$VulkanLibrary,
    [string[]]$Backends = @('D3D11','D3D12','Vulkan')
)
$ErrorActionPreference = 'Stop'
$Build = (Resolve-Path -LiteralPath $Build).Path
$stage = Join-Path $Build ("sdk validation " + [guid]::NewGuid().ToString("N"))
function Invoke-FrayxelCmake {
    & cmake @args
    if ($LASTEXITCODE) { throw "CMake failed with $LASTEXITCODE" }
}
function Test-FrayxelSample([string]$Exe, [int]$Expected) {
    $lines = @(& $Exe)
    if ($LASTEXITCODE -or $lines[-1] -ne "generated total: $Expected") { throw "Sample failed: $Exe" }
    $originals = @($lines | Where-Object { $_ -like 'original *' })
    if (($originals -join ',') -ne ((1..9 | ForEach-Object { "original $_" }) -join ',')) {
        throw "Original order mismatch"
    }
    if ($Expected) {
        $expectedLines = @('original 1','generated 1->2 at 1/2','original 2',
            'generated 2->3 at 0.18','generated 2->3 at 0.47','generated 2->3 at 0.76','original 3',
            'original 4','generated 4->5 at 1/3','generated 4->5 at 2/3','original 5','original 6',
            'generated 6->7 at 1/2','original 7',
            'generated 7->8 at 1/5','generated 7->8 at 2/5','generated 7->8 at 3/5','generated 7->8 at 4/5','original 8',
            'generated 8->9 at 1/6','generated 8->9 at 2/6','generated 8->9 at 3/6','generated 8->9 at 4/6',
            'generated 8->9 at 5/6','original 9','generated total: 16')
        if (($lines -join ',') -ne ($expectedLines -join ',')) { throw "Output order mismatch" }
    }
}
foreach ($backend in $Backends) {
    $prefix = Join-Path $stage $backend
    Invoke-FrayxelCmake --install $Build --prefix $prefix --config Release --component $backend
    $manifest = Get-Content -LiteralPath "$prefix/manifest.json" -Raw | ConvertFrom-Json
    if (($manifest.backends -join ',') -ne $backend) { throw "Incorrect components" }
    foreach ($file in $manifest.sha256.PSObject.Properties) {
        if ((Get-FileHash -LiteralPath (Join-Path $prefix $file.Name)).Hash -ne $file.Value) { throw $file.Name }
    }
    $options = @()
    $source = "$prefix/samples/realtime_d3d11"
    if ($backend -ne 'D3D11') {
        $source = "$prefix/samples/realtime_native"
        $options += "-DFRAYXEL_BACKEND=$backend"
    }
    if ($backend -eq 'Vulkan') {
        if ($VulkanInclude) { $options += "-DVulkan_INCLUDE_DIR=$VulkanInclude" }
        if ($VulkanLibrary) { $options += "-DVulkan_LIBRARY=$VulkanLibrary" }
    }
    foreach ($dynamic in 'ON','OFF') {
        $out = Join-Path $stage "sample-$backend-$dynamic"
        Invoke-FrayxelCmake -S $source -B $out -A x64 "-DCMAKE_PREFIX_PATH=$prefix" "-DFRAYXEL_DYNAMIC=$dynamic" @options
        Invoke-FrayxelCmake --build $out --config Release
        Test-FrayxelSample "$out/Release/realtime.exe" 16
        if ($dynamic -eq 'ON') {
            $fallback = Join-Path $out 'no dll'
            New-Item -ItemType Directory -Path $fallback | Out-Null
            Copy-Item -LiteralPath "$out/Release/realtime.exe" -Destination $fallback
            Test-FrayxelSample "$fallback/realtime.exe" 0
        }
    }
    Write-Output "PASS $backend"
}
