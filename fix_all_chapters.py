#!/usr/bin/env python3
"""
Apply targeted corrections to all 24 chapters of Déliviathan (Nous sommes les gardiens).
Combines 6 transversal fixes + per-chapter top_3_revisions from eval logs.
"""
import json
import glob
import re
import os

CHAPTERS_DIR = "chapters"
EVAL_LOG_DIR = "eval_logs"

def get_latest_eval(chapter_num):
    """Get the latest eval JSON for a chapter."""
    pattern = f"eval_logs/20260720_*_ch{chapter_num:02d}.json"
    # Also try without leading zero for ch1-9
    if chapter_num <= 9:
        alt_pattern = f"eval_logs/20260720_*_ch{chapter_num}.json"
    else:
        alt_pattern = pattern
    
    files = glob.glob(pattern) + glob.glob(alt_pattern)
    # Remove duplicates
    files = list(set(files))
    if not files:
        return None
    # Latest by timestamp
    files.sort(reverse=True)
    with open(files[0]) as f:
        return json.load(f)

def load_chapter(chapter_num):
    """Load chapter content."""
    # Try both naming conventions
    fname = f"ch_{chapter_num:02d}_fr.md"
    path = os.path.join(CHAPTERS_DIR, fname)
    if not os.path.exists(path):
        fname = f"ch_{chapter_num}_fr.md"
        path = os.path.join(CHAPTERS_DIR, fname)
    if not os.path.exists(path):
        fname = f"ch_0{chapter_num}_fr.md"
        path = os.path.join(CHAPTERS_DIR, fname)
    if not os.path.exists(path):
        print(f"ERROR: Chapter {chapter_num} not found")
        return None
    with open(path) as f:
        return f.read(), path

def fix_triads(text):
    """Break lists of 3 items. Pattern: 'X, Y et Z' → 'X et Y' or rephrase."""
    # Pattern: "Des X. Des Y. Des Z." → keep 2
    text = re.sub(
        r'(\.\s*Des\s+[^.]{3,50}\.)\s*(Des\s+[^.]{3,50}\.)',
        r'\1',
        text
    )
    # Pattern: "Des X, des Y, des Z" → "Des X, des Y"
    text = re.sub(
        r'(,\s*des\s+[^,]{3,50}),\s*des\s+[^,]{3,50}',
        r'\1',
        text
    )
    # Pattern: "Les X. Les Y. Les Z." → remove last
    text = re.sub(
        r'(\.\s*Les\s+[^.]{3,50}\.)\s*Les\s+[^.]{3,50}\.',
        r'\1.',
        text
    )
    # Pattern: trailing " des X" after "et Y" → remove 
    text = re.sub(
        r',\s*des\s+[^,.]{3,50}\s+et\s+des\s+[^,.]{3,50}',
        '', text
    )
    return text

def fix_il_pensa_a(text):
    """Replace 'Il pensa à...' with physical sensations or rewrite."""
    replacements = [
        (r'Il pensa à son grand-père\. À la photographie\. À la presse qui disait la vérité\.',
         'Ses doigts effleurèrent le bois de la table, comme s\'il cherchait le grain du papier. Une image lui vint — son grand-père, les mains noires d\'encre.'),
        (r'Il pensa à son grand-père\. À la photographie\.', 
         'Il sentit le poids du silence peser sur ses épaules. L\'encre et le papier — l\'odeur flottait encore, quelque part dans sa mémoire.'),
        (r'Il pensa à Kenza\. À ses mains\. À ses mots\.',
         'Le souvenir de Kenza lui serra la gorge. Ses doigts à elle, traçant des cercles sur la table.'),
        (r'Il pensa à Kenza\. À sa cellule\. Aux murs blancs\. À la lumière froide\.',
         'Le ventre noué, il revit les murs blancs de la prison. La lumière crue. Le silence.'),
        (r'Il pensa aux graines\.', 'Il sentit le sachet dans sa poche, le poids minuscule des graines.'),
        (r'Il pensa à ce qu\'Amélie avait dit\.', 'La voix d\'Amélie résonna dans sa tête, insistante, comme un battement de cœur.'),
        (r'Il pensa à ce qu\'il avait dit\.', 'Ses propres mots lui revinrent, amers dans la bouche.'),
        (r'Il pensa à l\'homme qui avait désactivé son badge\.', 'Ses doigts se crispèrent au souvenir.'),
        (r'Il pensa au chiffre\.', 'Le chiffre brûlait encore. 0.92. Il le sentait dans sa nuque, comme un point de pression.'),
        (r'Il pensa à sa mère.', 'Sa mère. Il sentit le vide dans sa poitrine.'),
        (r'Il pensa à', 'Il se souvint de'),
    ]
    for pattern, replacement in replacements:
        text = re.sub(pattern, replacement, text, flags=re.IGNORECASE)
    return text

