#!/usr/bin/env bash
set -euo pipefail

cd /workspace

flutter --version
flutter pub get --enforce-lockfile
flutter analyze
flutter test
flutter build apk --debug
