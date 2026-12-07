from app.tts_client import (
    check_tts,
    synthesize,
    play_audio
)


assert check_tts(), "Serveur TTS indisponible."

print("Connexion au serveur : PASS")

audio = synthesize(
    "Sol Ring au premier tour ! "
    "Monsieur est venu ici pour gagner le Super Bowl."
)

assert len(audio) > 44

print("Synthèse vocale : PASS")

play_audio(audio)

print("Lecture audio : PASS")

print("\nTests réussis : 3/3")