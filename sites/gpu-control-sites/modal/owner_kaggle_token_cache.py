"""Process-local reuse of a verified, short-lived Kaggle control credential.

Only the trusted adapter uses this cache. It must never be mounted into a
notebook or owner-code sandbox, persisted, logged, or returned to a client.
"""
import hashlib
import math
import threading
import time

from owner_kaggle_token_guard import KaggleTokenRateLimited, MAX_EPHEMERAL_ADMIN_SECONDS


class EphemeralControlTokenCache:
    def __init__(self):
        self._lock = threading.Lock()
        self._entry = None
        self._cooldown = None

    def get(self, root, owner, required_seconds, mint):
        if (not isinstance(root, str) or not root or not isinstance(owner, str) or not owner or
                type(required_seconds) is not int or not 60 <= required_seconds <= 720 or
                not callable(mint)):
            raise ValueError('kaggle_ephemeral_token_unavailable')
        binding = (hashlib.sha256(root.encode('utf-8')).digest(), owner)
        with self._lock:
            now = time.monotonic()
            if self._cooldown is not None and self._cooldown[0] == owner:
                remaining = math.ceil(self._cooldown[1] - now)
                if remaining > 0:
                    raise KaggleTokenRateLimited(remaining, self._cooldown[2])
            self._cooldown = None
            entry = self._entry
            if (entry is not None and entry['binding'] == binding and
                    entry['deadline'] - time.monotonic() >= required_seconds and
                    entry['expires_at'] - time.time() >= required_seconds):
                return entry['token']
            # Never fall back to a stale or differently bound token on failure.
            self._entry = None
            started = time.monotonic()
            try:
                token, expires_at = mint(root, owner, MAX_EPHEMERAL_ADMIN_SECONDS,
                                         include_expiration=True)
                now_mono, now_wall = time.monotonic(), time.time()
                remaining = expires_at - now_wall
                # The verifier, not the requested duration, is authoritative.
                # Reserve time for clock skew and bound the monotonic deadline
                # even if the wall clock changes after issuance.
                deadline = min(now_mono + remaining - 10,
                               started + MAX_EPHEMERAL_ADMIN_SECONDS - 10)
                if (not isinstance(token, str) or not token or type(expires_at) is not int or
                        remaining < required_seconds + 10 or deadline - now_mono < required_seconds):
                    raise ValueError('invalid_expiration')
                self._entry = {'binding': binding, 'token': token,
                               'expires_at': expires_at - 10, 'deadline': deadline}
                return token
            except KaggleTokenRateLimited as error:
                self._cooldown = (owner, time.monotonic() + error.retry_after_seconds, error.operation)
                raise KaggleTokenRateLimited(error.retry_after_seconds, error.operation) from None
            except Exception:
                raise ValueError('kaggle_ephemeral_token_unavailable') from None
