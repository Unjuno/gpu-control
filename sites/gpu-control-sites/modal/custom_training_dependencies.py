"""Fetch only hash-pinned Python wheels; package code is never run here."""
import hashlib
import json
import re
import shutil
import signal
import threading
import time
from pathlib import Path
from urllib.parse import quote, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from packaging.specifiers import InvalidSpecifier, SpecifierSet
from packaging.tags import compatible_tags, cpython_tags, platform_tags
from packaging.utils import InvalidWheelFilename, canonicalize_name, parse_wheel_filename
from packaging.version import InvalidVersion, Version


MAX_LOCK_BYTES = 64 * 1024
MAX_PACKAGES = 128
MAX_WHEELHOUSE_BYTES = 4 * 1024 * 1024 * 1024
RUNPOD_WHEEL_BYTES = 1024**3
RUNPOD_LEGACY_WHEELHOUSE = 2 * 1024**3
MAX_INDEX_BYTES = 4 * 1024 * 1024
PACKAGE = re.compile(r"^([A-Za-z0-9][A-Za-z0-9_.-]{0,127})==([A-Za-z0-9][A-Za-z0-9.!+_-]{0,127})$")
HASH = re.compile(r"^--hash=sha256:([0-9a-f]{64})$")


NO_WHEELS = b'# no additional wheels\n'


def runpod_wheel_limit(plan):
    """Only a funded, image-bound approval can opt in to larger transfers."""
    funding = plan.get("funding")
    image = plan.get("image_digest")
    if (plan.get("provider") == "runpod_gpu" and plan.get("release_bound") is True and
            plan.get("provider_charge_hard_capped") is True and isinstance(funding, dict) and
            isinstance(image, str) and re.fullmatch(r"sha256:[0-9a-f]{64}", image) and
            funding.get("large_input_worker_digest") == image and
            type(funding.get("wheelhouse_limit_bytes")) is int and
            funding["wheelhouse_limit_bytes"] == MAX_WHEELHOUSE_BYTES):
        return MAX_WHEELHOUSE_BYTES
    return RUNPOD_LEGACY_WHEELHOUSE


RUNPOD_SINGLE_PROFILES = (
    ['RTX 3090'], ['RTX A4000'], ['RTX A5000'], ['A40'], ['RTX A6000'], ['RTX 4090'],
)


def runpod_evaluation_profiles(profiles):
    # The historical evaluation contract admits T4 and L4 together only.
    return profiles if profiles in RUNPOD_SINGLE_PROFILES else ['T4', 'L4']


def standalone_evaluation(manifest, provider):
    """Only the generated evaluation profile may have zero installed packages."""
    return (provider in ('kaggle', 'runpod_gpu') and isinstance(manifest, dict) and
            type(manifest.get('schema_version')) is int and
            isinstance(manifest.get('entrypoint'), str) and manifest == {
                'schema_version': 1, 'task': 'evaluate', 'entrypoint': manifest['entrypoint'],
                'python_version': '3.13' if provider == 'kaggle' else '3.12',
                'dependencies_lock': '.gpu-control/generated-requirements.lock',
                'gpu_profiles': ['T4'] if provider == 'kaggle' else runpod_evaluation_profiles(manifest.get('gpu_profiles')),
                'outputs': ['metrics.json']})


def standalone_plan(plan, provider):
    overlay = plan.get('experiment_overlay')
    return (isinstance(overlay, dict) and overlay.get('lock_text') == NO_WHEELS.decode('ascii') and
            plan.get('lock_sha256') == hashlib.sha256(NO_WHEELS).hexdigest() and
            standalone_evaluation(plan.get('manifest'), provider) and
            'kaggle_runtime_packages' not in plan and 'kaggle_runtime_package_names' not in plan)


def stage_without_wheels(lock, destination, **kwargs):
    # Validate the actual bytes after snapshot materialization as well as
    # the approved plan. Never fall back here on a wheel resolution failure.
    if lock.read_bytes() != NO_WHEELS:
        raise ValueError('training_lock_mismatch')
    return download_locked_wheels(lock, destination, allow_empty=True, **kwargs)


