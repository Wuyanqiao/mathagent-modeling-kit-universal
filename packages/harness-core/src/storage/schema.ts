import type { DatabaseSync } from 'node:sqlite'

// A single JSON payload preserves the shared discriminated unions. Index the fields used
// for timeline and sidebar queries without keeping a second copy of the mutable state.
const columns = 'id TEXT PRIMARY KEY NOT NULL, payload TEXT NOT NULL CHECK(json_valid(payload))'
const migrations = [
  `
    CREATE TABLE workspaces (${columns});
    CREATE TABLE sessions (${columns});
    CREATE TABLE messages (${columns});
    CREATE TABLE runs (${columns});
    CREATE INDEX session_workspace ON sessions (payload ->> 'workspaceId', payload ->> 'updatedAt');
    CREATE INDEX message_session ON messages (payload ->> 'sessionId', payload ->> 'createdAt');
    CREATE INDEX run_start ON runs (payload ->> 'startedAt');
    CREATE INDEX run_session ON runs (payload ->> 'sessionId');
    CREATE INDEX run_workspace ON runs (payload ->> 'workspaceId');
  `,
  `
    CREATE TABLE configs (${columns});
    CREATE TABLE tool_calls (
      ${columns}, message_id TEXT REFERENCES messages(id) ON DELETE CASCADE, position INTEGER
    );
    CREATE TABLE approvals (
      ${columns}, message_id TEXT REFERENCES messages(id) ON DELETE CASCADE, position INTEGER,
      response TEXT CHECK(response IS NULL OR json_valid(response))
    );
    CREATE INDEX tool_message ON tool_calls (message_id, position);
    CREATE INDEX approval_message ON approvals (message_id, position);
    CREATE INDEX tool_session ON tool_calls (payload ->> 'sessionId');
    CREATE INDEX approval_session ON approvals (payload ->> 'sessionId', payload ->> 'status');
    INSERT INTO tool_calls(id, payload, message_id, position)
      SELECT item.value ->> 'id', item.value, m.id, item.key
      FROM messages m, json_each(m.payload, '$.toolCalls') item;
    INSERT INTO approvals(id, payload, message_id, position)
      SELECT item.value ->> 'id', item.value, m.id, item.key
      FROM messages m, json_each(m.payload, '$.approvals') item;
    UPDATE messages SET payload = json_set(payload, '$.toolCalls', json('[]'))
      WHERE json_type(payload, '$.toolCalls') = 'array';
    UPDATE messages SET payload = json_set(payload, '$.approvals', json('[]'))
      WHERE json_type(payload, '$.approvals') = 'array';
  `,
] as const

export const SCHEMA_VERSION = migrations.length

export function transaction<T>(db: DatabaseSync, body: () => T): T {
  db.exec('BEGIN IMMEDIATE')
  try {
    const result = body()
    db.exec('COMMIT')
    return result
  } catch (error) {
    db.exec('ROLLBACK')
    throw error
  }
}

export function migrate(db: DatabaseSync, target: number = SCHEMA_VERSION): void {
  transaction(db, () => {
    const current = Number(db.prepare('PRAGMA user_version').get()?.user_version)
    if (current < 0 || current > target || target > SCHEMA_VERSION) {
      throw new Error(`Unsupported SQLite schema version ${current}, expected at most ${SCHEMA_VERSION}`)
    }
    for (let index = current; index < target; index++) {
      db.exec(migrations[index]!)
      db.exec(`PRAGMA user_version = ${index + 1}`)
    }
  })
}
