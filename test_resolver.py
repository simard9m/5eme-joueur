import json
import time

from app.card_resolver import resolve_cards


CARD_NAMES = [
    "Sol Ring",
    "Rogue's Passage",
    "Lightning Greaves",
    "Swiftfoot Boots",
    "Toph, Earthbending Master",
    "Balan, Wandering Knight",
    "Nykthos, Shrine to Nyx",
    "Tireless Provisioner",
    "Ancient Greenwarden",
    "Ashaya, Soul of the Wild",
    "Beast Within",
    "Azusa, Lost but Seeking",
    "Ghost Quarter",
    "Demolition Field"
]


TESTS = [
    "Je joue mon Soul Ring.",

    "Je vais attacher mes Lightning Grease.",

    "Je joue mon commandant Toph, Earthbending Master.",

    "Ensuite, un tap, upkeep, draw. Charger Passage, un attaque.",

    "On va jouer Nikdo's Shrine to Nix.",

    "Et on va jouer Tiger List Provisioner.",

    "J'active Rose's Passage et je sacrifie Ghost Quarter.",

    "Je joue Achaya, Soul of the Wild et je lance Beath Within.",

    "Attends un peu, je vais chercher quelque chose à boire.",

    "Je vais attaquer pour 15."
]


for text in TESTS:

    start = time.perf_counter()

    matches = resolve_cards(
        text,
        CARD_NAMES
    )

    elapsed = time.perf_counter() - start

    print("\n" + "=" * 60)

    print("Transcription :", text)

    print(json.dumps(
        matches,
        indent=4,
        ensure_ascii=False
    ))

    print(f"Temps : {elapsed * 1000:.3f} ms")