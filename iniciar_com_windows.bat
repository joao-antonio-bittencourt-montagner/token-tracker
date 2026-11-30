@echo off
REM Faz o TokenController abrir junto com o Windows (atalho com icone na pasta Inicializar).
REM Para desfazer: Win+R, digite shell:startup e apague "TokenController".
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\criar_atalho.ps1" -Local Startup
pause
