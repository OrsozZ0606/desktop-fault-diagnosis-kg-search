import unittest

from kg_search.dataset import build_dataset, build_graph
from kg_search.experiments import select_live_cases, summarize_live_experiment, audit_live_constraints


class LiveExperimentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.graph = build_graph()
        cls.cases = build_dataset(cls.graph, seed=42)

    def test_sample_is_balanced_covers_categories_and_includes_rule_chain(self):
        chosen = select_live_cases(self.cases, 18)
        self.assertEqual(len(chosen), 18)
        self.assertTrue(all(c['split'] == 'test' for c in chosen))
        self.assertEqual(len({c['question']['id'] for c in chosen}), 18)
        for hops in (2, 3, 4):
            self.assertEqual(sum(len(c['question']['relations']) == hops for c in chosen), 6)
        self.assertEqual({c['question']['category'] for c in chosen},
                         {c['question']['category'] for c in self.cases if c['split'] == 'test'})
        self.assertTrue(any(c['origin'] == 'guarded_rule_chain' for c in chosen))

    def test_sampling_does_not_depend_on_answers_or_input_order(self):
        altered = [{**c, 'answers': ['changed-gold']} for c in reversed(self.cases)]
        ids = lambda cases: [c['question']['id'] for c in select_live_cases(cases, 18)]
        self.assertEqual(ids(self.cases), ids(altered))
        for count in (0, 31):
            with self.assertRaises(ValueError):
                select_live_cases(self.cases, count)

    def test_live_summary_distinguishes_verified_calls_from_fallbacks(self):
        chosen = select_live_cases(self.cases, 3)
        records = []
        for case in chosen:
            for variant in ('A*_manual', 'A*_manual_LLM'):
                records.append(dict(split='test_llm_paired', variant=variant,
                    question_id=case['question']['id'], hops=len(case['question']['relations']),
                    seed=42, correct=True, expanded=4, steps=4, redundancy_ratio=0,
                    elapsed_ms=2000 if variant.endswith('LLM') else 1, work=5))
        audit = [
            {'live': True, 'status': 'accepted', 'question_id': chosen[0]['question']['id'],
             'returned_model': 'deepseek-flash', 'usage': {'prompt_tokens': 20, 'completion_tokens': 5}},
            {'live': True, 'status': 'fallback', 'question_id': chosen[1]['question']['id'],
             'error_type': 'TimeoutError'},
        ]
        summary = summarize_live_experiment(records, audit, chosen, budget=80, max_calls=4, seed=42)
        self.assertEqual(summary['status'], 'verified_live_responses')
        self.assertEqual(summary['question_count'], 3)
        self.assertEqual(summary['accepted_calls'], 1)
        self.assertEqual(summary['failed_calls'], 1)
        self.assertEqual(summary['questions_with_live_response'], 1)
        self.assertEqual(summary['usage'], {'input_tokens': 20, 'output_tokens': 5})
        self.assertEqual(len(summary['results']), 2)
        self.assertEqual(summary['differences']['accuracy'], 0)
        fallback_only = summarize_live_experiment(records, audit[1:], chosen, budget=80, max_calls=4, seed=42)
        self.assertEqual(fallback_only['status'], 'no_successful_live_response')

    def test_constraint_audit_checks_query_category_beyond_valid_json(self):
        case = select_live_cases(self.cases, 3)[0]
        q = case['question']
        valid = next(e for e in self.graph.out[q['start']] if e.category == q['category']
                     and e.relation == q['relations'][0] and e.reviewed)
        invalid = next(e for e in self.graph.out[q['start']] if e.category != q['category'])
        audits = [{'live': True, 'status': 'accepted', 'question_id': q['id'], 'path': [e.id],
                   'evaluation': {'legal': True, 'score': 0.5, 'explanations': []}} for e in (valid, invalid)]
        quality = audit_live_constraints(self.graph, self.cases, audits)
        self.assertEqual(quality['evaluated_nodes'], 2)
        self.assertEqual(quality['query_compatible_nodes'], 1)
        self.assertEqual(quality['legal_true_on_incompatible_prefix'], 1)
        self.assertEqual(quality['examples'][0]['question_id'], q['id'])


if __name__ == '__main__':
    unittest.main()
