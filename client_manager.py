"""Optional managed clients. Existing Companion launch routes remain independent."""
from __future__ import annotations

import datetime as cm_datetime
import json as cm_json
import os as cm_os
from pathlib import Path as CMPath
import re as cm_re
import shutil as cm_shutil
import stat as cm_stat
import subprocess as cm_subprocess
import tempfile as cm_tempfile
import threading as cm_threading
import urllib.parse as cm_parse
import urllib.request as cm_request
import webbrowser as cm_webbrowser
import zipfile as cm_zipfile

CM_HOTELS = {'hhus':'www.habbo.com','hhbr':'www.habbo.com.br','hhes':'www.habbo.es',
             'hhde':'www.habbo.de','hhfr':'www.habbo.fr','hhfi':'www.habbo.fi',
             'hhit':'www.habbo.it','hhnl':'www.habbo.nl','hhtr':'www.habbo.com.tr'}
CM_CLIENTS = {'Classic AIR':('flash','hotel'), 'Unity':('unity','hotel'),
              'Origins':('shockwave','origins'), 'Habbo X':('unity','x'),
              'AirPlus':(None,'bobba'), 'Bobba Client':(None,'bobba')}
CM_BOBBA = 'https://github.com/Bobba-Packet/bobba-launcher/releases/latest'
CM_LIMIT = 3 * 1024**3


def cm_host_allowed(url):
    try:
        u = cm_parse.urlsplit(url)
        roots = tuple(h[4:] for h in CM_HOTELS.values()) + ('habbox.game',)
        return (u.scheme == 'https' and not u.username and not u.password
                and u.port in (None, 443) and bool(u.hostname)
                and any(u.hostname == h or u.hostname.endswith('.'+h) for h in roots))
    except (ValueError, TypeError, AttributeError):
        return False


class CMRedirect(cm_request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not cm_host_allowed(newurl):
            raise ValueError('Unapproved download redirect.')
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def cm_open(url):
    if not cm_host_allowed(url):
        raise ValueError('Unapproved client download host.')
    return cm_request.build_opener(CMRedirect()).open(
        cm_request.Request(url, headers={'User-Agent':'Habbo Companion Client Manager'}), timeout=30)


def cm_remote(client, server):
    kind, platform = CM_CLIENTS[client]
    if kind is None:
        raise ValueError('Install this third-party client in Bobba Launcher.')
    if platform=='origins' and server not in ('hhus','hhes','hhbr'):
        raise ValueError('Origins supports COM, ES and BR.')
    host = {'origins':'origins.habbo.com','x':'www.habbox.game'}.get(platform)
    if host is None:
        host = CM_HOTELS[server]
    with cm_open('https://'+host+'/gamedata/clienturls') as response:
        raw = response.read(1024*1024+1)
    if len(raw)>1024*1024:
        raise ValueError('Client metadata too large.')
    data = cm_json.loads(raw)
    version, url = data.get(kind+'-windows-version'), data.get(kind+'-windows')
    if not isinstance(version,str) or not cm_re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,119}',version) or version.endswith('.'):
        raise ValueError('Unexpected client version.')
    if not isinstance(url,str) or not cm_host_allowed(url):
        raise ValueError('Official package URL not supported; use the official launcher.')
    return version,url


def cm_extract(archive, dest):
    """Reject traversal, Windows aliases, links, collisions and oversized archives."""
    seen=set(); total=0
    with cm_zipfile.ZipFile(archive) as z:
        for item in z.infolist():
            name=item.filename.replace('\\','/').rstrip('/')
            parts=name.split('/')
            if (not name or any(not p or p in ('.','..') or p.rstrip(' .')!=p
                or any(c in p for c in ':<>"|?*') or any(ord(c)<32 for c in p)
                or cm_re.fullmatch(r'(?i:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])',p.split('.')[0])
                for p in parts)):
                raise ValueError('Unsafe package path.')
            key=name.casefold()
            if key in seen or cm_stat.S_ISLNK(item.external_attr>>16):
                raise ValueError('Duplicate or linked package member.')
            seen.add(key); total+=item.file_size
            if total>CM_LIMIT:
                raise ValueError('Expanded package exceeds size limit.')
            target=dest.joinpath(*parts)
            if item.is_dir():
                target.mkdir(parents=True,exist_ok=True)
            else:
                target.parent.mkdir(parents=True,exist_ok=True)
                with z.open(item) as src,target.open('xb') as dst:
                    cm_shutil.copyfileobj(src,dst)


