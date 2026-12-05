"""Offline checks for one-click AI connection and area arrival."""
import unittest
from types import SimpleNamespace
from unittest.mock import Mock
from persona_responder_ui import PersonaResponderMixin


class AIAccountConnectTests(unittest.TestCase):
    def test_area_tile_excludes_walls_occupants_and_attempts(self):
        pick=PersonaResponderMixin._multi_persona_area_tile
        rows=('xxxx','x000','x000')
        self.assertEqual(pick(rows,(1,1,3,2),(0,1),{(1,1)},{(1,2)}),(2,1))
        self.assertIsNone(pick(rows,(0,0,0,2),(1,1),set(),set()))

    def test_generation_change_cancels_pending_job(self):
        app=Mock()
        app._multi_persona_notice.get.return_value=True
        app._multi_persona_connecting={'a':{'generation':1,'deadline':100}}
        app._account_profiles=[{'id':'a','label':'A'}]
        app._tcp_generation={'a':2}
        app._multi_persona_runs={}
        PersonaResponderMixin._multi_persona_connect_tick(app,10)
        self.assertFalse(app._multi_persona_connecting)
        self.assertFalse(app._multi_persona_runs)
        app._bot_send_action.assert_not_called()

    def test_waits_for_confirmed_room_and_position(self):
        app=Mock()
        app._multi_persona_notice.get.return_value=True
        app._multi_persona_connecting={'a':{'generation':1,'deadline':100,'room':42}}
        app._account_profiles=[{'id':'a','label':'A'}]
        app._tcp_generation={'a':1}
        app._tcp_inflight={'a'}
        app._tcp_sessions={'a':None}
        app._bot_anti_afk_positions={}
        app._multi_persona_context.return_value=None
        app._multi_persona_runs={}
        PersonaResponderMixin._multi_persona_connect_tick(app,10)
        self.assertIn('a',app._multi_persona_connecting)
        self.assertFalse(app._multi_persona_runs)
        app._bot_send_action.assert_not_called()


if __name__=='__main__':
    unittest.main()
