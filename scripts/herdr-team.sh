#!/usr/bin/env bash
# Buka tab "team" di space "qr-notifier" (Herdr app): Engineer (kiri), Ops (kanan atas), PM (kanan bawah).
# Space belum ada -> dibuat. Space sudah ada -> tab "team" ditambahkan. Tab "team" sudah ada -> cuma difokuskan.
set -euo pipefail
DIR="$(cd "$(dirname "$0")/.." && pwd)"
NAME="qr-notifier"
ENG_ARGV='["claude","--agent","engineer","-n","engineer"]'

space=$(herdr-app ls | jq -r --arg n "$NAME" '.spaces[] | select(.name==$n) | .id' | head -1)

if [[ -n "$space" ]]; then
  team=$(herdr-app ls | jq -r --arg s "$space" '.spaces[] | select(.id==$s) | .tabs[] | select(.name=="team") | .id' | head -1)
  if [[ -n "$team" ]]; then
    herdr-app do space.select --id "$space" >/dev/null
    herdr-app do tab.select --id "$team" >/dev/null
    echo "Tab team sudah ada di space $NAME, difokuskan."; exit 0
  fi
  herdr-app do space.select --id "$space" >/dev/null
  eng=$(herdr-app do tab.new --space "$space" --name "team" --folder "$DIR" --argv "$ENG_ARGV")
  new_space=0
else
  eng=$(herdr-app do space.new --name "$NAME" --folder "$DIR" --argv "$ENG_ARGV")
  space=$(jq -r '.space' <<<"$eng")
  herdr-app do tab.rename --id "$(jq -r '.tab' <<<"$eng")" --name "team" >/dev/null
  new_space=1
fi

eng_pane=$(jq -r '.pane // empty' <<<"$eng")
[[ -z "$eng_pane" ]] && eng_pane=$(herdr-app status | jq -r '.focused_pane')

ops=$(herdr-app do pane.split --pane "$eng_pane" --direction right \
  --argv '["claude","--agent","ops","-n","ops"]')
ops_pane=$(jq -r '.pane' <<<"$ops")

pm=$(herdr-app do pane.split --pane "$ops_pane" --direction down \
  --argv '["claude","--agent","product","-n","pm"]')
pm_pane=$(jq -r '.pane' <<<"$pm")

herdr-app do pane.rename --pane "$eng_pane" --name "🛠 Engineer" >/dev/null
herdr-app do pane.rename --pane "$ops_pane" --name "🚀 Ops"      >/dev/null
herdr-app do pane.rename --pane "$pm_pane"  --name "📋 PM"       >/dev/null
# Engineer dapat porsi lebih lebar
herdr-app do pane.resize --pane "$eng_pane" --direction right --px 160 >/dev/null || true
herdr-app do pane.focus --pane "$eng_pane" >/dev/null

# Space baru: tambah tab kedua untuk server dev & shell biasa
if [[ "$new_space" == 1 ]]; then
  herdr-app do tab.new --space "$space" --name "dev" --folder "$DIR" --focus false >/dev/null
fi
echo "Siap: tab team di space $NAME ($space)"
