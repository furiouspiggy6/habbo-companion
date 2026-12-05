"""Offline tests for room-local chat area filtering, no network."""
import ast
import re
import queue
import threading
import time
import unittest
from pathlib import Path

source=(Path(__file__).resolve().parents[1]/'Habbo_Companion.pyw').read_text(encoding='utf-8')
tree=ast.parse(source)
names={'roomlogger_area_bounds','roomlogger_area_contains','RoomLoggerTileView','RoomLoggerRelay'}
scope={'re':re,'queue':queue,'threading':threading,'time':time}
exec(compile(ast.Module(body=[n for n in tree.body if getattr(n,'name',None) in names],
                       type_ignores=[]),'area-filter','exec'),scope)

class AreaTests(unittest.TestCase):
    def test_rectangle_normalization_and_edges(self):
        bounds=scope['roomlogger_area_bounds']('15,9','10,4')
        self.assertEqual(bounds,(10,4,15,9))
        for pos in ((10,4),(15,9),(12,6)):
            self.assertTrue(scope['roomlogger_area_contains'](bounds,pos))
        for pos in ((9,4),(15,10),None):
            self.assertFalse(scope['roomlogger_area_contains'](bounds,pos))

    def test_tiles_update_and_invalidate(self):
        view=scope['RoomLoggerTileView']()
        view.observe('a',1,'ready',42)
        view.observe('a',1,'users',{100:(5,10,4)})
        self.assertEqual(view.position('a',1,42,5),(10,4))
        view.observe('a',1,'status',[(5,16,9,(20,20))])
        self.assertEqual(view.position('a',1,42,5),(16,9))
        view.observe('a',1,'remove',5)
        self.assertIsNone(view.position('a',1,42,5))
        view.observe('a',1,'users',{101:(5,10,4)})
        self.assertIsNone(view.position('a',2,42,5))
        view.observe('a',1,'ready',43)
        self.assertIsNone(view.position('a',1,42,5))
        self.assertIsNone(view.position('a',1,43,5))

    def test_floorplan_is_room_and_generation_scoped(self):
        view=scope['RoomLoggerTileView']()
        rows=('00','0x')
        view.observe('a',1,'floorplan',rows)
        self.assertIsNone(view.floorplan('a',1,42))
        view.observe('a',1,'ready',42)
        view.observe('a',1,'floorplan',rows)
        self.assertEqual(view.floorplan('a',1,42),rows)
        self.assertIsNone(view.floorplan('a',2,42))
        view.observe('a',1,'ready',43)
        self.assertIsNone(view.floorplan('a',1,43))
        view.observe('a',1,'floorplan',rows)
        view.forget('a')
        self.assertIsNone(view.floorplan('a',1,43))

    def test_relay_skips_outside_and_unknown(self):
        relay=scope['RoomLoggerRelay']('https://discord.com/api/webhooks/123/example','Clientless Bot','42')
        relay.area_bounds=(10,4,15,9)
        self.assertTrue(relay.offer('Clientless Bot',42,'Chat','User','inside',(12,6)))
        self.assertFalse(relay.offer('Clientless Bot',42,'Chat','User','outside',(20,6)))
        self.assertFalse(relay.offer('Clientless Bot',42,'Chat','User','unknown'))
        self.assertEqual(relay.area_filtered,2)
        relay.area_bounds=None
        self.assertTrue(relay.offer('Clientless Bot',42,'Chat','User','whole room'))

    def test_area_events_and_mute_are_independent(self):
        relay=scope['RoomLoggerRelay']('https://discord.com/api/webhooks/123/example','Clientless Bot','42')
        relay.area_bounds=(10,4,15,9)
        relay.area_events=True
        relay.set_muted('ALICE',True)
        players={100:(5,'Alice')}
        relay.observe_area(('a',1),players,{5:(9,4)})
        self.assertTrue(relay.pending.empty())
        relay.observe_area(('a',1),players,{5:(10,4)})
        self.assertIn('Alice has entered',relay.pending.get_nowait()[0])
        self.assertFalse(relay.offer('Clientless Bot',42,'Chat','Alice','muted',(10,4)))
        relay.observe_area(('a',1),players,{5:(12,4)})
        self.assertTrue(relay.pending.empty())
        relay.observe_area(('a',1),players,{5:(16,4)})
        self.assertIn('Alice has left',relay.pending.get_nowait()[0])
        relay.set_muted('alice',False)
        self.assertTrue(relay.offer('Clientless Bot',42,'Chat','Alice','unmuted',(10,4)))

    def test_area_baseline_and_remove(self):
        relay=scope['RoomLoggerRelay']('https://discord.com/api/webhooks/123/example','Clientless Bot','42')
        relay.area_bounds=(10,4,15,9)
        relay.area_events=True
        relay.observe_area(('a',1),{100:(5,'Alice')},{5:(10,4)})
        self.assertTrue(relay.pending.empty())
        relay.observe_area(('a',1),{}, {},removed=5)
        self.assertIn('Alice has left',relay.pending.get_nowait()[0])
        relay.observe_area(('a',2),{100:(5,'Alice')},{5:(10,4)})
        self.assertTrue(relay.pending.empty())

    def test_muted_in_room_only(self):
        relay=scope['RoomLoggerRelay']('https://discord.com/api/webhooks/123/example','Clientless Bot','42')
        relay.area_bounds=(10,4,15,9)
        for name in ('ALICE','bob','Absent'):
            relay.set_muted(name,True)
        players={100:(5,'Alice'),101:(6,'Bob'),102:(7,'Charlie')}
        self.assertEqual(relay.muted_in_room(players),['Alice','Bob'])
        players.pop(100)
        self.assertEqual(relay.muted_in_room(players),['Bob'])
        relay.set_muted('BOB',False)
        self.assertEqual(relay.muted_in_room(players),[])
        self.assertIn('absent',relay.muted_names)

    def test_users_in_area_includes_muted_and_excludes_unknown(self):
        relay=scope['RoomLoggerRelay']('https://discord.com/api/webhooks/123/example','Clientless Bot','42')
        relay.area_bounds=(10,4,15,9)
        relay.set_muted('Alice',True)
        players={100:(5,'Alice'),101:(6,'Bob'),102:(7,'Outside'),103:(8,'Unknown')}
        tiles={5:(10,4),6:(15,9),7:(16,9)}
        self.assertEqual(relay.users_in_area(players,tiles),['Alice','Bob'])
        tiles[5]=(9,4)
        self.assertEqual(relay.users_in_area(players,tiles),['Bob'])
        relay.area_bounds=None
        self.assertEqual(relay.users_in_area(players,tiles),[])

    def test_required_area_pauses_public_chat_until_selection(self):
        relay=scope['RoomLoggerRelay']('https://discord.com/api/webhooks/123/example','Clientless Bot','42')
        relay.require_area=True
        self.assertFalse(relay.offer('Clientless Bot',42,'Chat','User','not selected',(10,4)))
        relay.area_bounds=(10,4,15,9)
        self.assertFalse(relay.offer('Clientless Bot',42,'Chat','User','outside',(9,4)))
        self.assertTrue(relay.offer('Clientless Bot',42,'Chat','User','inside',(10,4)))
