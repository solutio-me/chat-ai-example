from datetime import timedelta

import pytest

from barber_demo.domain import InvalidServiceError, Service

_THIRTY_MIN = timedelta(minutes=30)


def test_valid_service() -> None:
    service = Service(id="haircut", name="Haircut", price_cents=2500, duration=_THIRTY_MIN)
    assert service.price_cents == 2500


@pytest.mark.parametrize(
    "kwargs",
    [
        {"id": "", "name": "Haircut", "price_cents": 2500, "duration": _THIRTY_MIN},
        {"id": "haircut", "name": "", "price_cents": 2500, "duration": _THIRTY_MIN},
        {"id": "haircut", "name": "Haircut", "price_cents": 0, "duration": _THIRTY_MIN},
        {"id": "haircut", "name": "Haircut", "price_cents": -100, "duration": _THIRTY_MIN},
        {"id": "haircut", "name": "Haircut", "price_cents": 2500, "duration": timedelta(0)},
    ],
)
def test_invalid_service_raises(kwargs: dict[str, object]) -> None:
    with pytest.raises(InvalidServiceError):
        Service(**kwargs)  # type: ignore[arg-type]
