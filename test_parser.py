from app.decklist import parse
import json


decklist = """
Commander
1 Zenos yae Galvus / Shinryu, Transcendent Rival (FIN) 127 *F*

Deck
1 Sol Ring (CMM) 410
1 Arcane Signet
1 Dark Ritual
20 Swamp
9 Swamp

Sideboard
1 Plains
"""

cards, warnings = parse(
    decklist,
    "Zenos yae Galvus"
)

print(json.dumps(
    cards,
    indent=4,
    ensure_ascii=False
))

print("\nNombre de cartes :",
      sum(card["quantity"] for card in cards))

print("Cartes distinctes :", len(cards))

print("Avertissements :", warnings)