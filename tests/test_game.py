import tempfile
import unittest
from pathlib import Path
from fastapi.testclient import TestClient
from app.main import create_app

class GameTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / 'test.sqlite3'
        self.client = TestClient(create_app(self.path))
        self.game = self.client.get('/api/game').json()['game_id']
    def tearDown(self):
        self.client.close()
        self.tmp.cleanup()
    def change(self, seat, delta):
        return self.client.post(f'/api/players/{seat}/life', json={'game_id': self.game, 'delta': delta})
    def test_start(self):
        self.assertEqual([p['life'] for p in self.client.get('/api/game').json()['players']], [40]*4)
        self.assertEqual(self.client.get('/').status_code, 200)
    def test_life_event_and_negative_life(self):
        data = self.change(2, -45).json()
        self.assertEqual(data['players'][1]['life'], -5)
        self.assertEqual(data['events'][0]['payload']['delta'], -45)
    def test_undo_and_history(self):
        self.change(1, -5); self.change(1, 1)
        for expected in [35, 40]:
            data = self.client.post('/api/game/undo', json={'game_id': self.game}).json()
            self.assertEqual(data['players'][0]['life'], expected)
            self.assertEqual(data['events'][0]['kind'], 'life_corrected')
        self.assertEqual(self.client.post('/api/game/undo', json={'game_id': self.game}).status_code, 409)
        events = self.client.get('/api/events', params={'game_id':self.game}).json()
        self.assertEqual(len(events), 5)
        self.assertEqual(len(self.client.get('/api/events', params={'game_id':self.game,'after':events[1]['id']}).json()), 3)
    def test_validation(self):
        for seat, delta in [(5, 1), (1, 0), (1, 1.5), (1, True)]:
            self.assertEqual(self.change(seat, delta).status_code, 422)
    def test_new_game_keeps_history_and_rejects_stale_action(self):
        self.change(3,-10)
        response=self.client.post('/api/game', json={'players':[{'name':f'Player {i}', 'commander':'Example'} for i in range(4)]})
        self.assertEqual(response.status_code,200)
        self.assertNotEqual(response.json()['game_id'],self.game)
        self.assertEqual([p['life'] for p in response.json()['players']], [40]*4)
        self.assertEqual(self.change(3,-1).status_code,409)
        self.assertEqual(len(self.client.get('/api/events',params={'game_id':self.game}).json()),2)
    def test_persistence(self):
        self.change(4,-7)
        with TestClient(create_app(self.path)) as second:
            self.assertEqual(second.get('/api/game').json()['players'][3]['life'],33)

    def new_game(self, count):
        return self.client.post('/api/game', json={'players':[{'name': f'Joueur {i+1}', 'commander': ''} for i in range(count)]})
    def test_two_player_mode(self):
        response = self.new_game(2)
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.game = data['game_id']
        self.assertEqual(data['player_count'], 2)
        self.assertEqual([p['life'] for p in data['players']], [40, 40])
        self.assertEqual(data['events'][0]['payload']['player_count'], 2)
        self.assertEqual(self.change(2,-5).json()['players'][1]['life'], 35)
        self.assertEqual(self.client.post('/api/game/undo',json={'game_id':self.game}).json()['players'][1]['life'],40)
    def test_reject_unsupported_counts(self):
        for count in (0,1,3,5):
            self.assertEqual(self.new_game(count).status_code,422)
        self.assertEqual(self.client.get('/api/game').json()['game_id'], self.game)
    def test_inactive_seats(self):
        self.game = self.new_game(2).json()['game_id']
        for seat in (3,4):
            self.assertEqual(self.change(seat,-1).status_code,409)
    def test_switch_modes_preserves_history(self):
        original = self.game
        self.change(4,-3)
        self.game = self.new_game(2).json()['game_id']
        duel = self.game
        self.change(2,-4)
        data = self.new_game(4).json()
        self.assertEqual(data['player_count'],4)
        self.assertEqual([p['life'] for p in data['players']],[40]*4)
        self.assertEqual(len(self.client.get('/api/events',params={'game_id':original}).json()),2)
        self.assertEqual(len(self.client.get('/api/events',params={'game_id':duel}).json()),2)
        self.assertEqual(self.change(2,-1).status_code,409)
    def test_two_player_persistence(self):
        self.game = self.new_game(2).json()['game_id']
        self.change(1,-6)
        with TestClient(create_app(self.path)) as second:
            data=second.get('/api/game').json()
            self.assertEqual(data['player_count'],2)
            self.assertEqual([p['life'] for p in data['players']],[34,40])

if __name__ == '__main__': unittest.main()
