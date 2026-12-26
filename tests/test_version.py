from importlib.metadata import version

import cadparts


def test_package_version_matches_distribution():
    assert cadparts.__version__ == version("cadparts-witness")