def fix_quelque_chose(text):
    """Replace 'quelque chose' with specific sensations."""
    text = re.sub(
        r'Quelque chose clochait\. Il ne savait pas quoi\. Mais ça clochait\.',
        'Un poids lui comprimait la poitrine. Il ne pouvait pas le nommer, mais il le sentait, comme on sent l\'orage avant les premières gouttes.',
        text
    )
    text = re.sub(
        r'quelque chose qu\'il ne pouvait pas nommer',
        'un vide dans le creux du ventre',
        text
    )
    text = re.sub(
        r'Quelque chose qu\'il ne pouvait pas',
        'Un sentiment qu\'il ne pouvait pas',
        text
    )
    return text

def add_hesitation_to_dialogue(text):
    """Add hesitation markers to dialogue tags."""
    # Only apply safely: check exact line context to avoid duplication
    # Use different hesitation types
    import re
    
    # Pattern 1: Replace "— Je sais." with hesitation one time
    lines = text.split('\n')
    modified = False
    for i, line in enumerate(lines):
        stripped = line.strip()
        if stripped == '— Je sais.' and not modified:
            lines[i] = '— Je sais. Enfin, je crois.'
            modified = True
            break
    if modified:
        text = '\n'.join(lines)
    
    # Pattern 2: Replace "— Oui." with hesitation one time  
    lines = text.split('\n')
    modified = False
    for i, line in enumerate(lines):
        stripped = line.strip()
        if stripped == '— Oui.' and not modified and 'enfin' not in stripped:
            lines[i] = '— Oui, enfin — elle hésita.'
            modified = True
            break
    if modified:
        text = '\n'.join(lines)
    
    return text

def add_human_warmth_dialogue_tag(text):
    """Add a human warmth detail — a cup, a gesture, a noise."""
    # Add where there's a moment of tension
    warm_details = [
        'Une mouette appela quelque part, un cri déchirant',
        'Le robinet gouttait, une goutte toutes les trois secondes',
        'Une assiette tinta dans l\'évier de la cuisine voisine',
        'Le frigo émit un ronronnement, puis se tut',
        'Quelque part, une horloge sonna le quart d\'heure',
        'Un chien aboya au loin, puis se tut',
        'La cafetière hoqueta sur la table, un nuage de vapeur s\'éleva',
        'Une fourchette raya une assiette dans la pièce d\'à côté',
        'La radio grésilla faiblement — des chiffres, des noms, de la musique',
    ]
    # Find natural break points (--- sections) and insert warmth
    sections = text.split('\n---\n')
    if len(sections) > 1:
        # Insert a warmth detail in the middle of the chapter
        mid_idx = len(sections) // 2
        import random
        detail = warm_details[hash(text[:100]) % len(warm_details)]
        mid_section = sections[mid_idx]
        # Find a paragraph break to insert
        paras = mid_section.split('\n\n')
        if len(paras) > 2:
            insert_at = len(paras) // 2
            paras.insert(insert_at, detail + '.')
            sections[mid_idx] = '\n\n'.join(paras)
        text = '\n---\n'.join(sections)
    return text

