@echo off
REM Cria um atalho na pasta Inicializar do Windows para abrir o TokenController ao ligar o PC.
REM Para desfazer: apague "TokenController.lnk" em  shell:startup
set "DIR=%~dp0"
set "LNK=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\TokenController.lnk"
for /f "delims=" %%i in ('where pythonw 2^>nul') do if not defined PYW set "PYW=%%i"
if not defined PYW (
  echo pythonw nao encontrado no PATH. Instale o Python pelo python.org marcando "Add to PATH".
  pause
  exit /b 1
)
powershell -NoProfile -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut('%LNK%'); $s.TargetPath='%PYW%'; $s.Arguments='\"%DIR%TokenController.pyw\"'; $s.WorkingDirectory='%DIR%'; $s.Save()"
echo Pronto: o TokenController vai abrir junto com o Windows.
pause
