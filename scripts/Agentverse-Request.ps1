# Restricted HTTPS transport for the documented Agentverse API.
# Does not invoke AVCTL, load its plugins, or follow redirects.
$ErrorActionPreference = 'Stop'
if ($env:POWERSHELL_TELEMETRY_OPTOUT -ne '1') { throw 'Start the transport through agentverse_direct.py with the documented pre-start telemetry opt-out.' }
$payload = [Console]::In.ReadToEnd() | ConvertFrom-Json
$method = [string]$payload.method
$path = [string]$payload.path
$agentPattern = 'agent1[a-z0-9]{59,60}'
$allowed = switch ($method) {
    'GET' { $path -eq '/v2/hosting' -or $path -match "^/v2/hosting/$agentPattern(/secrets|/code)?$" -or $path -match "^/v2/agents/$agentPattern$" }
    'PUT' { $path -match "^/v2/hosting/$agentPattern/(code|secrets/[A-Z][A-Z0-9_]*)$" -or $path -match "^/v2/agents/$agentPattern$" }
    'POST' { $path -match "^/v2/hosting/$agentPattern/(start|stop)$" }
    default { $false }
}
if (-not $allowed) { throw 'Request method or path is outside the permitted Agentverse setup API.' }
$requestUri = [Uri]('https://agentverse.ai' + $path)
if ($requestUri.Scheme -ne 'https' -or $requestUri.Host -ne 'agentverse.ai' -or -not $requestUri.IsDefaultPort) {
    throw 'Only HTTPS requests to agentverse.ai are permitted.'
}
$authPath = Join-Path ([Environment]::GetFolderPath('UserProfile')) '.config\avctl\auth.json'
$auth = [IO.File]::ReadAllText($authPath) | ConvertFrom-Json
$accessToken = [string]$auth.access_token
if (-not $accessToken -or $accessToken.Contains("`r") -or $accessToken.Contains("`n")) { throw 'A valid saved Agentverse sign-in is required.' }
Add-Type -AssemblyName System.Net.Http
$handler = [System.Net.Http.HttpClientHandler]::new()
$handler.AllowAutoRedirect = $false
$client = [System.Net.Http.HttpClient]::new($handler)
$client.Timeout = [TimeSpan]::FromSeconds(30)
try {
    $request = [System.Net.Http.HttpRequestMessage]::new([System.Net.Http.HttpMethod]::new($method), $requestUri)
    $request.Headers.Authorization = [System.Net.Http.Headers.AuthenticationHeaderValue]::new('Bearer', $accessToken)
    $request.Headers.UserAgent.ParseAdd('RoomPilot-Setup/1.0')
    if ($null -ne $payload.body) {
        $jsonBody = $payload.body | ConvertTo-Json -Depth 30 -Compress
        $request.Content = [System.Net.Http.StringContent]::new($jsonBody, [Text.Encoding]::UTF8, 'application/json')
    }
    $response = $client.SendAsync($request).GetAwaiter().GetResult()
    if (-not $response.IsSuccessStatusCode) {
        throw ('Agentverse returned HTTP ' + [int]$response.StatusCode + '; no response body or credentials were displayed.')
    }
    $responseText = $response.Content.ReadAsStringAsync().GetAwaiter().GetResult()
    if ($payload.response_encoding -eq 'base64') {
        [Console]::Out.Write([Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($responseText)))
    } else {
        [Console]::Out.Write($responseText)
    }
} finally {
    $client.Dispose()
    $handler.Dispose()
}
