import json
import unittest
from unittest.mock import patch
from persona_responder import _local_group_generate, OllamaTransportError, LOCAL_GROUP_GATE_MODEL
from persona_responder_ui import PersonaResponderMixin


class OllamaTransportTests(unittest.TestCase):
    @patch('persona_responder._ollama_http.HTTPConnection')
    def test_direct_loopback_generation(self, factory):
        conn=factory.return_value
        response=conn.getresponse.return_value
        response.status=200
        response.read.return_value=b'{"response":" hello "}'
        self.assertEqual(_local_group_generate(LOCAL_GROUP_GATE_MODEL,'hello'),'hello')
        factory.assert_called_once_with('127.0.0.1',11434,timeout=120)
        conn.connect.assert_called_once()
        args,kwargs=conn.request.call_args
        self.assertEqual(args,('POST','/api/generate'))
        self.assertEqual(json.loads(kwargs['body'])['model'],LOCAL_GROUP_GATE_MODEL)
        conn.close.assert_called_once()

    @patch('persona_responder._ollama_http.HTTPConnection')
    def test_connection_refused_reports_stage(self, factory):
        conn=factory.return_value
        conn.connect.side_effect=ConnectionRefusedError(10061,'private request text')
        with self.assertRaises(OllamaTransportError) as raised:
            _local_group_generate(LOCAL_GROUP_GATE_MODEL,'hello')
        message=PersonaResponderMixin._multi_persona_error(raised.exception,'Local Group AI')
        self.assertIn('connection failed',message)
        self.assertIn('10061',message)
        self.assertNotIn('private request text',message)
        conn.close.assert_called_once()

    @patch('persona_responder._ollama_http.HTTPConnection')
    def test_generation_timeout_not_mislabeled_as_server_offline(self, factory):
        conn=factory.return_value
        conn.getresponse.side_effect=TimeoutError()
        with self.assertRaisesRegex(OllamaTransportError,'generation failed'):
            _local_group_generate(LOCAL_GROUP_GATE_MODEL,'hello')
        conn.close.assert_called_once()

    @patch('persona_responder._ollama_http.HTTPConnection')
    def test_http_error_preserves_status(self, factory):
        conn=factory.return_value
        conn.getresponse.return_value.status=404
        with self.assertRaisesRegex(RuntimeError,'HTTP 404'):
            _local_group_generate(LOCAL_GROUP_GATE_MODEL,'hello')
        conn.close.assert_called_once()


if __name__=='__main__':
    unittest.main()
