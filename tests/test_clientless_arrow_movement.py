"""Offline arrow movement routing, without game requests."""
import ast
import unittest
from pathlib import Path
from types import SimpleNamespace

class ArrowMovementTests(unittest.TestCase):
    def test_confirmed_relative_tile_and_focus_guard(self):
        source=(Path(__file__).resolve().parents[1]/'Habbo_Companion.pyw').read_text(encoding='utf-8')
        app_node=next(n for n in ast.parse(source).body if isinstance(n,ast.ClassDef) and n.name=='ChatOverlayApp')
        method=next(n for n in app_node.body if isinstance(n,ast.FunctionDef) and n.name=='_bot_arrow_move')
        ns={}
        exec(compile(ast.Module(body=[method],type_ignores=[]),'arrow','exec'),ns)
        var=lambda value:SimpleNamespace(get=lambda:value,set=lambda x:None)
        calls=[]
        account={'id':'a'}
        app=SimpleNamespace(bot_arrow_var=var(True),_ui_active='bot',
            bot_arrow_status=var(''),_bot_selected_profile=lambda:account,
            _bot_anti_afk_positions={'a':(7,10,12)},_bot_anti_afk_rooms={'a':42},
            bot_x_var=var(''),bot_y_var=var(''),_bot_send_action=lambda **kw:calls.append(kw))
        move=ns['_bot_arrow_move']
        event=SimpleNamespace(widget=SimpleNamespace(winfo_class=lambda:'TButton'),keysym='Right',state=0)
        self.assertEqual(move(app,event),'break')
        self.assertEqual(calls[0]['tile_override'],(11,12))
        event.keysym='Up'
        move(app,event)
        self.assertEqual(calls[1]['tile_override'],(10,11))
        event.widget.winfo_class=lambda:'TEntry'
        self.assertIsNone(move(app,event))
        self.assertEqual(len(calls),2)
        event.widget.winfo_class=lambda:'TButton'
        app._bot_anti_afk_positions.clear()
        self.assertEqual(move(app,event),'break')
        self.assertEqual(len(calls),2)
