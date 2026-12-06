#permet de build un contexte custom en fonction des decks et des MTG en general
from collections import Counter
from .decklist import normalize
from functools import lru_cache
from huggingface_hub import hf_hub_download
from tokenizers import Tokenizer

BASE_PROMPT = (
    "Partie de Magic: The Gathering au format Commander. "
    "Mana, tap, untap, cast, trigger, exile, graveyard, "
    "battlefield, sacrifice, pioche, pige, commandant."
)

COMMON_CARDS = [
    "Sol Ring",
    "Arcane Signet",
    "Lightning Greaves",
    "Swiftfoot Boots",
    "Counterspell",
    "Dark Ritual",
    "Demonic Tutor",
    "Command Tower",
    "Swords to Plowshares",
    "Path to Exile",
    "Cyclonic Rift",
    "Rhystic Study",
    "Deadly Dispute",
    "Cultivate",
    "Chaos Warp",
    "Blasphemous Act"
]

MAX_PROMPT_TOKENS = 200

def get_card_names(card):

    if card.get("faces"):

        return [
            face["name"]
            for face in card["faces"]
        ]

    return [card["name"]]

def collect_card_names(analyses):

    frequency = Counter()
    names = {}

    for analysis in analyses.values():

        deck_names = set()

        for card in analysis.get("cards", []):

            for name in get_card_names(card):

                key = normalize(name)

                names[key] = name

                deck_names.add(key)

        frequency.update(deck_names)

    return names, frequency

@lru_cache(maxsize=1)
def get_tokenizer():

    path = hf_hub_download(
        repo_id="Systran/faster-whisper-small",
        filename="tokenizer.json",
        local_files_only=True
    )

    return Tokenizer.from_file(path)


def count_prompt_tokens(text):

    tokenizer = get_tokenizer()

    tokens = tokenizer.encode(
        " " + text.strip(),
        add_special_tokens=False
    ).ids

    return len(tokens)

def build_stt_prompt(state, analyses):

    names, frequency = collect_card_names(analyses)

    candidates = []

    #prio1 les commanders
    for player in state["players"]:

        commanders = (
            player["commander"]
            .replace("\n", ";")
            .split(";")
        )

        for commander in commanders:

            commander = commander.strip()

            if commander:

                candidates.extend(
                    commander.replace(" / ", " // ")
                    .split(" // ")
                )

        analysis = analyses.get(player["seat"], {})

        for card in analysis.get("cards", []):

            if card.get("commander"):

                candidates.extend(get_card_names(card))

    #prio2 les cartes communes
    for name in COMMON_CARDS:

        key = normalize(name)

        if key in names:

            candidates.append(names[key])

    #prio3 carte shared
    for key in sorted(
        frequency,
        key=lambda k: (-frequency[k], k)
    ):

        if frequency[key] >= 2:

            candidates.append(names[key])


    #prio4 les autress
    for key in sorted(names):

        candidates.append(names[key])

    #le prompt final
    prompt = BASE_PROMPT

    seen = set()

    for name in candidates:

        key = normalize(name)

        if key in seen:

            continue

        addition = " " + name + "."

        if count_prompt_tokens(prompt + addition) > MAX_PROMPT_TOKENS:
            continue

        prompt += addition

        seen.add(key)

    return prompt