Unicode true
RequestExecutionLevel user
ManifestDPIAware true
SetCompressor /SOLID lzma
SetCompressorDictSize 16
!include 'MUI2.nsh'
!include 'x64.nsh'
!include 'WinVer.nsh'
!define UNKEY 'Software\Microsoft\Windows\CurrentVersion\Uninstall\AgentGateDesktop'
!define DEST '$LOCALAPPDATA\Programs\AgentGate'
Name 'AgentGate ${VERSION}'
OutFile 'AgentGate-x64.exe'
InstallDir '${DEST}'
VIProductVersion '${VERSION}.0'
VIAddVersionKey 'ProductName' 'AgentGate'
VIAddVersionKey 'FileDescription' 'AgentGate Desktop Setup (x64 preview)'
VIAddVersionKey 'FileVersion' '${VERSION}'
VIAddVersionKey 'LegalCopyright' 'AgentGate contributors'
!define MUI_ICON 'AgentGate.ico'
!define MUI_UNICON 'AgentGate.ico'
!define MUI_WELCOMEPAGE_TITLE '安装 AgentGate 本地代码复查工具'
!define MUI_WELCOMEPAGE_TEXT '仅为当前用户安装，创建开始菜单和桌面快捷方式。需要 Git for Windows 才能检查提交。$\r$\n$\r$\n安装后，先点击「体验示例」。无需连接 Codex，也不会修改你的项目。$\r$\n$\r$\n这是未签名的 Windows x64 测试版。'
!define MUI_WELCOMEPAGE_NEXTBUTTON '安装(&I)'
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_RUN '$INSTDIR\AgentGate.exe'
!define MUI_FINISHPAGE_RUN_TEXT '启动 AgentGate'
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE 'SimpChinese'

Function .onInit
  StrCpy $INSTDIR '${DEST}'
  ${IfNot} ${IsNativeAMD64}
    MessageBox MB_OK|MB_ICONSTOP '此预览版仅支持 x64 Windows。' /SD IDOK
    Abort
  ${EndIf}
  ${IfNot} ${AtLeastWin10}
    MessageBox MB_OK|MB_ICONSTOP '需要 Windows 10 或 Windows 11。' /SD IDOK
    Abort
  ${EndIf}
  SetRegView 64
  ReadRegDWORD $0 HKLM 'SOFTWARE\Microsoft\NET Framework Setup\NDP\v4\Full' 'Release'
  ${If} $0 < 528040
    MessageBox MB_OK|MB_ICONSTOP '请先通过系统更新安装 .NET Framework 4.8 或更高版本。' /SD IDOK
    Abort
  ${EndIf}
  IfFileExists '$INSTDIR\*.*' conflict
  IfFileExists '$DESKTOP\AgentGate.lnk' conflict
  IfFileExists '$SMPROGRAMS\AgentGate.lnk' conflict ready
  conflict:
    MessageBox MB_OK|MB_ICONEXCLAMATION '安装目录或快捷方式已存在。请先退出并卸载旧版，或自行确认同名文件。不会覆盖已有文件。' /SD IDOK
    Abort
  ready:
FunctionEnd

Section 'AgentGate'
  SetShellVarContext current
  SetRegView 64
  SetOverwrite on
  SetOutPath '$INSTDIR'
  WriteUninstaller '$INSTDIR\Uninstall.exe'
  !include 'install-files.nsh'
  SetOutPath '$INSTDIR'
  CreateShortCut '$SMPROGRAMS\AgentGate.lnk' '$INSTDIR\AgentGate.exe'
  CreateShortCut '$DESKTOP\AgentGate.lnk' '$INSTDIR\AgentGate.exe'
  WriteRegStr HKCU '${UNKEY}' 'DisplayName' 'AgentGate (x64 预览版)'
  WriteRegStr HKCU '${UNKEY}' 'DisplayVersion' '${VERSION}'
  WriteRegStr HKCU '${UNKEY}' 'DisplayIcon' '$INSTDIR\AgentGate.exe'
  WriteRegStr HKCU '${UNKEY}' 'InstallLocation' '$INSTDIR'
  WriteRegStr HKCU '${UNKEY}' 'UninstallString' '"$INSTDIR\Uninstall.exe"'
  WriteRegDWORD HKCU '${UNKEY}' 'NoModify' 1
  WriteRegDWORD HKCU '${UNKEY}' 'NoRepair' 1
SectionEnd

Section 'Uninstall'
  SetShellVarContext current
  SetRegView 64
  StrCmp $INSTDIR '${DEST}' +2
    Abort '卸载位置与安装目录不一致。'
  IfFileExists '$LOCALAPPDATA\AgentGate\ReportsData\claude-desktop.json' connected
  IfFileExists '$LOCALAPPDATA\AgentGate\ReportsData\cursor-desktop.json' connected disconnected
  connected:
    MessageBox MB_OK|MB_ICONEXCLAMATION '请先打开 AgentGate，点击已接入的 Claude Code 或 Cursor 解除接入，再卸载。' /SD IDOK
    Abort
  disconnected:
  IfFileExists '$INSTDIR\AgentGate.exe' 0 remove
  ClearErrors
  Delete '$INSTDIR\AgentGate.exe'
  IfErrors 0 remove
    MessageBox MB_OK|MB_ICONEXCLAMATION '请关闭 AgentGate 后再卸载。' /SD IDOK
    Abort
  remove:
  !include 'uninstall-files.nsh'
  Delete '$DESKTOP\AgentGate.lnk'
  Delete '$SMPROGRAMS\AgentGate.lnk'
  DeleteRegKey HKCU '${UNKEY}'
  Delete '$INSTDIR\Uninstall.exe'
  RMDir '$INSTDIR'
SectionEnd
