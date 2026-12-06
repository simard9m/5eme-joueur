import sqlite3
from contextlib import closing
import tempfile
import unittest
from pathlib import Path
from fastapi.testclient import TestClient
from app.main import create_app

class LibraryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name)/'game.sqlite3'
        app = create_app(self.path)
        self.admin = TestClient(app, base_url='http://localhost:8000', client=('127.0.0.1', 50000))
        self.phone = TestClient(app, base_url='http://192.168.1.105:8000', client=('192.168.1.20', 50001))
        self.p = self.add_profile('Alice')
        self.q = self.add_profile('Bob')
        self.d = self.add_deck(self.p)
    def tearDown(self):
        self.admin.close(); self.phone.close(); self.tmp.cleanup()
    def add_profile(self, name):
        r = self.admin.post('/api/admin/profiles', json={'name':name})
        self.assertEqual(r.status_code,200,r.text); return r.json()['id']
    def add_deck(self, owner):
        r = self.admin.post('/api/admin/decks', json=self.deck_data(owner))
        self.assertEqual(r.status_code,200,r.text); return r.json()['id']
    def deck_data(self, owner, **kw):
        return dict(profile_id=owner,name='Deck A',commander='Commander A',decklist='1 Sol Ring\n1 Swamp',**kw)
    def start(self, players=None):
        return self.phone.post('/api/game',json={'players':players or [{'profile_id':self.p,'deck_id':self.d},{'profile_id':self.q}]})
    def test_admin_local_and_remote_denied(self):
        self.assertEqual(self.admin.get('/admin').status_code,200)
        for path in ('/admin','/api/admin/catalog'):
            self.assertEqual(self.phone.get(path).status_code,403)
        self.assertEqual(self.phone.post('/api/admin/profiles',json={'name':'intrus'}).status_code,403)
        self.assertEqual(self.phone.put(f'/api/admin/decks/{self.d}',json=self.deck_data(self.p)).status_code,403)
        self.assertEqual(self.phone.get('/admin/index.html').status_code,404)
        self.assertEqual(self.phone.get('/').status_code,200)
    def test_spoof_and_cross_origin_denied(self):
        self.assertEqual(self.phone.get('/api/admin/catalog',headers={'host':'localhost:8000','x-forwarded-for':'127.0.0.1'}).status_code,403)
        self.assertEqual(self.admin.get('/admin',headers={'host':'evil.example'}).status_code,403)
        self.assertEqual(self.admin.post('/api/admin/profiles',headers={'origin':'http://evil.example'},json={'name':'X'}).status_code,403)
    def test_catalog_minimal(self):
        data=self.phone.get('/api/catalog').json()
        self.assertEqual(len(data['profiles']),2); self.assertEqual(len(data['decks']),1)
        self.assertNotIn('decklist',data['decks'][0]); self.assertNotIn('Sol Ring',str(data))
        self.assertIn('Sol Ring',self.admin.get('/api/admin/catalog').text)
    def test_select_deck_and_guest(self):
        r=self.start([{'profile_id':self.p,'deck_id':self.d,'name':'spoof','commander':'spoof'},{'name':'Invité','commander':'Manual'}]);self.assertEqual(r.status_code,200,r.text)
        a,b=r.json()['players'];self.assertEqual((a['name'],a['commander'],a['deck_name'],a['life']),('Alice','Commander A','Deck A',40));self.assertEqual(b['name'],'Invité');self.assertNotIn('Sol Ring',r.text)
        self.assertNotIn('Sol Ring',self.phone.get('/api/events',params={'game_id':r.json()['game_id']}).text)
    def test_duplicate_profile_and_wrong_owner_rejected(self):
        old=self.phone.get('/api/game').json()['game_id']
        for players in [[{'profile_id':self.p},{'profile_id':self.p}],[{'profile_id':self.q,'deck_id':self.d},{'name':'Guest'}],[{'name':'Guest','deck_id':self.d},{'name':'Other'}],[{'profile_id':999},{'name':'Guest'}],[{}, {'name':'Guest'}]]:
            self.assertEqual(self.start(players).status_code,409)
            self.assertEqual(self.phone.get('/api/game').json()['game_id'],old)
    def test_snapshot_survives_edit(self):
        r=self.start();self.assertEqual(r.status_code,200,r.text);gid=r.json()['game_id']
        data=self.deck_data(self.p);data.update(name='Nouveau deck',commander='Autre commandant',decklist='1 Island')
        self.assertEqual(self.admin.put(f'/api/admin/decks/{self.d}',json=data).status_code,200)
        self.admin.put(f'/api/admin/profiles/{self.p}',json={'name':'Alice 2'})
        state=self.phone.get('/api/game').json();self.assertEqual(state['players'][0]['deck_name'],'Deck A');self.assertEqual(state['players'][0]['name'],'Alice')
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute('SELECT decklist_snapshot FROM game_selections WHERE game_id=? AND seat=1',(gid,)).fetchone()[0],'1 Sol Ring\n1 Swamp')
        self.assertEqual(self.start().json()['players'][0]['deck_name'],'Nouveau deck')
    def test_archive(self):
        self.admin.put(f'/api/admin/decks/{self.d}',json=self.deck_data(self.p,archived=True))
        self.assertEqual(self.phone.get('/api/catalog').json()['decks'],[]);self.assertEqual(self.start().status_code,409)
        self.admin.put(f'/api/admin/decks/{self.d}',json=self.deck_data(self.p))
        self.admin.put(f'/api/admin/profiles/{self.p}',json={'name':'Alice','archived':True})
        self.assertEqual(self.phone.get('/api/catalog').json()['decks'],[]);self.assertEqual(self.start().status_code,409)
    def test_validation(self):
        self.assertEqual(self.admin.post('/api/admin/profiles',json={'name':' '}).status_code,422)
        self.assertEqual(self.admin.post('/api/admin/decks',json=self.deck_data(999)).status_code,409)
        data=self.deck_data(self.p);data['decklist']=' ';self.assertEqual(self.admin.post('/api/admin/decks',json=data).status_code,422)
    def test_persistence(self):
        with TestClient(create_app(self.path),base_url='http://localhost:8000',client=('127.0.0.1',50000)) as new:
            self.assertEqual(new.get('/api/admin/catalog').json()['decks'][0]['decklist'],'1 Sol Ring\n1 Swamp')
    def test_four_player_selection(self):
        r=self.start([{'profile_id':self.p,'deck_id':self.d},{'profile_id':self.q},{'name':'C'},{'name':'D'}]);self.assertEqual(r.status_code,200);self.assertEqual(r.json()['player_count'],4)