def cm_executable(directory, client, server):
    directory=CMPath(directory)
    if client=='Classic AIR':
        exe=directory/'Habbo.exe'
        if not (directory/'HabboAir.swf').is_file():
            return None
    elif client in ('Unity','Habbo X'):
        exe=directory/'StandaloneWindows'/'habbo2020-global-prod.exe'
    elif client=='Origins':
        if server not in ('hhus','hhes','hhbr'):
            return None
        exe=directory/('HabboHotel-o'+{'hhus':'us','hhes':'es','hhbr':'br'}[server]+'.exe')
    else:
        return None
    return exe if exe.is_file() and exe.stat().st_size>0 else None


def cm_versions(root, client, server):
    base=CMPath(root)/client/server
    if not base.is_dir():
        return []
    return sorted((p.name for p in base.iterdir() if p.is_dir() and not p.name.startswith('.')
                   and cm_executable(p,client,server)), reverse=True)


def cm_install(root, client, server, report, remote=None):
    if client not in CM_CLIENTS or server not in CM_HOTELS:
        raise ValueError('Unsupported client or hotel.')
    version,url=remote or cm_remote(client,server)
    if not cm_re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,119}',version) or version.endswith('.'):
        raise ValueError('Invalid client version.')
    base=CMPath(root)/client/server; base.mkdir(parents=True,exist_ok=True)
    dest=base/version
    if cm_executable(dest,client,server):
        report('Already installed: '+version); return version
    if dest.exists():
        raise ValueError('Incomplete version exists. Move its directory aside before reinstalling.')
    with cm_tempfile.TemporaryDirectory(prefix='.staging-',dir=base) as tmp:
        tmp=CMPath(tmp); archive=tmp/'download.zip'; payload=tmp/'payload'; payload.mkdir()
        report('Downloading '+version); size=0
        with cm_open(url) as src,archive.open('wb') as dst:
            while True:
                data=src.read(1024*1024)
                if not data: break
                size+=len(data)
                if size>CM_LIMIT: raise ValueError('Package exceeds size limit.')
                dst.write(data)
        report('Checking and extracting package'); cm_extract(archive,payload)
        if not cm_executable(payload,client,server):
            raise ValueError('Package is not a self-contained runnable client; use the official or Bobba launcher.')
        payload.rename(dest)
    report('Installed '+version); return version


def cm_ticket(raw, client, server):
    raw=raw.strip()
    if len(raw)>400 or any(ord(c)<32 or ord(c)>126 for c in raw):
        raise ValueError('Invalid login ticket.')
    if raw.lower().startswith('habbo://'):
        uri=cm_parse.urlsplit(raw)
        q=cm_parse.parse_qs(uri.query,strict_parsing=True,keep_blank_values=True)
        if uri.netloc.lower()!='hab' or uri.path not in ('','/') or uri.fragment or set(q)!={'server','token'} or any(len(v)!=1 for v in q.values()):
            raise ValueError('Invalid login link.')
        sid,body=q['server'][0],q['token'][0]
    else:
        sid,sep,body=raw.partition('.')
        if not sep: raise ValueError('Invalid login ticket.')
    sid=sid.lower()
    valid=('hhxp','hhxd') if client=='Habbo X' else (server,)
    match=cm_re.fullmatch(r'([A-Za-z0-9-]{8,160})\.(V[1-9][0-9]?)(?:\.[A-Za-z0-9_.:\-]{1,40})?',body,cm_re.I)
    if sid not in valid or not match: raise ValueError('Ticket does not match selected hotel/client.')
    return sid,match.group(1)+'.'+match.group(2).upper()


