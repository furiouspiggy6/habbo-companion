"""Windows-only offline smoke for the new popup; no actual process or network."""
import os
from pathlib import Path
import sys
import tempfile
import tkinter as tk
from tkinter import ttk
from types import SimpleNamespace

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from client_manager import open_companion_client_manager

with tempfile.TemporaryDirectory() as tmp:
    os.environ['LOCALAPPDATA']=tmp
    root=tk.Tk()
    root.withdraw()
    app=SimpleNamespace(root=root)
    open_companion_client_manager(app,lambda:[])
    root.update()
    popup=app._cm_window
    frame=popup.winfo_children()[0]
    widgets=frame.winfo_children()
    labels={str(w.cget('text')) for w in widgets if isinstance(w,(ttk.Button,ttk.Label))}
    for required in ('Import complete ZIP','Repair from original ZIP','Restore stock SWF','Start existing G-Earth','Cancel launch'):
        assert required in labels, required
    combos=[w for w in widgets if isinstance(w,ttk.Combobox)]
    language=next(w for w in combos if 'Deutsch' in w.cget('values'))
    language.set('Deutsch'); language.event_generate('<<ComboboxSelected>>')
    root.update()
    assert any(isinstance(w,ttk.Button) and w.cget('text')=='Diagnose' for w in widgets)
    open_companion_client_manager(app,lambda:[])
    assert app._cm_window==popup
    root.tk.eval(popup.protocol('WM_DELETE_WINDOW'))
    root.update()
    assert not popup.winfo_exists()
    root.destroy()
print('Client Manager popup construction, localization and close: PASS')
