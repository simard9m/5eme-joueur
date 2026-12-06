import json
import requests

from app.speech_to_text import SpeechToText


# Retrieve the current game context
response = requests.get(
    "http://localhost:8000/api/admin/stt/context",
    timeout=10
)

response.raise_for_status()

context = response.json()


# Previous context - 98 tokens
OLD_PROMPT = (
    "Partie de Magic: The Gathering au format Commander. "
    "Mana, tap, untap, cast, trigger, exile, graveyard, "
    "battlefield, sacrifice, pioche, pige, commandant. "
    "Balan, Wandering Knight. Toph, Earthbending Master. "
    "Sol Ring. Arcane Signet. Lightning Greaves. "
    "Swiftfoot Boots. Path to Exile. Ghost Quarter. "
    "Demolition Field. Rogue's Passage. War Room."
)


# Dynamic context - 200 tokens
MTG_PROMPT = context["prompt"]

print("--- CONTEXTE DE LA PARTIE ---")
print("Partie :", context["game_id"])
print("Decks analysés :", context["analyzed_decks"])
print("Prompt :", MTG_PROMPT)
print("Nombre de caractères :", len(MTG_PROMPT))


# Load Whisper
stt = SpeechToText(input_device=41)


# Tokenization
def count_tokens(prompt):

    if not prompt:
        return 0

    return len(
        stt.model.hf_tokenizer.encode(
            " " + prompt.strip(),
            add_special_tokens=False
        ).ids
    )


old_tokens = count_tokens(OLD_PROMPT)
new_tokens = count_tokens(MTG_PROMPT)

max_prompt_tokens = stt.model.max_length // 2 - 1

print("\n--- TOKENIZATION ---")
print("Ancien contexte :", old_tokens, "tokens")
print("Nouveau contexte :", new_tokens, "tokens")
print("Limite du décodeur :", stt.model.max_length)
print("Limite du prompt :", max_prompt_tokens)

print(
    f"Budget utilisé : "
    f"{new_tokens / max_prompt_tokens * 100:.1f}%"
)


# Audio recording
input("\nAppuie sur Entrée pour parler...")

print("Enregistrement...")

audio = stt.record(duration=8)


# Define experiments
experiments = [
    ("Sans contexte", None),
    (f"Ancien contexte - {old_tokens} tokens", OLD_PROMPT),
    (f"Nouveau contexte - {new_tokens} tokens", MTG_PROMPT)
]

results = []


# Run experiments on the same audio
for name, prompt in experiments:

    print(f"\n--- {name.upper()} ---")

    result = stt.transcribe(
        audio,
        initial_prompt=prompt
    )

    print(json.dumps(
        result,
        indent=4,
        ensure_ascii=False
    ))

    results.append({
        "name": name,
        "tokens": count_tokens(prompt),
        "result": result
    })


# Performance comparison
print("\n--- COMPARAISON ---")

for experiment in results:

    result = experiment["result"]

    rtf = (
        result["processing_time"]
        / result["audio_duration"]
    )

    print(f"\n{experiment['name']}")
    print(f"Tokens : {experiment['tokens']}")
    print(f"Texte : {result['text']}")
    print(f"Temps : {result['processing_time']:.3f} s")
    print(f"RTF : {rtf:.3f}")
    print(f"Vitesse : {1 / rtf:.2f}x le temps réel")