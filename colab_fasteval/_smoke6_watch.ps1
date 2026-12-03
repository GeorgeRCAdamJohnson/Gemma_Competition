# Watch the bok smoke2 runtime through the API channel: launch the driver once prep is done, poll every 5 min,
# delete the runtime when the driver writes ALL_DONE (or after 3.5 h). Log: Outputs\_bok_watch.log
$rt = (Get-Content Outputs\_rt_smoke6.txt).Trim()
$log = 'Outputs\_smoke6_watch.log'
$t0 = Get-Date
$launched = $false
while (((Get-Date) - $t0).TotalHours -lt 3.5) {
    $s = python colab_fasteval\colab_mcp.py exec $rt colab_fasteval\_bok_status2.py 2>&1 | Out-String
    $line = ($s -split "`n" | Where-Object { $_ -match '^STATUS' } | Select-Object -First 1)
    Add-Content $log ("{0:HH:mm} {1}" -f (Get-Date), $line)
    if ($line -match 'prep_done=True' -and -not $launched -and $line -notmatch 'driver=running' -and $line -notmatch 'all_done=True') {
        $o = python colab_fasteval\colab_mcp.py exec $rt colab_fasteval\_launch_if_ready.py 2>&1 | Out-String
        Add-Content $log ("launch: " + (($o -split "`n" | Where-Object { $_ -match 'LAUNCHED|already|PREP NOT' }) -join ' '))
        if ($o -match 'LAUNCHED|already running') { $launched = $true }
    }
    if ($line -match 'all_done=True') {
        Add-Content $log "ALL_DONE seen; deleting runtime"
        python colab_fasteval\colab_mcp.py call delete_runtime ('{"name": "' + $rt + '"}') 2>&1 | Out-Null; wsl -d Ubuntu -- bash -lc '~/colabw stop -s hyb-smoke6' 2>&1 | Out-Null
        break
    }
    Start-Sleep 300
}
Add-Content $log "watch ended"

