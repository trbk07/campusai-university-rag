$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath 'D:\Project\.local_artifacts\uet-clean-install-20261129\source'
$archive = 'releases/uet/reviewed-index-20261129.zip'
$manifest = Get-Content 'releases/uet/reviewed-index-20261129.manifest.json' -Raw | ConvertFrom-Json
$indexDir = 'data/uet/index-release-reviewed-final-20261129'
if (Test-Path -LiteralPath $indexDir) { throw 'Keep the existing index; choose a new empty destination.' }
if ((Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash.ToLowerInvariant() -ne $manifest.archive_sha256) {
    throw 'Index archive checksum mismatch.'
}
Expand-Archive -LiteralPath $archive -DestinationPath $indexDir
foreach ($file in $manifest.files_sha256.PSObject.Properties) {
    $actual = (Get-FileHash -LiteralPath (Join-Path $indexDir $file.Name) -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($actual -ne $file.Value) { throw "Index file checksum mismatch: $($file.Name)" }
}
