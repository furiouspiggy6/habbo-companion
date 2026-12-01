"""Offline startup routing checks; no live login or webhook requests."""
import ast
import unittest
from pathlib import Path
from types import SimpleNamespace

SOURCE=(Path(__file__).resolve().parents[1]/'Habbo_Companion.pyw').read_text(encoding='utf-8')
APP=next(n for n in ast.parse(SOURCE).body if isinstance(n,ast.ClassDef) and n.name=='ChatOverlayApp')
METHODS={n.name:n for n in APP.body if isinstance(n,ast.FunctionDef)}

def method(name, **ns):
    exec(compile(ast.Module(body=[METHODS[name]],type_ignores=[]),'startup','exec'),ns)
    return ns[name]

def var(value=None):
    return SimpleNamespace(get=lambda:value,set=lambda value:None)

class StartupTests(unittest.TestCase):
    def test_specific_profile_precedes_all_account_login(self):
        account={'id':'abcdef123456','label':'One','launch_mode':'clientless'}
        calls=[]
        app=SimpleNamespace(config={'startup_clientless_id':account['id'],
            'startup_clientless_room':'42'},_account_profiles=[account],
            gearth_auto_arm_var=var(),bot_room_var=var(),bot_account_var=var(),
            account_status_var=var(),bot_status_var=var('connecting'),
            _accounts_render=lambda ident:None,_bot_run_configured_account=calls.append,
            tcp_autostart_var=var(True),_tcp_connect_all=lambda:calls.append('all'))
        method('_tcp_auto_connect_startup')(app)
        self.assertEqual(calls,[account])
        app.config['startup_clientless_id']='removed'
        method('_tcp_auto_connect_startup')(app)
        self.assertEqual(calls,[account])

    def test_logger_restores_only_saved_room(self):
        calls=[]
        class Relay:
            def __init__(self,url,source,room,show_faces=False):
                self.room=int(room)
                calls.append((url,source,room,show_faces))
            def start(self):calls.append('start')
        app=SimpleNamespace(config={'roomlogger_autostart':True,'roomlogger_startup_room':'42',
            'roomlogger_startup_source':'Clientless Bot','roomlogger_startup_faces':False},
            _roomlogger_stop=lambda:None,_roomlogger_reply_restore=lambda:None,_roomlogger_area_configure=lambda relay:None,roomlogger_url=var(),roomlogger_room=var(),
            roomlogger_source=var(),roomlogger_faces=var(),roomlogger_status=var(),
            roomlogger_startup_status=var())
        start=method('_roomlogger_startup',RoomLoggerRelay=Relay,
                     roomlogger_webhook_read=lambda:'vault-value')
        start(app)
        self.assertEqual(calls,[('vault-value','Clientless Bot','42',False),'start'])
        app.config['roomlogger_autostart']=False
        start(app)
        self.assertEqual(len(calls),2)
