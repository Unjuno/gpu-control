"""Trusted, read-only account checks. Do not pass account responses to MCP."""
from decimal import Decimal, ROUND_CEILING
import http.client
import json
import os


def _unique_pairs(items):
    value = dict(items)
    if len(value) != len(items):
        raise ValueError('ambiguous_hf_billing')
    return value


def _invalid(_):
    raise ValueError('invalid_hf_billing')


def empty_prepaid_account():
    """Read the personal credits resource used by HfApi.get_credits.

    The pinned Hub client predates that method. No redirects, user-supplied
    destinations, organization fallback, cookies, or purchase API. This call
    cannot attest to the recharge setting. Its separate review is mandatory.
    """
    token = os.environ.get('HF_TOKEN')
    if not token or token != token.strip() or any(c.isspace() for c in token):
        return False
    connection = http.client.HTTPSConnection('huggingface.co', timeout=4)
    try:
        connection.request('GET', '/api/settings/billing/credits', headers={
            'Authorization': 'Bearer ' + token, 'Accept': 'application/json'})
        response = connection.getresponse()
        if response.status != 200:
            return False
        raw = response.read(65537)
        if len(raw) > 65536:
            return False
        data = json.loads(raw, object_pairs_hook=_unique_pairs, parse_float=Decimal,
                          parse_constant=_invalid)
        zero = lambda n: type(n) in (int, Decimal) and n == 0
        return (isinstance(data, dict) and data.get('billingMode') == 'prepaid' and
                zero(data.get('balanceUsd')) and isinstance(data.get('balances'), list) and
                all(isinstance(item, dict) and zero(item.get('balanceUsd')) for item in data['balances']) and
                not any('recharge' in k.lower() or 'topup' in k.lower() for k in data))
    finally:
        connection.close()


def _micros(amount):
    return int((Decimal(str(amount))*1_000_000).to_integral_value(rounding=ROUND_CEILING))


def modal_charges(workspace, *, cycle=None):
    if workspace.name != 'unjuno':
        raise ValueError('workspace_mismatch')
    bill = workspace.billing.summary()
    if cycle is not None and (int(bill.start.timestamp()), int(bill.end.timestamp())) != cycle:
        raise ValueError('billing_cycle_changed')
    rates = workspace.billing.rates()
    cpu, memory, egress = [Decimal(str(rates[k])) for k in
                           ('cpu_hour_cost','mem_gib_hour_cost','egress_gib_cost')]
    if (not all(x.is_finite() for x in (cpu, memory, egress)) or
            cpu <= 0 or memory <= 0 or egress < 0 or bill.billed_cost != 0 or bill.metered_cost < 0):
        raise ValueError('coverage_unverified')
    # Five bounded control calls including startup and scaledown. Reserve
    # transfer independently of the no-wheel source size limit.
    bound = (4*cpu+4*memory)*1250/3600+egress/4
    return dict(modal_metered_microusd=_micros(bill.metered_cost),
                modal_billed_microusd=0, control_bound_microusd=_micros(bound))
