import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from main import app


class SearchAPITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from kg_search import api
        from kg_search.experiments import prepare, train
        cls.temp = tempfile.TemporaryDirectory()
        cls.output_patch = patch('kg_search.api.DEFAULT_OUTPUT', Path(cls.temp.name))
        cls.output_patch.start()
        graph, cases, manifest = prepare(Path(cls.temp.name))
        train(graph, cases, Path(cls.temp.name))
        api.runtime.cache_clear()
        cls.client = TestClient(app)

    @classmethod
    def tearDownClass(cls):
        from kg_search import api
        cls.output_patch.stop()
        api.runtime.cache_clear()
        cls.temp.cleanup()

    def test_metadata_and_questions_never_expose_api_key_or_gold_to_search_input(self):
        response = self.client.get('/api/search-lab/meta')
        self.assertEqual(response.status_code, 200)
        self.assertGreater(response.json()['entities'], 1000)
        self.assertNotIn('api_key', response.json()['llm'])
        questions = self.client.get('/api/search-lab/questions?split=test&hops=4').json()
        self.assertTrue(questions)
        self.assertNotIn('answers', questions[0])

    def test_run_returns_verified_path_and_comparison_uses_identical_question(self):
        qid = self.client.get('/api/search-lab/questions?split=test').json()[0]['id']
        response = self.client.post('/api/search-lab/run', json={'question_id': qid, 'variant': 'BFS', 'budget': 100})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['result']['steps'], 2)
        comparison = self.client.post('/api/search-lab/compare', json={'question_id': qid, 'budget': 80}).json()
        self.assertEqual(len(comparison['runs']), 8)
        self.assertTrue(all(r['question_id'] == qid for r in comparison['runs']))

    def test_invalid_budget_variant_and_unknown_question_are_rejected(self):
        for body in ({'question_id': 'q', 'budget': 0}, {'question_id': 'q', 'variant': 'bad'},
                     {'question_id': 'q', 'budget': True}, {'question_id': 'q', 'extra': 1}):
            self.assertEqual(self.client.post('/api/search-lab/run', json=body).status_code, 422)
        self.assertEqual(self.client.post('/api/search-lab/run', json={'question_id': 'missing'}).status_code, 404)

    def test_missing_llm_configuration_is_explicit_not_mock_success(self):
        qid = self.client.get('/api/search-lab/questions?split=test').json()[0]['id']
        with patch('kg_search.api.configuration', return_value={'api_key': '', 'model': 'deepseek-flash', 'base_url': 'https://api.deepseek.com'}):
            for variant in ('Hybrid_LLM', 'A*_manual_LLM'):
                response = self.client.post('/api/search-lab/run', json={'question_id': qid, 'variant': variant})
                self.assertEqual(response.status_code, 503)
                self.assertEqual(response.json()['detail'], 'DEEPSEEK_NOT_CONFIGURED')

    def test_export_allowlist_blocks_arbitrary_file_reads(self):
        self.assertEqual(self.client.get('/api/search-lab/artifacts/.env.local').status_code, 404)
        self.assertEqual(self.client.get('/api/search-lab/artifacts/graph.json').status_code, 200)


if __name__ == '__main__':
    unittest.main()
