// Generated from contracts/map-training-label.json.
export const MAP_TRAINING_LABEL_SCHEMA_PATTERN = "^(?:[A-Za-z0-9][A-Za-z0-9_-]{0,63})(?![\\s\\S])";
const MAP_TRAINING_LABEL = new RegExp(MAP_TRAINING_LABEL_SCHEMA_PATTERN);
export function isMapTrainingLabel(value) { return typeof value === "string" && MAP_TRAINING_LABEL.test(value); }
