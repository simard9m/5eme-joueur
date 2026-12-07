import os
import ipaddress
import requests
from .decklist import parse
from .scryfall import enrich_deck
from urllib.parse import urlsplit
from pathlib import Path
from typing import Annotated
from fastapi import FastAPI, Request, Depends, HTTPException, Path as ApiPath, Query
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, StringConstraints, field_validator
from .store import GameStore
from .stt_context import (
    build_stt_prompt,
    count_prompt_tokens,
    MAX_PROMPT_TOKENS
)
from datetime import datetime, timezone
from .audio_service import AudioService
from .context import build_context
from .llm_context import build_llm_context
from .commentary import generate_commentary
from groq import APIError, RateLimitError
from .commentary_engine import CommentaryEngine
from .tts_client import synthesize, make_test_audio

BASE = Path(__file__).resolve().parent
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
Commander = Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)]

class CommentaryInput(BaseModel):
    external_processing_confirmed: bool = False
    include_transcripts: bool = False

class PlayerInput(BaseModel):
    name: Name | None = None
    profile_id: int | None = Field(default=None, gt=0, strict=True)
    deck_id: int | None = Field(default=None, gt=0, strict=True)
    commander: Commander = ''


class ProfileInput(BaseModel):
    name: Name
    archived: bool = False


class DeckInput(BaseModel):
    profile_id: int = Field(gt=0, strict=True)
    name: Name
    commander: Commander = ''
    decklist: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100000)]
    archived: bool = False


class AudioStartInput(BaseModel):
    input_device: int = Field(ge=0, strict=True)


class AudioOutputInput(BaseModel):
    output_device: int | None = Field(ge=0, strict=True)


class TranscriptInput(BaseModel):
    game_id: int
    started_at: datetime
    ended_at: datetime
    text: str
    processing_time: float


def local_admin(request: Request):
    # Vérifier le pair TCP direct et le Host, pas les en-têtes transférés par un proxy.
    try:
        peer = ipaddress.ip_address(request.client.host)
        host = urlsplit('http://' + request.headers.get('host', 'INVALID')).hostname
        allowed = peer.is_loopback and host in ('localhost', '127.0.0.1', '::1')
    except (ValueError, AttributeError):
        allowed = False
    origin = request.headers.get('origin')
    if origin and origin != f'{request.url.scheme}://{request.headers.get("host")}':
        allowed = False
    if request.headers.get('sec-fetch-site') == 'cross-site':
        allowed = False
    if not allowed:
        raise HTTPException(status_code=403, detail="Administration réservée au navigateur de l'ordinateur hôte (localhost).")


class NewGame(BaseModel):
    players: list[PlayerInput] = Field(min_length=2, max_length=4)
    @field_validator('players')
    @classmethod
    def supported_player_count(cls, value):
        if len(value) not in (2, 4):
            raise ValueError('Une partie doit comporter 2 ou 4 joueurs.')
        return value


class GameAction(BaseModel):
    game_id: int = Field(gt=0, strict=True)


class LifeChange(GameAction):
    delta: int = Field(ge=-10000, le=10000, strict=True)
    @field_validator('delta')
    @classmethod
    def nonzero(cls, value):
        if value == 0:
            raise ValueError('Le changement doit être non nul.')
        return value


