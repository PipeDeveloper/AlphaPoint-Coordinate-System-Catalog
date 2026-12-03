#!/usr/bin/env bash
# Reconstruye la base publicada por PROJ, comprobando el commit y la lista SQL oficial.
set -euo pipefail
source_dir=$(realpath "${1:?ruta al checkout de OSGeo/PROJ 9.9.0}")
dest=$(realpath -m "${2:-.build/proj}")
expected=1df2be61c0e4732aa1326126113776b291ae7657
test "$(git -C "$source_dir" rev-parse HEAD)" = "$expected"
mkdir -p "$dest"
tmp=$(mktemp -d "$dest/build.XXXXXXXX")
trap 'rm -rf "$tmp"' EXIT
cd "$source_dir/data"
cmake -DALL_SQL_IN="$tmp/all.sql" -DEXE_SQLITE3="$(command -v sqlite3)" \
  -DPROJ_DB="$tmp/proj.db" -DPROJ_VERSION=9.9.0 -DPROJ_DB_CACHE_DIR="$tmp/cache" \
  -DPROJ_DB_SQL_EXPECTED_MD5="$(cat sql/proj.db.sql.expected.md5)" -DDATA_BINARY_DIR="$tmp" \
  -P generate_proj_db.cmake
mv "$tmp/proj.db" "$dest/proj.db"
