"""Offline regression for the colour-coded Discord room map."""
import ast
import re
import unittest
from pathlib import Path
from types import SimpleNamespace

source=(Path(__file__).resolve().parents[1]/'Habbo_Companion.pyw').read_text(encoding='utf-8')
node=next(n for n in ast.walk(ast.parse(source)) if isinstance(n,ast.FunctionDef)
          and n.name=='_discord_map_snapshot')
ns={'re':re}
exec(compile(ast.Module(body=[node],type_ignores=[]),'discord-map','exec'),ns)

class DiscordMapStyleTests(unittest.TestCase):
    def make_map(self,rows,positions,bounds=None):
        views={'1':('owner',1,42,rows),'2':('guest',1,42,rows)}
        app=SimpleNamespace(_discord_slot_view=lambda b,s:views.get(s),
                            _discord_slot_label=lambda v:v[0],
                            _bot_anti_afk_positions=positions)
        bridge=SimpleNamespace(slots={'1':'owner','2':'guest'},account='owner',
                               relay=SimpleNamespace(room=42,area_bounds=bounds))
        return ns['_discord_map_snapshot'](app,bridge)

    def test_colours_names_and_coordinates(self):
        result=self.make_map(('x000','0000'),
                             {'owner':(42,1,0),'guest':(42,2,1)},(0,1,1,1))
        self.assertIn('⬛🔵⬜⬜',result)
        self.assertIn('🟩🟩🟣⬜',result)
        self.assertIn('🔵 **owner** · Slot 1 · (1, 0) · Owner',result)
        self.assertIn('🟣 **guest** · Slot 2 · (2, 1)',result)

    def test_overlapping_avatars_and_unknown_positions(self):
        result=self.make_map(('00',),{'owner':(42,0,0),'guest':(42,0,0)})
        self.assertIn('✳️⬜',result)
        self.assertIn('Slot 1 · (0, 0)',result)
        self.assertIn('Slot 2 · (0, 0)',result)
        result=self.make_map(('00',),{'owner':(42,0,0)})
        self.assertIn('Slot 2 · position unknown',result)

    def test_large_map_uses_compact_fallback_or_message(self):
        result=self.make_map(('0'*30,)*30,{'owner':(42,0,0),'guest':(42,1,0)},(0,0,29,29))
        self.assertIn('A **owner**',result)
        self.assertIn('B **guest**',result)
        self.assertLessEqual(len(result.encode('utf-16-le'))//2,1900)
        self.assertIn('too large',self.make_map(('0'*100,)*100,{}))
