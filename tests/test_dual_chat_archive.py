"""Offline dual public-chat archive checks."""
import tempfile
import unittest
from pathlib import Path
from persona_responder import PersonaResponder


class DualChatArchiveTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)/'persona_logs'
        self.bot=PersonaResponder(self.root/'users')
        self.whole=self.root/'whole_chat.txt'

    def test_chronological_whole_chat_and_individual_files(self):
        self.assertTrue(self.bot.record_public_message('Alice','hello',now=1700000000))
        self.assertTrue(self.bot.record_public_message('Bob','hi',chat_type=2,now=1700000001))
        self.assertTrue(self.bot.record_public_message('Alice','hello',now=1700000002))
        whole=self.whole.read_text(encoding='utf-8').splitlines()
        alice=(self.root/'users'/'Alice.txt').read_text(encoding='utf-8').splitlines()
        bob=(self.root/'users'/'Bob.txt').read_text(encoding='utf-8').splitlines()
        self.assertEqual(whole,[alice[0],bob[0],alice[1]])
        self.assertEqual(self.bot.logged_messages,3)

    def test_private_excluded_and_unknown_in_both_archives(self):
        self.assertFalse(self.bot.record_public_message('Alice','private',chat_type=1))
        self.assertFalse(self.whole.exists())
        self.assertTrue(self.bot.record_unresolved_public_message(12,7,'hello',now=1700000000))
        self.assertEqual(self.whole.read_text(encoding='utf-8'),
                         (self.root/'unresolved_chat.txt').read_text(encoding='utf-8'))
        self.assertFalse((self.root/'users').exists())

    def test_one_destination_failure_does_not_prevent_other(self):
        self.root.mkdir(parents=True)
        self.whole.mkdir()
        self.assertFalse(self.bot.record_public_message('Alice','still saved'))
        self.assertIn('still saved',(self.root/'users'/'Alice.txt').read_text(encoding='utf-8'))
        self.assertIn('whole chat',self.bot.log_error)

    def test_user_destination_failure_keeps_whole_chat(self):
        self.root.mkdir(parents=True)
        (self.root/'users').write_text('not a directory',encoding='utf-8')
        self.assertFalse(self.bot.record_public_message('Alice','still saved'))
        self.assertIn('still saved',self.whole.read_text(encoding='utf-8'))
        self.assertIn('individual',self.bot.log_error)
