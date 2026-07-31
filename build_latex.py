#!/usr/bin/env python3
"""Build LaTeX source and compile PDF for Diléviathan — T1 : Nous sommes les gardiens."""
import os, re, shutil

BASE = "/root/autonovel"
CHAPTERS_DIR = f"{BASE}/chapters"
COVERS_DIR = f"{BASE}/covers"
OUT_DIR = f"{BASE}/typeset"
OUT_MD = f"{OUT_DIR}/chapters_content.tex"
OUT_PDF = f"{BASE}/Deliviathan_Nous_sommes_les_gardiens.pdf"

os.makedirs(OUT_DIR, exist_ok=True)

def md_to_latex(body):
    """Convert markdown chapter content to LaTeX."""
    result = []
    past_header = False  # True after citation/date, before content
    for line in body.split('\n'):
        s = line.strip()
        
        # Empty line
        if s == '':
            result.append('')
            continue
        
        # Scene break
        if s == '---':
            result.append(r'\scenebreak')
            continue
        
        # Author note — convert single long line to footnote
        if s.startswith('> **Note de l\'auteur.**'):
            note = s.replace('> **Note de l\'auteur.** ', '')
            # Escape LaTeX special chars in footnote text
            note = note.replace('\\', r'\textbackslash{}')
            note = note.replace('{', r'\{').replace('}', r'\}')
            note = note.replace('_', r'\_')
            note = note.replace('^', r'\^{}')
            note = note.replace('~', r'\textasciitilde{}')
            note = note.replace('&', r'\&')
            note = note.replace('%', r'\%')
            note = note.replace('$', r'\$')
            note = note.replace('#', r'\#')
            # Bold first
            note = re.sub(r'\*\*([^*]+)\*\*', r'\\textbf{\1}', note)
            # Italic
            note = re.sub(r'\*([^*]+)\*', r'\\textit{\1}', note)
            # Em dashes
            note = note.replace('—', '---')
            result.append(r'\footnote{' + note + '}')
            continue
        
        # Citation blockquote — lines starting with > 
        if s.startswith('>'):
            text = s[1:].strip()
            
            # Skip empty blockquote lines
            if not text:
                continue
            
            # Escape LaTeX special chars
            text = text.replace('\\', r'\textbackslash{}')
            text = text.replace('{', r'\{').replace('}', r'\}')
            text = text.replace('_', r'\_')
            text = text.replace('^', r'\^{}')
            text = text.replace('~', r'\textasciitilde{}')
            text = text.replace('&', r'\&')
            text = text.replace('%', r'\%')
            text = text.replace('$', r'\$')
            text = text.replace('#', r'\#')
            # Bold first
            text = re.sub(r'\*\*([^*]+)\*\*', r'\\textbf{\1}', text)
            # Italic
            text = re.sub(r'\*([^*]+)\*', r'\\textit{\1}', text)
            # Em dashes
            text = text.replace('—', '---')
            # Guillemets
            text = text.replace('"', "''")
            text = re.sub(r"'(?=\w)", '`', text)
            
            if text.startswith('—') or text.startswith('--'):
                # Attribution line
                result.append(r'\begin{flushright}\small ' + text + r'\end{flushright}')
            else:
                # Quote text — right-aligned epigraph
                result.append(r'\begin{flushright}\small\itshape ' + text + r'\end{flushright}')
            continue
        
        # Regular line — escape and convert
        if not past_header:
            # First regular line after citation/date → add spacing
            result.append(r'\bigskip')
            past_header = True
        
        s = s.replace('\\', r'\textbackslash{}')
        s = s.replace('{', r'\{').replace('}', r'\}')
        s = s.replace('_', r'\_')
        s = s.replace('^', r'\^{}')
        s = s.replace('~', r'\textasciitilde{}')
        s = s.replace('&', r'\&')
        s = s.replace('%', r'\%')
        s = s.replace('$', r'\$')
        s = s.replace('#', r'\#')
        # Bold first (must be before italic to catch **N**)
        s = re.sub(r'\*\*([^*]+)\*\*', r'\\textbf{\1}', s)
        # Italic
        s = re.sub(r'\*([^*]+)\*', r'\\textit{\1}', s)
        # Em dashes
        s = s.replace('—', '---')
        # Quotes
        s = s.replace('"', "''")
        s = re.sub(r"'(?=\w)", '`', s)
        result.append(s)
    
    return '\n'.join(result)


