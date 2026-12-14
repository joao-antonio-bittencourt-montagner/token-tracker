@echo off
REM Gera dist\Tokanner.exe (um arquivo, abre o painel sem precisar de Python instalado).
REM Usa um ambiente isolado em .venv\ para nao mexer no seu Python. Leva alguns minutos na 1a vez.
cd /d "%~dp0.."
if not exist ".venv\Scripts\python.exe" (
    echo Criando ambiente .venv ...
    python -m venv .venv || goto erro
)
".venv\Scripts\python.exe" -m pip install --upgrade pip || goto erro
".venv\Scripts\python.exe" -m pip install -e . pyinstaller || goto erro
REM O Windows nao deixa substituir um .exe aberto: fecha o Tokanner antes e reabre no fim
set REABRIR=
tasklist /FI "IMAGENAME eq Tokanner.exe" 2>nul | find /I "Tokanner.exe" >nul
if not errorlevel 1 (
    echo Fechando o Tokanner aberto para poder substituir o .exe ...
    set REABRIR=1
    taskkill /IM Tokanner.exe /F >nul 2>&1
    timeout /t 2 /nobreak >nul
)
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean Tokanner.spec || goto erro
echo.
echo Pronto: %CD%\dist\Tokanner.exe
if defined REABRIR (
    echo Reabrindo o Tokanner ...
    start "" "%CD%\dist\Tokanner.exe"
)
pause
exit /b 0
:erro
echo.
echo Falhou. Veja as mensagens acima.
pause
exit /b 1
