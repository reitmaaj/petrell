import unittest
from collections import Counter
from petrell import Atom, Transition
from examples.iliad.threads import Thread, Threads
from examples.iliad.closure import assess, coherence
from examples.iliad.scenes import dramatic_scenes

class NarrativeTests(unittest.TestCase):
    def test_grievance_resolves(self):
        grievance = Atom("grievance",("a","b"))
        reconciled = Atom("reconciled",("a","b"))
        before = Counter({grievance:1})
        after = Counter({reconciled:1})
        tracker = Threads(before)
        changes = tracker.advance(1,before,after,Transition(0,(grievance,),(reconciled,)))
        self.assertEqual(changes[0].status,"resolved")
        self.assertFalse(tracker.active)

    def test_unknown_ending_not_resolution(self):
        grievance = Atom("grievance",("a","b"))
        before = Counter({grievance:1})
        tracker = Threads(before)
        changes = tracker.advance(1,before,Counter(),Transition(0,(grievance,),()))
        self.assertEqual(changes[0].status,"ended")

    def test_closure_requires_principal_resolution(self):
        a = Thread(("honour","a","b"),"q",1,1,"opened")
        b = Thread(("burial","c"),"q",2,2,"opened")
        c = Thread(("embassy","d","a"),"q",3,3,"opened")
        ar = Thread(a.key,"q",1,4,"resolved")
        br = Thread(b.key,"q",2,5,"tragic")
        cr = Thread(c.key,"q",3,4,"denied")
        log = [((a,),(a,)),((b,),(a,b)),((c,),(a,b,c)),
               ((ar,cr),(b,)),((br,),())]
        reports = list(assess(log,minimum=1))
        self.assertFalse(any(r.candidate for r in reports[:-1]))
        self.assertTrue(reports[-1].candidate)
        self.assertEqual(reports[-1].coverage,1)

    def test_scene_preserves_order(self):
        events = [("a","withdraw","b"),("c","advance","camp"),("a","petition","g")]
        dramatic = [((),())]*3
        trace = [(),(),(1,)]
        result = list(dramatic_scenes(events,dramatic,trace))
        self.assertEqual([e for s in result for e in s.events],events)
        self.assertEqual(coherence(events,dramatic,trace)["resource_linked_events"],1)

if __name__ == "__main__":
    unittest.main()
