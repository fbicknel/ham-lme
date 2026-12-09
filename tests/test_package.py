from importlib.metadata import version

import ham_lme

def test_package_version():
    assert ham_lme.__version__ == version("ham-lme")
