#!/usr/bin/env bash
set -euo pipefail
test "$TAG" = "v$(cat VERSION)"
git merge-base --is-ancestor "$GITHUB_SHA" origin/main
if git show-ref --verify --quiet "refs/tags/$TAG"; then
  test "$(git rev-parse "refs/tags/$TAG^{commit}")" = "$(git rev-parse "$GITHUB_SHA^{commit}")"
fi

# Un reintento verifica una versión publicada y reanuda una carga en borrador.
state=$(gh release list --limit 1000 --json tagName,isDraft,isLatest)
draft=$(jq -r --arg tag "$TAG" '.[] | select(.tagName == $tag) | .isDraft' <<< "$state")
latest=$(jq -r '.[] | select(.isLatest) | .tagName' <<< "$state")
if [[ -n "$latest" ]]; then
  newest=$(printf '%s\n' "$latest" "$TAG" | sort -V | tail -1)
  test "$newest" = "$TAG" || { echo "Existe una versión estable posterior: $latest" >&2; exit 1; }
fi
if [[ "$draft" == false ]]; then
  echo "La versión ya está publicada. Se verificará el contenido público."
  exit 0
fi
if [[ -z "$draft" ]]; then
  gh release create "$TAG" --draft --target "$GITHUB_SHA" --title "Alpha Point $TAG" \
    --notes "Catálogo de sistemas de coordenadas proyectados en WKT2:2019. El índice catalogo.json detalla los países, las versiones de las fuentes y los SHA-256 de los archivos."
else
  test "$(gh release view "$TAG" --json targetCommitish --jq .targetCommitish)" = "$GITHUB_SHA"
fi
assets=(dist/*.json dist/*.zip dist/NOTICE.txt)
if [[ -f dist/definitions/EPSG/20049.prj ]]; then
  assets+=(dist/definitions/EPSG/20049.prj)
fi
gh release upload "$TAG" "${assets[@]}" --clobber
gh release edit "$TAG" --draft=false --latest
