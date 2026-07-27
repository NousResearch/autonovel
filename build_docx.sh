#!/bin/bash
# Build .docx of "Déliviathan — T1 : Nous sommes les gardiens"
set -e
cd /root/autonovel
BUILD="/tmp/novel_build"
rm -rf "$BUILD"
mkdir -p "$BUILD"

# Combine all chapters into one markdown
echo "Combinaison des 24 chapitres..."

OUTFILE="$BUILD/Deliviathan_Nous_sommes_les_gardiens.md"

# Title page
cat > "$OUTFILE" << 'TITLE'
% 0.92
% Déliviathan — Nous sommes les gardiens
% Christophe Wiest — Juillet 2026

\newpage
TITLE

for num in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20 21 22 23 24; do
    if [ "$num" -lt 10 ]; then f="ch_0${num}_fr.md"; else f="ch_0${num}_fr.md"; fi
    fpath="chapters/$f"
    if [ ! -f "$fpath" ]; then continue; fi
    
    # Get title
    title=$(head -1 "$fpath" | sed 's/^# //')
    echo "" >> "$OUTFILE"
    echo "$title" >> "$OUTFILE"
    echo "$(printf '=%.0s' $(seq 1 ${#title}))" >> "$OUTFILE"
    echo "" >> "$OUTFILE"
    
    # Add content, skip title line, filter out author notes
    tail -n +2 "$fpath" | grep -v "^> \*\*Note" >> "$OUTFILE"
    echo "" >> "$OUTFILE"
done

echo "Markdown: $(wc -c < "$OUTFILE") octets"

# Convert to docx via pandoc
echo "Generation .docx avec pandoc..."
cd "$BUILD"
pandoc "$OUTFILE" -o "Deliviathan_T1_Nous_sommes_les_gardiens.docx" \
    --toc \
    -V toc-title="Table des matières" \
    2>&1 || pandoc "$OUTFILE" -o "Deliviathan_T1_Nous_sommes_les_gardiens.docx" 2>&1

# Try OfficeCLI for better formatting
if [ -f "Deliviathan_T1_Nous_sommes_les_gardiens.docx" ]; then
    cp "Deliviathan_T1_Nous_sommes_les_gardiens.docx" /root/autonovel/
    echo "DOCX: /root/autonovel/Deliviathan_T1_Nous_sommes_les_gardiens.docx"
    ls -lh /root/autonovel/Deliviathan_T1_Nous_sommes_les_gardiens.docx
fi

# Also try PDF via pandoc with html intermediate
echo "Tentative PDF via pandoc HTML..."
pandoc "$OUTFILE" -o "Deliviathan_T1_Nous_sommes_les_gardiens.pdf" --pdf-engine=wkhtmltopdf 2>&1 && \
    cp "Deliviathan_T1_Nous_sommes_les_gardiens.pdf" /root/autonovel/ && \
    echo "PDF OK" || echo "PDF non disponible"

echo "Fichiers dans /root/autonovel/:"
ls -lh /root/autonovel/Deliviathan_T1_Nous_sommes_les_gardiens.* 2>/dev/null || true
