import asyncio
import time

from pathlib import Path

import edge_tts
import pygame


OUTPUT_DIR = Path("pronunciation_samples")
OUTPUT_DIR.mkdir(exist_ok=True)

VOICE = "fr-CA-AntoineNeural"

TESTS = [
    "AYOYE !",
    "Ayoye !",
    "ayoye !",
    "Ayoy !",
    "Aïoye !",
    "Aïe aïe aïe !"
]


def play_audio(path):

    pygame.mixer.music.load(str(path))
    pygame.mixer.music.play()

    while pygame.mixer.music.get_busy():
        time.sleep(0.05)

    pygame.mixer.music.unload()


async def main():

    pygame.mixer.init()

    try:

        for index, expression in enumerate(TESTS):

            text = (
                expression
                + " Trente points de vie en moins !"
                + " Attachez vos tuques, ça va brasser !"
            )

            print("\n" + "=" * 60)
            print("Test :", index + 1)
            print("Expression :", expression)
            print("Texte :", text)

            output = OUTPUT_DIR / f"test_{index + 1}.mp3"

            start = time.perf_counter()

            communicate = edge_tts.Communicate(
                text=text,
                voice=VOICE,
                rate="+15%",
                pitch="-5Hz",
                volume="+10%"
            )

            await communicate.save(str(output))

            elapsed = time.perf_counter() - start

            print(f"Génération : {elapsed:.3f} s")

            play_audio(output)

            await asyncio.sleep(1)

    finally:

        pygame.mixer.quit()

    print("\nTests terminés.")
    print("Fichiers :", OUTPUT_DIR.resolve())


if __name__ == "__main__":

    asyncio.run(main())