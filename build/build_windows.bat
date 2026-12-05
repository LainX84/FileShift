@echo off
REM Compila FileShift per Windows. Uso: build\build_windows.bat [opzioni di build.py]
REM Esempi: build\build_windows.bat --installer --portable --onefile
REM         build\build_windows.bat --tool nuitka --onefile
setlocal
cd /d "%~dp0\.."
if not exist .venv-build (
    py -3 -m venv .venv-build || python -m venv .venv-build || goto :error
)
call .venv-build\Scripts\activate.bat || goto :error
python -m pip install --upgrade pip >nul
python -m pip install -r requirements-dev.txt || goto :error
echo %* | findstr /i "nuitka" >nul && python -m pip install "nuitka>=2.4" ordered-set zstandard
python build\build.py %* || goto :error
echo.
echo Fatto. Risultato in dist\
exit /b 0
:error
echo Build fallita.
exit /b 1
