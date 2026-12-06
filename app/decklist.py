import re 
import unicodedata

# on va nettoyer les decklist pour avoir un le me format pout toutes les decklist
def clean_name(name):
    #delete les tags inutile
    name = re.sub(
        r'(?:\s+(?:\*[A-Za-z]+\*|\[[^\]]+\]|\{[^}]+\}))+\s*$',
        '',
        name.strip()
    )

    #enelver les edition et numero de collection
    name = re.sub(
        r'\s+\([A-Za-z0-9]{2,8}\)(?:\s+\S+)?\s*$',
        '',
        name
    ).strip()

    #normalisation pour les cartes a plusieures faces
    name = re.sub(r'\s+/{1,2}\s+', ' // ', name)

    return name

#normalisation des noms
def normalize(name):
    name = unicodedata.normalize('NFC', name)

    name = name.replace('’', "'")

    name = re.sub(r'\s+/{1,2}\s+', ' // ', name.strip())

    return ' '.join(name.split()).casefold()

#la main fonction de parsing
def parse(decklist, commander=''):
    cards = {}
    warnings = []
    section = 'deck'
    
    def add(name, quantity, is_commander=False):
        name = clean_name(name)
        key = normalize(name)

        if not key or quantity < 1 or quantity > 1000:
            return False

        if key in cards:
            cards[key]['quantity'] += quantity

            cards[key]['commander'] |= is_commander

        else:
            cards[key] = {
                'name': name,
                'quantity': quantity,
                'commander': is_commander
            }

        return True
    
    for number, raw in enumerate(decklist.splitlines(), 1):

        line = raw.strip().lstrip('\ufeff')

        if not line:
            continue

        heading = line.strip('/#[] :').casefold()

        if heading in (
            'commander', 'commanders',
            'commandant', 'commandants'
        ):
            section = 'commander'
            continue

        if heading in (
            'deck', 'mainboard', 'main deck',
            'main', 'maindeck'
        ):
            section = 'deck'
            continue

        if heading in (
            'sideboard', 'maybeboard', 'considering',
            'tokens', 'token', 'extras'
        ):
            section = 'skip'
            continue

        if section == 'skip' or line.startswith(('#', '//')):
            continue
        
        match = re.fullmatch(r'(\d+)\s*[xX]?\s+(.+)', line)

        if not match or not add(
            match[2],
            int(match[1]),
            section == 'commander'
        ):
            warnings.append(
                f'Ligne {number} non interprétée : {line[:180]}'
            )
    
    for name in filter(None,map(str.strip, re.split(r'[;\n]+', commander))):
        name = clean_name(name)
        key = normalize(name)

        existing = next(
            (
                k for k in cards
                if k == key
                or k.split(' // ')[0] == key.split(' // ')[0]
            ),
            None
        )

        if existing is not None:
            cards[existing]['commander'] = True

        else:
            add(name, 1, True)

    return list(cards.values()), warnings