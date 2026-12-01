"""Habbo Companion Server: single-account, room-scoped, no GUI."""
import os
import queue
import re
import signal
import socket
import sys
import time
import urllib.error
import urllib.request
import threading

from habbo_tcp import (HabboTcpSession, HabboTcpError, fetch_habbo_sso_ticket,
                       official_release, TCP_HOST, TCP_PORT)
from clientless_bot import (BUNDLED_AIR_RELEASE, decode_clientless_room_observation,
                            decode_clientless_hand_observation, decode_clientless_chat,
                            encode_clientless_action)
from roomlogger import RoomLoggerRelay, RoomLoggerReplyBridge, roomlogger_area_bounds

STOP=threading.Event()

def log(message):
    print(message,flush=True)

def flag(key,default=False):
    value=os.environ.get(key,'1' if default else '0')
    if value not in ('0','1'):
        raise ValueError(key+' must be 0 or 1.')
    return value=='1'

def check():
    ok=True
    try:
        with socket.create_connection((TCP_HOST,TCP_PORT),timeout=10):
            log('Habbo TCP: reachable')
    except OSError as exc:
        log('Habbo TCP: failed ('+type(exc).__name__+')')
        ok=False
    try:
        req=urllib.request.Request('https://discord.com/api/v10/gateway',
                                   headers={'User-Agent':'HabboCompanionServer/1.0'})
        with urllib.request.urlopen(req,timeout=10) as response:
            log('Discord HTTPS: '+str(response.status))
    except (OSError,ValueError) as exc:
        log('Discord HTTPS: failed ('+type(exc).__name__+')')
        ok=False
    try:
        release,verified=official_release()
        log('AIR release: '+release+(' (public config)' if verified else ' (fallback)'))
        if release!=BUNDLED_AIR_RELEASE:
            log('Unsupported game release; update protocol modules first.')
            ok=False
    except (OSError,ValueError,HabboTcpError):
        log('AIR release check failed.')
        ok=False
    return 0 if ok else 1

def config():
    e=os.environ
    if not flag('ROOMLOGGER_NOTICE_CONFIRMED'):
        raise ValueError('Confirm room management and participant notification with ROOMLOGGER_NOTICE_CONFIRMED=1.')
    room=e.get('HABBO_ROOM_ID','')
    if not re.fullmatch(r'[0-9]{1,10}',room) or not 1<=int(room)<=2147483647:
        raise ValueError('Set HABBO_ROOM_ID to a positive room ID.')
    profile=e.get('HABBO_PROFILE_ID','')
    if not re.fullmatch(r'[0-9a-f]{12}',profile):
        raise ValueError('Set HABBO_PROFILE_ID to the stable 12-character profile ID.')
    webhook=e.get('DISCORD_WEBHOOK_URL','')
    token=e.get('DISCORD_BOT_TOKEN','')
    channel=e.get('DISCORD_CHANNEL_ID','')
    user=e.get('DISCORD_USER_ID','')
    everyone=flag('DISCORD_ALL_USERS')
    faces=flag('ROOMLOGGER_SHOW_FACES',True)
    area=e.get('ROOMLOGGER_AREA','')
    bounds=None
    if area:
        pieces=area.split(':')
        if len(pieces)!=2:raise ValueError('ROOMLOGGER_AREA format: X1,Y1:X2,Y2')
        bounds=roomlogger_area_bounds(*pieces)
    relay=RoomLoggerRelay(webhook,'Clientless Bot',room,show_faces=faces)
    relay.area_bounds=bounds
    if token:
        # Validate without launching a thread or making a request.
        RoomLoggerReplyBridge(token,channel,user,profile,relay,lambda _:None,
                              all_users=everyone)
    return profile,int(room),relay,token,channel,user,everyone

class GameView:
    """Current room information only. Reset before every connection."""
    def __init__(self):
        self.room=None
        self.names={}
        self.positions={}
        self.own_id=None

    def observe(self,release,packet,body):
        obs=decode_clientless_room_observation(release,packet,body)
        if obs:
            kind,value=obs
            if kind=='ready':
                self.room=value
                self.names.clear()
                self.positions.clear()
            elif kind=='identity':
                self.own_id=value
            elif kind=='users' and self.room is not None:
                for index,x,y in value.values():
                    self.positions[index]=(x,y)
                if len(self.positions)>200:self.positions.clear()
            elif kind=='status':
                for index,x,y,_ in value:
                    if index in self.positions:self.positions[index]=(x,y)
        hand=decode_clientless_hand_observation(release,packet,body)
        if hand:
            kind,value=hand
            if kind=='players' and self.room is not None:
                for index,name in value.values():
                    self.names[index]=name
                if len(self.names)>200:self.names.clear()
            elif kind=='remove':
                self.names.pop(value,None)
                self.positions.pop(value,None)
        return decode_clientless_chat(None,release,packet,body)