def annexes_to_latex(path):
    """Convert annexes.md to LaTeX."""
    with open(path) as f:
        lines = f.readlines()
    
    result = []
    in_table = False
    
    for line in lines:
        s = line.rstrip()
        
        # Skip separator lines
        if s.strip() == '---':
            result.append(r'\bigskip')
            continue
        
        # Skip generation date line
        if s.strip().startswith('*Généré le'):
            continue
        
        # Tables
        if s.startswith('|') and s.endswith('|'):
            cells = [c.strip() for c in s.split('|')[1:-1]]
            if not in_table:
                # First table line — determine if header separator
                if all('-' in c for c in cells):
                    # Header separator, skip
                    continue
                # Start table
                cols = '|'.join(['l'] * len(cells))
                result.append(r'\begin{longtable}{' + cols + '}')
                result.append(r'\hline')
                # Header cells
                header = ' & '.join(cells)
                result.append(header)
                result.append(r'\hline')
                result.append(r'\endhead')
                in_table = True
            else:
                if all('-' in c for c in cells):
                    continue  # skip separator
                row = ' & '.join(cells)
                result.append(row)
            continue
        else:
            if in_table:
                result.append(r'\hline')
                result.append(r'\end{longtable}')
                result.append('')
                in_table = False
        
        if not s:
            result.append('')
            continue
        
        # Headers
        if s.startswith('#### '):
            text = s[5:].strip()
            # Convert markdown bold/italic
            text = re.sub(r'\*\*([^*]+)\*\*', r'\\textbf{\1}', text)
            text = re.sub(r'\*([^*]+)\*', r'\\textit{\1}', text)
            result.append(r'\bigskip')
            result.append(r'\textbf{' + text + '}')
            result.append('')
            continue
        elif s.startswith('### '):
            text = s[4:].strip()
            text = re.sub(r'\*\*([^*]+)\*\*', r'\\textbf{\1}', text)
            text = re.sub(r'\*([^*]+)\*', r'\\textit{\1}', text)
            result.append(r'\bigskip')
            result.append(r'\textit{' + text + '}')
            result.append('')
            continue
        elif s.startswith('## '):
            text = s[3:].strip()
            text = re.sub(r'\*\*([^*]+)\*\*', r'\\textbf{\1}', text)
            text = re.sub(r'\*([^*]+)\*', r'\\textit{\1}', text)
            if result:
                result.append(r'\bigskip')
            result.append(r'{\centering\large\itshape ' + text + r'\par}')
            result.append('')
            continue
        elif s.startswith('# '):
            # Skip level-1 headers (already handled by \chapter*{Annexes})
            continue
        
        # Regular text — convert bold/italic
        text = s
        text = text.replace('\\\\', r'\textbackslash{}')
        text = text.replace('{', r'\{').replace('}', r'\}')
        # If this is a bold field (starts with **...) and previous line wasn't blank, add blank line
        if re.match(r'\*\*[^*]+:\*\*', s.strip()):
            if result and result[-1] != '' and not result[-1].endswith(r'\textbf{'):
                result.append('')
        text = re.sub(r'\*\*([^*]+)\*\*', r'\\textbf{\1}', text)
        text = re.sub(r'\*([^*]+)\*', r'\\textit{\1}', text)
        text = text.replace('~', r'\textasciitilde{}')
        text = text.replace('—', '---')
        text = text.replace('"', "''")
        text = re.sub(r"'(?=\w)", '`', text)
        result.append(text)
    
    # Close any open table
    if in_table:
        result.append(r'\hline')
        result.append(r'\end{longtable}')
    
    return '\n'.join(result)


# Build chapters_content.tex
chapters = []
acts = [
    (range(1, 6), 'Partie I : Le Miroir'),
    (range(6, 13), 'Partie II : L\'Archipel'),
    (range(13, 20), 'Partie III : Les Graines'),
    (range(20, 25), 'Partie IV : La Cathédrale'),
]

