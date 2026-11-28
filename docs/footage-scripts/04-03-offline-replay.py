import json
import re

from capture import PILOT_FEEDBACK, TERNWHEEL, pilot_question_first, record


def prepare(demo):
    initial_id, _ = demo.start(TERNWHEEL)
    email, _ = demo.trace(initial_id)["drafts"]
    contact_id = email["contact"]
    edited = pilot_question_first(email["text"])
    demo.python(
        "import sys\nfrom agent import core\ncore.edit_draft(sys.argv[1], sys.argv[2], 'email', 1, text=sys.argv[3])",
        initial_id, contact_id, edited,
    )
    candidate, = json.loads(demo.run("feedback", initial_id, "--contact", contact_id, "--text", PILOT_FEEDBACK))
    assert candidate["text"] == PILOT_FEEDBACK
    approved = json.loads(demo.run("rules", "approve", candidate["id"], "--run", initial_id))
    assert approved["version"] == 2
    demo.run("regenerate", initial_id, "--contact", contact_id)
    first_id, first_output = demo.start(TERNWHEEL)
    replay_id, replay_output = demo.start(TERNWHEEL)
    diff = demo.run("diff-runs", first_id, replay_id)
    assert first_id != replay_id
    first, replay = demo.trace(first_id), demo.trace(replay_id)
    assert first["rules_hash"] == replay["rules_hash"]
    assert first["versions"]["rules"] == replay["versions"]["rules"] == approved["version"]
    assert first["route"] == replay["route"]
    assert first["drafts"] == replay["drafts"] == demo.trace(initial_id)["drafts"]
    assert replay["drafts"][0]["text"] == edited
    return first_id, replay_id, first_output, replay_output, diff


def scene(shot, demo, _url, first_id, replay_id, first_output, replay_output, diff):
    shot.terminal("Replay with the same approved rules", [
        (f'agent run "{TERNWHEEL}" --offline', "\n".join(first_output.splitlines()[:3])),
        (f'agent run "{TERNWHEEL}" --offline', "\n".join(replay_output.splitlines()[:3])),
    ], kicker="ACCOUNT CRACKER   ·   OFFLINE OUTPUT EXCERPTS")
    shot.hold(4.2)
    comparison = "\n".join(line for line in diff.splitlines()
                           if re.match(r"^(mode:|deal_size:|route:|versions:|drafts:|rules_hash )", line))
    shot.terminal("Compare the two saved runs", [
        (f"agent diff-runs {first_id} {replay_id}", comparison),
        ("Mara's first email from the replay trace", demo.trace(replay_id)["drafts"][0]["text"]),
    ], kicker="ACCOUNT CRACKER   ·   MATCHING DRAFTS")
    shot.mark()
    shot.hold(6)


if __name__ == "__main__":
    record("04-03-offline-replay", scene, prepare=prepare)