def send(session,action,**args):
    for packet,body,_ in encode_clientless_action(None,session.release,action,**args):
        session.send_game_action(packet,body)

def run():
    profile,room,relay,token,channel,user,everyone=config()
    # A one-time ticket is preferred. No browser automation, passwords or
    # credential files are used. Existing website sessions are optional.
    ticket=os.environ.pop('HABBO_SSO_TICKET','')
    sid=os.environ.pop('HABBO_SESSION_ID','')
    browser=os.environ.pop('HABBO_BROWSER_TOKEN','')
    if not ticket and not (sid and browser):
        raise ValueError('Provide a fresh HABBO_SSO_TICKET, or both existing session values on a trusted host.')
    release,verified=official_release()
    if release!=BUNDLED_AIR_RELEASE:
        raise ValueError('Game release is unsupported; protocol update required.')
    if not verified:
        log('Using the pinned AIR fallback; live compatibility is unverified.')
    if not ticket:
        ticket=fetch_habbo_sso_ticket(sid,browser)
    sid=browser=''
    events=queue.Queue(maxsize=512)
    overflow=threading.Event()
    def enqueue(item):
        try:events.put_nowait(item)
        except queue.Full:overflow.set()
    # Status messages are not printed verbatim: keep secrets out of logs.
    session=HabboTcpSession(profile,content=lambda p,b:enqueue(('packet',p,b)))
    bridge=None
    view=GameView()
    try:
        session.connect(ticket,release=release)
        ticket=''
        log('Game authentication succeeded.')
        send(session,'Join room',room=room)
        deadline=time.monotonic()+40
        last_send=0.0
        started=False
        while not STOP.is_set() and not session.stop.is_set():
            if overflow.is_set():
                log('Event queue overflow; stopping rather than using stale room state.')
                break
            if not started and time.monotonic()>deadline:
                log('Room entry was not confirmed.')
                break
            if started and view.room!=room:
                log('Room changed; stopping the relay.')
                break
            if relay.stopped.is_set():
                log('Discord webhook delivery stopped.')
                break
            try:item=events.get(timeout=.5)
            except queue.Empty:continue
            if item[0]=='packet':
                parsed=view.observe(release,item[1],item[2])
                if view.room==room and not started:
                    relay.start()
                    started=True
                    if token:
                        bridge=RoomLoggerReplyBridge(token,channel,user,profile,relay,enqueue,
                                                     all_users=everyone)
                        bridge.start()
                    log('Confirmed configured room; relay started.')
                if started and view.room==room and parsed:
                    kind,index,body=parsed
                    if kind in ('Chat','Shout') and index in view.names:
                        relay.offer('Clientless Bot',room,kind,view.names[index],body,
                                    position=view.positions.get(index))
                    elif kind=='Whisper' and bridge is not None:
                        bridge.offer_whisper(profile,room,view.names.get(index,f'room index {index}'),body)
            elif item[0]=='roomlogger_reply':
                _,sender,observed,body=item
                now=time.monotonic()
                if (started and view.room==room and sender is bridge and
                    not bridge.stop.is_set() and now-observed<=10 and now-last_send>=.8):
                    parsed=bridge.reply_action(body)
                    if parsed is not None:
                        action,text,recipient=parsed
                        if action=='Whisper':send(session,action,text=text,recipient=recipient)
                        else:send(session,action,text=text)
                        last_send=now
            if bridge is not None and bridge.stop.is_set():
                log('Discord reply polling stopped; check token and channel permissions.')
                bridge=None
        log('Session stopped. A fresh authorized session is required before restarting.')
        return 0
    finally:
        if bridge:bridge.stop.set()
        relay.stop()
        session.close()

def main():
    if '--check' in sys.argv or os.environ.get('COMPANION_RUN')!='1':
        return check()
    for sig in (signal.SIGINT,signal.SIGTERM):
        signal.signal(sig,lambda *_:STOP.set())
    try:return run()
    except (ValueError,HabboTcpError,OSError,RuntimeError) as exc:
        # No raw exceptions, response bodies, URLs, tokens or session cookies.
        log('Server stopped: '+type(exc).__name__+'. Check configuration and authentication.')
        return 1

if __name__=='__main__':
    sys.exit(main())
