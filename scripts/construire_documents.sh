#!/usr/bin/env bash
# Produit les PDF et la présentation. Nécessite pandoc, weasyprint et (pour le PDF des diapositives) LibreOffice.
set -euo pipefail
cd "$(dirname "$0")/../livrables"
(cd rapport && pandoc rapport_academique.md -o rapport_academique.pdf --pdf-engine=weasyprint --css=style.css --toc --toc-depth=2 --mathml)
for doc in guide matrice_conformite demo; do
  pandoc "$doc.md" -o "$doc.pdf" --pdf-engine=weasyprint --css=rapport/style.css
done
pandoc presentation.md -o presentation.pptx --slide-level=1
command -v libreoffice >/dev/null && libreoffice --headless --convert-to pdf presentation.pptx >/dev/null
echo "Documents produits dans $(pwd)"
