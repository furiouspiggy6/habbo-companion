"""Offline tests: no game login, no Discord requests."""
import unittest
from roomlogger import roomlogger_area_bounds, roomlogger_area_contains, RoomLoggerRelay, RoomLoggerReplyBridge
from main import GameView

class ServerTests(unittest.TestCase):
    def test_filter(self):
        bounds=roomlogger_area_bounds('10,4','15,9')
        self.assertTrue(roomlogger_area_contains(bounds,(12,5)))
        self.assertFalse(roomlogger_area_contains(bounds,None))
        self.assertFalse(roomlogger_area_contains(bounds,(16,5)))
    def test_reply_scoping(self):
        relay=RoomLoggerRelay('https://discord.com/api/webhooks/123/example','Clientless Bot','42')
        bridge=RoomLoggerReplyBridge('x'*60,'123456789012345678','234567890123456789','0123456789ab',relay,lambda _:None)
        item={'channel_id':'123456789012345678','author':{'id':'234567890123456789'},'content':'hello'}
        self.assertEqual(bridge.message_text(item),'hello')
        item['content']=':whisper Alice hello'
        self.assertEqual(bridge.reply_action(bridge.message_text(item)),('Whisper','hello','Alice'))
        self.assertTrue(bridge.offer_whisper('0123456789ab',42,'Alice','private'))
        self.assertFalse(bridge.offer_whisper('different',42,'Alice','private'))
        self.assertTrue(relay.pending.empty())
        item['author']['bot']=True
        self.assertIsNone(bridge.message_text(item))
    def test_view_starts_empty(self):
        view=GameView()
        self.assertIsNone(view.room)
        self.assertFalse(view.names)
        self.assertFalse(view.positions)

if __name__=='__main__':
    unittest.main()
