"""Create synthetic parser inputs once per test session."""

from pathlib import Path

import pytest

from tests.card_pdf import write_parser_samples


@pytest.fixture(scope="session")
def parser_samples(tmp_path_factory: pytest.TempPathFactory) -> Path:
    directory = tmp_path_factory.mktemp("parser-samples")
    write_parser_samples(directory)
    return directory
