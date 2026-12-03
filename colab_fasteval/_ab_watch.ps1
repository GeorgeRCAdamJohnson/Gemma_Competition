# Watch one Colab A/B runtime through the API channel: launch the driver once prep is done, poll every 5 min, stop the
# runtime when the driver writes ALL_DONE or after MaxHours.  usage:
#   powershell -File colab_fasteval\_ab_watch.ps1 -RtFile Outputs\_rt_ab_b.txt -Log Outputs\_ab_watch_b.log -Session hyb3-ab-b
param([string]$RtFile, [string]$Log, [string]$Session, [double]$MaxHours = 5.5)
$rt = (Get-Content $RtFile).Trim()
$t0 = Get-Date
$launched = $false
while (((Get-Date) - $t0).TotalHours -lt $MaxHours) {
    $s = python colab_fasteval\colab_mcp.py exec $rt colab_fasteval\_bok_status2.py 2>&1 | Out-String
    $line = ($s -split "`n" | Where-Object { $_ -match '^STATUS' } | Select-Object -First 1)
    Add-Content $Log ("{0:HH:mm} {1}" -f (Get-Date), $line)
    if ($line -match 'prep_done=True' -and -not $launched -and $line -notmatch 'driver=running' -and $line -notmatch 'all_done=True') {
        $o = python colab_fasteval\colab_mcp.py exec $rt colab_fasteval\_launch_if_ready.py 2>&1 | Out-String
        Add-Content $Log ("launch: " + (($o -split "`n" | Where-Object { $_ -match 'LAUNCHED|already|PREP NOT' }) -join ' '))
        if ($o -match 'LAUNCHED|already running') { $launched = $true }
    }
    if ($line -match 'all_done=True') { break }
    Start-Sleep 300
}
Add-Content $Log "stopping runtime"
python colab_fasteval\colab_mcp.py call delete_runtime ('{"name": "' + $rt + '"}') 2>&1 | Out-Null
wsl -d Ubuntu -- bash -lc "~/colabw stop -s $Session" 2>&1 | Out-Null
Add-Content $Log "watch ended"
