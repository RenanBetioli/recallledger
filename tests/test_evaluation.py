import unittest
from evaluation import evaluate

class EvaluationTests(unittest.TestCase):
    def test_synthetic_retrieval_evaluation(self):
        report = evaluate()
        self.assertEqual(report['total'], 8)
        self.assertEqual(len(report['cases']), 8)
        self.assertEqual(report['hits'], sum(case['hit'] for case in report['cases']))
