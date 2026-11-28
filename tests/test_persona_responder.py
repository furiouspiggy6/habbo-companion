"""Offline regression checks for opt-in AI persona responder."""
from pathlib import Path
import ast
import unittest.mock
import tempfile
import runpy
import time
import unittest
from persona_responder import (
    PersonaResponder, chat_expression_from_template, observed_public_chat_template,
    clean_model_reply, safe_persona_filename, parse_style_message,
    selected_usernames, DEFAULT_PERSONALITY, generate_persona_reply,
    list_style_usernames, matching_style_usernames,
    clamp_reply_interval, DEFAULT_REPLY_INTERVAL_SECONDS,
    parse_temporary_instruction, personality_fields,
    generate_local_group_preview, LOCAL_GROUP_GATE_MODEL, LOCAL_GROUP_REPLY_MODEL,
    local_group_style_profile, local_group_style_description, classify_safety_review,
)

class PersonaResponderTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.bot = PersonaResponder(Path(self.temp.name))
        (Path(self.temp.name)/"Mario35.txt").write_text(
            "[12:01] Mario35: hey there\n[12:02] Mario35: what you up to\n",
            encoding="utf-8"
        )

    def test_safety_review_preserves_original_evidence_without_submitting(self):
        source=(Path(__file__).resolve().parents[1]/'persona_responder_ui.py').read_text(encoding='utf-8')
        tree=ast.parse(source)
        mixin=next(node for node in tree.body if isinstance(node,ast.ClassDef))
        methods={node.name:ast.get_source_segment(source,node)
                 for node in mixin.body if isinstance(node,ast.FunctionDef)}
        self.assertIn('append((name,category,arrived,body,context))',methods['_safety_review_tick'])
        self.assertIn('Original captured message: ',methods['_safety_review_show_incident'])
        self.assertIn('clipboard_append',methods['_safety_review_copy_reference'])
        for name,method in methods.items():
            if name.startswith('_safety_review_'):
                self.assertNotIn('_send_public_chat',method)
                self.assertNotIn('send_to_server',method)

    def test_safety_review_uses_strict_categories(self):
        with unittest.mock.patch("persona_responder._local_group_generate",return_value="NONE"):
            self.assertIsNone(classify_safety_review("ordinary banter"))
        with unittest.mock.patch("persona_responder._local_group_generate",return_value="THREAT"):
            self.assertEqual(classify_safety_review("synthetic safety test"),"Explicit threat of violence")
        with unittest.mock.patch("persona_responder._local_group_generate",return_value="THREAT because reasons"):
            self.assertIsNone(classify_safety_review("synthetic safety test"))

    def test_local_group_preview_skips_without_generating(self):
        with unittest.mock.patch("persona_responder._local_group_generate", return_value="SKIP") as call:
            self.assertIsNone(generate_local_group_preview("A: hi B\nB: hi A"))
            self.assertEqual(call.call_count,1)
            self.assertEqual(call.call_args.args[0],LOCAL_GROUP_GATE_MODEL)

    def test_local_group_preview_uses_luna_only_after_gate(self):
        with unittest.mock.patch("persona_responder._local_group_generate", side_effect=["SPEAK","yeah sure"]) as call:
            self.assertEqual(generate_local_group_preview("A: hi\nB: Luna, wanna play?"),"yeah sure")
            self.assertEqual(call.call_count,2)
            self.assertEqual(call.call_args.args[0],LOCAL_GROUP_REPLY_MODEL)
            self.assertTrue(call.call_args.kwargs["raw"])
            self.assertIn("<|im_start|>luna",call.call_args.args[1])

    def test_local_group_preview_rejects_other_speakers(self):
        with unittest.mock.patch("persona_responder._local_group_generate", side_effect=["SPEAK","Alex: what game?"]):
            diagnostics=[]
            self.assertIsNone(generate_local_group_preview(
                "Alex: hi\nCasey: Luna, any ideas?",report=diagnostics.append))
            self.assertIn("Luna returned another speaker's line",diagnostics)

    def test_local_group_strips_redundant_ai_labels(self):
        for output in ("Luna (AI): i dont know", "[AI Luna] i dont know",
                       "LUNA (ai): Luna: i dont know", "AI Luna: i dont know",
                       "[AI] Luna (AI): i dont know"):
            with self.subTest(output=output), unittest.mock.patch(
                    "persona_responder._local_group_generate",side_effect=["SPEAK",output]):
                self.assertEqual(generate_local_group_preview(
                    "Alex: hi\nCasey: Luna, any ideas?"),"i dont know")
        for output in ("Luna (AI):", "Luna (AI): Alex: hi", "Alex (AI): hi"):
            with self.subTest(output=output), unittest.mock.patch(
                    "persona_responder._local_group_generate",side_effect=["SPEAK",output]):
                self.assertIsNone(generate_local_group_preview(
                    "Alex: hi\nCasey: Luna, any ideas?"))

    def test_local_group_preview_cleans_own_label(self):
        with unittest.mock.patch("persona_responder._local_group_generate", side_effect=["SPEAK","luna: maybe chess?\nAlex: sure"]):
            self.assertEqual(generate_local_group_preview("Alex: hi\nCasey: Luna, any ideas?"),"maybe chess?")

    def test_local_group_ignores_own_chat_and_recent_echoes(self):
        from types import SimpleNamespace
        source=(Path(__file__).resolve().parents[1]/'persona_responder_ui.py').read_text(encoding='utf-8')
        tree=ast.parse(source)
        mixin=next(node for node in tree.body if isinstance(node,ast.ClassDef))
        names={'_local_group_observe','_local_group_echo_key'}
        isolated=ast.ClassDef(name='EchoTest',bases=[],keywords=[],decorator_list=[],
            body=[node for node in mixin.body if isinstance(node,ast.FunctionDef) and node.name in names])
        namespace={'time':time}
        exec(compile(ast.fix_missing_locations(ast.Module(body=[isolated],type_ignores=[])),'<echo-test>','exec'),namespace)
        bot=namespace['EchoTest']()
        bot._local_group_live_enabled=True
        bot._own_name=' MyAvatar '
        bot._local_group_context=[]
        bot._local_group_pending=False
        bot._local_group_log=lambda text:None
        bot._local_group_recent_sends=[(time.monotonic(),'i dont know')]
        for name,body in [('MyAvatar','own manual chat'),('Habbo','i dont know'),
                          ('StaleName','I  dont know'),('Luna (AI)','new line')]:
            bot._local_group_observe(name,body,0)
            self.assertFalse(bot._local_group_pending)
        self.assertEqual(bot._local_group_context,[])
        bot._local_group_observe('OtherPlayer','what game?',0)
        self.assertTrue(bot._local_group_pending)
        self.assertEqual(bot._local_group_context,['OtherPlayer: what game?'])

    def test_local_group_live_path_uses_public_chat_and_identity(self):
        source=(Path(__file__).resolve().parents[1]/'persona_responder_ui.py').read_text(encoding='utf-8')
        tree=ast.parse(source)
        mixin=next(node for node in tree.body if isinstance(node,ast.ClassDef))
        methods={node.name:ast.get_source_segment(source,node)
                 for node in mixin.body if isinstance(node,ast.FunctionDef)}
        self.assertIn("chat_type in (1,12)",methods['_local_group_observe'])
        self.assertIn("name.casefold()==own",methods['_local_group_observe'])
        self.assertIn("'[AI Luna] '",methods['_local_group_tick'])
        self.assertIn("reply[:140] if self._local_group_motto_var.get()",methods['_local_group_tick'])
        self.assertIn("self._local_group_motto_var.set(False)",methods['_local_group_stop_live'])
        self.assertIn("epoch==self._local_group_epoch",methods['_local_group_tick'])
        self.assertIn("self._send_public_chat(outgoing)",methods['_local_group_tick'])
        self.assertIn("self._local_group_recent_sends.append",methods['_local_group_tick'])
        self.assertIn("self._local_group_pending=False",methods['_local_group_tick'])
        self.assertIn("now-self._local_group_last_attempt<10",methods['_local_group_tick'])

    def test_local_group_gate_knows_avatar_and_reports_stages(self):
        diagnostics=[]
        with unittest.mock.patch("persona_responder._local_group_generate", side_effect=["SPEAK.","yeah sure"]) as call:
            self.assertEqual(generate_local_group_preview(
                "A: hi\nB: BotAvatar, wanna play?",avatar_name="BotAvatar",
                report=diagnostics.append),"yeah sure")
            self.assertIn("BotAvatar",call.call_args_list[0].args[1])
            self.assertEqual(diagnostics,["Qwen chose SPEAK","Luna drafted a reply"])

    def test_local_group_participation_focuses_gate_on_recent_chat(self):
        transcript="\n".join("A: historical "+str(i) for i in range(30))+"\nB: how is everyone?"
        with unittest.mock.patch("persona_responder._local_group_generate",side_effect=["SPEAK","pretty good"]) as call:
            self.assertEqual(generate_local_group_preview(transcript,participation="Talkative"),"pretty good")
            gate=call.call_args_list[0].args[1]
            self.assertIn("Prefer SPEAK",gate)
            self.assertIn("how is everyone?",gate)
            self.assertNotIn("historical 0",gate)
            self.assertNotIn("historical 0",call.call_args_list[1].args[1])
        with unittest.mock.patch("persona_responder._local_group_generate",return_value="SKIP") as call:
            self.assertIsNone(generate_local_group_preview(transcript,participation="Quiet"))
            self.assertIn("Speak mainly when directly addressed",call.call_args.args[1])
        with unittest.mock.patch("persona_responder._local_group_generate",return_value="SKIP") as call:
            self.assertIsNone(generate_local_group_preview(transcript,participation="Talkative"))
            self.assertEqual(call.call_count,1)

    def test_local_group_invalid_gate_does_not_generate(self):
        diagnostics=[]
        with unittest.mock.patch("persona_responder._local_group_generate", return_value="Maybe") as call:
            self.assertIsNone(generate_local_group_preview(
                "A: hi\nB: anyone here?",report=diagnostics.append))
            self.assertEqual(call.call_count,1)
            self.assertEqual(diagnostics,["Qwen returned an invalid decision"])

    def test_local_group_style_uses_aggregate_traits_only(self):
        path=Path(self.temp.name)/"StyleUser.txt"
        path.write_text("\n".join("[12:00] StyleUser: lol u good?" for _ in range(8)),encoding="utf-8")
        profile=local_group_style_profile(self.temp.name,"StyleUser")
        self.assertEqual(profile["sample_count"],8)
        self.assertEqual(profile["lowercase_percent"],100)
        self.assertNotIn("StyleUser",str(profile))
        self.assertNotIn("lol u good?",str(profile))
        self.assertIn("lowercase",local_group_style_description(profile))
        with unittest.mock.patch("persona_responder._local_group_generate",side_effect=["SPEAK","yeah sure"]) as call:
            self.assertEqual(generate_local_group_preview("A: hi\nB: Luna, wanna play?",style_profile=profile),"yeah sure")
            self.assertIn("lowercase",call.call_args.args[1])
            self.assertNotIn("StyleUser",call.call_args.args[1])

    def test_local_group_preview_invalid_input(self):
        with unittest.mock.patch("persona_responder._local_group_generate") as call:
            with self.assertRaises(ValueError):
                generate_local_group_preview("one line")
            call.assert_not_called()

    def test_public_logging_enabled_even_when_ai_off_and_custom_mode(self):
        self.assertFalse(self.bot.enabled)
        self.assertTrue(self.bot.save_history)
        self.assertEqual(self.bot.style_mode,'Custom personality')
        self.assertTrue(self.bot.record_public_message(
            'popbrocks','hello ppl',now=1700000000))
        self.assertTrue(self.bot.record_public_message(
            'visitor-6w-3-8','wbu?',now=1700000001))
        self.assertTrue(self.bot.record_public_message(
            'popbrocks','lol yep',now=1700000002))
        folder=Path(self.temp.name)
        lines=(folder/'popbrocks.txt').read_text(
            encoding='utf-8').splitlines()
        self.assertEqual(len(lines),2)
        self.assertTrue(lines[0].endswith('] popbrocks: hello ppl'))
        self.assertTrue(lines[1].endswith('] popbrocks: lol yep'))
        self.assertTrue((folder/'visitor-6w-3-8.txt').is_file())
        self.assertEqual(self.bot.logged_messages,3)
        self.assertFalse(self.bot.running)

    def test_archive_directory_independent_from_style_source(self):
        with tempfile.TemporaryDirectory() as storage:
            archive=Path(storage)/'persona_logs'/'users'
            self.bot.archive_dir=archive
            self.bot.log_dir=Path(storage)/'old_logs'/'users'
            self.bot.log_dir.mkdir(parents=True)
            self.bot.style_mode='Custom personality'
            self.assertTrue(self.bot.record_public_message(
                'Cheesecake','hello room',now=1700000003))
            self.assertTrue((archive/'Cheesecake.txt').is_file())
            self.assertFalse((self.bot.log_dir/'Cheesecake.txt').exists())
            self.assertEqual(self.bot.log_dir.name,'users')

    def test_chat_logging_keeps_owners_public_chat_and_ignores_whispers(self):
        folder=Path(self.temp.name)
        self.assertTrue(self.bot.record_public_message(
            'dan_alt100','this is my own chat',chat_type=0))
        self.assertFalse(self.bot.record_public_message(
            'popbrocks','secret whisper',chat_type=1))
        self.assertFalse(self.bot.record_public_message(
            'popbrocks','also private',chat_type=12))
        self.assertTrue((folder/'dan_alt100.txt').is_file())
        self.assertFalse((folder/'popbrocks.txt').exists())
        self.bot.observe('popbrocks','public reply',own_name='dan_alt100',now=12)
        self.assertFalse((folder/'popbrocks.txt').exists(),
                         'AI observation must not write duplicate log entries')
        self.bot.save_history=False
        self.assertFalse(self.bot.record_public_message(
            'popbrocks','disabled logging',chat_type=0))
        self.assertFalse((folder/'popbrocks.txt').exists())

    def test_background_archives_offscreen_public_chat_before_visual_filter(self):
        scope=runpy.run_path(
            str(Path(__file__).resolve().parents[1]/'Habbo_Companion.pyw'),
            run_name='habbo_companion_test')
        App=scope['ChatOverlayApp']
        class Fake:
            config={'visible_only':True}
            whisper_hints=[]
            def __init__(self,bot):
                self.responder=bot
                self._responder_room_speakers={}
                self.updates=0
            def _responder_update_logging_status(self):
                self.updates+=1
        dummy=Fake(self.bot)
        App.handle_message(dummy,{
            'name':'Cheesecake','text':'off screen room chat','chatType':0,
            'x':-40,'y':-40,'sw':800,'sh':600,
        })
        self.assertTrue((Path(self.temp.name)/'Cheesecake.txt').is_file(),
                        'Visibility filter must not suppress background logging')
        self.assertEqual(dummy.updates,1)
        self.assertIn('cheesecake',dummy._responder_room_speakers)
        self.assertEqual(dummy._responder_room_speakers['cheesecake'][0],
                         'Cheesecake')
        App.handle_message(dummy,{
            'name':'MaraGene','text':'private whisper','chatType':1,
            'x':-40,'y':-40,'sw':800,'sh':600,
        })
        self.assertFalse((Path(self.temp.name)/'MaraGene.txt').exists())
        # The G-Earth whisper hint fallback also protects unlabeled whispers.
        dummy.whisper_hints=[(time.time(),'fallback whisper')]
        App.handle_message(dummy,{
            'name':'MaraGene','text':'fallback whisper',
            'x':-40,'y':-40,'sw':800,'sh':600,
        })
        self.assertFalse((Path(self.temp.name)/'MaraGene.txt').exists())
        self.assertEqual(dummy.updates,3)
        self.assertNotIn('maragene',dummy._responder_room_speakers,
                         'Private chat must not appear in room-target suggestions')

    def test_disabled_by_default(self):
        self.bot.observe("someone", "hi", now=5.0)
        self.assertIsNone(self.bot.pop_ready(now=6.0))

    def test_dynamic_target_lock_and_release(self):
        self.bot.enabled=True
        self.bot.target_mode="First active speaker"
        self.bot.observe("Alice","hi",now=10.0)
        self.bot.observe("Bob","test",now=11.0)
        self.assertEqual(self.bot.active_target,"Alice")
        out=self.bot.pop_ready(now=12.0)
        self.assertEqual(out["target"],"Alice")
        self.bot.running=False
        self.bot.observe("Bob","another",now=72.0)
        self.assertEqual(self.bot.active_target,"Bob")

    def test_fixed_target_only(self):
        self.bot.enabled=True
        self.bot.target_mode="Selected users"
        self.bot.selected_users="Alice"
        self.bot.observe("Bob","hi",now=10.0)
        self.assertIsNone(self.bot.pop_ready(now=12.0))
        self.bot.observe("Alice","hi",now=13.0)
        self.assertEqual(self.bot.pop_ready(now=14.0)["target"],"Alice")

    def test_dan_blocked_and_whispers_ignored(self):
        self.bot.enabled=True
        self.bot.observe("Dan2","hi",now=10.0)
        self.bot.observe("Alice","private",chat_type=1,now=11.0)
        self.assertIsNone(self.bot.pop_ready(now=13.0))
        self.bot.observe("Alice","public",now=14.0)
        self.assertEqual(self.bot.pop_ready(now=15.0)["target"],"Alice")

    def test_copied_persona_does_not_inherit_generic_personality_settings(self):
        # Old custom choices can remain stored for switching back, but must
        # never enter a recreated persona's model payload or model instructions.
        self.bot.personality='Helpful cheerful Habbo assistant'
        self.bot.tone='Friendly'
        self.bot.humour=5
        self.bot.responsiveness='Chatty'
        self.bot.style_mode='Chat-log style'
        self.bot.persona='Mario35'
        self.bot.reply_cooldown_seconds=5
        fields=self.bot._personality_payload()
        self.assertNotIn('personality',fields)
        self.assertNotIn('tone',fields)
        self.assertNotIn('humour',fields)
        self.assertNotIn('responsiveness',fields)
        self.assertEqual(fields['persona'],'Mario35')
        self.assertEqual(fields['style_mode'],'Chat-log style')
        self.assertIn('persona_reference',fields)
        self.bot.style_mode='Custom personality'
        fields=self.bot._personality_payload()
        self.assertNotIn('tone',fields)
        self.assertNotIn('humour',fields)
        self.assertNotIn('responsiveness',fields)
        self.assertEqual(fields['personality'],'Helpful cheerful Habbo assistant')

    def test_parse_temporary_chat_instructions_and_expiry(self):
        rule=parse_temporary_instruction('be mean to Marc for 10mins',now=100)
        self.assertEqual(rule['kind'],'tease')
        self.assertIn('Marc',rule['instruction'])
        self.assertIn('banter',rule['instruction'])
        self.assertEqual(rule['expires_at'],700)
        afk=parse_temporary_instruction('pretend to go afk for 2 mins',now=100)
        self.assertEqual(afk['kind'],'afk')
        self.assertEqual(afk['expires_at'],220)
        slow=parse_temporary_instruction('type slow',now=100)
        self.assertEqual(slow['kind'],'slow')
        self.assertIsNone(slow['expires_at'])
        custom=parse_temporary_instruction('talk about coffee for 3mins',now=100)
        self.assertEqual(custom['kind'],'custom')
        self.assertEqual(custom['instruction'],'talk about coffee')
        self.assertEqual(custom['expires_at'],280)
        with self.assertRaises(ValueError):
            parse_temporary_instruction('')
        with self.assertRaises(ValueError):
            parse_temporary_instruction('go afk for 0 min')
        with self.assertRaises(ValueError):
            parse_temporary_instruction('go afk for 10 hours')

    def test_instructions_overlay_persona_and_expire_or_remove(self):
        self.bot.persona='Mario35'
        self.bot.style_mode='Chat-log style'
        self.bot.personality='A super-friendly assistant'
        self.bot.add_temporary_instruction('be mean to Marc for 10mins',now=100)
        slow=self.bot.add_temporary_instruction('type slow',now=100)
        self.assertEqual(self.bot.temporary_send_delay(now=120),10)
        self.assertEqual(len(self.bot.active_temporary_instructions(now=120)),2)
        self.assertEqual(len(self.bot._temporary_prompt_instructions(now=120)),1)
        payload=self.bot.test_payload('Alice','hello')
        self.assertNotIn('personality',payload)
        self.assertIn('temporary_instructions',payload)
        self.bot.remove_temporary_instruction(slow['id'])
        self.assertEqual(self.bot.temporary_send_delay(now=120),0)
        self.assertEqual(len(self.bot.active_temporary_instructions(now=701)),0)
        self.assertEqual(self.bot._temporary_prompt_instructions(now=701),[])

    def test_afk_blocks_generation_including_pending_chat_until_expiry(self):
        self.bot.enabled=True
        self.bot.observe('Alice','hey you there?',now=100)
        self.bot.add_temporary_instruction('pretend to go afk for 2 mins',
                                           now=100.1)
        self.assertTrue(self.bot.is_temporarily_afk(now=101))
        self.assertFalse(self.bot.pending)
        self.bot.observe('Alice','chat while afk',now=110)
        self.assertIsNone(self.bot.pop_ready(now=111))
        self.assertIsNone(self.bot.pop_ready(now=219))
        self.assertFalse(self.bot.is_temporarily_afk(now=221))
        self.bot.observe('Alice','welcome back',now=221)
        self.assertIsNotNone(self.bot.pop_ready(now=222))
        self.assertEqual(self.bot._temporary_prompt_instructions(now=222),[])

    def test_persona_uses_same_reply_speed_slider_as_custom_mode(self):
        self.bot.enabled=True
        self.bot.style_mode='Chat-log style'
        self.bot.reply_cooldown_seconds=5
        self.bot.observe('Alice','hey',now=10)
        self.assertIsNotNone(self.bot.pop_ready(now=11))
        self.bot.running=False
        self.bot.remember_reply('hi',now=11)
        self.bot.observe('Alice','you there',now=12)
        self.assertIsNone(self.bot.pop_ready(now=13))
        self.bot.observe('Alice','you there now',now=16)
        self.assertIsNotNone(self.bot.pop_ready(now=17))
        self.bot.running=False
        self.bot.remember_reply('hello',now=17)
        self.bot.reply_cooldown_seconds=0
        self.bot.observe('Alice','another message',now=18)
        self.assertIsNotNone(self.bot.pop_ready(now=19))

    def test_slider_interval_limits_and_rounding(self):
        self.assertEqual(DEFAULT_REPLY_INTERVAL_SECONDS,10)
        self.assertEqual(clamp_reply_interval(-10),0)
        self.assertEqual(clamp_reply_interval(0),0)
        self.assertEqual(clamp_reply_interval(0.5),1)
        self.assertEqual(clamp_reply_interval(13),13)
        self.assertEqual(clamp_reply_interval(28.2),28)
        self.assertEqual(clamp_reply_interval(61),30)
        self.assertEqual(clamp_reply_interval(999),30)
        self.assertEqual(clamp_reply_interval('bad'),10)
        self.assertEqual(clamp_reply_interval(float('nan')),10)

    def test_adjustable_reply_rate_prevents_back_to_back_drafts(self):
        self.assertEqual(self.bot.reply_cooldown_seconds,10)
        self.bot.enabled=True
        self.bot.observe('Alice','hey',now=10.0)
        self.assertIsNotNone(self.bot.pop_ready(now=11.0))
        self.bot.running=False
        self.bot.remember_reply('hey there',now=11.0)
        self.bot.observe('Alice','you there',now=15.0)
        self.assertIsNone(self.bot.pop_ready(now=16.0))
        self.bot.observe('Alice','hi again',now=21.0)
        self.assertIsNotNone(self.bot.pop_ready(now=22.0))
        self.bot.running=False
        self.bot.remember_reply('hi again',now=22.0)
        self.bot.reply_cooldown_seconds=30
        self.bot.observe('Alice','one more',now=40.0)
        self.assertIsNone(self.bot.pop_ready(now=41.0))
        self.bot.observe('Alice','hello much later',now=52.0)
        self.assertIsNotNone(self.bot.pop_ready(now=53.0))

    def test_cooldown_and_questions(self):
        # Previous short-cooldown regression now uses the slider's fast end.
        self.bot.reply_cooldown_seconds=5
        self.bot.enabled=True
        self.bot.observe("Alice","hi",now=10.0)
        self.assertIsNotNone(self.bot.pop_ready(now=11.0))
        self.bot.running=False
        self.bot.remember_reply("what's up?",now=11.0)
        self.assertTrue(self.bot.is_repeated_question("whats up?"))
        self.bot.observe("Alice","you there?",now=12.0)
        self.assertIsNone(self.bot.pop_ready(now=13.0))
        self.bot.observe("Alice","still there?",now=16.0)
        self.assertIsNotNone(self.bot.pop_ready(now=17.0))

    def test_user_log_username_discovery_and_case_insensitive_search(self):
        folder=Path(self.temp.name)
        (folder/'MaraGene.txt').write_text(
            "[13:00] MaraGene: hey lol\n", encoding='utf-8')
        (folder/'marioboy.txt').write_text(
            "[13:01] marioboy: sup\n", encoding='utf-8')
        (folder/'alice.txt').write_text(
            "[13:02] alice: hello\n", encoding='utf-8')
        (folder/'notes.md').write_text("ignore",encoding='utf-8')
        (folder/'invalid.name.txt').write_text("ignore",encoding='utf-8')
        (folder/'empty_dir.txt').mkdir()
        names=list_style_usernames(folder)
        self.assertEqual(names,['alice','MaraGene','Mario35','marioboy'])
        self.assertEqual(matching_style_usernames(names,'MARA'),['MaraGene'])
        self.assertEqual(matching_style_usernames(names,'ar'),
                         ['MaraGene','Mario35','marioboy'])
        self.assertEqual(matching_style_usernames(names,'e'),
                         ['alice','MaraGene'])
        self.assertEqual(matching_style_usernames(names,'zz'),[])
        self.assertEqual(matching_style_usernames(names,''),names)
        self.assertEqual(len(matching_style_usernames(names,'',limit=2)),2)

    def test_parent_chat_logs_folder_and_selected_style_examples(self):
        folder=Path(self.temp.name)/'chat_logs'/'users'
        folder.mkdir(parents=True)
        (folder/'MaraGene.txt').write_text(
            '[12:00] MaraGene: u okay lol\n'
            '[12:01] MaraGene: wbu thoooo\n',
            encoding='utf-8')
        self.assertEqual(
            list_style_usernames(folder.parent), ['MaraGene'])
        self.bot.log_dir=folder
        self.bot.persona=matching_style_usernames(
            list_style_usernames(folder),'gene')[0]
        self.bot.style_mode='Chat-log style'
        payload=self.bot.test_payload('Someone','hey')
        self.assertEqual(payload['persona'],'MaraGene')
        self.assertEqual(payload['style_examples'],
                         ['u okay lol','wbu thoooo'])
        self.assertEqual(payload['style_mode'],'Chat-log style')

    def test_style_files_sanitized_and_parsed(self):
        self.assertEqual(safe_persona_filename("../../secret"),"secret.txt")
        self.assertEqual(self.bot.style_examples(),["hey there","what you up to"])


    def test_persona_reference_uses_behavior_not_just_unique_style(self):
        folder=Path(self.temp.name)
        (folder/'MaraGene.txt').write_text(
            '[13:00] MaraGene: lol nah\n'
            '[13:01] MaraGene: lol nah\n'
            '[13:02] MaraGene: you fr?\n'
            '[13:03] MaraGene: im just here chilling haha\n'
            '[13:04] MaraGene: bruhh\n',
            encoding='utf-8')
        self.bot.persona='MaraGene'
        self.bot.style_mode='Chat-log style'
        reference=self.bot.persona_reference()
        self.assertEqual(reference['reference_username'],'MaraGene')
        self.assertEqual(reference['evidence_messages_in_recent_log_window'],5)
        self.assertEqual(reference['sample_message_count'],5)
        self.assertEqual(reference['sample_messages_in_chronological_order'],
                         ['lol nah','lol nah','you fr?',
                          'im just here chilling haha','bruhh'])
        self.assertEqual(reference['observable_chat_habits'][
                             'messages_with_questions_percent'],20)
        self.assertEqual(reference['observable_chat_habits'][
                             'messages_with_laughter_percent'],60)
        self.assertIn('limited',reference['evidence_quality'])
        payload=self.bot.test_payload('Someone','you alright?')
        self.assertTrue(payload['persona_simulation'])
        self.assertEqual(payload['persona_reference'],reference)
        self.assertEqual(payload['style_mode'],'Chat-log style')

    def test_persona_reference_is_bounded_and_uses_older_and_recent_messages(self):
        folder=Path(self.temp.name)
        # Bounded processing regardless of how long 24/7 chat logging runs.
        with (folder/'longhistory.txt').open('w',encoding='utf-8') as stream:
            for i in range(2100):
                stream.write(f'[13:00] longhistory: msg{i:04d}\n')
        self.bot.persona='longhistory'
        reference=self.bot.persona_reference()
        self.assertEqual(reference['evidence_messages_in_recent_log_window'],1600)
        samples=reference['sample_messages_in_chronological_order']
        self.assertLessEqual(len(samples),120)
        self.assertEqual(len(samples),120)
        self.assertEqual(samples[0],'msg0500')
        self.assertEqual(samples[-1],'msg2099')
        self.assertIn('msg2010',samples)
        self.assertEqual(self.bot.persona_reference(),reference,
                         'Persona evidence should not randomly change every reply')

    def test_persona_prompt_models_habits_and_does_not_claim_real_identity(self):
        class Stub:
            output_text='lol nah'
        class Responses:
            def create(self,**kwargs):
                self.last=kwargs
                return Stub()
        responses=Responses()
        class Client:
            def __init__(self,**kwargs):
                self.responses=responses
        import sys
        self.bot.style_mode='Chat-log style'
        with unittest.mock.patch.dict('os.environ',{'OPENAI_API_KEY':'test'}):
            with unittest.mock.patch.dict(
                sys.modules,{'openai':unittest.mock.Mock(OpenAI=Client)}):
                reply=generate_persona_reply(self.bot.test_payload('Alice','hey'))
        self.assertEqual(reply,'lol nah')
        system=responses.last['input'][0]['content']
        self.assertIn('coherent conversational',system)
        self.assertIn('Never claim to literally be that person',system)
        self.assertIn('never invent private facts',system)
        submitted=responses.last['input'][1]['content']
        self.assertIn('"persona_reference"',submitted)
        self.assertIn('"persona_simulation": true',submitted)

    def test_chat_log_parsing_preserves_persona_speech_before_colons(self):
        self.assertEqual(
            parse_style_message('[13:01] MaraGene: my take: nah lol','MaraGene'),
            'my take: nah lol')
        self.assertEqual(
            parse_style_message('[13:01] my take: nah lol','MaraGene'),
            'my take: nah lol')
        self.assertEqual(
            parse_style_message('[13:01] Mario35: hi there','Mario35'),
            'hi there')

    def test_persona_selection_deterministic_between_generated_replies(self):
        folder=Path(self.temp.name)
        with (folder/'MaraGene.txt').open('w',encoding='utf-8') as stream:
            for i in range(180):
                stream.write(f'[13:01] MaraGene: message{i:03d} with: punctuation\n')
        self.bot.persona='MaraGene'
        self.bot.style_mode='Chat-log style'
        first=self.bot.style_examples()
        self.assertEqual(first,self.bot.style_examples())
        self.assertEqual(len(first),80)
        self.assertEqual(first[-1],'message179 with: punctuation')
        self.assertEqual(
            self.bot.persona_reference()['sample_messages_in_chronological_order'][-1],
            'message179 with: punctuation')

    def test_custom_personality_requires_no_logs(self):
        self.bot.enabled=True
        self.bot.persona="no-file-needed"
        self.bot.style_mode="Custom personality"
        self.bot.personality="A chill bot that loves puns."
        self.bot.observe("Alice","hi bot",now=10.0)
        payload=self.bot.pop_ready(now=11.0)
        self.assertEqual(payload["personality"],"A chill bot that loves puns.")
        self.assertNotIn("style_examples",payload)
        self.assertEqual(payload["target"],"Alice")

    def test_everyone_can_trigger_and_targets_most_recent_speaker(self):
        self.bot.enabled=True
        self.bot.target_mode="Everyone"
        self.bot.observe("Alice","hey",now=10.0)
        self.bot.observe("Bob","yo",now=10.1)
        payload=self.bot.pop_ready(now=11.0)
        self.assertEqual(payload["target"],"Bob")
        self.assertTrue(payload["new_messages"][1]["reply_eligible"])

    def test_selected_multiple_users_and_non_selected_as_context(self):
        self.bot.enabled=True
        self.bot.target_mode="Selected users"
        self.bot.selected_users=" ALICE, Bob\ncharlie "
        self.assertEqual(selected_usernames(self.bot.selected_users),
                         {"alice","bob","charlie"})
        self.bot.observe("random","no",now=10.0)
        self.assertIsNone(self.bot.pop_ready(now=11.0))
        self.bot.observe("ALICE","hello",now=12.0)
        self.bot.observe("random","hello too",now=12.1)
        payload=self.bot.pop_ready(now=13.0)
        self.assertEqual(payload["target"],"ALICE")
        self.assertTrue(payload["new_messages"][0]["reply_eligible"])
        self.assertFalse(payload["new_messages"][1]["reply_eligible"])

    def test_test_payload_does_not_need_enabled_or_change_live_state(self):
        self.assertFalse(self.bot.enabled)
        payload=self.bot.test_payload("Tester","what's up?")
        self.assertTrue(payload["test_mode"])
        self.assertEqual(payload["target"],"Tester")
        self.assertEqual(payload["personality"],DEFAULT_PERSONALITY)
        self.assertFalse(self.bot.running)
        self.assertEqual(list(self.bot.context),[])

    def test_log_style_optional_and_missing_log_reports_error(self):
        self.bot.style_mode="Chat-log style"
        self.assertIn("style_examples",self.bot.test_payload("a","hi"))
        self.bot.persona="Unknown"
        self.assertIn("error",self.bot.test_payload("a","hi"))

    def test_personality_prompt_and_preview_rule(self):
        class Stub:
            output_text="hey there!"
        class Responses:
            def create(self,**kwargs):
                self.last=kwargs
                return Stub()
        responses=Responses()
        class Client:
            def __init__(self,**kwargs):self.responses=responses
        import sys
        with unittest.mock.patch.dict("os.environ",{"OPENAI_API_KEY":"test"}):
            with unittest.mock.patch.dict(sys.modules,{"openai":unittest.mock.Mock(OpenAI=Client)}):
                reply=generate_persona_reply(self.bot.test_payload("a","hi"))
        self.assertEqual(reply,"hey there!")
        self.assertIn("test_mode",responses.last["input"][0]["content"])
        self.assertIn("do not imitate anyone",responses.last["input"][0]["content"])

    def test_actual_g_earth_expression_is_used_for_capture(self):
        # G-Python's g_string is the legacy/raw representation: it cannot
        # be checked for a {out:Chat} expression prefix.
        source=(Path(__file__).resolve().parents[1] /
                'Habbo_Companion.pyw').read_text(encoding='utf-8')
        tree=ast.parse(source)
        overlay=next(node for node in tree.body
                     if isinstance(node,ast.ClassDef)
                     and node.name=='ChatOverlayApp')
        worker=next(node for node in overlay.body
                    if isinstance(node,ast.FunctionDef)
                    and node.name=='_packet_worker')
        body=ast.get_source_segment(source,worker)
        self.assertIn('observed=msg.packet.g_expression(ext)',body)
        self.assertIn("chat_expression_from_template(observed,'probe')",body)
        self.assertNotIn("detail.lstrip().lower().startswith('{out:chat}')",body)
        self.assertIn("('responder_outgoing_seen',)",body)
        self.assertIn("('responder_chat_template',observed)",body)

    def test_chat_template_accepts_expected_outgoing_expression(self):
        actual='{out:Chat}{s:"hello"}{i:0}{i:0}'
        self.assertEqual(chat_expression_from_template(actual,"hi"),
                         '{out:Chat}{s:"hi"}{i:0}{i:0}')
        # No ability to infer an unverified packet ID from unrelated output.
        self.assertIsNone(chat_expression_from_template(
            '{out:1234}{s:"hello"}{i:0}{i:0}',"hi"))

    def test_public_chat_alias_and_verified_numeric_expression(self):
        alias='{out:RoomUserTalk}{s:"hello"}{i:0}'
        self.assertEqual(chat_expression_from_template(alias,"hi"),
                         '{out:RoomUserTalk}{s:"hi"}{i:0}')
        self.assertEqual(observed_public_chat_template(alias),alias)
        numeric='{l}{h:1234}{s:"hello"}{i:0}'
        self.assertEqual(observed_public_chat_template(numeric,"Chat",1234),
                         '{out:Chat}{s:"hello"}{i:0}')
        self.assertEqual(observed_public_chat_template(
            '{out:1234}{s:"hello"}{i:0}',"RoomUserTalk",1234),alias)
        self.assertIsNone(observed_public_chat_template(numeric))
        self.assertIsNone(observed_public_chat_template(numeric,"Whisper",1234))
        self.assertIsNone(observed_public_chat_template(numeric,"Chat",1235))
        self.assertIsNone(observed_public_chat_template(
            '{l}{h:1234}{i:0}',"Chat",1234))
        self.assertIsNone(observed_public_chat_template(
            '{in:Chat}{s:"hello"}',"Chat",1234))

    def test_template_uses_real_outgoing_packet_shape(self):
        template='{out:Chat}{s:"hello"}{i:0}{i:0}'
        self.assertEqual(
            chat_expression_from_template(template,'yes'),
            '{out:Chat}{s:"yes"}{i:0}{i:0}')
        self.assertIsNone(chat_expression_from_template('{out:Move}{s:"hello"}','yes'))
        self.assertIsNone(chat_expression_from_template('{out:Chat}{i:1}','yes'))
        self.assertIsNone(chat_expression_from_template(template,'bad\nmessage'))
        self.assertIn(r'\"',chat_expression_from_template(template,'he said "hi"'))

    def test_skip_and_reply_limit(self):
        self.assertIsNone(clean_model_reply('SKIP'))
        self.assertEqual(clean_model_reply("  Hey\nthere  "),"Hey there")
        self.assertEqual(len(clean_model_reply("a"*200)),140)

if __name__=="__main__":
    unittest.main()
