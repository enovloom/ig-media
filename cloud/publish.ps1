# Runs on GitHub Actions (PowerShell 7). Publishes approved posts when they are due,
# and records the result in queue/state.json. The workflow commits that file back to the repo.
# Posts come from two places: queue/ (synced from the owner's PC, videos in media/) and
# auto/queue/ (made by the daily planning loop, videos in auto/media/). Ids listed in
# auto/hold.json are skipped. With AUTOPOST_DRY_RUN set, it only lists what it would do.
# Secret: IG_PAGE_TOKEN (Facebook Page token linked to the Instagram account).
$ErrorActionPreference = 'Stop'
$dry = [bool]$env:AUTOPOST_DRY_RUN
$repo  = Split-Path $PSScriptRoot -Parent
$remoteLedger = -not $dry -and $env:GITHUB_ACTIONS -eq 'true'
if ($remoteLedger) {
  . (Join-Path $PSScriptRoot 'publication-ledger.ps1')
  Sync-PublicationLedger
}
$cfg   = Get-Content (Join-Path $PSScriptRoot 'config.json') -Raw | ConvertFrom-Json
$api   = "https://graph.facebook.com/$($cfg.apiVersion)"
$token = $env:IG_PAGE_TOKEN
if (-not $token -and -not $dry) { throw 'IG_PAGE_TOKEN secret is not set' }
$headers = @{ Authorization = "Bearer $token" }
$queue = Join-Path $repo 'queue'
$stateFile = Join-Path $queue 'state.json'
$state = if (Test-Path $stateFile) { Get-Content $stateFile -Raw | ConvertFrom-Json -AsHashtable } else { @{} }
$feedState = $state
$storyStateFile = Join-Path $repo 'auto/stories/state.json'
$storyState = if (Test-Path $storyStateFile) { Get-Content $storyStateFile -Raw | ConvertFrom-Json -AsHashtable } else { @{} }
$now = [DateTimeOffset]::UtcNow
$late = [TimeSpan]::FromHours([double]$cfg.lateLimitHours)
$settingsFile = Join-Path $repo 'brain/settings.json'
$policy = if (Test-Path $settingsFile) { Get-Content $settingsFile -Raw | ConvertFrom-Json } else { $null }
if ($policy.paused -eq $true) { Write-Host 'Posting paused in settings'; return }
if ($remoteLedger -and ($policy.paused -ne $false -or $policy.postsPerDay -notin @(1,2))) {
  throw 'Cannot verify publication settings'
}
$dailyCap = if ($policy.postsPerDay) { [int]$policy.postsPerDay } else { 4 }
$jst = [TimeSpan]::FromHours(9)
$today = $now.ToOffset($jst).ToString('yyyy-MM-dd')
function Published-Today($events) {
  $count = 0
  foreach ($event in $events.Values) {
    if ($event.status -eq 'publishing' -and $event.startedAt) {
      if (([DateTimeOffset]$event.startedAt).ToOffset($jst).ToString('yyyy-MM-dd') -eq $today) { $count++ }
    }
    if ($event.status -eq 'published') {
      if (-not $event.postedAt) { throw 'Published entry missing postedAt; daily limit cannot be verified' }
      $posted = [DateTimeOffset]$event.postedAt
      if ($posted.ToOffset($jst).ToString('yyyy-MM-dd') -eq $today) { $count++ }
    }
  }
  return $count
}

function Save-State {
  if ($item.Media -eq 'auto/stories/media') {
    New-Item -ItemType Directory -Force (Split-Path $storyStateFile) | Out-Null
    $storyState | ConvertTo-Json -Depth 8 | Set-Content $storyStateFile -Encoding utf8
  } else {
    $feedState | ConvertTo-Json -Depth 8 | Set-Content $stateFile -Encoding utf8
  }
}
function Log([string]$m) { Write-Host ("{0:yyyy-MM-dd HH:mm} {1}" -f [DateTimeOffset]::UtcNow.ToOffset([TimeSpan]::FromHours(9)), $m) }
function IG([string]$method, [string]$path, $body) {
  if ($method -eq 'GET') { return Invoke-RestMethod -Uri "$api/$path" -Headers $headers }
  Invoke-RestMethod -Method Post -Uri "$api/$path" -Headers $headers -ContentType 'application/json; charset=utf-8' -Body ($body | ConvertTo-Json -Compress)
}
function Wait-Ready([string]$id, [int]$maxSec) {
  $deadline = (Get-Date).AddSeconds($maxSec)
  while ($true) {
    $s = (IG GET "$($id)?fields=status_code").status_code
    if ($s -eq 'FINISHED') { return }
    if ($s -in @('ERROR', 'EXPIRED')) { throw "container $id $s" }
    if ((Get-Date) -gt $deadline) { throw "container $id still $s" }
    Start-Sleep -Seconds 15
  }
}
function Wait-Url([string]$url) {
  for ($i = 0; $i -lt 20; $i++) {
    try { if ((Invoke-WebRequest -Uri $url -Method Head -TimeoutSec 20 -SkipHttpErrorCheck).StatusCode -eq 200) { return } } catch {}
    Start-Sleep -Seconds 15
  }
  throw "media URL not reachable: $url"
}

