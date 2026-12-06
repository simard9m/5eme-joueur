import re
import unicodedata

from rapidfuzz import fuzz


MIN_SCORE = 80


def normalize_text(text):

    text = unicodedata.normalize("NFC", text)

    text = text.casefold()

    text = text.replace("’", "'")

    text = re.sub(r"[^\w\s']", " ", text)

    return " ".join(text.split())

def generate_ngrams(words, size):

    for index in range(len(words) - size + 1):

        yield " ".join(
            words[index:index + size]
        )
        
def resolve_cards(text, card_names, min_score=MIN_SCORE):

    normalized_text = normalize_text(text)

    words = normalized_text.split()

    matches = []

    for card_name in card_names:

        normalized_name = normalize_text(card_name)

        name_words = normalized_name.split()

        word_count = len(name_words)

        if word_count < 2:
            continue

        best_score = 0
        best_fragment = None

        min_size = max(1, word_count - 1)
        max_size = word_count + 1

        for size in range(min_size, max_size + 1):

            for fragment in generate_ngrams(words, size):

                score = fuzz.ratio(
                    fragment,
                    normalized_name
                )

                if score > best_score:

                    best_score = score
                    best_fragment = fragment

        if best_score >= min_score:

            matches.append({
                "card_name": card_name,
                "matched_text": best_fragment,
                "similarity": round(best_score, 2),
                "match_type": (
                    "exact"
                    if best_score == 100
                    else "approximate"
                )
            })

    return sorted(
        matches,
        key=lambda match: (
            -match["similarity"],
            match["card_name"]
        )
    )
    
def build_card_catalog(analyses):

    catalog = {}

    for analysis in analyses.values():

        for card in analysis.get("cards", []):

            name = card["name"]

            catalog.setdefault(name, card)

            # Include individual faces of double-faced cards
            for face in card.get("faces") or []:

                face_name = face.get("name")

                if face_name:

                    catalog.setdefault(
                        face_name,
                        card
                    )

    return catalog

def enrich_matches(text, catalog, max_matches=5):

    matches = resolve_cards(
        text,
        catalog.keys()
    )

    enriched = []

    for match in matches[:max_matches]:

        card = catalog[match["card_name"]]

        enriched.append({
            "card_name": match["card_name"],
            "matched_text": match["matched_text"],
            "similarity": match["similarity"],
            "match_type": match["match_type"],

            "card_data": {
                "name": card["name"],
                "mana_cost": card.get("mana_cost"),
                "mana_value": card.get("mana_value"),
                "type_line": card.get("type_line"),
                "oracle_text": card.get("oracle_text"),
                "power": card.get("power"),
                "toughness": card.get("toughness"),
                "loyalty": card.get("loyalty"),
                "faces": card.get("faces") or []
            }
        })

    return enriched