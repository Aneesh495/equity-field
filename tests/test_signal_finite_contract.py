"""Probability helpers must not turn nonfinite values into confident scores."""
import math
import unittest
from equity_field.signals import clipped, sigmoid, predict

class SignalFiniteContract(unittest.TestCase):
    def test_nonfinite_scores_rejected(self):
        for bad in (float("nan"),float("inf"),float("-inf")):
            for helper in (clipped,sigmoid):
                with self.subTest(helper=helper,bad=bad), self.assertRaises(ValueError):
                    helper(bad)
            with self.assertRaises(ValueError):
                predict([0.,bad],[1.])
    def test_invalid_threshold_rejected(self):
        for bad in (0.,-1.,float("nan"),float("inf")):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                clipped(1.,bad)
    def test_finite_boundary_retains_saturation(self):
        self.assertEqual(clipped(1000.),3.)
        self.assertEqual(clipped(-1000.),-3.)
        self.assertEqual(sigmoid(0.),.5)
        self.assertTrue(math.isfinite(sigmoid(1e300)))
        self.assertGreater(sigmoid(1e300),.99)
