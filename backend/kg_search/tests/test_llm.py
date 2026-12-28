import json
import unittest

from kg_search.llm import NodeGuide, parse_evaluation
from kg_search.model import initial, transition
from kg_search.search import search
from kg_search.tests import test_search as fixtures


class LLMContractTests(unittest.TestCase):
    def test_strict_schema_rejects_answers_nan_and_fake_edges(self):
        good = {'legal': True, 'score': 0.8, 'explanations': [{'edge_id': 'a', 'text': '前提齐全'}]}
        self.assertEqual(parse_evaluation(json.dumps(good), ['a'])['score'], 0.8)
        for bad in ({**good, 'answer': 'f'}, {**good, 'score': float('nan')},
                    {**good, 'score': True}, {**good, 'legal': 'true'},
                    {**good, 'explanations': [{'edge_id': 'fake', 'text': '虚构边'}]}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                parse_evaluation(json.dumps(bad), ['a'])

    def test_hallucinated_reply_falls_back_and_does_not_add_an_edge(self):
        calls = []

        def transport(payload):
            calls.append(payload)
            return {'content': json.dumps({'answer': 'fake'}), 'model': 'fixture-model', 'usage': {}}

        guide = NodeGuide(transport=transport, max_calls=2)
        q = fixtures.SearchContractTests().question(4)
        result = search(fixtures.fixture(), q, 'astar', guide=guide)
        self.assertEqual(result.answer, 'd')
        self.assertGreater(guide.stats['errors'], 0)
        self.assertEqual(guide.stats['calls'], 2)
        self.assertFalse(guide.live)
        self.assertNotIn('answers', json.dumps(calls))

    def test_model_veto_is_advisory_and_cache_prevents_repeated_billing(self):
        def transport(payload):
            return {'content': json.dumps({'legal': False, 'score': 0.0, 'explanations': []}),
                    'model': 'fixture-model', 'usage': {}}
        guide = NodeGuide(transport=transport, max_calls=10)
        graph, q = fixtures.fixture(), fixtures.SearchContractTests().question(4)
        state = transition(initial(q), graph.edges['a'])
        guide.evaluate(graph, q, state)
        guide.evaluate(graph, q, state)
        self.assertEqual(guide.stats['calls'], 1)
        self.assertEqual(guide.stats['cache_hits'], 1)
        self.assertEqual(search(graph, q, 'astar', guide=guide).answer, 'd')

    def test_transport_failure_is_sanitized(self):
        def transport(payload):
            raise RuntimeError('secret-value-must-not-be-logged')
        guide = NodeGuide(transport=transport, max_calls=1)
        graph, q = fixtures.fixture(), fixtures.SearchContractTests().question()
        result = guide.evaluate(graph, q, transition(initial(q), graph.edges['a']))
        self.assertFalse(result['live'])
        self.assertNotIn('secret-value', json.dumps(guide.audit))

    def test_failed_or_exhausted_guide_does_not_change_baseline_priorities(self):
        def transport(payload):
            raise TimeoutError('simulated outage')
        graph, q = fixtures.fixture(), fixtures.SearchContractTests().question(4)
        baseline = search(graph, q, 'astar')
        guided = search(graph, q, 'astar', guide=NodeGuide(transport=transport, max_calls=1))
        trajectory = lambda result: [(n['entity'], n['score'], n.get('expansion_order')) for n in result.trace]
        self.assertEqual(trajectory(guided), trajectory(baseline))
        self.assertEqual(guided.answer, baseline.answer)


if __name__ == '__main__':
    unittest.main()
