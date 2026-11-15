#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
GO="${GO:-$ROOT/build/toolchain/go/bin/go}"
OUTPUT="$ROOT/android/app/src/main/jniLibs"

build_arch() {
    local android_arch="$1"
    local go_arch="$2"
    local destination="$OUTPUT/$android_arch"
    mkdir -p "$destination"
    CGO_ENABLED=0 GOOS=linux GOARCH="$go_arch" "$GO" -C "$ROOT/quic-transport" build -trimpath -ldflags='-s -w' -o "$destination/libquicrelay.so" ./cmd/quic-relay-client
    CGO_ENABLED=0 GOOS=linux GOARCH="$go_arch" "$GO" -C "$ROOT/quic-transport" build -trimpath -ldflags='-s -w' -o "$destination/libtlsrelay.so" ./cmd/tls-relay-client
}

build_arch arm64-v8a arm64
build_arch x86_64 amd64
