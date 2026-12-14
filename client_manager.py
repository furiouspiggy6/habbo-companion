"""Optional managed clients. Existing Companion launch routes remain independent."""
from __future__ import annotations

import datetime as cm_datetime
import hashlib as cm_hashlib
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
CM_AIR = ('Classic AIR','AirPlus','Bobba Client')
CM_LANG = {
    'English':{},
    'Español':{'Managed game clients':'Clientes de juego','Client':'Cliente','Hotel':'Hotel','Installed version':'Versión instalada','Install / update':'Instalar / actualizar','Launch standalone':'Iniciar independiente','Diagnostics':'Diagnóstico','Fresh ticket':'Ticket nuevo','Paste ticket':'Pegar ticket','Choose launcher':'Elegir lanzador','Open Bobba':'Abrir Bobba','Open existing G-Earth controls':'Abrir controles de G-Earth','Open client folder':'Abrir carpeta','Import complete ZIP':'Importar ZIP completo','Repair from original ZIP':'Reparar desde ZIP original','Publisher downloads':'Descargas del editor','Back up stock SWF':'Guardar SWF original','Restore stock SWF':'Restaurar SWF original','Start existing G-Earth':'Iniciar G-Earth','Launch delay (seconds)':'Espera (segundos)','Cancel launch':'Cancelar inicio','Minimize manager to tray':'Minimizar a bandeja','Open launch log folder':'Abrir registros','Language':'Idioma','Check/install newest official build before standalone launch':'Buscar actualización oficial antes de iniciar','Detect matching clipboard ticket once while this window is focused':'Detectar ticket del portapapeles una vez','External Bobba Launcher (optional fallback)':'Lanzador Bobba externo (opcional)'},
    'Deutsch':{'Managed game clients':'Verwaltete Spielclients','Client':'Client','Hotel':'Hotel','Installed version':'Installierte Version','Install / update':'Installieren / aktualisieren','Launch standalone':'Eigenständig starten','Diagnostics':'Diagnose','Fresh ticket':'Neues Ticket','Paste ticket':'Ticket einfügen','Choose launcher':'Launcher wählen','Open Bobba':'Bobba öffnen','Open existing G-Earth controls':'G-Earth-Steuerung öffnen','Open client folder':'Clientordner öffnen','Import complete ZIP':'Komplette ZIP importieren','Repair from original ZIP':'Original-ZIP wiederherstellen','Publisher downloads':'Anbieter-Downloads','Back up stock SWF':'Original-SWF sichern','Restore stock SWF':'Original-SWF wiederherstellen','Start existing G-Earth':'G-Earth starten','Launch delay (seconds)':'Startverzögerung (Sek.)','Cancel launch':'Start abbrechen','Minimize manager to tray':'In Infobereich minimieren','Open launch log folder':'Protokollordner öffnen','Language':'Sprache','Check/install newest official build before standalone launch':'Vor Start nach offiziellen Updates suchen','Detect matching clipboard ticket once while this window is focused':'Ticket einmal aus Zwischenablage erkennen','External Bobba Launcher (optional fallback)':'Externer Bobba-Launcher (optional)'}
}
CM_SOURCES = {'AirPlus':'https://github.com/LilithRainbows/HabboAirPlus/releases',
              'Bobba Client':'https://github.com/Bobba-Packet/bobba-client/releases'}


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
        raise ValueError('Import a complete publisher-provided AIR bundle for this client.')
    if platform=='origins' and server not in ('hhus','hhes','hhbr'):
        raise ValueError('Origins supports COM, ES and BR.')
    host = {'origins':{'hhus':'origins.habbo.com','hhes':'origins.habbo.es','hhbr':'origins.habbo.com.br'}.get(server),
            'x':'www.habbox.game'}.get(platform)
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
    if client in CM_AIR:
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
    if not cm_runtime_status(dest,client,server):
        report('Already installed: '+version); return version
    if dest.exists():
        raise ValueError('Incomplete version exists. Move its directory aside before reinstalling.')
    with cm_tempfile.TemporaryDirectory(prefix='.staging-',dir=base) as tmp:
        tmp=CMPath(tmp); archive=tmp/'download.zip'; payload=tmp/'payload'; payload.mkdir()
        report('Downloading '+version); size=0; last=0
        with cm_open(url) as src,archive.open('wb') as dst:
            while True:
                data=src.read(1024*1024)
                if not data: break
                size+=len(data)
                if size>CM_LIMIT: raise ValueError('Package exceeds size limit.')
                dst.write(data)
                if size-last>=16*1024*1024:
                    report('Downloaded '+str(size//(1024*1024))+' MiB'); last=size
        report('Checking and extracting package'); cm_extract(archive,payload)
        if cm_runtime_status(payload,client,server):
            raise ValueError('Package is not a complete runnable client/runtime; import a complete publisher bundle.')
        payload.rename(dest)
    report('Installed '+version); return version



def cm_file_digest(path):
    h=cm_hashlib.sha256()
    with CMPath(path).open('rb') as source:
        for block in iter(lambda:source.read(1024*1024),b''):
            h.update(block)
    return h.hexdigest()


def cm_import_bundle(root, client, server, archive, report):
    """Import a complete, user-selected publisher bundle; no runtime rewriting."""
    if client not in CM_CLIENTS or server not in CM_HOTELS:
        raise ValueError('Unsupported client or hotel.')
    archive=CMPath(archive)
    if archive.stat().st_size>CM_LIMIT:
        raise ValueError('Archive too large.')
    base=CMPath(root)/client/server; base.mkdir(parents=True,exist_ok=True)
    ver='local-'+cm_file_digest(archive)[:16]; dest=base/ver
    if not cm_runtime_status(dest,client,server):
        return ver
    if dest.exists():
        raise ValueError('Incomplete imported version exists.')
    with cm_tempfile.TemporaryDirectory(prefix='.staging-',dir=base) as tmp:
        payload=CMPath(tmp)/'payload'; payload.mkdir()
        report('Verifying and importing local package'); cm_extract(archive,payload)
        # Some publishers package the entire distribution in one outer folder.
        candidates=[payload]+[p for p in payload.iterdir() if p.is_dir()]
        valid=[p for p in candidates if not cm_runtime_status(p,client,server)]
        if len(valid)!=1:
            raise ValueError('Package must contain one complete runnable client.')
        valid[0].rename(dest)
    report('Imported '+ver); return ver


def cm_runtime_status(directory,client,server):
    p=CMPath(directory); exe=cm_executable(p,client,server)
    missing=[]
    if not exe: missing.append('executable/client payload')
    if client in CM_AIR:
        for name in ('HabboAir.swf','META-INF/AIR/application.xml','Adobe AIR'):
            if not (p/name).exists(): missing.append(name)
    return missing


def cm_repair_bundle(root,client,server,archive,report):
    """Create a separate recovery build from original publisher files."""
    if client not in CM_CLIENTS or server not in CM_HOTELS:
        raise ValueError('Unsupported client or hotel.')
    archive=CMPath(archive)
    if archive.stat().st_size>CM_LIMIT: raise ValueError('Archive too large.')
    base=CMPath(root)/client/server; base.mkdir(parents=True,exist_ok=True)
    with cm_tempfile.TemporaryDirectory(prefix='.repair-',dir=base) as tmp:
        payload=CMPath(tmp)/'payload'; payload.mkdir()
        report('Extracting original recovery bundle'); cm_extract(archive,payload)
        candidates=[payload]+[p for p in payload.iterdir() if p.is_dir()]
        valid=[p for p in candidates if not cm_runtime_status(p,client,server)]
        if len(valid)!=1: raise ValueError('Recovery archive must contain one complete client/runtime.')
        version='repair-'+cm_datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f')
        valid[0].rename(base/version)
    report('Recovery version installed; previous files retained.'); return version


def cm_copy_atomic(source,dest):
    source,dest=CMPath(source),CMPath(dest)
    with cm_tempfile.NamedTemporaryFile(dir=dest.parent,delete=False) as out:
        temp=CMPath(out.name)
    try:
        cm_shutil.copyfile(source,temp); temp.replace(dest)
    finally:
        temp.unlink(missing_ok=True)


def cm_swf_valid(path):
    path=CMPath(path)
    if not path.is_file() or not 8<=path.stat().st_size<=256*1024**2:
        return False
    with path.open('rb') as f: return f.read(3) in (b'FWS',b'CWS',b'ZWS')


def cm_restore_stock(directory):
    """Restore a previously backed-up stock file without modifying app identity."""
    p=CMPath(directory); backup=p/'HabboAir.companion-stock.swf'; target=p/'HabboAir.swf'
    if not cm_swf_valid(backup): raise ValueError('No valid stock SWF backup.')
    cm_copy_atomic(backup,target)


def cm_backup_stock(directory):
    p=CMPath(directory); stock=p/'HabboAir.swf'; backup=p/'HabboAir.companion-stock.swf'
    if not cm_swf_valid(stock): raise ValueError('Invalid stock SWF.')
    if not backup.exists(): cm_copy_atomic(stock,backup)
    if not cm_swf_valid(backup): raise ValueError('Invalid backup.')
    return backup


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


def cm_launch(directory, client, server, ticket=None):
    if cm_os.name!='nt': raise OSError('Game launch requires Windows.')
    exe=cm_executable(directory,client,server)
    if not exe: raise ValueError('Selected version is missing required files.')
    args=[str(exe)]
    if client!='Origins':
        sid,secret=cm_ticket(ticket or '',client,server)
        args+=['-server',sid,'-ticket',secret]
    try:
        return cm_subprocess.Popen(args,cwd=str(exe.parent),close_fds=True,
            stdout=cm_subprocess.DEVNULL,stderr=cm_subprocess.DEVNULL,
            creationflags=getattr(cm_subprocess,'CREATE_NEW_PROCESS_GROUP',0)|getattr(cm_subprocess,'DETACHED_PROCESS',0))
    except OSError:
        raise OSError('Client process could not start.') from None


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


def open_companion_client_manager(app, native_windows):
    """Optional popup. No existing account, Discord or clientless routes change."""
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox
    import queue
    old=getattr(app,'_cm_window',None)
    if old is not None and old.winfo_exists(): old.deiconify(); old.lift(); return
    win=tk.Toplevel(app.root); app._cm_window=win; win.title('Habbo Companion — Client Manager')
    win.geometry('760x750'); win.minsize(690,660)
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
    countdown=tk.StringVar(value=str(cfg.get('countdown',0)))
    lang=tk.StringVar(value=cfg.get('language','English') if cfg.get('language','English') in CM_LANG else 'English')
    pending=[None]; remaining=[0]; tray_events=queue.Queue(); tray=[None]
    bobba=tk.StringVar(value=str(cfg.get('bobba_exe',''))); events=queue.Queue(); busy=[False]
    f=ttk.Frame(win,padding=12); f.pack(fill='both',expand=True); f.columnconfigure(1,weight=1)
    def persist():
        data={'check_before_launch':update.get(),'bobba_exe':bobba.get(),
              'countdown':int(countdown.get()) if countdown.get() in ('0','3','5','10') else 0,
              'language':lang.get()}
        try:
            tmp=cfgfile.with_suffix('.tmp'); tmp.write_text(cm_json.dumps(data),encoding='utf-8'); tmp.replace(cfgfile)
        except OSError: status.set('Could not save manager preferences.')
    def note(msg):
        status.set(msg)
        try:
            with (root/'launch.log').open('a',encoding='utf-8') as out:
                out.write(cm_datetime.datetime.now().isoformat(timespec='seconds')+' '+msg+'\n')
        except OSError: pass
    ttk.Label(f,text='Managed game clients',font=('Segoe UI',14,'bold')).grid(row=0,column=0,columnspan=3,sticky='w',pady=(0,8))
    ttk.Label(f,text='Client').grid(row=1,column=0,sticky='w'); c=ttk.Combobox(f,textvariable=client,values=tuple(CM_CLIENTS),state='readonly'); c.grid(row=1,column=1,columnspan=2,sticky='ew')
    ttk.Label(f,text='Hotel').grid(row=2,column=0,sticky='w'); h=ttk.Combobox(f,textvariable=server,values=tuple(CM_HOTELS),state='readonly'); h.grid(row=2,column=1,columnspan=2,sticky='ew',pady=4)
    ttk.Label(f,text='Installed version').grid(row=3,column=0,sticky='w'); v=ttk.Combobox(f,textvariable=version,state='readonly'); v.grid(row=3,column=1,columnspan=2,sticky='ew')
    def refresh(*_):
        choices=cm_versions(root,client.get(),server.get()); v.configure(values=choices)
        if version.get() not in choices: version.set(choices[0] if choices else '')
    def change(*_):
        pending[0]=None; ticket.set(''); refresh()
    def work(fn, done):
        if busy[0] or pending[0] is not None: return
        busy[0]=True
        for button in operations: button.state(['disabled'])
        c.state(['disabled']); h.state(['disabled']); v.state(['disabled'])
        def run():
            try: events.put(('done',fn(),done))
            except Exception as exc: events.put(('error',type(exc).__name__,None))
        cm_threading.Thread(target=run,daemon=True).start()
    def poll():
        if not win.winfo_exists(): return
        while not tray_events.empty():
            command=tray_events.get_nowait()
            if command=='show': win.deiconify(); win.lift()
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
        if CM_CLIENTS[cl][1]=='bobba': import_bundle(); return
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
        if not ver: note('Install or select a version first.'); return
        if cm_runtime_status(root/cl/sv/ver,cl,sv):
            note('Client/runtime incomplete. Import or repair using a complete original bundle.'); return
        if busy[0] or pending[0] is not None: return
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
                if cm_runtime_status(root/cl/sv/selected,cl,sv):
                    note('Selected client/runtime is incomplete. Launch cancelled.'); return
                process=cm_launch(root/cl/sv/selected,cl,sv,raw)
                app._cm_process=process
                refresh(); version.set(selected); note('Process started (PID '+str(process.pid)+'); game login and Companion controls not verified.')
            except (OSError,ValueError): note('Client could not start; check installation.')
        def begin(selected):
            seconds=int(countdown.get()) if countdown.get() in ('0','3','5','10') else 0
            if seconds==0: start(selected); return
            remaining[0]=seconds; pending[0]=lambda:start(selected)
            def tick():
                if pending[0] is None: return
                if remaining[0]==0:
                    callback=pending[0]; pending[0]=None; callback(); return
                note('Launching in '+str(remaining[0])+' seconds…'); remaining[0]-=1
                win.after(1000,tick)
            tick()
        if check and CM_CLIENTS[cl][1]!='bobba' and not ver.startswith(('local-','repair-')):
            work(lambda:cm_install(root,cl,sv,lambda msg:events.put(('note',msg,None))),begin)
        else: begin(ver)
    def choose_bobba():
        value=filedialog.askopenfilename(parent=win,title='Select installed Bobba Launcher',filetypes=[('Windows applications','*.exe')])
        if value: bobba.set(value); persist(); note('External launcher selected.')
    def open_bobba():
        path=CMPath(bobba.get()) if bobba.get() else None
        if not path or not path.is_file() or path.suffix.lower()!='.exe':
            note('Install Bobba Launcher from its official release page, then select its executable.'); cm_webbrowser.open(CM_BOBBA); return
        if not messagebox.askyesno('Open external launcher','Open the selected third-party program? Its settings, modified clients and updates are managed separately.',parent=win): return
        if busy[0] or pending[0] is not None: return
        if not guard(): note('Existing game/proxy detected or state unknown. Close it before opening the external launcher.'); return
        try: cm_subprocess.Popen([str(path)],cwd=str(path.parent),close_fds=True); note('Bobba Launcher opened; no credentials transferred.')
        except OSError: note('External launcher could not start.')

    def cancel_countdown():
        if pending[0] is not None:
            pending[0]=None; note('Launch cancelled; ticket discarded.')
    def import_bundle(repair=False):
        if busy[0] or pending[0] is not None: return
        cl,sv=client.get(),server.get()
        path=filedialog.askopenfilename(parent=win,title='Select original complete client ZIP',filetypes=[('ZIP packages','*.zip')])
        if not path: return
        if not messagebox.askyesno('Trust local package','Import only an original bundle you obtained from a trusted publisher. Companion will not rewrite its identity or licence. Continue?',parent=win): return
        fn=cm_repair_bundle if repair else cm_import_bundle
        def done(ver): refresh(); version.set(ver); note('Ready: '+ver)
        work(lambda:fn(root,cl,sv,path,lambda msg:events.put(('note',msg,None))),done)
    def show_source():
        cm_webbrowser.open(CM_SOURCES.get(client.get(),'https://'+CM_HOTELS[server.get()]))
    def stock_action(restore=False):
        if busy[0] or pending[0] is not None or not guard():
            note('Close game and proxy sessions first.'); return
        cl,sv,ver=client.get(),server.get(),version.get()
        if cl not in CM_AIR or not ver: note('Select an installed AIR version.'); return
        p=root/cl/sv/ver
        try:
            if restore: cm_restore_stock(p); note('Original SWF restored.')
            else: cm_backup_stock(p); note('Original SWF backed up.')
        except (OSError,ValueError): note('No valid SWF or backup available.')
    def engine_start():
        if busy[0] or pending[0] is not None: return
        if not messagebox.askyesno('Start G-Earth','Start the existing Companion engine without launching a game? Use Accounts for intercepted gameplay.',parent=win): return
        if not guard(): note('An existing session or listener was detected. Use existing G-Earth controls.'); return
        try:
            result=app._start_gearth_direct()
            note('Engine startup requested. Check existing Connection page for readiness.' if result else 'Engine not started. Check Connection page.')
        except (AttributeError,OSError,ValueError): note('Use existing Connection page to start G-Earth.')
    def import_swf():
        if busy[0] or pending[0] is not None: return
        path=filedialog.askopenfilename(parent=win,title='Archive a local development SWF',filetypes=[('SWF file','*.swf')])
        if not path: return
        def archive_swf():
            source=CMPath(path)
            if not cm_swf_valid(source): raise ValueError('Invalid SWF.')
            folder=root/'SWF Library'; folder.mkdir(exist_ok=True)
            target=folder/(cm_file_digest(source)[:24]+'.swf')
            if not target.exists(): cm_copy_atomic(source,target)
            return target.name
        work(archive_swf,lambda name:note('SWF archived for local development: '+name+'; live client unchanged.'))
    def minimize_tray():
        if busy[0] or pending[0] is not None: return
        try:
            import pystray
            from PIL import Image, ImageDraw
        except ImportError:
            note('Optional tray support needs pystray and Pillow in this Python installation.'); return
        if tray[0] is None:
            img=Image.new('RGB',(64,64),'#245080'); draw=ImageDraw.Draw(img)
            draw.rectangle((14,12,23,52),fill='white'); draw.rectangle((41,12,50,52),fill='white'); draw.rectangle((23,28,41,36),fill='white')
            icon=pystray.Icon('HabboCompanionManager',img,'Habbo Companion Client Manager',
                menu=pystray.Menu(pystray.MenuItem('Open Client Manager',lambda *_:tray_events.put('show'),default=True)))
            tray[0]=icon
            try: icon.run_detached()
            except Exception: tray[0]=None; note('System tray unavailable.'); return
        win.withdraw()
    def diagnostics():
        ready=cm_executable(root/client.get()/server.get()/version.get(),client.get(),server.get()) if version.get() else None
        ports=cm_listener_ports()
        if ports is None: note('Windows listener state unavailable.'); return
        missing=cm_runtime_status(root/client.get()/server.get()/version.get(),client.get(),server.get()) if version.get() else ['select a version']
        process=getattr(app,'_cm_process',None)
        note('Health: '+(', '.join(missing) if missing else 'required paths present')+' | Process: '+('running' if process is not None and process.poll() is None else 'not tracked')+' | AIR proxy: '+('listener' if 30000 in ports else 'not detected')+' | Extension: '+('listener' if 9092 in ports else 'not detected')+' | Listener is not proof of game connection.')
    operations=[]
    for col,(label,fn) in enumerate((('Install / update',install),('Launch standalone',launch),('Diagnostics',diagnostics))):
        b=ttk.Button(f,text=label,command=fn); b.grid(row=4,column=col,sticky='ew',padx=2,pady=8); operations.append(b)
    ttk.Checkbutton(f,text='Check/install newest official build before standalone launch',variable=update,command=persist).grid(row=5,column=0,columnspan=3,sticky='w')
    ttk.Label(f,text='Fresh ticket').grid(row=6,column=0,sticky='w',pady=6); ttk.Entry(f,textvariable=ticket,show='*').grid(row=6,column=1,sticky='ew'); ttk.Button(f,text='Paste ticket',command=paste).grid(row=6,column=2,sticky='ew')
    ttk.Checkbutton(f,text='Detect matching clipboard ticket once while this window is focused',variable=detect).grid(row=7,column=0,columnspan=3,sticky='w')
    ttk.Separator(f).grid(row=8,column=0,columnspan=3,sticky='ew',pady=10)
    ttk.Label(f,text='External Bobba Launcher (optional fallback)',wraplength=620).grid(row=9,column=0,columnspan=3,sticky='w')
    ttk.Button(f,text='Choose launcher',command=choose_bobba).grid(row=10,column=0,sticky='ew',pady=5); ttk.Label(f,textvariable=bobba,wraplength=300).grid(row=10,column=1,sticky='w'); ttk.Button(f,text='Open Bobba',command=open_bobba).grid(row=10,column=2,sticky='ew')
    ttk.Button(f,text='Open existing G-Earth controls',command=lambda:(win.withdraw(),app._ui_show_page('packet'))).grid(row=11,column=0,columnspan=2,sticky='w',pady=4)
    ttk.Button(f,text='Open client folder',command=lambda:cm_os.startfile(str(root))).grid(row=11,column=2,sticky='ew')
    ttk.Button(f,text='Import complete ZIP',command=import_bundle).grid(row=12,column=0,sticky='ew',pady=4)
    ttk.Button(f,text='Repair from original ZIP',command=lambda:import_bundle(True)).grid(row=12,column=1,sticky='ew',pady=4)
    ttk.Button(f,text='Publisher downloads',command=show_source).grid(row=12,column=2,sticky='ew',pady=4)
    ttk.Button(f,text='Back up stock SWF',command=stock_action).grid(row=13,column=0,sticky='ew',pady=4)
    ttk.Button(f,text='Restore stock SWF',command=lambda:stock_action(True)).grid(row=13,column=1,sticky='ew',pady=4)
    ttk.Button(f,text='Start existing G-Earth',command=engine_start).grid(row=13,column=2,sticky='ew',pady=4)
    ttk.Label(f,text='Launch delay (seconds)').grid(row=14,column=0,sticky='w')
    delay=ttk.Combobox(f,textvariable=countdown,values=('0','3','5','10'),state='readonly',width=6)
    delay.grid(row=14,column=1,sticky='w'); delay.bind('<<ComboboxSelected>>',lambda _:persist())
    ttk.Button(f,text='Cancel launch',command=cancel_countdown).grid(row=14,column=2,sticky='ew')
    ttk.Button(f,text='Minimize manager to tray',command=minimize_tray).grid(row=15,column=0,sticky='ew',pady=4)
    ttk.Button(f,text='Archive development SWF',command=import_swf).grid(row=15,column=1,sticky='ew',pady=4)
    ttk.Button(f,text='Open launch log folder',command=lambda:cm_os.startfile(str(root))).grid(row=15,column=2,sticky='ew')
    ttk.Label(f,text='Language').grid(row=16,column=0,sticky='w')
    language=ttk.Combobox(f,textvariable=lang,values=tuple(CM_LANG),state='readonly')
    language.grid(row=16,column=1,sticky='ew')
    ttk.Label(f,textvariable=status,wraplength=680).grid(row=17,column=0,columnspan=3,sticky='ew',pady=10)
    translated={widget:widget.cget('text') for widget in f.winfo_children()
                if isinstance(widget,(ttk.Label,ttk.Button,ttk.Checkbutton)) and widget.cget('text')}
    def translate(*_):
        words=CM_LANG.get(lang.get(),{})
        for widget,original in translated.items(): widget.configure(text=words.get(original,original))
        persist()
    language.bind('<<ComboboxSelected>>',translate); translate()
    c.bind('<<ComboboxSelected>>',change); h.bind('<<ComboboxSelected>>',change); refresh(); win.after(150,poll)
    def close():
        if busy[0]: note('An operation is running; close after it finishes.'); return
        pending[0]=None; ticket.set('')
        if tray[0] is not None:
            try: tray[0].stop()
            except Exception: pass
        win.destroy()
    win.protocol('WM_DELETE_WINDOW',close)
