import { readFileSync, readdirSync } from "node:fs";

const MIGRATION_DIRECTORY = new URL("../drizzle/", import.meta.url);

/** Enable SQLite foreign keys and apply the same ordered schema as Sites D1. */
export function applySitesMigrations(sqliteDatabase) {
  sqliteDatabase.exec("PRAGMA foreign_keys=ON");
  const migrations = readdirSync(MIGRATION_DIRECTORY)
    .filter((name) => name.endsWith(".sql"))
    .sort();
  for (const migration of migrations) {
    sqliteDatabase.exec(readFileSync(new URL(`../drizzle/${migration}`, import.meta.url), "utf8"));
  }
}
