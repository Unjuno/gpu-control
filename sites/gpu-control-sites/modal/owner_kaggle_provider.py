"""Narrow, read-only verification of an owner-run Kaggle dataset."""
from owner_kaggle_metadata import make_owner_dataset_metadata


def verify_private_dataset(api, owner, run_id, *, request_factory=None):
    """Verify current visibility/version; caller must bind owner to the Kaggle credential.

    Visibility may change after this read. The mounted data must still match
    the authenticated plan's source and wheel digests before execution.
    """
    dataset = make_owner_dataset_metadata(owner, run_id)['id']
    if request_factory is None:
        from kagglesdk.datasets.types.dataset_api_service import ApiGetDatasetRequest
        request_factory = ApiGetDatasetRequest
    request = request_factory()
    request.owner_slug, request.dataset_slug = dataset.split('/')
    with api.build_kaggle_client() as client:
        endpoint = client.datasets.dataset_api_client
        first = endpoint.get_dataset(request)
        status = api.dataset_status(dataset)
        second = endpoint.get_dataset(request)
    def valid(value):
        version = getattr(value, 'current_version_number', None)
        return (getattr(value, 'ref', None) == dataset and getattr(value, 'is_private', None) is True and
                type(version) is int and version >= 1)
    if (not valid(first) or not valid(second) or status != 'ready' or
            first.current_version_number != second.current_version_number):
        raise ValueError('dataset_not_verified')
    return {'dataset_id': dataset, 'version': first.current_version_number,
            'private': True, 'status': 'ready'}
