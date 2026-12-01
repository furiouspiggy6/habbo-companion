"""Offline map movement tests."""
import ast
import unittest
from pathlib import Path
from types import SimpleNamespace
SOURCE=(Path(__file__).resolve().parents[1]/'Habbo_Companion.pyw').read_text(encoding='utf-8')
APP=next(n for n in ast.parse(SOURCE).body if isinstance(n,ast.ClassDef) and n.name=='ChatOverlayApp')
node=next(n for n in APP.body if isinstance(n,ast.FunctionDef) and n.name=='_roomlogger_map_walk')
ns={}
exec(compile(ast.Module(body=[node],type_ignores=[]),'map-walk','exec'),ns)
walk=ns['_roomlogger_map_walk']

class MapMovementTests(unittest.TestCase):
    def test_single_account_and_valid_tile(self):
        view=('a',1,42,('0x','00'))
        calls=[]
        account={'id':'a'}
        app=SimpleNamespace(_roomlogger_map_current=lambda ident:view,
            _account_profiles=[account],_bot_anti_afk_positions={'a':(7,0,0)},
            _bot_pending_room={},_bot_action_inflight=set(),
            bot_status_var=SimpleNamespace(get=lambda:'not ready'))
        def send(**kwargs):
            calls.append(kwargs)
            app._bot_action_inflight.add('a')
        app._bot_send_action=send
        self.assertFalse(walk(app,view,(1,0))[0])
        self.assertFalse(walk(app,view,(2,1))[0])
        self.assertTrue(walk(app,view,(1,1))[0])
        self.assertEqual(calls,[{'account_override':account,'action_override':'Walk','tile_override':(1,1)}])
        self.assertFalse(walk(app,view,(0,1))[0])
        app._bot_action_inflight.clear()
        app._roomlogger_map_current=lambda ident:('a',2,42,('0x','00'))
        self.assertFalse(walk(app,view,(0,1))[0])
        self.assertEqual(len(calls),1)
