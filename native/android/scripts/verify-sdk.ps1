param([string]$RefinedDir)
$ErrorActionPreference='Stop'
. "$PSScriptRoot\env.ps1" -RefinedDir $RefinedDir
$names=@(Get-Content "$sdkRoot\platform\exports.map" | Where-Object { $_ -match '^  fx\w+;' } | ForEach-Object {$_.Trim().TrimEnd(';')} | Sort-Object)
if($names.Count -ne 16){throw 'ABI V2 entry point list changed'}
$report=foreach ($abi in 'arm64-v8a','x86_64') {
    $lib="$dest\jniLibs\$abi\libfrayxel_vk.so"
    $arch=if($abi -eq 'arm64-v8a'){'AArch64'}else{'X86-64'}
    $elf=Invoke-FxTool llvm-readelf.exe -h -l -d -W $lib
    $loads=@($elf -match '^\s*LOAD\s+')
    if(!($elf -match "Machine:.*$arch") -or !($elf -match 'Class:\s+ELF64') -or !($elf -match 'Type:\s+DYN')){throw "Invalid ELF $abi"}
    if(!$loads.Count -or ($loads | Where-Object {$_ -notmatch '0x4000\s*$'})){throw "Alignment $abi"}
    if(!($elf -match 'SONAME.*\[libfrayxel_vk.so\]') -or !($elf -match 'NEEDED.*libvulkan.so')){throw "SONAME/loader $abi"}
    $needs=@(($elf -match 'NEEDED') | ForEach-Object {($_ -split '\[')[1].TrimEnd(']')})
    if($needs | Where-Object {$_ -notin 'libvulkan.so','libc.so','libdl.so','libm.so','liblog.so','libandroid.so'}){throw "Unexpected dependencies: $needs"}
    $symbols=@(Invoke-FxTool llvm-nm.exe -D --defined-only $lib | ForEach-Object {($_.Trim() -split '\s+')[-1]} | Sort-Object)
    if(Compare-Object $names $symbols){throw "ABI mismatch $abi"}
    foreach($program in @("tests-$abi\fx_realtime","tests-$abi\fx_abi","sample-$abi\fx_pair")){
        $bin=Invoke-FxTool llvm-readelf.exe -d -W "$workRoot\build\$program"
        if(!($bin -match 'NEEDED.*libfrayxel_vk.so')){throw "Missing dynamic dependency $program"}
    }
    [pscustomobject]@{abi=$abi;bytes=(Get-Item $lib).Length;exports=$symbols.Count;alignment='16KiB';dependencies=$needs -join ',';sha256=(Get-FileHash $lib).Hash}
}
$report | Export-Csv -NoTypeInformation -Encoding UTF8 "$workRoot\logs\elf.csv"
$report | Format-List
$expected=@{}
$manifest=if($RefinedDir){'kernels-refined.csv'}else{'kernels.csv'}
$count=if($RefinedDir){67}else{45}
foreach($item in Import-Csv "$PSScriptRoot\$manifest"){
    if($expected.ContainsKey($item.Name)){throw "Duplicate kernel $($item.Name)"}
    $expected[$item.Name]=$item.Hash
}
$all=@(Get-ChildItem "$workRoot\build\shaders\*.spv" -File)
if($expected.Count -ne $count -or $all.Count -ne $expected.Count){throw 'Kernel set incomplete'}
$spv=foreach($f in $all){
    Invoke-FxTool spirv-val.exe --target-env vulkan1.1 $f.FullName
    $hash=(Get-FileHash $f.FullName).Hash
    if($expected[$f.Name] -ne $hash){throw "Kernel differs from validated Android candidate: $($f.Name)"}
    [pscustomobject]@{kernel=$f.Name;sha256=$hash}
}
$spv | Export-Csv -NoTypeInformation -Encoding UTF8 "$workRoot\logs\shaders.csv"
"$count SPIR-V modules passed validation and Android candidate hash checks."
