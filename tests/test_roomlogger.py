"""RoomLogger routing tests; no live Discord requests."""
import ast
import queue
import re
import threading
import time
import unittest
import urllib.request
from pathlib import Path


def load_relay():
    path=Path(__file__).resolve().parents[1]/'Habbo_Companion.pyw'
    tree=ast.parse(path.read_text(encoding='utf-8'))
    node=next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name=='RoomLoggerRelay')
    ns={'queue':queue,'re':re,'threading':threading,'time':time,'urllib':urllib}
    exec(compile(ast.Module(body=[node],type_ignores=[]),str(path),'exec'),ns)
    return ns['RoomLoggerRelay']


class RoomLoggerTests(unittest.TestCase):
    def setUp(self):
        self.relay=load_relay()('https://discord.com/api/webhooks/123/example',
                                'HabboAIR','42')

    def test_only_selected_public_room_and_source(self):
        for source,room,kind in [('HabboAIR',42,'Whisper'),
                                 ('HabboAIR',43,'Chat'),
                                 ('Clientless Bot',42,'Chat')]:
            self.assertFalse(self.relay.offer(source,room,kind,'User','hello'))
        self.assertTrue(self.relay.offer('HabboAIR',42,'Shout','User','hello'))
        self.assertIn('User: hello',self.relay.pending.get_nowait()[0])

    def test_avatar_toggle(self):
        payload=self.relay.message_payload('User: hello','User')
        self.assertNotIn('avatar_url',payload)
        self.relay.show_faces=True
        payload=self.relay.message_payload('User: hello','User')
        self.assertIn('https://www.habbo.com/habbo-imaging/avatarimage?',payload['avatar_url'])
        self.assertIn('headonly=1',payload['avatar_url'])
        self.assertNotIn('avatar_url',self.relay.message_payload('hello','https://evil.test'))
        self.relay.show_faces=False
        self.assertNotIn('avatar_url',self.relay.message_payload('hello','User'))

    def test_stop_and_bounded_queue(self):
        for _ in range(100):
            self.assertTrue(self.relay.offer('HabboAIR',42,'Chat','User','hello'))
        self.assertFalse(self.relay.offer('HabboAIR',42,'Chat','User','hello'))
        self.assertEqual(self.relay.dropped,1)
        self.relay.stop()
        self.assertFalse(self.relay.offer('HabboAIR',42,'Chat','User','hello'))

    def test_reject_non_discord_urls(self):
        for url in ('http://discord.com/api/webhooks/123/example',
                    'https://discord.com.evil.test/api/webhooks/123/example',
                    'https://discord.com/api/webhooks/123/example?x=1'):
            with self.assertRaises(ValueError):
                load_relay()(url,'HabboAIR','42')


if __name__=='__main__':
    unittest.main()
