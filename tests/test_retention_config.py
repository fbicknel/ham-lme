import pytest

from ham_lme.config import load_config
from ham_lme.retention_policy import RetentionPolicy


def test_retention_defaults(tmp_path):
    assert load_config(tmp_path / "missing.yaml").retention == RetentionPolicy()


def test_retention_override(tmp_path):
    path = tmp_path / "config.yaml"
    path.write_text("retention:\n  initial_review_interval_days: 4\n")
    assert load_config(path).retention == RetentionPolicy(initial_review_interval_days=4)


@pytest.mark.parametrize("setting", ["unknown: 1", "success_multiplier: 0", "review_threshold: true"])
def test_invalid_retention_config(tmp_path, setting):
    path = tmp_path / "config.yaml"
    path.write_text("retention:\n  " + setting + "\n")
    with pytest.raises(ValueError):
        load_config(path)
