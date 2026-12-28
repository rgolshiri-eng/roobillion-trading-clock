# ROOBILLION Trading Clock

A Windows desktop trading-session clock with a 24-hour analog dial and a floating, frameless widget.

**Created by ROOBILLION**

## Features
- True 24-hour dial: one full rotation represents 00:00–24:00.
- Session arcs are drawn on the clock face and mapped into the selected clock timezone.
- Session schedules use IANA timezones and automatically follow daylight-saving changes.
- Add, edit, delete, enable/disable, reorder sessions, and choose a color.
- Floating frameless widget, draggable and always-on-top (configurable).
- Optional digital display, three widget sizes, double-click to reopen the control panel.
- Optional NTP sync; adjusts this app's displayed time only and never changes Windows system time.
- Defaults to Asia/Tehran and includes Sydney, Tokyo, London, and New York.

## Build the EXE with GitHub Actions
1. Create/open your GitHub repository.
2. Upload the contents of this folder to the repository root. Make sure `.github/workflows/build-windows.yml` is included.
3. Open the **Actions** tab.
4. Select **Build ROOBILLION Trading Clock**.
5. Press **Run workflow** and wait for the green check.
6. Open the completed run and download the artifact **ROOBILLION-Trading-Clock-Windows**.
7. Extract the ZIP and run `ROOBILLION Trading Clock.exe`.

## Notes
- Python 3.11 is used by the cloud build. You do not need Python installed on your own PC.
- If Windows shows an old icon, extract the new build into a fresh folder; Windows may cache executable icons.
- The floating clock is an always-on-top desktop widget, not a notification-area (system tray) application.
- Timezone values must be valid IANA names, such as `Asia/Tehran`, `Europe/Berlin`, or `America/New_York`.
