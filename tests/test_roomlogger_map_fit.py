"""Offline map geometry and transient roster checks."""
import ast
import unittest
from pathlib import Path

src=(Path(__file__).resolve().parents[1]/'Habbo_Companion.pyw').read_text(encoding='utf-8')
names={'roomlogger_map_fit','roomlogger_map_occupants'}
nodes=[n for n in ast.parse(src).body if getattr(n,'name',None) in names]
ns={}
exec(compile(ast.Module(body=nodes,type_ignores=[]),'map-fit','exec'),ns)

class MapFitTests(unittest.TestCase):
    def test_fit_crops_empty_margin_preserving_world_coordinates(self):
        rows=('xxxx','xx00','xx00','xxxx')
        for width,height in ((320,180),(900,1300),(220,100)):
            left,top,n=ns['roomlogger_map_fit'](rows,width,height)
            self.assertGreaterEqual(left+2*n,0)
            self.assertGreaterEqual(top+n,0)
            self.assertLessEqual(left+4*n,width)
            self.assertLessEqual(top+3*n,height)
            self.assertAlmostEqual(left+3*n,width/2)
            self.assertAlmostEqual(top+2*n,height/2)
            self.assertEqual(int(((left+2.5*n)-left)//n),2)
        self.assertIsNone(ns['roomlogger_map_fit'](('xxx',),200,200))

    def test_only_current_room_confirmed_visible_players(self):
        view=('a',3,42,('00','0x'))
        roster={'generation':3,'room':42,'players':{1:(11,'Own'),2:(22,'Guest'),
                                                    3:(33,'Unknown'),4:(44,'Outside')}}
        tiles=(3,42,{11:(0,0),22:(1,0),44:(1,1),99:(0,1)})
        get=ns['roomlogger_map_occupants']
        self.assertEqual(get(view,roster,tiles,1),((0,0,'Own',True),(1,0,'Guest',False)))
        self.assertEqual(get(view,roster,(2,42,tiles[2]),1),())
        self.assertEqual(get(view,dict(roster,room=43),tiles,1),())
        roster['players'].pop(2)
        self.assertEqual(get(view,roster,tiles,1),((0,0,'Own',True),))
