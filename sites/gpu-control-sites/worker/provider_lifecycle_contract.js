// Generated from contracts/provider-lifecycle-states.json.
export const PUBLIC_RUN_STATES = Object.freeze(["prepared","queued","running","succeeded","failed","cancelled","expired","uncertain"]);
export const PUBLIC_TERMINAL_STATES = Object.freeze(["succeeded","failed","cancelled","expired"]);
export const PUBLIC_NONTERMINAL_STATES = Object.freeze(["prepared","queued","running","uncertain"]);
export const PROVIDER_OBSERVATION_STATES = Object.freeze(["running","succeeded","failed","cancelled"]);
export const PROVIDER_TERMINAL_STATES = Object.freeze(["succeeded","failed","cancelled"]);
export const PROVIDER_NONTERMINAL_STATES = Object.freeze(["running"]);
export const PUBLIC_CLEANUP_STATES = Object.freeze(["pending","confirmed","unknown","unconfirmed","not_required"]);
export const TRAINING_TERMINAL_STATES = Object.freeze(["succeeded","failed","cancelled"]);
export const TRAINING_OBSERVATION_STATES = Object.freeze(["staging","running","cancel_requested"]);
export const TRAINING_CANCELLABLE_STATES = Object.freeze(["staging","running"]);
export const TRAINING_RECONCILIATION_STATES = Object.freeze(["dispatching","staging","running","cancel_requested","cleanup_pending","cancelled","succeeded","failed"]);
export const TRAINING_CLEANUP_STATES = Object.freeze(["unknown","pending","confirmed"]);
export const PROVIDER_STATE_ORDER = Object.freeze({"prepared":0,"uncertain":1,"queued":2,"running":3,"succeeded":4,"failed":4,"cancelled":4,"expired":4});
export const PROVIDER_CLEANUP_ORDER = Object.freeze({"unknown":0,"unconfirmed":0,"pending":1,"confirmed":2,"not_required":2});
export const TRAINING_OBSERVATION_ORDER = Object.freeze({"staging":0,"running":1,"cancel_requested":2});
export const TRAINING_RECONCILIATION_ORDER = Object.freeze({"dispatching":0,"staging":1,"running":2,"cancel_requested":3,"cleanup_pending":4,"cancelled":5,"succeeded":5,"failed":5});
export const TRAINING_CLEANUP_ORDER = Object.freeze({"unknown":0,"pending":1,"confirmed":2});
