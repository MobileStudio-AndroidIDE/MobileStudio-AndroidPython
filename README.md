# MobileStudio-AndroidPython #

A Python 3.13 package ecosystem for Android ARM64 ("aarch64" / "arm64-v8a"), designed for MobileStudio.

### Project Goal ###

Build and distribute 50+ Python packages for Android ARM64, supporting pip-compatible installation through GitHub Releases.

MobileStudio uses this repository as its official Python package distribution source.

### Architecture ###

MobileStudio-AndroidPython/
├── recipes/              # Package build recipes (recipe.yaml + build.sh)
├── build/                # Cross-compilation helpers
├── compatibility/        # Python version and package compatibility metadata
├── scripts/              # Build, test, and release automation scripts
├── tools/                # android_bundle.py (Android app embedding)
├── client/android/       # PyBridge.java (NDK integration bridge)
├── dist/                 # Built wheels (gitignored)
├── build-work/           # Build intermediates (gitignored)
└── docs/

### Quick Start ###

**Prerequisites**

- Android NDK r28 or later (installed at "$HOME/Android/Sdk/ndk/28.2.13676358")
- Android SDK with Command-line Tools
- Python 3.12 or later on the host machine (for build scripts)
- GitHub CLI ("gh") authenticated with your GitHub account

**Phase 1: Build Python 3.13 for Android ARM64**

export ANDROID_HOME=$HOME/Android/Sdk
bash build-android-python.sh

This cross-compiles CPython 3.13 for "aarch64-linux-android28" using Android NDK r28c.

**Output:**
"$HOME/AndroidPython/bin/python3.13" *(ARM64 ELF executable)*

**Phase 2: Build Packages**

bash scripts/build-all.sh

Builds all package recipes in "recipes/" and places the resulting wheels in "dist/".

**Phase 3: Run Tests**

QEMU (User-Mode Emulation):

bash scripts/test-qemu.sh

Physical Android Device:

bash scripts/test-device.sh

**Phase 4: Publish a Release**

bash scripts/generate-checksums.sh
bash scripts/publish-release.sh --tag v0.1.0

Package Status

See ""compatibility/package-status.json"" (compatibility/package-status.json) for the build and compatibility status of all 56 candidate packages.

Category| Count
Pure Python Packages| 31
Native Extension Packages (C/C++)| 25
Unsupported Packages| 3 (uvloop, numba, torch)

pip Package Index

Platform: Android ARM64 · CPython 3.13

Packages are installed directly through pip using the custom package index.

For detailed instructions, see ""docs/PIP_INDEX.md"" (docs/PIP_INDEX.md).

$PY/bin/python3.13 -m pip install \
  --cert "$PY/lib/python3.13/site-packages/certifi/cacert.pem" \
  --index-url https://raw.githubusercontent.com/MobileStudio-AndroidIDE/MobileStudio-AndroidPython/main/simple/ \
  numpy pandas matplotlib

Package Distribution

- 100+ prebuilt wheels are available through the GitHub Release "android-arm64-py313-v1".
- Supported package sources and build methods:
  - Pure Python wheels from PyPI
  - Chaquopy wheel retagging ("android_24" → "android_28")
  - Native compilation using Android NDK r28
  - Rust-based builds using Maturin
- The "simple/" directory provides a PEP 503-compliant package index.
- SHA-256 checksums for distributed packages are recorded in "wheelhouse/MANIFEST.json".

Embedding Python in Android Applications

See ""docs/android_embed.md"" (docs/android_embed.md) for instructions on bundling the Python runtime into an APK.

The embedding architecture uses:

- "jniLibs/" for native libraries
- "assets/python/" for Python runtime files
- "PyBridge.java" for communication through an NDJSON-based bridge

**License**

This project is licensed under the Apache License 2.0.

See ""LICENSE"" (LICENSE) for details.

Individual Python packages retain their respective licenses. Users and distributors are responsible for complying with each package's licensing requirements.

Release Index

Prebuilt wheels are distributed through GitHub Releases with SHA-256 checksums.

releases/
├── v0.1.0/
│   ├── index.json
│   ├── checksums.sha256
│   └── wheels/

MobileStudio's package installer reads "index.json" to verify package versions and Android ABI compatibility before downloading packages.
