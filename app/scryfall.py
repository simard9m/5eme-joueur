import requests
import time
from app.decklist import normalize

BASE_URL = "https://api.scryfall.com"

HEADERS = {
    "User-Agent": "LeCinquiemeJoueur/0.2.1",
    "Accept": "application/json"
}

#Va aller get les cartes
def get_card(name):

    response = requests.get(
        f"{BASE_URL}/cards/named",
        params={"exact": name},
        headers=HEADERS,
        timeout=15
    )

    response.raise_for_status()

    return response.json()

#juste garder la data qui nous interesse
def extract_card_data(card):

    faces = []

    for face in card.get("card_faces", []):

        faces.append({
            "name": face.get("name"),
            "mana_cost": face.get("mana_cost"),
            "type_line": face.get("type_line"),
            "oracle_text": face.get("oracle_text"),
            "power": face.get("power"),
            "toughness": face.get("toughness"),
            "loyalty": face.get("loyalty")
        })
        
    return {
        "oracle_id": card.get("oracle_id"),
        "name": card.get("name"),
        "mana_cost": card.get("mana_cost"),
        "mana_value": card.get("cmc"),
        "type_line": card.get("type_line"),
        "oracle_text": card.get("oracle_text"),
        "color_identity": card.get("color_identity", []),
        "power": card.get("power"),
        "toughness": card.get("toughness"),
        "loyalty": card.get("loyalty"),
        "faces": faces
    }

def get_collection(names):

    cards = []
    not_found = []

    batch_size = 75

    for i in range(0, len(names), batch_size):

        batch = names[i:i + batch_size]

        identifiers = [
            {"name": name.split(" // ")[0].strip()}
            for name in batch
        ]

        response = requests.post(
            f"{BASE_URL}/cards/collection",
            json={"identifiers": identifiers},
            headers=HEADERS,
            timeout=30
        )

        response.raise_for_status()

        result = response.json()

        cards.extend(result["data"])

        not_found.extend(
            result.get("not_found", [])
        )

        time.sleep(0.12)

    return cards, not_found

def enrich_deck(parsed_cards):

    names = [
        card["name"]
        for card in parsed_cards
    ]

    raw_cards, not_found = get_collection(names)

    card_lookup = {}

    for raw_card in raw_cards:

        card = extract_card_data(raw_card)

        key = normalize(card["name"])

        card_lookup[key] = card

        if " // " in key:
            front = key.split(" // ")[0]
            card_lookup[front] = card

    enriched_cards = []
    missing_cards = []

    for parsed_card in parsed_cards:

        key = normalize(parsed_card["name"])

        if key in card_lookup:

            enriched = {
                **card_lookup[key],
                "quantity": parsed_card["quantity"],
                "commander": parsed_card["commander"]
            }

            enriched_cards.append(enriched)

        else:

            missing_cards.append(parsed_card)

    return enriched_cards, missing_cards, not_found