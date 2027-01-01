"""Validate a pinned HF evaluation input before any repository code runs.

This is not an execution interface or an isolation boundary. A trusted caller
must authenticate the owner and bind the descriptor to the exact saved plan.
"""
from contextlib import contextmanager, nullcontext
import hashlib
import os
from pathlib import Path
import re
import stat
import tempfile
import zipfile

from custom_training_dependencies import MAX_PACKAGES, MAX_WHEELHOUSE_BYTES
from owner_source_bundle import MAX_ARCHIVE_BYTES, check_deadline


def no_additional_wheels(plan):
    """Only the two canonical byte encodings of the explicit empty lock."""
    return (plan.get('provider') == 'huggingface_space' and
            plan.get('manifest', {}).get('task') == 'evaluate' and
            plan.get('lock_sha256') in tuple(hashlib.sha256(raw).hexdigest()
                                            for raw in (b'# no additional wheels', b'# no additional wheels\n')))


@contextmanager
def verified_owner_hf_input(stream, descriptor, *, temporary_parent=None, deadline=None):
    """Yield verified bytes privately; caller supplies quota and isolation.

    A matching checkpoint hash proves byte identity, not safe deserialization,
    checkpoint provenance, GPU execution, or workload isolation.
    """
    check_deadline(deadline)
    checkpoint = descriptor.get('checkpoint') if isinstance(descriptor, dict) else None
    if (checkpoint is not None and (not isinstance(checkpoint, dict) or set(checkpoint) != {'size_bytes', 'sha256'} or
            type(checkpoint['size_bytes']) is not int or not 1 <= checkpoint['size_bytes'] <= 1024**3 or
            not isinstance(checkpoint['sha256'], str) or re.fullmatch(r'[a-f0-9]{64}', checkpoint['sha256']) is None)):
        raise ValueError('invalid_hf_input_descriptor')
    checkpoint_size = checkpoint['size_bytes'] if checkpoint is not None else 0
    if (not isinstance(descriptor, dict) or
            not isinstance(descriptor.get('source_sha256'), str) or
            re.fullmatch(r'[a-f0-9]{64}', descriptor['source_sha256']) is None or
            not isinstance(descriptor.get('wheelhouse_sha256'), str) or
            re.fullmatch(r'[a-f0-9]{64}', descriptor['wheelhouse_sha256']) is None or
            type(descriptor.get('source_size_bytes')) is not int or
            not 1 <= descriptor['source_size_bytes'] <= MAX_ARCHIVE_BYTES or
            type(descriptor.get('wheelhouse_bytes')) is not int or
            not 0 <= descriptor['wheelhouse_bytes'] <= MAX_WHEELHOUSE_BYTES or
            type(descriptor.get('wheelhouse_packages')) is not int or
            not 0 <= descriptor['wheelhouse_packages'] <= MAX_PACKAGES or
            (descriptor['wheelhouse_packages'] == 0) != (descriptor['wheelhouse_bytes'] == 0) or
            (descriptor['wheelhouse_packages'] == 0 and descriptor['wheelhouse_sha256'] != hashlib.sha256(b'').hexdigest()) or
            type(descriptor.get('input_size_bytes')) is not int or descriptor['input_size_bytes'] < 1 or
            descriptor['input_size_bytes'] > MAX_ARCHIVE_BYTES + MAX_WHEELHOUSE_BYTES + checkpoint_size + 1024 * 1024):
        raise ValueError('invalid_hf_input_descriptor')
    try:
        stream.seek(0, os.SEEK_END)
        if stream.tell() != descriptor['input_size_bytes']:
            raise ValueError('hf_input_size_mismatch')
        stream.seek(0)
        # Bound ZIP central-directory memory before ZipFile parses it. CPython's
        # helper also resolves ZIP64 end records; all supported runtimes test it.
        end_record = zipfile._EndRecData(stream)
        if (not end_record or end_record[zipfile._ECD_SIZE] > 256 * 1024 or
                end_record[zipfile._ECD_ENTRIES_TOTAL] != descriptor['wheelhouse_packages'] + 1 + (checkpoint is not None)):
            raise ValueError('invalid_hf_input_archive')
        stream.seek(0)
        scratch_lease=getattr(stream,'scratch_lease',None)
        lease=scratch_lease() if callable(scratch_lease) else nullcontext()
        with lease, zipfile.ZipFile(stream) as archive, tempfile.TemporaryDirectory(
                prefix='gpu-control-hf-input-', dir=temporary_parent) as temporary:
            entries = archive.infolist()
            names = [entry.filename for entry in entries]
            if (len(names) != descriptor['wheelhouse_packages'] + 1 + (checkpoint is not None) or len(names) != len(set(names)) or
                    names.count('source.zip') != 1 or names.count('checkpoint.pt') != (1 if checkpoint is not None else 0)):
                raise ValueError('invalid_hf_input_archive')
            hashes, total = [], 0
            root = Path(temporary)
            for entry in entries:
                check_deadline(deadline)
                name = entry.filename
                is_source = name == 'source.zip'
                is_checkpoint = name == 'checkpoint.pt' and checkpoint is not None
                wheel_name = name.removeprefix('wheels/')
                if (not is_source and not is_checkpoint and (not name.startswith('wheels/') or
                        re.fullmatch(r'[A-Za-z0-9_.+-]{1,251}\.whl', wheel_name) is None)):
                    raise ValueError('invalid_hf_input_archive')
                mode = entry.external_attr >> 16
                expected_max = descriptor['source_size_bytes'] if is_source else checkpoint_size if is_checkpoint else MAX_WHEELHOUSE_BYTES
                if (entry.is_dir() or stat.S_IFMT(mode) not in (0, stat.S_IFREG) or
                        entry.compress_type != zipfile.ZIP_STORED or entry.flag_bits & ~0x808 or
                        entry.file_size < 1 or entry.file_size > expected_max or
                        entry.compress_size != entry.file_size):
                    raise ValueError('invalid_hf_input_archive')
                digest, size = hashlib.sha256(), 0
                with archive.open(entry) as source, (root / ('source.zip' if is_source else 'checkpoint.pt' if is_checkpoint else wheel_name)).open('xb') as out:
                    while chunk := source.read(1024 * 1024):
                        check_deadline(deadline)
                        size += len(chunk)
                        if size > entry.file_size:
                            raise ValueError('invalid_hf_input_archive')
                        digest.update(chunk)
                        out.write(chunk)
                if size != entry.file_size:
                    raise ValueError('invalid_hf_input_archive')
                if is_source:
                    if size != descriptor['source_size_bytes'] or digest.hexdigest() != descriptor['source_sha256']:
                        raise ValueError('hf_source_digest_mismatch')
                elif is_checkpoint:
                    if size != checkpoint_size or digest.hexdigest() != checkpoint['sha256']:
                        raise ValueError('hf_checkpoint_digest_mismatch')
                else:
                    hashes.append(digest.hexdigest())
                    total += size
                    if total > descriptor['wheelhouse_bytes']:
                        raise ValueError('hf_wheelhouse_digest_mismatch')
            actual = hashlib.sha256('\n'.join(sorted(hashes)).encode('ascii')).hexdigest()
            if total != descriptor['wheelhouse_bytes'] or actual != descriptor['wheelhouse_sha256']:
                raise ValueError('hf_wheelhouse_digest_mismatch')
            check_deadline(deadline)
            yield root
    except (zipfile.BadZipFile, EOFError) as exc:
        raise ValueError('invalid_hf_input_archive') from exc