with open(OUT_MD, 'w') as out:
    for ch_range, act_name in acts:
        out.write(f'\n\\chapter*{{{act_name}}}\n')
        out.write('\\addcontentsline{toc}{chapter}{' + act_name + '}\n\n')
        
        for ch_num in ch_range:
            fn = f'ch_{ch_num:03d}_fr.md' if ch_num >= 10 else f'ch_0{ch_num}_fr.md'
            fpath = f'{CHAPTERS_DIR}/{fn}'
            if not os.path.exists(fpath):
                continue
            
            with open(fpath) as f:
                text = f.read()
            
            lines = text.split('\n')
            title = lines[0].replace('# ', '')
            body = '\n'.join(lines[1:])
            
            out.write(f'\n\\chapter{{{title}}}\n')
            latex_body = md_to_latex(body)
            out.write(latex_body + '\n')

print(f"Chapters content written: {OUT_MD}")

# Build annexes content
ANNEXES_SRC = f"{BASE}/annexes.md"
ANNEXES_OUT = f"{OUT_DIR}/annexes_content.tex"
if os.path.exists(ANNEXES_SRC):
    annexes_latex = annexes_to_latex(ANNEXES_SRC)
    with open(ANNEXES_OUT, 'w') as f:
        f.write(annexes_latex)
    print(f"Annexes content written: {ANNEXES_OUT}")
else:
    print("⚠️  No annexes.md found")
    ANNEXES_OUT = None

