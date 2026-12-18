"""
Robot task demos the laboratory runs on request, such as the PR2 vessel transfer:

which demos there are, how the transfer command is called, and the recording each saves.
"""

from __future__ import annotations

from enum import StrEnum

# %% runs


class TransferOption(StrEnum):
    """
    The transfer command's laboratory input.
    """

    BUNDLE = "--bundle"
    """
    The directory of the laboratory scene bundle.
    """

    PREVIEW = "--preview"
    """
    Prepare the initial robot laboratory in this local scenes directory.
    """

    RECORDING = "--recording"
    """
    The name under which this run saves its recording.
    """

    LIVE_URL_FILE = "--live-url-file"
    """
    The local file receiving the started live publisher's URL.
    """

    PORT = "--port"
    """
    The live publisher's port; zero selects an available local port.
    """

    DEMO = "--demo"
    """
    Which robot demo runs, a :class:`LaboratoryDemo` value; the vessel transfer by
    default.
    """


class TaskRecording(StrEnum):
    """
    The recorded results of the laboratory's native tasks.
    """

    TRANSFER = "aicor_medical_lab_pr2_transfer"
    """
    A PR2 carries the vessel from A1 to A3.
    """

    WORKFLOW = "aicor_medical_lab_pr2_workflow"
    """
    A PR2 re-sorts the rack, stores a vessel in the refrigerator and loads a balanced
    pair into the centrifuge.
    """


class LaboratoryDemo(StrEnum):
    """
    The robot demos the laboratory page offers; each value names the demo's routes.
    """

    TRANSFER = "transfer"
    """
    A PR2 carries a vessel from one rack slot to another.
    """

    WORKFLOW = "workflow"
    """
    A PR2 re-sorts the rack, stores a vessel in the refrigerator and loads a balanced
    pair into the centrifuge, driving between them.
    """

    @property
    def recording(self) -> TaskRecording:
        """
        The recording the demo saves.
        """
        return TaskRecording[self.name]

    def route(self, route: StrEnum) -> str:
        """
        :param route: One of the routes every demo answers, below the demo's name.
        :return: The demo's own route, below the laboratory's prefix.
        """
        return f"{self.value}/{route.value}"
