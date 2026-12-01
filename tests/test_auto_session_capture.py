"""Direct TCP browser-session import tests. No network, browser or Windows vault."""
import ast
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase, mock
import tempfile
import socket
import urllib.parse
import urllib.error
import unittest

SOURCE=Path(__file__).resolve().parents[1]/'Habbo_Companion.pyw'
TEXT=SOURCE.read_text(encoding='utf-8')
TREE=ast.parse(TEXT)
WANTED={'account_capture_habbo_session_cookies',
        'account_import_session_automatically',
        'account_wait_for_background_session'}
NODES=[node for node in TREE.body
       if isinstance(node,ast.FunctionDef) and node.name in WANTED]
assert len(NODES)==3
CODE=compile(ast.Module(body=NODES,type_ignores=[]),str(SOURCE),'exec')


def execute(**values):
    space={
        'urllib':SimpleNamespace(parse=urllib.parse,error=urllib.error),
        'subprocess':SimpleNamespace(DEVNULL=-3),
        'time':SimpleNamespace(sleep=lambda _:None),
        'APP_DIR':Path('/not-used'),
        'socket':socket,
        'HabboTcpError':type('HabboTcpError',(Exception,),{}),
        # Old tests exercise the legacy cookie path in isolation. By default
        # the new official browser-ticket method is unavailable; individual
        # browser fallback tests supply their own fake implementation.
        'account_fetch_ticket_from_signed_in_profile':lambda port:(
            _ for _ in ()).throw(ValueError('mock browser ticket unavailable')),
    }
    space.update(values)
    exec(CODE,space)
    # Test doubles for collaborators with the same symbol name as a source
    # function must be installed AFTER AST definitions are executed.
    space.update(values)
    return space


def account():
    return {'id':'abcdef123456','url':'https://www.habbo.com/',
            'label':'Private account'}


def signed_in_page(port=43111):
    return {'url':'https://www.habbo.com/',
            'webSocketDebuggerUrl':
                f'ws://127.0.0.1:{port}/devtools/page/independent',
            '_preflight_step':{'kind':'play'}}


