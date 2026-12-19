@echo off
rem ===========================================================================
rem  mdprint - Markdown to print-ready PDFs (booklet / A4 columns / zine)
rem  No arguments: graphical window.  Files dragged in: build a booklet.
rem ===========================================================================
setlocal enabledelayedexpansion
cd /d "%~dp0"

set "PY=%~dp0.venv\Scripts\python.exe"
if not exist "%PY%" (
  echo [mdprint] First run: creating the virtual environment...
  where py >nul 2>nul && (py -3 -m venv "%~dp0.venv") || (python -m venv "%~dp0.venv")
  if not exist "%PY%" (
    echo [mdprint] Python 3.10+ was not found. Please install it:
    echo            https://www.python.org/downloads/windows/
    pause
    exit /b 1
  )
  "%PY%" -m pip install --upgrade pip
  "%PY%" -m pip install -r "%~dp0requirements.txt"
)

if "%~1"=="" (
  "%PY%" -c "from PySide6 import QtPdfWidgets" >nul 2>nul
  if errorlevel 1 (
    "%PY%" -m pip install ".[qt]"
    if errorlevel 1 (
      pause
      exit /b 1
    )
  )
  start "" "%~dp0.venv\Scripts\pythonw.exe" -m mdprint gui
  goto :done
)

set "ARGS="
for %%F in (%*) do set "ARGS=!ARGS! "%%~fF""
"%PY%" -m mdprint build !ARGS! --mode booklet --open
if errorlevel 1 (
  echo.
  echo [mdprint] Build failed. See the output above.
  pause
)

:done
endlocal
