from setup.policies import POLICIES


def test_twenty_policies_and_five_personas():
    assert len(POLICIES) == 20
    assert {p["persona"] for p in POLICIES} == {"Core", "Pilot", "Crew", "Technical", "Executive"}


def test_ids_unique_and_bodies_marked_fictional():
    ids = [p["policy_id"] for p in POLICIES]
    assert len(set(ids)) == len(ids)
    for policy in POLICIES:
        assert policy["body"].endswith("Fictional policy for demonstration.")
        words = len(policy["body"].split())
        assert 60 <= words <= 160, (policy["policy_id"], words)
