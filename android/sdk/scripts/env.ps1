$sdkRoot=Split-Path -Parent $PSScriptRoot
if(!$env:ANDROID_NDK_HOME){ throw 'Set ANDROID_NDK_HOME to the NDK root.' }
$toolchain=Join-Path $env:ANDROID_NDK_HOME 'build\cmake\android.toolchain.cmake'
if(!(Test-Path -LiteralPath $toolchain)){throw 'Invalid NDK path'}
$env:Path="$env:ANDROID_NDK_HOME\toolchains\llvm\prebuilt\windows-x86_64\bin;$env:ANDROID_NDK_HOME\shader-tools\windows-x86_64;$env:Path"
New-Item -ItemType Directory -Force -Path "$sdkRoot\logs" | Out-Null
$dest=Join-Path $sdkRoot 'out'
function Invoke-FxTool {
    $exe=$args[0]
    $params=@($args | Select-Object -Skip 1)
    & $exe @params
    if($LASTEXITCODE -ne 0){throw "$exe failed ($LASTEXITCODE)"}
}
function Build-FxNative([string]$Source,[string]$Build,[string]$Abi,[string[]]$Extra) {
    Invoke-FxTool cmake.exe -S $Source -B $Build -G Ninja "-DCMAKE_TOOLCHAIN_FILE=$toolchain" "-DANDROID_ABI=$Abi" '-DANDROID_PLATFORM=android-29' '-DANDROID_STL=c++_static' '-DCMAKE_BUILD_TYPE=Release' @Extra
    Invoke-FxTool cmake.exe --build $Build --parallel 3
}
