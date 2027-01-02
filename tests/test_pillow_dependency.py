"""Guard the Pillow minimum and exercise the viewer's headless image operations."""
from io import BytesIO
from pathlib import Path
import tomllib

from packaging.requirements import Requirement
from packaging.version import Version
from PIL import Image
import pytest


def test_pillow_dependency_floor():
    project = Path(__file__).resolve().parents[1] / "pyproject.toml"
    dependencies = tomllib.loads(project.read_text(encoding="utf-8"))["project"]["dependencies"]
    pillow, = (r for r in map(Requirement, dependencies) if r.name.casefold() == "pillow")
    assert pillow.marker is None
    assert "13.0.0" not in pillow.specifier
    assert Version(Image.__version__) >= Version("13.1.0")
    assert Image.__version__ in pillow.specifier


@pytest.mark.parametrize("format_name", ["PNG", "JPEG", "GIF"])
def test_figure_thumbnail(format_name):
    with BytesIO() as stream:
        with Image.new("RGB", (32, 16), "green") as source:
            source.save(stream, format=format_name)
        stream.seek(0)
        with Image.open(stream) as image:
            assert image.format == format_name
            image.thumbnail((16, 16))
            assert image.size == (16, 8)