def cm_launch(directory, client, server, ticket=None, identity=None):
    """Start a managed client. Returns (process, detail, isolated).

    ``identity`` is ``(prepare_identity, process_verdict, restore_bundle)``
    supplied by the bundled app; this module must not import it directly, or
    the single-file legacy update would break. Shared machine identity is the
    fallback whenever the report fails, so a launch never depends on it.
    """
    if cm_os.name!='nt': raise OSError('Game launch requires Windows.')
    exe=cm_executable(directory,client,server)
    if not exe: raise ValueError('Selected version is missing required files.')
    args=[str(exe)]
    secret=None
    if client!='Origins':
        sid,secret=cm_ticket(ticket or '',client,server)
        args+=['-server',sid,'-ticket',secret]
    prepare,verdict,restore=(identity+(None,None,None))[:3] if identity else (None,None,None)
    report=None
    if prepare is not None and secret and client=='Classic AIR':
        # One application id per account before AIR reads the manifest, so the
        # machine id, ELS and local store belong to that account alone.
        try:
            report=prepare(exe,secret)
        except Exception:
            report=None
    try:
        process=cm_subprocess.Popen(args,cwd=str(exe.parent),close_fds=True,
            stdout=cm_subprocess.DEVNULL,stderr=cm_subprocess.DEVNULL,
            creationflags=getattr(cm_subprocess,'CREATE_NEW_PROCESS_GROUP',0)|getattr(cm_subprocess,'DETACHED_PROCESS',0))
    except OSError:
        if report is not None and report.ok and restore is not None:
            try: restore(exe)
            except Exception: pass
        raise OSError('Client process could not start.') from None
    if report is None:
        return process,'',''
    if not report.ok:
        return process,report.message,''
    detail=report.message
    try:
        outcome=verdict(process.pid) if verdict is not None else None
    except Exception:
        outcome=None
    if outcome is not None and outcome.refused:
        # AIR refused the rewritten bundle; put the shipped one back.
        if restore is not None:
            try: restore(exe)
            except Exception: pass
        code=(' (exit '+str(outcome.code)+')' if outcome.code is not None else '')
        return process,'Client rejected the isolated identity'+code+'; bundle restored',''
    return process,detail,report.app_id or ''


def cm_listener_ports():
    """Passive Windows socket inspection, not a connection to a game proxy."""
    if cm_os.name!='nt': return None
    try:
        output=cm_subprocess.run(['netstat.exe','-ano','-p','tcp'],capture_output=True,
            text=True,errors='replace',timeout=5,check=True,
            creationflags=getattr(cm_subprocess,'CREATE_NO_WINDOW',0)).stdout
        found=set()
        for line in output.splitlines():
            cols=line.split()
            if len(cols)<5 or cols[0].upper()!='TCP': continue
            if cols[2] not in ('0.0.0.0:0','[::]:0'): continue
            local=cols[1].rsplit(':',1)[-1]
            if local.isdigit(): found.add(int(local))
        return found
    except (OSError,cm_subprocess.SubprocessError): return None


