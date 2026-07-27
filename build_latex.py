#!/usr/bin/env python3
"""Build LaTeX source and compile PDF for Déliviathan — T1 : Nous sommes les gardiens."""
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
    for line in body.split('\n'):
        s = line.strip()
        if s == '---':
            result.append(r'\scenebreak')
        elif s.startswith('> **Note de l\'auteur.**'):
            note = s.replace('> **Note de l\'auteur.** ', '')
            result.append(r'\footnote{' + note + '}')
        elif s == '':
            result.append('')
        else:
            # Escape LaTeX special chars
            s = s.replace('\\', r'\textbackslash{}')
            s = s.replace('{', r'\{').replace('}', r'\}')
            s = s.replace('_', r'\_')
            s = s.replace('^', r'\^{}')
            s = s.replace('~', r'\textasciitilde{}')
            # Italic for *text*
            s = re.sub(r'\*([^*]+)\*', r'\\textit{\1}', s)
            # Bold for **text**
            s = re.sub(r'\*\*([^*]+)\*\*', r'\\textbf{\1}', s)
            # Em dashes
            s = s.replace('—', '---')
            # Quotes
            s = s.replace('"', "''")
            s = re.sub(r"'(?=\w)", '`', s)
            result.append(s)
    return '\n'.join(result)

# Build chapters_content.tex
chapters = []
acts = [
    (range(1, 7), 'ACTE I : L\'ILLUSION', 'act1_illusion.png'),
    (range(7, 13), 'ACTE II, 1RE PARTIE : LES FISSURES', 'cathedrale_verre.png'),
    (range(13, 19), 'ACTE II, 2E PARTIE : L\'ÉCRASEMENT', 'dileviathan.png'),
    (range(19, 25), 'ACTE III : LE CHOIX', 'bouton_noir.png'),
]

with open(OUT_MD, 'w') as out:
    for ch_range, act_name, act_illu in acts:
        out.write(f'\n\\chapter*{{{act_name}}}\n')
        illu_path = f'{COVERS_DIR}/{act_illu}'
        if os.path.exists(illu_path):
            out.write(f'\n\\begin{{center}}\n\\includegraphics[width=0.8\\textwidth]{{{illu_path}}}\n\\end{{center}}\n\n')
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
            # Filter out author note lines from body
            clean_body = '\n'.join(l for l in body.split('\n') if not l.strip().startswith('> **Note'))
            latex_body = md_to_latex(clean_body)
            out.write(latex_body + '\n')

print(f"Chapters content written: {OUT_MD}")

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
\\usepackage{lettrine}
\\usepackage{tocloft}
\\setlength{\\cftchapnumwidth}{3em}
\\renewcommand{\\cftchapfont}{\\normalsize}
\\renewcommand{\\cftchappagefont}{\\normalsize}

\setstretch{1.12}
\setlength{\parindent}{1.5em}
\setlength{\parskip}{0pt}
\setcounter{DefaultLines}{2}

\pagestyle{fancy}
\fancyhf{}
\fancyhead[LE]{\small\textsc{0.92}}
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
  pdftitle={0.92},
  pdfauthor={Christophe Wiest},
  pdfsubject={Roman},
  hidelinks
}

\begin{document}

\frontmatter

% Cover page
\thispagestyle{empty}
\newgeometry{margin=0pt}
''' + (r'\noindent\includegraphics[width=\paperwidth,height=\paperheight]{' + COVERS_DIR + r'/cover.png}' if os.path.exists(COVERS_DIR + '/cover.png') else '') + r'''
\restoregeometry
\clearpage

% Title page
\thispagestyle{empty}
\begin{center}
\vspace*{2in}

{\Huge\textbf{0.92}}\\[0.3in]

{\large\textsc{Déliviathan}}\\[0.15in]

{\small\textit{— Cycle —}}\\[0.25in]

{\Large Nous sommes les gardiens}\\[0.3in]

{\small\textit{Tome 1}}\\[0.5in]

{\small------\quad* * *\quad------}\\[0.5in]

{\large\textit{Roman}}\\[1in]

{\Large Christophe Wiest}\\[1.5in]

\end{center}
\clearpage

% Table of contents
\tableofcontents
\clearpage

\mainmatter

\input{chapters_content.tex}

\backmatter

\thispagestyle{empty}
\vspace*{3in}
\begin{center}
{\small------\quad* * *\quad------}\\[0.3in]
{\small\textit{Les graines poussaient.}}
\end{center}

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
