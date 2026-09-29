#!/bin/bash
# check.sh — синтаксическая проверка .picpro-файлов через C#-чекер (лаба 3).
# Использование:
#   ./check.sh                 — проверить корректные примеры examples/lang/*.picpro
#   ./check.sh --errors        — проверить примеры с ошибками examples/errors/*/*.picpro
#   ./check.sh <файлы...>      — проверить указанные файлы
# Требует dotnet SDK 8+ и доступ к NuGet (пакет Antlr4.Runtime.Standard).
# Код возврата: 0 — ошибок нет, 1 — найдены синтаксические ошибки.
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/.." && pwd)"

if ! command -v dotnet >/dev/null 2>&1; then
    echo "Нет dotnet в PATH (нужен .NET SDK 8+)" >&2; exit 2
fi

if [ $# -eq 0 ]; then
    set -- "$ROOT"/examples/lang/*.picpro
elif [ "${1:-}" = "--errors" ]; then
    shopt -s globstar
    set -- "$ROOT"/examples/errors/**/*.picpro
fi

dotnet run --project "$HERE" -- "$@"
