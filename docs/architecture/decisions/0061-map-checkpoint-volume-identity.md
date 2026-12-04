# ADR 0061: Give the MAP checkpoint Volume identity one owner

**Status:** Accepted  
**Date:** 2026-11-30

## Context

The MAP Modal app attaches the checkpoint Volume, while the backend resolves
the same Volume to provide a checkpoint download URL. Both modules repeated
the resource name, so a rename could make training write to one Volume while
checkpoint retrieval pointed at another.

## Decision

`map_training_configuration.py` owns `MAP_CHECKPOINT_VOLUME_NAME`. The app
attachment and backend download lookup both consume that constant. The corpus
Volume remains declared at its sole use site because no second consumer shares
its identity.

A focused source contract checks the canonical name and ensures neither
consumer repeats its literal. This records source-level identity only; it does
not assert that a Volume exists in Modal or reveal its contents.

## Consequences

- Renaming the checkpoint Volume requires one production-source edit.
- Training and checkpoint retrieval cannot drift through separate literals.
- Other Modal Secret, Volume, and Dict declarations remain independent until
  a concrete shared identity or drift risk is established.
