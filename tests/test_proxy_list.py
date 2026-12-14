"""Offline tests for the shared proxy list and per-account assignment."""
import ast
import re
import unittest
import urllib.parse
from pathlib import Path

import habbo_tcp as tcp

SOURCE = (Path(__file__).resolve().parents[1] / 'Habbo_Companion.pyw').read_text(encoding='utf-8')
TREE = ast.parse(SOURCE)
WANTED = {'account_game_proxy', 'normalize_habbo_accounts', 'validate_habbo_login_url'}
NS = {'re': re, 'urllib': urllib, 'validate_socks5_proxy': tcp.validate_socks5_proxy}
exec(compile(ast.Module(body=[n for n in TREE.body
                             if getattr(n, 'name', None) in WANTED],
                      type_ignores=[]), 'proxy-list', 'exec'), NS)
account_game_proxy = NS['account_game_proxy']
normalize_habbo_accounts = NS['normalize_habbo_accounts']


def profile(ident='abcdef123456', **extra):
    entry = {'id': ident, 'label': 'Acc', 'port': 2000,
             'url': 'https://www.habbo.com/'}
    entry.update(extra)
    return entry


class ProxyResolutionTests(unittest.TestCase):
    def test_direct_is_none(self):
        self.assertIsNone(account_game_proxy({'game_connection': 'direct'},
                                             {'proxy_list': []}))

    def test_no_route_uses_shared_default_when_enabled(self):
        config = {'tcp_proxy_enabled': True, 'tcp_proxy_url': 'socks5://5.5.5.5:1080'}
        self.assertEqual(account_game_proxy({}, config), 'socks5://5.5.5.5:1080')

    def test_no_route_without_shared_default_is_direct(self):
        self.assertIsNone(account_game_proxy({}, {'tcp_proxy_enabled': False}))

    def test_label_resolves_from_list(self):
        config = {'proxy_list': [{'label': 'Perth', 'url': 'socks5://1.2.3.4:1080'},
                                 {'label': 'Sydney', 'url': 'socks5://9.9.9.9:1080'}]}
        self.assertEqual(
            account_game_proxy({'game_connection': 'socks5', 'game_proxy_label': 'Perth'},
                               config),
            'socks5://1.2.3.4:1080')
        self.assertEqual(
            account_game_proxy({'game_connection': 'socks5', 'game_proxy_label': 'Sydney'},
                               config),
            'socks5://9.9.9.9:1080')

    def test_label_match_is_case_insensitive(self):
        config = {'proxy_list': [{'label': 'Perth', 'url': 'socks5://1.2.3.4:1080'}]}
        self.assertEqual(
            account_game_proxy({'game_connection': 'socks5', 'game_proxy_label': 'pERTH'},
                               config),
            'socks5://1.2.3.4:1080')

    def test_manual_url_is_used_when_no_label(self):
        config = {'proxy_list': []}
        self.assertEqual(
            account_game_proxy({'game_connection': 'socks5',
                                'game_proxy_url': 'socks5://7.7.7.7:1080'}, config),
            'socks5://7.7.7.7:1080')

    def test_dangling_label_falls_back_to_manual_url(self):
        config = {'proxy_list': [{'label': 'Perth', 'url': 'socks5://1.2.3.4:1080'}]}
        self.assertEqual(
            account_game_proxy({'game_connection': 'socks5', 'game_proxy_label': 'Gone',
                                'game_proxy_url': 'socks5://7.7.7.7:1080'}, config),
            'socks5://7.7.7.7:1080')

    def test_dangling_label_without_url_fails_closed(self):
        with self.assertRaises(ValueError):
            account_game_proxy({'game_connection': 'socks5', 'game_proxy_label': 'Gone'},
                               {'proxy_list': []})

    def test_assigned_proxy_wins_over_shared_default(self):
        config = {'tcp_proxy_enabled': True, 'tcp_proxy_url': 'socks5://5.5.5.5:1080',
                  'proxy_list': [{'label': 'Perth', 'url': 'socks5://1.2.3.4:1080'}]}
        self.assertEqual(
            account_game_proxy({'game_connection': 'socks5', 'game_proxy_label': 'Perth'},
                               config),
            'socks5://1.2.3.4:1080')


class ProxyListNormalizationTests(unittest.TestCase):
    def test_label_and_url_are_preserved(self):
        kept = normalize_habbo_accounts(
            [profile(game_connection='socks5', game_proxy_label='Perth',
                    game_proxy_url='socks5://1.2.3.4:1080')])
        self.assertEqual(kept[0]['game_proxy_label'], 'Perth')
        self.assertEqual(kept[0]['game_proxy_url'], 'socks5://1.2.3.4:1080')

    def test_label_without_url_is_preserved(self):
        kept = normalize_habbo_accounts(
            [profile(game_connection='socks5', game_proxy_label='Perth')])
        self.assertEqual(kept[0]['game_proxy_label'], 'Perth')
        self.assertEqual(kept[0].get('game_proxy_url', ''), '')

    def test_label_is_stripped(self):
        kept = normalize_habbo_accounts(
            [profile(game_connection='socks5', game_proxy_label='  Perth  ')])
        self.assertEqual(kept[0]['game_proxy_label'], 'Perth')

    def test_blank_label_is_dropped(self):
        kept = normalize_habbo_accounts(
            [profile(game_connection='socks5', game_proxy_label='   ',
                    game_proxy_url='socks5://1.2.3.4:1080')])
        self.assertNotIn('game_proxy_label', kept[0])

    def test_direct_has_no_proxy_fields(self):
        kept = normalize_habbo_accounts([profile(game_connection='direct')])
        self.assertEqual(kept[0]['game_connection'], 'direct')
        self.assertNotIn('game_proxy_label', kept[0])

    def test_default_route_has_no_proxy_fields(self):
        kept = normalize_habbo_accounts([profile()])
        self.assertNotIn('game_connection', kept[0])
        self.assertNotIn('game_proxy_label', kept[0])


if __name__ == '__main__':
    unittest.main()