if (-not $dry) {
  $me = IG GET "$($cfg.igUserId)?fields=username"
  if ($me.username -ne 'enovloom') { throw 'Unexpected Instagram account' }
  Log "account @$($me.username)"
}
if (-not (Test-Path $queue)) { New-Item -ItemType Directory $queue | Out-Null }
$failed = $false

$holdFile = Join-Path $repo 'auto/hold.json'
$hold = @(if (Test-Path $holdFile) { (Get-Content $holdFile -Raw | ConvertFrom-Json).hold })
$roots = @(
  @{ dir = $queue; media = 'media' },
  @{ dir = (Join-Path $repo 'auto/queue'); media = 'auto/media' },
  @{ dir = (Join-Path $repo 'auto/stories/queue'); media = 'auto/stories/media' }
)
$items = foreach ($r in $roots) {
  if (Test-Path $r.dir) { Get-ChildItem $r.dir -Directory | ForEach-Object { [pscustomobject]@{ Dir = $_; Media = $r.media } } }
}

foreach ($item in ($items | Sort-Object { $_.Dir.Name })) {
  $dir = $item.Dir
  $id = $dir.Name
  $state = if ($item.Media -eq 'auto/stories/media') { $storyState } else { $feedState }
  $postFile = Join-Path $dir.FullName 'post.json'
  if (-not (Test-Path $postFile)) { continue }
  if ($hold -contains $id) { if ($dry) { Log "$($id): held" }; continue }
  $p = Get-Content $postFile -Raw | ConvertFrom-Json
  if (-not $p.approved) { continue }
  # pwsh 7 turns ISO strings into DateTime while parsing JSON, so accept either form
  $at = if ($p.publishAt -is [datetime]) { [DateTimeOffset]$p.publishAt } else { [DateTimeOffset]::Parse([string]$p.publishAt) }
  $slot = $at.ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ')
  $today = [DateTimeOffset]::UtcNow.ToOffset($jst).ToString('yyyy-MM-dd')
  $e = $state[$id]
  if ($e -and $e.status -in @('published', 'publishing', 'missed', 'failed')) {
    if (-not ($e.status -eq 'missed' -and $e.scheduledFor -ne $slot)) { continue }
  }
  if ($e -and ($e.attempts -gt 0 -or $e.containerId -or $e.mediaId -or $e.error)) {
    Log "$($id): previous attempt needs review, no automatic retry"
    continue
  }
  if ($dry) { Log ("{0}: {1} at {2:yyyy-MM-dd HH:mm} JST from {3}" -f $id, $(if ($at -gt $now) { 'scheduled' } else { 'due now' }), $at.ToOffset([TimeSpan]::FromHours(9)), $item.Media); continue }
  if ($at -gt $now) { continue }
  # Do not turn a missed evening into an off-slot post on the following morning.
  # Keep the ID and state intact so the planner can move it to an available slot.
  if ($at.ToOffset($jst).ToString('yyyy-MM-dd') -ne $today) {
    Log "$($id): deferred (earlier JST day; reschedule required)"; $failed = $true; continue
  }
  $limit = if ($item.Media -eq 'auto/stories/media') { 1 } else { $dailyCap }
  if ((Published-Today $state) -ge $limit) {
    Log "$($id): deferred (actual-day limit $limit reached)"; $failed = $true; continue
  }
  if (-not $e) { $e = @{ attempts = 0 }; $state[$id] = $e }
  if ($now - $at -gt $late) { $e.status = 'missed'; $e.scheduledFor = $slot; Save-State; Log "$($id): missed (more than $($cfg.lateLimitHours)h late)"; $failed = $true; continue }

  $claimStarted = $false
  try {
    $e.attempts = [int]$e.attempts + 1
    $caption = (Get-Content (Join-Path $dir.FullName $p.captionFile) -Raw).Trim()
    $urls = @($p.media | ForEach-Object { "$($cfg.pagesBaseUrl.TrimEnd('/'))/$($item.Media)/$id/$_" })
    $urls | ForEach-Object { Wait-Url $_ }
    $ig = $cfg.igUserId
    if ($p.type -eq 'carousel') {
      $children = for ($j = 0; $j -lt $urls.Count; $j++) {
        $child = @{ image_url = $urls[$j]; is_carousel_item = $true }
        if ($p.altText -and $p.altText.($p.media[$j])) { $child.alt_text = $p.altText.($p.media[$j]) }
        (IG POST "$ig/media" $child).id
      }
      $container = (IG POST "$ig/media" @{ media_type = 'CAROUSEL'; children = ($children -join ','); caption = $caption }).id
      Wait-Ready $container 300
    } elseif ($p.type -eq 'reel') {
      $req = @{ media_type = 'REELS'; video_url = $urls[0]; caption = $caption; share_to_feed = $true }
      if ($p.coverFile) {
        $cover = "$($cfg.pagesBaseUrl.TrimEnd('/'))/$($item.Media)/$id/$($p.coverFile)"
        Wait-Url $cover; $req.cover_url = $cover
      } elseif ($p.thumbOffsetMs) { $req.thumb_offset = [int]$p.thumbOffsetMs }
      if ($p.trialParams) {
        if ($p.hookType -ne 'B' -or $p.trialParams.graduation_strategy -ne 'MANUAL') { throw 'Only reviewed B trial with MANUAL graduation is supported' }
        $req.trial_params = @{ graduation_strategy = 'MANUAL' }
      }
      $container = (IG POST "$ig/media" $req).id
      Wait-Ready $container 600
    } elseif ($p.type -eq 'story') {
      $container = (IG POST "$ig/media" @{ media_type = 'STORIES'; image_url = $urls[0] }).id
      Wait-Ready $container 300
    } else {
      $container = (IG POST "$ig/media" @{ image_url = $urls[0]; caption = $caption }).id
      Wait-Ready $container 300
    }
    # Container processing may cross midnight; recheck immediately before publication.
    $today = [DateTimeOffset]::UtcNow.ToOffset($jst).ToString('yyyy-MM-dd')
    if ($at.ToOffset($jst).ToString('yyyy-MM-dd') -ne $today -or (Published-Today $state) -ge $limit) {
      throw 'Publication deferred: JST day or daily capacity changed while processing'
    }
    if (-not $container) { throw 'Missing Instagram container ID' }
    $claimStarted = $true
    $e.status = 'publishing'; $e.containerId = $container
    $e.startedAt = [DateTimeOffset]::UtcNow.ToString('o')
    $e.scheduledFor = $slot
    Save-State
    if ($remoteLedger) { Write-PublicationLedger 'publishing' ($item.Media -eq 'auto/stories/media') }
    $mediaId = (IG POST "$ig/media_publish" @{ creation_id = $container }).id
    if (-not $mediaId) { throw 'Missing Instagram publication ID' }
    $e.status = 'published'; $e.mediaId = $mediaId; $e.postedAt = [DateTimeOffset]::UtcNow.ToString('o'); $e.Remove('error')
    try { $e.permalink = (IG GET "$($mediaId)?fields=permalink").permalink } catch {}
    Save-State
    Log "$($id): published $($e.permalink)"
    if ($remoteLedger) { Write-PublicationLedger 'published' ($item.Media -eq 'auto/stories/media') }
  } catch {
    if ($remoteLedger -and $claimStarted) {
      throw "$($id): publication or ledger update uncertain. Check the live account and logs. Do not resend."
    }
    $msg = $_.ErrorDetails.Message; if (-not $msg) { $msg = $_.Exception.Message }
    if ($e.status -ne 'publishing') { $e.error = 'Preparation failed. Inspect the run before recovery.'; $e.status = 'failed' }
    Save-State
    Log "$($id): error: $msg"
    $failed = $true
  }
}
# a failed run makes GitHub email the account owner
if ($failed) { exit 1 }
