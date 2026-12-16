# Network-free end-to-end publisher test. Every HTTP operation is mocked.
$ErrorActionPreference = 'Stop'
$temp = Join-Path ([IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString())
New-Item -ItemType Directory -Force "$temp/cloud", "$temp/queue", "$temp/auto/queue", "$temp/auto/stories/queue", "$temp/brain" | Out-Null
Copy-Item "$PSScriptRoot/../publish.ps1" "$temp/cloud/publish.ps1"
@{apiVersion='v26.0';igUserId='test-user';pagesBaseUrl='https://example.invalid';lateLimitHours=12} | ConvertTo-Json | Set-Content "$temp/cloud/config.json"
@{postsPerDay=2} | ConvertTo-Json | Set-Content "$temp/brain/settings.json"
$when=[DateTimeOffset]::UtcNow.ToString('o')
function Add-Post($root,$id,$post) {
 New-Item -ItemType Directory -Force "$root/$id" | Out-Null
 $post.publishAt=$when; $post.approved=$true; $post.captionFile='caption.txt'
 $post | ConvertTo-Json -Depth 8 | Set-Content "$root/$id/post.json"
 'example caption' | Set-Content "$root/$id/caption.txt"
}
Add-Post "$temp/auto/queue" 'test-carousel' @{type='carousel';media=@('1.jpg','2.jpg');altText=@{'1.jpg'='first image';'2.jpg'='second image'}}
Add-Post "$temp/auto/queue" 'test-reel' @{type='reel';media=@('video.mp4');coverFile='cover.jpg'}
Add-Post "$temp/auto/queue" 'test-protected' @{type='reel';media=@('video.mp4')}
Add-Post "$temp/auto/queue" 'test-held' @{type='reel';media=@('video.mp4')}
Add-Post "$temp/auto/stories/queue" 'test-story' @{type='story';media=@('story.jpg')}
@{'test-protected'=@{status='publishing';containerId='do-not-resend'}} | ConvertTo-Json -Depth 5 | Set-Content "$temp/queue/state.json"
@{hold=@('test-held')} | ConvertTo-Json | Set-Content "$temp/auto/hold.json"
$global:Requests=[Collections.Generic.List[object]]::new()
function global:Invoke-RestMethod {
 param($Uri,$Method='Get',$Headers,$ContentType,$Body)
 if ($Method -eq 'Post') {
  $b=$Body|ConvertFrom-Json -AsHashtable
  $global:Requests.Add(@{uri=$Uri;body=$b})
  return @{id="test-$($global:Requests.Count)"}
 }
 if ($Uri -match 'fields=username') {return @{username='enovloom'}}
 if ($Uri -match 'fields=status_code') {return @{status_code='FINISHED'}}
 if ($Uri -match 'fields=permalink') {return @{permalink='https://example.invalid/published'}}
 throw "Unexpected HTTP request: $Uri"
}
function global:Invoke-WebRequest {param($Uri,$Method,$TimeoutSec,[switch]$SkipHttpErrorCheck);return @{StatusCode=200}}
$oldToken=$env:IG_PAGE_TOKEN; $oldDry=$env:AUTOPOST_DRY_RUN
$oldActions=$env:GITHUB_ACTIONS
try {
 $env:GITHUB_ACTIONS=''
 $env:IG_PAGE_TOKEN='test-not-secret';$env:AUTOPOST_DRY_RUN=''
 & "$temp/cloud/publish.ps1"
 $feed=Get-Content "$temp/queue/state.json" -Raw|ConvertFrom-Json -AsHashtable
 $story=Get-Content "$temp/auto/stories/state.json" -Raw|ConvertFrom-Json -AsHashtable
 if ($feed['test-carousel'].status -ne 'published' -or $feed['test-reel'].status -ne 'published') {throw 'Feed not published in mock'}
 if ($feed['test-protected'].containerId -ne 'do-not-resend' -or $feed.ContainsKey('test-held')) {throw 'Protected or held item changed'}
 if ($feed.ContainsKey('test-story') -or $story['test-story'].status -ne 'published') {throw 'Story state not separated'}
 $children=@($global:Requests|Where-Object {$_.body.is_carousel_item})
 if ($children.Count -ne 2 -or $children[0].body.alt_text -ne 'first image' -or $children[1].body.alt_text -ne 'second image') {throw 'Missing child alt text'}
 $reel=@($global:Requests|Where-Object {$_.body.media_type -eq 'REELS'})
 if ($reel.Count -ne 1 -or -not $reel[0].body.cover_url.EndsWith('/test-reel/cover.jpg')) {throw 'Wrong reel cover/protection'}
 $stories=@($global:Requests|Where-Object {$_.body.media_type -eq 'STORIES'})
 if ($stories.Count -ne 1 -or $stories[0].body.ContainsKey('alt_text')) {throw 'Wrong story payload'}
 Write-Host 'PASS: carousel alt_text, reel cover, story payload/state, held/publishing protection'
 $sent=$global:Requests.Count
 $beforeFeed=Get-Content "$temp/queue/state.json" -Raw
 $beforeStory=Get-Content "$temp/auto/stories/state.json" -Raw
 Add-Post "$temp/auto/queue" 'test-third' @{type='reel';media=@('video.mp4')}
 Add-Post "$temp/auto/queue" 'test-overdue' @{type='reel';media=@('video.mp4')}
 $overdue=Get-Content "$temp/auto/queue/test-overdue/post.json" -Raw|ConvertFrom-Json -AsHashtable
 $overdue.publishAt=[DateTimeOffset]::UtcNow.AddDays(-1).ToString('o')
 $overdue|ConvertTo-Json -Depth 8|Set-Content "$temp/auto/queue/test-overdue/post.json"
 Add-Post "$temp/auto/stories/queue" 'test-story-second' @{type='story';media=@('story.jpg')}
 & "$temp/cloud/publish.ps1"
 if ($LASTEXITCODE -ne 1) {throw 'Blocked due posts must make the run observable as failed'}
 if ($global:Requests.Count -ne $sent) {throw 'Daily cap or previous-day guard sent extra content'}
 if ((Get-Content "$temp/queue/state.json" -Raw) -ne $beforeFeed -or (Get-Content "$temp/auto/stories/state.json" -Raw) -ne $beforeStory) {throw 'Deferred posts changed state'}
 $global:LASTEXITCODE=0
 Write-Host 'PASS: two-feed/one-story daily caps and previous-day deferral without API calls or state edits'
} finally {
 $env:GITHUB_ACTIONS=$oldActions
 $env:IG_PAGE_TOKEN=$oldToken;$env:AUTOPOST_DRY_RUN=$oldDry
 Remove-Item Function:global:Invoke-RestMethod,Function:global:Invoke-WebRequest
 Remove-Item -Recurse -Force $temp
}
