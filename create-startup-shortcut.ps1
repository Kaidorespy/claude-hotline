$WshShell = New-Object -comObject WScript.Shell
$StartupPath = [Environment]::GetFolderPath('Startup')
$Shortcut = $WshShell.CreateShortcut("$StartupPath\Claude Hotline.lnk")
$Shortcut.TargetPath = "C:\Users\Casey\Projects\claude-hotline\startup.bat"
$Shortcut.WorkingDirectory = "C:\Users\Casey\Projects\claude-hotline"
$Shortcut.Save()
Write-Host "Shortcut created in Startup folder"
