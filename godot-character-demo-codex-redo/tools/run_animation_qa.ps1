param(
    [string]$VisualReport = ""
)

$ErrorActionPreference = "Stop"
$project = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$godot = "D:\Tools\Godot\Godot_v4.6.3-stable_win64_console.exe"

if (-not (Test-Path -LiteralPath $godot)) {
    throw "Godot console executable not found: $godot"
}

function Invoke-Godot {
    param(
        [string[]]$Arguments,
        [string]$Label
    )
    & $godot @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "$Label failed with exit code $LASTEXITCODE"
    }
}

Push-Location $project
try {
    $parseScripts = @(
        "res://scripts/character_rig.gd",
        "res://scripts/canonical_pose.gd",
        "res://scripts/pose_geometry_analyzer.gd",
        "res://scripts/reference_pose_library.gd",
        "res://scripts/reference_pose_comparator.gd",
        "res://scripts/source_orientation.gd",
        "res://scripts/animation_qa_runner.gd",
        "res://scripts/visual_report_validator.gd"
    )
    foreach ($script in $parseScripts) {
        Invoke-Godot @("--headless", "--path", ".", "--check-only", "--script", $script) "Parse $script"
    }

    & node ".\tools\test_source_facing_inference.js"
    if ($LASTEXITCODE -ne 0) {
        throw "Source facing inference tests failed"
    }
    & python ".\tools\test_character_parts_orientation.py"
    if ($LASTEXITCODE -ne 0) {
        throw "Character source normalization tests failed"
    }

    $orientationPath = Join-Path $project "assets\source_orientation.json"
    $orientationCheckPath = Join-Path $project "qa\source_orientation.qa.json"
    $orientation = Get-Content -Raw $orientationPath | ConvertFrom-Json
    & node ".\tools\detect_source_orientation.js" `
        --image ".\assets\character_source.jpg" `
        --output $orientationCheckPath `
        --minimum-confidence ([string]$orientation.minimum_confidence)
    $orientationExit = $LASTEXITCODE
    $detectedOrientation = Get-Content -Raw $orientationCheckPath | ConvertFrom-Json
    if ($orientationExit -eq 0) {
        if ($detectedOrientation.facing -ne $orientation.facing) {
            throw "SOURCE_ORIENTATION_MISMATCH: configured=$($orientation.facing) detected=$($detectedOrientation.facing)"
        }
    }
    elseif ($orientationExit -eq 2) {
        if ($orientation.method -notin @("visual_agent", "user_confirmed_visual")) {
            throw "SOURCE_ORIENTATION_UNRESOLVED: detector confidence is too low and no visual confirmation exists"
        }
    }
    else {
        throw "Source orientation detector failed with exit code $orientationExit"
    }

    $testResults = @()
    foreach ($test in Get-ChildItem "tests" -Filter "test_*.gd" | Sort-Object Name) {
        & $godot --headless --path . --script ("res://tests/" + $test.Name)
        $testResults += [pscustomobject]@{
            Test = $test.Name
            ExitCode = $LASTEXITCODE
        }
        if ($LASTEXITCODE -ne 0) {
            throw "Test failed: $($test.Name)"
        }
    }

    Get-CimInstance Win32_Process |
        Where-Object {
            $_.Name -like "Godot*" -and
            $_.CommandLine -and
            $_.CommandLine.Contains($project)
        } |
        ForEach-Object {
            Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue
        }

    Invoke-Godot @("--path", ".", "--script", "res://scripts/animation_qa_runner.gd") "QA capture"

    $manifestPath = Join-Path $project "qa\latest\manifest.json"
    $geometryPath = Join-Path $project "qa\latest\geometry_report.json"
    $referencePath = Join-Path $project "qa\latest\reference_report.json"
    $packetPath = Join-Path $project "qa\latest\visual_review_packet.json"
    $manifest = Get-Content -Raw $manifestPath | ConvertFrom-Json
    $geometry = Get-Content -Raw $geometryPath | ConvertFrom-Json
    $reference = Get-Content -Raw $referencePath | ConvertFrom-Json

    foreach ($property in $manifest.source_hashes.PSObject.Properties) {
        $sourcePath = Join-Path $project ($property.Name -replace "^res://", "")
        $actualHash = (Get-FileHash -Algorithm SHA256 -LiteralPath $sourcePath).Hash.ToLowerInvariant()
        if ($actualHash -ne [string]$property.Value) {
            throw "STALE_CAPTURE: source hash changed for $($property.Name)"
        }
        $sourceUnix = [DateTimeOffset](Get-Item -LiteralPath $sourcePath).LastWriteTimeUtc
        if ($sourceUnix.ToUnixTimeSeconds() -gt [int64][math]::Floor($manifest.captured_at_unix)) {
            throw "STALE_CAPTURE: capture predates $($property.Name)"
        }
    }

    if ($geometry.status -ne "pass") {
        throw "GEOMETRY_GATE_FAILED: $($geometry.findings.Count) findings"
    }
    if ($reference.status -ne "pass") {
        throw "REFERENCE_GATE_FAILED: $($reference.findings.Count) findings"
    }

    if ([string]::IsNullOrWhiteSpace($VisualReport)) {
        [pscustomobject]@{
            status = "visual_review_required"
            code = "VISUAL_REVIEW_REQUIRED"
            tests = $testResults.Count
            samples = $geometry.sample_count
            reference_samples = $reference.sample_count
            packet = $packetPath
        } | ConvertTo-Json
        exit 3
    }

    $reportPath = (Resolve-Path -LiteralPath $VisualReport).Path
    Invoke-Godot @(
        "--headless", "--path", ".",
        "--script", "res://scripts/validate_visual_report.gd",
        "--", "--report", $reportPath, "--packet", $packetPath
    ) "Visual review"

    Copy-Item -LiteralPath $reportPath -Destination (Join-Path $project "qa\latest\visual_report.json") -Force
    [pscustomobject]@{
        status = "pass"
        tests = $testResults.Count
        samples = $geometry.sample_count
        source_fingerprint = $manifest.source_fingerprint
        geometry = "pass"
        reference = "pass"
        visual_review = "pass"
    } | ConvertTo-Json
}
finally {
    Pop-Location
}
