import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import publish_release as publish


@pytest.mark.parametrize("is_draft, prerelease, tag", [
    (False, False, "v1.1.1"), (True, True, "v1.1.1"), (True, False, "v9.0.0")
])
def test_refuse_wrong_release(monkeypatch, is_draft, prerelease, tag):
    monkeypatch.setattr(publish, "run", lambda *a, **k: json.dumps(
        dict(isDraft=is_draft, isPrerelease=prerelease, tagName=tag, assets=[])))
    with pytest.raises(ValueError):
        publish.draft("v1.1.1")


def test_draft_assets(monkeypatch):
    monkeypatch.setattr(publish, "run", lambda *a, **k: json.dumps(
        dict(isDraft=True, isPrerelease=False, tagName="v1.1.1",
             assets=[{"name": "SHA256SUMS"}])))
    assert publish.draft("v1.1.1") == {"SHA256SUMS"}