def validate_kaggle_runtime_packages(value):
    """Exact provider-package versions, not hashes or a pinned runtime image."""
    if (not isinstance(value, dict) or not 1 <= len(value) <= 32 or any(
            not isinstance(name, str) or len(name) > 128 or
            re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', name) is None or
            not isinstance(version, str) or
            re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9.!+_-]{0,127}', version) is None
            for name, version in value.items())):
        raise ValueError('invalid_kaggle_runtime_packages')
    return dict(value)


def validate_hashed_lock(path, *, allow_empty=False):
    if type(allow_empty) is not bool:
        raise ValueError('training_lock_invalid')
    path = Path(path)
    if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_LOCK_BYTES:
        raise ValueError("training_lock_invalid")
    try:
        text = path.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError) as exc:
        raise ValueError("training_lock_invalid") from exc
    packages = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        fields = line.split()
        match = PACKAGE.fullmatch(fields[0]) if fields else None
        hashes = [HASH.fullmatch(value) for value in fields[1:]]
        if (match is None or not hashes or any(value is None for value in hashes) or
                len(fields) != 1 + len(hashes)):
            raise ValueError("training_lock_must_pin_wheel_hashes")
        name = re.sub(r"[-_.]+", "-", match.group(1)).lower()
        if name in packages:
            raise ValueError("training_lock_duplicate_package")
        packages[name] = {"version": match.group(2), "hashes": {value.group(1) for value in hashes}}
        if len(packages) > MAX_PACKAGES:
            raise ValueError("training_lock_package_limit")
    if not packages and not allow_empty:
        raise ValueError("training_lock_empty")
    return packages


def split_kaggle_runtime_lock(path, runtime_packages):
    """Keep the source lock intact while excluding explicitly matching runtime packages."""
    runtime_packages = validate_kaggle_runtime_packages(runtime_packages)
    packages = validate_hashed_lock(path, allow_empty=True)
    for name, version in runtime_packages.items():
        if name in packages and packages[name]['version'] != version:
            raise ValueError('kaggle_runtime_lock_version_mismatch')
    lines = []
    for raw in Path(path).read_text(encoding='utf-8').splitlines():
        fields = raw.strip().split()
        match = PACKAGE.fullmatch(fields[0]) if fields and not fields[0].startswith('#') else None
        name = re.sub(r'[-_.]+', '-', match.group(1)).lower() if match else None
        if name not in runtime_packages:
            lines.append(raw)
    return '\n'.join(lines) + '\n'


def resolve_kaggle_runtime_packages(path, declared, selection):
    """Recompute a plan's explicit selection from the original hash-locked source."""
    base = validate_kaggle_runtime_packages(declared) if declared is not None else {}
    if selection is None:
        return base or None
    if (not isinstance(selection, dict) or set(selection) != {'names', 'packages'} or
            not isinstance(selection['names'], list) or not 1 <= len(selection['names']) <= 32 or
            any(not isinstance(name, str) for name in selection['names']) or
            selection['names'] != sorted(set(selection['names']))):
        raise ValueError('invalid_kaggle_runtime_packages')
    expected = validate_kaggle_runtime_packages(selection['packages'])
    locked = validate_hashed_lock(path, allow_empty=bool(base))
    for name in selection['names']:
        if name not in locked:
            raise ValueError('kaggle_runtime_lock_version_mismatch')
        if name in base and base[name] != locked[name]['version']:
            raise ValueError('kaggle_runtime_lock_version_mismatch')
        base[name] = locked[name]['version']
    if base != expected:
        raise ValueError('kaggle_runtime_lock_version_mismatch')
    split_kaggle_runtime_lock(path, base)
    return base


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *_args, **_kwargs):
        return None


