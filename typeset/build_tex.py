#!/usr/bin/env python3
"""Build LaTeX source from chapter files."""
import re
import os
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))
from novel import get_title  # noqa: E402

CHAPTERS_DIR = str(BASE_DIR / "chapters")
OUT_DIR = str(BASE_DIR / "typeset")
AUTHOR = os.environ.get("AUTONOVEL_AUTHOR", "Claude Hermes")

def latex_escape(t):
    t = t.replace('&', '\\&')
    t = t.replace('%', '\\%')
    t = t.replace('$', '\\$')
    t = t.replace('#', '\\#')
    t = t.replace('_', '\\_')
    return t

def md_to_latex(body):
    result = []
    for line in body.split('\n'):
        s = line.strip()
        if s == '---':
            result.append('\n\\scenebreak\n')
        elif s == '':
            result.append('')
        else:
            s = re.sub(r'(?<!\*)\*([^*]+)\*(?!\*)', r'\\textit{\1}', s)
            s = latex_escape(s)
            s = s.replace('\u2014', '---')
            s = s.replace('\u2013', '--')
            s = s.replace('\u201c', '``')
            s = s.replace('\u201d', "''")
            s = s.replace('\u2018', '`')
            s = s.replace('\u2019', "'")
            s = s.replace('\u2026', '\\ldots{}')
            # Convert straight ASCII quotes to LaTeX open/close
            # " at start of line or after space/punctuation = open (``)
            # " elsewhere = close ('')
            s = re.sub(r'(?<=\s)"(?=\w)', '``', s)    # space then "word
            s = re.sub(r'^"(?=\w)', '``', s)            # line-start "word
            s = re.sub(r'(?<=\w)"(?=[\s.,;:!?\-])', "''", s)  # word" then punct/space
            s = re.sub(r'(?<=\w)"$', "''", s)           # word" at line-end
            s = re.sub(r'(?<=[\.\?\!])"', "''", s)      # punctuation" 
            # Catch any remaining straight quotes (open if after space, close otherwise)
            s = re.sub(r'(?<=\s)"', '``', s)
            s = re.sub(r'"(?=\s)', "''", s)
            s = re.sub(r'^"', '``', s)
            result.append(s)
    return '\n'.join(result)

def make_drop_cap(latex_body):
    """Extract first paragraph and wrap first letter in lettrine."""
    lines = latex_body.split('\n')
    first_para = []
    rest_start = 0
    found = False
    
    for i, l in enumerate(lines):
        if not found and l.strip():
            found = True
        if found:
            if l.strip() == '' or l.strip().startswith('\\scenebreak'):
                rest_start = i
                break
            first_para.append(l)
        else:
            rest_start = i + 1
    
    if not first_para:
        return latex_body
    
    para_text = ' '.join(first_para)
    rest = '\n'.join(lines[rest_start:])
    
    if len(para_text) < 2:
        return latex_body
    
    first_letter = para_text[0]
    after_first = para_text[1:]
    
    # Find the rest of the first word to put in the lettrine second arg
    # e.g. "Once she woke" -> lettrine{O}{nce} she woke
    space_idx = after_first.find(' ')
    if space_idx > 0:
        word_rest = after_first[:space_idx]
        para_rest = after_first[space_idx:]
    else:
        word_rest = after_first
        para_rest = ""
    
    drop = f"\\lettrine[lines=2, lhang=0.1, nindent=0.2em]{{{first_letter}}}{{{word_rest}}}{para_rest}"
    return drop + '\n\n' + rest

def chapter_numbers():
    nums = []
    for name in os.listdir(CHAPTERS_DIR):
        m = re.match(r"ch_(\d+)\.md$", name)
        if m:
            nums.append(int(m.group(1)))
    return sorted(nums)


chapters_tex = []
for n in chapter_numbers():
    path = os.path.join(CHAPTERS_DIR, f"ch_{n:02d}.md")
    with open(path) as f:
        text = f.read()
    
    lines = text.strip().split('\n')
    title_line = lines[0].lstrip('# ').strip()
    body = '\n'.join(lines[1:]).strip()
    
    if ': ' in title_line:
        label, subtitle = title_line.split(': ', 1)
    else:
        label, subtitle = title_line, ""
    
    chapter_name = subtitle if subtitle else label
    latex_body = md_to_latex(body)
    latex_body = make_drop_cap(latex_body)
    
    # Check for chapter ornament (prefer vector PDF over raster PNG)
    art_base = os.path.dirname(CHAPTERS_DIR)
    pdf_path = os.path.join(art_base, "art", "pdf", f"ornament_ch{n:02d}.pdf")
    png_path = os.path.join(art_base, "art", f"ornament_ch{n:02d}.png")
    ornament_tex = ""
    ornament_file = None
    if os.path.exists(pdf_path):
        ornament_file = pdf_path
    elif os.path.exists(png_path):
        ornament_file = png_path
    if ornament_file:
        ornament_tex = (
            f"\\begin{{center}}\n"
            f"\\includegraphics[width=0.8in]{{{ornament_file}}}\n"
            f"\\end{{center}}\n"
            f"\\vspace{{0.15in}}\n"
        )
    
    chapters_tex.append(f"\\chapter{{{latex_escape(chapter_name)}}}\n\n{ornament_tex}{latex_body}\n")
    print(f"  {n:2d}. {title_line}")

content = '\n\\clearpage\n\n'.join(chapters_tex)

with open(os.path.join(OUT_DIR, "chapters_content.tex"), 'w') as f:
    f.write(content)

# Write title/author macros derived from seed.txt for novel.tex to use.
book_title = get_title()
metadata = (
    f"\\newcommand{{\\booktitle}}{{{latex_escape(book_title)}}}\n"
    f"\\newcommand{{\\bookauthor}}{{{latex_escape(AUTHOR)}}}\n"
)
with open(os.path.join(OUT_DIR, "metadata.tex"), 'w') as f:
    f.write(metadata)

print(f"\nWrote {len(chapters_tex)} chapters to typeset/chapters_content.tex")
print(f"Wrote title/author macros to typeset/metadata.tex ({book_title!r} / {AUTHOR!r})")
