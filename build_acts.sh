#!/bin/bash
# Rebuild .docx with Act structure
set -e
cd /root/autonovel
BUILD="/tmp/novel_build2"
rm -rf "$BUILD"
mkdir -p "$BUILD"
OUTFILE="$BUILD/0.92.md"

# Title
cat > "$OUTFILE" << 'TITLE'
% 0.92
% Diléviathan — Nous sommes les gardiens
% Christophe Wiest — Juillet 2026

\newpage

# ACTE I : L'ILLUSION

TITLE

# Chapters 1-6
for num in 1 2 3 4 5 6; do
    f=$(printf "chapters/ch_0%d_fr.md" "$num")
    [ ! -f "$f" ] && continue
    title=$(head -1 "$f" | sed 's/^# //')
    echo "" >> "$OUTFILE"
    echo "## $title" >> "$OUTFILE"
    echo "" >> "$OUTFILE"
    tail -n +2 "$f" >> "$OUTFILE"
done

# Act II part 1
echo "" >> "$OUTFILE"
echo "\newpage" >> "$OUTFILE"
echo "" >> "$OUTFILE"
echo "# ACTE II : LA DESCENTE" >> "$OUTFILE"
echo "" >> "$OUTFILE"

# Chapters 7-13
for num in 7 8 9 10 11 12 13; do
    f=$(printf "chapters/ch_0%d_fr.md" "$num")
    [ ! -f "$f" ] && continue
    title=$(head -1 "$f" | sed 's/^# //')
    echo "" >> "$OUTFILE"
    echo "## $title" >> "$OUTFILE"
    echo "" >> "$OUTFILE"
    tail -n +2 "$f" >> "$OUTFILE"
done

# Act II part 2
echo "" >> "$OUTFILE"
echo "\newpage" >> "$OUTFILE"
echo "" >> "$OUTFILE"
echo "# ACTE II : LA MACHINE SE REFERME" >> "$OUTFILE"
echo "" >> "$OUTFILE"

# Chapters 14-19
for num in 14 15 16 17 18 19; do
    f=$(printf "chapters/ch_0%d_fr.md" "$num")
    [ ! -f "$f" ] && continue
    title=$(head -1 "$f" | sed 's/^# //')
    echo "" >> "$OUTFILE"
    echo "## $title" >> "$OUTFILE"
    echo "" >> "$OUTFILE"
    tail -n +2 "$f" >> "$OUTFILE"
done

# Act III
echo "" >> "$OUTFILE"
echo "\newpage" >> "$OUTFILE"
echo "" >> "$OUTFILE"
echo "# ACTE III : LE CHOIX" >> "$OUTFILE"
echo "" >> "$OUTFILE"

# Chapters 20-24
for num in 20 21 22 23 24; do
    f=$(printf "chapters/ch_0%d_fr.md" "$num")
    [ ! -f "$f" ] && continue
    title=$(head -1 "$f" | sed 's/^# //')
    echo "" >> "$OUTFILE"
    echo "## $title" >> "$OUTFILE"
    echo "" >> "$OUTFILE"
    tail -n +2 "$f" >> "$OUTFILE"
done

echo "Markdown genere: $(wc -c < "$OUTFILE") octets"

# Convert to docx
cd "$BUILD"
pandoc 0.92.md -o "0.92_Le_Dileviathan.docx" --toc 2>&1
cp "0.92_Le_Dileviathan.docx" /root/autonovel/
echo ""
echo "Fichier: /root/autonovel/0.92_Le_Dileviathan.docx"
ls -lh /root/autonovel/0.92_Le_Dileviathan.docx