# Now create the main .tex file
tex = r'''\documentclass[11pt, openany]{book}

\usepackage[paperwidth=5.5in, paperheight=8.5in, inner=0.85in, outer=0.65in, top=0.75in, bottom=0.85in]{geometry}
\usepackage{microtype}
\usepackage{setspace}
\usepackage{parskip}
\usepackage{graphicx}
\usepackage{fancyhdr}
\usepackage{titlesec}
\usepackage{hyperref}
\usepackage{lettrine}
\usepackage{csquotes}
\usepackage{longtable}
\usepackage[T1]{fontenc}
\usepackage{eso-pic}
\renewcommand{\contentsname}{Sommaire}

% Shorter footnote rule (from left to half page)
\renewcommand{\footnoterule}{\vspace*{-3pt}\noindent\hrule width 0.5\textwidth\vspace*{2.6pt}}

% Suppress chapter numbers from TOC
\makeatletter
\renewcommand{\l@chapter}[2]{%
  \@dottedtocline{0}{0em}{0em}{\textnormal{#1}}{\textnormal{#2}}%
}
\makeatother

% No blank pages anywhere
\let\cleardoublepage\clearpage

\setstretch{1.12}
\setlength{\parindent}{1.5em}
\setlength{\parskip}{0pt}
\setcounter{DefaultLines}{2}

\pagestyle{fancy}
\fancyhf{}
\fancyhead[LE]{\small\textsc{Diléviathan}}%
\fancyhead[RO]{\small\textit{\leftmark}}
\fancyfoot[C]{\thepage}
\renewcommand{\headrulewidth}{0pt}

\fancypagestyle{plain}{
  \fancyhf{}
  \fancyfoot[C]{\thepage}
  \renewcommand{\headrulewidth}{0pt}
}

\newcommand{\scenebreak}{
  \par\vspace{0.6\baselineskip}
  \noindent\hfil{\small\symbol{"2022}\quad\symbol{"2022}\quad\symbol{"2022}}\hfil
  \par\vspace{0.6\baselineskip}
}

\renewcommand{\thechapter}{\Roman{chapter}}
\titleformat{\chapter}[display]
  {\normalfont\centering}
  {\vspace*{1in}\footnotesize\textsc{chapitre \thechapter}}
  {4pt}
  {\Large\itshape}
  [\vspace{8pt}{\small--- * * * ---}\vspace{0.5in}]

\titlespacing*{\chapter}{0pt}{0pt}{0pt}
\renewcommand{\chaptermark}[1]{\markboth{#1}{}}

\hypersetup{
  pdftitle={Diléviathan — Nous sommes les gardiens},
  pdfauthor={Christophe Wiest},
  pdfsubject={Roman},
  hidelinks
}

\begin{document}

% Cover page — full bleed (eso-pic places at absolute page coordinates)
\thispagestyle{empty}
\null
\AddToShipoutPictureFG*{%
  \AtPageLowerLeft{%
    \includegraphics[width=\paperwidth,height=\paperheight]{/root/autonovel/covers/cover.png}}%
}
\clearpage

% Title page
\thispagestyle{empty}
\begin{center}
\vspace*{2in}

{\Huge\textbf{DILÉVIATHAN}}\\[0.3in]

{\Huge\itshape Nous sommes les gardiens}\\[0.3in]

{\small\itshape Tome 1}\\[0.5in]

{\small--- * * * ---}\\[0.5in]

{\Large Christophe Wiest}\\[1.5in]

\end{center}
\clearpage

% Table of contents
\bgroup
\makeatletter
\renewcommand{\numberline}[1]{}
\makeatother
\tableofcontents
\egroup
\clearpage

% Preface — one page
\pagenumbering{arabic}
\thispagestyle{plain}
\chapter*{Note de l'auteur}
\addcontentsline{toc}{chapter}{Note de l'auteur}

\small

Ce roman est une fiction. Les mécanismes qu'il décrit ne le sont pas : saturation cognitive, fusion de l'État et des géants de la technologie, dissolution du débat public dans le flux algorithmique.

\medskip

L'idée du \textit{Diléviathan} me vient des travaux d'Asma Mhalla, politologue et autrice de \textit{Cyberpunk : Le nouveau système totalitaire} (Seuil, 2026). Elle forge ce mot-valise en contractant \textit{digital} et \textit{Léviathan}. Il désigne l'alliance du \textit{Big State} et du \textit{Big Tech} : un pouvoir hybride qui ne s'exerce plus par la loi mais par l'architecture des systèmes qui captent notre attention, formatent nos perceptions, court-circuitent notre capacité à penser seuls.

\medskip

Le \textit{Diléviathan}, c'est le moment où la politique devient une fonctionnalité applicative. Où chaque citoyen est électeur, produit et soldat d'une guerre cognitive continue. Où la démocratie garde sa forme, urnes, campagnes, débats, mais perd sa substance, remplacée par un simulacre administré depuis des data-centers.

\medskip

Ce roman transpose ces idées dans une France présidentielle de 2027. Gabriel Moreau est un candidat qui découvre que le jeu est truqué depuis le début. Ce n'est pas un héros. C'est un homme qui refuse de consentir. Les concepts sont d'Asma Mhalla, qui nous invite à regarder ce qui est déjà là. Que ce livre reste une fiction.

\clearpage

% Colophon page
\thispagestyle{empty}
\null\vfill
\begin{center}
\small\itshape
Ce texte a été écrit avec l'aide d'une intelligence artificielle Open Source — Mistral NeMo. L'histoire, les idées et les mots sont miens ; la machine m'assistait pour construire un arc romanesque cohérent.
\end{center}
\vfill
\begin{center}
\textbf{Christophe Wiest}\\[2pt]
\small Juillet 2026
\end{center}
\vfill

\makeatletter\@mainmattertrue\makeatother

\input{chapters_content.tex}

\backmatter

% Closing page
\thispagestyle{empty}
\vspace*{3in}
\begin{center}
{\small------\quad* * *\quad------}\\[0.3in]
{\small\textit{Les graines poussaient.}}
\end{center}
\clearpage

% Annexes
''' + (f'\\chapter*{{Annexes}}\n\\addcontentsline{{toc}}{{chapter}}{{Annexes}}\n\\input{{{ANNEXES_OUT}}}\n' if ANNEXES_OUT else '') + r'''
\end{document}
'''

with open(f'{OUT_DIR}/novel.tex', 'w') as f:
    f.write(tex)
print(f"TeX template written: {OUT_DIR}/novel.tex")

# Compile PDF
print("\nCompiling PDF (pass 1)...")
os.chdir(OUT_DIR)
os.system(f'pdflatex -interaction=nonstopmode novel.tex 2>&1 | tail -5')
print("Compiling PDF (pass 2 for TOC)...")
os.system(f'pdflatex -interaction=nonstopmode novel.tex 2>&1 | tail -5')

# Copy result
pdf_src = f'{OUT_DIR}/novel.pdf'
if os.path.exists(pdf_src):
    shutil.copy(pdf_src, OUT_PDF)
    size = os.path.getsize(OUT_PDF)
    print(f"\n✅ PDF generated: {OUT_PDF} ({size/1024:.0f} KB)")
else:
    print(f"\n❌ PDF not found at {pdf_src}")
    # Check logs
    log = f'{OUT_DIR}/novel.log'
    if os.path.exists(log):
        errors = [l for l in open(log).readlines() if 'Error' in l or 'error' in l.lower()]
        for e in errors[:10]:
            print(f"  {e.strip()}")