class MigrationTests(unittest.TestCase):
    def test_v011_schema(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'old.sqlite3'
            with closing(sqlite3.connect(path)) as db:
                db.executescript('''CREATE TABLE games (id INTEGER PRIMARY KEY,created_at TEXT NOT NULL);
                CREATE TABLE players (game_id INTEGER NOT NULL REFERENCES games(id),seat INTEGER NOT NULL,name TEXT NOT NULL,commander TEXT NOT NULL,life INTEGER NOT NULL,PRIMARY KEY(game_id,seat));
                CREATE TABLE events (id INTEGER PRIMARY KEY AUTOINCREMENT,game_id INTEGER NOT NULL REFERENCES games(id),kind TEXT NOT NULL,created_at TEXT NOT NULL,payload TEXT NOT NULL,reverses_id INTEGER UNIQUE REFERENCES events(id));
                INSERT INTO games VALUES(1,'2026-12-05T00:00:00+00:00'); INSERT INTO players VALUES(1,1,'Old A','',32),(1,2,'Old B','',40);
                INSERT INTO events VALUES(1,1,'life_changed','2026-12-05T00:00:00+00:00','{"seat":1,"player":"Old A","before":40,"after":32,"delta":-8}',NULL);''')
                db.commit()
            with TestClient(create_app(path)) as c:
                state=c.get('/api/game').json();self.assertEqual(state['players'][0]['life'],32);self.assertIsNone(state['players'][0]['profile_id']);self.assertEqual(len(state['events']),1)
                self.assertEqual(c.post('/api/game/undo',json={'game_id':1}).json()['players'][0]['life'],40)