def _trusted_url(url, host):
    if not isinstance(url, str) or len(url) > 4096:
        return False
    parsed = urlsplit(url)
    return (parsed.scheme == "https" and parsed.hostname == host and parsed.netloc == host and
            not parsed.username and not parsed.password and not parsed.query and not parsed.fragment)


def _supports_entire_python_minor(requirement, python_version):
    """Do not guess the GPU image's patch version from its minor version."""
    if not requirement:
        return True
    specifiers = SpecifierSet(requirement)
    target = tuple(int(part) for part in python_version.split("."))
    for specifier in specifiers:
        if specifier.operator == "===":
            return False
        version = Version(specifier.version.removesuffix(".*"))
        if len(version.release) >= 3 and version.release[:2] == target:
            # This lower bound includes every normal patch in the minor.
            if not (specifier.operator == ">=" and version.release[2:] == (0,)
                    and not version.is_prerelease and not version.is_postrelease
                    and version.local is None):
                return False
    return all(specifiers.contains(f"{python_version}.{patch}", prereleases=True)
               for patch in (0, 1, 999999))


def download_locked_wheels(lock_path, destination, *, python_version, timeout=220, open_url=None,
                           max_total_bytes=None, max_wheel_bytes=None, allow_empty=False, kaggle_runtime_packages=None):
    """Stream locked PyPI wheels under a process-wide hard deadline.

    The dedicated trusted staging process is single-threaded and owns SIGALRM.
    Refuse when another thread or timer already owns that process state.
    """
    if not isinstance(timeout, (int, float)) or isinstance(timeout, bool) or not 0 < timeout <= 300:
        raise ValueError("training_download_timeout_invalid")
    if max_wheel_bytes is not None and (type(max_wheel_bytes) is not int or
            not 1 <= max_wheel_bytes <= MAX_WHEELHOUSE_BYTES):
        raise ValueError("training_wheelhouse_limit_invalid")
    if max_total_bytes is not None and (type(max_total_bytes) is not int or
            not 1 <= max_total_bytes <= MAX_WHEELHOUSE_BYTES):
        raise ValueError("training_wheelhouse_limit_invalid")
    if threading.current_thread() is not threading.main_thread() or signal.getitimer(signal.ITIMER_REAL)[0] != 0:
        raise ValueError("training_download_deadline_unavailable")
    previous = signal.getsignal(signal.SIGALRM)
    def alarm(_signum, _frame):
        raise TimeoutError("training_download_timeout")
    signal.signal(signal.SIGALRM, alarm)
    try:
        signal.setitimer(signal.ITIMER_REAL, timeout)
        return _download_locked_wheels(lock_path, destination, python_version=python_version,
                                       timeout=timeout, open_url=open_url, max_total_bytes=max_total_bytes,
                                       max_wheel_bytes=max_wheel_bytes,
                                       allow_empty=allow_empty, kaggle_runtime_packages=kaggle_runtime_packages)
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)


