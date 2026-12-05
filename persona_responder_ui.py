# -*- coding: utf-8 -*-
"""Tkinter integration for the opt-in Companion AI responder.

Used as a mixin so that the large legacy app keeps its existing features.
"""
from __future__ import annotations

from pathlib import Path
import queue
import threading
import time
import tkinter as tk
from tkinter import ttk, filedialog

from persona_responder import (
    PersonaResponder, chat_expression_from_template, generate_persona_reply,
    list_style_usernames, matching_style_usernames, clamp_reply_interval,
    selected_usernames, current_room_player_names,
    ROOM_FALLBACK_PRESENCE_SECONDS, generate_gpt4chan_preview,
    generate_local_group_preview, local_group_style_profile, local_group_style_description,
    classify_safety_review, LOCAL_GROUP_GATE_MODEL, LOCAL_GROUP_REPLY_MODEL,
    OllamaTransportError,
)


class PersonaResponderMixin:
    def _responder_setup(self):
        legacy=Path(__file__).resolve().parent/'chat_logs'/'users'
        default_logs=legacy if legacy.is_dir() else self._responder_app_dir/'persona_logs'/'users'
        chosen=str(self.config.get('responder_log_dir','')).strip()
        self._responder_default_logs=default_logs
        self.responder=PersonaResponder(chosen or default_logs)
        self.responder.reply_cooldown_seconds=clamp_reply_interval(
            self.config.get('responder_reply_interval',10))
        # Always save fresh messages in Companion's own per-user archive,
        # even if the user browses a different historical style source.
        self.responder.archive_dir=self._responder_app_dir/'persona_logs'/'users'
        self.responder.persona=str(self.config.get('responder_persona','Mario35'))
        self.responder.auto_rotate=False  # One selected persona only.
        # Independent, default-on background archive: older versions kept
        # responder_capture=False and accidentally disabled it in custom mode.
        self.responder.save_history=True  # Always archive public chat, even with AI OFF.
        self.responder.style_mode=str(self.config.get('responder_style_mode','Custom personality'))
        self.responder.personality=str(self.config.get(
            'responder_personality',self.responder.personality))
        self.responder.tone=str(self.config.get('responder_tone','Casual'))
        self.responder.humour=int(self.config.get('responder_humour',2))
        self.responder.responsiveness=str(
            self.config.get('responder_responsiveness','Natural'))
        previous_target=str(self.config.get('responder_target','')).strip()
        self.responder.selected_users=str(
            self.config.get('responder_targets','') or previous_target)
        current_mode=str(self.config.get('responder_target_mode','Everyone'))
        if current_mode not in ('Everyone','Selected users'):
            # Old First active speaker has no equivalent checkbox: keep
            # targeting restricted, never silently broaden to Everyone.
            current_mode='Selected users'
        # On upgrade, preserve an older single-user target instead of silently
        # switching a previously targeted bot to Everyone.
        if previous_target and not self.config.get('responder_targets'):
            current_mode='Selected users'
        self.responder.target_mode=current_mode
        self.responder.fixed_target=''
        self.responder_enabled_var=tk.BooleanVar(value=False)
        # There is no separate send toggle: enabling the AI means sending via
        # the existing G-Earth game session when one is connected.
        self.responder_send_var=tk.BooleanVar(value=False)
        self.responder_everyone_var=tk.BooleanVar(
            value=self.responder.target_mode=='Everyone')
        self._responder_target_checkboxes={}
        self._responder_last_room_refresh=0.0
        self.responder_reply_interval_var=tk.DoubleVar(
            value=self.responder.reply_cooldown_seconds)
        self.responder_reply_interval_text=tk.StringVar(
            value=self._responder_reply_speed_label(
                self.responder.reply_cooldown_seconds))
        self.responder_rotation_var=tk.BooleanVar(value=self.responder.auto_rotate)
        self.responder_capture_var=tk.BooleanVar(value=self.responder.save_history)
        self.responder_log_saving_var=tk.StringVar(value='')
        self.responder_persona_var=tk.StringVar(value=self.responder.persona)
        self.responder_style_mode_var=tk.StringVar(value=self.responder.style_mode)
        self.responder_style_search_var=tk.StringVar(
            value=self.responder.persona if self.responder.style_mode=='Chat-log style' else '')
        self.responder_style_status_var=tk.StringVar(
            value='Using your custom personality.')
        self._responder_style_users=[]
        self._responder_style_matches=[]
        self._responder_style_sources={}
        self.responder_personality_text=self.responder.personality
        self.responder_tone_var=tk.StringVar(value=self.responder.tone)
        self.responder_humour_var=tk.StringVar(value=str(self.responder.humour))
        self.responder_responsiveness_var=tk.StringVar(
            value=self.responder.responsiveness)
        self.responder_target_mode_var=tk.StringVar(value=self.responder.target_mode)
        self.responder_target_var=tk.StringVar(value=self.responder.selected_users)
        self.responder_target_search_var=tk.StringVar(value='')
        self.responder_room_status_var=tk.StringVar(value='Search detected room players.')
        self._responder_room_names=[]
        self._responder_target_matches=[]
        self._responder_room_speakers={}
        self._responder_room_roster_seen_at={}
        self.responder_log_dir_var=tk.StringVar(value=str(self.responder.log_dir))
        self.responder_model_var=tk.StringVar(value=str(
            self.config.get('responder_model','gpt-5-mini')))
        self.responder_gpt4chan_var=tk.BooleanVar(
            value=False)  # Retired preview; never restore a legacy enabled flag.
        self.responder_test_user_var=tk.StringVar(value='TestUser')
        self.responder_test_message_var=tk.StringVar(value='hey, what are you up to?')
        self.responder_status_var=tk.StringVar(
            value='OFF. Choose a personality or search your saved chat logs.')
        self._multi_persona_rows={}
        self._multi_persona_runs={}
        self._multi_persona_connecting={}
        self._multi_persona_room=tk.StringVar(value=str(self.config.get('ai_start_room') or self.config.get('clientless_last_room_id') or ''))
        self._multi_persona_results=queue.Queue()
        self._multi_persona_busy=set()
        self._multi_persona_epoch=0
        self._multi_persona_last_room_send={}
        self._multi_persona_notice=tk.BooleanVar(value=False)
        self._multi_persona_backend=tk.StringVar(value='Local Group AI')
        self._multi_persona_status=tk.StringVar(value='OFF — select a saved account and click Connect.')
        self._responder_results=queue.Queue()
        self._responder_generation=0
        self._responder_chat_template=None
        self._responder_outgoing_seen=False
        self._responder_capture_diagnostics=set()
        self._responder_last_draft=None
        self._responder_test_running=False
        self._local_group_running=False
        self._local_group_live_enabled=False
        self._local_group_live_var=tk.BooleanVar(value=False)
        self._local_group_motto_var=tk.BooleanVar(value=False)
        participation=self.config.get('local_group_participation','Talkative')
        self._local_group_participation=tk.StringVar(value=participation if participation in
            ('Quiet','Balanced','Talkative') else 'Talkative')
        self._local_group_style_mode=tk.StringVar(value='Default Luna')
        self._local_group_style_user=tk.StringVar(value='')
        self._local_group_style_authorized=tk.BooleanVar(value=False)
        self._local_group_custom_style=tk.StringVar(value='')
        self._local_group_style_status=tk.StringVar(value='Default Luna personality.')
        saved_style=self.config.get('local_group_style_profile',{})
        self._local_group_style_profile={}
        if isinstance(saved_style,dict):
            for key in ('sample_count','average_chars','lowercase_percent',
                        'questions_percent','laughter_percent','slang_percent',
                        'terminal_punctuation_percent'):
                value=saved_style.get(key)
                if type(value) is int and 0<=value<=400:
                    self._local_group_style_profile[key]=value
        self._local_group_applied_custom_style=str(
            self.config.get('local_group_custom_style','') or '')[:400]
        if self._local_group_applied_custom_style:
            self._local_group_style_mode.set('Custom personality')
            self._local_group_custom_style.set(self._local_group_applied_custom_style)
            self._local_group_style_status.set('Saved custom personality restored.')
        elif self._local_group_style_profile.get('sample_count'):
            self._local_group_style_mode.set('Saved chat-log style')
            self._local_group_style_status.set('Saved style profile restored. '+
                local_group_style_description(self._local_group_style_profile))
        self._local_group_style_sources={}
        self._local_group_epoch=0
        self._local_group_context=[]
        self._local_group_recent_sends=[]
        self._local_group_pending=False
        self._local_group_last_attempt=0.0
        self._local_group_results=queue.Queue()
        self._local_group_status=tk.StringVar(value='Ready to test.')
        self._safety_review_enabled=False
        self._safety_review_var=tk.BooleanVar(value=False)
        self._safety_review_status=tk.StringVar(value='Off. Local review only.')
        self._safety_review_filter=tk.StringVar(value='')
        self._safety_review_epoch=0
        self._safety_review_pending=[]
        self._safety_review_context=[]
        self._safety_review_flags=[]
        self._safety_review_visible=[]
        self._safety_review_seen=set()
        self._safety_review_running=False
        self._safety_review_last=0.0
        self._safety_review_results=queue.Queue()
        self._responder_advanced_open=False
        self._responder_scheduled_send=None
        self._responder_instruction_rows=[]
        self._responder_instruction_display=()
        self.responder_instruction_status_var=tk.StringVar(
            value='No temporary instructions active.')

    def _make_responder_panel(self,parent):
        """Persona-first controls: choose identity, speed and live room audience."""
        p=self._responder_palette
        frame=ttk.Frame(parent,style='Panel.TFrame',padding=(18,16))
        frame.pack(fill='x')

        tk.Label(frame,text='AI RESPONDER',font=('Segoe UI Semibold',18),
                 bg=p['background'],fg=p['text']).pack(anchor='w')
        ttk.Label(frame,text='Choose the accounts and personas you want to run.',
                  style='Panel.TLabel').pack(anchor='w',pady=(3,8))
        main=frame
        self._make_multi_persona_panel(main)
        top_actions=ttk.Frame(main,style='Panel.TFrame')
        top_actions.pack(fill='x',pady=(0,5))
        ttk.Button(top_actions,text='Open chat logs',command=self._ui_open_chat_logs).pack(side='left')
        ttk.Button(top_actions,text='Stop all AI',command=self._responder_stop_all).pack(side='left',padx=6)
        ttk.Label(main,textvariable=self.responder_log_saving_var,
                  style='Panel.TLabel',wraplength=650).pack(anchor='w',pady=(3,7))
        ttk.Label(main,textvariable=self.responder_status_var,
                  style='Panel.TLabel',wraplength=650).pack(anchor='w',pady=(0,4))
        toggle=ttk.Button(main,text='Show advanced AI settings')
        toggle.pack(anchor='w',pady=(3,5))
        frame=ttk.Frame(main,style='Panel.TFrame')
        self._responder_legacy_frame=frame
        def toggle_legacy():
            if frame.winfo_manager():
                frame.pack_forget()
                toggle.configure(text='Show advanced AI settings')
            else:
                frame.pack(fill='x',after=toggle)
                toggle.configure(text='Hide advanced AI settings')
        toggle.configure(command=toggle_legacy)
        self._responder_legacy_toggle=toggle
        style_row=ttk.Frame(frame,style='Panel.TFrame')
        style_row.pack(fill='x',pady=(0,6))
        ttk.Label(style_row,text='CHAT PERSONA — SAVED ROOM LOGS',
                  style='Panel.TLabel').pack(side='left')
        ttk.Button(style_row,text='Use custom personality',
                   command=self._responder_use_custom_style).pack(side='right')
        search_row=ttk.Frame(frame,style='Panel.TFrame')
        search_row.pack(fill='x',pady=(0,4))
        self.responder_style_search_entry=ttk.Entry(
            search_row,textvariable=self.responder_style_search_var)
        self.responder_style_search_entry.pack(
            side='left',fill='x',expand=True,padx=(0,8))
        ttk.Button(search_row,text='Refresh names',
                   command=self._responder_refresh_style_users).pack(side='left')
        self._responder_suggestions_area=ttk.Frame(
            frame,style='Panel.TFrame')
        self._responder_suggestions_area.pack(fill='x')
        self.responder_style_matches_list=tk.Listbox(
            self._responder_suggestions_area,height=6,exportselection=False,
            selectmode='browse',font=('Segoe UI',10),
            bg=p['field'],fg=p['text'],
            selectbackground=p['accent'],selectforeground=p['background'],
            borderwidth=0,highlightthickness=1,relief='flat')
        self.responder_style_matches_list.bind(
            '<<ListboxSelect>>',self._responder_select_style_user)
        self.responder_style_search_entry.bind(
            '<KeyRelease>',self._responder_filter_style_users)
        self.responder_style_search_entry.bind(
            '<FocusIn>',lambda event:self._responder_filter_style_users())
        self.responder_style_search_entry.bind(
            '<Escape>',lambda event:self._responder_hide_style_matches())
        self.responder_style_search_entry.bind(
            '<Down>',self._responder_focus_style_matches)
        ttk.Label(frame,textvariable=self.responder_style_status_var,
                  style='Panel.TLabel',wraplength=650).pack(
                      anchor='w',pady=(3,12))

        # The custom box appears only after "Use custom personality".
        # It does not interfere with recreated chat personas.
        self._responder_custom_frame=ttk.Frame(frame,style='Panel.TFrame')
        ttk.Label(self._responder_custom_frame,
                  text='CUSTOM PERSONALITY',style='Panel.TLabel').pack(
                      anchor='w',pady=(0,5))
        self.responder_personality_entry=tk.Text(
            self._responder_custom_frame,height=4,wrap='word',
            font=('Segoe UI',10),bg=p['field'],fg=p['text'],
            insertbackground=p['text'],relief='flat')
        self.responder_personality_entry.pack(fill='x')
        self.responder_personality_entry.insert(
            '1.0',self.responder_personality_text)
        ttk.Label(self._responder_custom_frame,
                  text='Edit this freely. Saved personas never inherit it.',
                  style='Panel.TLabel',wraplength=630).pack(
                      anchor='w',pady=(3,9))

        self._responder_speed_area=ttk.Frame(frame,style='Panel.TFrame')
        self._responder_speed_area.pack(fill='x',pady=(0,14))
        title_row=ttk.Frame(self._responder_speed_area,style='Panel.TFrame')
        title_row.pack(fill='x',pady=(0,4))
        ttk.Label(title_row,text='REPLY SPEED',
                  style='Panel.TLabel').pack(side='left')
        ttk.Label(title_row,textvariable=self.responder_reply_interval_text,
                  style='Panel.TLabel').pack(side='right')
        self.responder_reply_interval_scale=ttk.Scale(
            self._responder_speed_area,from_=0,to=30,orient='horizontal',
            variable=self.responder_reply_interval_var,
            command=self._responder_reply_speed_changed)
        self.responder_reply_interval_scale.pack(fill='x',pady=(0,2))
        self.responder_reply_interval_scale.bind(
            '<ButtonRelease-1>',self._responder_commit_reply_speed)
        caption=ttk.Frame(self._responder_speed_area,style='Panel.TFrame')
        caption.pack(fill='x')
        ttk.Label(caption,text='Immediately (0s)',
                  style='Panel.TLabel').pack(side='left')
        ttk.Label(caption,text='30 seconds',
                  style='Panel.TLabel').pack(side='right')
        ttk.Label(self._responder_speed_area,
                  text='Minimum gap between AI replies, for BOTH saved and custom personas.',
                  style='Panel.TLabel',wraplength=650).pack(
                      anchor='w',pady=(4,0))

        ttk.Label(frame,text='REPLY TO — PEOPLE IN THIS ROOM',
                  style='Panel.TLabel').pack(anchor='w',pady=(0,6))
        all_row=ttk.Frame(frame,style='Panel.TFrame')
        all_row.pack(fill='x',pady=(0,6))
        self.responder_everyone_check=ttk.Checkbutton(
            all_row,text='Everyone (select all)',
            variable=self.responder_everyone_var,
            command=self._responder_toggle_everyone)
        self.responder_everyone_check.pack(side='left')
        ttk.Button(all_row,text='Refresh room',
                   command=self._responder_refresh_room_users).pack(
                       side='right')
        self.responder_target_search_entry=ttk.Entry(
            frame,textvariable=self.responder_target_search_var)
        self.responder_target_search_entry.pack(fill='x',pady=(0,6))
        self.responder_target_search_entry.bind(
            '<KeyRelease>',lambda event:self._responder_render_target_checklist())
        self._responder_targets_area=ttk.Frame(frame,style='Panel.TFrame')
        self._responder_targets_area.pack(fill='x')
        self._responder_target_checks_frame=ttk.Frame(
            self._responder_targets_area,style='Panel.TFrame')
        self._responder_target_checks_frame.pack(fill='x')
        ttk.Label(frame,textvariable=self.responder_room_status_var,
                  style='Panel.TLabel',wraplength=650).pack(
                      anchor='w',pady=(5,12))

        ttk.Label(frame,text='TEMPORARY INSTRUCTIONS',
                  style='Panel.TLabel').pack(anchor='w',pady=(0,5))
        ttk.Label(frame,text='One instruction per line; timed instructions expire.',
                  style='Panel.TLabel',wraplength=650).pack(
                      anchor='w',pady=(0,5))
        self.responder_instruction_input=tk.Text(
            frame,height=2,wrap='word',font=('Segoe UI',10),
            bg=p['field'],fg=p['text'],insertbackground=p['text'],relief='flat')
        self.responder_instruction_input.pack(fill='x',pady=(0,6))
        action_row=ttk.Frame(frame,style='Panel.TFrame')
        action_row.pack(fill='x',pady=(0,5))
        ttk.Button(action_row,text='Add instruction',
                   command=self._responder_add_instructions).pack(
                       side='left',padx=(0,7))
        ttk.Button(action_row,text='Remove selected',
                   command=self._responder_remove_instruction).pack(
                       side='left',padx=(0,7))
        ttk.Button(action_row,text='Clear all',
                   command=self._responder_clear_instructions).pack(side='left')
        self._responder_instruction_list_area=ttk.Frame(
            frame,style='Panel.TFrame')
        self._responder_instruction_list_area.pack(fill='x')
        self.responder_instruction_list=tk.Listbox(
            self._responder_instruction_list_area,
            height=3,exportselection=False,selectmode='browse',
            font=('Segoe UI',10),bg=p['field'],fg=p['text'],
            selectbackground=p['accent'],selectforeground=p['background'],
            borderwidth=0,highlightthickness=1,relief='flat')
        ttk.Label(frame,textvariable=self.responder_instruction_status_var,
                  style='Panel.TLabel',wraplength=650).pack(
                      anchor='w',pady=(4,5))
        ttk.Label(frame,text='Examples: be mean to Marc for 10mins, '
                  'type slow, pretend to go afk for 2mins.',
                  style='Panel.TLabel',wraplength=650).pack(
                      anchor='w',pady=(0,12))

        buttons=ttk.Frame(frame,style='Panel.TFrame')
        buttons.pack(fill='x',pady=(0,10))
        ttk.Button(buttons,text='Save changes',
                   command=self._responder_apply).pack(
                       side='left',padx=(0,8))
        ttk.Button(buttons,text='Stop AI',
                   command=self._responder_stop).pack(side='left')
        ttk.Button(buttons,text='Check G-Earth chat capture',
                   command=self._responder_check_capture).pack(side='left',padx=(8,0))

        ttk.Label(main,text='RECENT ACTIVITY',
                  style='Panel.TLabel').pack(anchor='w')
        self.responder_log_text=tk.Text(
            main,height=6,wrap='word',state='disabled',
            font=('Consolas',9),bg=p['field'],fg=p['text'],
            insertbackground=p['text'],relief='flat')
        self.responder_log_text.pack(fill='x',pady=(5,7))
        self._responder_update_style_controls()
        self._responder_refresh_style_users()
        self._responder_refresh_room_users()
        self._responder_update_logging_status()

    def _make_multi_persona_panel(self,parent):
        frame=ttk.LabelFrame(parent,text='CONNECT ACCOUNT',padding=8)
        frame.pack(fill='x',pady=(0,12))
        ttk.Label(frame,text='Select saved accounts, enter a room ID with a saved area, then Connect. AI starts only after the avatar reaches the area. Use in rooms where disclosed AI participation is welcome.',
                  style='Panel.TLabel',wraplength=640).pack(anchor='w')
        ttk.Checkbutton(frame,text='Room participants informed and AI activity welcome',
                        variable=self._multi_persona_notice,
                        command=self._multi_persona_notice_changed).pack(anchor='w',pady=4)
        destination=ttk.Frame(frame);destination.pack(fill='x',pady=(4,5))
        ttk.Label(destination,text='Room ID:').pack(side='left')
        ttk.Entry(destination,textvariable=self._multi_persona_room,width=14).pack(side='left',padx=5)
        ttk.Button(destination,text='Use selected room',command=self._multi_persona_use_room).pack(side='left')
        ttk.Label(frame,text='Area: uses the saved selection for this room in the Discord map.',wraplength=640).pack(anchor='w')
        row=ttk.Frame(frame);row.pack(fill='x')
        ttk.Label(row,text='AI engine:').pack(side='left')
        ttk.Combobox(row,textvariable=self._multi_persona_backend,state='readonly',
                     values=('Local Group AI','Original OpenAI responder'),width=25).pack(side='left',padx=5)
        ttk.Button(row,text='Refresh accounts',command=self._multi_persona_refresh).pack(side='right')
        self._multi_persona_table=ttk.Frame(frame)
        self._multi_persona_table.pack(fill='x',pady=5)
        controls=ttk.Frame(frame);controls.pack(fill='x')
        ttk.Button(controls,text='Save personas',command=self._multi_persona_save).pack(side='left')
        ttk.Button(controls,text='Connect',command=self._multi_persona_start).pack(side='left',padx=4)
        ttk.Button(controls,text='Stop AI',command=self._multi_persona_stop).pack(side='left')
        ttk.Label(frame,textvariable=self._multi_persona_status,wraplength=640).pack(anchor='w',pady=4)
        self._multi_persona_refresh()

    def _multi_persona_refresh(self):
        saved=self.config.get('responder_account_personas',{})
        saved=saved if isinstance(saved,dict) else {}
        drafts={ident:(selected.get(),persona.get()) for ident,(selected,persona) in self._multi_persona_rows.items()}
        for child in self._multi_persona_table.winfo_children():child.destroy()
        self._multi_persona_rows={}
        ttk.Label(self._multi_persona_table,text='Account / enable').grid(row=0,column=0,sticky='w')
        ttk.Label(self._multi_persona_table,text='Custom personality (separate for each avatar)').grid(row=0,column=1,sticky='w')
        self._multi_persona_table.columnconfigure(1,weight=1)
        accounts=list(getattr(self,'_account_profiles',[]))
        for i,account in enumerate(accounts,1):
            ident=account['id']
            value=saved.get(ident,{})
            value=value if isinstance(value,dict) else {}
            selected,persona=drafts.get(ident,(value.get('selected') is True,
                str(value.get('personality','Friendly, casual, curious fictional AI character.'))[:400]))
            flag=tk.BooleanVar(value=selected)
            style=tk.StringVar(value=persona)
            self._multi_persona_rows[ident]=(flag,style)
            connected=self._multi_persona_context(ident) is not None
            ttk.Checkbutton(self._multi_persona_table,variable=flag,
                text=account['label']+' ['+ident[:6]+']'+(' (ready)' if connected else ' (offline/not in room)')).grid(row=i,column=0,sticky='w',pady=2)
            ttk.Entry(self._multi_persona_table,textvariable=style).grid(row=i,column=1,sticky='ew',padx=4,pady=2)
        if not accounts:
            ttk.Label(self._multi_persona_table,text='No saved accounts. Add one in Accounts and refresh.').grid(row=1,column=0,columnspan=2,sticky='w')

    def _multi_persona_save(self):
        previous=self.config.get('responder_account_personas',{})
        saved=dict(previous) if isinstance(previous,dict) else {}
        for ident,(flag,persona) in self._multi_persona_rows.items():
            saved[ident]={'selected':bool(flag.get()),'personality':persona.get().strip()[:400]}
        self.config['responder_account_personas']=saved
        self.save()
        self._multi_persona_status.set('Personas saved. Click Connect to apply.')

    def _multi_persona_notice_changed(self):
        if not self._multi_persona_notice.get():self._multi_persona_stop()

    def _multi_persona_context(self,ident):
        session=getattr(self,'_tcp_sessions',{}).get(ident)
        generation=getattr(self,'_tcp_generation',{}).get(ident)
        room=getattr(self,'_bot_anti_afk_rooms',{}).get(ident)
        state=getattr(self,'_coffee_room_state',{}).get(ident,{})
        uid=getattr(self,'_bot_self_ids',{}).get(ident)
        if (session is None or not session.authenticated or session.stop.is_set()
                or ident in getattr(self,'_bot_pending_room',{}) or not room
                or state.get('room')!=room or state.get('generation')!=generation):
            return None
        unit=state.get('players',{}).get(uid)
        if unit is None or not isinstance(unit[1],str) or not unit[1]:return None
        return generation,room,uid,unit[1]

    def _multi_persona_stop(self):
        self._multi_persona_epoch+=1
        self._multi_persona_runs.clear()
        self._multi_persona_connecting.clear()
        self._multi_persona_status.set('OFF — all multi-account AI stopped.')

    def _multi_persona_use_room(self):
        room=getattr(self,'roomlogger_room',None)
        self._multi_persona_room.set((room.get().strip() if room is not None else '')
                                     or self.bot_room_var.get().strip())

    def _multi_persona_start(self):
        if not self._multi_persona_notice.get():
            self._multi_persona_status.set('Confirm room participants welcome disclosed AI first.')
            return
        selected=[(ident,persona.get().strip()[:400]) for ident,(flag,persona) in self._multi_persona_rows.items() if flag.get()]
        if not selected or any(not style for _,style in selected):
            self._multi_persona_status.set('Select an account and enter its personality.')
            return
        raw=self._multi_persona_room.get().strip() or self.bot_room_var.get().strip()
        try:
            room=int(raw)
            if not 1<=room<=2147483647:raise ValueError('Invalid room ID.')
            bounds=self._roomlogger_area_saved(room)
            if bounds is None:raise ValueError('Save an area for this room in the Discord map first.')
        except (ValueError,TypeError) as exc:
            self._multi_persona_status.set(str(exc))
            return
        if self._account_auto_running:
            self._multi_persona_status.set('Another account launch is in progress.')
            return
        self._multi_persona_stop()
        if self.responder.enabled:self._responder_stop()
        if self._local_group_live_enabled:self._local_group_stop_live('Local Group AI single-session mode OFF.')
        self.config['ai_start_room']=str(room)
        self._multi_persona_room.set(str(room))
        self._multi_persona_save()
        backend=self._multi_persona_backend.get()
        participation=self._local_group_participation.get()
        model=self.responder_model_var.get().strip() or 'gpt-5-mini'
        accounts={a['id']:a for a in self._account_profiles}
        for ident,style in selected:
            account=accounts.get(ident)
            if account is None:continue
            session=self._tcp_sessions.get(ident)
            connected=bool(session and session.authenticated and not session.stop.is_set())
            if ident in self._tcp_inflight or ident in self._bot_action_inflight:
                self._responder_log(account['label']+': account busy; retry Connect.')
                continue
            if not connected:
                mode=account.get('launch_mode')
                self._bot_run_account(account,room_override=room,
                    force_direct=mode!='clientless_gearth',force_gearth=mode=='clientless_gearth')
                if ident not in self._tcp_inflight:
                    self._responder_log(account['label']+': login did not start.')
                    continue
            elif self._bot_anti_afk_rooms.get(ident)!=room:
                self._bot_send_action(account_override=account,action_override='Join room',room_override=room)
                if ident not in self._bot_action_inflight:
                    self._responder_log(account['label']+': room entry did not start.')
                    continue
            self._multi_persona_connecting[ident]={'room':room,'bounds':bounds,
                'generation':self._tcp_generation.get(ident),'style':style,'backend':backend,
                'model':model,'participation':participation,'deadline':time.monotonic()+180,'next_walk':0.0,'tried':set()}
        self._multi_persona_status.set(f'Connecting: {len(self._multi_persona_connecting)} — waiting for room and area.')

    @staticmethod
    def _multi_persona_area_tile(rows,bounds,position,occupied,tried):
        x0,y0,x1,y1=bounds
        candidates=((x,y) for y in range(max(0,y0),min(len(rows),y1+1))
                    for x in range(max(0,x0),min(len(rows[y]),x1+1))
                    if rows[y][x]!='x' and (x,y) not in occupied and (x,y) not in tried)
        return min(candidates,key=lambda p:(abs(p[0]-position[0])+abs(p[1]-position[1]),p),default=None)

    def _multi_persona_connect_tick(self,now):
        pending=self._multi_persona_connecting
        if not pending:return
        if not self._multi_persona_notice.get():
            self._multi_persona_stop()
            return
        accounts={a['id']:a for a in self._account_profiles}
        for ident,job in tuple(pending.items()):
            account=accounts.get(ident)
            if (account is None or self._tcp_generation.get(ident)!=job['generation']
                    or now>=job['deadline']):
                pending.pop(ident,None)
                self._responder_log(ident[:6]+': connection cancelled or room/area not reached in time.')
                continue
            session=self._tcp_sessions.get(ident)
            if ident not in self._tcp_inflight and (session is None or session.stop.is_set() or not session.authenticated):
                pending.pop(ident,None)
                self._responder_log(account['label']+': login failed or disconnected.')
                continue
            ctx=self._multi_persona_context(ident)
            position=self._bot_anti_afk_positions.get(ident)
            if ctx is None or ctx[1]!=job['room'] or position is None:continue
            x,y=position[1:3]
            x0,y0,x1,y1=job['bounds']
            if x0<=x<=x1 and y0<=y<=y1:
                bot=PersonaResponder(self.responder.archive_dir)
                bot.enabled=True
                bot.save_history=False
                bot.style_mode='Custom personality'
                bot.personality=job['style']
                bot.reply_cooldown_seconds=max(10.0,self.responder.reply_cooldown_seconds)
                self._multi_persona_runs[ident]={'context':ctx,'bot':bot,'backend':job['backend'],
                    'model':job['model'],'participation':job.get('participation','Balanced'),
                    'draft':None,'last_event':0.0,'retry_at':0.0,'failures':0}
                pending.pop(ident,None)
                self._responder_log(ctx[3]+': confirmed in area; AI active.')
                continue
            if now<job['next_walk'] or ident in self._bot_action_inflight or ident in self._bot_walk_plans:continue
            rows=self._roomlogger_tiles.floorplan(ident,job['generation'],job['room'])
            if rows is None:continue
            occupied={(p[1],p[2]) for p in self._bot_user_roster.get(ident,{}).values()
                      if len(p)>=3}
            tile=self._multi_persona_area_tile(rows,job['bounds'],(x,y),occupied,job['tried'])
            if tile is None:
                pending.pop(ident,None)
                self._responder_log(account['label']+': no available floor tile in selected area.')
                continue
            self._bot_send_action(account_override=account,action_override='Walk',tile_override=tile)
            if ident in self._bot_action_inflight:job['tried'].add(tile)
            job['next_walk']=now+8
        self._multi_persona_status.set(f'Connecting / joining / walking: {len(pending)} | AI active: {len(self._multi_persona_runs)}')

    def _multi_persona_observe(self,source,room,index,name,message):
        if not self._multi_persona_runs or not self._multi_persona_notice.get():return
        # Use authenticated room rosters to suppress every locally controlled
        # avatar, not just the account receiving this event.
        own_ids=set(getattr(self,'_bot_self_ids',{}).values())
        roster=self._coffee_room_state.get(source,{})
        if (roster.get('room')!=room or roster.get('generation')!=self._tcp_generation.get(source)):
            return
        matches=[uid for uid,unit in roster.get('players',{}).items() if unit[0]==index]
        if len(matches)!=1 or matches[0] in own_ids:return
        if str(message).lstrip().casefold().startswith('[ai]'):return
        now=time.monotonic()
        for ident,run in tuple(self._multi_persona_runs.items()):
            ctx=self._multi_persona_context(ident)
            if ctx!=run['context'] or ctx[1]!=room:continue
            run['bot'].observe(name,message,own_name=ctx[3],chat_type=0,now=now)
            run['last_event']=now

    @staticmethod
    def _multi_persona_transcript(payload):
        # Retain complete recent speaker-labelled messages rather than slicing
        # through the first line (which the local model validator rejects).
        lines=[]
        for raw in payload.get('recent_room_context',()):
            if not isinstance(raw,str):continue
            line=' '.join(raw.splitlines()).strip()
            if ':' in line and len(line)<=6000:lines.append(line)
        while sum(len(line)+1 for line in lines)>6000:
            lines.pop(0)
        return '\n'.join(lines)

    @staticmethod
    def _multi_persona_error(exc,backend):
        # Never expose credentials, request bodies or remote exception text.
        if backend=='Local Group AI':
            if isinstance(exc,OllamaTransportError):return str(exc)
            detail=str(exc)
            if isinstance(exc,RuntimeError) and detail=='Ollama unavailable at 127.0.0.1:11434.':
                return detail+' Start Ollama and retry Connect.'
            if isinstance(exc,RuntimeError) and detail.startswith('Ollama returned HTTP ') and detail.endswith('. Check ollama list.'):
                for model in (LOCAL_GROUP_GATE_MODEL,LOCAL_GROUP_REPLY_MODEL):
                    for status in (400,404,408,429,500,502,503,504):
                        if detail==f'Ollama returned HTTP {status} for {model}. Check ollama list.':
                            return detail+(f' Missing model: ollama pull {model}' if status==404 else '')
            if isinstance(exc,RuntimeError) and detail=='Invalid Ollama response.':
                return detail
            if isinstance(exc,ValueError):
                return 'Local AI rejected the conversation format.'
            return 'Local AI request failed ('+type(exc).__name__+'). Check Ollama.'
        if isinstance(exc,RuntimeError) and str(exc) in (
                'Set OPENAI_API_KEY in the environment before enabling AI.',
                'Install the optional dependency: python -m pip install openai'):
            return str(exc)
        status=getattr(exc,'status_code',None)
        if status==401:return 'OpenAI authentication failed (401). Check OPENAI_API_KEY.'
        if status==429:return 'OpenAI rate limit or quota reached (429). Check API billing and limits.'
        if status==404:return 'OpenAI model unavailable (404). Check the selected model.'
        if type(status) is int:return f'OpenAI request failed (HTTP {status}).'
        return 'OpenAI request failed ('+type(exc).__name__+'). Check API connectivity.'

    def _multi_persona_worker(self,ident,epoch,run,payload,started):
        try:
            if run['backend']=='Local Group AI':
                transcript=self._multi_persona_transcript(payload)
                reply=(generate_local_group_preview(transcript,avatar_name=run['context'][3],
                    custom_style=run['bot'].personality,participation=run.get('participation','Balanced'))
                    if len(transcript.splitlines())>=2 else None)
            else:
                reply=generate_persona_reply(payload,model=run['model'])
            self._multi_persona_results.put((ident,epoch,started,reply,None))
        except Exception as exc:
            self._multi_persona_results.put((ident,epoch,started,None,
                self._multi_persona_error(exc,run['backend'])))

    @staticmethod
    def _multi_persona_plain_reply(reply):
        reply=str(reply or '').strip()
        while reply.casefold().startswith(('[ai]', '[ai luna]')):
            reply=reply.split(']',1)[1].lstrip(' :')
        if not reply or reply.startswith((':','/','!')) or not all(ch.isprintable() for ch in reply):
            return None
        return reply[:140]

    def _multi_persona_tick(self):
        now=time.monotonic()
        self._multi_persona_connect_tick(now)
        for _ in range(16):
            try:ident,epoch,started,reply,error=self._multi_persona_results.get_nowait()
            except queue.Empty:break
            self._multi_persona_busy.discard((ident,epoch))
            run=self._multi_persona_runs.get(ident)
            if run is None or epoch!=self._multi_persona_epoch:continue
            bot=run['bot']
            bot.running=False
            run['retry_at']=now+5
            if error:
                run['failures']=run.get('failures',0)+1
                run['retry_at']=now+min(120,10*2**min(4,run['failures']-1))
                self._multi_persona_status.set('AI engine error: '+error)
                self._responder_log(run['context'][3]+': '+error)
                continue
            if run.get('failures'):
                run['failures']=0
                self._multi_persona_status.set(f'AI active: {len(self._multi_persona_runs)}')
            if reply and now-started<=25:
                # The room's AI disclosure is required before Connect. Own
                # avatar IDs, not a text prefix, suppress feedback loops.
                reply=self._multi_persona_plain_reply(reply)
                if reply and not bot.is_repeated_question(reply):
                    run['draft']=(now,reply)
        if not self._multi_persona_runs:return
        if not self._multi_persona_notice.get() or self.responder.enabled or self._local_group_live_enabled or self.responder_gpt4chan_var.get():
            self._multi_persona_stop()
            return
        for ident,run in tuple(self._multi_persona_runs.items()):
            ctx=self._multi_persona_context(ident)
            if ctx!=run['context']:
                del self._multi_persona_runs[ident]
                self._responder_log(run['context'][3]+': AI stopped (room or session changed).')
                self._multi_persona_status.set(f'Active: {len(self._multi_persona_runs)}; changed/disconnected account stopped.')
                continue
            bot=run['bot']
            if run['draft']:
                stamp,reply=run['draft']
                if now-stamp>10:
                    run['draft']=None
                elif (ident not in self._bot_action_inflight
                      and now-self._bot_last_action_at.get(ident,0)>=0.4
                      and now-self._multi_persona_last_room_send.get(ctx[1],0)>=3.0):
                    account=next((a for a in self._account_profiles if a['id']==ident),None)
                    run['draft']=None
                    if account is not None:
                        self._bot_send_action(account_override=account,action_override='Say',text_override=reply)
                        if ident in self._bot_action_inflight:
                            bot.remember_reply(reply)
                            self._multi_persona_last_room_send[ctx[1]]=now
                            self._responder_log(ctx[3]+': '+reply)
                continue
            if now-run['last_event']>20:
                bot.pending.clear();bot.pending_since=None;bot.has_trigger=False
            if now<run['retry_at'] or len(self._multi_persona_busy)>=4:continue
            payload=bot.pop_ready(now)
            if not payload:continue
            if 'error' in payload:
                self._responder_log(ctx[3]+': '+payload['error'])
                continue
            epoch=self._multi_persona_epoch
            key=(ident,epoch)
            self._multi_persona_busy.add(key)
            try:
                threading.Thread(target=self._multi_persona_worker,
                    args=(ident,epoch,run,payload,now),daemon=True).start()
            except (RuntimeError,OSError):
                self._multi_persona_busy.discard(key)
                bot.running=False

    @staticmethod
    def _responder_reply_speed_label(seconds):
        interval=clamp_reply_interval(seconds)
        return ('Immediately (no added cooldown)' if interval==0
                else f'Minimum {interval} sec between replies')

    def _responder_reply_speed_changed(self,value):
        """Enable instant to 30-second pacing equally for all personas."""
        seconds=clamp_reply_interval(value)
        self.responder.reply_cooldown_seconds=seconds
        self.responder_reply_interval_text.set(
            self._responder_reply_speed_label(seconds))

    def _responder_commit_reply_speed(self,event=None):
        seconds=clamp_reply_interval(self.responder_reply_interval_var.get())
        self.responder_reply_interval_var.set(seconds)
        self._responder_reply_speed_changed(seconds)
        self.config['responder_reply_interval']=seconds
        self.save()

    def _responder_refresh_room_users(self):
        """Reconcile server-indexed roster with recent fallback observations."""
        now=time.time()
        cutoff=now-ROOM_FALLBACK_PRESENCE_SECONDS
        # These speaker-only records were the source of ever-growing lists:
        # once they go quiet they are NOT proof they are still in the room.
        for key,(_name,seen_at) in list(self._responder_room_speakers.items()):
            if not isinstance(seen_at,(int,float)) or seen_at<cutoff or seen_at>now:
                self._responder_room_speakers.pop(key,None)
        names=current_room_player_names(
            getattr(self,'_room_users',{}),
            self._responder_room_roster_seen_at,
            self._responder_room_speakers,
            own_name=getattr(self,'_own_name',''),now=now)
        previous=self._responder_room_names
        self._responder_room_names=names
        if names!=previous or not self.responder_room_status_var.get().startswith(
                (str(len(names))+' players detected.', 'No room players detected')):
            self._responder_render_target_checklist()

    def _responder_remove_departed_targets(self,departed):
        """Uncheck users after an actual Habbo departure, not just silence."""
        removed={str(name).casefold() for name in departed}
        if not removed:
            return
        if self.responder_target_mode_var.get()=='Selected users':
            current=selected_usernames(self.responder_target_var.get())
            retained=current-removed
            if retained!=current:
                display={name.casefold():name
                         for name in self._responder_room_names}
                self.responder_target_var.set(', '.join(
                    display.get(key,key) for key in sorted(retained)))
                # Invalidate drafts for a departed target so G-Earth cannot
                # transmit a delayed reply after that person has left.
                self._responder_apply()
        self._responder_refresh_room_users()

    def _responder_reset_room_targets(self):
        """New room/session: remove room-specific target selections."""
        self._responder_room_roster_seen_at.clear()
        self._responder_room_speakers.clear()
        if self.responder_target_mode_var.get()=='Selected users':
            if self.responder_target_var.get().strip():
                self.responder_target_var.set('')
                # Leave Selected users mode selected instead of silently
                # broadening to Everyone. AI will stop until a user is chosen.
                self._responder_apply()
        self._responder_refresh_room_users()

    def _responder_render_target_checklist(self):
        """Draw actual checkboxes in a compact grid (not an editable name list)."""
        for widget in self._responder_target_checks_frame.winfo_children():
            widget.destroy()
        self._responder_target_checkboxes={}
        all_selected=self.responder_everyone_var.get()
        selected=selected_usernames(self.responder_target_var.get())
        query=self.responder_target_search_var.get().strip().casefold()
        filtered=matching_style_usernames(self._responder_room_names,query,limit=80)
        for index,name in enumerate(filtered):
            var=tk.BooleanVar(
                value=all_selected or name.casefold() in selected)
            checkbox=ttk.Checkbutton(
                self._responder_target_checks_frame,text=name,variable=var,
                command=self._responder_target_selection_changed)
            checkbox.grid(row=index//3,column=index%3,sticky='w',
                          padx=(0,13),pady=(0,5))
            self._responder_target_checkboxes[name.casefold()]=(name,var)
        # Keep a selected user checked when the filter hides them: their
        # selection lives in responder_target_var, not the rendered widgets.
        found=len(self._responder_room_names)
        matched=len(filtered)
        if found:
            self.responder_room_status_var.set(
                f'{found} players detected. '+
                (f'Showing {matched} matches. ' if query else '')+
                'Tick individuals, or tick Everyone to include all.')
        else:
            self.responder_room_status_var.set(
                'No room players detected yet. Connect Habbo AIR and '
                'G-Earth, then select Refresh room.')

    def _responder_target_selection_changed(self):
        # Reconcile only VISIBLE checkboxes into the remembered selection.
        selected=(set(name.casefold() for name in self._responder_room_names)
                  if self.responder_everyone_var.get() else
                  selected_usernames(self.responder_target_var.get()))
        for key,(_name,var) in self._responder_target_checkboxes.items():
            if var.get():
                selected.add(key)
            else:
                selected.discard(key)
        if self.responder_everyone_var.get():
            self.responder_everyone_var.set(False)
        self.responder_target_mode_var.set('Selected users')
        display={name.casefold():name for name in self._responder_room_names}
        self.responder_target_var.set(
            ', '.join(display.get(key,key) for key in
                      sorted(selected,key=str.casefold)))
        self._responder_apply()

    def _responder_toggle_everyone(self):
        all_checked=self.responder_everyone_var.get()
        if all_checked:
            self.responder_target_mode_var.set('Everyone')
            self.responder_target_var.set(
                ', '.join(self._responder_room_names))
        else:
            # Unchecking Everyone starts a fresh explicit subset.
            self.responder_target_mode_var.set('Selected users')
            self.responder_target_var.set('')
        self._responder_render_target_checklist()
        self._responder_apply()

    def _responder_mode_display(self):
        return ('Chat persona simulation' if
                self.responder.style_mode=='Chat-log style' else
                self.responder.style_mode)

    def _responder_update_style_controls(self):
        copying=self.responder_style_mode_var.get()=='Chat-log style'
        if copying:
            self._responder_custom_frame.pack_forget()
            reference=self.responder.persona_reference()
            count=(reference or {}).get('evidence_messages_in_recent_log_window',0)
            note=(' Limited evidence—more messages will give better results.'
                  if count<60 else ' Based on observed public chat.')
            self.responder_style_status_var.set(
                f"Simulating {self.responder.persona}'s conversational persona "
                f"from {count} saved messages."+note)
        else:
            self.responder_personality_entry.configure(state='normal')
            if not self._responder_custom_frame.winfo_manager():
                self._responder_custom_frame.pack(
                    fill='x',before=self._responder_speed_area,pady=(0,6))
            self.responder_style_status_var.set(
                'Custom personality: edit your own description below, or '
                'search for a saved player to recreate their persona.')

    def _responder_style_directory(self):
        path=Path(self.responder_log_dir_var.get().strip() or
                  self._responder_default_logs).expanduser()
        if path.name.casefold()=='chat_logs' and (path/'users').is_dir():
            path=path/'users'
        return path

    def _responder_refresh_style_users(self):
        """Find logged users automatically; no folder selection needed."""
        archive=self._responder_app_dir/'persona_logs'/'users'
        candidates=(
            archive,
            self._responder_style_directory(),
            Path(__file__).resolve().parent/'chat_logs'/'users',
            self._responder_app_dir/'chat_logs'/'users',
            self._responder_default_logs,
        )
        seen=set()
        sources={}
        for folder in candidates:
            folder=Path(folder).expanduser()
            if folder in seen:
                continue
            seen.add(folder)
            for name in list_style_usernames(folder):
                sources.setdefault(name.casefold(),(name,folder))
        self._responder_style_sources={
            key:folder for key,(_name,folder) in sources.items()}
        self._responder_style_users=sorted(
            (name for name,_folder in sources.values()),key=str.casefold)
        self._responder_filter_style_users(show=False)
        if not self._responder_style_users:
            self.responder_style_status_var.set(
                'No recorded users yet. Keep Habbo AIR running and public '
                'room chat will be saved automatically.')
        else:
            self._responder_update_style_controls()

    def _responder_filter_style_users(self,event=None,show=True):
        """Display a dropdown-like list of case-insensitive partial matches."""
        if event is not None and event.keysym in (
            'Up','Down','Return','Escape','Tab','Left','Right'):
            return
        query=self.responder_style_search_var.get()
        names=matching_style_usernames(self._responder_style_users,query,limit=80)
        self._responder_style_matches=names
        box=self.responder_style_matches_list
        box.delete(0,'end')
        for name in names:
            box.insert('end',name)
        if names and show:
            box.configure(height=min(7,len(names)))
            if not box.winfo_manager():
                box.pack(fill='x',pady=(0,5))
        else:
            self._responder_hide_style_matches()

    def _responder_hide_style_matches(self):
        self.responder_style_matches_list.pack_forget()

    def _responder_focus_style_matches(self,event=None):
        if self._responder_style_matches:
            self.responder_style_matches_list.focus_set()
            self.responder_style_matches_list.selection_set(0)
            self.responder_style_matches_list.activate(0)
        return 'break'

    def _responder_select_style_user(self,event=None):
        """Switch to a selected real log file, never an unverified typed name."""
        selected=self.responder_style_matches_list.curselection()
        if not selected:
            return
        name=self.responder_style_matches_list.get(selected[0])
        self.responder_style_matches_list.selection_clear(0,'end')
        if name not in self._responder_style_users:
            return
        directory=self._responder_style_sources.get(
            name.casefold(),self._responder_style_directory())
        profile=PersonaResponder(directory)
        profile.persona=name
        reference=profile.persona_reference()
        self._responder_hide_style_matches()
        if not reference:
            self.responder_style_status_var.set(
                'No usable messages found for '+name+'. Select another user.')
            return
        self.responder_style_search_var.set(name)
        self.responder_log_dir_var.set(str(directory))
        self.responder_persona_var.set(name)
        self.responder_style_mode_var.set('Chat-log style')
        # Selecting a specific user must not rotate away to someone else.
        self.responder_rotation_var.set(False)
        self._responder_apply()
        # Apply the widget states after the model/config change as well; this
        # ensures no save-time UI redraw restores generic settings.
        self._responder_update_style_controls()
        sample_count=reference['evidence_messages_in_recent_log_window']
        confidence=('Limited evidence; gather more messages for a closer match.'
                    if sample_count<60 else
                    'Behaviour based on saved public messages.')
        self.responder_style_status_var.set(
            f"Simulating {name}'s chat persona using {sample_count} logged "
            f"messages. {confidence}")
        self._responder_log(
            f'Chat persona set to {name}: {sample_count} messages examined; '
            'using their observed conversation habits, humour and reactions.')

    def _responder_use_custom_style(self):
        self.responder_style_mode_var.set('Custom personality')
        self._responder_hide_style_matches()
        self._responder_update_style_controls()
        self._responder_apply()

    def _responder_instruction_changed(self):
        """Invalidate any in-flight or scheduled chat using outdated rules."""
        self._responder_generation+=1
        self.responder.running=False
        self._responder_scheduled_send=None
        self.responder.pending.clear()
        self.responder.pending_since=None
        self.responder.has_trigger=False

    def _responder_add_instructions(self):
        lines=self.responder_instruction_input.get('1.0','end-1c').splitlines()
        added=[]
        errors=[]
        for line in lines:
            if not line.strip():
                continue
            try:
                added.append(self.responder.add_temporary_instruction(line))
            except ValueError as exc:
                errors.append(str(exc))
        if added:
            self._responder_instruction_changed()
            self.responder_instruction_input.delete('1.0','end')
            for rule in added:
                self._responder_log('Temporary instruction added: '+rule['label'])
            if any(rule['kind']=='afk' for rule in added):
                self._responder_log(
                    'AFK active: live AI drafts and outgoing messages paused.')
        if errors:
            self.responder_instruction_status_var.set('; '.join(errors)[:230])
            self._responder_log('Instruction error: '+'; '.join(errors)[:200])
        self._responder_refresh_instructions(force=bool(added))

    def _responder_remove_instruction(self):
        selection=self.responder_instruction_list.curselection()
        if not selection or selection[0]>=len(self._responder_instruction_rows):
            self.responder_instruction_status_var.set(
                'Select an active instruction to remove.')
            return
        rule_id=self._responder_instruction_rows[selection[0]]
        if self.responder.remove_temporary_instruction(rule_id):
            self._responder_instruction_changed()
            self._responder_log('Temporary instruction removed.')
        self._responder_refresh_instructions(force=True)

    def _responder_clear_instructions(self):
        if self.responder.temporary_instructions:
            self.responder.temporary_instructions.clear()
            self._responder_instruction_changed()
            self._responder_log('All temporary instructions cleared.')
        self._responder_refresh_instructions(force=True)

    def _responder_refresh_instructions(self,force=False):
        rules=self.responder.active_temporary_instructions()
        now=time.monotonic()
        labels=[]
        for rule in rules:
            expiry=rule['expires_at']
            if expiry is None:
                suffix='until removed'
            else:
                remaining=max(0,int(expiry-now+0.999))
                suffix=(f'{remaining//60}m {remaining%60:02d}s'
                        if remaining>=60 else f'{remaining}s')
            labels.append(f"{rule['label']}  •  {suffix}")
        view=tuple((rule['id'],label) for rule,label in zip(rules,labels))
        if not force and view==self._responder_instruction_display:
            return
        self._responder_instruction_display=view
        box=self.responder_instruction_list
        selected=box.curselection()
        old_selected=(self._responder_instruction_rows[selected[0]]
                      if selected and selected[0]<len(self._responder_instruction_rows)
                      else None)
        self._responder_instruction_rows=[rule['id'] for rule in rules]
        box.delete(0,'end')
        for label in labels:
            box.insert('end',label)
        if labels:
            box.configure(height=min(4,len(labels)))
            if not box.winfo_manager():
                box.pack(fill='x',pady=(2,5))
            if old_selected in self._responder_instruction_rows:
                box.selection_set(self._responder_instruction_rows.index(
                    old_selected))
        else:
            box.pack_forget()
        if rules:
            self.responder_instruction_status_var.set(
                f"{len(rules)} active instruction(s). "
                "Expired instructions disappear automatically.")
        else:
            self.responder_instruction_status_var.set(
                'No temporary instructions active.')

    def _responder_update_logging_status(self):
        if not hasattr(self,'responder_log_saving_var'):
            return
        self.responder.save_history=True
        if self.responder.log_error:
            self.responder_log_saving_var.set(self.responder.log_error)
        else:
            self.responder_log_saving_var.set(
                'Public room chat saved to whole_chat.txt and individual files: '+
                str(self.responder.logged_messages)+
                ' messages this session (even with AI OFF).')

    def _responder_log(self,detail):
        if not hasattr(self,'responder_log_text'):
            return
        widget=self.responder_log_text
        widget.configure(state='normal')
        widget.insert('end',time.strftime('%H:%M:%S')+'  '+detail[:400]+'\n')
        if int(widget.index('end-1c').split('.')[0])>250:
            widget.delete('1.0','25.0')
        widget.see('end')
        widget.configure(state='disabled')

    def _responder_read_personality(self):
        """Keep custom description separate from a recreated logged persona."""
        self.responder.style_mode=self.responder_style_mode_var.get()
        custom=self.responder_personality_entry.get('1.0','end-1c').strip()
        if custom:
            self.responder.personality=custom[:1500]
        self.responder.persona=(
            self.responder_persona_var.get().strip()[:80] or 'Mario35')
        self.responder.auto_rotate=False
        # Recording public chat is always on, independent of AI status.
        self.responder.save_history=True
        self.responder.log_dir=self._responder_style_directory()

    def _responder_update_gpt4chan_controls(self):
        state='normal' if self.responder_gpt4chan_var.get() else 'disabled'
        if hasattr(self,'responder_gpt4chan_button'):
            self.responder_gpt4chan_button.configure(state=state)
            self.responder_gpt4chan_input.configure(state=state)

    def _responder_toggle_gpt4chan(self):
        self.responder_enabled_var.set(False)
        self._responder_last_draft=None
        self._responder_apply()
        self._responder_update_gpt4chan_controls()

    def _responder_gpt4chan_test(self):
        if not self.responder_gpt4chan_var.get() or self._responder_test_running:
            return
        sample=self.responder_test_message_var.get().strip()
        if not sample or len(sample)>500:
            self.responder_status_var.set('Enter a sample message of 1–500 characters.')
            return
        self._responder_test_running=True
        self.responder_status_var.set('Generating local GPT-4chan preview...')
        threading.Thread(target=self._responder_worker,
                         args=({'sample':sample},'gpt4chan',
                               self._responder_generation,True,True),
                         daemon=True).start()

    def _make_safety_review_panel(self,parent):
        p=self._responder_palette
        frame=ttk.Frame(parent,style='Panel.TFrame',padding=(18,16))
        frame.pack(fill='x')
        tk.Label(frame,text='SAFETY REVIEW',font=('Segoe UI Semibold',18),
                 bg=p['background'],fg=p['text']).pack(anchor='w')
        ttk.Label(frame,text='Local AI flags possible serious public-chat safety violations. '
                  'Flags are not findings of guilt. Review context in Habbo before using its official reporting tool. '
                  'No reports are submitted by Companion.',
                  style='Panel.TLabel',wraplength=720).pack(anchor='w',pady=(4,12))
        ttk.Checkbutton(frame,text='Enable current-room safety review',
                        variable=self._safety_review_var,
                        command=self._safety_review_toggle).pack(anchor='w')
        ttk.Label(frame,text='Filter displayed flags by exact usernames (comma-separated; blank shows all)',
                  style='Panel.TLabel',wraplength=720).pack(anchor='w',pady=(12,3))
        ttk.Entry(frame,textvariable=self._safety_review_filter,width=55).pack(anchor='w')
        self._safety_review_filter.trace_add('write',lambda *_:self._safety_review_render())
        ttk.Button(frame,text='Clear review',command=self._safety_review_clear).pack(anchor='w',pady=6)
        ttk.Label(frame,textvariable=self._safety_review_status,
                  style='Panel.TLabel',wraplength=720).pack(anchor='w',pady=(4,8))
        self._safety_review_list=tk.Listbox(frame,height=8,exportselection=False,
            font=('Consolas',10),bg=p['field'],fg=p['text'],relief='flat')
        self._safety_review_list.pack(fill='x')
        self._safety_review_list.bind('<<ListboxSelect>>',self._safety_review_show_incident)
        ttk.Label(frame,text='INCIDENT FOR MANUAL REVIEW',style='Section.TLabel').pack(anchor='w',pady=(8,4))
        self._safety_review_output=tk.Text(frame,height=12,wrap='word',state='disabled',
            font=('Consolas',10),bg=p['field'],fg=p['text'],relief='flat')
        self._safety_review_output.pack(fill='x')
        ttk.Button(frame,text='Copy selected incident reference',
                   command=self._safety_review_copy_reference).pack(anchor='w',pady=6)
        ttk.Label(frame,text='In Habbo, open chat history, select the original message and use Report. '
                  'Check the original context and choose the correct reason yourself before submitting.',
                  style='Panel.TLabel',wraplength=720).pack(anchor='w',pady=(0,6))
        ttk.Label(frame,text='Session-only, limited queue. Only explicitly public chat is reviewed. '
                  'The local model can miss violations or misinterpret jokes.',
                  style='Panel.TLabel',wraplength=720).pack(anchor='w',pady=(8,0))

    def _safety_review_render(self):
        if not hasattr(self,'_safety_review_output'):
            return
        names={n.strip().casefold() for n in self._safety_review_filter.get().split(',') if n.strip()}
        picker=self._safety_review_list
        previous=picker.curselection()
        old=self._safety_review_visible[previous[0]] if previous and previous[0]<len(self._safety_review_visible) else None
        self._safety_review_visible=[incident for incident in self._safety_review_flags
            if not names or incident[0].casefold() in names]
        picker.delete(0,'end')
        for name,category,arrived,body,context in self._safety_review_visible:
            picker.insert('end',time.strftime('%H:%M:%S',time.localtime(arrived))+
                          ' | '+name+' | POSSIBLE '+category)
        if old in self._safety_review_visible:
            picker.selection_set(self._safety_review_visible.index(old))
        elif self._safety_review_visible:
            picker.selection_set(0)
        self._safety_review_show_incident()

    def _safety_review_selected_incident(self):
        selected=self._safety_review_list.curselection()
        if not selected or selected[0]>=len(self._safety_review_visible):
            return None
        return self._safety_review_visible[selected[0]]

    def _safety_review_show_incident(self,event=None):
        box=self._safety_review_output
        box.configure(state='normal')
        box.delete('1.0','end')
        incident=self._safety_review_selected_incident()
        if incident:
            name,category,arrived,body,context=incident
            box.insert('end','Possible category (AI suggestion): '+category+'\n'
                       'Sender: '+name+'\n'
                       'Local time: '+time.strftime('%Y-%m-%d %H:%M:%S',time.localtime(arrived))+'\n'
                       'Original captured message: '+body+'\n\n'
                       'Preceding room messages (speaker attribution not retained):\n'+
                       '\n'.join(context)+'\n\nVerify the original in Habbo; this is not a verdict.')
        else:
            box.insert('end','No incident selected.')
        box.configure(state='disabled')

    def _safety_review_copy_reference(self):
        incident=self._safety_review_selected_incident()
        if incident is None:
            self._safety_review_status.set('Select an incident first.')
            return
        name,category,arrived,body,context=incident
        # Copy only a neutral locator, not AI accusations or potentially private data.
        self.root.clipboard_clear()
        self.root.clipboard_append('Room chat by '+name+' at '+
            time.strftime('%Y-%m-%d %H:%M:%S',time.localtime(arrived))+' (local time).')
        self._safety_review_status.set('Incident reference copied. Review and report in Habbo if warranted.')

    def _safety_review_clear(self):
        self._safety_review_epoch+=1
        self._safety_review_pending.clear()
        self._safety_review_context.clear()
        self._safety_review_flags.clear()
        self._safety_review_seen.clear()
        self._safety_review_render()

    def _safety_review_stop(self,reason):
        was_enabled=self._safety_review_enabled
        self._safety_review_enabled=False
        self._safety_review_var.set(False)
        self._safety_review_clear()
        if was_enabled:
            self._safety_review_status.set(reason)

    def _safety_review_toggle(self):
        if not self._safety_review_var.get():
            self._safety_review_stop('Review OFF.')
            return
        self._safety_review_clear()
        self._safety_review_enabled=True
        self._safety_review_status.set('Review ON — waiting for explicit public room chat.')

    def _safety_review_observe(self,name,body,chat_type,arrived):
        if not self._safety_review_enabled or chat_type not in (0,2):
            return
        name=str(name).strip()[:80]
        body=str(body).strip()[:500]
        if not name or not body:
            return
        context=tuple(self._safety_review_context[-5:])
        # No username or historical profile is provided to the classifier.
        self._safety_review_context.append(body)
        self._safety_review_context=self._safety_review_context[-5:]
        if len(self._safety_review_pending)>=16:
            self._safety_review_pending.pop(0)
        self._safety_review_pending.append((name,body,context,arrived))

    def _safety_review_worker(self,epoch,name,body,context,arrived):
        try:
            category=classify_safety_review(body,context)
            self._safety_review_results.put((epoch,name,category,arrived,body,context,None))
        except Exception as exc:
            self._safety_review_results.put((epoch,name,None,arrived,'',(),type(exc).__name__))

    def _safety_review_tick(self):
        try:
            epoch,name,category,arrived,body,context,problem=self._safety_review_results.get_nowait()
        except queue.Empty:
            pass
        else:
            self._safety_review_running=False
            if self._safety_review_enabled and epoch==self._safety_review_epoch:
                if problem:
                    self._safety_review_stop('Local review unavailable ('+problem+'); OFF.')
                    return
                if category:
                    key=(name.casefold(),category)
                    if key not in self._safety_review_seen:
                        self._safety_review_seen.add(key)
                        self._safety_review_flags.append((name,category,arrived,body,context))
                        self._safety_review_flags=self._safety_review_flags[-50:]
                        self._safety_review_seen={(n.casefold(),c) for n,c,_,_,_ in self._safety_review_flags}
                        self._safety_review_render()
        if not self._safety_review_enabled or self._safety_review_running:
            return
        if not self._safety_review_pending or self._local_group_running:
            return
        now=time.monotonic()
        if now-self._safety_review_last<3:
            return
        name,body,context,arrived=self._safety_review_pending.pop(0)
        if time.time()-arrived>60:
            return
        self._safety_review_last=now
        self._safety_review_running=True
        self._safety_review_status.set('Review ON — local triage; '+str(len(self._safety_review_pending))+' queued.')
        threading.Thread(target=self._safety_review_worker,
                         args=(self._safety_review_epoch,name,body,context,arrived),
                         daemon=True).start()

    def _make_local_group_panel(self,parent):
        p=self._responder_palette
        frame=ttk.Frame(parent,style='Panel.TFrame',padding=(18,16))
        frame.pack(fill='x')
        tk.Label(frame,text='LOCAL GROUP AI',font=('Segoe UI Semibold',18),
                 bg=p['background'],fg=p['text']).pack(anchor='w')
        ttk.Label(frame,text='Qwen decides whether to speak; Luna drafts a reply. '
                  'Test with a fictional transcript or enable identified AI replies in the current room.',
                  style='Panel.TLabel',wraplength=720).pack(anchor='w',pady=(4,12))
        ttk.Checkbutton(frame,text='Enable live Habbo replies (identified AI)',
                        variable=self._local_group_live_var,
                        command=self._local_group_toggle_live).pack(anchor='w',pady=(0,5))
        ttk.Checkbutton(frame,text='My avatar has a visible AI-controlled motto (omit chat prefix)',
                        variable=self._local_group_motto_var).pack(anchor='w',pady=(0,5))
        ttk.Label(frame,text='Public room chat only. By default replies use [AI Luna]; '
                  'one decision at a time, at least 10 seconds apart. '
                  'Send one manual public message to initialise G-Earth capture.',
                  style='Panel.TLabel',wraplength=720).pack(anchor='w',pady=(0,12))
        ttk.Label(frame,text='PARTICIPATION',style='Section.TLabel').pack(anchor='w',pady=(8,4))
        participation_picker=ttk.Combobox(frame,textvariable=self._local_group_participation,
            values=('Quiet','Balanced','Talkative'),state='readonly',width=22)
        participation_picker.pack(anchor='w',pady=(0,4))
        participation_picker.bind('<<ComboboxSelected>>',self._local_group_save_participation)
        ttk.Label(frame,text='Talkative prefers relevant casual contributions; Quiet mostly waits for direct invitations. '
                  'Changes apply to the next decision.',
                  style='Panel.TLabel',wraplength=720).pack(anchor='w',pady=(0,8))
        ttk.Label(frame,text='PERSONALITY',style='Section.TLabel').pack(anchor='w',pady=(8,4))
        ttk.Combobox(frame,textvariable=self._local_group_style_mode,
                     values=('Default Luna','Saved chat-log style','Custom personality'),
                     state='readonly',width=30).pack(anchor='w',pady=(0,5))
        ttk.Label(frame,text='Search authorised saved logs for general writing style. '
                  'Luna remains its own AI character, not the recorded player.',
                  style='Panel.TLabel',wraplength=720).pack(anchor='w')
        style_row=ttk.Frame(frame,style='Panel.TFrame')
        style_row.pack(fill='x',pady=(5,4))
        self._local_group_style_picker=ttk.Combobox(style_row,
            textvariable=self._local_group_style_user,width=35)
        self._local_group_style_picker.pack(side='left')
        self._local_group_style_picker.bind('<KeyRelease>',self._local_group_filter_styles)
        ttk.Button(style_row,text='Refresh names',
                   command=self._local_group_refresh_styles).pack(side='left',padx=6)
        ttk.Checkbutton(frame,text='I have permission to use these chat samples',
                        variable=self._local_group_style_authorized).pack(anchor='w')
        ttk.Label(frame,text='Custom fictional personality (up to 400 characters)',
                  style='Panel.TLabel').pack(anchor='w',pady=(5,2))
        ttk.Entry(frame,textvariable=self._local_group_custom_style,width=65).pack(anchor='w',pady=(0,5))
        ttk.Button(frame,text='Apply personality',
                   command=self._local_group_apply_style).pack(anchor='w',pady=(0,5))
        ttk.Label(frame,textvariable=self._local_group_style_status,style='Panel.TLabel',
                  wraplength=720).pack(anchor='w',pady=(0,12))
        self._local_group_refresh_styles()
        ttk.Label(frame,text='GROUP CHAT TRANSCRIPT (manual test)',
                  style='Panel.TLabel').pack(anchor='w')
        self.responder_group_input=tk.Text(frame,height=8,wrap='word',
            font=('Consolas',11),bg=p['field'],fg=p['text'],
            insertbackground=p['text'],relief='flat')
        self.responder_group_input.pack(fill='x',pady=(5,8))
        self.responder_group_input.insert('1.0',
            'Alex: anyone want to play a game?\n'
            'Casey: sure, what game?\n'
            'Alex: Luna, any ideas?')
        controls=ttk.Frame(frame,style='Panel.TFrame')
        controls.pack(fill='x',pady=(0,12))
        self._local_group_button=ttk.Button(controls,text='Test local group chat',
                    command=self._responder_local_group_test)
        self._local_group_button.pack(side='left')
        ttk.Label(controls,textvariable=self._local_group_status,
                  style='Panel.TLabel').pack(side='left',padx=10)
        ttk.Label(frame,text='LOCAL AI ACTIVITY',
                  style='Panel.TLabel').pack(anchor='w')
        self._local_group_output=tk.Text(frame,height=10,wrap='word',
            state='disabled',font=('Consolas',11),bg=p['field'],fg=p['text'],
            insertbackground=p['text'],relief='flat')
        self._local_group_output.pack(fill='x',pady=(5,8))

    def _local_group_save_participation(self,event=None):
        self.config['local_group_participation']=self._local_group_participation.get()
        self.save()

    def _local_group_refresh_styles(self):
        sources={}
        for folder in (self._responder_app_dir/'persona_logs'/'users',
                       self._responder_style_directory(),
                       Path(__file__).resolve().parent/'chat_logs'/'users',
                       self._responder_app_dir/'chat_logs'/'users'):
            for name in list_style_usernames(folder):
                sources.setdefault(name.casefold(),(name,Path(folder)))
        self._local_group_style_sources=sources
        self._local_group_filter_styles()

    def _local_group_filter_styles(self,event=None):
        names=[name for name,_ in self._local_group_style_sources.values()]
        query=self._local_group_style_user.get() if event is not None else ''
        self._local_group_style_picker.configure(
            values=matching_style_usernames(names,query,limit=80))

    def _local_group_apply_style(self):
        if self._local_group_running or self._local_group_live_enabled:
            self._local_group_style_status.set('Stop live replies and finish tests before changing style.')
            return
        mode=self._local_group_style_mode.get()
        profile={}
        custom=''
        if mode=='Saved chat-log style':
            if not self._local_group_style_authorized.get():
                self._local_group_style_status.set('Confirm permission to use the selected samples.')
                return
            selected=self._local_group_style_sources.get(
                self._local_group_style_user.get().strip().casefold())
            if selected is None:
                self._local_group_style_status.set('Select a saved log name first.')
                return
            name,folder=selected
            try:
                profile=local_group_style_profile(folder,name)
            except ValueError as exc:
                self._local_group_style_status.set(str(exc))
                return
            status=(str(profile['sample_count'])+' samples analysed. '+
                    local_group_style_description(profile))
        elif mode=='Custom personality':
            custom=self._local_group_custom_style.get().strip()
            if not custom or len(custom)>400:
                self._local_group_style_status.set('Enter 1–400 characters for a fictional personality.')
                return
            status='Custom fictional personality applied.'
        else:
            status='Default Luna personality.'
        self._local_group_style_profile=profile
        self._local_group_applied_custom_style=custom
        self._local_group_style_status.set(status)
        # Keep only general numeric traits, never copied messages or identities.
        self.config['local_group_style_profile']=profile
        self.config['local_group_custom_style']=custom
        self.save()

    def _local_group_log(self,line):
        self._local_group_output.configure(state='normal')
        self._local_group_output.insert('end',time.strftime('%H:%M:%S')+'  '+line+'\n')
        self._local_group_output.see('end')
        if int(self._local_group_output.index('end-1c').split('.')[0])>250:
            self._local_group_output.delete('1.0','51.0')
        self._local_group_output.configure(state='disabled')

    def _local_group_stop_live(self,reason):
        was_enabled=self._local_group_live_enabled
        self._local_group_live_enabled=False
        self._local_group_live_var.set(False)
        self._local_group_motto_var.set(False)
        self._local_group_epoch+=1
        self._local_group_context.clear()
        self._local_group_recent_sends.clear()
        self._local_group_pending=False
        if was_enabled:
            self._local_group_status.set(reason)
            self._local_group_log(reason)

    def _local_group_toggle_live(self):
        if not self._local_group_live_var.get():
            self._local_group_stop_live('Local Group AI OFF.')
            return
        if self.responder.enabled or getattr(self,'_multi_persona_runs',{}):
            self._local_group_live_var.set(False)
            self._local_group_status.set('Stop the original or multi-account AI responder first.')
            return
        if not self.packet_started or not self._habbo_session_connected:
            self._local_group_live_var.set(False)
            self._local_group_status.set('Connect Habbo AIR through G-Earth first.')
            return
        self._local_group_epoch+=1
        self._local_group_context.clear()
        self._local_group_recent_sends.clear()
        self._local_group_pending=False
        self._local_group_live_enabled=True
        self._local_group_status.set('Live ON. Waiting for public room chat and capture.')
        self._local_group_log('Live ON — AI disclosure by avatar motto or message prefix.')

    @staticmethod
    def _local_group_echo_key(body):
        key=' '.join(str(body or '').split()).casefold()
        for prefix in ('[ai luna]','luna (ai):','luna:','[ai]'):
            if key.startswith(prefix):
                key=key[len(prefix):].strip()
                break
        return key

    def _local_group_observe(self,name,body,chat_type):
        if not self._local_group_live_enabled or chat_type in (1,12):
            return
        name=str(name).replace('\r',' ').replace('\n',' ').strip()[:80]
        body=str(body).replace('\r',' ').replace('\n',' ').strip()[:500]
        if not name or not body:
            return
        own=str(self._own_name or '').strip().casefold()
        if not own or name.casefold()==own:
            return
        if name.casefold() in ('luna (ai)','[ai luna]') or body.casefold().startswith(
                ('[ai luna]','luna (ai):','[ai]')):
            return
        # AIR can echo sent chat under a fallback or stale speaker name.
        # Ignore exact normalized recent outgoing text even without a prefix.
        now=time.monotonic()
        self._local_group_recent_sends=[(stamp,key) for stamp,key in self._local_group_recent_sends
                                       if now-stamp<=45]
        key=self._local_group_echo_key(body)
        if any(key==sent for _,sent in self._local_group_recent_sends):
            self._local_group_log('Ignored recent outgoing chat echo.')
            return
        if name.casefold()=='habbo':
            return
        self._local_group_context.append(name+': '+body)
        self._local_group_context=self._local_group_context[-100:]
        while sum(len(line)+1 for line in self._local_group_context)>6000:
            self._local_group_context.pop(0)
        self._local_group_pending=True

    def _responder_local_group_test(self):
        if self._local_group_running or self._local_group_live_enabled:
            self._local_group_status.set('Turn live replies off before testing.')
            return
        transcript=self.responder_group_input.get('1.0','end-1c').strip()
        if not transcript or len(transcript)>6000:
            self._local_group_status.set('Enter a fictional transcript of 1–6000 characters.')
            return
        self._local_group_start(transcript,False)

    def _local_group_start(self,transcript,live):
        self._local_group_running=True
        self._local_group_button.configure(state='disabled')
        self._local_group_status.set('Running Qwen + Luna locally...')
        threading.Thread(target=self._local_group_worker,
                         args=(transcript,live,self._local_group_epoch,time.monotonic(),
                               self._own_name if live else 'Luna',
                               dict(self._local_group_style_profile),
                               self._local_group_applied_custom_style,
                               self._local_group_participation.get()),
                         daemon=True).start()

    def _local_group_worker(self,transcript,live,epoch,started,avatar_name,profile,custom,participation):
        diagnostics=[]
        try:
            reply=generate_local_group_preview(transcript,avatar_name=avatar_name,
                                               report=diagnostics.append,
                                               style_profile=profile,custom_style=custom,
                                               participation=participation)
            self._local_group_results.put((reply,None,live,epoch,started,diagnostics))
        except Exception as exc:
            self._local_group_results.put((None,str(exc)[:250],live,epoch,started,diagnostics))

    def _local_group_tick(self):
        try:
            reply,problem,live,epoch,started,diagnostics=self._local_group_results.get_nowait()
        except queue.Empty:
            pass
        else:
            self._local_group_running=False
            self._local_group_button.configure(state='normal')
            if not live or (self._local_group_live_enabled and epoch==self._local_group_epoch):
                for diagnostic in diagnostics:
                    self._local_group_log(diagnostic)
            if not live:
                self._local_group_status.set('Preview error' if problem else 'Preview complete')
                self._local_group_log('ERROR: '+problem if problem else
                    'Luna: '+reply if reply else 'SKIP — no valid reply')
            elif self._local_group_live_enabled and epoch==self._local_group_epoch:
                if problem:
                    self._local_group_log('ERROR: '+problem)
                    self._local_group_stop_live('Local inference error; live replies OFF.')
                elif not reply:
                    self._local_group_log('SKIP — no suitable reply')
                elif (time.monotonic()-started<=60 and self._habbo_session_connected
                      and self._own_name and not self.responder.enabled
                      and self._responder_chat_template is not None):
                    outgoing=(reply[:140] if self._local_group_motto_var.get()
                              else '[AI Luna] '+reply[:130])
                    self._local_group_recent_sends.append(
                        (time.monotonic(),self._local_group_echo_key(outgoing)))
                    self._local_group_recent_sends=self._local_group_recent_sends[-16:]
                    outcome=self._send_public_chat(outgoing)
                    self._local_group_log(outgoing+' | '+outcome)
                    if outcome.startswith('Not sent:'):
                        self._local_group_stop_live('Send failed; live replies OFF.')
                    else:
                        # Messages received before this send are already part of the turn.
                        # Only a fresh external chat event after the send can trigger another turn.
                        self._local_group_pending=False
                        self._local_group_context.append('Luna (AI): '+reply[:130])
                        self._local_group_context=self._local_group_context[-100:]
                        while sum(len(line)+1 for line in self._local_group_context)>6000:
                            self._local_group_context.pop(0)
                else:
                    self._local_group_log('SKIP — stale or disconnected reply')
                if self._local_group_live_enabled:
                    self._local_group_status.set('Live ON — listening')
        if not self._local_group_live_enabled:
            return
        if self.responder.enabled or not self._habbo_session_connected:
            self._local_group_stop_live('Another responder active or disconnected.')
            return
        if not self._own_name or self._responder_chat_template is None:
            self._local_group_status.set('Waiting for own identity and manual public chat capture.')
            return
        now=time.monotonic()
        if (self._local_group_running or not self._local_group_pending
            or len(self._local_group_context)<2 or now-self._local_group_last_attempt<10):
            return
        self._local_group_pending=False
        self._local_group_last_attempt=now
        self._local_group_log(f'Analysing {len(self._local_group_context)} room messages')
        self._local_group_start('\n'.join(self._local_group_context),True)

    def _responder_apply(self):
        self._responder_generation+=1
        self._responder_scheduled_send=None
        self.responder.running=False
        self._responder_test_running=False
        self._responder_read_personality()
        self._responder_commit_reply_speed()
        self.responder.fixed_target=''
        self.responder.target_mode=self.responder_target_mode_var.get()
        self.responder.selected_users=self.responder_target_var.get().strip()
        self.responder.reset_room()
        valid_selection=(self.responder.target_mode!='Selected users'
                         or bool(selected_usernames(self.responder.selected_users)))
        gpt4chan_preview=False
        self.responder_gpt4chan_var.set(False)
        if gpt4chan_preview:
            self.responder_enabled_var.set(False)
            self._responder_last_draft=None
        self.responder.enabled=(
            bool(self.responder_enabled_var.get()) and valid_selection
            and not gpt4chan_preview)
        # Enabling the responder means replying through G-Earth—no separate
        # auto-send switch that could silently leave it in preview mode.
        self.responder_send_var.set(self.responder.enabled)
        if self.responder.enabled and getattr(self,'_multi_persona_runs',{}):
            self._multi_persona_stop()
        if self.responder.enabled and self._local_group_live_enabled:
            self._local_group_stop_live('Original responder enabled; Local Group AI OFF.')
        if not valid_selection:
            self.responder_enabled_var.set(False)
            self.responder_status_var.set(
                'Tick at least one room player, or choose Everyone.')
        self.config.update(
            responder_persona=self.responder.persona,
            responder_style_mode=self.responder.style_mode,
            responder_personality=self.responder.personality,
            responder_target_mode=self.responder.target_mode,
            responder_targets=self.responder.selected_users,
            responder_target='',
            responder_rotation=False,
            responder_capture=True,
            background_public_chat_logging=True,
            responder_log_dir=str(self.responder.log_dir),
            responder_reply_interval=self.responder.reply_cooldown_seconds,
            responder_gpt4chan_preview=bool(gpt4chan_preview),
        )
        self.save()
        if valid_selection:
            state='ON' if self.responder.enabled else 'OFF'
            self.responder_status_var.set(
                f'AI {state} | {self._responder_mode_display()} | '+
                ('Everyone in room' if self.responder.target_mode=='Everyone'
                 else self.responder.selected_users))
        self._responder_log('Settings applied. AI '+(
            'ON (sending through G-Earth)' if self.responder.enabled
            else 'OFF')+'.')
        self._responder_update_logging_status()
        if gpt4chan_preview:
            self.responder_status_var.set('GPT-4chan ON — local preview only. Live AI OFF.')

    def _responder_test_reply(self):
        """Test current unsaved personality settings with no game send side effects."""
        if self._responder_test_running:
            self.responder_status_var.set('A preview request is already running.')
            return
        self._responder_read_personality()
        payload=self.responder.test_payload(
            self.responder_test_user_var.get(),self.responder_test_message_var.get())
        if 'error' in payload:
            self.responder_status_var.set(payload['error'])
            return
        self._responder_test_running=True
        model=self.responder_model_var.get().strip() or 'gpt-5-mini'
        self.responder_status_var.set('Generating test preview. No Habbo send will occur.')
        self._responder_log('TEST input: '+payload['target']+': '+
                            payload['new_messages'][0]['message'])
        threading.Thread(target=self._responder_worker,
                         args=(payload,model,self._responder_generation,True),
                         daemon=True).start()

    def _responder_capture_report(self, message):
        """Bound diagnostic noise; send UI updates through the packet queue."""
        seen=self._responder_capture_diagnostics
        if message not in seen and len(seen)<24:
            seen.add(message)
            self._packet_put(('responder_capture_diagnostic',message))

    def _responder_check_capture(self):
        """Explain the live Chat capture status without sending any packets."""
        if not self.packet_started or not self._habbo_session_connected:
            result=('G-Earth game session is not connected. '
                    'Connect Habbo AIR through Packet Viewer first.')
        elif self._responder_chat_template is not None:
            result='READY: the outgoing Chat format was learned from G-Earth.'
        elif self._responder_outgoing_seen:
            result=('G-Earth is observing outgoing packets, but has not '
                    'identified a named public Chat packet. Send an ordinary '
                    'public message, then check Packet Viewer / G-Earth packet '
                    'names if it still fails.')
        else:
            result=('G-Earth is connected, but no outgoing packet has been '
                    'observed while AI was enabled. Type a normal public '
                    'message into Habbo AIR.')
        self._responder_capture_diagnostics.clear()
        self.responder_status_var.set(result)
        self._responder_log(result)

    def _responder_stop_all(self):
        self._multi_persona_stop()
        self._local_group_stop_live('Local Group AI OFF.')
        self._responder_stop()

    def _responder_stop(self):
        self.responder_enabled_var.set(False)
        self.responder_send_var.set(False)
        self._responder_apply()

    def _responder_send(self,reply):
        if getattr(self,'responder_gpt4chan_var',None) is not None and self.responder_gpt4chan_var.get():
            return 'Not sent: GPT-4chan mode is preview only.'
        return self._send_public_chat(reply)

    def _send_public_chat(self,reply):
        if (not self.packet_started or not self._habbo_session_connected
            or self.packet_extension is None):
            return 'Not sent: connect Habbo through G-Earth first.'
        expr=chat_expression_from_template(self._responder_chat_template,reply)
        if expr is None:
            if self._responder_outgoing_seen:
                return ('Not sent: outgoing packets were seen, but G-Earth '
                        'did not identify the public Chat packet. '
                        'Check G-Earth packet names or click Check G-Earth chat capture.')
            return 'Not sent: type one normal public Habbo chat line to learn its format.'
        try:
            ext=self.packet_extension
            packet=ext.string_to_packet(expr)
            if packet is None or packet.is_incomplete_packet() or packet.is_corrupted():
                raise ValueError('G-Earth could not decode the observed Chat packet.')
            if ext.send_to_server(packet) is False:
                raise ValueError('G-Earth rejected the packet.')
            return 'Send requested through connected G-Earth session.'
        except Exception as exc:
            return 'Not sent: '+str(exc)[:160]

    def _responder_send_latest(self):
        if not self._responder_last_draft:
            self.responder_status_var.set('No draft yet. Enable AI to generate from new chat.')
            return
        outcome=self._responder_send(self._responder_last_draft)
        self.responder_status_var.set(outcome)
        self._responder_log(outcome)

    def _responder_worker(self,payload,model,generation,test=False,gpt4chan=False):
        try:
            if gpt4chan:
                if not test:
                    raise ValueError('GPT-4chan is preview only.')
                reply=generate_gpt4chan_preview(payload['sample'])
            else:
                reply=generate_persona_reply(payload,model=model)
            self._responder_results.put((generation,reply,None,test))
        except Exception as exc:
            self._responder_results.put((generation,None,str(exc)[:200],test))

    def _responder_tick(self):
        if hasattr(self,'_multi_persona_runs'):self._multi_persona_tick()
        self._local_group_tick()
        self._safety_review_tick()
        now=time.monotonic()
        if now-self._responder_last_room_refresh>=2.0:
            self._responder_last_room_refresh=now
            self._responder_refresh_room_users()
        self._responder_refresh_instructions()
        if self.responder.is_temporarily_afk() and self._responder_scheduled_send:
            self._responder_scheduled_send=None
            self._responder_log('Delayed AI send cancelled because AFK is active.')
        for _ in range(6):
            try:
                generation,reply,error,test=self._responder_results.get_nowait()
            except queue.Empty:
                break
            if generation!=self._responder_generation:
                continue
            if test:
                self._responder_test_running=False
                if error:
                    self.responder_status_var.set('Test error: '+error)
                    self._responder_log('TEST ERROR '+error)
                else:
                    text=reply or '(AI returned SKIP)'
                    self.responder_status_var.set('Test preview complete. Nothing was sent.')
                    self._responder_log('TEST PREVIEW '+text)
                continue
            self.responder.running=False
            if not self.responder.enabled or self.responder.is_temporarily_afk():
                continue
            if error:
                self.responder_status_var.set('AI error: '+error)
                self._responder_log('ERROR '+error)
            elif not reply:
                self.responder_status_var.set('SKIP — no natural reply needed.')
                self._responder_log('SKIP')
            elif self.responder.is_repeated_question(reply):
                self._responder_log('SKIP repeated question: '+reply)
            else:
                self.responder.remember_reply(reply)
                self._responder_last_draft=reply
                self._responder_log('LIVE DRAFT '+reply)
                if self.responder_send_var.get():
                    delay=self.responder.temporary_send_delay()
                    if delay:
                        self._responder_scheduled_send=(
                            time.monotonic()+delay,reply,generation)
                        self.responder_status_var.set(
                            f'Slow typing active: sending after {int(delay)}s '
                            '(one full G-Earth chat packet).')
                        self._responder_log(
                            f'Slow-send scheduled: {int(delay)} second delay.')
                    else:
                        outcome=self._responder_send(reply)
                        self.responder_status_var.set(outcome)
                        self._responder_log(outcome)
                else:
                    self.responder_status_var.set('Live draft ready (preview mode).')
        if self._responder_scheduled_send:
            due,reply,generation=self._responder_scheduled_send
            if time.monotonic()>=due:
                self._responder_scheduled_send=None
                if (generation==self._responder_generation and
                        self.responder.enabled and
                        self.responder_send_var.get() and
                        not self.responder.is_temporarily_afk()):
                    outcome=self._responder_send(reply)
                    self.responder_status_var.set(outcome)
                    self._responder_log(outcome)
            else:
                # Prevent overlapping requests from stacking multiple sends.
                return
        if not self.responder.enabled or self.responder.is_temporarily_afk():
            return
        payload=self.responder.pop_ready()
        if not payload:
            return
        if 'error' in payload:
            self.responder_status_var.set(payload['error'])
            return
        generation=self._responder_generation
        model=self.responder_model_var.get().strip() or 'gpt-5-mini'
        self._responder_log('Live decision for '+payload['target']+
                            ' | '+('Chat persona simulation' if
                                   payload['style_mode']=='Chat-log style'
                                   else payload['style_mode']))
        threading.Thread(target=self._responder_worker,
                         args=(payload,model,generation,False),daemon=True).start()
