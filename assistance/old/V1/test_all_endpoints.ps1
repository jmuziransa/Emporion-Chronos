$base = "http://localhost:8000"
$results = @()

function Test-Endpoint {
    param($Name, $Method, $Path, $Body)
    $uri = "$base$Path"
    $item = @{ Name = $Name; Method = $Method; Path = $Path }
    try {
        if ($Method -eq "GET") {
            $r = Invoke-RestMethod -Uri $uri -Method GET -ContentType "application/json" -ErrorAction Stop
            $item.Status = "PASS"
            $item.Code = 200
        } elseif ($Method -eq "DELETE") {
            $r = Invoke-RestMethod -Uri $uri -Method DELETE -ContentType "application/json" -ErrorAction Stop
            $item.Status = "PASS"
            $item.Code = 200
        } else {
            $json = $Body | ConvertTo-Json -Compress
            $r = Invoke-RestMethod -Uri $uri -Method $Method -Body $json -ContentType "application/json" -ErrorAction Stop
            $item.Status = "PASS"
            $item.Code = 200
        }
        $item.Response = ($r | Out-String).Trim()
    } catch {
        $item.Status = "FAIL"
        try {
            $item.Code = $_.Exception.Response.StatusCode.value__
        } catch { $item.Code = "???" }
        $item.Response = $_.Exception.Message
    }
    $results += $item
    Write-Host ("[{0}] {1} {2}" -f $item.Status.PadRight(4), $item.Code, $Name) -ForegroundColor $(if ($item.Status -eq "PASS") { "Green" } else { "Red" })
}

Write-Host "===== TESTING ALL ENDPOINTS =====" -ForegroundColor Cyan
Write-Host ""

# 1
Test-Endpoint "GET health" GET "/api/v1/health"
# 2
Test-Endpoint "GET candles" GET "/api/v1/candles?symbol=BTCUSD&timeframe=1h&limit=3"
# 3
Test-Endpoint "GET symbols" GET "/api/v1/symbols"
# 4
Test-Endpoint "GET symbols/canonical" GET "/api/v1/symbols/canonical"
# 5
Test-Endpoint "GET trades" GET "/api/v1/trades"
# 6
Test-Endpoint "POST trades" POST "/api/v1/trades" @{symbol="BTCUSD";side="buy";type="market";quantity=0.1;price=68420}
# 7
Test-Endpoint "GET positions" GET "/api/v1/positions"
# 8
Test-Endpoint "GET strategies" GET "/api/v1/strategies"
# 9
Test-Endpoint "POST strategies" POST "/api/v1/strategies" @{name="Test";description="test";type="custom";version="1.0.0"}
# 10
Test-Endpoint "GET bots" GET "/api/v1/bots"
# 11
Test-Endpoint "POST bots" POST "/api/v1/bots" @{name="Test Bot";strategy_id="strat-1";broker="mt5"}
# 12
Test-Endpoint "POST bots/start" POST "/api/v1/bots/test-bot-id/start"
# 13
Test-Endpoint "POST bots/stop" POST "/api/v1/bots/test-bot-id/stop"
# 14
Test-Endpoint "GET alerts" GET "/api/v1/alerts"
# 15
Test-Endpoint "POST alerts" POST "/api/v1/alerts" @{type="price";symbol="BTCUSD";condition="above";value=70000;message="BTC hit 70k"}
# 16
Test-Endpoint "GET journal" GET "/api/v1/journal"
# 17
Test-Endpoint "POST journal" POST "/api/v1/journal" @{symbol="BTCUSD";direction="long";entry_price=67000;exit_price=68420;pnl=1420}
# 18
Test-Endpoint "GET agents" GET "/api/v1/agents"
# 19
Test-Endpoint "POST agents/query" POST "/api/v1/agents/query" @{symbol="BTCUSD";agent_id="sentiment-1";price=68420}
# 20
Test-Endpoint "GET system/stats" GET "/api/v1/system/stats"
# 21
Test-Endpoint "GET system/logs" GET "/api/v1/system/logs"
# 22
Test-Endpoint "GET admin/dashboard" GET "/api/v1/admin/dashboard"
# 23
Test-Endpoint "GET admin/terminals" GET "/api/v1/admin/terminals"
# 24
Test-Endpoint "GET admin/ingestion" GET "/api/v1/admin/ingestion"
# 25
Test-Endpoint "POST admin/ingestion/start" POST "/api/v1/admin/ingestion/start"
# 26
Test-Endpoint "POST admin/ingestion/stop" POST "/api/v1/admin/ingestion/stop"
# 27
Test-Endpoint "POST admin/recovery" POST "/api/v1/admin/recovery?symbol=BTCUSD&timeframe=1m"
# 28
Test-Endpoint "GET admin/config" GET "/api/v1/admin/config"
# 29
Test-Endpoint "GET admin/symbol-map" GET "/api/v1/admin/symbol-map"
# 30
Test-Endpoint "GET admin/brokers" GET "/api/v1/admin/brokers"
# 31
Test-Endpoint "POST admin/brokers" POST "/api/v1/admin/brokers" @{name="test-broker";path="";login=12345;server="MetaQuotes-Demo"}
# 32
Test-Endpoint "DELETE admin/brokers/test-broker" DELETE "/api/v1/admin/brokers/test-broker"
# 33
Test-Endpoint "POST brokers/test" POST "/api/v1/brokers/test" @{path="";login=0;password="";server=""}
# 34
Test-Endpoint "GET admin/trades" GET "/api/v1/admin/trades"
# 35
Test-Endpoint "GET admin/bots" GET "/api/v1/admin/bots"
# 36
Test-Endpoint "GET admin/strategies" GET "/api/v1/admin/strategies"

Write-Host ""
Write-Host "===== SUMMARY =====" -ForegroundColor Cyan
$passed = ($results | Where-Object { $_.Status -eq "PASS" }).Count
$failed = ($results | Where-Object { $_.Status -eq "FAIL" }).Count
Write-Host "Total: $($results.Count) | Passed: $passed | Failed: $failed" -ForegroundColor $(if ($failed -eq 0) { "Green" } else { "Yellow" })

if ($failed -gt 0) {
    Write-Host ""
    Write-Host "FAILED ENDPOINTS:" -ForegroundColor Red
    $results | Where-Object { $_.Status -eq "FAIL" } | ForEach-Object {
        Write-Host ("[{0}] {1}" -f $_.Name, $_.Path) -ForegroundColor Red
        Write-Host "  Error: $($_.Response)" -ForegroundColor DarkRed
    }
}
