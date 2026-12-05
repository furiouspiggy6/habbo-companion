"""Offline regression for owner-only saved account login from Discord."""
import ast
import queue
import re
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace

source=(Path(__file__).resolve().parents[1]/'Habbo_Companion.pyw').read_text(encoding='utf-8')
tree=ast.parse(source)
names={'RoomLoggerReplyBridge','_discord_assignment_command','_discord_saved_account_command','_discord_login_refresh'}
nodes=[n for n in ast.walk(tree) if isinstance(n,(ast.ClassDef,ast.FunctionDef)) and n.name in names]
ns={'re':re,'queue':queue,'threading':threading,'time':time}
exec(compile(ast.Module(body=nodes,type_ignores=[]),'discord-login','exec'),ns)

class DiscordLoginTests(unittest.TestCase):
    def setUp(self):
        self.owner='123456789012345678'
        self.guest='234567890123456789'
        self.channel='345678901234567890'
        self.notes=[]
        self.calls=[]
        relay=SimpleNamespace(room=42,webhook='https://discord.com/api/webhooks/456789012345678901/example',
                              notice=self.notes.append,stopped=threading.Event())
        self.bridge=ns['RoomLoggerReplyBridge']('x'*60,self.channel,self.owner,'a',relay,lambda x:None,all_users=True)
        self.bridge.assignment_mode=True
        self.bridge.slots={'1':'a','2':'b','3':'c'}
        self.app=SimpleNamespace(_account_profiles=[
            {'id':'a','label':'Main','launch_mode':'clientless'},
            {'id':'b','label':'Alt','launch_mode':'clientless_gearth'},
            {'id':'c','label':'Private','launch_mode':'air'}],
            _tcp_inflight=set(),_tcp_sessions={},_tcp_generation={},_bot_pending_room={},
            _bot_anti_afk_rooms={},_account_auto_running=False)
        self.app._bot_run_account=self.launch
        self.app._discord_saved_account_command=ns['_discord_saved_account_command'].__get__(self.app)
        self.command=ns['_discord_assignment_command'].__get__(self.app)
    def launch(self,account,**kwargs):
        self.calls.append((account['id'],kwargs))
        self.app._tcp_inflight.add(account['id'])
        self.app._tcp_generation[account['id']]=1
    def message(self,content,user=None,channel=None):
        return self.bridge.message_text({'channel_id':channel or self.channel,
            'author':{'id':user or self.owner},'content':content})
    def test_owner_only_parser_and_dispatch(self):
        for command in ('!login 2','!connect 2','!savedaccounts'):
            self.assertEqual(self.message(command),command)
            self.assertIsNone(self.message(command,self.guest))
            self.command(self.bridge,self.guest,command)
        self.assertEqual(self.calls,[])
        self.assertEqual(self.notes,[])
        self.assertIsNone(self.message('!login 2 password'))
        self.bridge.map_channel='567890123456789012'
        self.assertIsNone(self.message('!login 2',channel=self.bridge.map_channel))
    def test_saved_mode_and_room_and_no_duplicate(self):
        self.command(self.bridge,self.owner,'!login 2')
        self.assertEqual(self.calls,[('b',{'room_override':42,'force_direct':False,'force_gearth':True})])
        self.command(self.bridge,self.owner,'!connect 2')
        self.assertEqual(len(self.calls),1)
        self.command(self.bridge,self.owner,'!login 3')
        self.assertEqual(len(self.calls),1)
        self.command(self.bridge,self.owner,'!login 1')
        self.assertEqual(self.calls[-1],('a',{'room_override':42,'force_direct':True,'force_gearth':False}))
    def test_saved_list_reports_state_and_hides_email_label(self):
        self.app._account_profiles[1]['label']='example@example.com'
        self.app._tcp_inflight.add('b')
        self.command(self.bridge,self.owner,'!savedaccounts')
        self.assertIn('1: Main (Offline)',self.notes[-1])
        self.assertIn('2: Saved profile (Connecting)',self.notes[-1])
        self.assertNotIn('example@',self.notes[-1])
        self.assertNotIn('3:',self.notes[-1])

    def test_login_reports_only_confirmed_result(self):
        self.command(self.bridge,self.owner,'!login 2')
        self.assertEqual(self.notes,[])
        refresh=ns['_discord_login_refresh']
        refresh(self.app,self.bridge)
        self.assertEqual(self.notes,[])
        self.app._tcp_inflight.remove('b')
        self.app._tcp_sessions['b']=SimpleNamespace(authenticated=True,stop=threading.Event())
        refresh(self.app,self.bridge)
        self.assertEqual(self.notes,[])
        self.app._bot_anti_afk_rooms['b']=42
        refresh(self.app,self.bridge)
        self.assertEqual(self.notes,['Slot 2: Connected and in the room.'])
        refresh(self.app,self.bridge)
        self.assertEqual(len(self.notes),1)

    def test_login_reports_failure_without_manual_status_check(self):
        self.command(self.bridge,self.owner,'!login 2')
        self.app._tcp_inflight.remove('b')
        ns['_discord_login_refresh'](self.app,self.bridge)
        self.assertIn('Login failed',self.notes[-1])
        self.assertFalse(self.bridge.login_pending)
