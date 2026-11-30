# Cria atalhos do TokenController com o ícone próprio.
#   -Local Desktop   -> área de trabalho (padrão)
#   -Local Menu      -> menu Iniciar
#   -Local Startup   -> abrir junto com o Windows
# (com -File o PowerShell entrega "Desktop,Menu" como um texto so; por isso separamos aqui)
param([string]$Local = "Desktop")

$ErrorActionPreference = "Stop"
$locais = @($Local -split "[,; ]+" | Where-Object { $_ })
foreach ($l in $locais) {
    if ($l -notin @("Desktop", "Menu", "Startup")) {
        Write-Host "Local invalido: '$l' (use Desktop, Menu ou Startup)" -ForegroundColor Red
        exit 1
    }
}
$raiz = Split-Path -Parent $PSScriptRoot
$pyw  = Join-Path $raiz "TokenController.pyw"
$ico  = Join-Path $raiz "tokencontroller\resources\icone.ico"

# Prefere o Python do python.org. O da Microsoft Store (pasta WindowsApps) roda isolado e
# NAO enxerga a pasta %APPDATA%\Claude, onde o Claude Desktop grava o historico de uso.
function Test-Store($p) { return $p -match "\\WindowsApps\\" }
$candidatos = @()
$candidatos += Get-ChildItem "$env:LOCALAPPDATA\Programs\Python\Python3*\pythonw.exe" -ErrorAction SilentlyContinue | Sort-Object FullName -Descending | ForEach-Object { $_.FullName }
$candidatos += Get-ChildItem "$env:ProgramFiles\Python3*\pythonw.exe" -ErrorAction SilentlyContinue | Sort-Object FullName -Descending | ForEach-Object { $_.FullName }
$candidatos += Get-Command pythonw.exe -All -ErrorAction SilentlyContinue | ForEach-Object { $_.Source }
$pythonw = $candidatos | Where-Object { $_ -and -not (Test-Store $_) } | Select-Object -First 1
if (-not $pythonw) {
    $loja = $candidatos | Where-Object { $_ } | Select-Object -First 1
    Write-Host ""
    Write-Host "Nao achei o Python do python.org." -ForegroundColor Yellow
    Write-Host "O Python da Microsoft Store funciona, mas NAO consegue ler os percentuais de 5h/semanal"
    Write-Host "do Claude Desktop (o Windows isola apps da Store)."
    Write-Host "Instale: https://www.python.org/downloads/  (marque 'Add python.exe to PATH') e rode este .bat de novo."
    if (-not $loja) { exit 1 }
    Write-Host "Por enquanto vou criar o atalho com o Python da Store: $loja" -ForegroundColor Yellow
    $pythonw = $loja
}
Write-Host "Python usado: $pythonw"

$pastas = @{
    Desktop = [Environment]::GetFolderPath("Desktop")
    Menu    = [Environment]::GetFolderPath("Programs")
    Startup = [Environment]::GetFolderPath("Startup")
}
$shell = New-Object -ComObject WScript.Shell
foreach ($l in $locais) {
    $lnk = Join-Path $pastas[$l] "TokenController.lnk"
    $s = $shell.CreateShortcut($lnk)
    $s.TargetPath = $pythonw
    $s.Arguments = "`"$pyw`""
    $s.WorkingDirectory = $raiz
    $s.IconLocation = "$ico,0"
    $s.Description = "TokenController - monitor local de uso do Claude"
    $s.Save()
    Write-Host "Atalho criado: $lnk" -ForegroundColor Green
}
