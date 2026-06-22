#!/usr/bin/env bash
# Compila los documentos LaTeX a PDF.
# Uso: bash build.sh
set -e
cd "$(dirname "$0")"
export PATH="$PATH:/c/Users/OStormesan/AppData/Local/Programs/MiKTeX/miktex/bin/x64"

for doc in resumen_hueihue diagrama_hueihue; do
  echo "-> compilando $doc.tex"
  pdflatex -interaction=nonstopmode -halt-on-error "$doc.tex" > /dev/null
  # Segunda pasada para resolver TOC / referencias
  pdflatex -interaction=nonstopmode -halt-on-error "$doc.tex" > /dev/null
  rm -f "$doc.aux" "$doc.log" "$doc.out" "$doc.toc"
  echo "   OK -> $doc.pdf"
done
