"""Sanity tests: the generator is deterministic, the metrics are right, the detector works."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pipeline import evaluate, features, score, synth  # noqa: E402


class GeneratorTests(unittest.TestCase):
    def test_deterministic(self):
        a, ma = synth.build_world(11)
        b, mb = synth.build_world(11)
        self.assertEqual(ma, mb)
        self.assertEqual(len(a.txns), len(b.txns))
        self.assertEqual(a.txns[:50], b.txns[:50])

    def test_different_seeds_differ(self):
        a, _ = synth.build_world(11)
        b, _ = synth.build_world(12)
        self.assertNotEqual(len(a.txns), len(b.txns))

    def test_planted_rings_exist(self):
        w, meta = synth.build_world(11)
        self.assertGreaterEqual(meta["n_rings"], 14)
        planted = [a for a in w.accounts.values() if a["label"]]
        self.assertGreater(len(planted), 40)
        for a in planted:
            self.assertIsNotNone(a["ring"])
            self.assertIn(a["kind"], ("individual", "business", "merchant"))

    def test_no_self_loops_and_known_accounts(self):
        w, _ = synth.build_world(11)
        for t in w.txns[:5000]:
            self.assertNotEqual(t["s"], t["d"])
            self.assertIn(t["s"], w.accounts)
            self.assertIn(t["d"], w.accounts)
            self.assertGreater(t["a"], 0)


class FeatureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.world, _ = synth.build_world(11)
        cls.feats = features.compute(cls.world.accounts, cls.world.txns, synth.WINDOW_DAYS)

    def test_every_account_has_every_feature(self):
        for aid in self.world.accounts:
            for key, _ in features.FEATURES:
                self.assertIn(key, self.feats[aid])
                self.assertIsInstance(self.feats[aid][key], float)

    def test_features_are_bounded(self):
        for aid, f in self.feats.items():
            self.assertGreaterEqual(f["pass_through"], 0.0)
            self.assertLessEqual(f["pass_through"], 1.0)
            self.assertGreaterEqual(f["active_days"], 0.0)
            self.assertLessEqual(f["active_days"], 1.0)

    def test_planted_mules_move_money_faster(self):
        mule = [self.feats[a]["fast_hold"] for a in self.world.accounts if self.world.accounts[a]["label"]]
        clean = [self.feats[a]["fast_hold"] for a in self.world.accounts if not self.world.accounts[a]["label"]]
        self.assertGreater(sum(mule) / len(mule), sum(clean) / len(clean))


class MetricTests(unittest.TestCase):
    def test_confusion_and_prf(self):
        scores = {"a": 0.9, "b": 0.8, "c": 0.2, "d": 0.1}
        labels = {"a": 1, "b": 0, "c": 1, "d": 0}
        tp, fp, fn, tn = evaluate.confusion(scores, labels, 0.5)
        self.assertEqual((tp, fp, fn, tn), (1, 1, 1, 1))
        p, r, f = evaluate.prf(tp, fp, fn)
        self.assertAlmostEqual(p, 0.5)
        self.assertAlmostEqual(r, 0.5)
        self.assertAlmostEqual(f, 0.5)

    def test_perfect_ranking_gives_ap_one(self):
        scores = {"a": 0.9, "b": 0.8, "c": 0.2}
        labels = {"a": 1, "b": 1, "c": 0}
        self.assertAlmostEqual(evaluate.average_precision(scores, labels), 1.0)

    def test_worst_ranking_gives_low_ap(self):
        scores = {"a": 0.9, "b": 0.8, "c": 0.2}
        labels = {"a": 0, "b": 0, "c": 1}
        self.assertLess(evaluate.average_precision(scores, labels), 0.4)

    def test_sweep_is_monotone_in_threshold(self):
        scores = {"a": 0.9, "b": 0.5, "c": 0.1}
        labels = {"a": 1, "b": 0, "c": 0}
        rows = evaluate.sweep(scores, labels, [], n_points=3)
        self.assertEqual([r["threshold"] for r in rows], sorted(r["threshold"] for r in rows))


class DetectorTests(unittest.TestCase):
    def test_model_beats_random_on_a_fresh_seed(self):
        calib = [synth.build_world(s) for s in (1, 2)]
        feats = [features.compute(w.accounts, w.txns, synth.WINDOW_DAYS) for w, _ in calib]
        mean, std = score.fit_scaler([f[a] for f in feats for a in f])
        rows, labels = [], []
        for (w, _), f in zip(calib, feats):
            for a in sorted(w.accounts):
                rows.append(score.standardize(f[a], mean, std))
                labels.append(w.accounts[a]["label"])
        model = score.fit_logreg(rows, labels)

        w, _ = synth.build_world(13)
        f = features.compute(w.accounts, w.txns, synth.WINDOW_DAYS)
        aids = sorted(w.accounts)
        z = score.logits(model, [score.standardize(f[a], mean, std) for a in aids])
        scores = {a: score.sigmoid(v) for a, v in zip(aids, z)}
        labels = {a: w.accounts[a]["label"] for a in aids}
        self.assertGreater(evaluate.average_precision(scores, labels), 0.8)


if __name__ == "__main__":
    unittest.main()
