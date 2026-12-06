"""État officiel de la partie : aucune intervention du LLM."""
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path


class GameStore:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.transaction() as db:
            db.executescript('''
                CREATE TABLE IF NOT EXISTS games (
                    id INTEGER PRIMARY KEY, created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS players (
                    game_id INTEGER NOT NULL REFERENCES games(id),
                    seat INTEGER NOT NULL, name TEXT NOT NULL,
                    commander TEXT NOT NULL, life INTEGER NOT NULL,
                    PRIMARY KEY(game_id, seat)
                );
                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    game_id INTEGER NOT NULL REFERENCES games(id),
                    kind TEXT NOT NULL, created_at TEXT NOT NULL,
                    payload TEXT NOT NULL, reverses_id INTEGER UNIQUE REFERENCES events(id)
                );
            ''')
            db.executescript("""
                CREATE TABLE IF NOT EXISTS profiles (
                    id INTEGER PRIMARY KEY, name TEXT NOT NULL,
                    archived INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS decks (
                    id INTEGER PRIMARY KEY, profile_id INTEGER NOT NULL REFERENCES profiles(id),
                    name TEXT NOT NULL, commander TEXT NOT NULL, decklist TEXT NOT NULL,
                    archived INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS game_selections (
                    game_id INTEGER NOT NULL, seat INTEGER NOT NULL,
                    profile_id INTEGER REFERENCES profiles(id), deck_id INTEGER REFERENCES decks(id),
                    deck_name TEXT, decklist_snapshot TEXT,
                    PRIMARY KEY(game_id, seat), FOREIGN KEY(game_id, seat) REFERENCES players(game_id, seat)
                );
            """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS deck_analysis (
                    deck_id INTEGER PRIMARY KEY REFERENCES decks(id),
                    source_decklist TEXT NOT NULL,
                    source_commander TEXT NOT NULL,
                    result_json TEXT NOT NULL,
                    analyzed_at TEXT NOT NULL
                )
            """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS transcripts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    game_id INTEGER NOT NULL REFERENCES games(id),
                    started_at TEXT NOT NULL,
                    ended_at TEXT NOT NULL,
                    text TEXT NOT NULL,
                    processing_time REAL NOT NULL,
                    created_at TEXT NOT NULL
                )
            """)

            db.execute("""
                CREATE INDEX IF NOT EXISTS idx_transcripts_game_time
                ON transcripts(game_id, ended_at)
            """)
            if db.execute('SELECT id FROM games LIMIT 1').fetchone() is None:
                self._new_game(db, [{'name': f'Joueur {i}', 'commander': ''} for i in range(1, 5)])

    @contextmanager
    def transaction(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA foreign_keys = ON')
        try:
            db.execute('BEGIN IMMEDIATE')
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    @staticmethod
    def now():
        return datetime.now(timezone.utc).isoformat()

    def _event(self, db, game_id, kind, payload, reverses_id=None):
        db.execute('INSERT INTO events(game_id,kind,created_at,payload,reverses_id) VALUES(?,?,?,?,?)',
                   (game_id, kind, self.now(), json.dumps(payload, ensure_ascii=False), reverses_id))

    def _new_game(self, db, players):
        if len(players) not in (2, 4):
            raise ValueError('Une partie doit comporter 2 ou 4 joueurs.')
        game_id = db.execute('INSERT INTO games(created_at) VALUES(?)', (self.now(),)).lastrowid
        public_players = []
        seen = set()
        for seat, p in enumerate(players, 1):
            profile_id, deck_id = p.get('profile_id'), p.get('deck_id')
            name, commander = p.get('name'), p.get('commander', '')
            deck_name = snapshot = None
            if profile_id is not None:
                if profile_id in seen:
                    raise ValueError('Un profil ne peut occuper deux places.')
                seen.add(profile_id)
                profile = db.execute('SELECT * FROM profiles WHERE id=? AND archived=0', (profile_id,)).fetchone()
                if profile is None:
                    raise ValueError('Profil introuvable ou archivé.')
                name = profile['name']
            if deck_id is not None:
                deck = db.execute('SELECT * FROM decks WHERE id=? AND archived=0', (deck_id,)).fetchone()
                if profile_id is None or deck is None or deck['profile_id'] != profile_id:
                    raise ValueError('Deck introuvable, archivé ou non associé au joueur.')
                commander, deck_name, snapshot = deck['commander'], deck['name'], deck['decklist']
            if not name:
                raise ValueError('Un invité doit avoir un nom.')
            db.execute('INSERT INTO players VALUES(?,?,?,?,?)', (game_id, seat, name, commander, 40))
            db.execute('INSERT INTO game_selections VALUES(?,?,?,?,?,?)', (game_id, seat, profile_id, deck_id, deck_name, snapshot))
            public_players.append({'name': name, 'commander': commander, 'profile_id': profile_id, 'deck_id': deck_id, 'deck_name': deck_name})
        self._event(db, game_id, 'game_started', {'players': public_players, 'player_count': len(players), 'starting_life': 40})
        return game_id

    @staticmethod
    def _current_id(db):
        return db.execute('SELECT MAX(id) FROM games').fetchone()[0]

    @staticmethod
    def _decode(row):
        item = dict(row)
        item['payload'] = json.loads(item['payload'])
        return item

    def _state(self, db, game_id):
        players = [dict(r) for r in db.execute('SELECT p.seat,p.name,p.commander,p.life,s.profile_id,s.deck_id,s.deck_name FROM players p LEFT JOIN game_selections s ON p.game_id=s.game_id AND p.seat=s.seat WHERE p.game_id=? ORDER BY p.seat', (game_id,))]
        events = [self._decode(r) for r in db.execute('SELECT * FROM events WHERE game_id=? ORDER BY id DESC LIMIT 30', (game_id,))]
        return {'game_id': game_id, 'player_count': len(players), 'players': players, 'events': events}

    def state(self):
        with self.transaction() as db:
            return self._state(db, self._current_id(db))

    def new_game(self, players):
        with self.transaction() as db:
            return self._state(db, self._new_game(db, players))

    def change_life(self, game_id, seat, delta):
        with self.transaction() as db:
            if game_id != self._current_id(db):
                raise ValueError('Cette partie a été remplacée. Rechargez la page.')
            p = db.execute('SELECT * FROM players WHERE game_id=? AND seat=?', (game_id, seat)).fetchone()
            if p is None:
                raise ValueError('Joueur inconnu.')
            before = p['life']
            after = before + delta
            db.execute('UPDATE players SET life=? WHERE game_id=? AND seat=?', (after, game_id, seat))
            self._event(db, game_id, 'life_changed', {'seat': seat, 'player': p['name'], 'before': before, 'after': after, 'delta': delta})
            return self._state(db, game_id)

    def undo(self, game_id):
        with self.transaction() as db:
            if game_id != self._current_id(db):
                raise ValueError('Cette partie a été remplacée. Rechargez la page.')
            row = db.execute('''SELECT e.* FROM events e WHERE e.game_id=? AND e.kind='life_changed'
                AND NOT EXISTS (SELECT 1 FROM events u WHERE u.reverses_id=e.id)
                ORDER BY e.id DESC LIMIT 1''', (game_id,)).fetchone()
            if row is None:
                raise ValueError('Aucune modification de vie à annuler.')
            event = self._decode(row)
            p = event['payload']
            db.execute('UPDATE players SET life=? WHERE game_id=? AND seat=?', (p['before'], game_id, p['seat']))
            self._event(db, game_id, 'life_corrected', {'seat': p['seat'], 'player': p['player'], 'before': p['after'], 'after': p['before'], 'delta': -p['delta']}, event['id'])
            return self._state(db, game_id)

    def events(self, game_id, after, limit):
        with self.transaction() as db:
            return [self._decode(r) for r in db.execute('SELECT * FROM events WHERE game_id=? AND id>? ORDER BY id LIMIT ?', (game_id, after, limit))]

    def catalog(self, admin=False):
        with self.transaction() as db:
            if admin:
                profiles = [dict(r) for r in db.execute('SELECT * FROM profiles ORDER BY name COLLATE NOCASE,id')]
                decks = [dict(r) for r in db.execute("""
                    SELECT d.*,
                        CASE
                            WHEN a.deck_id IS NULL THEN 'never'
                            WHEN a.source_decklist = d.decklist
                                AND a.source_commander = d.commander THEN 'valid'
                            ELSE 'stale'
                        END AS analysis_status,
                        json_extract(a.result_json, '$.total_found') AS analysis_found,
                        json_extract(a.result_json, '$.total_expected') AS analysis_expected,
                        COALESCE(json_array_length(a.result_json, '$.warnings'), 0) AS analysis_warnings
                    FROM decks d
                    LEFT JOIN deck_analysis a ON a.deck_id = d.id
                    ORDER BY d.name COLLATE NOCASE, d.id
                """)]
            else:
                profiles = [dict(r) for r in db.execute('SELECT id,name FROM profiles WHERE archived=0 ORDER BY name COLLATE NOCASE,id')]
                decks = [dict(r) for r in db.execute('SELECT d.id,d.profile_id,d.name,d.commander FROM decks d JOIN profiles p ON p.id=d.profile_id WHERE d.archived=0 AND p.archived=0 ORDER BY d.name COLLATE NOCASE,d.id')]
            return {'profiles': profiles, 'decks': decks}

    def save_profile(self, data, profile_id=None):
        with self.transaction() as db:
            if profile_id is None:
                profile_id = db.execute('INSERT INTO profiles(name,archived,created_at) VALUES(?,?,?)', (data['name'], int(data['archived']), self.now())).lastrowid
            else:
                if not db.execute('UPDATE profiles SET name=?,archived=? WHERE id=?', (data['name'], int(data['archived']), profile_id)).rowcount:
                    raise ValueError('Profil introuvable.')
            return dict(db.execute('SELECT * FROM profiles WHERE id=?', (profile_id,)).fetchone())

    def save_deck(self, data, deck_id=None):
        with self.transaction() as db:
            if not db.execute('SELECT id FROM profiles WHERE id=?', (data['profile_id'],)).fetchone():
                raise ValueError('Propriétaire introuvable.')
            values = (data['profile_id'], data['name'], data['commander'], data['decklist'], int(data['archived']))
            if deck_id is None:
                deck_id = db.execute('INSERT INTO decks(profile_id,name,commander,decklist,archived,created_at) VALUES(?,?,?,?,?,?)', (*values, self.now())).lastrowid
            else:
                if not db.execute('UPDATE decks SET profile_id=?,name=?,commander=?,decklist=?,archived=? WHERE id=?', (*values, deck_id)).rowcount:
                    raise ValueError('Deck introuvable.')
            return dict(db.execute('SELECT * FROM decks WHERE id=?', (deck_id,)).fetchone())
        
    def get_deck(self, deck_id):

        with self.transaction() as db:

            row = db.execute(
                "SELECT * FROM decks WHERE id = ?",
                (deck_id,)
            ).fetchone()

            if row is None:
                return None

            return dict(row)
    def save_deck_analysis(self, deck, result):

        with self.transaction() as db:

            current = db.execute(
                "SELECT decklist, commander FROM decks WHERE id = ?",
                (deck["id"],)
            ).fetchone()

            if (
                current is None
                or current["decklist"] != deck["decklist"]
                or current["commander"] != deck["commander"]
            ):
                raise ValueError(
                    "Le deck a changé pendant l'analyse."
                )

            db.execute("""
                INSERT INTO deck_analysis (
                    deck_id,
                    source_decklist,
                    source_commander,
                    result_json,
                    analyzed_at
                )
                VALUES (?, ?, ?, ?, ?)

                ON CONFLICT(deck_id) DO UPDATE SET
                    source_decklist = excluded.source_decklist,
                    source_commander = excluded.source_commander,
                    result_json = excluded.result_json,
                    analyzed_at = excluded.analyzed_at
            """, (
                deck["id"],
                deck["decklist"],
                deck["commander"],
                json.dumps(result, ensure_ascii=False),
                self.now()
            ))

    def get_deck_analysis(self, deck_id):

        with self.transaction() as db:

            row = db.execute("""
                SELECT a.result_json

                FROM deck_analysis a

                JOIN decks d
                    ON d.id = a.deck_id

                WHERE a.deck_id = ?
                    AND a.source_decklist = d.decklist
                    AND a.source_commander = d.commander
            """, (deck_id,)).fetchone()

            if row is None:
                return None

            return json.loads(row["result_json"])
    def get_commentary_data(self):

        with self.transaction() as db:

            game_id = self._current_id(db)

            state = self._state(db, game_id)

            rows = db.execute("""
                SELECT s.seat, a.result_json

                FROM game_selections s

                JOIN players p
                    ON p.game_id = s.game_id
                    AND p.seat = s.seat

                JOIN deck_analysis a
                    ON a.deck_id = s.deck_id

                WHERE s.game_id = ?
                    AND a.source_decklist = s.decklist_snapshot
                    AND a.source_commander = p.commander

            """, (game_id,)).fetchall()

            analyses = {
                row["seat"]: json.loads(row["result_json"])
                for row in rows
            }

        return state, analyses
    
    def save_transcript(self,game_id,started_at,ended_at,text,processing_time):

        with self.transaction() as db:

            if game_id != self._current_id(db):

                raise ValueError(
                    "La partie active a changé."
                )

            cursor = db.execute("""
                INSERT INTO transcripts (
                    game_id,
                    started_at,
                    ended_at,
                    text,
                    processing_time,
                    created_at
                )
                VALUES (?, ?, ?, ?, ?, ?)
            """, (
                game_id,
                started_at,
                ended_at,
                text,
                processing_time,
                self.now()
            ))

            return cursor.lastrowid
        
    def get_recent_transcripts(self, game_id, limit=30):

        with self.transaction() as db:

            rows = db.execute("""
                SELECT *
                FROM transcripts
                WHERE game_id = ?
                ORDER BY ended_at DESC, id DESC
                LIMIT ?
            """, (
                game_id,
                limit
            )).fetchall()

            return [
                dict(row)
                for row in reversed(rows)
            ]