@echo off
REM Mostra onde o Tokanner procura os arquivos do Claude e o que encontrou.
cd /d "%~dp0.."
python -m tokanner diagnostico
echo.
pause
