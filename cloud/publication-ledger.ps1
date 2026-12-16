# Called only by the live Actions publisher. Git is the shared publication ledger.
# A job may have waited behind another job since its event SHA was selected.
function Invoke-LedgerGit {
  & git -C $repo @args
  if ($LASTEXITCODE -ne 0) { throw "Publication ledger: git $($args[0]) failed" }
}

function Sync-PublicationLedger {
  if ($env:GITHUB_REF -ne 'refs/heads/main' -or $env:GITHUB_WORKFLOW -ne 'autopost') {
    throw 'Live publishing requires the autopost workflow on main'
  }
  if (Invoke-LedgerGit status --porcelain --untracked-files=no) { throw 'Dirty checkout' }
  Invoke-LedgerGit fetch --quiet --no-tags origin refs/heads/main
  # Never mix an old running script with a changed publisher or workflow.
  Invoke-LedgerGit diff --quiet HEAD FETCH_HEAD '--' cloud/publish.ps1 cloud/publication-ledger.ps1 .github/workflows/autopost.yml
  Invoke-LedgerGit merge --quiet --ff-only FETCH_HEAD
  foreach ($file in @('brain/settings.json','auto/hold.json','queue/state.json','auto/stories/state.json')) {
    if (-not (Test-Path -LiteralPath (Join-Path $repo $file) -PathType Leaf)) { throw "Missing $file" }
  }
}

function Write-PublicationLedger([string]$phase, [bool]$isStory) {
  $file = if ($isStory) { 'auto/stories/state.json' } else { 'queue/state.json' }
  # A normal push is a compare-and-set: never force, rebase, or retry a losing
  # claim. No media_publish request may precede a successful 'publishing' push.
  Invoke-LedgerGit -c 'user.name=github-actions[bot]' -c 'user.email=41898282+github-actions[bot]@users.noreply.github.com' commit --quiet -m "autopost: $phase ($env:GITHUB_RUN_ID)" '--' $file
  Invoke-LedgerGit push --quiet origin HEAD:refs/heads/main
}
