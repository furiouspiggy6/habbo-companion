"""Source-pinned floor model parser checks, with no live game connection."""
import struct
import unittest
from clientless_bot import BUNDLED_AIR_RELEASE, decode_clientless_floorplan

def packet(model,tail=b''):
    raw=model.encode('ascii')
    return struct.pack('>BiH',1,-1,len(raw))+raw+tail

class FloorplanTests(unittest.TestCase):
    def test_shape_and_elevation(self):
        self.assertEqual(decode_clientless_floorplan(BUNDLED_AIR_RELEASE,1530,
            packet('0x\r12a\r')),('0xx','12a'))

    def test_camera_tail_and_invalid_header(self):
        tail=struct.pack('>i',0)+b'\x00'*12
        self.assertEqual(decode_clientless_floorplan(BUNDLED_AIR_RELEASE,1530,
            packet('00',tail)),('00',))
        for release,header,body in (
            ('other',1530,packet('00')),
            (BUNDLED_AIR_RELEASE,999,packet('00')),
            (BUNDLED_AIR_RELEASE,1530,packet('00',b'x')),
            (BUNDLED_AIR_RELEASE,1530,packet('xx')),
            (BUNDLED_AIR_RELEASE,1530,packet('!0'))):
            self.assertIsNone(decode_clientless_floorplan(release,header,body))
