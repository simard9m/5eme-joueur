from app.stt_context import build_stt_prompt

state = {
    "players": [
        {
            "seat": 1,
            "name": "Joueur 1",
            "commander": "Zenos yae Galvus"
        },
        {
            "seat": 2,
            "name": "Joueur 2",
            "commander": "Balan, Wandering Knight"
        }
    ]
}

analyses = {
    1: {
        "cards": [
            {"name": "Sol Ring"},
            {"name": "Arcane Signet"},
            {"name": "Dark Ritual"},
            {"name": "Demonic Tutor"}
        ]
    },
    2: {
        "cards": [
            {"name": "Sol Ring"},
            {"name": "Arcane Signet"},
            {"name": "Lightning Greaves"},
            {"name": "Swiftfoot Boots"}
        ]
    }
}

prompt = build_stt_prompt(state, analyses)

print("--- PROMPT DYNAMIQUE ---")
print(prompt)

print("\nNombre de caractères :", len(prompt))