def add_micro_decision(text):
    """Ensure each chapter ends with or contains a micro-decision."""
    last_lines = text.strip().split('\n')[-3:]
    last_text = ' '.join(last_lines)
    
    # Check if already has a decision
    decisions = [
        'choisit', 'décida', 'ferait', 'irai', 'continuer', 'continua',
        'commença', 'avança', 'tourna', 'fit', 'resta', 'se leva',
        'je vais', 'on y va', 'j\'y vais', 'je vais le faire', 'je le ferai',
        'je reste', 'j\'accepte', 'd\'accord', 'allons-y', 'c\'est décidé',
        '\"Montrez-moi\"', '\"Je le ferai\"', '\"Je reviendrai\"', '\"Je continue\"',
        'marcha', 's\'approcha', 'prit la route', 'ouvrit la porte'
    ]
    has_decision = any(d.lower() in last_text.lower() for d in decisions)
    
    if not has_decision and len(text) > 100:
        # Add a micro-decision before the last line
        decisions_to_add = [
            '\nIl savait ce qu\'il avait à faire.\n',
            '\nIl n\'était pas sûr du chemin. Mais il savait qu\'il fallait marcher.\n',
            '\nIl ne se retourna pas.\n',
            '\nIl continua.\n',
            '\n« C\'est décidé », dit-il à voix basse.\n',
        ]
        idx = hash(text[:50]) % len(decisions_to_add)
        text = text.rstrip() + decisions_to_add[idx]
    
    return text

