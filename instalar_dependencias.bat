@echo off
REM Instala as dependencias do TokenController (PySide6 = interface Qt).
cd /d "%~dp0"
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
echo.
echo Baixando uma copia do PySide6 para Linux em .preview_wheels\ (so para o Claude renderizar previas do visual; pode apagar depois)...
python -m pip download PySide6-Essentials --only-binary=:all: --platform manylinux_2_28_x86_64 --python-version 3.10 --implementation cp -d .preview_wheels
echo.
echo Pronto.
pause
