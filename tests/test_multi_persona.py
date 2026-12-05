"""Offline tests of multi-persona room/session and self-message isolation."""
import ast
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
import threading

source=(Path(__file__).resolve().parents[1]/'persona_responder_ui.py').read_text(encoding='utf-8')
names={'_multi_persona_context','_multi_persona_observe'}
nodes=[n for n in ast.walk(ast.parse(source)) if isinstance(n,ast.FunctionDef) and n.name in names]
ns={'time':time}
exec(compile(ast.Module(body=nodes,type_ignores=[]),'multi-persona','exec'),ns)

class MultiPersonaTests(unittest.TestCase):
    def test_room_scope_and_no_local_account_feedback(self):
        session=SimpleNamespace(authenticated=True,stop=threading.Event())
        players={1:(11,'One'),2:(22,'Two'),3:(33,'Guest')}
        app=SimpleNamespace(_tcp_sessions={'a':session,'b':session},
            _tcp_generation={'a':1,'b':1},_bot_anti_afk_rooms={'a':42,'b':42},
            _bot_pending_room={},_bot_self_ids={'a':1,'b':2},
            _coffee_room_state={a:dict(room=42,generation=1,players=players) for a in ('a','b')},
            _multi_persona_notice=SimpleNamespace(get=lambda:True))
        for name in names:setattr(app,name,ns[name].__get__(app))
        app._multi_persona_runs={a:dict(context=app._multi_persona_context(a),bot=Mock()) for a in ('a','b')}
        app._multi_persona_observe('a',42,11,'One','bot message')
        app._multi_persona_observe('a',42,22,'Two','bot message')
        for run in app._multi_persona_runs.values():run['bot'].observe.assert_not_called()
        app._multi_persona_observe('a',42,33,'Guest','hello')
        for run in app._multi_persona_runs.values():self.assertEqual(run['bot'].observe.call_count,1)
        app._bot_pending_room['b']=43
        app._multi_persona_observe('a',42,33,'Guest','again')
        self.assertEqual(app._multi_persona_runs['a']['bot'].observe.call_count,2)
        self.assertEqual(app._multi_persona_runs['b']['bot'].observe.call_count,1)