class SessionCookieCapture(TestCase):
    def test_extracts_only_two_secure_official_cookies_including_httponly(self):
        page=signed_in_page()
        calls=[]
        ns=execute(
            account_habbo_page=lambda port:page,
            account_cdp_call=lambda ws,method,params:(
                calls.append((ws,method,params))
                or {'cookies':[
                    {'name':'unrelated','domain':'.habbo.com',
                     'secure':True,'value':'do-not-save'},
                    {'name':'session.id','domain':'.habbo.com','secure':True,
                     'httpOnly':True,'value':'opaque-session'},
                    {'name':'browser_token','domain':'www.habbo.com',
                     'secure':True,'value':'opaque-browser'},
                    {'name':'browser_token','domain':'evil.example',
                     'secure':True,'value':'trap-value'},
                    ]}))
        self.assertEqual(
            ns['account_capture_habbo_session_cookies'](43111),
            ('opaque-session','opaque-browser'))
        self.assertEqual(calls,[(page['webSocketDebuggerUrl'],
                                  'Network.getCookies',
                                  {'urls':['https://www.habbo.com/']})])
        self.assertNotIn('Runtime.evaluate',str(calls))

    def test_apex_habbo_site_captures_session_automatically(self):
        """The official non-www Habbo site must be a valid login origin."""
        page=signed_in_page()
        page['url']='https://habbo.com/'
        calls=[]
        ns=execute(
            account_browser_pages=lambda port:[page],
            account_cdp_call=lambda ws,method,params:(
                calls.append((method,params)) or {'cookies':[
                    {'name':'session.id','domain':'habbo.com',
                     'secure':True,'httpOnly':True,'value':'sid-apex'},
                    {'name':'browser_token','domain':'.habbo.com',
                     'secure':True,'httpOnly':True,'value':'token-apex'}
                ]}),
        )
        self.assertEqual(ns['account_capture_habbo_session_cookies'](
            43111,check_visible_login=False),('sid-apex','token-apex'))
        self.assertEqual(calls,[('Network.getCookies',
                                {'urls':['https://habbo.com/']})])

    def test_official_only_cookie_capture_rejects_lookalike_domain(self):
        page=signed_in_page()
        page['url']='https://habbo.com.evil.example/login'
        ns=execute(
            account_browser_pages=lambda port:[page],
            account_cdp_call=lambda *a,**k:
                self.fail('Must not read non-Habbo browser cookies'),
        )
        with self.assertRaisesRegex(ValueError,'No official Habbo tab'):
            ns['account_capture_habbo_session_cookies'](
                43111,check_visible_login=False)

    def test_rejects_login_page_without_reading_any_cookie(self):
        page=signed_in_page()
        page['_preflight_step']={'kind':'login'}
        ns=execute(account_habbo_page=lambda _:page,
                   account_cdp_call=lambda *_:self.fail('should not read cookies'))
        with self.assertRaisesRegex(ValueError,'not signed in'):
            ns['account_capture_habbo_session_cookies'](43111)

    def test_rejects_other_profile_debug_port(self):
        page=signed_in_page(43112)
        ns=execute(account_habbo_page=lambda _:page,
                   account_cdp_call=lambda *_:self.fail('wrong profile'))
        with self.assertRaisesRegex(ValueError,'isolated local control port'):
            ns['account_capture_habbo_session_cookies'](43111)

    def test_rejects_insecure_or_ambiguous_cookie_values(self):
        page=signed_in_page()
        ns=execute(account_habbo_page=lambda _:page)
        cases=[
            [{'name':'session.id','domain':'.habbo.com','secure':False,'value':'sid'},
             {'name':'browser_token','domain':'.habbo.com','secure':True,'value':'token'}],
            [{'name':'session.id','domain':'.habbo.com','secure':True,'value':'sid'},
             {'name':'session.id','domain':'.habbo.com','secure':True,'value':'sid2'},
             {'name':'browser_token','domain':'.habbo.com','secure':True,'value':'token'}],
            [{'name':'session.id','domain':'.habbo.com','secure':True,'value':'bad;sid'},
             {'name':'browser_token','domain':'.habbo.com','secure':True,'value':'token'}],
        ]
        for cookies in cases:
            with self.subTest(cookies=cookies):
                ns['account_cdp_call']=lambda *a,**k:{'cookies':cookies}
                with self.assertRaises(ValueError):
                    ns['account_capture_habbo_session_cookies'](43111)


class BackgroundSessionReadiness(TestCase):
    def test_waits_for_login_to_restore_without_clicking_or_requesting_ticket(self):
        seen=[]
        states=iter(['waiting','login','play'])
        ticks=[]
        ns=execute(
            account_habbo_page=lambda port:(
                seen.append(port) or {'_preflight_step':{'kind':next(states)}}),
            time=SimpleNamespace(sleep=lambda seconds:ticks.append(seconds)),
        )
        messages=[]
        self.assertTrue(ns['account_wait_for_background_session'](
            43111,messages.append,max_checks=5))
        self.assertEqual(seen,[43111,43111,43111])
        self.assertEqual(ticks,[0.6,0.6])
        self.assertTrue(any('restored signed-in' in x for x in messages))

    def test_timeout_waits_bounded_checks_and_does_not_invent_signin(self):
        seen=[]
        ticks=[]
        ns=execute(
            account_habbo_page=lambda port:(
                seen.append(port) or {'_preflight_step':{'kind':'login'}}),
            time=SimpleNamespace(sleep=lambda seconds:ticks.append(seconds)),
        )
        messages=[]
        self.assertFalse(ns['account_wait_for_background_session'](
            43111,messages.append,max_checks=3))
        self.assertEqual(len(seen),3)
        self.assertEqual(ticks,[0.6,0.6])
        self.assertTrue(any('manual verification may' in x for x in messages))
        with self.assertRaises(ValueError):
            ns['account_wait_for_background_session'](
                43111,messages.append,max_checks=50)

    def test_restoration_ignores_uninspectable_page_until_signed_in(self):
        states=iter([None,{'_inspect_error':'unavailable'},
                     {'_preflight_step':{'kind':'play'}}])
        ns=execute(
            account_habbo_page=lambda port:next(states),
            time=SimpleNamespace(sleep=lambda seconds:None),
        )
        messages=[]
        self.assertTrue(ns['account_wait_for_background_session'](
            43111,messages.append,max_checks=3))
        self.assertTrue(any('signed-in' in x for x in messages))


