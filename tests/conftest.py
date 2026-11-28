import pytest
from ham_lme.synthetic import seed

@pytest.fixture
def sample_db(tmp_path):
    path = tmp_path / "sample.db"
    seed(path)
    return path
