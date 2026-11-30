# Receita do PyInstaller para gerar dist\TokenController.exe (um arquivo, sem console).
# Use scripts\gerar_exe.bat, que prepara o ambiente e roda:  pyinstaller --noconfirm --clean TokenController.spec

import os
import re

from PyInstaller.utils.win32.versioninfo import (FixedFileInfo, StringFileInfo, StringStruct, StringTable,
                                                 VarFileInfo, VarStruct, VSVersionInfo)

ROOT = os.path.abspath(SPECPATH)
with open(os.path.join(ROOT, "tokencontroller", "__init__.py"), encoding="utf-8") as fh:
    VERSION = re.search(r'__version__\s*=\s*"([^"]+)"', fh.read()).group(1)
nums = tuple(int(x) for x in (VERSION.split(".") + ["0"] * 4)[:4])

version_info = VSVersionInfo(
    ffi=FixedFileInfo(filevers=nums, prodvers=nums),
    kids=[
        StringFileInfo([StringTable("041604B0", [            # pt-BR, Unicode
            StringStruct("FileDescription", "TokenController - monitor de uso do Claude"),
            StringStruct("ProductName", "TokenController"),
            StringStruct("FileVersion", VERSION),
            StringStruct("ProductVersion", VERSION),
            StringStruct("OriginalFilename", "TokenController.exe"),
            StringStruct("LegalCopyright", "Licença MIT. Projeto não oficial, sem vínculo com a Anthropic."),
        ])]),
        VarFileInfo([VarStruct("Translation", [0x0416, 1200])]),
    ],
)

a = Analysis(
    [os.path.join(ROOT, "TokenController.pyw")],
    pathex=[ROOT],
    datas=[(os.path.join(ROOT, "tokencontroller", "resources"), os.path.join("tokencontroller", "resources"))],
    # a interface tkinter é só reserva para quando falta o PySide6; no .exe o PySide6 sempre vai junto
    excludes=["tkinter", "_tkinter", "tokencontroller.ui.tk"],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="TokenController",
    icon=os.path.join(ROOT, "tokencontroller", "resources", "icone.ico"),
    version=version_info,
    console=False,          # painel: sem janela preta de console
    upx=False,              # UPX costuma gerar falso positivo em antivírus
    debug=False,
    strip=False,
)
