import json
import math
import sys
import unittest
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[2]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from kg_search.calibration import (apply_platt, brier_score, expected_calibration_error,
                                   fit_platt, prefix_reasons, roc_auc)
from kg_search.dataset import build_dataset, build_graph
from kg_search.experiments import load_models
from kg_search.model import Question


class CalibrationMetricTest(unittest.TestCase):
    def test_ece_zero_for_perfect_predictions(self):
        self.assertAlmostEqual(expected_calibration_error([1.0, 0.0, 1.0, 0.0], [1, 0, 1, 0], 5), 0.0)

    def test_ece_counts_overconfidence(self):
        # all predictions 0.9, only half are positive -> ECE = |0.9 - 0.5| = 0.4
        value = expected_calibration_error([0.9, 0.9], [1, 0], 5)
        self.assertAlmostEqual(value, 0.4, places=6)

    def test_brier_and_auc(self):
        self.assertAlmostEqual(brier_score([0.5, 0.5], [1, 0]), 0.25)
        self.assertAlmostEqual(roc_auc([0.9, 0.8, 0.2, 0.1], [1, 1, 0, 0]), 1.0)
        self.assertAlmostEqual(roc_auc([0.5, 0.5], [1, 0]), 0.5)

    def test_platt_is_monotone_and_improves_brier(self):
        probabilities = [0.2, 0.35, 0.45, 0.55, 0.7, 0.8, 0.9, 0.62]
        labels = [0, 0, 0, 1, 0, 1, 1, 0]
        parameters = fit_platt(probabilities, labels)
        calibrated = apply_platt(probabilities, parameters)
        order = sorted(range(len(probabilities)), key=lambda i: probabilities[i])
        self.assertEqual(order, sorted(range(len(calibrated)), key=lambda i: calibrated[i]))
        self.assertLess(brier_score(calibrated, labels), brier_score(probabilities, labels))

    def test_platt_rejects_single_class(self):
        with self.assertRaises(ValueError):
            fit_platt([0.2, 0.3], [1, 1])


class PrefixVerifierTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.graph = build_graph()
        cls.cases = build_dataset(cls.graph, 42)
        cls.questions = {c['question']['id']: Question.from_dict(c['question']) for c in cls.cases}

    def test_audit_artifacts_reproduce_constraint_counts(self):
        output = BACKEND.parent / 'docs' / 'experiments-search'
        audit = json.loads((output / 'llm_live_audit.json').read_text(encoding='utf-8'))
        compatible = incompatible = legal_true_on_incompatible = 0
        for record in audit:
            if not (record.get('live') and record.get('status') == 'accepted'):
                continue
            question = self.questions[record['question_id']]
            ok = not prefix_reasons(self.graph, question, record['path'])
            compatible += ok
            incompatible += not ok
            legal_true_on_incompatible += (not ok) and record['evaluation']['legal']
        exported = json.loads((output / 'llm_constraint_audit.json').read_text(encoding='utf-8'))
        self.assertEqual(compatible, exported['query_compatible_nodes'])
        self.assertEqual(incompatible, exported['query_incompatible_nodes'])
        self.assertEqual(legal_true_on_incompatible, exported['legal_true_on_incompatible_prefix'])

    def test_calibration_report_improves_ece(self):
        output = BACKEND.parent / 'docs' / 'experiments-search'
        report = json.loads((output / 'calibration.json').read_text(encoding='utf-8'))
        llm = report['llm_node_scores']
        self.assertLess(llm['symbolic_gate']['ece5'], llm['raw']['ece5'])
        self.assertLess(llm['platt_loo']['ece5'], llm['raw']['ece5'])
        self.assertTrue(math.isfinite(report['path_value_classifier']['test']['ece10']))
        self.assertTrue(report['path_value_classifier']['test']['brier'] > 0)


if __name__ == '__main__':
    unittest.main()
