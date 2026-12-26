; People read "Sonos Controller", but for Windows and for Tauri this is still "Sonosc", as in the first
; versions. `productName` names the folder of the program, its entry in the list of installed programs
; and "Start with Windows". With a new one, an update would put a second program beside the first. So
; `productName` stays, and here the installer changes only what people see.
;
; Tauri puts these macros into its own script. That script knows its shortcuts by the old name:
; https://github.com/tauri-apps/tauri/blob/tauri-cli-v2.13.1/crates/tauri-bundler/src/bundle/windows/nsis/installer.nsi

!define NAME "Sonos Controller"

!macro RenameShortcut folder from to
  ${If} ${FileExists} "${folder}\${from}.lnk"
    Delete "${folder}\${to}.lnk" ; "Rename" does nothing if there is one already
    Rename "${folder}\${from}.lnk" "${folder}\${to}.lnk"
  ${EndIf}
!macroend

; Runs at the end of every installation, also of an update: the shortcuts of 0.2.0 get the new name too.
!macro NSIS_HOOK_POSTINSTALL
  WriteRegStr SHCTX "${UNINSTKEY}" "DisplayName" "${NAME}"
  !insertmacro RenameShortcut "$SMPROGRAMS" "${PRODUCTNAME}" "${NAME}"
  !insertmacro RenameShortcut "$DESKTOP" "${PRODUCTNAME}" "${NAME}"
!macroend

; The old names again, so that the uninstaller finds its shortcuts and removes them.
!macro NSIS_HOOK_PREUNINSTALL
  !insertmacro RenameShortcut "$SMPROGRAMS" "${NAME}" "${PRODUCTNAME}"
  !insertmacro RenameShortcut "$DESKTOP" "${NAME}" "${PRODUCTNAME}"
!macroend

; Not a moment but a place in the script, where the last page of the installer is described. A click
; there makes the shortcut on the desktop, after everything above has run.
!macro NSIS_HOOK_PREFINISHPAGE
  Name "${NAME}" ; in the titles of the installer
  !define /redef MUI_FINISHPAGE_SHOWREADME_FUNCTION CreateDesktopShortcut
  Function CreateDesktopShortcut
    Call CreateOrUpdateDesktopShortcut
    !insertmacro RenameShortcut "$DESKTOP" "${PRODUCTNAME}" "${NAME}"
  FunctionEnd
!macroend
