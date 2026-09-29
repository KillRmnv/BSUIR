#!/bin/bash
# check.sh — семантическая проверка .picpro-файлов (лаба 4).
# Использование:
#   ./check.sh                 — проверить корректные примеры examples/lang/*.picpro
#   ./check.sh --errors        — проверить примеры с ошибками examples/semerrors/*/*.picpro
#   ./check.sh <файлы...>      — проверить указанные файлы
# Требует dotnet SDK 8+ и доступ к NuGet (пакет Antlr4.Runtime.Standard).
# Код возврата: 0 — ошибок нет, 1 — найдены ошибки.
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
    set -- "$ROOT"/examples/semerrors/**/*.picpro
fi

dotnet run --project "$HERE" -- "$@"
