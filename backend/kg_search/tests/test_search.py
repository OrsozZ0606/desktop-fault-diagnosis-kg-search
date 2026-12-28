import unittest

from kg_search.model import Edge, Entity, Graph, Question
from kg_search.search import search


def fixture():
    entities = [Entity('s', '现象', 'symptom'), Entity('r', '规则', 'rule'),
                Entity('f', '故障', 'conclusion'), Entity('c', '复核', 'check'),
                Entity('d', '来源', 'source'), Entity('x', '干扰', 'rule')]
    edges = [Edge('a', 's', 'supports_rule', 'r', 'cat', (('s', True), ('other', False))),
             Edge('b', 'r', 'concludes', 'f', 'cat', (('s', True), ('other', False)), ('f', True)),
             Edge('c', 'f', 'has_check', 'c', 'cat'),
             Edge('d', 'c', 'cites_source', 'd', 'cat'),
             Edge('noise', 's', 'mentions', 'x', 'other'),
             Edge('loop', 'x', 'mentions', 's', 'other')]
    return Graph(entities, edges)


class SearchContractTests(unittest.TestCase):
    def question(self, hops=2, observations=None):
        return Question('q', '示例问题', 's', ('supports_rule', 'concludes', 'has_check', 'cites_source')[:hops],
                        ('conclusion', 'check', 'source')[hops - 2], 'cat',
                        observations if observations is not None else {'s': True, 'other': False})

    def test_all_kernels_find_grounded_two_to_four_hop_answers(self):
        for algorithm in ('bfs', 'astar', 'mcts'):
            for hops, answer in ((2, 'f'), (3, 'c'), (4, 'd')):
                with self.subTest(algorithm=algorithm, hops=hops):
                    result = search(fixture(), self.question(hops), algorithm, budget=100, seed=7)
                    self.assertEqual(result.answer, answer)
                    self.assertEqual(result.steps, hops)
                    self.assertLessEqual(result.expanded, 100)
                    self.assertTrue(all(i in fixture().edges for i in result.path))

    def test_missing_negative_condition_is_not_false(self):
        for algorithm in ('bfs', 'astar', 'mcts'):
            result = search(fixture(), self.question(observations={'s': True}), algorithm, budget=100)
            self.assertIsNone(result.answer)
            self.assertGreater(result.pruned.get('unsatisfied_conditions', 0), 0)

    def test_budget_is_enforced_and_failure_has_no_fabricated_answer(self):
        for algorithm in ('bfs', 'astar', 'mcts'):
            result = search(fixture(), self.question(4), algorithm, budget=1)
            self.assertIsNone(result.answer)
            self.assertLessEqual(result.expanded, 1)
            self.assertEqual(result.status, 'budget_exhausted')

    def test_question_does_not_contain_gold_answer(self):
        self.assertNotIn('answers', self.question().__dict__)

    def test_zero_heuristic_agrees_with_bfs(self):
        graph, q = fixture(), self.question(4)
        self.assertEqual(search(graph, q, 'bfs').path,
                         search(graph, q, 'astar', weights=[0] * 5).path)

    def test_seed_reproducibility_and_expert_pruning(self):
        graph, q = fixture(), self.question(4)
        a = search(graph, q, 'mcts', seed=91)
        b = search(graph, q, 'mcts', seed=91)
        self.assertEqual((a.path, a.expanded, a.work), (b.path, b.expanded, b.work))
        result = search(graph, q, 'astar', expert=True)
        self.assertGreater(result.pruned.get('relation_mismatch', 0), 0)


if __name__ == '__main__':
    unittest.main()
