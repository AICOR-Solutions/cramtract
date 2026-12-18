"""
The state of a task demo the laboratory runs on request.
"""

from __future__ import annotations

from cramtract.laboratory.runs import LaboratoryDemo, TaskRecording

SCENE = "aicor_medical_lab_pr2_transfer"
"""
The recording the transfer demo saves.
"""

FAILURE = "the vessel is still held"
"""
Why the demo of the test failed.
"""


# %% demos


def test_every_demo_saves_a_recording_of_its_own():
    recordings = [demo.recording for demo in LaboratoryDemo]
    assert set(recordings) == set(TaskRecording)
    assert len(recordings) == len(set(recordings))
