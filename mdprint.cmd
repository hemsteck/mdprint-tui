@echo off
rem ===========================================================================
rem  mdprint - Markdown to print-ready PDFs (booklet / A4 columns / zine)
rem  No arguments: graphical window.  Files dragged in: build a booklet.
rem  "mdprint.cmd tui" starts the terminal UI instead.
rem ===========================================================================
setlocal enabledelayedexpansion
cd /d "%~dp0"

set "PY=%~dp0.venv\Scripts\python.exe"
if not exist "%PY%" (
  echo [mdprint] Erstinstallation: virtuelle Umgebung wird angelegt...
  where py >nul 2>nul && (py -3 -m venv "%~dp0.venv") || (python -m venv "%~dp0.venv")
  if not exist "%PY%" (
    echo [mdprint] Python 3.10+ wurde nicht gefunden. Bitte installieren:
    echo            https://www.python.org/downloads/windows/
    pause
    exit /b 1
  )
  "%PY%" -m pip install --upgrade pip
  "%PY%" -m pip install -r "%~dp0requirements.txt"
)

if "%~1"=="" (
  "%PY%" -m mdprint gui
  goto :done
)

if /i "%~1"=="tui" (
  "%PY%" -m mdprint tui %2 %3 %4 %5 %6 %7 %8 %9
  goto :done
)

set "ARGS="
for %%F in (%*) do set "ARGS=!ARGS! "%%~fF""
"%PY%" -m mdprint build !ARGS! --mode booklet --open
if errorlevel 1 (
  echo.
  echo [mdprint] Fehler beim Erzeugen. Details oben.
  pause
)

:done
endlocal
