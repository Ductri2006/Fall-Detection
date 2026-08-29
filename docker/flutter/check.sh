#!/usr/bin/env bash
set -euo pipefail

source_dir="${SOURCE_DIR:-/source}"
workspace_dir="${WORKSPACE_DIR:-/workspace}"
artifact_dir="${ARTIFACT_DIR:-/artifacts}"

# Run Flutter against an isolated copy so Linux-generated metadata never reaches the host.
tar \
  --directory "$source_dir" \
  --exclude='./.dart_tool' \
  --exclude='./.flutter-plugins' \
  --exclude='./.flutter-plugins-dependencies' \
  --exclude='./.git' \
  --exclude='./.idea' \
  --exclude='./.pytest_cache' \
  --exclude='./.superpowers' \
  --exclude='./.venv' \
  --exclude='./.vscode' \
  --exclude='./.worktrees' \
  --exclude='./ai_pipeline' \
  --exclude='./android/.gradle' \
  --exclude='./android/app/.cxx' \
  --exclude='./android/local.properties' \
  --exclude='./build' \
  --exclude='./coverage' \
  --exclude='./ios/Flutter/Generated.xcconfig' \
  --exclude='./ios/Flutter/flutter_export_environment.sh' \
  --create \
  --file - \
  . | tar --directory "$workspace_dir" --extract --file -

cd "$workspace_dir"

flutter --version
flutter pub get --enforce-lockfile
flutter analyze

mapfile -t test_targets < <(
  find test -type f -name '*_test.dart' ! -path 'test/goldens/*' -print
)
flutter test "${test_targets[@]}"
flutter build apk --debug

apk_output="$artifact_dir/app/outputs/flutter-apk/app-debug.apk"
mkdir -p "$(dirname "$apk_output")"
cp build/app/outputs/flutter-apk/app-debug.apk "$apk_output"
