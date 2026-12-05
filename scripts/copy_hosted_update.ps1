$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$updates = @(
    @{ Agent = 'Room Analyst'; File = 'agent.py' },
    @{ Agent = 'Product Gallery (existing Visualizer or Recovery slot)'; File = 'agent.py' },
    @{ Agent = 'Product Gallery (same slot)'; File = 'roompilot_core.py' },
    @{ Agent = 'Cart Agent'; File = 'roompilot_core.py' },
    @{ Agent = 'Concierge'; File = 'agent.py' },
    @{ Agent = 'Concierge'; File = 'roompilot_cards.py' }
)
Write-Host 'This helper only copies local source to your clipboard. It makes no network requests.'
Write-Host 'Stop Room Analyst, the Visualizer/Gallery slot, Cart Agent, and Concierge before editing.'
Read-Host 'Press Enter when those four agents are stopped' | Out-Null
foreach ($update in $updates) {
    $source = Join-Path $projectRoot $update.File
    Set-Clipboard -Value (Get-Content -LiteralPath $source -Raw)
    Write-Host ''
    Write-Host ('COPIED: ' + $update.Agent + ' / ' + $update.File) -ForegroundColor Green
    Write-Host 'In Agentverse Build: open that file, click the editor, Ctrl+A, Ctrl+V, then Save.'
    Read-Host 'After saving, return here and press Enter for the next file' | Out-Null
}
Write-Host ''
Write-Host 'Now start those four agents. Keep the other four running.' -ForegroundColor Green
Write-Host 'Claude key + ENABLE_PAID_CALLS=true are needed only on Analyst, Style Planner, and Product Scout.'
Write-Host 'No Gemini/OpenAI key or Agentverse storage API key is required for small kitchen photos.'
Write-Host 'Open a NEW Concierge chat. Upload a kitchen photo under 512 KB, choose microwave only and a $500 budget.'
