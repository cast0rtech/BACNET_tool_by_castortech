Option Explicit

Dim shell, fso, appDir, programsDir
Set shell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
appDir = fso.GetParentFolderName(WScript.ScriptFullName)

If MsgBox("Uninstall Bacnet_CT_Tool? Its user cache and settings outside the application folder will be kept.", vbQuestion + vbYesNo, "Uninstall Bacnet_CT_Tool") <> vbYes Then WScript.Quit 0

programsDir = shell.SpecialFolders("Programs") & "\Bacnet_CT_Tool"
On Error Resume Next
fso.DeleteFile fso.BuildPath(shell.SpecialFolders("Desktop"), "Bacnet_CT_Tool.lnk"), True
Err.Clear
fso.DeleteFolder programsDir, True
Err.Clear
shell.RegDelete "HKCU\Software\Microsoft\Windows\CurrentVersion\Uninstall\Bacnet_CT_Tool\"
If Err.Number <> 0 Then
  MsgBox "Close Bacnet_CT_Tool and run the uninstaller again." & vbCrLf & Err.Description, vbExclamation, "Uninstall Bacnet_CT_Tool"
  WScript.Quit 1
End If
Err.Clear
shell.Environment("Process")("BACNET_APP_DIR") = appDir
shell.Run "powershell.exe -NoLogo -NoProfile -Command ""$app=Join-Path $env:BACNET_APP_DIR 'Bacnet_CT_Tool.exe'; while (Get-Process -Name 'Bacnet_CT_Tool' -ErrorAction SilentlyContinue) { Start-Sleep -Seconds 1 }; Set-Location $env:TEMP; Remove-Item -LiteralPath $env:BACNET_APP_DIR -Recurse -Force""", 0, False
MsgBox "Bacnet_CT_Tool is being removed.", vbInformation, "Uninstall Bacnet_CT_Tool"