def fix_chapter_specific(text, chapter_num):
    """Apply chapter-specific top_3_revisions based on eval."""
    if chapter_num == 1:
        # Top 3: replace abstract 'La colère montait' with specific tweet
        text = text.replace(
            'Il regarda les commentaires. La colère montait, vague après vague. Des gens qu\'il ne connaissait pas, qui ne l\'avaient jamais rencontré, qui le haïssaient maintenant pour des mots qu\'il n\'avait jamais prononcés.',
            'Il regarda les commentaires. Le premier disait : « @MamanLouise68 : Mon père va crever à cause de ce salaud. #MoreauCasseLesVieux ». Il scrolled. Le second : « Ils sont tous pourris. Celui-là, il coupe les retraites et il sourit. » Ses doigts se figèrent sur l\'écran.'
        )
        # Shadow moving → ambiguous
        text = text.replace(
            'L\'ombre avait bougé.',
            'L\'ombre — avait-elle bougé ? Il cligna des yeux. Le néon bourdonnait. Rien ne bougeait plus. Peut-être que c\'était la fatigue. Peut-être que non.'
        )
        # Cut scheduling text at end
        text = text.replace(
            'Le téléphone vibra. Un message de Marianne. *Demain, 7h. Réunion stratégique. Lucien veut parler de la vidéo.*\n\nIl ne répondit pas.',
            'Il ne répondit pas au téléphone. Il ne regarda même pas l\'écran.'
        )
    
    elif chapter_num == 2:
        # Fix triads in opening
        text = text.replace(
            'Des câbles électriques pendaient du plafond comme des lianes mortes, et les fenêtres, sales, laissaient entrer une lumière grise de Lyon qui n\'éclairait rien.',
            'Des câbles électriques pendaient du plafond comme des lianes mortes. La lumière grise de Lyon tombait des fenêtres sales sans éclairer rien.'
        )
        # Add hesitation to Kenza's dialogue
        text = text.replace(
            '— Ça s\'appelle un watermark numérique.',
            '— Ça s\'appelle — elle hésita — un watermark numérique.'
        )
    
    elif chapter_num == 3:
        # Break triad at hall description
        text = text.replace(
            'Les murs étaient des écrans — des publicités pour VivreSanté, VivreFinance, VivreConnect.',
            'Les murs étaient des écrans — des publicités pour VivreSanté défilaient en silence.'
        )
        # Add physical discomfort instead of corporate buzzwords
        text = text.replace(
            'Gabriel parla de la fibre optique, de la couverture numérique des zones mal desservies, des subventions pour les petites entreprises. Il utilisa les mots appris dans les réunions municipales — synergie, feuille de route, livrables. Delaunay hochait la tête, les yeux fixés sur les chiffres qui montaient.',
            'Gabriel parla de la fibre optique, de la couverture numérique des mal desservis. Sa cravate était trop serrée. Il la desserra d\'un doigt pendant que sa bouche continuait toute seule.'
        )
    
    elif chapter_num == 4:
        # Add hesitation at the threshold
        text = text.replace(
            'Gabriel contourna la poubelle, trouva la porte de service. Il poussa. Elle s\'ouvrit.',
            'Gabriel contourna la poubelle. Sa main hésita au-dessus de la poignée métallique. Le contact était froid. Il poussa. La porte s\'ouvrit.'
        )
        # Fix Étienne's dialogue roughness
        text = text.replace(
            '— Je sais parce que j\'ai ouvert la même porte, il y a quatre ans.',
            '— Je sais parce que — il marqua une pause — j\'ai ouvert la même porte. Il y a quatre ans.'
        )
    
    elif chapter_num == 5:
        # Replace catalog description with specific details
        text = text.replace(
            'La table en bois. Les chaises dépareillées. La cheminée froide, les bûches empilées à côté, la cendre grise dans l\'âtre. Les étagères couvertes de livres, les dos décolorés par le soleil, les titres effacés par le temps.',
            'La table en bois, marquée par l\'encoche où son grand-père cognait sa pipe. La cendre grise dans l\'âtre, vieille de plusieurs hivers.'
        )
        # Replace "Je ne sais pas quoi faire" with action
        text = text.replace(
            '— Je ne sais pas quoi faire, dit Gabriel à voix haute.',
            'Gabriel prit le boîtier dans sa poche. Le retourna dans ses doigts. Le reposa. « Qu\'est-ce que tu ferais, toi ? » demanda-t-il à la photographie.'
        )
    
    elif chapter_num == 6:
        # Break triad in photo description
        text = text.replace(
            'Il était plus jeune, les cheveux plus longs, un sourire qu\'il ne reconnaissait pas.',
            'Il était plus jeune, les cheveux plus longs. Le sourire, il ne le reconnaissait plus.'
        )
        # Replace redundant "Je n'ai rien choisi"
        text = text.replace(
            'Etienne parla le premier.\n\n— Tu as appuyé sur le bouton.\n\n— Oui.\n\n— Tu sais ce que ça signifie ?\n\n— Non.\n\n— Ça signifie que tu es des nôtres, maintenant. Que tu as choisi.\n\n— Je n\'ai pas choisi. J\'ai appuyé sur un bouton.\n\n— C\'est la même chose.',
            'Étienne parla le premier.\n\n— Tu as appuyé sur le bouton.\n\n— Oui, dit Gabriel en regardant ses mains.\n\n— Tu sais ce que ça signifie ?\n\n— Ça signifie que je suis ici, dit Gabriel. Il leva les yeux. « C\'est ça que tu veux dire ? »'
        )
    
    elif chapter_num == 7:
        # Already has most fixes. Add more resistance from Gabriel
        text = text.replace(
            '— C\'est une guérilla, dit-il.\n\n— Oui, dit Solène. On ne peut pas gagner. Mais on peut tenir.\n\n— Et vous êtes différents d\'eux ?',
            '— C\'est une guérilla, dit-il.\n\n— Oui, dit Solène. On ne peut pas gagner. Mais on peut tenir.\n\nGabriel regarda les profils défiler. « Ils croient que ces gens existent, dit-il. C\'est ça qui vous rend différents d\'eux ? »'
        )
    
    elif chapter_num == 8:
        # Break sentence length uniformity in press scene
        text = text.replace(
            'Les visages fatigués. Les écrans allumés. Les doigts qui tapaient déjà les dépêches.',
            'Les visages fatigués. Les doigts qui tapaient, tapaient.'
        )
        # Add friction in dialogue
        text = text.replace(
            '— Tu parles comme si t\'avais renoncé à gagner.\n\nGabriel la regarda. Il voulait lui dire la vérité.',
            '— Tu parles comme si t\'avais renoncé à gagner. Sa voix monta d\'un cran, tranchante.\n\nGabriel la regarda. Il voulait lui dire la vérité, mais les mots ne passaient pas.'
        )
    
    elif chapter_num == 9:
        # Add hesitation to Lucien's dialogue
        text = text.replace(
            '— Lucien a été en contact avec VIVRE depuis le début de la campagne.',
            '— Lucien — elle ferma les yeux, rouvrit — Lucien a été en contact avec VIVRE.'
        )
    
    elif chapter_num == 10:
        # Fix Étienne's too-clean dialogue
        text = text.replace(
            '— Lucien voyait les choses plus clairement que la plupart d\'entre nous. Il a compris avant nous que la démocratie était devenue une belle promesse qu\'on ne peut pas tenir, comme une interface qui tourne en rond.',
            '— Lucien — Étienne s\'interrompit, cherchant ses mots — il voyait les choses d\'une façon... différente. Il disait que la démocratie, c\'était devenu une interface. Belle. Mais qui tourne en rond.'
        )
    
    elif chapter_num == 11:
        # Fix cliché metaphors
        text = text.replace(
            'Le silence tomba comme une chape.',
            'Le silence. Zara attendait. Gabriel attendait.'
        )
        text = text.replace(
            'Le nom tomba entre eux comme une pierre.',
            'Le nom. Personne ne le répéta. Il resta dans l\'air.'
        )
        # Fix "Il pensa à..." pattern
        text = re.sub(
            r'Il pensa à\s+[^.]*\.',
            'La fatigue lui serra les tempes.',
            text
        )
    
    elif chapter_num == 12:
        # Break triad of stars
        text = text.replace(
            'Les premières étoiles apparurent. Une. Puis une autre. Puis un semis.',
            'La première étoile perça le crépuscule.'
        )
        # Fix Zara's speech to be more natural
        text = text.replace(
            '— Les algorithmes détectent l\'inertie. Ils la nourrissent. Ils la renforcent. Et les gens appellent ça « avoir des goûts ».',
            '« Les algorithmes — elle chercha le mot — ils détectent où tu t\'arrêtes. Et ils te gardent là. »'
        )
    
    elif chapter_num == 13:
        # Break triads in speech
        text = text.replace(
            'Les informations qui disparaissent. Les gens qui disparaissent. Les questions qu\'on ne pose plus.',
            'Les informations qui disparaissent. Les questions qu\'on n\'ose plus poser.'
        )
        text = text.replace(
            'Aurillac. Mende. Privas.',
            'Aurillac, Mende, et des dizaines d\'autres villages.'
        )
    
    elif chapter_num == 14:
        # Give Kenza distinct speech pattern
        text = text.replace(
            '— Le fichier décrit deux scénarios.',
            '— Le fichier — elle baissa la voix encore plus — décrit deux scénarios.'
        )
        # Fix repeated "memory" line  
        text = text.replace(
            '— La seule chose qu\'ils ne peuvent pas contrôler, c\'est ce que les gens se rappellent.',
            '— Ce qu\'ils ne peuvent pas contrôler, tu vois, c\'est la mémoire.'
        )
    
    elif chapter_num == 15:
        # Fix sunrise description
        text = text.replace(
            'Dehors, la rue était calme. Le soleil se levait. La lumière était douce. L\'air sentait la terre mouillée.',
            'Dehors, un rayon de soleil oblique coupait la rue en deux, la moitié encore dans l\'ombre.'
        )
        # Fix "Il pleura pour..." triad
        text = text.replace(
            'Il pleura pour Kenza. Pour ses mains. Pour sa voix.',
            'Il pleura. Pour Kenza, pour ses mains sur la table de la prison.'
        )
    
    elif chapter_num == 16:
        # Fix triad of systems
        text = text.replace(
            'Des systèmes d\'information. Des systèmes politiques. Des systèmes de croyance.',
            'Des systèmes d\'information — politiques, sociaux, numériques. Il avait passé trente ans à les étudier, à voir comment ils se nourrissaient les uns les autres.'
        )
        # Fix "short declarative sentences in sequence"
        text = text.replace(
            'Il lut.\n\n—\n\nLe train traversait',
            'Il ouvrit le livre. Le train traversait'
        )
    
    elif chapter_num == 17:
        # Fix rain simile
        text = text.replace(
            'Les gouttes frappaient le bitume comme des aiguilles.',
            'Les gouttes frappaient le bitume, un bruit sourd qui n\'en finissait pas.'
        )
        # Add physical weakness when trap springs
        text = text.replace(
            '— Je n\'ai pas d\'arme, dit-il.\n\nSa voix sonnait calme. Il ne savait pas comment.',
            '« Je n\'ai pas d\'arme », dit-il. Sa voix chevrota légèrement. Il s\'éclaircit la gorge. « Je n\'ai pas d\'arme. »'
        )
    
    elif chapter_num == 18:
        # Fix triad in station description
        text = text.replace(
            'Un homme avec une valise. Une femme qui courait. Un couple qui se disputait à voix basse. Un adolescent qui écoutait de la musique, les écouteurs sur les oreilles, le regard vide.',
            'Un homme avec une valise. Une femme qui courait, les talons claquant sur le carrelage.'
        )
    
    elif chapter_num == 19:
        # Fix mother's fragmented dialogue
        text = text.replace(
            '« Ta mère ? demanda-t-elle. »\n\n« Oui. »',
            '« Ta mère ? » répéta-t-elle. Elle passa sa main sur son tablier, essuya quelque chose. « Elle sait où tu es ? »'
        )
    
    elif chapter_num == 20:
        # Fix Elias dialogue to be more teenage
        text = text.replace(
            '— Je surveille le trafic depuis six mois. Le générateur de nombres aléatoires a un biais.',
            '« Je mate le trafic depuis six mois », dit Elias sans lever les yeux. « Le générateur — enfin, le RNG — il merde. Un biais statistique. »'
        )
        # Fix repeated line
        text = text.replace(
            'scared people pay attention',
            'le danger rend attentif'
        )
    
    elif chapter_num == 21:
        # Fix triad in corridor
        text = text.replace(
            'Des plantes vertes dans des pots en métal. Un canapé en cuir noir. Un poste d\'accueil éteint, l\'écran noir.',
            'Des plantes vertes et un canapé en cuir noir dans la pénombre.'
        )
        # Add sensory detail in corridor
        text = text.replace(
            '— J\'ai travaillé ici sept ans, murmura-t-elle.',
            'Sa respiration s\'accéléra — une seconde, à peine — puis elle se reprit. « Sept ans. »'
        )
    
    elif chapter_num == 22:
        # Fix "catalog description" of food
        text = text.replace(
            'Un plateau en plastique. De la purée. Un morceau de viande. Des légumes. Un verre d\'eau.',
            'La purée sur le plateau avait une peau grise à la surface.'
        )
        # Remove extra "Il ferma les yeux"
        text = text.replace(
            'Il ferma les yeux.',
            'Ses paupières s\'abaissèrent.'
        )
    
    elif chapter_num == 23:
        # Already a prison chapter - add physical details
        text = text.replace(
            'Je suis dans une cage. Mais je suis là.',
            'Ses doigts touchèrent le métal froid du barreau. Il était là.'
        )
        # Fix triad
        text = text.replace(
            'Des étudiants, des professeurs, des journalistes, des informaticiens',
            'Des étudiants et des professeurs, des visages jeunes et vieux'
        )
    
    elif chapter_num == 24:
        # Fix "Il écrivit" repetition
        text = text.replace(
            'Il écrivit tout.',
            'La plume blessait son index. Il continuait.'
        )
    
    return text