class AutomaticLoginAndImport(TestCase):
    def test_valid_existing_browser_session_skips_signin_and_saves_after_validation(self):
        with tempfile.TemporaryDirectory() as folder:
            events=[]
            cookies=('opaque-session','opaque-browser')
            ticket=SimpleNamespace(secret='opaque-ticket.V4')
            ns=execute(
                APP_DIR=Path(folder),
                _account_credential_target=lambda ident:ident,
                account_browser_debug_port=lambda ident:43111,
                account_login_browser=lambda:Path('/mock/brave.exe'),
                validate_habbo_login_url=lambda url:url,
                account_saved_login_read=lambda ident:('me@example.com','password'),
                account_browser_pages=lambda port:[signed_in_page(port)],
                account_attempt_auto_play=lambda port,report,credentials,login_only:(
                    events.append(('login',port,credentials,login_only))
                    or 'signed_in'),
                account_capture_habbo_session_cookies=lambda port,check_visible_login=False:cookies,
                fetch_habbo_sso_ticket=lambda sid,tok:(
                    events.append(('verify',sid,tok)) or 'ticket'),
                account_parse_official_ticket_response=lambda raw:ticket,
                account_session_cookie_write=lambda ident,sid,tok:
                    events.append(('write',ident,sid,tok)),
            )
            result=ns['account_import_session_automatically'](
                account(),lambda message:events.append(('status',message)))
            self.assertIs(result,ticket)
            self.assertEqual(events[-2][0],'write')
            self.assertLess(
                next(i for i,x in enumerate(events) if x[0]=='verify'),
                next(i for i,x in enumerate(events) if x[0]=='write'))
            self.assertFalse(any(x[0]=='login' for x in events))
            self.assertIn(('verify','opaque-session','opaque-browser'),events)

    def test_headless_profile_created_with_isolated_folder_and_closed(self):
        with tempfile.TemporaryDirectory() as folder:
            launches=[]
            closed=[]
            class Proc:
                def terminate(self):
                    closed.append('terminated')
            profile_port=43111
            page=signed_in_page(profile_port)
            calls={'n':0}
            def browser_pages(_):
                calls['n']+=1
                if calls['n']==1:raise OSError('not started')
                return [page]
            def spawn(args,**kwargs):
                launches.append(args)
                return Proc()
            ns=execute(
                APP_DIR=Path(folder),
                _account_credential_target=lambda ident:ident,
                account_browser_debug_port=lambda ident:profile_port,
                account_login_browser=lambda:Path('/mock/brave.exe'),
                validate_habbo_login_url=lambda url:url,
                account_saved_login_read=lambda ident:None,
                account_browser_pages=browser_pages,
                account_browser_command=lambda browser,dir,url,port:[
                    str(browser),'--user-data-dir='+str(dir),
                    '--remote-debugging-port='+str(port),url],
                subprocess=SimpleNamespace(Popen=spawn,DEVNULL=-3),
                account_attempt_auto_play=lambda *a,**k:'signed_in',
                account_capture_habbo_session_cookies=lambda port,check_visible_login=False:('abc','def'),
                fetch_habbo_sso_ticket=lambda *args:'ticket',
                account_parse_official_ticket_response=lambda x:'token',
                account_session_cookie_write=lambda *args:None,
                account_habbo_page=lambda _:page,
                account_cdp_call=lambda ws,method,timeout:
                    closed.append(method),
            )
            self.assertEqual(
                ns['account_import_session_automatically'](account(),lambda _:None),
                'token')
            self.assertEqual(len(launches),1)
            self.assertIn('--headless=new',launches[0])
            self.assertIn('--remote-debugging-port=43111',launches[0])
            self.assertIn('account_browser_profiles/abcdef123456',
                          ' '.join(launches[0]).replace('\\','/'))
            self.assertEqual(closed,['Browser.close'])

    def test_cold_headless_restores_session_before_requesting_ticket(self):
        """A single cold-start attempt waits for the saved trusted profile."""
        with tempfile.TemporaryDirectory() as folder:
            events=[]
            states=iter(['waiting','login','play'])
            class Proc:
                def terminate(self):
                    events.append('terminated')
            calls={'browser':0,'ready':0}
            def browser_pages(port):
                calls['browser']+=1
                if calls['browser']==1:
                    raise OSError('not running')
                return [signed_in_page(port)]
            def current_page(port):
                calls['ready']+=1
                step=next(states,'play')
                events.append(('inspect',step))
                return {'url':'https://www.habbo.com/',
                        'webSocketDebuggerUrl':
                        'ws://127.0.0.1:43111/devtools/page/demo',
                        '_preflight_step':{'kind':step}}
            ticket=SimpleNamespace(secret='test-ticket-not-for-logs.V4')
            def fetch_browser_ticket(port):
                self.assertEqual(port,43111)
                self.assertIn(('inspect','play'),events)
                events.append('ticket')
                return ticket
            ns=execute(
                APP_DIR=Path(folder),
                _account_credential_target=lambda ident:ident,
                account_browser_debug_port=lambda ident:43111,
                account_login_browser=lambda:Path('/mock/brave.exe'),
                validate_habbo_login_url=lambda url:url,
                account_saved_login_read=lambda ident:None,
                account_browser_pages=browser_pages,
                account_browser_command=lambda browser,dir,url,port:[
                    str(browser),'--user-data-dir='+str(dir),
                    '--remote-debugging-port='+str(port),url],
                subprocess=SimpleNamespace(
                    Popen=lambda cmd,**kwargs:(
                        events.append(('spawn',cmd)) or Proc()),DEVNULL=-3),
                time=SimpleNamespace(sleep=lambda seconds:None),
                account_habbo_page=current_page,
                account_cdp_call=lambda ws,method,timeout=2:(
                    events.append(method) or {}),
                account_capture_habbo_session_cookies=lambda port,check_visible_login=False:
                    (_ for _ in ()).throw(ValueError('legacy pair absent')),
                account_fetch_ticket_from_signed_in_profile=fetch_browser_ticket,
                account_attempt_auto_play=lambda *args,**kwargs:self.fail(
                    'Restored session should not re-submit saved login'),
                account_session_cookie_write=lambda *args:self.fail(
                    'Do not store nonexistent legacy cookies'),
            )
            logs=[]
            result=ns['account_import_session_automatically'](
                account(),logs.append)
            self.assertIs(result,ticket)
            self.assertGreaterEqual(calls['ready'],3)
            self.assertEqual(len([x for x in events if isinstance(x,tuple)
                                  and x[0]=='spawn']),1)
            self.assertEqual(events[-1],'Browser.close')
            self.assertTrue(any('waiting for' in x.lower() for x in logs))
            self.assertTrue(any('restored signed-in' in x for x in logs))
            self.assertNotIn('test-ticket-not-for-logs.V4',' '.join(logs))

    def test_no_valid_cookie_and_no_login_reports_setup_action(self):
        calls=[]
        ns=execute(
            _account_credential_target=lambda ident:ident,
            account_browser_debug_port=lambda ident:43111,
            account_login_browser=lambda:Path('/mock/brave.exe'),
            validate_habbo_login_url=lambda url:url,
            account_saved_login_read=lambda ident:None,
            account_browser_pages=lambda port:[signed_in_page(port)],
            account_attempt_auto_play=lambda *a,**k:
                self.fail('should not attempt login without saved credentials'),
            account_capture_habbo_session_cookies=lambda port,check_visible_login=False:
                (_ for _ in ()).throw(ValueError('no cookies')),
            account_session_cookie_write=lambda *args:
                self.fail('must not write to vault'),
        )
        with self.assertRaisesRegex(ValueError,'No valid session or saved Habbo login'):
            ns['account_import_session_automatically'](account(),calls.append)
        self.assertTrue(any('No usable existing session' in x for x in calls))

    def test_ticket_rejected_does_not_write_stale_browser_cookies(self):
        ns=execute(
            _account_credential_target=lambda ident:ident,
            account_browser_debug_port=lambda ident:43111,
            account_login_browser=lambda:Path('/mock/brave.exe'),
            validate_habbo_login_url=lambda url:url,
            account_saved_login_read=lambda ident:None,
            account_browser_pages=lambda port:[signed_in_page(port)],
            account_attempt_auto_play=lambda *a,**k:'signed_in',
            account_capture_habbo_session_cookies=lambda port,check_visible_login=False:('abc','def'),
            fetch_habbo_sso_ticket=lambda *args:
                (_ for _ in ()).throw(ValueError('401 rejected')),
            account_session_cookie_write=lambda *args:
                self.fail('must not save rejected session'),
        )
        with self.assertRaisesRegex(ValueError,'No valid session or saved Habbo login'):
            ns['account_import_session_automatically'](account(),lambda _:None)


    def test_invalid_cookie_then_saved_login_can_recover_and_validate(self):
        events=[]
        calls={'n':0}
        def capture(port,check_visible_login=False):
            calls['n']+=1
            if calls['n']==1:
                raise ValueError('old cookie')
            return ('new-session','new-token')
        ns=execute(
            _account_credential_target=lambda ident:ident,
            account_browser_debug_port=lambda ident:43111,
            account_login_browser=lambda:Path('/mock/brave.exe'),
            validate_habbo_login_url=lambda url:url,
            account_saved_login_read=lambda ident:('user@example.com','password'),
            account_browser_pages=lambda port:[signed_in_page(port)],
            account_attempt_auto_play=lambda *a,**k:(
                events.append('login') or 'signed_in'),
            account_capture_habbo_session_cookies=capture,
            fetch_habbo_sso_ticket=lambda sid,token:(
                events.append('ticket') or 'test-ticket'),
            account_parse_official_ticket_response=lambda _: 'validated-ticket',
            account_session_cookie_write=lambda *args:
                events.append('vault'),
        )
        result=ns['account_import_session_automatically'](
            account(),lambda _:None)
        self.assertEqual(result,'validated-ticket')
        self.assertEqual(calls['n'],2)
        self.assertEqual(events,['login','ticket','vault'])

    def test_first_login_to_apex_site_imports_cookies_without_manual_entry(self):
        """Email/password sign-in automatically yields SSO from official cookies."""
        page=signed_in_page()
        page['url']='https://habbo.com/'
        events=[]
        calls={'n':0}
        def network(ws,method,params):
            self.assertEqual(method,'Network.getCookies')
            self.assertEqual(params,{'urls':['https://habbo.com/']})
            calls['n']+=1
            if calls['n']==1:
                return {'cookies':[]}
            return {'cookies':[
                {'name':'session.id','domain':'habbo.com',
                 'secure':True,'value':'new-session'},
                {'name':'browser_token','domain':'.habbo.com',
                 'secure':True,'value':'new-token'}
            ]}
        ns=execute(
            _account_credential_target=lambda ident:ident,
            account_browser_debug_port=lambda ident:43111,
            account_login_browser=lambda:Path('/mock/brave.exe'),
            validate_habbo_login_url=lambda url:url,
            account_saved_login_read=lambda ident:('saved@example.com','secret'),
            account_browser_pages=lambda port:[page],
            account_cdp_call=network,
            account_attempt_auto_play=lambda *a,**kw:(
                events.append('website-login') or 'signed_in'),
            fetch_habbo_sso_ticket=lambda sid,token:(
                events.append('official-SSO') or 'ticket-from-Habbo'),
            account_parse_official_ticket_response=lambda raw:raw,
            account_session_cookie_write=lambda *args:events.append('vault'),
        )
        logs=[]
        result=ns['account_import_session_automatically'](
            account(),logs.append)
        self.assertEqual(result,'ticket-from-Habbo')
        self.assertEqual(calls['n'],2)
        self.assertEqual(events,['website-login','official-SSO','vault'])
        self.assertTrue(any('validated' in line for line in logs))
        self.assertNotIn('new-token',' '.join(logs))
        self.assertNotIn('secret',' '.join(logs))

    def test_valid_cookies_from_unrecognised_page_can_still_be_read(self):
        page=signed_in_page()
        page['_preflight_step']={'kind':'waiting'}
        ns=execute(
            account_habbo_page=lambda port:
                self.fail('DOM classification must not be required'),
            account_browser_pages=lambda port:[page],
            account_cdp_call=lambda *a,**k:{'cookies':[
                {'name':'session.id','domain':'.habbo.com',
                 'secure':True,'value':'session'},
                {'name':'browser_token','domain':'.habbo.com',
                 'secure':True,'value':'token'},
            ]},
        )
        self.assertEqual(
            ns['account_capture_habbo_session_cookies'](
                43111,check_visible_login=False),('session','token'))


    def test_stale_login_page_can_still_validate_official_sso(self):
        """Only a genuinely valid official SSO may override stale website UI."""
        events=[]
        checks={'n':0}
        error_type=type('HabboDenied',(Exception,),{})
        def verify(sid,token):
            checks['n']+=1
            if checks['n']==1:
                raise error_type('invalid old session')
            return 'fresh-ticket'
        ns=execute(
            _account_credential_target=lambda ident:ident,
            account_browser_debug_port=lambda ident:43111,
            account_login_browser=lambda:Path('/mock/brave.exe'),
            validate_habbo_login_url=lambda url:url,
            account_saved_login_read=lambda ident:('me@example.com','secret'),
            account_browser_pages=lambda port:[signed_in_page(port)],
            account_attempt_auto_play=lambda port,report,credentials,login_only:(
                report('Habbo still shows the login form') or 'login'),
            account_capture_habbo_session_cookies=lambda port,check_visible_login=False:
                ('new-session','new-token'),
            fetch_habbo_sso_ticket=verify,
            account_parse_official_ticket_response=lambda raw:'validated-'+raw,
            account_session_cookie_write=lambda ident,sid,tok:
                events.append(('saved',ident)),
            HabboTcpError=error_type,
        )
        log=[]
        result=ns['account_import_session_automatically'](
            account(),log.append)
        self.assertEqual(result,'validated-fresh-ticket')
        self.assertEqual(checks['n'],2)
        self.assertEqual(events,[('saved',account()['id'])])
        self.assertTrue(any('valid despite' in message for message in log))
        self.assertNotIn('secret',' '.join(log))
        self.assertNotIn('new-token',' '.join(log))

    def test_stale_login_page_never_saves_rejected_session(self):
        error_type=type('HabboDenied',(Exception,),{})
        ns=execute(
            _account_credential_target=lambda ident:ident,
            account_browser_debug_port=lambda ident:43111,
            account_login_browser=lambda:Path('/mock/brave.exe'),
            validate_habbo_login_url=lambda url:url,
            account_saved_login_read=lambda ident:('me@example.com','secret'),
            account_browser_pages=lambda port:[signed_in_page(port)],
            account_attempt_auto_play=lambda *a,**k:'login',
            account_capture_habbo_session_cookies=lambda port,check_visible_login=False:
                ('invalid-session','invalid-token'),
            fetch_habbo_sso_ticket=lambda sid,tok:(
                (_ for _ in ()).throw(error_type(
                    'Habbo rejected the website session HTTP 403'))),
            account_parse_official_ticket_response=lambda raw:
                self.fail('rejected ticket must not parse'),
            account_session_cookie_write=lambda *args:
                self.fail('must not save unverified cookies'),
            HabboTcpError=error_type,
        )
        log=[]
        with self.assertRaisesRegex(ValueError,'Website login form remains visible'):
            ns['account_import_session_automatically'](account(),log.append)
        self.assertTrue(any('checking the official' in message for message in log))
        self.assertTrue(any('HTTP 403' in message for message in log))
        self.assertNotIn('invalid-token',' '.join(log))



    def test_signed_in_browser_without_legacy_cookies_can_issue_ticket(self):
        """A real first-party browser ticket may work without old cookie names."""
        events=[]
        ticket=SimpleNamespace(secret='browser-issued-opaque.V4')
        ns=execute(
            _account_credential_target=lambda ident:ident,
            account_browser_debug_port=lambda ident:43111,
            account_login_browser=lambda:Path('/mock/brave.exe'),
            validate_habbo_login_url=lambda url:url,
            account_saved_login_read=lambda ident:None,
            account_browser_pages=lambda port:[signed_in_page(port)],
            account_capture_habbo_session_cookies=lambda port,check_visible_login=False:
                (_ for _ in ()).throw(ValueError('no legacy cookie pair')),
            account_fetch_ticket_from_signed_in_profile=lambda port:(
                events.append(('official_browser_ticket',port)) or ticket),
            account_attempt_auto_play=lambda *args,**kwargs:self.fail(
                'Verified session must not resubmit credentials'),
            account_session_cookie_write=lambda *args:self.fail(
                'Do not persist nonexistent cookie pair'),
        )
        logs=[]
        result=ns['account_import_session_automatically'](account(),logs.append)
        self.assertIs(result,ticket)
        self.assertEqual(events,[('official_browser_ticket',43111)])
        self.assertTrue(any('no legacy cookie pair required' in line
                            for line in logs))
        self.assertFalse(any('opaque.V4' in line for line in logs))

    def test_browser_ticket_fallback_after_playwright_confirms_play_ui(self):
        """Recheck after a successful interactive login, not only before it."""
        counts={'browser_ticket':0,'login':0}
        ticket=SimpleNamespace(secret='genuine.V4')
        def get_ticket(port):
            counts['browser_ticket']+=1
            if counts['browser_ticket']==1:
                raise ValueError('Browser not yet signed in')
            return ticket
        def login(port,report,credentials,login_only):
            counts['login']+=1
            return 'signed_in'
        ns=execute(
            _account_credential_target=lambda ident:ident,
            account_browser_debug_port=lambda ident:43111,
            account_login_browser=lambda:Path('/mock/brave.exe'),
            validate_habbo_login_url=lambda url:url,
            account_saved_login_read=lambda ident:('saved@example.com','secret'),
            account_browser_pages=lambda port:[signed_in_page(port)],
            account_capture_habbo_session_cookies=lambda port,check_visible_login=False:
                (_ for _ in ()).throw(ValueError('no legacy cookies')),
            account_fetch_ticket_from_signed_in_profile=get_ticket,
            account_attempt_auto_play=login,
            account_session_cookie_write=lambda *args:self.fail(
                'Never save cookies absent from browser'),
        )
        logs=[]
        self.assertIs(
            ns['account_import_session_automatically'](account(),logs.append),
            ticket)
        self.assertEqual(counts,{'browser_ticket':2,'login':1})
        self.assertTrue(any('persistent account profile retained' in line
                            for line in logs))
        self.assertNotIn('secret',' '.join(logs))

    def test_rate_limit_stops_login_fallback(self):
        ns=execute(
            _account_credential_target=lambda ident:ident,
            account_browser_debug_port=lambda ident:43111,
            account_login_browser=lambda:Path('/mock/brave.exe'),
            validate_habbo_login_url=lambda url:url,
            account_saved_login_read=lambda ident:('saved@example.com','secret'),
            account_browser_pages=lambda port:[signed_in_page(port)],
            account_capture_habbo_session_cookies=lambda port,check_visible_login=False:
                (_ for _ in ()).throw(ValueError('cookie pair absent')),
            account_fetch_ticket_from_signed_in_profile=mock.Mock(
                side_effect=ValueError('Habbo ticket request returned HTTP 429.')),
            account_attempt_auto_play=mock.Mock(),
        )
        with self.assertRaisesRegex(ValueError,'HTTP 429: rate limited'):
            ns['account_import_session_automatically'](account(),lambda _:None)
        ns['account_fetch_ticket_from_signed_in_profile'].assert_called_once_with(43111)
        ns['account_attempt_auto_play'].assert_not_called()

    def test_browser_ticket_error_does_not_count_as_game_authentication(self):
        ns=execute(
            _account_credential_target=lambda ident:ident,
            account_browser_debug_port=lambda ident:43111,
            account_login_browser=lambda:Path('/mock/brave.exe'),
            validate_habbo_login_url=lambda url:url,
            account_saved_login_read=lambda ident:('saved@example.com','secret'),
            account_browser_pages=lambda port:[signed_in_page(port)],
            account_capture_habbo_session_cookies=lambda port,check_visible_login=False:
                (_ for _ in ()).throw(ValueError('cookie pair absent')),
            account_fetch_ticket_from_signed_in_profile=lambda port:(
                _ for _ in ()).throw(ValueError(
                    'Habbo rejected the existing session (HTTP 403).')),
            account_attempt_auto_play=lambda *args,**kwargs:'signed_in',
            account_session_cookie_write=lambda *args:self.fail(
                'Do not store unvalidated sessions'),
        )
        logs=[]
        with self.assertRaisesRegex(ValueError,
                'Website sign-in appeared successful, but Habbo did not validate'):
            ns['account_import_session_automatically'](account(),logs.append)
        self.assertTrue(any('browser ticket endpoint returned HTTP 403' in x
                            for x in logs))
        self.assertNotIn('cookie pair absent',' '.join(logs))


