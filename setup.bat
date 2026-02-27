@echo off
:: ============================================================
:: RSS Reader for Claude — Installer
:: Version 2.0 | 27 February 2026
::
:: Double-click this file to install. It will:
::   1. Create a folder for the server
::   2. Set up a Python virtual environment
::   3. Install required packages
::   4. Configure the server
::
:: Prerequisites: Python 3.10 or later must be installed.
::   Download from https://www.python.org/downloads/
::   IMPORTANT: Check "Add Python to PATH" during installation.
:: ============================================================

title RSS Reader for Claude — Installing...
color 1F

echo.
echo  ========================================================
echo     RSS Reader for Claude — Installer
echo  ========================================================
echo.
echo  This will set up the RSS Reader MCP server on your
echo  computer so that Claude can read and search newsletter
echo  articles for you.
echo.
echo  It takes about 1-2 minutes. You can close this window
echo  when it says "DONE".
echo.
echo  ========================================================
echo.

:: -----------------------------------------------------------
:: Step 1: Check Python is available
:: -----------------------------------------------------------
echo  [1/5] Checking for Python...
python --version >nul 2>&1
if errorlevel 1 (
    echo.
    echo  ERROR: Python is not installed or not in your PATH.
    echo.
    echo  Please install Python from:
    echo    https://www.python.org/downloads/
    echo.
    echo  IMPORTANT: During installation, check the box that says
    echo  "Add Python to PATH" on the very first screen.
    echo.
    echo  After installing Python, run this script again.
    echo.
    pause
    exit /b 1
)
for /f "tokens=*" %%i in ('python --version') do echo         Found %%i ✓

:: -----------------------------------------------------------
:: Step 2: Choose installation folder
:: -----------------------------------------------------------
echo.
echo  [2/5] Setting up installation folder...

:: Default location
set "INSTALL_DIR=%USERPROFILE%\mcp-servers\rss-reader"

:: Check if already installed
if exist "%INSTALL_DIR%\rss_reader_mcp.py" (
    echo.
    echo  An existing installation was found at:
    echo    %INSTALL_DIR%
    echo.
    set /p OVERWRITE="  Overwrite it? (Y/N): "
    if /i not "%OVERWRITE%"=="Y" (
        echo  Installation cancelled. Your existing installation is unchanged.
        pause
        exit /b 0
    )
)

:: Create directory
if not exist "%INSTALL_DIR%" mkdir "%INSTALL_DIR%"
echo         Folder: %INSTALL_DIR% ✓

:: -----------------------------------------------------------
:: Step 3: Copy files
:: -----------------------------------------------------------
echo.
echo  [3/5] Copying server files...

:: Get the directory where this batch file lives
set "SOURCE_DIR=%~dp0"

copy /y "%SOURCE_DIR%rss_reader_mcp.py" "%INSTALL_DIR%\" >nul
copy /y "%SOURCE_DIR%requirements.txt" "%INSTALL_DIR%\" >nul

:: Only copy feeds.json if it doesn't already exist (preserve user edits)
if not exist "%INSTALL_DIR%\feeds.json" (
    copy /y "%SOURCE_DIR%feeds.json" "%INSTALL_DIR%\" >nul
    echo         Copied server files + default feeds ✓
) else (
    echo         Copied server files (kept your existing feeds.json) ✓
)

:: -----------------------------------------------------------
:: Step 4: Create virtual environment and install packages
:: -----------------------------------------------------------
echo.
echo  [4/5] Installing Python packages (this may take a minute)...

cd /d "%INSTALL_DIR%"

:: Create venv if it doesn't exist
if not exist ".venv" (
    python -m venv .venv
)

:: Install/upgrade packages
".venv\Scripts\pip.exe" install --quiet --upgrade -r requirements.txt 2>nul
if errorlevel 1 (
    echo.
    echo  WARNING: Some packages may not have installed correctly.
    echo  Try running manually:
    echo    cd %INSTALL_DIR%
    echo    .venv\Scripts\pip.exe install -r requirements.txt
    echo.
) else (
    echo         Packages installed ✓
)

:: -----------------------------------------------------------
:: Step 5: Show Claude Desktop configuration
:: -----------------------------------------------------------
echo.
echo  [5/5] Almost done! One manual step remains.
echo.
echo  ========================================================
echo.
echo  To connect this to Claude, add the following to your
echo  Claude Desktop configuration file.
echo.
echo  The file is at:
echo    %APPDATA%\Claude\claude_desktop_config.json
echo.
echo  Add this inside the "mcpServers" section:
echo.
echo    "rss-reader": {
echo      "command": "%INSTALL_DIR:\=\\%\\.venv\\Scripts\\python.exe",
echo      "args": ["%INSTALL_DIR:\=\\%\\rss_reader_mcp.py"]
echo    }
echo.
echo  Then restart Claude Desktop.
echo.
echo  ========================================================
echo.

:: Write a helper file with the exact config snippet
set "CONFIG_FILE=%INSTALL_DIR%\claude_config_snippet.json"
echo { > "%CONFIG_FILE%"
echo   "rss-reader": { >> "%CONFIG_FILE%"
echo     "command": "%INSTALL_DIR:\=\\%\\.venv\\Scripts\\python.exe", >> "%CONFIG_FILE%"
echo     "args": ["%INSTALL_DIR:\=\\%\\rss_reader_mcp.py"] >> "%CONFIG_FILE%"
echo   } >> "%CONFIG_FILE%"
echo } >> "%CONFIG_FILE%"

echo  A config snippet has also been saved to:
echo    %CONFIG_FILE%
echo  You can open it and copy-paste into your Claude config.
echo.
echo  ========================================================
echo       DONE! You can close this window.
echo  ========================================================
echo.
pause
