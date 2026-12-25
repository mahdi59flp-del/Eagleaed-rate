import unittest
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from verified_rate_guard import Quote, State, evaluate

NOW = datetime(2026,12,25,11,0,tzinfo=timezone.utc)
S = State(80500, NOW-timedelta(minutes=10), NOW-timedelta(minutes=20))
Q = Quote("A", "origin-A", "tehran", "cash", "sell", "IRT", NOW-timedelta(minutes=2), 80200, True, True)
R = replace(Q, source="B", origin="origin-B", value=80200)
def go(q=None, s=S):
    return evaluate([Q,R] if q is None else q,s,NOW,target_market="tehran",target_instrument="cash")
class GuardTest(unittest.TestCase):
    def test_exact_threshold(self):
        self.assertEqual((go().reason,go().market,go().channel),("eligible",80200,80700))
    def test_below(self):
        self.assertEqual(go([replace(Q,value=80199),replace(R,value=80199)]).reason,"below-threshold")
    def test_down(self):
        self.assertEqual(go([replace(Q,value=79800),replace(R,value=79800)]).channel,80300)
    def test_disagreement(self):
        self.assertEqual(go([Q,replace(R,value=80401)]).reason,"sources-disagree")
    def test_agreement_inclusive(self):
        self.assertEqual(go([Q,replace(R,value=80400)]).market,80300)
    def test_rial(self):
        self.assertEqual(go([Q,replace(R,value=802000,unit="IRR")]).channel,80700)
    def test_reject_fractional(self):
        self.assertEqual(go([Q,replace(R,value=802001,unit="IRR")]).reason,"insufficient-independent-quotes")
    def test_stale(self):
        self.assertEqual(go([Q,replace(R,timestamp=NOW-timedelta(minutes=16))]).reason,"insufficient-independent-quotes")
    def test_future(self):
        self.assertEqual(go([Q,replace(R,timestamp=NOW+timedelta(minutes=2))]).reason,"insufficient-independent-quotes")
    def test_wrong_market(self):
        self.assertEqual(go([Q,replace(R,market="dubai")]).reason,"insufficient-independent-quotes")
    def test_remittance(self):
        self.assertEqual(go([Q,replace(R,instrument="remittance")]).reason,"insufficient-independent-quotes")
    def test_buy(self):
        self.assertEqual(go([Q,replace(R,side="buy")]).reason,"insufficient-independent-quotes")
    def test_derived(self):
        self.assertEqual(go([Q,replace(R,direct=False)]).reason,"insufficient-independent-quotes")
    def test_permission(self):
        self.assertEqual(go([Q,replace(R,permitted=False)]).reason,"insufficient-independent-quotes")
    def test_same_origin(self):
        self.assertEqual(go([Q,replace(R,origin=Q.origin)]).reason,"insufficient-independent-quotes")
    def test_conflicting_origin(self):
        self.assertEqual(go([Q,replace(R,origin=Q.origin,value=80201)]).reason,"ambiguous-origin")
    def test_manual(self):
        self.assertEqual(go(s=replace(S,manual_until=NOW+timedelta(minutes=1))).reason,"owner-manual-hold")
    def test_manual_expired(self):
        self.assertEqual(go(s=replace(S,manual_until=NOW)).reason,"eligible")
    def test_pending(self):
        self.assertEqual(go(s=replace(S,pending=True)).reason,"reconcile-pending")
    def test_stale_baseline(self):
        self.assertEqual(go(s=replace(S,last_market_timestamp=Q.timestamp)).reason,"no-new-verified-market")
    def test_cooldown(self):
        self.assertEqual(go(s=replace(S,last_time=NOW-timedelta(minutes=4))).reason,"cooldown")
    def test_duplicates(self):
        self.assertEqual(go(s=replace(S,last_published=80700)).reason,"below-threshold")
    def test_no_quotes(self):
        self.assertEqual(go([]).reason,"insufficient-independent-quotes")
    def test_bad_unit(self):
        self.assertEqual(go([Q,replace(R,unit="USD")]).reason,"insufficient-independent-quotes")
if __name__ == "__main__":
    unittest.main()
