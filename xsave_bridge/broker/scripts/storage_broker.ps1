# XSave Bridge native Connected Storage broker (MIT).
# Runs inside Microsoft.GamingApp so Xbox Live can sign requests with the signed-in account.
# Allows Title Hub + Connected Storage for the metadata SCID only. No passwords leave this process.
param(
  [Parameter(Mandatory = $true)]
  [ValidatePattern('^[^"\r\n]+$')]
  [string]$Metadata,

  [Parameter(Mandatory = $true)]
  [ValidatePattern('^XSaveBridge-[0-9a-f]{32}$')]
  [string]$PipeName,

  [Parameter(Mandatory = $true)]
  [ValidatePattern('^[^"\r\n]+$')]
  [string]$ReadyFile
)

$ErrorActionPreference = 'Stop'
$state = [ordered]@{
  ready         = $false
  complete      = $false
  source        = 'xsave-bridge-native-broker'
  languageMode  = [string]$ExecutionContext.SessionState.LanguageMode
  stage         = 'Start'
}
$requestStage = ''
$manager = $null
$pipe = $null
$client = $null

function Save-State {
  # UTF-8 *without* BOM — Python json.loads rejects the PowerShell 5 UTF8 BOM
  # and the host then waits forever while this broker sits at Pipe.
  $json = $script:state | ConvertTo-Json -Depth 8
  [IO.File]::WriteAllText($ReadyFile, $json, (New-Object Text.UTF8Encoding $false))
}

function Test-SafeUrl([string]$url) {
  if ($url -match '[\\#\s]') { return $false }
  $pathPart = $url.Split('?')[0]
  if ($pathPart -match '\.\.|%2e|%5c|%00') { return $false }
  $parsed = $null
  if (-not [Uri]::TryCreate($url, [UriKind]::Absolute, [ref]$parsed)) { return $false }
  if ($parsed.Scheme -ne 'https' -or -not $parsed.IsDefaultPort -or -not [string]::IsNullOrEmpty($parsed.UserInfo)) {
    return $false
  }
  if ($pathPart -match '%2f') {
    return $parsed.Host -eq 'titlestorage.xboxlive.com' -and $pathPart.ToLowerInvariant().Contains('/connectedstorage/')
  }
  return $true
}

function Await-Native($operation, $resultType) {
  $pending = $asTask.MakeGenericMethod($resultType).Invoke($null, @($operation))
  if (-not $pending.Wait(30000)) { throw 'Native authentication timed out' }
  return $pending.Result
}

function New-HttpClient {
  $handler = [System.Net.Http.HttpClientHandler]::new()
  $handler.AllowAutoRedirect = $false
  $handler.UseCookies = $false
  $handler.UseProxy = $false
  $made = [System.Net.Http.HttpClient]::new($handler)
  $made.Timeout = [TimeSpan]::FromSeconds(45)
  return $made
}

function Get-Credentials([string]$method, [string]$url, [byte[]]$body, [bool]$forceRefresh) {
  $request = [Activator]::CreateInstance($requestType, [object[]]@($method, $url))
  $request.IgnoreTitleIdentity = $true
  if ($forceRefresh) {
    $refresh = $requestType.GetProperty('ForceRefresh')
    if ($null -ne $refresh -and $refresh.CanWrite) { $refresh.SetValue($request, $true, $null) }
  }
  if ($null -ne $body -and $body.Length -gt 0) {
    $buffer = [System.Runtime.InteropServices.WindowsRuntime.WindowsRuntimeBufferExtensions]::AsBuffer($body)
    $requestType.GetProperty('Body').SetValue($request, $buffer, $null)
  }
  return Await-Native ($user.GetTokenAndSignatureAsync($request)) $tokenType
}

function Send-Native([string]$method, [string]$url, $headers, [byte[]]$body, [bool]$forceRefresh = $false) {
  $script:requestStage = 'GetNativeCredentials'
  $credentials = Get-Credentials $method $url $body $forceRefresh
  $message = New-Object System.Net.Http.HttpRequestMessage ([System.Net.Http.HttpMethod]::new($method)), $url
  try {
    if ($null -ne $body -and $body.Length -gt 0) {
      $message.Content = [System.Net.Http.ByteArrayContent]::new($body)
    }
    foreach ($property in $headers.PSObject.Properties) {
      $name = [string]$property.Name
      if ($name -in @('authorization', 'signature', 'host', 'content-length', 'cookie')) { continue }
      if ($name -eq 'content-type' -and $null -ne $message.Content) {
        $message.Content.Headers.ContentType = [System.Net.Http.Headers.MediaTypeHeaderValue]::Parse([string]$property.Value)
      }
      else {
        $null = $message.Headers.TryAddWithoutValidation($name, [string]$property.Value)
      }
    }
    $null = $message.Headers.TryAddWithoutValidation('Authorization', [string]$credentials.Token)
    if ($credentials.Signature) {
      $null = $message.Headers.TryAddWithoutValidation('Signature', [string]$credentials.Signature)
    }
    $script:requestStage = 'HttpSend'
    $response = $client.SendAsync($message).GetAwaiter().GetResult()
    try {
      $bytes = $response.Content.ReadAsByteArrayAsync().GetAwaiter().GetResult()
      $kept = @{}
      foreach ($header in $response.Headers) {
        $key = $header.Key.ToLowerInvariant()
        if ($key -in @('etag', 'x-xbl-lock-ext', 'retry-after', 'x-err', 'x-ms-error-code', 'date', 'ms-cv')) {
          $kept[$key] = $header.Value -join ','
        }
      }
      if ($response.Content.Headers.ContentType) {
        $kept['content-type'] = [string]$response.Content.Headers.ContentType
      }
      return @{
        status      = [int]$response.StatusCode
        headers     = $kept
        body_base64 = [Convert]::ToBase64String($bytes)
      }
    }
    finally { $response.Dispose() }
  }
  finally { $message.Dispose() }
}