def create_app(db_path=None):
    store = GameStore(db_path or os.environ.get('GAME_DB', BASE.parent / 'data' / 'game.sqlite3'))
    audio_service = AudioService(store)
    commentary_engine = CommentaryEngine(
        store,
        synthesizer=synthesize,
        player=audio_service.play_commentary
    )
    app = FastAPI(title='Le cinquième joueur', version='0.2.0')

    @app.get('/api/game')
    def state():
        return store.state()

    @app.post('/api/game')
    def new_game(body: NewGame):
        try:
            return store.new_game([p.model_dump() for p in body.players])
        except ValueError as e:
            raise HTTPException(status_code=409, detail=str(e)) from e

    @app.post('/api/players/{seat}/life')
    def change_life(seat: Annotated[int, ApiPath(ge=1, le=4)], body: LifeChange):
        try:
            return store.change_life(body.game_id, seat, body.delta)
        except ValueError as e:
            raise HTTPException(status_code=409, detail=str(e)) from e

    @app.post('/api/game/undo')
    def undo(body: GameAction):
        try:
            return store.undo(body.game_id)
        except ValueError as e:
            raise HTTPException(status_code=409, detail=str(e)) from e

    @app.get('/api/events')
    def events(game_id: Annotated[int, Query(gt=0)], after: Annotated[int, Query(ge=0)] = 0, limit: Annotated[int, Query(ge=1, le=500)] = 100):
        return store.events(game_id, after, limit)

    @app.get('/api/catalog')
    def catalog():
        return store.catalog()

    @app.get('/admin', dependencies=[Depends(local_admin)], include_in_schema=False)
    def admin_page():
        return FileResponse(BASE / 'admin' / 'index.html', headers={'Cache-Control': 'no-store'})

    @app.get('/api/admin/catalog', dependencies=[Depends(local_admin)])
    def admin_catalog():
        return store.catalog(admin=True)

    def save(method, body, ident=None):
        try:
            return method(body.model_dump(), ident)
        except ValueError as e:
            raise HTTPException(status_code=409, detail=str(e)) from e

    @app.post('/api/admin/profiles', dependencies=[Depends(local_admin)])
    def add_profile(body: ProfileInput):
        return save(store.save_profile, body)

    @app.put('/api/admin/profiles/{ident}', dependencies=[Depends(local_admin)])
    def edit_profile(ident: Annotated[int, ApiPath(gt=0)], body: ProfileInput):
        return save(store.save_profile, body, ident)

    @app.post('/api/admin/decks', dependencies=[Depends(local_admin)])
    def add_deck(body: DeckInput):
        return save(store.save_deck, body)

    @app.put('/api/admin/decks/{ident}', dependencies=[Depends(local_admin)])
    def edit_deck(ident: Annotated[int, ApiPath(gt=0)], body: DeckInput):
        return save(store.save_deck, body, ident)

    @app.post('/api/admin/decks/{deck_id}/analyze',dependencies=[Depends(local_admin)])
    def analyze_deck(deck_id: int):
        deck = store.get_deck(deck_id)
        if deck is None:
            raise HTTPException(
                status_code=404,
                detail="Deck introuvable."
            )
        parsed_cards, warnings = parse(
            deck["decklist"],
            deck["commander"]
        )
        try:
            cards, missing, not_found = enrich_deck(
                parsed_cards
            )
        except requests.RequestException as e:
            raise HTTPException(
                status_code=502,
                detail="Impossible de communiquer avec Scryfall."
            ) from e
        result = {
            "deck_id": deck_id,
            "deck_name": deck["name"],
            "total_expected": sum(
                c["quantity"] for c in parsed_cards
            ),
            "total_found": sum(
                c["quantity"] for c in cards
            ),
            "distinct_found": len(cards),
            "cards": cards,
            "missing": missing,
            "not_found": not_found,
            "warnings": warnings
        }
        try:
            store.save_deck_analysis(deck, result)
        except ValueError as e:
            raise HTTPException(
                status_code=409,
                detail=str(e)
            ) from e
        return result

    @app.get('/api/admin/decks/{deck_id}/analysis',dependencies=[Depends(local_admin)])
    def read_deck_analysis(deck_id: int):
        result = store.get_deck_analysis(deck_id)
        if result is None:
            raise HTTPException(
                status_code=404,
                detail="Aucune analyse valide disponible."
            )
        return result

    @app.get("/api/admin/stt/context",dependencies=[Depends(local_admin)])
    def stt_context():
        state, analyses = store.get_commentary_data()
        prompt = build_stt_prompt(
            state,
            analyses
        )
        return {
            "game_id": state["game_id"],
            "player_count": len(state["players"]),
            "analyzed_decks": len(analyses),
            "prompt": prompt,
            "prompt_length": len(prompt),
            "prompt_tokens": count_prompt_tokens(prompt),
            "max_prompt_tokens": MAX_PROMPT_TOKENS
        }

    @app.post("/api/admin/stt/transcripts",dependencies=[Depends(local_admin)])
    def save_transcript(data: TranscriptInput):
        if not data.text.strip():
            raise HTTPException(
                status_code=400,
                detail="Transcription vide."
            )
        if (
            data.started_at.utcoffset() is None
            or data.ended_at.utcoffset() is None
        ):
            raise HTTPException(
                status_code=400,
                detail="Fuseau horaire requis."
            )
        if (
            data.ended_at < data.started_at
            or data.processing_time < 0
        ):
            raise HTTPException(
                status_code=400,
                detail="Durées invalides."
            )
        try:
            transcript_id = store.save_transcript(
                game_id=data.game_id,
                started_at=data.started_at.astimezone(
                    timezone.utc
                ).isoformat(),
                ended_at=data.ended_at.astimezone(
                    timezone.utc
                ).isoformat(),
                text=data.text.strip(),
                processing_time=data.processing_time
            )
        except ValueError as error:
            raise HTTPException(
                status_code=409,
                detail=str(error)
            ) from error
        return {
            "id": transcript_id,
            "saved": True
        }

    @app.get("/api/admin/stt/transcripts",dependencies=[Depends(local_admin)])
    def recent_transcripts():
        state = store.state()
        return {
            "game_id": state["game_id"],
            "transcripts": store.get_recent_transcripts(
                state["game_id"]
            )
        }

    @app.get("/api/admin/audio/devices", dependencies=[Depends(local_admin)])
    def audio_devices():
        return audio_service.list_devices()


    @app.get("/api/admin/audio/output", dependencies=[Depends(local_admin)])
    def audio_output():
        try:
            return audio_service.output_settings()
        except Exception as error:
            raise HTTPException(status_code=503, detail="Impossible de lister les sorties audio.") from error

    @app.put("/api/admin/audio/output", dependencies=[Depends(local_admin)])
    def set_audio_output(data: AudioOutputInput):
        try:
            return audio_service.set_output_device(data.output_device)
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        except Exception as error:
            raise HTTPException(status_code=503, detail="Sortie audio indisponible.") from error

    @app.post("/api/admin/audio/output/test", dependencies=[Depends(local_admin)])
    def test_audio_output():
        try:
            audio_service.play_commentary(make_test_audio())
            return {"played": True}
        except Exception as error:
            print("Erreur test sortie audio :", error)
            raise HTTPException(status_code=503, detail="Lecture impossible. Vérifie le périphérique sélectionné.") from error

    @app.get("/api/admin/audio/status", dependencies=[Depends(local_admin)])
    def audio_status():
        return audio_service.status()


    @app.post("/api/admin/audio/start", dependencies=[Depends(local_admin)])
    def audio_start(data: AudioStartInput):
        try:
            return audio_service.start(data.input_device)
        except RuntimeError as error:
            raise HTTPException(
                status_code=409,
                detail=str(error)
            ) from error


    @app.post("/api/admin/audio/stop", dependencies=[Depends(local_admin)])
    def audio_stop():
        return audio_service.stop()


    @app.on_event("shutdown")
    def shutdown_services():
        commentary_engine.stop(wait=True)
        audio_service.stop(wait=True)
        
    @app.get("/api/admin/commentary/context",dependencies=[Depends(local_admin)])
    def commentary_context():

        try:

            return build_context(store)

        except ValueError as error:

            raise HTTPException(
                status_code=409,
                detail=str(error)
            ) from error
            
    @app.get("/api/admin/commentary/llm-context",dependencies=[Depends(local_admin)])
    def commentary_llm_context():

        try:

            return build_llm_context(store)

        except ValueError as error:

            raise HTTPException(
                status_code=409,
                detail=str(error)
            ) from error
            
    @app.post("/api/admin/commentary/generate",dependencies=[Depends(local_admin)])
    def commentary_generate(data: CommentaryInput):

        if not data.external_processing_confirmed:

            raise HTTPException(
                status_code=403,
                detail=(
                    "Le traitement externe des données "
                    "doit être autorisé."
                )
            )

        try:

            return generate_commentary(
                store,
                include_transcripts=data.include_transcripts
            )

        except ValueError as error:

            raise HTTPException(
                status_code=409,
                detail=str(error)
            ) from error

        except RateLimitError as error:

            raise HTTPException(
                status_code=429,
                detail="Quota Groq atteint."
            ) from error

        except APIError as error:

            raise HTTPException(
                status_code=502,
                detail="Erreur de communication avec Groq."
            ) from error

        except RuntimeError as error:

            raise HTTPException(
                status_code=502,
                detail=str(error)
            ) from error
    @app.post("/api/admin/commentary/start",dependencies=[Depends(local_admin)])
    def commentary_start(data: CommentaryInput):
        
        try:

            return commentary_engine.start(
                external_processing_confirmed=(
                    data.external_processing_confirmed
                ),
                include_transcripts=data.include_transcripts
            )

        except PermissionError as error:

            raise HTTPException(
                status_code=403,
                detail=str(error)
            ) from error

        except (RuntimeError, ValueError) as error:

            raise HTTPException(
                status_code=409,
                detail=str(error)
            ) from error
            
    @app.post("/api/admin/commentary/stop",dependencies=[Depends(local_admin)])
    def commentary_stop():

        return commentary_engine.stop()
    
    @app.get("/api/admin/commentary/status", dependencies=[Depends(local_admin)])
    def commentary_status():

        return commentary_engine.status()

    app.mount('/', StaticFiles(directory=BASE / 'static', html=True), name='frontend')
    return app


app = create_app()



    





