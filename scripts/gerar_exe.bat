@echo off
REM Gera dist\TokenController.exe (um arquivo, abre o painel sem precisar de Python instalado).
REM Usa um ambiente isolado em .venv\ para nao mexer no seu Python. Leva alguns minutos na 1a vez.
cd /d "%~dp0.."
if not exist ".venv\Scripts\python.exe" (
    echo Criando ambiente .venv ...
    python -m venv .venv || goto erro
)
".venv\Scripts\python.exe" -m pip install --upgrade pip || goto erro
".venv\Scripts\python.exe" -m pip install -e . pyinstaller || goto erro
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean TokenController.spec || goto erro
echo.
echo Pronto: %CD%\dist\TokenController.exe
pause
exit /b 0
:erro
echo.
echo Falhou. Veja as mensagens acima.
pause
exit /b 1
