from app.decklist import parse
from app.scryfall import enrich_deck

import json
import time

decklist = """
1 Abundance
1 Aftermath Analyst
1 Ancient Greenwarden
1 Archdruid's Charm
1 Ashaya, Soul of the Wild
1 Azusa, Lost but Seeking
1 Ba Sing Se
1 Badgermole Cub
1 Bala Ged Recovery
1 Beast Within
1 Blighted Woodland
1 Boseiju, Who Endures
1 Branching Evolution
1 Bristly Bill, Spine Sower
1 Bumi, Eclectic Earthbender
1 Conduit of Worlds
1 Crop Rotation
1 Cultivator Colossus
1 Demolition Field
1 Disciple of Freyalise
1 Dryad of the Ilysian Grove
1 Earthbender Ascension
1 Elven Passage
1 Entish Restoration
1 Escape Tunnel
1 Evolution Sage
1 Evolving Wilds
1 Exploration
1 Fabled Passage
1 Field of the Dead
1 Finale of Devastation
15 Forest
1 Garruk's Uprising
1 Ghost Quarter
1 Greater Good
1 Green Sun's Zenith
1 Greensleeves, Maro-Sorcerer
1 Harrow
1 Heroic Intervention
1 Inkmoth Nexus
1 Karn's Bastion
1 Kodama of the West Tree
1 Life from the Loam
1 Lightning Greaves
1 Lotus Cobra
1 Lumra, Bellow of the Woods
1 Mossborn Hydra
1 Mosswort Bridge
1 Myriad Landscape
1 Nature's Lore
1 Nykthos, Shrine to Nyx
1 Oracle of Mul Daya
1 Prismatic Vista
1 Ramunap Excavator
1 Rogue's Passage
1 Sakura-Tribe Scout
1 Scale Up
1 Scapeshift
1 Scute Swarm
1 Shifting Woodland
1 Six
1 Sol Ring
1 Spelunking
1 Splendid Reclamation
1 Summer Bloom
1 Summon: Titan
1 Swiftfoot Boots
1 Sword of the Animist
1 Sylvan Library
1 Sylvan Safekeeper
1 Tamiyo's Safekeeping
1 The Ozolith
1 Three Visits
1 Tifa Lockhart
1 Tifa's Limit Break
1 Time of Need
1 Tireless Provisioner
1 Tireless Tracker
1 Toph, the Blind Bandit
1 Tyvar's Stand
1 Urza's Cave
1 War Room
1 Worldly Tutor
1 Yavimaya, Cradle of Growth
1 Zuran Orb

Commander
1 Toph, Earthbending Master
"""

start = time.perf_counter()

parsed_cards, warnings = parse(
    decklist,
)

enriched_cards, missing_cards, not_found = enrich_deck(
    parsed_cards
)

elapsed = time.perf_counter() - start

print(json.dumps(
    enriched_cards,
    indent=4,
    ensure_ascii=False
))

print("\n--- RESULTATS ---")

print("Cartes totales :", sum(
    card["quantity"]
    for card in enriched_cards
))

print("Cartes distinctes :", len(enriched_cards))

print("Cartes manquantes :", missing_cards)

print("Introuvables Scryfall :", not_found)

print("Avertissements :", warnings)

print(f"Temps de traitement : {elapsed:.3f} secondes")