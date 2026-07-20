#!/usr/bin/env python3
"""Clean, careful patching of autonovel files to use api_client."""
import os, re

BASE = "/root/autonovel"

# Each entry: (filename, import_after, find_call_func, replace_calls_list)
# replace_calls_list: list of (old_call_pattern, new_call_pattern)
patches = [
    ("draft_chapter.py", None,
     'def call_writer(prompt, max_tokens=16000):',
     [('call_writer(prompt, max_tokens=16000)', 'call_model(prompt, role="writer", max_tokens=16000)'),
      ('call_writer(prompt, max_tokens=4000)', 'call_model(prompt, role="writer", max_tokens=4000)'),
      ('call_writer(prompt)', 'call_model(prompt, role="writer")')]),
    
    ("evaluate.py", None,
     'def call_judge(prompt, max_tokens=2000):',
     [('call_judge(prompt, max_tokens=8192)', 'call_model(prompt, role="judge", max_tokens=8192)'),
      ('call_judge(prompt, max_tokens=2000)', 'call_model(prompt, role="judge", max_tokens=2000)'),
      ('call_judge(prompt, max_tokens=4000)', 'call_model(prompt, role="judge", max_tokens=4000)')]),
    
    ("review.py", None,
     'def call_opus(prompt, max_tokens=8000):',
     [('call_opus(prompt, max_tokens=8000)', 'call_model(prompt, role="review", max_tokens=8000)'),
      ('call_opus(prompt)', 'call_model(prompt, role="review")')]),
    
    ("seed.py", None,
     'def call_writer(prompt, max_tokens=4000):',
     [('call_writer(prompt, max_tokens=4000)', 'call_model(prompt, role="writer", max_tokens=4000)'),
      ('call_writer(prompt)', 'call_model(prompt, role="writer")')]),
    
    ("gen_world.py", None,
     'def call_writer(prompt, max_tokens=16000):',
     [('call_writer(prompt)', 'call_model(prompt, role="writer")')]),
    
    ("gen_characters.py", None,
     'def call_writer(prompt, max_tokens=16000):',
     [('call_writer(prompt)', 'call_model(prompt, role="writer")')]),
    
    ("gen_outline.py", None,
     'def call_writer(prompt, max_tokens=16000):',
     [('call_writer(prompt)', 'call_model(prompt, role="writer")')]),
    
    ("gen_outline_part2.py", None,
     'def call_writer(prompt, max_tokens=16000):',
     [('call_writer(prompt)', 'call_model(prompt, role="writer")')]),
    
    ("gen_canon.py", None,
     'def call_writer(prompt, max_tokens=16000):',
     [('call_writer(prompt)', 'call_model(prompt, role="writer")')]),
    
    ("gen_revision.py", None,
     'def call_writer(prompt, max_tokens=16000):',
     [('call_writer(prompt)', 'call_model(prompt, role="writer")')]),
    
    ("adversarial_edit.py", None,
     'def call_judge(prompt, max_tokens=8000):',
     [('call_judge(prompt, max_tokens=8000)', 'call_model(prompt, role="judge", max_tokens=8000)')]),
    
    ("compare_chapters.py", None,
     'def call_judge(prompt, max_tokens=4000):',
     [('call_judge(prompt, max_tokens=4000)', 'call_model(prompt, role="judge", max_tokens=4000)')]),
    
    ("gen_art_directions.py", None,
     'def call_claude(prompt, max_tokens=3000):',
     [('call_claude(prompt, max_tokens=3000)', 'call_model(prompt, role="writer", max_tokens=3000)')]),
    
    ("gen_audiobook_script.py", None,
     'def call_claude(prompt, max_tokens=8000):',
     [('call_claude(prompt, max_tokens=8000)', 'call_model(prompt, role="writer", max_tokens=8000)')]),
    
    ("reader_panel.py", None,
     'def call_reader(reader_key, arc_summary):',
     []),  # Complex call - will handle manually
    
    ("voice_fingerprint.py", None,
     'def call_writer(prompt, max_tokens=2000):',
     [('call_writer(prompt, max_tokens=2000)', 'call_model(prompt, role="writer", max_tokens=2000)')]),
    
    ("build_arc_summary.py", None,
     'def call_writer(prompt, max_tokens=4000):',
     [('call_writer(prompt, max_tokens=4000)', 'call_model(prompt, role="writer", max_tokens=4000)')]),
    
    ("build_outline.py", None,
     'def call_model(prompt, max_tokens=1500):',
     [('call_model(prompt, max_tokens=1500)', 'call_model(prompt, role="writer", max_tokens=1500)')]),
    
    ("gen_brief.py", None,
     'def call_writer(prompt, max_tokens=8000):',
     [('call_writer(prompt, max_tokens=8000)', 'call_model(prompt, role="writer", max_tokens=8000)')]),
    
    ("run_drafts.py", None,
     'def call_writer(prompt, max_tokens=16000):',
     [('call_writer(prompt)', 'call_model(prompt, role="writer")')]),
    
    ("gen_art.py", None,
     'def call_claude(prompt, max_tokens=1500):',
     [('call_claude(prompt, max_tokens=1500)', 'call_model(prompt, role="writer", max_tokens=1500)')]),
    
    ("run_pipeline.py", None,
     None,
     []),  # Just needs import
    
    ("main.py", None, None, []),  # Just needs import
    ("apply_cuts.py", None, None, []),  # Just needs import
    ("gen_cover_composite.py", None, None, []),
    ("gen_cover_print.py", None, None, []),
    ("gen_audiobook.py", None, None, []),
]

