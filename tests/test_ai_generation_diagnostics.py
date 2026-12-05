import unittest
from persona_responder_ui import PersonaResponderMixin
from persona_responder import LOCAL_GROUP_GATE_MODEL


class AIGenerationDiagnosticsTests(unittest.TestCase):
    def test_transcript_preserves_complete_recent_lines(self):
        lines=[f'Player{i}: '+('x'*500) for i in range(18)]
        transcript=PersonaResponderMixin._multi_persona_transcript({'recent_room_context':lines})
        self.assertLessEqual(len(transcript),6000)
        self.assertEqual(transcript.splitlines(),lines[-len(transcript.splitlines()):])
        self.assertTrue(all(':' in line for line in transcript.splitlines()))

    def test_missing_model_actionable(self):
        error=RuntimeError(f'Ollama returned HTTP 404 for {LOCAL_GROUP_GATE_MODEL}. Check ollama list.')
        self.assertIn('ollama pull '+LOCAL_GROUP_GATE_MODEL,
            PersonaResponderMixin._multi_persona_error(error,'Local Group AI'))

    def test_unknown_error_does_not_expose_sensitive_details(self):
        result=PersonaResponderMixin._multi_persona_error(RuntimeError('secret token'), 'Original OpenAI responder')
        self.assertNotIn('secret token',result)

    def test_ollama_unavailable(self):
        result=PersonaResponderMixin._multi_persona_error(
            RuntimeError('Ollama unavailable at 127.0.0.1:11434.'),'Local Group AI')
        self.assertIn('Start Ollama',result)
