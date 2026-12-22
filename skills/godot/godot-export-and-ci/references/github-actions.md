# GitHub Actions workflow for a Godot 4 project

Save as `.github/workflows/build.yml`. It downloads the official Godot build and export templates from the
`godotengine/godot` GitHub releases, caches them, imports the project, runs the headless tests, exports three
presets and uploads each build as an artifact. Preset names must match `export_presets.cfg` exactly.

Set `GODOT_VERSION` to the project's exact version (patch included). For pre-releases use the status
(`beta2`, `rc1`) in `GODOT_STATUS`; those builds are published on the `godotengine/godot-builds` releases instead,
so change the download URL accordingly.

```yaml
name: build

on:
  push:
    branches: [main]
  pull_request:
  workflow_dispatch:

env:
  GODOT_VERSION: "4.4.1"        # sample: must match the editor version used for the project
  GODOT_STATUS: "stable"
  GAME_NAME: "game"             # sample output file name

jobs:
  build:
    runs-on: ubuntu-24.04
    steps:
      - uses: actions/checkout@v4
        with:
          lfs: true             # harmless if the repo does not use Git LFS

      - name: Cache Godot and export templates
        id: godot-cache
        uses: actions/cache@v4
        with:
          path: |
            ~/godot-bin
            ~/.local/share/godot/export_templates/${{ env.GODOT_VERSION }}.${{ env.GODOT_STATUS }}
          key: godot-${{ env.GODOT_VERSION }}-${{ env.GODOT_STATUS }}-linux-x86_64

      - name: Download Godot and export templates
        if: steps.godot-cache.outputs.cache-hit != 'true'
        run: |
          set -euo pipefail
          TAG="${GODOT_VERSION}-${GODOT_STATUS}"
          BASE="https://github.com/godotengine/godot/releases/download/${TAG}"
          TPL_DIR="$HOME/.local/share/godot/export_templates/${GODOT_VERSION}.${GODOT_STATUS}"
          mkdir -p "$HOME/godot-bin" "$TPL_DIR"
          cd "$HOME/godot-bin"
          curl -fsSL -o godot.zip "${BASE}/Godot_v${TAG}_linux.x86_64.zip"
          unzip -q godot.zip
          mv "Godot_v${TAG}_linux.x86_64" godot
          chmod +x godot
          curl -fsSL -o templates.tpz "${BASE}/Godot_v${TAG}_export_templates.tpz"
          unzip -q templates.tpz                      # extracts a templates/ folder
          mv templates/* "$TPL_DIR/"
          rm -rf templates templates.tpz godot.zip

      - name: Add Godot to PATH
        run: echo "$HOME/godot-bin" >> "$GITHUB_PATH"

      - name: Import project
        run: godot --headless --path . --import

      - name: Run tests
        run: godot --headless --path . --script res://tests/run_tests.gd

      - name: Export
        run: |
          set -euo pipefail
          mkdir -p build/linux build/windows build/web
          godot --headless --path . --export-release "Linux" "build/linux/${GAME_NAME}.x86_64" 2>&1 | tee export.log
          godot --headless --path . --export-release "Windows Desktop" "build/windows/${GAME_NAME}.exe" 2>&1 | tee -a export.log
          godot --headless --path . --export-release "Web" build/web/index.html 2>&1 | tee -a export.log
          test -s "build/linux/${GAME_NAME}.x86_64"
          test -s "build/windows/${GAME_NAME}.exe"
          test -s build/web/index.html
          if grep -q "^ERROR:" export.log; then echo "Export logged errors"; exit 1; fi

      - uses: actions/upload-artifact@v4
        with:
          name: ${{ env.GAME_NAME }}-linux
          path: build/linux
      - uses: actions/upload-artifact@v4
        with:
          name: ${{ env.GAME_NAME }}-windows
          path: build/windows
      - uses: actions/upload-artifact@v4
        with:
          name: ${{ env.GAME_NAME }}-web
          path: build/web
```

Notes:

- Pin action versions to the newest major available when you add the file; `@v4` is shown here.
- The `grep "^ERROR:"` gate is strict; if a known harmless error appears (for example a missing optional icon tool
  on 4.4 Windows exports), filter that line explicitly rather than removing the gate.
- If the project has no tests yet, delete the "Run tests" step instead of letting it fail.
- macOS exports need code signing secrets and are usually run on `macos-latest` with a separate job.

## Optional: deploy the single-threaded web build to GitHub Pages

Add a second job. Repository Settings > Pages > Source must be "GitHub Actions". This only works for
single-threaded web exports (`variant/thread_support=false`), because GitHub Pages cannot send COOP/COEP headers.

```yaml
  deploy-web:
    needs: build
    if: github.ref == 'refs/heads/main'
    runs-on: ubuntu-24.04
    permissions:
      pages: write
      id-token: write
    environment:
      name: github-pages
      url: ${{ steps.deploy.outputs.page_url }}
    steps:
      - uses: actions/download-artifact@v4
        with:
          name: ${{ env.GAME_NAME }}-web
          path: web
      - uses: actions/upload-pages-artifact@v3
        with:
          path: web
      - id: deploy
        uses: actions/deploy-pages@v4
```

## Android signing in CI (sketch)

Store the keystore as a base64 secret, decode it in a step, and set:

```yaml
    env:
      GODOT_ANDROID_KEYSTORE_RELEASE_PATH: ${{ runner.temp }}/release.keystore
      GODOT_ANDROID_KEYSTORE_RELEASE_USER: ${{ secrets.ANDROID_KEY_ALIAS }}
      GODOT_ANDROID_KEYSTORE_RELEASE_PASSWORD: ${{ secrets.ANDROID_KEY_PASSWORD }}
```

Android exports also need the Android SDK and a JDK on the runner. If the preset uses a Gradle build, add
`--install-android-build-template` to the export command itself:
`godot --headless --path . --install-android-build-template --export-release "Android" build/android/game.apk`.
