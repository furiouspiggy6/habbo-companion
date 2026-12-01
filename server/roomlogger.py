"""Headless RoomLogger relay, reused from desktop Companion."""
import json
import queue
import re
import threading
import time
import urllib.request
import urllib.error
import urllib.parse

def roomlogger_area_bounds(corner_a,corner_b):
    def parse(corner):
        if not isinstance(corner,str) or not re.fullmatch(r'\s*[0-9]{1,4}\s*,\s*[0-9]{1,4}\s*',corner):
            raise ValueError('Enter each corner as X,Y.')
        x,y=map(int,corner.split(','))
        if not 0<=x<=1023 or not 0<=y<=1023:
            raise ValueError('Tile coordinates must be between 0 and 1023.')
        return x,y
    x1,y1=parse(corner_a)
    x2,y2=parse(corner_b)
    return min(x1,x2),min(y1,y2),max(x1,x2),max(y1,y2)


def roomlogger_area_contains(bounds,position):
    if bounds is None:return True
    if position is None or len(position)!=2:return False
    x,y=position
    x1,y1,x2,y2=bounds
    return x1<=x<=x2 and y1<=y<=y2


class RoomLoggerTileView:
    """Ephemeral current room tiles only; no history or location export."""
    def __init__(self):
        self.views={}
        self.floorplans={}

    def observe(self,ident,generation,kind,value):
        if kind=='ready':
            self.floorplans.pop(ident,None)
            self.views[ident]=(generation,value,{})
            return
        state=self.views.get(ident)
        if state is None or state[0]!=generation:return
        tiles=state[2]
        if kind=='floorplan':
            self.floorplans[ident]=(generation,state[1],value)
        elif kind=='users':
            for index,x,y in value.values():
                tiles[index]=(x,y)
            if len(tiles)>200:tiles.clear()
        elif kind=='status':
            for index,x,y,_target in value:
                if index in tiles:tiles[index]=(x,y)
        elif kind=='remove':
            tiles.pop(value,None)

    def forget(self,ident):
        self.views.pop(ident,None)
        self.floorplans.pop(ident,None)

    def floorplan(self,ident,generation,room):
        state=self.floorplans.get(ident)
        return state[2] if state is not None and state[:2]==(generation,room) else None

    def position(self,ident,generation,room,index):
        state=self.views.get(ident)
        if state is None or state[:2]!=(generation,room):return None
        return state[2].get(index)


class RoomLoggerRelay:
    """Explicitly enabled, room-scoped public chat relay; no private messages."""
    def __init__(self, webhook, source, room, show_faces=False):
        if not re.fullmatch(r'https://discord\.com/api/webhooks/[0-9]+/[A-Za-z0-9_-]+', webhook):
            raise ValueError('Enter a Discord webhook URL from discord.com.')
        if source not in ('HabboAIR', 'Clientless Bot'):
            raise ValueError('Choose a chat source.')
        if not re.fullmatch(r'[0-9]+', room) or int(room) <= 0:
            raise ValueError('Enter a positive room ID.')
        self.webhook=webhook
        self.source=source
        self.room=int(room)
        self.show_faces=bool(show_faces)
        self.area_bounds=None
        self.area_filtered=0
        self.pending=queue.Queue(maxsize=100)
        self.stopped=threading.Event()
        self.status='Running'
        self.sent=0
        self.dropped=0

    def start(self):
        threading.Thread(target=self._worker, daemon=True,
                         name='companion-roomlogger').start()

    def stop(self):
        self.stopped.set()
        self.status='Stopped'

    def offer(self, source, room, kind, name, body, position=None):
        if self.stopped.is_set() or source != self.source or kind not in ('Chat','Shout'):
            return False
        if str(room) != str(self.room) or not name or not body:
            return False
        if self.area_bounds is not None and not roomlogger_area_contains(self.area_bounds,position):
            self.area_filtered+=1
            return False
        # Escape user text and disable Discord mentions and automatic previews.
        def plain(value):
            return re.sub(r'([\\*_~\x60|>\[\]<>])', r'\\\1',
                          ''.join(ch for ch in str(value) if ch.isprintable()))
        content=f'[{time.strftime("%H:%M:%S")}] {plain(name)[:160]}: {plain(body)[:1500]}'
        try:
            self.pending.put_nowait((content, str(name), position))
            return True
        except queue.Full:
            self.dropped+=1
            return False

    def message_payload(self,content,name):
        # Native Discord message body, not an embed. Discord controls the
        # application badge, timestamp and grouping of webhook messages.
        payload={'content':content,'allowed_mentions':{'parse':[]},'flags':4}
        if self.show_faces and re.fullmatch(r'[A-Za-z0-9._=!?@,:;+-]{1,32}', name):
            face='https://www.habbo.com/habbo-imaging/avatarimage?'+urllib.parse.urlencode(
                {'user':name,'headonly':'1','size':'m','direction':'2','head_direction':'2'})
            header,separator,body=content.partition(': ')
            payload.update(username=name,avatar_url=face,
                           content=(body if separator else content)[:1500] or ' ')
        return payload

    def _worker(self):
        # Reject redirects rather than leaking the webhook or chat to another host.
        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, req, fp, code, msg, headers, newurl):
                return None
        opener=urllib.request.build_opener(NoRedirect(), urllib.request.ProxyHandler({}))
        while not self.stopped.is_set():
            try:
                content,name,position=self.pending.get(timeout=0.25)
            except queue.Empty:
                continue
            if self.stopped.is_set():
                break
            if self.area_bounds is not None and not roomlogger_area_contains(self.area_bounds,position):
                self.area_filtered+=1
                continue
            payload=json.dumps(self.message_payload(content,name)).encode('utf-8')
            req=urllib.request.Request(self.webhook, data=payload, method='POST',
                headers={'Content-Type':'application/json','User-Agent':'HabboCompanion/RoomLogger'})
            try:
                with opener.open(req, timeout=8) as response:
                    if not 200 <= response.status < 300:
                        raise OSError('Webhook rejected')
                self.sent+=1
            except Exception:
                # Never expose request URLs, webhook tokens or response bodies.
                self.status='Delivery failed; restart after checking the webhook.'
                self.stopped.set()
                break
            self.stopped.wait(1.0)
        # Discard unsent messages on disable/failure; never replay old chat.
        while True:
            try:self.pending.get_nowait()
            except queue.Empty:break


