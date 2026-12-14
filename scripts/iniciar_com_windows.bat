@echo off
REM Faz o Tokanner abrir junto com o Windows (atalho com icone na pasta Inicializar).
REM Para desfazer: Win+R, digite shell:startup e apague "Tokanner".
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0criar_atalho.ps1" -Local Startup
pause
