; electron-builder 26.18 supplies MUI_HEADERIMAGE_RIGHT and the bitmap defines
; before this include. It inserts customHeader after addLangs, when LANG_* exist.
!macro customHeader
  !ifdef BUILD_UNINSTALLER
    LangString ModusWelcomeTitle ${LANG_SIMPCHINESE} "卸载 MODUS"
    LangString ModusWelcomeTitle ${LANG_ENGLISH} "Uninstall MODUS"
    LangString ModusWelcomeText ${LANG_SIMPCHINESE} "将移除 MODUS 应用。你的设置和项目工作区会保留。"
    LangString ModusWelcomeText ${LANG_ENGLISH} "This removes the MODUS app. Your settings and project workspaces will be kept."
    LangString ModusFinishTitle ${LANG_SIMPCHINESE} "已卸载 MODUS"
    LangString ModusFinishTitle ${LANG_ENGLISH} "MODUS has been removed"
    LangString ModusFinishText ${LANG_SIMPCHINESE} "你的设置和项目工作区已保留。"
    LangString ModusFinishText ${LANG_ENGLISH} "Your settings and project workspaces are still on this computer."
    LangString ModusProtectedPath ${LANG_SIMPCHINESE} "安装目录与 MODUS 数据目录重叠。为保护你的数据，已停止卸载。"
    LangString ModusProtectedPath ${LANG_ENGLISH} "Uninstall stopped because the installation folder overlaps your MODUS data."
  !else
    LangString ModusWelcomeTitle ${LANG_SIMPCHINESE} "欢迎使用 MODUS"
    LangString ModusWelcomeTitle ${LANG_ENGLISH} "Welcome to MODUS"
    LangString ModusWelcomeText ${LANG_SIMPCHINESE} "在 MODUS 中完成数学建模、实验与论文写作。$\r$\n$\r$\n升级时会保留现有设置和项目工作区。"
    LangString ModusWelcomeText ${LANG_ENGLISH} "Build models, run experiments and write your paper in MODUS.$\r$\n$\r$\nUpgrading keeps your settings and project workspaces."
    LangString ModusFinishTitle ${LANG_SIMPCHINESE} "MODUS 已安装"
    LangString ModusFinishTitle ${LANG_ENGLISH} "MODUS is ready"
    LangString ModusFinishText ${LANG_SIMPCHINESE} "打开 MODUS 即可新建建模任务或继续已有项目。"
    LangString ModusFinishText ${LANG_ENGLISH} "Open MODUS to start a new modeling task or continue an existing project."
    LangString ModusLaunch ${LANG_SIMPCHINESE} "立即启动 MODUS"
    LangString ModusLaunch ${LANG_ENGLISH} "Launch MODUS now"
  !endif
!macroend

!define MUI_WELCOMEPAGE_TITLE "$(ModusWelcomeTitle)"
!define MUI_WELCOMEPAGE_TEXT "$(ModusWelcomeText)"
!define MUI_FINISHPAGE_TITLE "$(ModusFinishTitle)"
!define MUI_FINISHPAGE_TEXT "$(ModusFinishText)"

!ifndef BUILD_UNINSTALLER
  !macro customWelcomePage
    !insertmacro skipPageIfUpdated
    !insertmacro MUI_PAGE_WELCOME
  !macroend

  ; Keep assistedInstaller's finish page, StartApp callback and --updated flag.
  !define MUI_FINISHPAGE_RUN_TEXT "$(ModusLaunch)"

  ; multiUser.nsh already gives /D= precedence over the registry. For an explicit
  ; path left unchanged in the UI, skip the extra app subfolder in instFilesPre.
  !ifdef allowToChangeInstallationDirectory
    !macro customPageAfterChangeDir
      Function modusInstFilesPre
        !insertmacro GetDParameter $R0
        ${If} $R0 == ""
        ${OrIf} $R0 != $INSTDIR
          Call instFilesPre
        ${EndIf}
      FunctionEnd
      !define /redef MUI_PAGE_CUSTOMFUNCTION_PRE modusInstFilesPre
    !macroend
  !endif
!else
  ; The stock uninstaller recursively removes $INSTDIR, including on upgrades.
  ; Guard against an explicit install path overlapping either personal folder.
  !macro protectModusFolder folder
    System::Call 'shlwapi::PathIsPrefixW(w "$INSTDIR", w "${folder}") i.r0'
    System::Call 'shlwapi::PathIsPrefixW(w "${folder}", w "$INSTDIR") i.r1'
    ${If} $0 != 0
    ${OrIf} $1 != 0
      MessageBox MB_OK|MB_ICONSTOP "$(ModusProtectedPath)" /SD IDOK
      Abort
    ${EndIf}
  !macroend

  !macro customUnInstall
    SetShellVarContext current
    !insertmacro protectModusFolder "$PROFILE\.modus"
    !insertmacro protectModusFolder "$DOCUMENTS\ModusProjects"
    ${If} $installMode == "all"
      SetShellVarContext all
    ${EndIf}
  !macroend
!endif