class RoomLoggerReplyBridge:
    """Explicitly authorized Discord replies to one active, room-scoped clientless relay."""
    def __init__(self, token, channel, user, account, relay, emit, all_users=False):
        if not re.fullmatch(r'[A-Za-z0-9_.-]{40,200}',token):
            raise ValueError('Enter an application bot token, not a webhook or user token.')
        if not re.fullmatch(r'[0-9]{15,22}',channel) or (all_users is not True and
                not re.fullmatch(r'[0-9]{15,22}',user)):
            raise ValueError('Enter a numeric channel ID and, in single-user mode, a user ID.')
        self.token=token
        self.channel=channel
        self.user=user
        self.all_users=all_users is True
        self.account=account
        self.relay=relay
        self.webhook_id=relay.webhook.split('/')[-2]
        self.emit=emit
        self.stop=threading.Event()
        self.status='Connecting to Discord...'
        self.private_pending=queue.Queue(maxsize=30)
        self._dm_channel=None
        self.whisper_status=('Private whispers ready' if re.fullmatch(r'[0-9]{15,22}',self.user)
                             else 'Set your Discord user ID for private whispers')
        self.cursor=max(0,(int(time.time()*1000)-1420070400000)<<22)

    def message_text(self, item):
        if not isinstance(item,dict) or str(item.get('channel_id'))!=self.channel:
            return None
        author=item.get('author')
        if not isinstance(author,dict) or not re.fullmatch(r'[0-9]{15,22}',str(author.get('id',''))):
            return None
        if not self.all_users and str(author.get('id'))!=self.user:
            return None
        if author.get('bot') or author.get('system') or item.get('webhook_id') or item.get('attachments'):
            return None
        content=item.get('content')
        if not isinstance(content,str):return None
        content=content.strip()
        # Ordinary messages from authorized human users in the dedicated channel
        # are sent as chat. Keep the old !say syntax as an optional shortcut.
        if item.get('type',0) not in (0,19):return None
        if content.startswith('!say '):
            content=content[5:].strip()
        if (not content or len(content)>160 or content.startswith(('/','!'))
                or any(not ch.isprintable() for ch in content)):
            return None
        # Public-chat delegation is not permission to issue account commands.
        if content.startswith(':') and str(author.get('id'))!=self.user:return None
        if self.reply_action(content) is None:return None
        return content

    @staticmethod
    def reply_action(content):
        parts=content.split(None,2)
        if parts and parts[0].casefold()==':whisper':
            if (len(parts)!=3 or not re.fullmatch(r'[A-Za-z0-9_.-]{1,32}',parts[1])
                    or not parts[2].strip() or len(parts[2])>128):
                return None
            return ('Whisper',parts[2],parts[1])
        return ('Say',content,None)

    def offer_whisper(self, account, room, name, body):
        # Private messages must never enter the public webhook queue.
        if (self.stop.is_set() or self.relay.stopped.is_set() or account!=self.account
                or room!=self.relay.room or not re.fullmatch(r'[0-9]{15,22}',self.user)
                or not isinstance(body,str) or not body.strip()):
            return False
        try:
            self.private_pending.put_nowait((time.monotonic(),str(name)[:80],body[:300]))
            return True
        except queue.Full:
            self.whisper_status='Whisper queue full'
            return False

    def _deliver_whisper(self, opener, headers):
        try:
            observed,name,body=self.private_pending.get_nowait()
        except queue.Empty:
            return
        if self.stop.is_set() or self.relay.stopped.is_set() or time.monotonic()-observed>15:
            return
        def post(url,payload):
            request=urllib.request.Request(url,data=json.dumps(payload).encode('utf-8'),
                headers=dict(headers,**{'Content-Type':'application/json'}),method='POST')
            with opener.open(request,timeout=8) as response:
                return json.loads(response.read(100_000))
        try:
            if not self._dm_channel:
                result=post('https://discord.com/api/v10/users/@me/channels',
                            {'recipient_id':self.user})
                channel=str(result.get('id',''))
                recipients=result.get('recipients',[])
                if (result.get('type')!=1 or not re.fullmatch(r'[0-9]{15,22}',channel)
                        or not any(str(u.get('id'))==self.user for u in recipients)):
                    raise ValueError('Unexpected private channel')
                self._dm_channel=channel
            if self.stop.is_set() or self.relay.stopped.is_set():return
            post('https://discord.com/api/v10/channels/'+self._dm_channel+'/messages',
                 {'content':f'[Habbo whisper] {name}: {body}',
                  'allowed_mentions':{'parse':[]},'flags':4})
            self.whisper_status='Whispers delivered privately'
        except Exception:
            # Never fall back to a shared channel or print message contents.
            self._dm_channel=None
            self.whisper_status='Whisper DM failed; check Discord DM permissions'

    def start(self):
        threading.Thread(target=self._worker,daemon=True,
                         name='companion-discord-replies').start()

    def _worker(self):
        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self,req,fp,code,msg,headers,newurl):
                return None
        opener=urllib.request.build_opener(NoRedirect(),urllib.request.ProxyHandler({}))
        base='https://discord.com/api/v10/channels/'+self.channel+'/messages'
        headers={'Authorization':'Bot '+self.token,'User-Agent':'HabboCompanion/RoomLogger'}
        while not self.stop.is_set():
            self._deliver_whisper(opener,headers)
            try:
                req=urllib.request.Request(base+'?'+urllib.parse.urlencode(
                    {'after':str(self.cursor),'limit':100}),headers=headers)
                with opener.open(req,timeout=8) as response:
                    data=json.loads(response.read(2_000_000))
                if not isinstance(data,list):raise ValueError('Unexpected Discord response')
                self.status='Listening for new Discord replies'
                entries=[]
                for item in data:
                    if not isinstance(item,dict):continue
                    mid=str(item.get('id',''))
                    if not re.fullmatch(r'[0-9]{15,22}',mid):continue
                    if int(mid)>self.cursor:entries.append((int(mid),item))
                for mid,item in sorted(entries,key=lambda pair:pair[0]):
                    if self.stop.is_set():break
                    if mid<=self.cursor:continue
                    self.cursor=mid
                    # Never replay old replies after reconnect or process a backlog.
                    created=(mid>>22)+1420070400000
                    if int(time.time()*1000)-created>15000:continue
                    body=self.message_text(item)
                    if body is not None:
                        self.emit(('roomlogger_reply',self,time.monotonic(),body))
                        if self.stop.wait(0.8):break
            except urllib.error.HTTPError as exc:
                if exc.code==429:
                    self.status='Discord rate limit; pausing'
                    try:delay=max(3,min(60,float(exc.headers.get('Retry-After','5'))))
                    except (ValueError,TypeError):delay=5
                    if self.stop.wait(delay):break
                    continue
                self.status={
                    401:'Discord 401: invalid or expired bot token.',
                    403:'Discord 403: bot lacks View Channel or Read Message History access.',
                    404:'Discord 404: channel not found or inaccessible.',
                }.get(exc.code,'Discord HTTP '+str(exc.code)+': request rejected.')
                self.stop.set()
                break
            except Exception:
                self.status='Discord connection failed; restart replies to reconnect.'
                self.stop.set()
                break
            if self.stop.wait(3):break


