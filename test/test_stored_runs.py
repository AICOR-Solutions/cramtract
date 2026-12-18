"""
The runs of the configured databases and their replays, as documents.
"""

from __future__ import annotations

from cramtract.stored_runs import (
    StoredRunDatabaseListing,
    StoredRunListing,
    StoredRunReplayState,
)

DATABASE = "postgresql://cram:***@db.example/runs"
"""
A database's URI as the listing shows it.
"""

LISTING = {
    "databases": [
        {
            "database": DATABASE,
            "runs": [
                {
                    "database": DATABASE,
                    "identifier": "12",
                    "task": "open the oven, run 12",
                    "robot": "pr2",
                    "environment": "kitchen",
                    "scene": "open_the_oven-12",
                },
                {
                    "database": DATABASE,
                    "identifier": "13",
                    "task": "runs, run 13",
                    "scene": "runs-13",
                },
            ],
        },
        {"database": "sqlite:////gone.sqlite", "runs": [], "problem": "no such file"},
    ]
}


def test_a_listing_reads_every_database_with_its_runs_or_its_problem():
    listing = StoredRunListing.from_json(LISTING)
    [runs, gone] = listing.databases
    assert [run.scene for run in runs.runs] == ["open_the_oven-12", "runs-13"]
    assert runs.runs[1].robot is None and runs.problem is None
    assert gone.problem == "no such file"
    assert listing.to_json() == LISTING


def test_a_database_without_a_problem_writes_none():
    assert "problem" not in StoredRunDatabaseListing(database=DATABASE).to_json()


def test_a_replay_has_ended_once_replayed_or_failed():
    assert [state for state in StoredRunReplayState if state.ended] == [
        StoredRunReplayState.REPLAYED,
        StoredRunReplayState.FAILED,
    ]
