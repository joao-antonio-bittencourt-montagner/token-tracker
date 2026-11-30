@echo off
REM Cria o atalho do TokenController (com icone) na area de trabalho e no menu Iniciar.
REM Para remover: apague "TokenController" da area de trabalho / menu Iniciar.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\criar_atalho.ps1" -Local Desktop,Menu
pause
