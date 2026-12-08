import { DatabaseSync } from "node:sqlite"

// Stands in for cloudflare:workers in the container tests, so a real Workspace
// can run in Node against a container: the Workers runtime has no Docker.
// Only what the Workspace and the module graph of src/index.ts touch is here.

export class DurableObject<E = unknown> {
	constructor(
		protected ctx: DurableObjectState,
		protected env: E,
	) {}
}

export class WorkerEntrypoint {}

// A Durable Object's state with its storage in memory: the key-value API, the
// SQLite API over node:sqlite, and alarms that are never fired. No container:
// the caller sets the Workspace's host.
export function memoryState(): DurableObjectState {
	const db = new DatabaseSync(":memory:")
	const kv = new Map<string, unknown>()
	const sql = {
		exec(query: string, ...bindings: (string | number | null)[]) {
			const rows = db.prepare(query).all(...bindings)
			return { one: () => rows[0], toArray: () => rows, [Symbol.iterator]: () => rows[Symbol.iterator]() }
		},
	}
	const storage = {
		kv: { get: (key: string) => kv.get(key), put: (key: string, value: unknown) => void kv.set(key, structuredClone(value)) },
		sql,
		setAlarm: async () => {},
		deleteAlarm: async () => {},
		deleteAll: async () => kv.clear(),
	}
	return { storage, blockConcurrencyWhile: <T>(work: () => Promise<T>) => work() } as unknown as DurableObjectState
}
