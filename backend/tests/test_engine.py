from broker.models import Job


def test_duplicate_key(make_engine):
    engine = make_engine()
    first, created = engine.submit("vision", 1, 1, 20, client_key="k1")
    second, created_again = engine.submit("vision", 1, 1, 20, client_key="k1")
    assert (created, created_again) == (True, False)
    assert second.id == first.id
    assert Job.objects.count() == 1