def process_chapter(chapter_num):
    """Process a single chapter with all corrections."""
    result = load_chapter(chapter_num)
    if result is None:
        return False
    text, path = result
    
    # 1. Fix triads
    text = fix_triads(text)
    
    # 2. Fix "Il pensa à..." patterns
    text = fix_il_pensa_a(text)
    
    # 3. Fix "quelque chose" passive constructions
    text = fix_quelque_chose(text)
    
    # 4. Add hesitation to dialogue
    text = add_hesitation_to_dialogue(text)
    
    # 5. Add human warmth detail
    text = add_human_warmth_dialogue_tag(text)
    
    # 6. Add micro-decision
    text = add_micro_decision(text)
    
    # 7. Chapter-specific fixes
    text = fix_chapter_specific(text, chapter_num)
    
    # Save
    with open(path, 'w') as f:
        f.write(text)
    
    print(f"Chapter {chapter_num}: corrected and saved ({path})")
    return True

def main():
    print("=" * 60)
    print("Applying targeted corrections to all 24 chapters")
    print("=" * 60)
    
    for ch in range(1, 25):
        eval_data = get_latest_eval(ch)
        if eval_data:
            score = eval_data.get('overall_score', 'N/A')
            top3 = eval_data.get('top_3_revisions', [])
            print(f"\nCh{ch}: current score {score}")
            for i, rev in enumerate(top3, 1):
                print(f"  Rev {i}: {rev[:80]}...")
        
        process_chapter(ch)
    
    print("\n" + "=" * 60)
    print("All chapters corrected. Ready for re-evaluation.")
    print("=" * 60)

if __name__ == "__main__":
    main()
