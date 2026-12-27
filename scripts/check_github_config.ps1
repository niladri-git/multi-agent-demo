Write-Host ""
Write-Host "================================"
Write-Host "     GITHUB CONFIGURATION"
Write-Host "================================"

Write-Host "Owner      : $env:GITHUB_OWNER"
Write-Host "Repository : $env:GITHUB_REPO"
Write-Host "Branch     : $env:GITHUB_BRANCH"

if ($env:GITHUB_PERSONAL_ACCESS_TOKEN) {
    Write-Host "GitHub Token: Configured"
}
else {
    Write-Host "GitHub Token: Missing"
}

Write-Host "================================"