class AppIntegration(TestCase):
    def test_direct_tcp_buttons_workers_and_no_secret_logging(self):
        methods={node.name:ast.get_source_segment(TEXT,node)
                 for node in ast.walk(TREE) if isinstance(node,ast.FunctionDef)}
        panel=methods['_make_clientless_bot_panel']
        self.assertIn('Run selected profile',panel)
        self.assertIn('command=self._bot_run_selected',panel)
        self.assertIn('Run highlighted (Direct TCP)',panel)
        self.assertIn('command=self._bot_multi_run_selected',panel)
        self.assertIn('self._bot_run_configured_account(account)',
                      methods['_bot_run_selected'])
        self.assertIn('self._bot_run_account(account,force_direct=',
                      methods['_bot_run_configured_account'])
        self.assertIn('self._bot_run_account(account,room_override=room,force_direct=True)',
                      methods['_bot_multi_run_one'])
        run=methods['_bot_run_account']
        self.assertIn('self._tcp_connect_one(account)',run)
        self.assertIn('self._tcp_connect_one(account,auto_capture=True)',run)
        self.assertLess(run.index('self._tcp_connect_one(account)'),
                        run.index('self._tcp_connect_one(account,auto_capture=True)'))
        self.assertIn('ticket=account_import_session_automatically(',TEXT)
        self.assertIn('account_session_cookie_write(ident,*cookies)',TEXT)
        self.assertIn("('tcp_state',ident,generation,message)",TEXT)
        self.assertIn('Network.getCookies',TEXT)
        self.assertNotIn('document.cookie',TEXT.split('def account_capture_habbo_session_cookies',1)[1].split('def account_import_session_automatically',1)[0])
        self.assertNotIn('logging.info(cookies)',TEXT)
        self.assertNotIn('self._tcp_log_event(ident,cookies)',TEXT)


if __name__=='__main__':
    unittest.main()
