"""
The live and viewer information documents, and the browser module.
"""

from __future__ import annotations


import pytest

from cramtract.exceptions import UnsupportedProtocolVersion
from cramtract.live import Capability, LiveInfo, LiveInfoKey
from cramtract.version import CURRENT_VERSION

# %% information documents


def test_live_information_round_trips():
    info = LiveInfo(publisher="cramera-bridge 1.0.0", capabilities=[Capability.PLAN])
    written = info.to_json()
    assert written[LiveInfoKey.PROTOCOL_VERSION] == CURRENT_VERSION.to_json()
    assert written[LiveInfoKey.CAPABILITIES] == [Capability.PLAN.value]
    assert LiveInfo.from_json(written) == info


def test_live_information_of_another_major_version_is_refused():
    with pytest.raises(UnsupportedProtocolVersion):
        LiveInfo.from_json(
            {LiveInfoKey.PROTOCOL_VERSION: "9.0", LiveInfoKey.PUBLISHER: "x"}
        )


# %% browser module