# Also the ANTHROPIC_API_KEY check fixes
api_key_checks = {
    "seed.py": (
        'if not ANTHROPIC_API_KEY:',
        'api_key = os.environ.get(get_api_key_var(), "")\n    if not api_key:'
    ),
    "review.py": (
        'if not API_KEY:',
        'api_key = os.environ.get(get_api_key_var(), "")\n    if not api_key:'
    ),
}

import_statements_after = [
    "from dotenv import load_dotenv",
    "load_dotenv(BASE_DIR / \".env\", override=True)",
    "load_dotenv(BASE_DIR / \".env\")",
]

def patch_file(fname, call_func_def, call_replacements):
    fpath = os.path.join(BASE, fname)
    with open(fpath) as f:
        text = f.read()
    
    lines = text.split('\n')
    new_lines = []
    skipping = False
    skip_depth = 0
    import_added = False
    api_key_import_added = False
    
    for i, line in enumerate(lines):
        stripped = line.rstrip()
        indent = len(line) - len(line.lstrip())
        
        # Check if we need to skip the old call function
        if call_func_def and call_func_def in stripped:
            skipping = True
            skip_depth = indent
            continue
        
        if skipping:
            next_is_less_indented = False
            if stripped:
                next_indent = len(line) - len(line.lstrip())
                if next_indent <= skip_depth and stripped != '':
                    if stripped.startswith('def ') or stripped.startswith('#') or stripped.startswith('"""') or stripped.startswith("'''"):
                        skipping = False
                    elif stripped.startswith(('import ', 'from ', 'return', 'pass', 'WRITER', 'CHAPTERS', 'BASE_DIR')):
                        pass  # Might be code at module level
                    else:
                        skipping = False
                else:
                    continue
            else:
                continue
        
        # Add import after load_dotenv
        if not import_added:
            if 'load_dotenv' in stripped:
                new_lines.append(line)
                # Check next line
                if i + 1 < len(lines):
                    next_line = lines[i + 1]
                    if next_line.strip() == '':
                        new_lines.append(next_line)  # blank line
                        i += 1  # will be incremented by loop
                new_lines.append('from api_client import call_model, get_api_key_var')
                import_added = True
                continue
        
        new_lines.append(line)
    
    text = '\n'.join(new_lines)
    
    # Apply call replacements
    for old, new in call_replacements:
        text = text.replace(old, new)
    
    # Fix API key checks
    if fname in api_key_checks:
        old, new = api_key_checks[fname]
        text = text.replace(old, new)
    
    with open(fpath, 'w') as f:
        f.write(text)
    
    return fname


def verify():
    import py_compile
    ok, fail = [], []
    for fname in sorted(os.listdir(BASE)):
        if not fname.endswith('.py') or fname in ('api_client.py', 'patch_all.py', 'fix_imports.py', 'fix_imports2.py', 'pf.py'):
            continue
        fpath = os.path.join(BASE, fname)
        try:
            py_compile.compile(fpath, doraise=True)
            ok.append(fname)
        except py_compile.PyCompileError as e:
            fail.append((fname, str(e)[:150]))
    
    print(f"\n{'='*50}")
    print(f"OK: {len(ok)}  FAIL: {len(fail)}")
    for f, e in fail:
        print(f"  ✗ {f}: {e}")


# Run patches
for fname, _, call_func_def, call_repls in patches:
    try:
        patch_file(fname, call_func_def, call_repls)
        print(f"  ✓ {fname}")
    except Exception as e:
        print(f"  ✗ {fname}: {e}")

verify()
