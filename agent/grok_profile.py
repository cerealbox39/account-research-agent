"""Personal Grok Bot memory, shared across sessions on a member's computer."""

import os
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .drafts import settings_for
from .outreach_feedback import text_key


class Profile(BaseModel):
    model_config = ConfigDict(extra="forbid")
    length: Literal["short", "standard"]
    language: Literal["en", "id", "vi"]
    channel: Literal["both", "email", "linkedin"]
    report_format: Literal["tldr", "full"]
    research: list[Literal["Engineering", "AI adoption", "Recent news", "Buying centre"]] = Field(
        min_length=1, max_length=4
    )
    angle: Literal["Strongest evidence", "Engineering capacity", "Modernisation", "Reliability"]
    include_case_studies: bool = Field(strict=True)
    reply_alerts: Literal["all", "actionable"]
    criteria: list[str] = Field(default_factory=list, max_length=20)

    @field_validator("research", "criteria")
    @classmethod
    def unique_items(cls, values):
        values = [v.strip() for v in values]
        if len(set(values)) != len(values) or any(not v or len(v) > 300 for v in values):
            raise ValueError("Use distinct, non-empty criteria of up to 300 characters each.")
        return values


class Update(BaseModel):
    revision: int = Field(ge=0)
    profile: Profile


def memory():
    folder = Path(os.getenv("XDG_STATE_HOME") or Path.home() / ".local/state") / "account-cracker"
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    db = sqlite3.connect(folder / "grok.sqlite3")
    db.execute("CREATE TABLE IF NOT EXISTS preferences (revision INTEGER PRIMARY KEY, body TEXT NOT NULL)")
    db.execute(
        "CREATE TABLE IF NOT EXISTS exclusions (domain TEXT, url TEXT, quote TEXT, reason TEXT, PRIMARY KEY(domain,url,quote))"
    )
    db.execute("""CREATE TABLE IF NOT EXISTS drafts (
        domain TEXT, recipient TEXT, channel TEXT, day INTEGER, text TEXT,
        PRIMARY KEY(domain,recipient,channel,day))""")
    return db


def read_profile():
    with closing(memory()) as db:
        row = db.execute("SELECT revision, body FROM preferences ORDER BY revision DESC LIMIT 1").fetchone()
    if row:
        return {"revision": row[0], "profile": Profile.model_validate_json(row[1]).model_dump()}
    settings = settings_for()
    return {
        "revision": 0,
        "profile": Profile(
            length=settings["length"],
            language=settings["language"],
            include_case_studies=settings["include_case_studies"],
            channel="both",
            report_format="tldr",
            research=["Engineering", "Buying centre"],
            angle="Strongest evidence",
            reply_alerts="actionable",
        ).model_dump(),
    }


def save_profile(update):
    with closing(memory()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        (version,) = db.execute("SELECT COALESCE(MAX(revision), 0) FROM preferences").fetchone()
        if version != update.revision:
            raise ValueError("Preferences changed in another session. Reload before saving.")
        db.execute("INSERT INTO preferences VALUES (?,?)", (version + 1, update.profile.model_dump_json()))
    return {"revision": version + 1, "profile": update.profile.model_dump()}


def flag_finding(domain, url, quote, reason):
    if not text_key(quote) or not reason.strip():
        raise ValueError("Supply the disputed passage and the reason.")
    with closing(memory()) as db, db:
        db.execute(
            "INSERT OR REPLACE INTO exclusions VALUES (?,?,?,?)", (domain, url, text_key(quote), reason.strip())
        )


def exclusions(domain):
    with closing(memory()) as db:
        return db.execute("SELECT url,quote FROM exclusions WHERE domain=?", (domain,)).fetchall()


def earlier_drafts(domain):
    with closing(memory()) as db:
        rows = db.execute("SELECT recipient, channel, day, text FROM drafts WHERE domain=?", (domain,)).fetchall()
    return [
        {"contact": name.casefold(), "recipient": name, "channel": channel, "day": day, "text": text}
        for name, channel, day, text in rows
    ]


def remember_drafts(domain, drafts, revision):
    from .outreach_writer import duplicate_recipient_copy

    with closing(memory()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        (current,) = db.execute("SELECT MAX(revision) FROM preferences").fetchone()
        if current != revision:
            raise ValueError("Preferences changed during review. Re-run using the saved preferences.")
        peers = [
            {"recipient": name, "contact": name.casefold(), "text": text}
            for name, text in db.execute("SELECT recipient,text FROM drafts WHERE domain=?", (domain,))
        ]
        for draft in drafts:
            row = {**draft, "contact": draft["recipient"].casefold()}
            if duplicate_recipient_copy(row, row["text"], peers):
                raise ValueError("Another recipient has the same copy. Revise the argument for this person.")
            peers.append(row)
        db.executemany(
            "INSERT OR REPLACE INTO drafts VALUES (?,?,?,?,?)",
            [(domain, row["recipient"], row["channel"], row["day"], row["text"]) for row in drafts],
        )
