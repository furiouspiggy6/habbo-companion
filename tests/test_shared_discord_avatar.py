"""Offline regression for shared owner-approved Discord avatar grants."""
import ast
import re
import time
import threading
from unittest.mock import Mock
import unittest
from pathlib import Path
from types import SimpleNamespace

source=(Path(__file__).resolve().parents[1]/'Habbo_Companion.pyw').read_text(encoding='utf-8')
names={'_discord_assignment_command','_discord_assigned_view','_roomlogger_reply_dispatch',
       '_roomlogger_private_reply_dispatch','_roomlogger_private_send_result','_discord_announce_ready'}
nodes=[n for n in ast.walk(ast.parse(source)) if isinstance(n,ast.FunctionDef) and n.name in names]
ns={'re':re,'time':time}
exec(compile(ast.Module(body=nodes,type_ignores=[]),'shared-grants','exec'),ns)


class SharedAvatarTests(unittest.TestCase):
    def test_multiple_grants_and_independent_revocation(self):
        owner='123456789012345678'
        one='234567890123456789'
        two='345678901234567890'
        notes=[]
        view=('shared',7,42,('00',))
        own=('owner',5,42,('00',))
        bridge=SimpleNamespace(user=owner,account='owner',all_users=True,
            assignments={},slots={'1':'owner','2':'shared'},
            relay=SimpleNamespace(notice=notes.append,room=42),
            owner_assignment_changed=Mock())
        app=SimpleNamespace(_discord_slot_view=lambda b,s:{'1':own,'2':view}.get(s),
                            _discord_slot_label=lambda v:v[0])
        app._discord_assigned_view=ns['_discord_assigned_view'].__get__(app)
        command=ns['_discord_assignment_command'].__get__(app)
        command(bridge,one,'!assign '+one+' 2')
        self.assertEqual(bridge.assignments,{})
        command(bridge,owner,'!assign '+one+' 2')
        command(bridge,owner,'!assign '+two+' 2')
        self.assertEqual(bridge.assignments,{one:('2',7),two:('2',7)})
        self.assertEqual(app._discord_assigned_view(bridge,one),view)
        self.assertEqual(app._discord_assigned_view(bridge,two),view)
        command(bridge,owner,'!accounts')
        self.assertIn('2 assigned',notes[-1])
        command(bridge,owner,'!unassign '+one)
        self.assertIsNone(app._discord_assigned_view(bridge,one))
        self.assertEqual(app._discord_assigned_view(bridge,two),view)
        command(bridge,owner,'!assign '+one+' 1')
        self.assertEqual(bridge.assignments[one],('1',5))
        self.assertEqual(app._discord_assigned_view(bridge,one),own)
        app._discord_slot_view=lambda b,s:('shared',8,42,('00',))
        self.assertIsNone(app._discord_assigned_view(bridge,two))

    def test_members_choose_and_share_without_owner(self):
        owner='123456789012345678'
        one='234567890123456789'
        two='345678901234567890'
        notes=[]
        view=('shared',7,42,('00',))
        own=('owner',5,42,('00',))
        bridge=SimpleNamespace(user=owner,account='owner',all_users=True,
            assignments={},slots={'1':'owner','2':'shared'},
            relay=SimpleNamespace(notice=notes.append,room=42),
            owner_assignment_changed=Mock())
        app=SimpleNamespace(_discord_slot_view=lambda b,s:{'1':own,'2':view}.get(s),
                            _discord_slot_label=lambda v:v[0])
        app._discord_assigned_view=ns['_discord_assigned_view'].__get__(app)
        command=ns['_discord_assignment_command'].__get__(app)
        command(bridge,one,'!accounts')
        self.assertIn('2 — shared',notes[-1])
        self.assertIn('1 — owner',notes[-1])
        self.assertIn('relay avatar',notes[-1])
        command(bridge,one,'!assign 2')
        command(bridge,two,'!join 2')
        self.assertEqual(bridge.assignments,{one:('2',7),two:('2',7)})
        command(bridge,one,'!whoami')
        self.assertIn('shared',notes[-1])
        command(bridge,one,'!unassign '+two)
        self.assertIn(two,bridge.assignments)
        command(bridge,one,'!leave')
        self.assertNotIn(one,bridge.assignments)
        self.assertIn(two,bridge.assignments)
        bridge.all_users=False
        command(bridge,one,'!assign 2')
        self.assertNotIn(one,bridge.assignments)

    def test_non_owner_can_share_primary_relay_avatar(self):
        owner='123456789012345678'
        one='234567890123456789'
        two='345678901234567890'
        notes=[]
        view=('primary',5,42,('00',))
        bridge=SimpleNamespace(user=owner,account='primary',all_users=True,
            assignments={},slots={'1':'primary'},
            relay=SimpleNamespace(notice=notes.append,room=42),
            owner_assignment_changed=Mock())
        app=SimpleNamespace(_discord_slot_view=lambda b,s:view if s=='1' else None,
                            _discord_slot_label=lambda v:v[0])
        app._discord_assigned_view=ns['_discord_assigned_view'].__get__(app)
        command=ns['_discord_assignment_command'].__get__(app)
        command(bridge,owner,'!assign 1')
        command(bridge,owner,'!unassign')
        command(bridge,one,'!accounts')
        self.assertIn('1 — primary',notes[-1])
        command(bridge,one,'!assign 1')
        command(bridge,two,'!assign 1')
        self.assertEqual(bridge.assignments,{one:('1',5),two:('1',5)})
        self.assertEqual(app._discord_assigned_view(bridge,one),view)
        self.assertEqual(app._discord_assigned_view(bridge,two),view)
        self.assertIn('2 member(s) sharing',notes[-1])
        bridge.all_users=False
        command(bridge,owner,'!unassign '+one)
        command(bridge,one,'!assign 1')
        self.assertNotIn(one,bridge.assignments)

    def test_owner_unassign_blocks_fallback_chat_and_walk(self):
        owner='123456789012345678'
        notes=[]
        relay=SimpleNamespace(notice=notes.append,room=42,stopped=threading.Event())
        bridge=SimpleNamespace(user=owner,account='primary',all_users=True,
            assignment_mode=True,assignments={},slots={'1':'primary'},relay=relay,
            stop=threading.Event(),reply_action=lambda text:('Say',text,None),
            owner_explicit_assignment=False,owner_assignment_changed_at=0.0)
        def changed():
            bridge.owner_explicit_assignment=True
            bridge.owner_assignment_changed_at=time.monotonic()
        bridge.owner_assignment_changed=changed
        app=SimpleNamespace(_roomlogger_reply=bridge,_roomlogger=relay,
                            _discord_slot_view=lambda b,s:('primary',1,42,('00',)),
                            _discord_slot_label=lambda v:v[0],
                            _roomlogger_map_current=Mock(),
                            _roomlogger_map_walk=Mock(),_bot_send_action=Mock())
        for name in names:setattr(app,name,ns[name].__get__(app))
        app._discord_assignment_command(bridge,owner,'!whoami')
        self.assertIn('No assigned avatar',notes[-1])
        app._roomlogger_reply_dispatch(bridge,time.monotonic(),'hello',owner)
        app._bot_send_action.assert_not_called()
        app._discord_assignment_command(bridge,owner,'!unassign')
        app._discord_assignment_command(bridge,owner,'!whoami')
        self.assertIn('No assigned avatar',notes[-1])
        app._discord_assignment_command(bridge,owner,'!walk 1 1')
        app._roomlogger_reply_dispatch(bridge,time.monotonic(),'hello',owner)
        app._roomlogger_map_current.assert_not_called()
        app._roomlogger_map_walk.assert_not_called()
        app._bot_send_action.assert_not_called()
        self.assertIn('No assigned avatar',notes[-1])

    def test_private_dm_dispatch_sends_for_assigned_non_admin(self):
        owner='123456789012345678'
        member='234567890123456789'
        relay=SimpleNamespace(room=42,stopped=threading.Event())
        bridge=SimpleNamespace(user=owner,account='primary',all_users=True,
            assignment_mode=True,assignments={member:('1',5)},slots={'1':'primary'},
            relay=relay,_running=lambda:True,private_recipient=lambda:member,
            owner_assignment_changed_at=1.0,_dm_notice=Mock(),
            reply_action=lambda body:('Whisper','hello','cheesecake'))
        account={'id':'primary','launch_mode':'clientless'}
        session=SimpleNamespace(authenticated=True,stop=threading.Event())
        app=SimpleNamespace(_roomlogger_reply=bridge,_roomlogger=relay,
            _discord_slot_view=lambda b,s:('primary',5,42,('00',)),
            _account_profiles=[account],_tcp_sessions={'primary':session},
            _tcp_generation={'primary':5},_bot_anti_afk_rooms={'primary':42},
            _bot_pending_room={},_coffee_room_state={'primary':{'room':42,'generation':5,
                'players':{1:(1,'Cheesecake')}}},_bot_last_action_at={},
            _bot_action_inflight=set(),root=Mock(),bot_status_var=Mock())
        def send(**kwargs):app._bot_action_inflight.add('primary')
        app._bot_send_action=Mock(side_effect=send)
        for name in names:setattr(app,name,ns[name].__get__(app))
        app._roomlogger_private_reply_dispatch(bridge,time.monotonic(),':whisper cheesecake hello',owner,1.0)
        app._bot_send_action.assert_not_called()
        app._roomlogger_private_reply_dispatch(bridge,time.monotonic(),':whisper cheesecake hello',member,1.0)
        app._bot_send_action.assert_called_once_with(account_override=account,action_override='Whisper',
            text_override='hello',recipient_override='Cheesecake')
        app._roomlogger_private_send_result('primary',5,'socket closed')
        bridge._dm_notice.assert_called_once_with('Whisper to Cheesecake failed: socket closed')
        app._bot_action_inflight.clear()
        app._bot_send_action.reset_mock()
        bridge.owner_assignment_changed_at=2.0
        app._roomlogger_private_reply_dispatch(bridge,time.monotonic(),':whisper cheesecake hello',member,1.0)
        app._bot_send_action.assert_not_called()

    def test_connection_announcement_only_once_per_live_session(self):
        notices=[]
        view=('primary',5,42,('00',))
        views={'1':view,'2':None}
        bridge=SimpleNamespace(slots={'1':'primary','2':'other'},all_users=True,
            announced_avatars={},assignments={},
            relay=SimpleNamespace(notice=notices.append))
        app=SimpleNamespace(_discord_slot_view=lambda b,s:views.get(s),
                            _discord_slot_label=lambda v:'Cheesecake')
        announce=ns['_discord_announce_ready']
        announce(app,bridge)
        announce(app,bridge)
        self.assertEqual(len(notices),1)
        self.assertIn('Cheesecake is connected to Habbo',notices[0])
        self.assertIn('!assign 1',notices[0])
        self.assertEqual(bridge.assignments,{})
        views['1']=None
        announce(app,bridge)
        self.assertEqual(bridge.announced_avatars,{})
        views['1']=('primary',6,42,('00',))
        announce(app,bridge)
        self.assertEqual(len(notices),2)
        self.assertEqual(bridge.assignments,{})
