<#
.SYNOPSIS
    Create a new Python repository from brianbaquiran/python-project-template.
.EXAMPLE
    .\scripts\new-python-repo.ps1 -Name my-new-project -Visibility public
#>
param(
    [Parameter(Mandatory = $true)]
    [string]$Name,

    [ValidateSet("public", "private")]
    [string]$Visibility = "public",

    [string]$ParentDir = "C:\Users\Brian Baquiran\Code"
)

$ErrorActionPreference = "Stop"
$targetDir = Join-Path $ParentDir $Name
$pkgName = ($Name -replace "-", "_").ToLowerInvariant()
$year = (Get-Date).Year

if (Test-Path $targetDir) {
    throw "Target directory already exists: $targetDir"
}

Set-Location $ParentDir
$visFlag = if ($Visibility -eq "public") { "--public" } else { "--private" }
gh repo create $Name $visFlag --template brianbaquiran/python-project-template --clone

Set-Location $targetDir

# Replace placeholders in README.md, pyproject.toml, LICENSE, tests/test_smoke.py
foreach ($file in @("README.md", "pyproject.toml", "LICENSE", "tests/test_smoke.py")) {
    if (Test-Path $file) {
        $content = Get-Content $file -Raw
        $content = $content -replace "<REPO_NAME>", $Name
        $content = $content -replace "package_name", $pkgName
        $content = $content -replace "Copyright \(c\) \d{4}", "Copyright (c) $year"
        Set-Content -Path $file -Value $content -NoNewline
    }
}

if ((Test-Path "src\package_name") -and ($pkgName -ne "package_name")) {
    Rename-Item -Path "src\package_name" -NewName $pkgName
}

if (Get-Command uv -ErrorAction SilentlyContinue) {
    uv sync
    uv run pre-commit install
} elseif (Get-Command pre-commit -ErrorAction SilentlyContinue) {
    pre-commit install
}

Write-Host "Initialized $Name at $targetDir (package: $pkgName)"
