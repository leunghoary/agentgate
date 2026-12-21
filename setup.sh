#!/bin/sh
set -eu
cd "$(dirname "$0")"
export DOTNET_CLI_TELEMETRY_OPTOUT=1
if [ ! -x .venv/bin/python ]; then
  python3 -m venv --without-pip .venv
fi
dotnet build roslyn/AgentGate.Roslyn.csproj -c Release -p:NuGetAudit=false --configfile NuGet.Config
