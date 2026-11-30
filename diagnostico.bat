@echo off
REM Mostra onde o TokenController procura os arquivos do Claude e o que encontrou.
cd /d "%~dp0"
python main.py diagnostico
echo.
pause
