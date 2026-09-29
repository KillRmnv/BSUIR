# check.ps1 — синтаксическая проверка .picpro-файлов через C#-чекер (лаба 3).
# Использование:
#   .\check.ps1                 — проверить корректные примеры examples/lang/*.picpro
#   .\check.ps1 --errors        — проверить примеры с ошибками examples/errors/*/*.picpro
#   .\check.ps1 <файлы...>      — проверить указанные файлы
# Требует dotnet SDK 8+ и доступ к NuGet (пакет Antlr4.Runtime.Standard).
param([string[]]$Files)

$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$root = Split-Path -Parent $here

if (-not (Get-Command dotnet -ErrorAction SilentlyContinue)) {
    Write-Error "Нет dotnet в PATH (нужен .NET SDK 8+)"
    exit 2
}

if ($Files.Count -eq 0) {
    $Files = Get-ChildItem "$root/examples/lang/*.picpro" | ForEach-Object { $_.FullName }
} elseif ($Files.Count -eq 1 -and $Files[0] -eq '--errors') {
    $Files = Get-ChildItem "$root/examples/errors" -Recurse -Filter *.picpro | ForEach-Object { $_.FullName }
}

& dotnet run --project $here -- $Files
exit $LASTEXITCODE
