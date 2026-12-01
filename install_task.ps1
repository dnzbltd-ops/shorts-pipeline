param([switch]$Uninstall)

$Name = "Shorts Pipeline"
$Dir = "C:\Users\drumn\OneDrive\Documents\Default Project\shorts-pipeline"
$Python = "C:\Python314\python.exe"
$Log = "$Dir\pipeline.log"

if ($Uninstall) {
    if (Get-ScheduledTask -TaskName $Name -ErrorAction SilentlyContinue) {
        Unregister-ScheduledTask -TaskName $Name -Confirm:$false
        Write-Output "Removed scheduled task: $Name"
    } else {
        Write-Output "No task named $Name found."
    }
    exit
}

$Action = New-ScheduledTaskAction -Execute $Python -Argument "`"$Dir\pipeline.py`" --upload" -WorkingDirectory $Dir
$Trigger = New-ScheduledTaskTrigger -Daily -At 9:00AM
$Settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew

Register-ScheduledTask -TaskName $Name -Action $Action -Trigger $Trigger -Settings $Settings -Description "Daily faceless explainer Short: generate, render, upload (skips upload until YouTube OAuth is done)."

# log output to pipeline.log
$task = Get-ScheduledTask -TaskName $Name
Write-Output "Scheduled task '$Name' registered (daily 9:00 AM). Output logged via pipeline.py."