def open_companion_client_manager(app, native_windows, air_identity=None):
    """Optional popup. No existing account, Discord or clientless routes change.

    ``air_identity`` is ``(prepare_identity, process_verdict, restore_bundle)``
    from the bundled app, or None to keep the shared machine identity.
    """
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox
    import queue
    old=getattr(app,'_cm_window',None)
    if old is not None and old.winfo_exists(): old.deiconify(); old.lift(); return
    win=tk.Toplevel(app.root); app._cm_window=win; win.title('Habbo Companion — Client Manager')
    win.geometry('690x640'); win.minsize(600,590)
    root=CMPath(cm_os.environ.get('LOCALAPPDATA',str(CMPath.home())))/'HabboCompanion'/'ManagedClients'
    root.mkdir(parents=True,exist_ok=True)
    cfgfile=root/'preferences.json'; cfg={}
    try:
        cfg=cm_json.loads(cfgfile.read_text(encoding='utf-8'))
        if not isinstance(cfg,dict): cfg={}
    except (OSError,ValueError): pass
    client=tk.StringVar(value='Classic AIR'); server=tk.StringVar(value='hhus')
    version=tk.StringVar(); ticket=tk.StringVar(); status=tk.StringVar(value='Ready. Existing Accounts launch is unchanged.')
    update=tk.BooleanVar(value=bool(cfg.get('check_before_launch',False)))
    detect=tk.BooleanVar(value=False)
    bobba=tk.StringVar(value=str(cfg.get('bobba_exe',''))); events=queue.Queue(); busy=[False]
    isolate=tk.BooleanVar(value=bool(cfg.get('machine_id_isolation',True)))
    license_fallback=tk.BooleanVar(value=bool(cfg.get('machine_id_isolation_license_fallback',True)))
    f=ttk.Frame(win,padding=12); f.pack(fill='both',expand=True); f.columnconfigure(1,weight=1)
    def persist():
        data={'check_before_launch':update.get(),'bobba_exe':bobba.get(),
              'machine_id_isolation':isolate.get(),
              'machine_id_isolation_license_fallback':license_fallback.get()}
        try:
            tmp=cfgfile.with_suffix('.tmp'); tmp.write_text(cm_json.dumps(data),encoding='utf-8'); tmp.replace(cfgfile)
        except OSError: status.set('Could not save manager preferences.')
    def note(msg):
        status.set(msg)
        try:
            with (root/'launch.log').open('a',encoding='utf-8') as out:
                out.write(cm_datetime.datetime.now().isoformat(timespec='seconds')+' '+msg+'\n')
        except OSError: pass
    def restore_managed_identity(restore_license=False):
        """Put the selected managed client back the way it shipped."""
        if not air_identity or air_identity[2] is None or not version.get(): return
        exe=cm_executable(root/client.get()/server.get()/version.get(),client.get(),server.get())
        if exe:
            try: air_identity[2](exe,restore_license=restore_license)
            except Exception: pass
    def isolation_changed():
        persist()
        if not isolate.get():
            restore_managed_identity(True)
            note('Per-account machine ID off: clients share one machine id again.')
        else:
            note('Per-account machine ID on: each Classic AIR launch gets its own AIR id and storage folder.')
    def license_changed():
        persist()
        if not license_fallback.get(): restore_managed_identity(True)
        note('License fallback '+('on: an app-bound AIR license may be parked for a rewritten id.'
                                  if license_fallback.get()
                                  else 'off; any parked license was restored.'))
    ttk.Label(f,text='Managed game clients',font=('Segoe UI',14,'bold')).grid(row=0,column=0,columnspan=3,sticky='w',pady=(0,8))
    ttk.Label(f,text='Client').grid(row=1,column=0,sticky='w'); c=ttk.Combobox(f,textvariable=client,values=tuple(CM_CLIENTS),state='readonly'); c.grid(row=1,column=1,columnspan=2,sticky='ew')
    ttk.Label(f,text='Hotel').grid(row=2,column=0,sticky='w'); h=ttk.Combobox(f,textvariable=server,values=tuple(CM_HOTELS),state='readonly'); h.grid(row=2,column=1,columnspan=2,sticky='ew',pady=4)
    ttk.Label(f,text='Installed version').grid(row=3,column=0,sticky='w'); v=ttk.Combobox(f,textvariable=version,state='readonly'); v.grid(row=3,column=1,columnspan=2,sticky='ew')
    def refresh(*_):
        choices=cm_versions(root,client.get(),server.get()); v.configure(values=choices)
        if version.get() not in choices: version.set(choices[0] if choices else '')
    def change(*_):
        ticket.set(''); refresh()
    def work(fn, done):
        if busy[0]: return
        busy[0]=True
        for button in operations: button.state(['disabled'])
        c.state(['disabled']); h.state(['disabled']); v.state(['disabled'])
        def run():
            try: events.put(('done',fn(),done))
            except Exception as exc: events.put(('error',type(exc).__name__,None))
        cm_threading.Thread(target=run,daemon=True).start()
    def poll():
        if not win.winfo_exists(): return
        while True:
            try: typ,val,callback=events.get_nowait()
            except queue.Empty: break
            if typ=='note': note(val); continue
            busy[0]=False
            for button in operations: button.state(['!disabled'])
            c.state(['!disabled']); h.state(['!disabled']); v.state(['!disabled'])
            if typ=='error': note('Operation failed ('+val+'). Existing clients were not changed; use official/Bobba launcher if needed.')
            else: callback(val)
        if detect.get() and not busy[0] and not ticket.get() and win.focus_displayof() is not None:
            try:
                if win.focus_displayof().winfo_toplevel()==win:
                    value=win.clipboard_get(); cm_ticket(value,client.get(),server.get()); ticket.set(value)
                    detect.set(False); note('Ticket detected locally; confirm launch manually.')
            except (tk.TclError,ValueError): pass
        win.after(150,poll)
    def install():
        cl,sv=client.get(),server.get()
        if CM_CLIENTS[cl][1]=='bobba': open_bobba(); return
        if not messagebox.askyesno('Client download','Download the selected official client into a separate managed directory?',parent=win): return
        def done(ver): refresh(); version.set(ver); note('Installed and checked '+ver)
        note('Checking official version…')
        work(lambda:cm_install(root,cl,sv,lambda msg:events.put(('note',msg,None))),done)
    def paste():
        try: value=win.clipboard_get(); cm_ticket(value,client.get(),server.get()); ticket.set(value); note('Ticket format recognised; not saved.')
        except (tk.TclError,ValueError): note('Clipboard does not contain a matching ticket.')
    def guard():
        ports=cm_listener_ports()
        try: selected=int(app.gearth_port_var.get())
        except (AttributeError,ValueError,TypeError): selected=9092
        windows=native_windows()
        process=getattr(app,'_cm_process',None)
        return (ports is not None and windows is not None and not windows
                and not (ports & {9092,selected,30000,40001})
                and not getattr(app,'packet_started',False)
                and not getattr(app,'_habbo_session_connected',False)
                and not getattr(app,'_account_auto_running',False)
                and not (process is not None and process.poll() is None))
    def launch():
        cl,sv,ver=client.get(),server.get(),version.get()
        if CM_CLIENTS[cl][1]=='bobba': open_bobba(); return
        if not ver: note('Install or select a version first.'); return
        if busy[0]: return
        if cl!='Origins':
            try: cm_ticket(ticket.get(),cl,sv)
            except ValueError: note('Paste a matching fresh login ticket.'); return
        if not messagebox.askyesno('Standalone launch','This launches the game only, not Companion controls. Close active game/G-Earth sessions first. Launch?',parent=win): return
        if not guard():
            note('Existing session/proxy detected or state unknown. Use Accounts or close it first.'); return
        raw=ticket.get(); ticket.set(''); detect.set(False); check=update.get(); persist()
        def start(selected):
            # Check again on the UI thread after any slow download.
            if not guard(): note('Game/proxy state changed; launch cancelled.'); return
            try:
                process,detail,app_id=cm_launch(root/cl/sv/selected,cl,sv,raw,
                    identity=air_identity if isolate.get() else None)
                app._cm_process=process
                if app_id:
                    # Keep the overlay on this account's own AIR storage folder.
                    try:
                        app._feed_app_id=app_id
                        bind=getattr(app,'_bind_feed_to_identity',None)
                        if bind: bind()
                    except Exception: pass
                refresh(); version.set(selected)
                if process.poll() is None:
                    note('Process started (PID '+str(process.pid)+')'+(('; '+detail) if detail else '')+'; game login and Companion controls not verified.')
                else:
                    note('Client exited immediately'+(('; '+detail) if detail else '')+'; open launch.log for the last step.')
            except (OSError,ValueError): note('Client could not start; check installation.')
        if check:
            work(lambda:cm_install(root,cl,sv,lambda msg:events.put(('note',msg,None))),start)
        else: start(ver)
    def choose_bobba():
        value=filedialog.askopenfilename(parent=win,title='Select installed Bobba Launcher',filetypes=[('Windows applications','*.exe')])
        if value: bobba.set(value); persist(); note('External launcher selected.')
    def open_bobba():
        path=CMPath(bobba.get()) if bobba.get() else None
        if not path or not path.is_file() or path.suffix.lower()!='.exe':
            note('Install Bobba Launcher from its official release page, then select its executable.'); cm_webbrowser.open(CM_BOBBA); return
        if not messagebox.askyesno('Open external launcher','Open the selected third-party program? Its settings, modified clients and updates are managed separately.',parent=win): return
        if busy[0]: return
        if not guard(): note('Existing game/proxy detected or state unknown. Close it before opening the external launcher.'); return
        try: cm_subprocess.Popen([str(path)],cwd=str(path.parent),close_fds=True); note('Bobba Launcher opened; no credentials transferred.')
        except OSError: note('External launcher could not start.')
    def diagnostics():
        ready=cm_executable(root/client.get()/server.get()/version.get(),client.get(),server.get()) if version.get() else None
        ports=cm_listener_ports()
        if ports is None: note('Windows listener state unavailable.'); return
        note('Files: '+('present' if ready else 'not installed')+' | AIR proxy: '+('listener' if 30000 in ports else 'not detected')+' | Extension: '+('listener' if 9092 in ports else 'not detected')+' | Listener is not proof of game connection.')
    operations=[]
    for col,(label,fn) in enumerate((('Install / update',install),('Launch standalone',launch),('Diagnostics',diagnostics))):
        b=ttk.Button(f,text=label,command=fn); b.grid(row=4,column=col,sticky='ew',padx=2,pady=8); operations.append(b)
    ttk.Checkbutton(f,text='Check/install newest official build before standalone launch',variable=update,command=persist).grid(row=5,column=0,columnspan=3,sticky='w')
    ttk.Checkbutton(f,text='Per-account machine ID per Classic AIR launch (own AIR id, ELS and local store)',variable=isolate,command=isolation_changed).grid(row=6,column=0,columnspan=3,sticky='w')
    ttk.Checkbutton(f,text='If the client refuses that identity, park its app-bound AIR license',variable=license_fallback,command=license_changed).grid(row=7,column=0,columnspan=3,sticky='w')
    ttk.Label(f,text='Fresh ticket').grid(row=8,column=0,sticky='w',pady=6); ttk.Entry(f,textvariable=ticket,show='*').grid(row=8,column=1,sticky='ew'); ttk.Button(f,text='Paste ticket',command=paste).grid(row=8,column=2,sticky='ew')
    ttk.Checkbutton(f,text='Detect matching clipboard ticket once while this window is focused',variable=detect).grid(row=9,column=0,columnspan=3,sticky='w')
    ttk.Separator(f).grid(row=10,column=0,columnspan=3,sticky='ew',pady=10)
    ttk.Label(f,text='External Bobba Launcher (AirPlus, Bobba Client, custom SWF, tray, languages)',wraplength=620).grid(row=11,column=0,columnspan=3,sticky='w')
    ttk.Button(f,text='Choose launcher',command=choose_bobba).grid(row=12,column=0,sticky='ew',pady=5); ttk.Label(f,textvariable=bobba,wraplength=300).grid(row=12,column=1,sticky='w'); ttk.Button(f,text='Open Bobba',command=open_bobba).grid(row=12,column=2,sticky='ew')
    ttk.Button(f,text='Open existing G-Earth controls',command=lambda:(win.withdraw(),app._ui_show_page('packet'))).grid(row=13,column=0,columnspan=2,sticky='w',pady=4)
    ttk.Button(f,text='Open client folder',command=lambda:cm_os.startfile(str(root))).grid(row=13,column=2,sticky='ew')
    ttk.Label(f,textvariable=status,wraplength=620).grid(row=14,column=0,columnspan=3,sticky='ew',pady=10)
    c.bind('<<ComboboxSelected>>',change); h.bind('<<ComboboxSelected>>',change); refresh(); win.after(150,poll)
    def close():
        if busy[0]: note('An operation is running; close after it finishes.'); return
        ticket.set(''); win.destroy()
    win.protocol('WM_DELETE_WINDOW',close)
