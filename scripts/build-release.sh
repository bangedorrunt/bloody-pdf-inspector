#!/usr/bin/env bash
# Build the optimized release binary: LTO + PGO trained on the fixture corpus.
# Usage: scripts/build-release.sh [output]   (default: ./pdf_inspector)
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUT="${1:-$ROOT/pdf_inspector}"
export PATH="$HOME/.blood/bin:$PATH"

PROFDATA_BIN="${LLVM_PROFDATA:-}"
if [ -z "$PROFDATA_BIN" ]; then
  if command -v llvm-profdata >/dev/null 2>&1; then
    PROFDATA_BIN="$(command -v llvm-profdata)"
  elif command -v xcrun >/dev/null 2>&1; then
    PROFDATA_BIN="$(xcrun --find llvm-profdata 2>/dev/null || true)"
  fi
fi
if [ -z "$PROFDATA_BIN" ] || [ ! -x "$PROFDATA_BIN" ]; then
  echo "llvm-profdata not found; falling back to LTO-only release build" >&2
  (cd "$ROOT" && blood build pdf_inspector.main -o "$OUT" --release --lto full)
  exit 0
fi

PGO_DIR="$(mktemp -d "${TMPDIR:-/tmp}/pdfi-pgo.XXXXXX")"
trap 'rm -rf "$PGO_DIR"' EXIT
INSTRUMENTED="$PGO_DIR/pdf_inspector_pgo"

echo "building instrumented binary..." >&2
(cd "$ROOT" && blood build pdf_inspector.main -o "$INSTRUMENTED" --release --lto full --pgo "generate=$PGO_DIR")

echo "training on fixtures..." >&2
for f in "$ROOT"/fixtures/*.pdf; do
  "$INSTRUMENTED" detect --json "$f" >/dev/null 2>&1 || true
done
for f in "$ROOT"/fixtures/*.pdf; do
  "$INSTRUMENTED" pdf2md --raw "$f" >/dev/null 2>&1 || true
done

"$PROFDATA_BIN" merge -o "$PGO_DIR/default.profdata" "$PGO_DIR"/*.profraw

echo "building final PGO+LTO binary..." >&2
(cd "$ROOT" && blood build pdf_inspector.main -o "$OUT" --release --lto full --pgo "use=$PGO_DIR/default.profdata")
echo "built $OUT" >&2
