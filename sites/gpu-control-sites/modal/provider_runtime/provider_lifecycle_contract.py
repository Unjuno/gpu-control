# Generated from contracts/provider-lifecycle-states.json.
PUBLIC_RUN_STATES = tuple(["prepared","queued","running","succeeded","failed","cancelled","expired","uncertain"])
PUBLIC_TERMINAL_STATES = tuple(["succeeded","failed","cancelled","expired"])
PUBLIC_NONTERMINAL_STATES = tuple(["prepared","queued","running","uncertain"])
PROVIDER_OBSERVATION_STATES = tuple(["running","succeeded","failed","cancelled"])
PROVIDER_TERMINAL_STATES = tuple(["succeeded","failed","cancelled"])
PROVIDER_NONTERMINAL_STATES = tuple(["running"])
PUBLIC_CLEANUP_STATES = tuple(["pending","confirmed","unknown","unconfirmed","not_required"])
TRAINING_TERMINAL_STATES = tuple(["succeeded","failed","cancelled"])
TRAINING_OBSERVATION_STATES = tuple(["staging","running","cancel_requested"])
TRAINING_CANCELLABLE_STATES = tuple(["staging","running"])
TRAINING_RECONCILIATION_STATES = tuple(["dispatching","staging","running","cancel_requested","cleanup_pending","cancelled","succeeded","failed"])
TRAINING_CLEANUP_STATES = tuple(["unknown","pending","confirmed"])
PROVIDER_STATE_ORDER = {"prepared":0,"uncertain":1,"queued":2,"running":3,"succeeded":4,"failed":4,"cancelled":4,"expired":4}
PROVIDER_CLEANUP_ORDER = {"unknown":0,"unconfirmed":0,"pending":1,"confirmed":2,"not_required":2}
TRAINING_OBSERVATION_ORDER = {"staging":0,"running":1,"cancel_requested":2}
TRAINING_RECONCILIATION_ORDER = {"dispatching":0,"staging":1,"running":2,"cancel_requested":3,"cleanup_pending":4,"cancelled":5,"succeeded":5,"failed":5}
TRAINING_CLEANUP_ORDER = {"unknown":0,"pending":1,"confirmed":2}
