from datetime import timedelta

from barber_demo.domain.scheduling import BARBER_HOUSE_SERVICES


def test_barber_house_services_match_the_spec_prices_and_durations() -> None:
    by_id = {service.id: service for service in BARBER_HOUSE_SERVICES}

    assert by_id["haircut"].price_cents == 2500
    assert by_id["haircut"].duration == timedelta(minutes=30)

    assert by_id["beard_trim"].price_cents == 1500
    assert by_id["beard_trim"].duration == timedelta(minutes=20)

    assert by_id["haircut_and_beard"].price_cents == 3500
    assert by_id["haircut_and_beard"].duration == timedelta(minutes=45)


def test_service_ids_are_unique() -> None:
    ids = [service.id for service in BARBER_HOUSE_SERVICES]
    assert len(ids) == len(set(ids))
