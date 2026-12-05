import unittest
from persona_responder_ui import PersonaResponderMixin


class PlainAIReplyTests(unittest.TestCase):
    def test_plain_reply(self):
        clean=PersonaResponderMixin._multi_persona_plain_reply
        self.assertEqual(clean('i mean after i die'),'i mean after i die')
        self.assertEqual(clean('[AI] i mean after i die'),'i mean after i die')
        self.assertEqual(clean('[AI Luna]: hello'),'hello')
        self.assertEqual(clean('x'*150),'x'*140)

    def test_reject_commands_and_empty(self):
        clean=PersonaResponderMixin._multi_persona_plain_reply
        for value in ('[AI]', '[AI] :kick', '/command', '!map', 'a\nb'):
            self.assertIsNone(clean(value))
