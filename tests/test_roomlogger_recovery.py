"""Offline regression tests for temporary Discord relay failures."""
import ast
import io
import json
import queue
import re
import threading
import time
import unittest
import urllib.request
import urllib.error
from pathlib import Path
from unittest.mock import patch, MagicMock

source=(Path(__file__).resolve().parents[1]/'Habbo_Companion.pyw').read_text(encoding='utf-8')
names={'RoomLoggerRelay','RoomLoggerReplyBridge','roomlogger_area_contains'}
nodes=[n for n in ast.parse(source).body if getattr(n,'name',None) in names]
ns=dict(queue=queue,re=re,threading=threading,time=time,urllib=urllib,json=json)
exec(compile(ast.Module(body=nodes,type_ignores=[]),'discord-recovery','exec'),ns)

class RecoveryTests(unittest.TestCase):
    def relay(self):
        return ns['RoomLoggerRelay']('https://discord.com/api/webhooks/123/example','Clientless Bot','42')

    def error(self,code,headers=None):
        return urllib.error.HTTPError('https://discord.com/',code,'test',headers or {},io.BytesIO())

    def test_rate_limit_then_success(self):
        relay=self.relay()
        relay.offer('Clientless Bot',42,'Chat','User','hello')
        response=MagicMock()
        response.__enter__.return_value.status=204
        opener=MagicMock()
        opener.open.side_effect=[self.error(429,{'Retry-After':'7'}),response]
        waits=[]
        def wait(delay):
            waits.append(delay)
            if relay.sent:relay.stopped.set()
            return relay.stopped.is_set()
        with patch.object(relay.stopped,'wait',side_effect=wait), patch('urllib.request.build_opener',return_value=opener):
            relay._worker()
        self.assertEqual(relay.sent,1)
        self.assertEqual(relay.failed,1)
        self.assertEqual(waits,[7,0.1])

    def test_network_failure_does_not_end_relay(self):
        relay=self.relay()
        for body in ('first','second'):
            relay.offer('Clientless Bot',42,'Chat','User',body)
        response=MagicMock()
        response.__enter__.return_value.status=204
        opener=MagicMock()
        opener.open.side_effect=[TimeoutError(),response]
        def wait(delay):
            if relay.sent:relay.stopped.set()
            return relay.stopped.is_set()
        with patch.object(relay.stopped,'wait',side_effect=wait), patch('urllib.request.build_opener',return_value=opener):
            relay._worker()
        self.assertEqual(relay.sent,1)
        self.assertEqual(relay.failed,1)
        self.assertEqual(relay.dropped,1)
        self.assertIn('second',json.loads(opener.open.call_args.args[0].data)['content'])

    def test_revoked_webhook_stops(self):
        relay=self.relay()
        relay.offer('Clientless Bot',42,'Chat','User','hello')
        opener=MagicMock()
        opener.open.side_effect=self.error(404)
        with patch('urllib.request.build_opener',return_value=opener):
            relay._worker()
        self.assertTrue(relay.stopped.is_set())
        self.assertIn('404',relay.status)

    def test_reply_recovers_from_server_error(self):
        relay=self.relay()
        bridge=ns['RoomLoggerReplyBridge']('x'*60,'123456789012345678','234567890123456789','account',relay,lambda x:None)
        response=MagicMock()
        response.__enter__.return_value.read.return_value=b'[]'
        opener=MagicMock()
        opener.open.side_effect=[self.error(503),response]
        waits=[]
        def wait(delay):
            waits.append(delay)
            if len(waits)==2:bridge.stop.set()
            return bridge.stop.is_set()
        with patch.object(bridge.stop,'wait',side_effect=wait), patch('urllib.request.build_opener',return_value=opener):
            bridge._worker()
        self.assertEqual(waits,[2.0,1])
        self.assertEqual(bridge.status,'Listening for new Discord replies')

if __name__=='__main__':
    unittest.main()
