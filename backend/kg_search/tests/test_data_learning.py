import unittest

from kg_search.dataset import build_dataset, build_graph, oracle_answers
from kg_search.learning import ValueModel, path_samples, train_ga
from kg_search.model import initial


class DataLearningTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.graph = build_graph()
        cls.cases = build_dataset(cls.graph, seed=42)

    def test_dataset_has_nonoverlapping_category_splits_and_all_hops(self):
        groups = {split: {c['question']['category'] for c in self.cases if c['split'] == split}
                  for split in ('train', 'validation', 'test')}
        for a, b in (('train', 'validation'), ('train', 'test'), ('test', 'validation')):
            self.assertFalse(groups[a] & groups[b])
        self.assertEqual({len(c['question']['relations']) for c in self.cases}, {2, 3, 4})
        self.assertTrue(all(c['answers'] for c in self.cases))
        self.assertGreater(len(self.graph.edges), 1000)
        for split in ('train', 'validation', 'test'):
            self.assertTrue(any(c['origin'] == 'guarded_rule_chain' and c['split'] == split for c in self.cases))

    def test_training_samples_never_use_test_or_validation_labels(self):
        samples = path_samples(self.graph, self.cases)
        self.assertTrue(samples)
        train_ids = {c['question']['id'] for c in self.cases if c['split'] == 'train'}
        self.assertTrue(all(s['question_id'] in train_ids for s in samples))
        self.assertEqual({s['label'] for s in samples}, {0, 1})
        model = ValueModel.fit(samples, epochs=60)
        from kg_search.model import Question
        q = Question.from_dict(self.cases[0]['question'])
        self.assertTrue(0 <= model.predict(self.graph, q, initial(q)) <= 1)

    def test_ga_rejects_tuning_on_test(self):
        with self.assertRaises(ValueError):
            train_ga(self.graph, [c for c in self.cases if c['split'] == 'test'], generations=1, population=4)

    def test_gold_oracle_is_exhaustive_and_deterministic(self):
        from kg_search.model import Question
        case = self.cases[0]
        self.assertEqual(sorted(case['answers']), sorted(oracle_answers(self.graph, Question.from_dict(case['question']))))

    def test_real_rule_chain_derives_intermediate_fact_before_using_it(self):
        from kg_search.model import Question
        from kg_search.search import search
        case = next(c for c in self.cases if c['origin'] == 'guarded_rule_chain')
        q = Question.from_dict(case['question'])
        self.assertFalse(any(code.startswith('F') for code in q.observations))
        for algorithm in ('bfs', 'astar', 'mcts'):
            result = search(self.graph, q, algorithm, expert=True, budget=100, seed=7)
            self.assertIn(result.answer, case['answers'])
            self.assertEqual(result.steps, 4)

    def test_ga_is_reproducible_and_preserves_the_manual_elite(self):
        cases = [c for c in self.cases if c['split'] == 'validation'][:6]
        options = dict(generations=2, population=4, max_questions=6, seed=7)
        a = train_ga(self.graph, cases, **options)
        b = train_ga(self.graph, cases, **options)
        self.assertEqual(a, b)
        self.assertGreaterEqual(a['history'][-1]['fitness'], a['manual']['fitness'])

    def test_frozen_models_reject_a_different_dataset_or_split_seed(self):
        from kg_search.dataset import fingerprint
        from kg_search.experiments import validate_models
        model = ValueModel([], 0, [], [], {'train_ids': [], 'graph_sha256': fingerprint(self.graph.to_dict()),
                                         'dataset_sha256': fingerprint(self.cases)})
        ga = {'validation_ids': [], 'graph_sha256': fingerprint(self.graph.to_dict()),
              'dataset_sha256': fingerprint(self.cases)}
        validate_models(self.graph, self.cases, model, ga)
        with self.assertRaisesRegex(ValueError, 'STALE_MODELS'):
            validate_models(self.graph, build_dataset(self.graph, seed=43), model, ga)


if __name__ == '__main__':
    unittest.main()
