import csv, tempfile, unittest
from pathlib import Path
from agent import Agent, Location, normalize_zip, miles

class AgentTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.agent=Agent(Path(self.temp.name)/"test.sqlite",lookup=lambda z:Location("Glenolden","PA",39.9124,-75.2861))
    def tearDown(self): self.temp.cleanup()
    def test_source(self):
        self.assertEqual(len(self.agent.clusters),22);self.assertEqual(len(self.agent.history),110)
        self.assertEqual(sum(sum(d.values()) for d in self.agent.history.values()),374)
    def test_zip(self):
        self.assertEqual(normalize_zip("01234-1234"),"01234")
        for bad in ["abc","1234","123456"]:
            with self.assertRaises(ValueError):normalize_zip(bad)
    def test_existing(self):
        self.assertEqual(self.agent.assign("19143")["cluster"],1)
        self.assertTrue(self.agent.assign("19143")["saved"])
        self.assertEqual(len(self.agent.export_rows()),1)
    def test_conflicts(self):
        for z in ("19119","19064","19703"):
            self.assertTrue(self.agent.assign(z)["review_required"])
        self.assertEqual(self.agent.recommend("19703")["cluster"],19)
        self.assertEqual(len(self.agent.export_rows()),0)
    def test_new(self):
        out=self.agent.assign("19099")
        self.assertEqual(out["cluster"],22);self.assertTrue(out["saved"])
        self.assertEqual(self.agent.assign("19099")["method"],"saved")
    def test_regions(self):
        r=self.agent.assign("99999",Location("Seattle","WA",47.6,-122.3))
        self.assertTrue(r["review_required"]);self.assertIsNone(r["cluster"])
        r=self.agent.recommend("99998",Location("Philadelphia","PA",39.9953,-75.2809))
        self.assertIn(r["cluster"],range(1,8))
    def test_review_and_no_overwrite(self):
        self.agent.record("19119",5)
        self.assertEqual(self.agent.recommend("19119")["cluster"],5)
        with self.assertRaises(ValueError): self.agent.record("19119",6)
    def test_far(self):
        r=self.agent.assign("99997",Location("Pittsburgh","PA",40.44,-79.99))
        self.assertTrue(r["review_required"]);self.assertFalse(r["saved"])
    def test_distance(self):
        self.assertAlmostEqual(miles(0,0,0,1),69.09,places=1)
if __name__=="__main__":unittest.main()