def _download_locked_wheels(lock_path, destination, *, python_version, timeout, open_url, max_total_bytes, max_wheel_bytes, allow_empty,
                            kaggle_runtime_packages):
    if python_version not in {"3.11", "3.12", "3.13"}:
        raise ValueError("training_python_version_invalid")
    lock_path = Path(lock_path)
    expected = validate_hashed_lock(lock_path, allow_empty=allow_empty)
    if kaggle_runtime_packages is not None:
        split_kaggle_runtime_lock(lock_path, kaggle_runtime_packages)
        expected = {name: value for name, value in expected.items() if name not in kaggle_runtime_packages}
    destination = Path(destination)
    destination.mkdir(mode=0o700, parents=False, exist_ok=False)
    opener = open_url or build_opener(_NoRedirect()).open
    try:
        total = 0
        wheel_hashes = []
        selected = []
        deadline = time.monotonic() + timeout
        py = tuple(int(part) for part in python_version.split("."))
        platforms = list(platform_tags())
        tags = list(cpython_tags(python_version=py, platforms=platforms)) + list(
            compatible_tags(python_version=py, interpreter=f"cp{py[0]}{py[1]}", platforms=platforms))
        rank = {tag: index for index, tag in reversed(list(enumerate(tags)))}
        def remaining_time():
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError("training_download_timeout")
            return min(remaining, 30)
        for requested_name, record in expected.items():
            remaining = (MAX_WHEELHOUSE_BYTES if max_total_bytes is None else max_total_bytes) - total
            if remaining <= 0:
                raise ValueError("training_wheelhouse_too_large")
            index_url = f"https://pypi.org/pypi/{quote(requested_name, safe='')}/{quote(record['version'], safe='')}/json"
            with opener(Request(index_url, headers={"User-Agent": "gpu-control-sites"}), timeout=remaining_time()) as response:
                raw = response.read(MAX_INDEX_BYTES + 1)
            if len(raw) > MAX_INDEX_BYTES:
                raise ValueError("training_package_index_too_large")
            try:
                payload = json.loads(raw)
                urls = payload["urls"]
                requested_version = Version(record["version"])
            except (ValueError, TypeError, KeyError, InvalidVersion) as exc:
                raise ValueError("training_package_index_invalid") from exc
            if not isinstance(urls, list) or len(urls) > 10_000:
                raise ValueError("training_package_index_invalid")
            candidates = []
            oversized = False
            for item in urls:
                if not isinstance(item, dict) or item.get("packagetype") != "bdist_wheel" or item.get("yanked") is True:
                    continue
                filename, url, size = item.get("filename"), item.get("url"), item.get("size")
                digest = item.get("digests", {}).get("sha256") if isinstance(item.get("digests"), dict) else None
                if (not isinstance(filename, str) or len(filename) > 255 or Path(filename).name != filename or
                        not _trusted_url(url, "files.pythonhosted.org") or type(size) is not int or
                        size <= 0 or digest not in record["hashes"]):
                    continue
                try:
                    package, version, _build, wheel_tags = parse_wheel_filename(filename)
                    python_requires = item.get("requires_python")
                    if not _supports_entire_python_minor(python_requires, python_version):
                        continue
                except (InvalidWheelFilename, InvalidSpecifier, InvalidVersion, TypeError):
                    continue
                if canonicalize_name(str(package)) != requested_name or version != requested_version:
                    continue
                matching = [rank[tag] for tag in wheel_tags if tag in rank]
                if matching:
                    if size > remaining or (max_wheel_bytes is not None and size > max_wheel_bytes):
                        oversized = True
                    else:
                        candidates.append((min(matching), filename, url, size, digest))
            if not candidates:
                if oversized:
                    raise ValueError("training_wheelhouse_too_large")
                raise ValueError("training_locked_wheel_unavailable")
            _, filename, url, size, expected_digest = min(candidates)
            # Resolve every locked wheel and reserve its declared size before
            # downloading any bytes. Otherwise a late large package can waste
            # an entire source-staging allocation and partial wheel downloads.
            selected.append((filename, url, size, expected_digest))
            total += size
        for filename, url, size, expected_digest in selected:
            digest = hashlib.sha256()
            written = 0
            path = destination / filename
            with opener(Request(url, headers={"User-Agent": "gpu-control-sites"}), timeout=remaining_time()) as response:
                with path.open("xb") as stream:
                    while True:
                        remaining_time()
                        chunk = response.read(min(1024 * 1024, size - written + 1))
                        if not chunk:
                            break
                        written += len(chunk)
                        if written > size:
                            raise ValueError("training_wheelhouse_too_large")
                        stream.write(chunk)
                        digest.update(chunk)
            if written != size or digest.hexdigest() != expected_digest:
                raise ValueError("training_wheel_hash_mismatch")
            wheel_hashes.append(expected_digest)
        return {"packages": len(expected), "bytes": total,
                "sha256": hashlib.sha256("\n".join(sorted(wheel_hashes)).encode("ascii")).hexdigest()}
    except Exception:
        shutil.rmtree(destination, ignore_errors=True)
        raise
