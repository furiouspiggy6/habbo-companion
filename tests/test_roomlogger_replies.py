"""Offline Discord reply authorization and scope checks."""
import ast
import queue
import re
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace

SOURCE=(Path(__file__).resolve().parents[1]/'Habbo_Companion.pyw').read_text(encoding='utf-8')
TREE=ast.parse(SOURCE)
NODE=next(n for n in TREE.body if isinstance(n,ast.ClassDef) and n.name=='RoomLoggerReplyBridge')
NS={'re':re,'threading':threading,'time':time,'queue':queue}
exec(compile(ast.Module(body=[NODE],type_ignores=[]),'replies','exec'),NS)

class DiscordReplyTests(unittest.TestCase):
    def setUp(self):
        self.user='123456789012345678'
        self.channel='234567890123456789'
        self.hook='345678901234567890'
        self.relay=SimpleNamespace(webhook='https://discord.com/api/webhooks/'+self.hook+'/example',
                                   room=42,stopped=threading.Event())
        self.bridge=NS['RoomLoggerReplyBridge']('x'*60,self.channel,self.user,'account',self.relay,lambda x:None)

    def message(self,**kwargs):
        item={'channel_id':self.channel,'author':{'id':self.user},'content':'!say hello'}
        item.update(kwargs)
        return item

    def test_authorized_command(self):
        self.assertEqual(self.bridge.message_text(self.message()),'hello')
        for item in (self.message(author={'id':'other'}),self.message(channel_id='other'),
                     self.message(author={'id':self.user,'bot':True}),
                     self.message(webhook_id=self.hook),
                     self.message(content='!say '+'x'*161)):
            self.assertIsNone(self.bridge.message_text(item))

    def test_plain_messages_and_replies(self):
        self.assertEqual(self.bridge.message_text(self.message(content='ordinary discussion')),
                         'ordinary discussion')
        item=self.message(type=19,content='hello',referenced_message={
            'webhook_id':self.hook,'channel_id':self.channel})
        self.assertEqual(self.bridge.message_text(item),'hello')
        item['referenced_message']['webhook_id']='other'
        self.assertEqual(self.bridge.message_text(item),'hello')
        self.assertIsNone(self.bridge.message_text(self.message(type=7,content='joined')))

    def test_all_users_mode(self):
        bridge=NS['RoomLoggerReplyBridge']('x'*60,self.channel,'','account',self.relay,lambda x:None,all_users=True)
        other='456789012345678901'
        self.assertEqual(bridge.message_text(self.message(author={'id':other},content='hello from another user')),'hello from another user')
        self.assertEqual(bridge.message_text(self.message(content='hello')),'hello')
        for item in (self.message(author={'id':other,'bot':True}),self.message(author={'id':other,'system':True}),self.message(author={}),self.message(channel_id='other'),self.message(webhook_id=self.hook),self.message(attachments=[{}]),self.message(content=':kick user')):
            self.assertIsNone(bridge.message_text(item))
        self.assertIsNone(self.bridge.message_text(self.message(author={'id':other},content='hello')))

    def test_owner_colon_commands_and_whisper_routing(self):
        self.assertEqual(self.bridge.message_text(self.message(content=':dance')),':dance')
        command=self.bridge.message_text(self.message(content=':whisper Alice hello there'))
        self.assertEqual(self.bridge.reply_action(command),('Whisper','hello there','Alice'))
        self.assertIsNone(self.bridge.message_text(self.message(content=':whisper Alice')))
        self.assertFalse(self.bridge.offer_whisper('another',42,'Alice','private'))
        self.assertFalse(self.bridge.offer_whisper('account',43,'Alice','private'))
        self.assertTrue(self.bridge.offer_whisper('account',42,'Alice','private'))
        self.assertEqual(self.bridge.private_pending.get_nowait()[1:],('Alice','private'))
        self.bridge.stop.set()
        self.assertFalse(self.bridge.offer_whisper('account',42,'Alice','private'))

    def test_mute_commands_owner_only(self):
        for command,action in (('/mute Alice','Mute'),('/unmute Alice','Unmute')):
            body=self.bridge.message_text(self.message(content=command))
            self.assertEqual(self.bridge.reply_action(body),(action,'Alice',None))
        bridge=NS['RoomLoggerReplyBridge']('x'*60,self.channel,self.user,'account',self.relay,lambda x:None,all_users=True)
        self.assertIsNone(bridge.message_text(self.message(author={'id':'456789012345678901'},content='/mute Alice')))
        self.assertIsNone(self.bridge.message_text(self.message(content='/mute')))

    def test_mute_list_is_owner_only_and_not_a_username(self):
        for command in ('/mute list','/MUTE LIST'):
            body=self.bridge.message_text(self.message(content=command))
            self.assertEqual(self.bridge.reply_action(body),('MuteList','',None))
        bridge=NS['RoomLoggerReplyBridge']('x'*60,self.channel,self.user,'account',self.relay,lambda x:None,all_users=True)
        self.assertIsNone(bridge.message_text(self.message(author={'id':'456789012345678901'},content='/mute list')))

    def test_area_list_owner_only(self):
        for command in ('/area list','/AREA LIST'):
            body=self.bridge.message_text(self.message(content=command))
            self.assertEqual(self.bridge.reply_action(body),('AreaList','',None))
        bridge=NS['RoomLoggerReplyBridge']('x'*60,self.channel,self.user,'account',self.relay,lambda x:None,all_users=True)
        self.assertIsNone(bridge.message_text(self.message(author={'id':'456789012345678901'},content='/area list')))
        self.assertIsNone(self.bridge.message_text(self.message(content='/area')))
        self.assertIsNone(self.bridge.message_text(self.message(content='/area list extra')))

    def test_gateway_message_dispatch_filters_duplicates_and_stale_messages(self):
        emitted=[]
        self.bridge.emit=emitted.append
        stamp=int(time.time()*1000)-1420070400000
        self.bridge._startup_cursor=(stamp-100)<<22
        self.bridge.cursor=self.bridge._startup_cursor
        item=self.message(id=str((stamp<<22)+1),content='hello')
        event={'op':0,'t':'MESSAGE_CREATE','s':42,'d':item}
        self.bridge._gateway_dispatch(event)
        self.bridge._gateway_dispatch(event)
        self.assertEqual(len(emitted),1)
        self.assertEqual(emitted[0][3],'hello')
        self.assertEqual(self.bridge._gateway_sequence,42)
        self.assertFalse(self.bridge._accept_reply(self.message(id=str(((stamp-20000)<<22)+1))))
        self.assertFalse(self.bridge._accept_reply(self.message(id=str((stamp<<22)+2),channel_id='other')))
        self.assertFalse(self.bridge._accept_reply(self.message(id=str((stamp<<22)+3),author={'id':self.user,'bot':True})))
        self.assertEqual(len(emitted),1)

    def test_bang_aliases_and_diagnostics(self):
        for command,action in (('!mute Alice','Mute'),('!unmute Alice','Unmute'),
                               ('!mute list','MuteList'),('!area list','AreaList'),
                               ('!ping','Ping'),('!help','Help')):
            body=self.bridge.message_text(self.message(content=command))
            self.assertEqual(self.bridge.reply_action(body)[0],action)
        other='456789012345678901'
        bridge=NS['RoomLoggerReplyBridge']('x'*60,self.channel,self.user,'account',self.relay,lambda x:None,all_users=True)
        self.assertIsNone(bridge.message_text(self.message(content='!mute Alice',author={'id':other})))
        self.assertIn('user ID',bridge.command_status)
        self.assertEqual(bridge.message_text(self.message(content='!ping',author={'id':other})),'/ping')
        self.assertIsNone(self.bridge.message_text(self.message(content='!area list extra')))
        self.assertIn('syntax',self.bridge.command_status)
        self.assertIsNone(self.bridge.message_text(self.message(content='')))
        self.assertIn('Message Content Intent',self.bridge.command_status)

    def test_discord_dance_owner_only(self):
        for command,number in (('!dance','1'),('!stopdance','0'),('/dance','1')):
            body=self.bridge.message_text(self.message(content=command))
            self.assertEqual(self.bridge.reply_action(body),('Dance',number,None))
        other='456789012345678901'
        bridge=NS['RoomLoggerReplyBridge']('x'*60,self.channel,self.user,'account',self.relay,lambda x:None,all_users=True)
        self.assertIsNone(bridge.message_text(self.message(content='!dance',author={'id':other})))

    def test_assignment_commands_authorized(self):
        bridge=NS['RoomLoggerReplyBridge']('x'*60,self.channel,self.user,'account',self.relay,lambda x:None,all_users=True)
        bridge.assignment_mode=True
        other='456789012345678901'
        self.assertEqual(bridge.message_text(self.message(content='!assign '+other+' 2')),'!assign '+other+' 2')
        for command in ('!assign '+other+' 2','!unassign '+other,'!map','!map stop'):
            self.assertIsNone(bridge.message_text(self.message(content=command,author={'id':other})))
        self.assertEqual(bridge.message_text(self.message(content='!walk 13 10',author={'id':other})),'!walk 13 10')
        self.assertIsNone(bridge.message_text(self.message(content='!walk -1 10')))

    def test_self_assignment_parser(self):
        bridge=NS['RoomLoggerReplyBridge']('x'*60,self.channel,self.user,'account',self.relay,lambda x:None,all_users=True)
        bridge.assignment_mode=True
        other='234567890123456789'
        for command in ('!assign 2','!join 2','!unassign','!leave','!accounts','!whoami'):
            msg=self.message(content=command)
            msg['author']['id']=other
            self.assertEqual(bridge.message_text(msg),command)
        msg=self.message(content='!assign '+self.user+' 2')
        msg['author']['id']=other
        self.assertIsNone(bridge.message_text(msg))

    def test_dedicated_map_channel_accepts_only_owner_map_commands(self):
        b=self.bridge
        b.assignment_mode=True
        b.all_users=True
        b.map_channel='567890123456789012'
        other='456789012345678901'
        self.assertEqual(b.message_text(self.message(channel_id=b.map_channel,content='!map')),'!map')
        self.assertEqual(b.message_text(self.message(channel_id=b.map_channel,content='!MAP STOP')),'!map stop')
        for content in ('hello','!walk 1 2','!assign '+other+' 2','!say hello'):
            self.assertIsNone(b.message_text(self.message(channel_id=b.map_channel,content=content)))
        self.assertIsNone(b.message_text(self.message(channel_id=b.map_channel,content='!map',author={'id':other})))
        self.assertIsNone(b.message_text(self.message(content='!map')))
        self.assertEqual(b.message_text(self.message(content='hello')),'hello')

    def test_map_events_do_not_advance_chat_cursor(self):
        b=self.bridge
        b.assignment_mode=True
        b.map_channel='567890123456789012'
        stamp=int(time.time()*1000)-1420070400000
        b._startup_cursor=(stamp-100)<<22
        b.cursor=b.map_cursor=b._startup_cursor
        emitted=[]
        b.emit=emitted.append
        self.assertTrue(b._accept_reply(self.message(channel_id=b.map_channel,content='!map',id=str((stamp<<22)+2))))
        self.assertEqual(b.cursor,b._startup_cursor)
        self.assertEqual(b.map_cursor,(stamp<<22)+2)
        self.assertTrue(b._accept_reply(self.message(content='hello',id=str((stamp<<22)+1))))
        self.assertEqual([e[3] for e in emitted],['!map','hello'])

    def test_private_dm_routes_only_to_known_whisper_sender(self):
        b=self.bridge
        b.all_users=True
        b._dm_channel='567890123456789012'
        first='678901234567890123'
        second='789012345678901234'
        b._dm_whisper_targets[first]='Alice'
        dm=self.message(channel_id=b._dm_channel,content='hello')
        self.assertEqual(b.message_text(dm),':whisper Alice hello')
        b._dm_whisper_targets[second]='Bob'
        self.assertIsNone(b.message_text(dm))
        self.assertIn('Discord Reply',b._dm_notices.get_nowait())
        reply=dict(dm,type=19,message_reference={'message_id':first,'channel_id':b._dm_channel})
        self.assertEqual(b.message_text(reply),':whisper Alice hello')
        reply['message_reference']['message_id']=second
        self.assertEqual(b.message_text(reply),':whisper Bob hello')
        reply['message_reference']['channel_id']=self.channel
        self.assertIsNone(b.message_text(reply))
        self.assertEqual(b.message_text(dict(dm,content=':whisper Alice hey')),':whisper Alice hey')
        self.assertIsNone(b.message_text(dict(dm,author={'id':'456789012345678901'})))
        self.assertIsNone(b.message_text(dict(dm,author={'id':self.user,'bot':True})))
        self.assertIsNone(b.message_text(dict(dm,guild_id='123456789012345678')))
        self.assertIsNone(b.message_text(dict(dm,content='!login 2')))
        self.assertEqual(b.message_text(self.message(content='hello')),'hello')

    def test_dm_cursor_and_dedup_are_separate_from_public_chat(self):
        b=self.bridge
        b._dm_channel='567890123456789012'
        b._dm_whisper_targets['678901234567890123']='Alice'
        stamp=int(time.time()*1000)-1420070400000
        b._startup_cursor=(stamp-100)<<22
        b.cursor=b._dm_cursor=b._startup_cursor
        emitted=[]
        b.emit=emitted.append
        dm=self.message(channel_id=b._dm_channel,content='private',id=str((stamp<<22)+2))
        self.assertTrue(b._accept_reply(dm))
        self.assertFalse(b._accept_reply(dm))
        self.assertEqual(b.cursor,b._startup_cursor)
        self.assertTrue(b._accept_reply(self.message(content='public',id=str((stamp<<22)+1))))
        self.assertEqual([e[3] for e in emitted],[':whisper Alice private','public'])
        self.assertEqual(emitted[0][0],'roomlogger_private_reply')
        self.assertEqual(emitted[0][5],b.owner_assignment_changed_at)
        self.assertEqual(emitted[1][0],'roomlogger_reply')

    def test_dm_whisper_lock_and_unlock(self):
        b=self.bridge
        b.all_users=True
        b._dm_channel='567890123456789012'
        dm=self.message(channel_id=b._dm_channel,content='!lock Alex')
        self.assertIsNone(b.message_text(dm))
        self.assertEqual(b._dm_locked_target,'Alex')
        self.assertIn('locked to Alex',b._dm_notices.get_nowait())
        self.assertEqual(b.message_text(dict(dm,content='hey')),':whisper Alex hey')
        b._dm_whisper_targets['678901234567890123']='Bob'
        self.assertEqual(b.message_text(dict(dm,content='how are you')),':whisper Alex how are you')
        self.assertIsNone(b.message_text(dict(dm,content='!unlock',author={'id':'456789012345678901'})))
        self.assertEqual(b._dm_locked_target,'Alex')
        self.assertEqual(b.message_text(dict(dm,content=':whisper Bob hi')),':whisper Bob hi')
        self.assertEqual(b._dm_locked_target,'Alex')
        self.assertIsNone(b.message_text(dict(dm,content='!unlock')))
        self.assertIsNone(b._dm_locked_target)
        self.assertIsNone(b.message_text(dict(dm,content='not a whisper')))
        self.assertEqual(b.message_text(dict(dm,content=':whisper Bob hi')),':whisper Bob hi')
        self.assertIsNone(b.message_text(self.message(content='!lock Bob')))
        self.assertIsNone(b._dm_locked_target)

    def test_admin_release_revokes_private_whispers_and_clears_pending(self):
        b=self.bridge
        b.assignment_mode=True
        b.slots={'1':b.account,'2':'other'}
        b.assignments[b.user]=('1',1)
        b._dm_channel='567890123456789012'
        dm=self.message(channel_id=b._dm_channel,content='!lock Alex')
        b.message_text(dm)
        self.assertEqual(b._dm_locked_target,'Alex')
        self.assertTrue(b.offer_whisper('account',42,'Alex','first'))
        b.assignments.pop(b.user,None)
        b.owner_assignment_changed()
        self.assertTrue(b.private_pending.empty())
        self.assertIsNone(b._dm_locked_target)
        self.assertFalse(b.owner_private_enabled())
        self.assertFalse(b.offer_whisper('account',42,'Alex','second'))
        self.assertIsNone(b.message_text(dict(dm,content=':whisper Alex hello')))
        self.assertIsNone(b.message_text(dict(dm,content='!unassign')))
        b.assignments[b.user]=('2',1)
        b.owner_assignment_changed()
        self.assertFalse(b.owner_private_enabled())
        b.assignments[b.user]=('1',1)
        b.owner_assignment_changed()
        self.assertTrue(b.owner_private_enabled())
        self.assertTrue(b.offer_whisper('account',42,'Alex','third'))
        b._dm_channel=dm['channel_id']
        self.assertEqual(b.message_text(dict(dm,content=':whisper Alex hello')),':whisper Alex hello')

    def test_whispers_transfer_to_assigned_member_without_admin_permissions(self):
        b=self.bridge
        b.assignment_mode=True
        b.all_users=True
        b.slots={'1':b.account,'2':'other'}
        b.assignments[b.user]=('1',1)
        member='456789012345678901'
        second='678901234567890123'
        old_channel='567890123456789012'
        new_channel='789012345678901234'
        b._dm_channel=old_channel
        b._dm_locked_target='Old'
        self.assertTrue(b.offer_whisper('account',42,'Alex','old private message'))
        b.assignments.pop(b.user,None)
        b.owner_assignment_changed()
        self.assertIsNone(b.private_recipient())
        b.assignments[member]=('1',1)
        b.sync_private_recipient()
        self.assertEqual(b.private_recipient(),member)
        self.assertEqual(b.user,self.user)
        self.assertIsNone(b._dm_channel)
        self.assertIsNone(b._dm_locked_target)
        self.assertTrue(b.private_pending.empty())
        b._dm_channel=new_channel
        dm=self.message(channel_id=new_channel,author={'id':member},content='!lock Alex')
        self.assertIsNone(b.message_text(dm))
        self.assertEqual(b.message_text(dict(dm,content='hello')),':whisper Alex hello')
        self.assertIsNone(b.message_text(dict(dm,author={'id':self.user},content='hello')))
        self.assertIsNone(b.message_text(dict(dm,channel_id=old_channel,content='hello')))
        self.assertIsNone(b.message_text(self.message(author={'id':member},content='!login 2')))
        self.assertTrue(b.offer_whisper('account',42,'Alex','new private message'))
        b.assignments[second]=('1',1)
        b.sync_private_recipient()
        self.assertEqual(b.private_recipient(),member)
        b.assignments.pop(member)
        b.sync_private_recipient()
        self.assertEqual(b.private_recipient(),second)
        self.assertTrue(b.private_pending.empty())
        self.assertIsNone(b._dm_channel)
        self.assertIsNone(b._dm_locked_target)

    def test_bang_whisper_and_lock_use_private_event(self):
        b=self.bridge
        b.assignment_mode=True
        b.all_users=True
        member='456789012345678901'
        b.slots={'1':b.account}
        b.owner_assignment_changed()
        b.assignments[member]=('1',1)
        b.sync_private_recipient()
        b._dm_channel='567890123456789012'
        b._dm_whisper_targets['678901234567890123']='Cheesecake'
        dm=self.message(channel_id=b._dm_channel,author={'id':member},content='!lock cheesecake')
        self.assertIsNone(b.message_text(dm))
        self.assertEqual(b._dm_locked_target,'Cheesecake')
        self.assertEqual(b.message_text(dict(dm,content='hello')),':whisper Cheesecake hello')
        self.assertEqual(b.message_text(dict(dm,content='!whisper cheesecake test')),':whisper cheesecake test')
        self.assertIsNone(b.message_text(dict(dm,author={'id':self.user},content='hello')))
        stamp=int(time.time()*1000)-1420070400000
        b._startup_cursor=(stamp-100)<<22
        b._dm_cursor=b._startup_cursor
        emitted=[]
        b.emit=emitted.append
        self.assertTrue(b._accept_reply(dict(dm,content='hello',id=str((stamp<<22)+1))))
        self.assertEqual(emitted[0][0],'roomlogger_private_reply')
        self.assertEqual(emitted[0][3],':whisper Cheesecake hello')
        self.assertEqual(emitted[0][4],member)

    def test_new_assignment_session_has_no_implicit_admin(self):
        b=self.bridge
        b.assignment_mode=True
        b.all_users=True
        b.slots={'1':b.account}
        b.sync_private_recipient()
        self.assertEqual(b.assignments,{})
        self.assertIsNone(b.private_recipient())
        self.assertFalse(b.owner_private_enabled())
        self.assertFalse(b.offer_whisper(b.account,42,'Alice','private'))
        member='456789012345678901'
        for command in ('!slots','!status','!where','!pos','!switch 1'):
            self.assertEqual(b.message_text(self.message(content=command,author={'id':member})),command)
        self.assertEqual(b.message_text(self.message(content='!commands',author={'id':member})),'/help')
        b.assignments[member]=('1',1)
        b.sync_private_recipient()
        self.assertEqual(b.private_recipient(),member)
        self.assertNotIn(b.user,b.assignments)
        self.assertTrue(b.offer_whisper(b.account,42,'Alice','private'))
