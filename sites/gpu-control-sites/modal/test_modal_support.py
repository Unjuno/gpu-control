"""Shared lightweight doubles for Modal Dict-backed lifecycle tests."""


class FakeModalDict(dict):
    """Model the test-visible `get`/`put` and one-use claim behavior.

    This in-memory double is intentionally not a concurrency or durability
    simulator; those guarantees belong to the deployed Modal Dict service.
    """

    def put(self, key, value, *, skip_if_exists=False):
        if skip_if_exists and key in self:
            return False
        self[key] = value
        return True
