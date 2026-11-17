#!/usr/bin/env bash
# Open a patch in a fresh plugdata instance, wait, then close that instance.
# Usage: run_pd.sh patch.pd seconds
P="$(cygpath -w "$(realpath "$1")")"
before=$(powershell -NoProfile -Command "(Get-Process plugdata -ErrorAction SilentlyContinue).Id" | tr -d '\r')
"/c/Program Files/plugdata/plugdata.exe" "$P" > "${1%.pd}.console.txt" 2>&1 &
timeout "$2" tail -f /dev/null
after=$(powershell -NoProfile -Command "(Get-Process plugdata -ErrorAction SilentlyContinue).Id" | tr -d '\r')
for id in $after; do echo "$before" | grep -qw "$id" || taskkill //PID $id //F >/dev/null; done
