import { DatabaseSync } from "node:sqlite";
import { applySitesMigrations } from "./apply_sites_migrations.js";

function prepared(sqlite, sql, values = []) {
  return {
    sql,
    values,
    bind(...boundValues) { return prepared(sqlite, sql, boundValues); },
    async first() { return sqlite.prepare(sql).get(...values) ?? null; },
    async all() { return { results: sqlite.prepare(sql).all(...values) }; },
    async run() {
      const result = sqlite.prepare(sql).run(...values);
      return { meta: { changes: Number(result.changes), last_row_id: Number(result.lastInsertRowid) } };
    },
  };
}

/** Create the current ordered Sites schema with the small D1 surface used by Worker tests. */
export function createMigratedSitesDatabase() {
  const sqlite = new DatabaseSync(":memory:");
  applySitesMigrations(sqlite);
  const DB = {
    prepare(sql) { return prepared(sqlite, sql); },
    async batch(statements) {
      sqlite.exec("BEGIN IMMEDIATE");
      try {
        const results = statements.map((statement) => {
          const query = sqlite.prepare(statement.sql);
          if (/\bRETURNING\b/i.test(statement.sql)) {
            const rows = query.all(...statement.values);
            return { results: rows, meta: { changes: rows.length } };
          }
          const result = query.run(...statement.values);
          return { results: [], meta: { changes: Number(result.changes) } };
        });
        sqlite.exec("COMMIT");
        return results;
      } catch (error) {
        sqlite.exec("ROLLBACK");
        throw error;
      }
    },
  };
  return { sqlite, DB, close: () => sqlite.close() };
}
