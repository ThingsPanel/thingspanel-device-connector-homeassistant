#!/usr/bin/env bash
set -euo pipefail
umask 077
[[ "${GITHUB_ACTIONS:-}" == true && "${RUNNER_OS:-}" == Linux && "${RUNNER_ARCH:-}" == X64 ]]
[[ "$(id -u)" == 0 && "$TP819_PROJECT" =~ ^tp819-ci-[0-9]+-[0-9]+$ ]]
[[ "$TP819_LAB_DIR" == "$RUNNER_TEMP/$TP819_PROJECT/stack" && "$TP819_EVIDENCE" == "$RUNNER_TEMP/$TP819_PROJECT/evidence" ]]
CI=$(cd "$(dirname "$0")" && pwd -P)
BASE=$(dirname "$TP819_LAB_DIR")
HA="$TP819_PROJECT-ha"
MARKET="$TP819_PROJECT-market"
mkdir -m 700 -p "$TP819_LAB_DIR" "$TP819_EVIDENCE" "$BASE/private" "$BASE/ha"
E="$TP819_EVIDENCE/acceptance.txt"; : > "$E"; STAGE=init
note(){ printf '%s\n' "$*" | tee -a "$E"; }
step(){ STAGE="$1"; shift; note "START $STAGE"; "$@" > "$BASE/private/$STAGE.log" 2>&1; note "PASS $STAGE"; }
finish(){
  rc=$?; set +e
  if ((rc)); then
    note "FAIL $STAGE exit=$rc; private logs withheld"
    if [[ "$STAGE" == ha-automation ]]; then grep -E '^(PASS|GATE|DIAG) [A-Za-z0-9_ .,:+-]+$' "$BASE/private/$STAGE.log" | tee -a "$E" || true; fi
  fi
  docker rm -f "$HA" "$MARKET" >/dev/null 2>&1 || true
  if [[ -f "$TP819_LAB_DIR/docker-compose.yml" && -f "$TP819_LAB_DIR/.env" ]]; then
    (cd "$TP819_LAB_DIR" && docker compose down --volumes --remove-orphans) >/dev/null 2>&1 || true
  fi
  rm -rf -- "$BASE/private" "$TP819_LAB_DIR" "$BASE/ha"
  exit "$rc"
}
trap finish EXIT
note 'W33 stock CE and official Home Assistant Core automation synthetic observations only'
git init -q "$BASE/private/installer-source"
git -C "$BASE/private/installer-source" remote add origin https://github.com/ThingsPanel/thingspanel-installer.git
step fetch-official-release git -C "$BASE/private/installer-source" fetch --depth=1 origin refs/tags/v1.4.10
actual=$(git -C "$BASE/private/installer-source" rev-parse 'FETCH_HEAD^{commit}')
[[ "$actual" == a2c8b50b8caea78b704056494ee2a0445151c03b ]]
git -C "$BASE/private/installer-source" archive "$actual" | tar -xf - -C "$TP819_LAB_DIR"
note "PASS exact stock installer $actual"
cd "$TP819_LAB_DIR"
step prepare-stack python3 "$CI/prepare_stack.py" "$PWD"
# No live market requests: only mock fixture under the isolated Compose network.
python3 - <<'PYTHON'
from pathlib import Path
p=Path('docker-compose.yml');s=p.read_text()
needle='    - GOTP_LOG_LEVEL=error'
assert s.count(needle)==1
p.write_text(s.replace(needle,needle+'\n    - GOTP_MARKET_BASE_URL=http://w33-market:8081'))
PYTHON
step native-prepare python3 config/native/prepare.py
step pull-official docker compose pull
step native-bootstrap python3 config/native/prepare.py --bootstrap
step start-stack docker compose up -d --pull never --wait --wait-timeout 360
step verify-platform python3 config/native/prepare.py --verify
step market-config docker compose exec -T backend sh -ec 'test "$GOTP_MARKET_BASE_URL" = http://w33-market:8081'
# The fixture receives no real account/market token and never forwards requests.
step market-fixture docker run -d --name "$MARKET" --network "${TP819_PROJECT}_thingspanel_network" --network-alias w33-market -p 127.0.0.1:58189:8081 -v "$CI/template_market_fixture.py:/app/fixture.py:ro" --read-only --cap-drop ALL python:3.12-alpine python /app/fixture.py
step stock-api-version python3 -c 'import urllib.request,json; r=json.load(urllib.request.urlopen("http://127.0.0.1:58140/api/v1/sys_version",timeout=15)); assert r["data"]["version"]=="v1.4.9"'
cat > "$BASE/ha/configuration.yaml" <<'YAML'
homeassistant:
  name: W33 isolated synthetic review
  time_zone: UTC
http:
  server_host: 127.0.0.1
  server_port: 58188
config:
frontend:
automation: !include automations.yaml
YAML
{ printf '%s\n' '- id: w33_melcloud_ata_review' '  initial_state: false'; sed 's/^/  /' "$CI/ata-automation.example.yaml"; } > "$BASE/ha/automations.yaml"
HA_IMAGE=ghcr.io/home-assistant/home-assistant@sha256:3e06d6aec5abf77c46687be7b432c917c0fb89945146e677e0ad996e4dc1957c
step pull-ha docker pull "$HA_IMAGE"
step start-ha docker run -d --name "$HA" --network host -v "$BASE/ha:/config" "$HA_IMAGE"
step ha-automation python3 "$CI/ha_acceptance.py"
grep -E '^PASS [A-Za-z0-9_ .,:+-]+$' "$BASE/private/ha-automation.log" | tee -a "$E"
