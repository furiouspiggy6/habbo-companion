"""Offline hand-item schema and Coffee Pass settings tests."""
import unittest
import struct
import clientless_bot as bot

class CoffeeTests(unittest.TestCase):
    def test_pinned_single_actions(self):
        release=bot.BUNDLED_AIR_RELEASE
        self.assertEqual(bot.encode_clientless_action(None,release,"Collect hand item",furniture=476989081),
                         ((3753,struct.pack(">ii",476989081,0),"UseFurniture"),))
        self.assertEqual(bot.encode_clientless_action(None,release,"Pass hand item",recipient_id=123),
                         ((3129,struct.pack(">i",123),"PassCarryItem"),))
        with self.assertRaises(bot.ClientlessBotError):
            bot.encode_clientless_action(None,"WIN63-202611251140-12345","Pass hand item",recipient_id=123)
    def test_fixed_counts_and_loop_settings(self):
        self.assertEqual(bot.validate_clientless_coffee_settings("476989081","476989024","15","3"),
                         ((476989081,476989024),15.,3))
        self.assertEqual(bot.validate_clientless_coffee_settings("1","2","0","5"),((1,2),0.,5))
        self.assertEqual(bot.validate_clientless_coffee_settings("1","2","0",None),((1,2),0.,None))
        for delay,count in [("-1","5"),("nan","5"),("10","0"),("10","6"),("inf","1"),("3601","1")]:
            with self.assertRaises(bot.ClientlessBotError):
                bot.validate_clientless_coffee_settings("1","2",delay,count)
    def test_loop_delay_and_cycle_controls(self):
        self.assertEqual(bot.validate_clientless_coffee_loop_controls("0.1","0"),(0.1,0))
        self.assertEqual(bot.validate_clientless_coffee_loop_controls("0.0001","3"),(0.0001,3))
        for delay,cycles in [("0","0"),("nan","0"),("121","0"),("1","-1"),("1","1.5"),("1","10001")]:
            with self.assertRaises(bot.ClientlessBotError):
                bot.validate_clientless_coffee_loop_controls(delay,cycles)
        self.assertFalse(bot.clientless_coffee_cycles_finished(100,0))
        self.assertFalse(bot.clientless_coffee_cycles_finished(5,3))
        self.assertTrue(bot.clientless_coffee_cycles_finished(6,3))

    def test_observations_are_release_bound(self):
        release=bot.BUNDLED_AIR_RELEASE
        self.assertEqual(bot.decode_clientless_hand_observation(release,1548,struct.pack(">ii",9,2)),
                         ("carry",(9,2)))
        self.assertEqual(bot.decode_clientless_hand_observation(release,2675,struct.pack(">H",1)+b"9"),
                         ("remove",9))
        self.assertIsNone(bot.decode_clientless_hand_observation("unknown",1548,struct.pack(">ii",9,2)))
