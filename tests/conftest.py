from collections.abc import Iterator

import pytest

from tests.stand_in import StandIn, running_stand_in


@pytest.fixture
def service() -> Iterator[StandIn]:
    with running_stand_in() as stand_in:
        yield stand_in
