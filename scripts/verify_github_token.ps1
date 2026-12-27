Write-Host ""
Write-Host "======================================"
Write-Host "       GITHUB TOKEN VALIDATION"
Write-Host "======================================"

# Check environment variables
if (-not $env:GITHUB_PERSONAL_ACCESS_TOKEN) {
    Write-Host "ERROR: GitHub token is missing."
    exit 1
}

if (-not $env:GITHUB_OWNER -or -not $env:GITHUB_REPO) {
    Write-Host "ERROR: GitHub owner or repository is missing."
    exit 1
}

# Prepare API headers
$headers = @{
    Authorization = "Bearer $env:GITHUB_PERSONAL_ACCESS_TOKEN"
    Accept = "application/vnd.github+json"
    "X-GitHub-Api-Version" = "2022-11-28"
    "User-Agent" = "multi-agent-demo"
}

# Test 1: Validate token
Write-Host "`nTest 1: Validating GitHub token..."

try {
    $user = Invoke-RestMethod `
        -Uri "https://api.github.com/user" `
        -Headers $headers `
        -Method Get

    Write-Host "SUCCESS: Token is valid."
    Write-Host "GitHub Account: $($user.login)"
}
catch {
    Write-Host "FAILED: Token validation failed."
    Write-Host $_.Exception.Message
    exit 1
}

# Test 2: Verify repository access
Write-Host "`nTest 2: Checking repository access..."

$repoUrl = "https://api.github.com/repos/$env:GITHUB_OWNER/$env:GITHUB_REPO"

try {
    $repo = Invoke-RestMethod `
        -Uri $repoUrl `
        -Headers $headers `
        -Method Get

    Write-Host "SUCCESS: Repository is accessible."
    Write-Host "Repository: $($repo.full_name)"

    # Test 3: Check reported repository permissions
    Write-Host "`nTest 3: Checking repository permissions..."

    if ($repo.permissions) {
        Write-Host "Read Permission : $($repo.permissions.pull)"
        Write-Host "Write Permission: $($repo.permissions.push)"

        if ($repo.permissions.push -eq $true) {
            Write-Host "SUCCESS: GitHub reports push permission."
        }
        else {
            Write-Host "WARNING: Push permission is not confirmed."
        }
    }
    else {
        Write-Host "Repository permissions were not returned by GitHub."
        Write-Host "Write access is not yet confirmed."
    }
}
catch {
    Write-Host "FAILED: Repository access check failed."
    Write-Host $_.Exception.Message
    exit 1
}

Write-Host "`n======================================"
Write-Host "       VALIDATION COMPLETED"
Write-Host "======================================"
