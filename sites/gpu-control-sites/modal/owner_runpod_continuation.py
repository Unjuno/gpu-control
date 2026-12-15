"""Validate continuation of an already consumed, exact owner authorization."""
from owner_kaggle_stage_lifecycle import _valid_authorization

PREPARATION_SECONDS = 1800


def valid_continuation(auth, owner, run_id, fingerprint, plan, dispatch_at, now):
    # The signed Sites caller supplies the immutable D1 dispatch timestamp.
    # Authorization and plan must both have been live when it was consumed;
    # continuation is limited to the already reserved preparation window.
    return (type(dispatch_at) is int and type(now) is int and 0 <= dispatch_at <= now < dispatch_at + PREPARATION_SECONDS and
            _valid_authorization(auth, owner, run_id, fingerprint, plan, dispatch_at))
