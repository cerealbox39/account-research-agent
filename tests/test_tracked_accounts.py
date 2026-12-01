from agent import run, tracked_accounts


def test_tracking_uses_account_identity_across_saved_runs(tmp_path, monkeypatch):
    monkeypatch.setattr(run, "ROOT", tmp_path)
    for ident, domain in [("older", "www.Example.com."), ("newer", "example.com")]:
        run.save_trace({"run_id": ident, "input": {"name": "Example Co", "domain": domain}})
    assert tracked_accounts.tracked_accounts() == {}
    tracked_accounts.set_tracked("older", True)
    assert tracked_accounts.tracked_accounts()["example.com"]["run_id"] == "older"
    tracked_accounts.set_tracked("newer", True)
    assert list(tracked_accounts.tracked_accounts()) == ["example.com"]
    assert tracked_accounts.tracked_accounts()["example.com"]["run_id"] == "newer"
    assert tracked_accounts.set_tracked("older", False) == {}