try {
  # Use a mutable hashtable — ConvertFrom-Json PSCustomObjects reject new property assigns (xuid).
  $metaRaw = Get-Content -LiteralPath $Metadata -Raw | ConvertFrom-Json
  $scid = ([string]$metaRaw.scid).ToLowerInvariant().Trim()
  # Discovery / sign-in mode uses the zero SCID — Title Hub + profile only.
  if ([string]::IsNullOrWhiteSpace($scid)) {
    $scid = '00000000-0000-0000-0000-000000000000'
  }
  if ($scid -notmatch '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$') {
    throw 'Invalid SCID'
  }
  $expectedXuid = [string]$metaRaw.xuid
  if ($expectedXuid -and $expectedXuid -notmatch '^[0-9]{1,20}$') {
    throw 'Invalid XUID'
  }
  $target = @{
    scid     = $scid
    xuid     = $expectedXuid
    pfn      = [string]$metaRaw.pfn
    title_id = [string]$metaRaw.title_id
  }
  $discoveryMode = ($scid -eq '00000000-0000-0000-0000-000000000000')

  $state.stage = 'LoadXboxApp'
  Save-State
  Add-Type -AssemblyName System.Runtime.WindowsRuntime
  Add-Type -AssemblyName System.Net.Http
  $initType = [Type]::GetType('Microsoft.GamePlatform.Services.Identity.XboxAuthInitializationArgs, Microsoft.GamePlatform.Services, ContentType=WindowsRuntime', $true)
  $managerType = [Type]::GetType('Microsoft.GamePlatform.Services.Identity.XboxAuthManager, Microsoft.GamePlatform.Services, ContentType=WindowsRuntime', $true)
  $userType = [Type]::GetType('Microsoft.GamePlatform.Services.Identity.User, Microsoft.GamePlatform.Services, ContentType=WindowsRuntime', $true)
  $requestType = [Type]::GetType('Microsoft.GamePlatform.Services.Identity.TokenRequest, Microsoft.GamePlatform.Services, ContentType=WindowsRuntime', $true)
  $tokenType = [Type]::GetType('Microsoft.GamePlatform.Services.Identity.TokenRequestResult, Microsoft.GamePlatform.Services, ContentType=WindowsRuntime', $true)
  $asTask = [System.WindowsRuntimeSystemExtensions].GetMethods() |
    Where-Object {
      $_.Name -eq 'AsTask' -and $_.IsGenericMethod -and
      $_.GetGenericArguments().Count -eq 1 -and $_.GetParameters().Count -eq 1
    } |
    Select-Object -First 1

  # Public Xbox / Game Bar style client + title ids used by community brokers.
  $init = [Activator]::CreateInstance($initType, [object[]]@('000000004424da1f', [uint32]704208617))
  $manager = [Activator]::CreateInstance($managerType, [object[]]@($init))

  $state.stage = 'SignIn'
  Save-State
  $user = Await-Native ($manager.TryAddDefaultUserSilentlyAsync()) $userType
  if ($null -eq $user -or -not [string]$user.XuidStr) {
    throw 'No Xbox app account is signed in. Open the Xbox app, sign in, then retry Connect.'
  }
  if ($target.xuid -and [string]$user.XuidStr -ne [string]$target.xuid) {
    throw 'Selected Xbox app account mismatch'
  }
  $target.xuid = [string]$user.XuidStr
  $client = New-HttpClient

  $state.stage = 'ProfileCheck'
  Save-State
  $profileHeaders = [pscustomobject]@{ 'x-xbl-contract-version' = '2' }
  $profile = Send-Native 'GET' 'https://profile.xboxlive.com/users/me/profile/settings?settings=Gamertag' $profileHeaders $null $false
  if ([int]$profile.status -ne 200) {
    throw 'Native server profile verification failed'
  }

  $state.stage = 'Pipe'
  Save-State
  $storagePrefix = 'https://titlestorage.xboxlive.com/connectedstorage/users/xuid(' + $target.xuid + ')/scids/' + $target.scid
  $titlePrefix = 'https://titlehub.xboxlive.com/users/xuid(' + $target.xuid + ')/titles/'
  $profilePrefix = 'https://profile.xboxlive.com/'

  $security = [System.IO.Pipes.PipeSecurity]::new()
  $ownerSid = [System.Security.Principal.WindowsIdentity]::GetCurrent().User
  $security.SetAccessRuleProtection($true, $false)
  $rule = [System.IO.Pipes.PipeAccessRule]::new(
    $ownerSid,
    [System.IO.Pipes.PipeAccessRights]::FullControl,
    [System.Security.AccessControl.AccessControlType]::Allow
  )
  $security.AddAccessRule($rule)
  $pipe = [System.IO.Pipes.NamedPipeServerStream]::new(
    $PipeName,
    [System.IO.Pipes.PipeDirection]::InOut,
    1,
    [System.IO.Pipes.PipeTransmissionMode]::Byte,
    [System.IO.Pipes.PipeOptions]::Asynchronous,
    65536,
    65536,
    $security
  )

  $state.ready = $true
  $state.ok = $true
  $state.xuid = [string]$target.xuid
  $state.gamertag = [string]$user.Gamertag
  $state.scid = [string]$target.scid
  $state.mode = if ($discoveryMode) { 'discovery' } else { 'title' }
  $state.pid = [int]$PID
  Save-State

  # Each Python exchange() opens+closes the pipe. Accept clients in a loop until quit.
  $utf8 = [Text.UTF8Encoding]::new($false)
  $stopBroker = $false
  while (-not $stopBroker) {
    if ($pipe.IsConnected) {
      try { $pipe.Disconnect() } catch {}
    }
    $connecting = $pipe.WaitForConnectionAsync()
    if (-not $connecting.Wait(300000)) {
      throw 'Client did not connect to the broker'
    }

    $reader = [IO.StreamReader]::new($pipe, $utf8, $false, 65536, $true)
    $writer = [IO.StreamWriter]::new($pipe, $utf8, 65536, $true)
    $writer.AutoFlush = $true
    try {
      while ($pipe.IsConnected -and -not $stopBroker) {
        $line = $reader.ReadLine()
        if ($null -eq $line) { break }
        $command = $line | ConvertFrom-Json
        if ($command.command -eq 'quit' -or $command.command -eq 'close') {
          $writer.WriteLine('{"ok":true,"closed":true}')
          $stopBroker = $true
          break
        }
        if ($command.command -eq 'ping' -or $command.command -eq 'noop') {
          $writer.WriteLine('{"ok":true,"pong":true}')
          continue
        }
        try {
          if ($command.command -ne 'http') { throw 'Unsupported broker command' }
          $url = [string]$command.url
          $method = ([string]$command.method).ToUpperInvariant()
          if (-not (Test-SafeUrl $url)) { throw 'Broker target refused' }
          $isTitle = $method -eq 'GET' -and $url.StartsWith($titlePrefix, [StringComparison]::Ordinal)
          $isProfile = $method -eq 'GET' -and $url.StartsWith($profilePrefix, [StringComparison]::Ordinal)
          $isStorage = (
            -not $discoveryMode -and (
              $url -eq $storagePrefix -or
              $url.StartsWith($storagePrefix + '/', [StringComparison]::Ordinal) -or
              $url.StartsWith($storagePrefix + '?', [StringComparison]::Ordinal)
            )
          )
          if (-not ($isTitle -or $isProfile -or $isStorage)) {
            throw 'Broker target outside confirmed account/title'
          }
          if ($method -notin @('GET', 'POST', 'PUT', 'DELETE')) { throw 'Unsupported broker HTTP method' }
          $body = [Convert]::FromBase64String([string]$command.body_base64)
          if ($command.fresh_connection -eq $true) {
            $old = $client
            $client = New-HttpClient
            try { $old.Dispose() } catch {}
          }
          $reply = Send-Native $method $url $command.headers $body ($command.force_refresh -eq $true)
        }
        catch {
          $deep = $_.Exception
          while ($null -ne $deep.InnerException) { $deep = $deep.InnerException }
          $safeMessage = [regex]::Replace(
            [string]$deep.Message,
            'https?://\S+|eyJ[A-Za-z0-9_.-]+|[A-Za-z0-9_+\/=-]{48,}',
            '[redacted]'
          )
          if ($safeMessage.Length -gt 240) { $safeMessage = $safeMessage.Substring(0, 240) }
          $reply = @{
            status       = 500
            headers      = @{}
            body_base64  = ''
            native_error = $deep.GetType().FullName
            diagnostic   = $safeMessage
            stage        = $script:requestStage
          }
        }
        $writer.WriteLine(($reply | ConvertTo-Json -Depth 8 -Compress))
      }
    }
    finally {
      try { $writer.Dispose() } catch {}
      try { $reader.Dispose() } catch {}
    }
  }
}
catch {
  $deep = $_.Exception
  while ($null -ne $deep.InnerException) { $deep = $deep.InnerException }
  $state.error = [string]$deep.Message
  $state.errorType = $deep.GetType().FullName
  $state.hresult = ('0x{0:X8}' -f ($deep.HResult -band 0xffffffffL))
}
finally {
  if ($null -ne $pipe) { $pipe.Dispose() }
  if ($null -ne $client) { $client.Dispose() }
  if ($null -ne $manager) { try { $manager.Dispose() } catch {} }
  $state.complete = $true
  try { Save-State } catch {}
}
