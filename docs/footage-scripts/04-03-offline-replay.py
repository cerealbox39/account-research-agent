import json
import re

from capture import JAMES, REASON, record


def prepare(demo):
    first_id, _ = demo.start()
    demo.small(first_id)
    demo.edit_first_email(first_id)
    candidate, = json.loads(demo.run("feedback", first_id, "--contact", JAMES, "--tag", "too long"))
    assert candidate["text"] == "Keep first emails under 90 words."
    approved = json.loads(demo.run("rules", "approve", candidate["id"], "--run", first_id))
    assert approved["version"] == 2
    demo.run("regenerate", first_id, "--contact", JAMES)
    replay_id, run_output = demo.start()
    route, regenerated = demo.small(replay_id)
    diff = demo.run("diff-runs", first_id, replay_id)
    assert first_id != replay_id
    assert demo.trace(first_id)["rules_hash"] == demo.trace(replay_id)["rules_hash"]
    assert demo.first_email(first_id) == demo.first_email(replay_id)
    return first_id, replay_id, run_output, route, regenerated, diff


def scene(shot, demo, _url, first_id, replay_id, run_output, route, regenerated, diff):
    shot.terminal("Replay with the same approved rules", [
        ('agent run "Meridian Bank" --offline', "\n".join(run_output.splitlines()[:3])),
        (f'agent route {replay_id} --reuse-research --band small --reason "{REASON}"',
         "\n".join(row for row in route.splitlines() if row.startswith(("REP band override:", "Route:")))),
        (f"agent regenerate {replay_id} --contact {JAMES}",
         "\n".join(row for row in regenerated.splitlines() if "rules v2" in row)),
    ], kicker="ACCOUNT CRACKER   ·   OFFLINE OUTPUT EXCERPTS")
    shot.hold(4.2)
    comparison = "\n".join(line for line in diff.splitlines()
                           if re.match(r"^(mode:|deal_size:|route:|versions:|drafts:|feedback:|rules_hash )", line))
    shot.terminal("Compare the two saved runs", [
        (f"agent diff-runs {first_id} {replay_id}", comparison),
        ("Compare d_c_james_01 from both saved traces", demo.first_email(replay_id)["text"]),
    ], kicker="ACCOUNT CRACKER   ·   MATCHING JAMES DRAFT")
    shot.mark()
    shot.hold(6)


if __name__ == "__main__":
    record("04-03-offline-replay", scene, prepare=prepare)
