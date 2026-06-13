import os

import pytest

from eval.calibration import mean_abs_error
from eval.judge import judge_email

pytestmark = pytest.mark.skipif(os.getenv("RUN_LIVE_TESTS") != "1", reason="live judge call")


async def test_judge_tracks_human_gold():
    """if the judge cant reproduce the human scored gold set within tolerance,
    its scores arent trustworthy so fail loudly and manually relook at the
    rubric before any regression number is believed."""
    # baseline MAE on judge is around 0.16, 0.25 leaves headroom for the judge's
    # run to run wobble while still tripping on a real drift ( roughly 0.15/dim shift)
    mae = await mean_abs_error(judge_email)
    assert mae < 0.25, (
        f"judge drifted from human gold (MAE={mae:.2f}). recalibrate the rubric / "
        "rereview the gold scores before trusting eval numbers."
    )
