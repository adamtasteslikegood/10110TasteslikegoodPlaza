import { evictDurableObject, runDurableObjectAlarm, runInDurableObject } from "cloudflare:test"
import { env as workerEnv } from "cloudflare:workers"
import { describe, expect, it } from "vitest"
import { abandonedPushError } from "../src/persist"
import { TaskFileError } from "../src/host"
import {
	MAX_OUTPUT_BYTES,
	MAX_RUN_ERROR,
	MAX_RUN_MS,
	OUTPUT_ERROR,
	OVERDUE_ATTEMPT_LIMIT,
	PID_GRACE_MS,
	RESTORED_SNAPSHOT_WARNING,
	RUN_CHECK_INTERVAL_MS,
	TASK_FILE_FAILURE_LIMIT,
	TASK_FILES_ERROR,
} from "../src/runstate"
import { TRUNCATED_RESULT_ERROR } from "../src/agent"
import type { Env } from "../src/types"
import type { Workspace } from "../src/workspace"
import { FakeHost } from "./fakehost"

const env = workerEnv as unknown as Env
const repo = "https://github.com/acme/app"
const resultLine = JSON.stringify({ type: "result", result: "done" })
const fast = { pidWait: 20, stopWait: 20, poll: 5, snapshotWait: 20 }

type Seams = { sandbox: FakeHost; timing: typeof fast }
type Stored = {
	state: string
	persistPending?: boolean
	startedAt?: number
	error?: string
	task?: unknown
	snapshot?: string
	snapshotPending?: boolean
	snapshotAttempts?: number
	snapshotStale?: boolean
	replaceInstance?: boolean
	resumed?: boolean
	sessionId?: string
	conversation?: string
	resultLine?: string
	taskFileFailures?: number
	lastTaskFileFailureAt?: number
	overdueAttempts?: number
	lastOverdueAttemptAt?: number
}

// A real Workspace object with the fake container in its one seam. The seam is
// a private field, set from inside the object; an eviction drops it, so attach()
// is called again after one.
let n = 0
async function open(fake = new FakeHost()) {
	const stub = env.WORKSPACE.getByName(`workspace-test-${++n}`)
	await attach(stub, fake)
	return { stub, fake }
}

type Stub = ReturnType<typeof env.WORKSPACE.getByName>

function attach(stub: Stub, fake: FakeHost): Promise<void> {
	return runInDurableObject(stub, (instance) => {
		Object.assign(instance as unknown as Seams, { sandbox: fake, timing: fast })
	})
}

function stored(stub: Stub): Promise<Stored> {
	return runInDurableObject(stub, (_instance, state) => state.storage.kv.get<Stored>("workspace") as Stored)
}

function edit(stub: Stub, change: (record: Stored) => void): Promise<void> {
	return runInDurableObject(stub, (_instance, state) => {
		const record = state.storage.kv.get<Stored>("workspace") as Stored
		change(record)
		state.storage.kv.put("workspace", record)
	})
}

// Calls the object directly. A method that throws over RPC is also reported by
// the test runtime as an unhandled rejection, so the throwing cases use this.
function direct<R>(stub: Stub, call: (workspace: Workspace) => Promise<R>): Promise<R> {
	return runInDurableObject(stub, (instance) => call(instance as unknown as Workspace))
}

// One check interval passes for the failure counters: the last counted failure
// is moved that far back, as if the next check came an interval later (G3).
function later(stub: Stub): Promise<void> {
	return edit(stub, (record) => {
		if (record.lastTaskFileFailureAt !== undefined) record.lastTaskFileFailureAt -= RUN_CHECK_INTERVAL_MS
		if (record.lastOverdueAttemptAt !== undefined) record.lastOverdueAttemptAt -= RUN_CHECK_INTERVAL_MS
	})
}

function alarmAt(stub: Stub): Promise<number | null> {
	return runInDurableObject(stub, (_instance, state) => state.storage.getAlarm())
}

async function created(fake?: FakeHost) {
	const opened = await open(fake)
	const made = await opened.stub.create(repo, "work", ["example.com"])
	expect(made).not.toBe("conflict")
	return opened
}

async function started(fake?: FakeHost, key?: string) {
	const opened = await created(fake)
	expect(await opened.stub.startRun("hello", false, 5, key)).toEqual({ run: 1, resumed: false })
	return opened
}

describe("Workspace create", () => {
	it("answers conflict for the same repository with another host list (m4)", async () => {
		const { stub } = await created()
		expect(await stub.create(repo, "work", ["other.example"])).toBe("conflict")
		expect(await stub.create(repo, "other", ["example.com"])).toBe("conflict")
	})

	it("answers the status for the same host list in another case or order", async () => {
		const { stub } = await open()
		await stub.create(repo, "work", ["b.example", "a.example"])
		const again = await stub.create(repo, "work", ["A.example", "b.example", "a.example"])
		expect(again).toMatchObject({ status: { state: "idle" } })
	})
})

describe("Workspace start (I3)", () => {
	it("refuses a start whose clone is diverged, and changes nothing", async () => {
		const fake = new FakeHost()
		const { stub } = await created(fake)
		const before = await stored(stub)
		fake.syncResult = { diverged: true, reason: "The clone and the branch on GitHub each have a commit the other lacks" }

		expect(await stub.startRun("again", false, 5, "k")).toBe("diverged")
		expect(fake.count("startTask")).toBe(0)
		expect(await stored(stub)).toEqual(before)
		expect(await notices(stub)).toContain("run refused")
	})

	it("carries git's reason for a refused fast-forward into the run refused event, and nothing else", async () => {
		const fake = new FakeHost()
		const { stub } = await created(fake)
		const gitSays = "error: Your local changes to the following files would be overwritten by merge:\n\tclash.txt"
		fake.syncResult = { diverged: true, reason: `The clone could not be fast-forwarded to the branch on GitHub: ${gitSays}` }

		expect(await stub.startRun("again", false, 5)).toBe("diverged")
		const read = await direct(stub, (w) => w.events(0))
		if (read === "missing") throw new Error("the workspace is missing")
		const refused = read.events.map((e) => e.payload as { notice?: string; reason?: string; run?: number }).find((p) => p.notice === "run refused")
		expect(refused?.reason).toContain(gitSays)
		expect(refused).not.toHaveProperty("run")
	})

	it("refuses a start whose branch cannot be fetched, with the error", async () => {
		const fake = new FakeHost()
		const { stub } = await created(fake)
		const before = await stored(stub)
		fake.syncResult = { error: "fetch broke" }

		expect(await stub.startRun("again", false, 5)).toEqual({ fetchError: "fetch broke" })
		expect(fake.count("startTask")).toBe(0)
		expect(await stored(stub)).toEqual(before)
	})

	it("skips the sync when sync is false, so a clone that answers 412 can still run (PLZG-317)", async () => {
		const fake = new FakeHost()
		const { stub } = await created(fake)
		fake.syncResult = { diverged: true, reason: "The clone and the branch on GitHub each have a commit the other lacks" }
		expect(await stub.startRun("again", false, 5)).toBe("diverged")

		expect(await stub.startRun("rebase onto the branch on GitHub", false, 5, undefined, false)).toEqual({ run: 1, resumed: false })
		expect(fake.count("sync work")).toBe(1)
		expect(fake.count("startTask")).toBe(1)
		const read = await direct(stub, (w) => w.events(0))
		if (read === "missing") throw new Error("the workspace is missing")
		const runStarted = read.events.map((e) => e.payload as { notice?: string }).find((p) => p.notice === "run started")
		expect(runStarted).toEqual({ notice: "run started", run: 1, sync: false })
	})

	it("says nothing about sync in the run started event of a synced run", async () => {
		const { stub } = await started()
		const read = await direct(stub, (w) => w.events(0))
		if (read === "missing") throw new Error("the workspace is missing")
		expect(read.events.map((e) => e.payload as { notice?: string }).find((p) => p.notice === "run started")).toEqual({ notice: "run started", run: 1 })
	})

	it("syncs the branch after the instance is up and before the task starts", async () => {
		const { fake } = await started()
		expect(fake.calls.indexOf("sync work")).toBeGreaterThan(fake.calls.indexOf("image ready"))
		expect(fake.calls.indexOf("sync work")).toBeLessThan(fake.calls.indexOf("startTask"))
	})

	it("answers busy to a second start during a run, and starts one task", async () => {
		const { stub, fake } = await started()
		expect(await stub.startRun("again", false, 5)).toBe("busy")
		expect(fake.count("startTask")).toBe(1)
	})

	it("keeps a run whose launcher failed after the task started, and starts no second agent", async () => {
		const fake = new FakeHost()
		fake.startMode = "spawn-then-throw"
		const { stub } = await created(fake)

		expect(await stub.startRun("hello", false, 5)).toEqual({ run: 1, resumed: false })
		expect((await stub.status()).state).toBe("running")
		expect(await stub.startRun("again", false, 5)).toBe("busy")
		expect(fake.count("startTask")).toBe(1)
		expect([...fake.groups.values()].filter((g) => g.alive)).toHaveLength(1)
	})

	it("stores the run before the task starts, and fails it when no task appeared", async () => {
		const fake = new FakeHost()
		fake.startMode = "throw"
		const { stub } = await created(fake)

		await expect(direct(stub, (w) => w.startRun("hello", false, 5))).rejects.toThrow(/exec failed/)
		const status = await stub.status()
		expect(status).toMatchObject({ state: "failed", run: 1 })
		expect(status.error).toMatch(/^The run did not start: /)
	})

	it("kills a group an earlier start left behind before it resets the task directory", async () => {
		const { stub, fake } = await created()
		fake.groups.set(7, { alive: true, ignoresTerm: true })
		fake.task = { pid: 7, boot: fake.boot }

		await stub.startRun("hello", false, 5)
		const order = fake.calls.filter((c) => c === "signal 7 KILL" || c === "resetTask" || c === "startTask")
		expect(order).toEqual(["signal 7 KILL", "resetTask", "startTask"])
		expect(fake.groups.get(7)?.alive).toBe(false)
	})
})

describe("Workspace stop (I3)", () => {
	it("sends KILL after TERM even when the leader exited on TERM", async () => {
		const { stub, fake } = await started()
		const status = await stub.stop()
		expect(status).toMatchObject({ state: "stopped" })
		expect(fake.calls.filter((c) => c.startsWith("signal 100"))).toEqual(["signal 100 TERM", "signal 100 KILL"])
		expect(fake.count("push work")).toBe(1)
		expect(fake.pushedTo).toEqual([repo])
	})

	it("ends a group that ignores TERM with KILL", async () => {
		const fake = new FakeHost()
		fake.ignoresTerm = true
		const { stub } = await started(fake)

		expect(await stub.stop()).toMatchObject({ state: "stopped" })
		expect(fake.groups.get(100)?.alive).toBe(false)
	})
})

describe("Workspace push and snapshot after an interruption (I2)", () => {
	it("pushes and snapshots on the next refresh after a reset between the end and the push", async () => {
		const { stub, fake } = await started()
		fake.finishTask(0, [resultLine])
		fake.failOnce.push = new Error("object reset")

		await expect(direct(stub, (w) => w.status())).rejects.toThrow(/object reset/)
		expect(await stored(stub)).toMatchObject({ state: "succeeded", persistPending: true })

		await evictDurableObject(stub)
		await attach(stub, fake)
		const status = await stub.status()

		expect(status).toMatchObject({ state: "succeeded", result: "done", pushed: { commit: "commit-2" } })
		expect(fake.count("snapshot")).toBe(1)
		expect((await stored(stub)).persistPending).toBe(false)
	})

	it("gives the push up, and says so, when the container is gone by then", async () => {
		const { stub, fake } = await started()
		fake.finishTask(0, [resultLine])
		fake.failOnce.push = new Error("object reset")
		await expect(direct(stub, (w) => w.status())).rejects.toThrow(/object reset/)

		fake.running = false
		const status = await stub.status()
		expect(status).toMatchObject({ state: "succeeded", pushError: abandonedPushError })
		expect(fake.count("snapshot")).toBe(0)
		expect((await stored(stub)).persistPending).toBe(false)
	})
})

describe("Workspace alarm (I5)", () => {
	it("re-arms after a throw while the run is running", async () => {
		const { stub, fake } = await started()
		fake.failOnce.exitCode = new Error("exec failed")

		expect(await runDurableObjectAlarm(stub)).toBe(true)
		expect(await alarmAt(stub)).not.toBeNull()
		expect((await stored(stub)).state).toBe("running")
	})

	it("re-arms after a throw of the stdout.log read while the run is running (F1d)", async () => {
		const { stub, fake } = await started()
		fake.failOnce.readOutput = new Error("exec failed")

		expect(await runDurableObjectAlarm(stub)).toBe(true)
		expect(await alarmAt(stub)).not.toBeNull()
		expect((await stored(stub)).state).toBe("running")
	})

	it("stays armed while a push is pending, then clears", async () => {
		const { stub, fake } = await started()
		fake.finishTask(0, [resultLine])
		fake.failOnce.push = new Error("push hung up")

		expect(await runDurableObjectAlarm(stub)).toBe(true)
		expect(await stored(stub)).toMatchObject({ state: "succeeded", persistPending: true })
		expect(await alarmAt(stub)).not.toBeNull()

		expect(await runDurableObjectAlarm(stub)).toBe(true)
		expect((await stored(stub)).persistPending).toBe(false)
		expect(await alarmAt(stub)).toBeNull()
	})
})

describe("Workspace run limits (I6)", () => {
	it("kills a run past the wall-clock limit, fails it and pushes", async () => {
		const { stub, fake } = await started()
		await edit(stub, (record) => {
			record.startedAt = Date.now() - MAX_RUN_MS - 1
		})

		const status = await stub.status()
		expect(status).toMatchObject({ state: "failed", error: MAX_RUN_ERROR, pushed: { commit: "commit-1" } })
		expect(fake.calls).toContain("signal 100 KILL")
		expect(fake.groups.get(100)?.alive).toBe(false)
		expect(fake.count("snapshot")).toBe(1)
	})

	it("keeps a run with no pid file running for the grace period, then calls it lost and pushes", async () => {
		const fake = new FakeHost()
		fake.startMode = "no-pid"
		const { stub } = await started(fake)
		expect((await stub.status()).state).toBe("running")

		await edit(stub, (record) => {
			record.startedAt = Date.now() - PID_GRACE_MS - 1
		})
		const status = await stub.status()
		expect(status.state).toBe("lost")
		expect(status.error).toMatch(/pid file/)
		expect(fake.count("push work")).toBe(1)
	})

	it("keeps watching the task it saw when the pid file is removed during a run", async () => {
		const { stub, fake } = await started()
		expect((await stub.status()).state).toBe("running") // the pid is read and stored
		fake.task = undefined
		await edit(stub, (record) => {
			record.startedAt = Date.now() - PID_GRACE_MS - 1
		})

		expect((await stub.status()).state).toBe("running")
		fake.groups.get(100)!.alive = false
		expect((await stub.status()).state).toBe("lost")
	})
})

describe("Workspace lost run (I4, m6)", () => {
	it("reads the output and pushes when the task is gone with no exit code but the container runs", async () => {
		const { stub, fake } = await started()
		fake.stdout = new TextEncoder().encode(`${JSON.stringify({ type: "assistant", text: "hi" })}\n`)
		fake.groups.get(100)!.alive = false

		const status = await stub.status()
		expect(status).toMatchObject({ state: "lost", pushed: { commit: "commit-1" } })
		const read = await direct(stub, (w) => w.events(0))
		if (read === "missing") throw new Error("the workspace is missing")
		expect(read.events.map((e) => e.type)).toContain("assistant")
	})

	it("does not push when the container is gone", async () => {
		const { stub, fake } = await started()
		fake.running = false

		expect(await stub.status()).toMatchObject({ state: "lost", error: "The container stopped before the run ended" })
		expect(fake.count("push work")).toBe(0)
	})
})

describe("Workspace test-only routes", () => {
	it("replaceInstance destroys the container and keeps the record, so a running run is judged lost", async () => {
		const { stub, fake } = await started()
		const before = await stored(stub)

		expect(await stub.replaceInstance()).toMatchObject({ state: "running", run: 1 })
		expect(fake.count("destroy")).toBe(1)
		expect(fake.running).toBe(false)
		expect(await stored(stub)).toMatchObject({ state: before.state, startedAt: before.startedAt })
		expect(await stub.status()).toMatchObject({ state: "lost", error: "The container stopped before the run ended" })
		expect(await stub.startRun("next", false, 5)).toEqual({ run: 2, resumed: false })
		expect(fake.count("startFromImage")).toBe(2)
	})

	it("replaceInstance and exec answer missing for a workspace never created", async () => {
		const { stub, fake } = await open()
		expect(await stub.replaceInstance()).toBe("missing")
		expect(await stub.exec(["true"])).toBe("missing")
		expect(fake.calls).toEqual([])
	})

	it("exec runs the command in a running instance, starting one when there is none", async () => {
		const { stub, fake } = await created()
		fake.execResult = { exitCode: 3, stdout: "a", stderr: "b" }
		expect(await stub.exec(["git", "status"])).toEqual({ exitCode: 3, stdout: "a", stderr: "b" })
		expect(fake.calls.at(-1)).toBe("exec git status")
		await stub.exec(["id"], true)
		expect(fake.calls.at(-1)).toBe("exec as root id")

		await stub.replaceInstance()
		await stub.exec(["true"])
		expect(fake.running).toBe(true)
		expect(fake.count("startFromImage")).toBe(2)
	})
})

async function notices(stub: Stub): Promise<unknown[]> {
	const read = await direct(stub, (w) => w.events(0))
	if (read === "missing") throw new Error("the workspace is missing")
	return read.events.filter((e) => e.type === "runner").map((e) => (e.payload as { notice: string }).notice)
}

// A workspace whose first run ended and was pushed and snapshotted (snap-1).
async function afterOneRun(fake = new FakeHost(), key?: string) {
	const opened = await started(fake, key)
	fake.finishTask(0, [resultLine])
	expect(await opened.stub.status()).toMatchObject({ state: "succeeded" })
	expect((await stored(opened.stub)).snapshot).toBe("snap-1")
	return opened
}

describe("Workspace replaces an instance it cannot trust (Copilot C4)", () => {
	it("persists a run that never wrote its pid file, then destroys the instance; the next start restores the snapshot", async () => {
		const fake = new FakeHost()
		fake.startMode = "no-pid"
		const { stub } = await started(fake)
		await edit(stub, (record) => {
			record.startedAt = Date.now() - PID_GRACE_MS - 1
		})

		expect((await stub.status()).state).toBe("lost")
		expect(fake.calls.filter((c) => ["push work", "snapshot", "destroy"].includes(c))).toEqual(["push work", "snapshot", "destroy"])
		expect(fake.running).toBe(false)
		expect((await stored(stub)).replaceInstance).toBeFalsy()

		fake.startMode = "spawn"
		expect(await stub.startRun("next", false, 5)).toEqual({ run: 2, resumed: false })
		expect(fake.calls).toContain("startFromSnapshot snap-1")
		expect(await stub.status()).toMatchObject({ state: "running", restored: "snapshot", uncommittedLost: false })
	})

	it("replaces a running instance whose pid file it cannot read, and signals nothing", async () => {
		const { stub, fake } = await created()
		fake.pidInvalid = true

		expect(await stub.startRun("hello", false, 5)).toEqual({ run: 1, resumed: false })
		expect(fake.calls.filter((c) => c.startsWith("signal"))).toEqual([])
		const order = fake.calls.filter((c) => ["destroy", "startFromImage", "resetTask", "startTask"].includes(c))
		expect(order).toEqual(["startFromImage", "destroy", "startFromImage", "resetTask", "startTask"])
		expect(fake.count("clone work")).toBe(2)
	})

	it("replaces the instance for a stored group ID of 1 from before parseTask refused it (Copilot C2)", async () => {
		const { stub, fake } = await created()
		await edit(stub, (record) => {
			record.task = { pid: 1, boot: fake.boot }
		})

		expect(await stub.startRun("hello", false, 5)).toEqual({ run: 1, resumed: false })
		expect(fake.calls).not.toContain("signal 1 KILL")
		expect(fake.count("destroy")).toBe(1)
	})

	it("does not wait for a timed-out snapshot when a new run needs the instance replaced", async () => {
		const fake = new FakeHost()
		fake.startMode = "no-pid"
		fake.snapshotDelayMs = 100
		const { stub } = await started(fake)
		await edit(stub, (record) => {
			record.startedAt = Date.now() - PID_GRACE_MS - 1
		})

		expect((await stub.status()).state).toBe("lost")
		expect(await stored(stub)).toMatchObject({ snapshotPending: true, replaceInstance: true })
		expect(fake.running).toBe(true) // the destroy waits for the snapshot retry

		fake.startMode = "spawn"
		fake.snapshotDelayMs = 100
		expect(await stub.startRun("next", false, 5)).toEqual({ run: 2, resumed: false })
		expect(fake.count("destroy")).toBe(1)
		expect(fake.count("clone work")).toBe(2)
		expect(await stub.status()).toMatchObject({ restored: "branch", uncommittedLost: true })
		expect(await stored(stub)).toMatchObject({ snapshotPending: false, replaceInstance: false })
	})
})

describe("Workspace keeps an instance whose snapshot is pending for a read (PLZG-311)", () => {
	it("answers a diff and a test exec from the instance, and replaces it only once the snapshot is settled", async () => {
		const fake = new FakeHost()
		fake.startMode = "no-pid"
		fake.snapshotDelayMs = 100
		const { stub } = await started(fake)
		await edit(stub, (record) => {
			record.startedAt = Date.now() - PID_GRACE_MS - 1
		})
		expect((await stub.status()).state).toBe("lost")
		expect(await stored(stub)).toMatchObject({ snapshotPending: true, replaceInstance: true })

		expect(await stub.diff()).toEqual({ ok: true, text: "" })
		await stub.exec(["git", "status"])
		expect(fake.count("destroy")).toBe(0)
		expect(fake.count("clone work")).toBe(1)
		expect(await stored(stub)).toMatchObject({ snapshotPending: true, replaceInstance: true })

		fake.snapshotDelayMs = 0
		await runDurableObjectAlarm(stub)
		expect(await stored(stub)).toMatchObject({ snapshot: "snap-2", snapshotPending: false, replaceInstance: false })
		expect(fake.count("destroy")).toBe(1)
	})
})

describe("Workspace stale snapshot (Copilot C5)", () => {
	it("restores the old snapshot after a run lost with its container, says the work was lost and starts a new conversation", async () => {
		const { stub, fake } = await afterOneRun()
		expect(await stub.startRun("second", false, 5)).toEqual({ run: 2, resumed: true })
		expect((await stored(stub)).resumed).toBe(true)
		fake.running = false

		expect((await stub.status()).state).toBe("lost")
		expect(await stored(stub)).toMatchObject({ snapshot: "snap-1", snapshotStale: true })

		expect(await stub.startRun("third", false, 5)).toEqual({ run: 3, resumed: false })
		expect(fake.calls).toContain("startFromSnapshot snap-1")
		expect(await stub.status()).toMatchObject({ restored: "snapshot", uncommittedLost: true })
		const record = await stored(stub)
		expect(record.resumed).toBe(false)
		expect(record.snapshotStale).toBeFalsy()
	})

	it("keeps the old snapshot, marked stale, when the push was given up with the container gone", async () => {
		const { stub, fake } = await afterOneRun()
		await stub.startRun("second", false, 5)
		fake.finishTask(0, [resultLine])
		fake.failOnce.push = new Error("object reset")
		await expect(direct(stub, (w) => w.status())).rejects.toThrow(/object reset/)

		fake.running = false
		expect(await stub.status()).toMatchObject({ pushError: abandonedPushError })
		expect(await stored(stub)).toMatchObject({ snapshot: "snap-1", snapshotStale: true })
		await stub.startRun("third", false, 5)
		expect(await stub.status()).toMatchObject({ restored: "snapshot", uncommittedLost: true })
	})
})

describe("Workspace conversation key", () => {
	async function keyed(key: string, fake = new FakeHost()) {
		const { stub } = await created(fake)
		expect(await stub.startRun("hello", false, 5, key)).toEqual({ run: 1, resumed: false })
		fake.finishTask(0, [resultLine])
		return { stub, fake }
	}

	it("reports the key once its conversation has answered", async () => {
		const { stub } = await keyed("a")
		expect(await stub.status()).toMatchObject({ state: "succeeded", conversation: "a" })
	})

	it("resumes the conversation for the same key and starts a new one for another", async () => {
		const { stub, fake } = await keyed("a")
		const first = (await stored(stub)).sessionId
		expect(await stub.startRun("again", false, 5, "a")).toEqual({ run: 2, resumed: true })
		expect(await stored(stub)).toMatchObject({ resumed: true, sessionId: first, conversation: "a" })
		fake.finishTask(0, [resultLine])

		expect(await stub.startRun("other", false, 5, "b")).toEqual({ run: 3, resumed: false })
		const record = await stored(stub)
		expect(record).toMatchObject({ resumed: false, conversation: "b" })
		expect(record.sessionId).not.toBe(first)
		fake.finishTask(0, [resultLine])
		expect(await stub.status()).toMatchObject({ conversation: "b" })
	})

	it("keeps the stored key, and resumes, for a run with no key", async () => {
		const { stub, fake } = await keyed("a")
		expect(await stub.startRun("again", false, 5)).toEqual({ run: 2, resumed: true })
		expect(await stored(stub)).toMatchObject({ resumed: true, conversation: "a" })
		fake.finishTask(0, [resultLine])
		expect(await stub.status()).toMatchObject({ conversation: "a" })
	})

	it("clears the stored key when a run starts a new conversation without one", async () => {
		const { stub, fake } = await keyed("a")
		const first = (await stored(stub)).sessionId
		expect(await stub.startRun("new", true, 5)).toEqual({ run: 2, resumed: false })
		const record = await stored(stub)
		expect(record).toMatchObject({ resumed: false })
		expect(record.sessionId).not.toBe(first)
		expect(record.conversation).toBeUndefined()
		fake.finishTask(0, [resultLine])
		expect((await stub.status()).conversation).toBeUndefined()
	})

	it("does not resume the unkeyed conversation for the old key", async () => {
		const { stub, fake } = await keyed("a")
		expect(await stub.startRun("new", true, 5)).toEqual({ run: 2, resumed: false })
		const unkeyed = (await stored(stub)).sessionId
		fake.finishTask(0, [resultLine])

		expect(await stub.startRun("again", false, 5, "a")).toEqual({ run: 3, resumed: false })
		const record = await stored(stub)
		expect(record).toMatchObject({ resumed: false, conversation: "a" })
		expect(record.sessionId).not.toBe(unkeyed)
	})

	it("starts a new conversation under the same key for a fresh run with that key", async () => {
		const { stub, fake } = await keyed("a")
		const first = (await stored(stub)).sessionId
		expect(await stub.startRun("new", true, 5, "a")).toEqual({ run: 2, resumed: false })
		const record = await stored(stub)
		expect(record).toMatchObject({ resumed: false, conversation: "a" })
		expect(record.sessionId).not.toBe(first)
		fake.finishTask(0, [resultLine])
		expect(await stub.status()).toMatchObject({ conversation: "a" })
	})

	it("stores no key for a run refused as busy", async () => {
		const { stub } = await created()
		expect(await stub.startRun("hello", false, 5, "a")).toEqual({ run: 1, resumed: false })
		expect(await stub.startRun("again", false, 5, "b")).toBe("busy")
		expect((await stored(stub)).conversation).toBe("a")
	})

	it("has no conversation in status after a restore from the branch", async () => {
		const { stub, fake } = await keyed("a")
		expect(await stub.status()).toMatchObject({ conversation: "a" })
		fake.running = false
		await edit(stub, (record) => {
			record.snapshot = undefined
		})

		expect(await stub.startRun("next", false, 5, "a")).toEqual({ run: 2, resumed: false })
		expect(await stub.status()).toMatchObject({ restored: "branch" })
		expect((await stub.status()).conversation).toBeUndefined()
		expect((await stored(stub)).resumed).toBe(false)
	})
})

describe("Workspace finish (Copilot C6)", () => {
	it("kills the task's group before it reads the output, pushes or snapshots", async () => {
		const { stub, fake } = await started()
		fake.finishTask(0, [resultLine], true)
		expect(fake.groups.get(100)?.alive).toBe(true)

		expect(await stub.status()).toMatchObject({ state: "succeeded", result: "done" })
		expect(fake.groups.get(100)?.alive).toBe(false)
		const order = fake.calls.filter((c) => ["signal 100 KILL", "push work", "snapshot"].includes(c))
		expect(order).toEqual(["signal 100 KILL", "push work", "snapshot"])
	})
})

describe("Workspace ends every process of the agent's (PLZG-311)", () => {
	it("sweeps after the group KILL and before the push, and again before the snapshot", async () => {
		const { stub, fake } = await started()
		fake.strays = 1
		fake.finishTask(0, [resultLine], true)

		expect(await stub.status()).toMatchObject({ state: "succeeded" })
		const order = fake.calls.filter((c) => ["signal 100 KILL", "sweep", "push work", "snapshot"].includes(c)).slice(-6)
		expect(order).toEqual(["signal 100 KILL", "sweep", "sweep", "push work", "sweep", "snapshot"])
		expect(fake.strays).toBe(0)
		expect(fake.running).toBe(true)
	})

	it("reads a run's result after the sweep, since a stray that holds the pipes keeps the last of the output back", async () => {
		const { stub, fake } = await started()
		fake.strays = 1
		fake.finishTask(0, [JSON.stringify({ type: "system" }), resultLine], true)

		expect(await stub.status()).toMatchObject({ state: "succeeded", result: "done" })
	})

	it("sweeps before a stopped run is pushed", async () => {
		const { stub, fake } = await started()
		expect(await stub.stop()).toMatchObject({ state: "stopped" })
		const order = fake.calls.filter((c) => ["signal 100 KILL", "sweep", "push work", "snapshot"].includes(c)).slice(-5)
		expect(order).toEqual(["signal 100 KILL", "sweep", "push work", "sweep", "snapshot"])
	})

	it("never sweeps while a run is running, since that would end the run's agent", async () => {
		const { stub, fake } = await started()
		const before = fake.count("sweep")

		await stub.status()
		await stub.events(0)
		await stub.diff()
		await stub.exec(["git", "status"])
		await runDurableObjectAlarm(stub)
		expect(await stub.status()).toMatchObject({ state: "running" })
		expect(fake.count("sweep")).toBe(before)
	})

	it("replaces the instance once the run is persisted when a sweep leaves a process", async () => {
		const { stub, fake } = await started()
		fake.sweepClean = false
		fake.finishTask(0, [resultLine])

		expect(await stub.status()).toMatchObject({ state: "succeeded", pushed: { commit: "commit-1" } })
		expect(fake.calls.filter((c) => ["push work", "snapshot", "destroy"].includes(c))).toEqual(["push work", "snapshot", "destroy"])
		expect(fake.running).toBe(false)
		expect((await stored(stub)).replaceInstance).toBeFalsy()
	})

	it("treats a sweep that cannot run as one that left a process, and still pushes", async () => {
		const { stub, fake } = await started()
		fake.flaky.add("sweep")
		fake.finishTask(0, [resultLine])

		expect(await stub.status()).toMatchObject({ state: "succeeded", pushed: { commit: "commit-1" } })
		expect(fake.calls.filter((c) => ["push work", "snapshot", "destroy"].includes(c))).toEqual(["push work", "snapshot", "destroy"])
	})

	it("says so in the events when a sweep leaves a process", async () => {
		const { stub, fake } = await started()
		fake.sweepClean = false
		fake.finishTask(0, [resultLine])
		expect(await stub.status()).toMatchObject({ state: "succeeded" })

		expect((await notices(stub)).filter((n) => n === "agent processes left")).toHaveLength(1)
	})

	it("does not sweep for a push that is pending under a run stored as running", async () => {
		const { stub, fake } = await started()
		const before = fake.count("sweep")
		await edit(stub, (record) => {
			record.persistPending = true
		})

		expect(await stub.status()).toMatchObject({ state: "running" })
		expect(fake.count("sweep")).toBe(before)
		expect([...fake.groups.values()].filter((g) => g.alive)).toHaveLength(1)
	})

	it("fails a start, and replaces nothing, when the sweep before it cannot run", async () => {
		const { stub, fake } = await started()
		fake.finishTask(0, [resultLine])
		expect(await stub.status()).toMatchObject({ state: "succeeded" })
		fake.failOnce.sweep = new Error("sweep timed out")
		fake.calls.length = 0

		await expect(direct(stub, (w) => w.startRun("next", false, 5))).rejects.toThrow(/sweep timed out/)
		expect(fake.calls.filter((c) => ["destroy", "resetTask", "startTask"].includes(c))).toEqual([])
		expect(await stub.status()).toMatchObject({ state: "succeeded", run: 1 })

		expect(await stub.startRun("next", false, 5)).toEqual({ run: 2, resumed: true })
		expect(fake.count("destroy")).toBe(0)
	})

	it("sweeps a reused instance before the next run's task directory is made", async () => {
		const { stub, fake } = await started()
		fake.finishTask(0, [resultLine])
		expect(await stub.status()).toMatchObject({ state: "succeeded" })
		fake.strays = 1
		fake.calls.length = 0

		expect(await stub.startRun("next", false, 5)).toEqual({ run: 2, resumed: true })
		expect(fake.calls.filter((c) => ["sweep", "sync work", "resetTask", "startTask", "destroy"].includes(c))).toEqual(["sweep", "sync work", "sweep", "resetTask", "startTask"])
		expect(fake.strays).toBe(0)
	})

	it("starts the next run on a new instance when the sweep before it leaves a process", async () => {
		const { stub, fake } = await started()
		fake.finishTask(0, [resultLine])
		expect(await stub.status()).toMatchObject({ state: "succeeded" })
		fake.sweepCleanNext = [false]
		fake.calls.length = 0

		expect(await stub.startRun("next", false, 5)).toEqual({ run: 2, resumed: true })
		const order = fake.calls.filter((c) => ["sweep", "destroy", "startFromSnapshot snap-1", "sync work", "resetTask", "startTask"].includes(c))
		expect(order).toEqual(["sweep", "destroy", "startFromSnapshot snap-1", "sync work", "sweep", "resetTask", "startTask"])
		expect((await stored(stub)).replaceInstance).toBeFalsy()
		expect(await stub.status()).toMatchObject({ state: "running", restored: "snapshot" })
	})

	// git fetch and the fast-forward run as the agent, and can start hooks or a
	// detached `maintenance --auto` (final review F3).
	it("sweeps once more after the branch sync of the first run", async () => {
		const { fake } = await started()
		const order = fake.calls.filter((c) => ["sweep", "sync work", "resetTask", "startTask"].includes(c))
		expect(order.slice(order.indexOf("sync work"))).toEqual(["sync work", "sweep", "resetTask", "startTask"])
	})

	for (const [kind, refusal] of [
		["diverged", { diverged: true, reason: "The clone and the branch on GitHub each have a commit the other lacks" }],
		["fetch error", { error: "fetch broke" }],
	] as const) {
		it(`sweeps after a sync refused as ${kind}, and still answers the refusal`, async () => {
			const { stub, fake } = await started()
			fake.finishTask(0, [resultLine])
			expect(await stub.status()).toMatchObject({ state: "succeeded" })
			fake.syncResult = refusal
			fake.calls.length = 0

			await stub.startRun("next", false, 5)
			expect(fake.calls.filter((c) => ["sweep", "sync work", "startTask"].includes(c))).toEqual(["sweep", "sync work", "sweep"])
		})

		it(`marks the instance for replacing when the sweep after a sync refused as ${kind} leaves a process`, async () => {
			const { stub, fake } = await started()
			fake.finishTask(0, [resultLine])
			expect(await stub.status()).toMatchObject({ state: "succeeded" })
			fake.syncResult = refusal
			fake.sweepCleanNext = [true, false]

			expect(await stub.startRun("next", false, 5)).toEqual("diverged" in refusal ? "diverged" : { fetchError: refusal.error })
			expect((await stored(stub)).replaceInstance).toBe(true)
			expect(await notices(stub)).toContain("agent processes left")
		})
	}

	it("fails a start, starts no task and replaces the instance next time, when the sweep after the sync leaves a process", async () => {
		const { stub, fake } = await started()
		fake.finishTask(0, [resultLine])
		expect(await stub.status()).toMatchObject({ state: "succeeded" })
		fake.sweepCleanNext = [true, false]
		fake.calls.length = 0

		await expect(direct(stub, (w) => w.startRun("next", false, 5))).rejects.toThrow(/left after the branch sync/)
		expect(fake.calls.filter((c) => ["destroy", "resetTask", "startTask"].includes(c))).toEqual([])
		expect(await stored(stub)).toMatchObject({ state: "succeeded", run: 1, replaceInstance: true })
		expect(await notices(stub)).toContain("agent processes left")

		expect(await stub.startRun("next", false, 5)).toEqual({ run: 2, resumed: true })
		expect(fake.count("destroy")).toBe(1)
	})
})

describe("Workspace snapshot timeout (Copilot C8)", () => {
	it("stores the push, keeps the snapshot pending for the alarm, and gives up after three attempts", async () => {
		const fake = new FakeHost()
		const { stub } = await started(fake)
		fake.finishTask(0, [resultLine])
		fake.snapshotDelayMs = 100

		expect(await stub.status()).toMatchObject({ state: "succeeded", pushed: { commit: "commit-1" } })
		expect(await stored(stub)).toMatchObject({ persistPending: false, snapshotPending: true, snapshotAttempts: 1 })
		expect(await alarmAt(stub)).not.toBeNull()

		expect(await runDurableObjectAlarm(stub)).toBe(true)
		expect(await stored(stub)).toMatchObject({ snapshotPending: true, snapshotAttempts: 2 })
		expect(await runDurableObjectAlarm(stub)).toBe(true)
		expect(await stored(stub)).toMatchObject({ snapshotPending: false, snapshot: undefined })
		expect(await alarmAt(stub)).toBeNull()

		expect(fake.count("push work")).toBe(1)
		expect(fake.count("snapshot")).toBe(3)
		expect(await notices(stub)).toEqual(["run started", "run ended", "pushed", "snapshot timed out", "snapshot timed out", "snapshot failed"])
	})

	it("keeps a snapshot that answers on a retry", async () => {
		const fake = new FakeHost()
		const { stub } = await started(fake)
		fake.finishTask(0, [resultLine])
		fake.snapshotDelayMs = 100
		await stub.status()

		fake.snapshotDelayMs = 0
		expect(await runDurableObjectAlarm(stub)).toBe(true)
		expect(await stored(stub)).toMatchObject({ snapshotPending: false, snapshot: "snap-2" })
	})

	it("drops a still-pending snapshot when the next run starts, since the stored one is behind the branch", async () => {
		const fake = new FakeHost()
		const { stub } = await afterOneRun(fake)
		await stub.startRun("second", false, 5)
		fake.finishTask(0, [resultLine])
		fake.snapshotDelayMs = 100
		await stub.status()
		expect(await stored(stub)).toMatchObject({ snapshot: "snap-1", snapshotPending: true })

		// Only the alarm retries a snapshot; the new run drops the pending one.
		expect(await stub.startRun("third", false, 5)).toEqual({ run: 3, resumed: true })
		expect(await stored(stub)).toMatchObject({ snapshot: undefined, snapshotPending: false })
	})

	it("drops a pending snapshot before it replaces an instance the sweep could not clear, and clones instead of restoring it", async () => {
		const fake = new FakeHost()
		const { stub } = await afterOneRun(fake)
		await stub.startRun("second", false, 5)
		fake.finishTask(0, [resultLine])
		fake.snapshotDelayMs = 100
		await stub.status()
		expect(await stored(stub)).toMatchObject({ snapshot: "snap-1", snapshotPending: true })
		fake.sweepCleanNext = [false]
		fake.calls.length = 0

		expect(await stub.startRun("third", false, 5)).toEqual({ run: 3, resumed: false })
		expect(fake.calls).not.toContain("startFromSnapshot snap-1")
		expect(await stub.status()).toMatchObject({ restored: "branch" })
	})

	for (const [kind, refusal, answer] of [
		["diverged", { diverged: true, reason: "The clone and the branch on GitHub each have a commit the other lacks" }, "diverged"],
		["fetch error", { error: "fetch broke" }, { fetchError: "fetch broke" }],
	] as const) {
		it(`keeps a pending snapshot, and the alarm that retries it, through a start refused as ${kind}`, async () => {
			const fake = new FakeHost()
			const { stub } = await afterOneRun(fake)
			await stub.startRun("second", false, 5)
			fake.finishTask(0, [resultLine])
			fake.snapshotDelayMs = 100
			await stub.status()
			const pending = await stored(stub)
			expect(pending).toMatchObject({ snapshot: "snap-1", snapshotPending: true, snapshotAttempts: 1 })

			fake.syncResult = refusal
			expect(await stub.startRun("third", false, 5)).toEqual(answer)
			const after = await stored(stub)
			expect({ snapshot: after.snapshot, snapshotPending: after.snapshotPending, snapshotAttempts: after.snapshotAttempts, snapshotStale: after.snapshotStale }).toEqual({
				snapshot: pending.snapshot,
				snapshotPending: pending.snapshotPending,
				snapshotAttempts: pending.snapshotAttempts,
				snapshotStale: pending.snapshotStale,
			})
			expect(await notices(stub)).not.toContain("snapshot failed")
			expect(await alarmAt(stub)).not.toBeNull()

			fake.snapshotDelayMs = 0
			expect(await runDurableObjectAlarm(stub)).toBe(true)
			expect(await stored(stub)).toMatchObject({ snapshot: "snap-3", snapshotPending: false })
		})
	}
})

describe("Workspace unsynced start on an instance a refused sync marked for replacing (OFFICE-251)", () => {
	const diverged = { diverged: true, reason: "The clone and the branch on GitHub each have a commit the other lacks" } as const

	async function payloads(stub: Stub): Promise<Record<string, unknown>[]> {
		const read = await direct(stub, (w) => w.events(0))
		if (read === "missing") throw new Error("the workspace is missing")
		return read.events.filter((e) => e.type === "runner").map((e) => e.payload as Record<string, unknown>)
	}

	// A start refused as diverged whose sweep after the sync leaves a process:
	// the instance is marked for replacing and the run is not counted.
	async function refusedAndMarked(stub: Stub, fake: FakeHost, key?: string): Promise<void> {
		fake.syncResult = diverged
		fake.sweepCleanNext = [true, false]
		expect(await stub.startRun("next", false, 5, key)).toBe("diverged")
		expect(await stored(stub)).toMatchObject({ replaceInstance: true })
		fake.calls.length = 0
	}

	async function unsyncedStart(stub: Stub, run: number, resumed: boolean, key?: string): Promise<void> {
		expect(await stub.startRun("rebase onto the branch on GitHub", false, 5, key, false)).toEqual({ run, resumed })
	}

	it("replaces the instance, restores the stored snapshot, skips the sync and starts one task", async () => {
		const { stub, fake } = await afterOneRun()
		await refusedAndMarked(stub, fake)

		await unsyncedStart(stub, 2, true)
		const order = fake.calls.filter((c) => ["destroy", "startFromSnapshot snap-1", "startFromImage", "clone work", "sync work", "startTask"].includes(c))
		expect(order).toEqual(["destroy", "startFromSnapshot snap-1", "startTask"])
		expect(await stored(stub)).toMatchObject({ snapshot: "snap-1" })
		expect((await stored(stub)).replaceInstance).toBeFalsy()
		expect(await stub.status()).toMatchObject({ state: "running", run: 2, restored: "snapshot", uncommittedLost: false })
		const events = await payloads(stub)
		expect(events.slice(-2)).toEqual([
			{ notice: "instance started", generation: 2, from: "snapshot" },
			{ notice: "run started", run: 2, sync: false, warning: RESTORED_SNAPSHOT_WARNING },
		])
	})

	it("restores the snapshot the alarm took after the refusal, when the last one was still pending", async () => {
		const { stub, fake } = await afterOneRun()
		await stub.startRun("second", false, 5)
		fake.finishTask(0, [resultLine])
		fake.snapshotDelayMs = 100
		await stub.status()
		expect(await stored(stub)).toMatchObject({ snapshot: "snap-1", snapshotPending: true })
		await refusedAndMarked(stub, fake)

		// The marked instance is kept until its snapshot settles, then destroyed.
		fake.snapshotDelayMs = 0
		expect(await runDurableObjectAlarm(stub)).toBe(true)
		expect(await stored(stub)).toMatchObject({ snapshot: "snap-3", snapshotPending: false })
		expect(fake.count("destroy")).toBe(1)

		await unsyncedStart(stub, 3, true)
		expect(fake.calls).toContain("startFromSnapshot snap-3")
		expect(fake.count("sync work")).toBe(0)
		expect(fake.count("startTask")).toBe(1)
		expect(await stub.status()).toMatchObject({ restored: "snapshot", uncommittedLost: false })
		expect((await payloads(stub)).at(-1)).toEqual({ notice: "run started", run: 3, sync: false, warning: RESTORED_SNAPSHOT_WARNING })
	})

	// A diff driver the agent configured can write to the clone after the
	// snapshot, and the restore drops that change: the unsynced run is warned.
	it("warns an unsynced run on an instance restored after an idle stop, whatever request started it", async () => {
		const { stub, fake } = await afterOneRun()
		fake.running = false
		expect(await stub.diff()).toMatchObject({ ok: true })
		expect(fake.calls).toContain("startFromSnapshot snap-1")

		await unsyncedStart(stub, 2, true)
		expect((await payloads(stub)).at(-1)).toEqual({ notice: "run started", run: 2, sync: false, warning: RESTORED_SNAPSHOT_WARNING })
	})

	it("does not warn a synced run on a restored instance", async () => {
		const { stub, fake } = await afterOneRun()
		await refusedAndMarked(stub, fake)
		fake.syncResult = "current"

		expect(await stub.startRun("next", false, 5)).toEqual({ run: 2, resumed: true })
		expect(fake.calls).toContain("startFromSnapshot snap-1")
		expect((await payloads(stub)).at(-1)).toEqual({ notice: "run started", run: 2 })
	})

	it("still warns an unsynced run after a synced start on the restored instance launched no task", async () => {
		const { stub, fake } = await afterOneRun()
		await refusedAndMarked(stub, fake)
		fake.syncResult = "current"
		fake.startMode = "throw"
		await expect(direct(stub, (w) => w.startRun("next", false, 5))).rejects.toThrow(/exec failed/)
		expect(await stub.status()).toMatchObject({ state: "failed", run: 2 })

		fake.startMode = "spawn"
		await unsyncedStart(stub, 3, true)
		expect((await payloads(stub)).at(-1)).toEqual({ notice: "run started", run: 3, sync: false, warning: RESTORED_SNAPSHOT_WARNING })
	})

	it("does not warn an unsynced run after a synced start whose launcher failed once its task ran", async () => {
		const { stub, fake } = await afterOneRun()
		await refusedAndMarked(stub, fake)
		fake.syncResult = "current"
		fake.startMode = "spawn-then-throw"
		expect(await stub.startRun("next", false, 5)).toEqual({ run: 2, resumed: true })
		fake.finishTask(0, [resultLine])
		expect(await stub.status()).toMatchObject({ state: "succeeded" })

		fake.startMode = "spawn"
		await unsyncedStart(stub, 3, true)
		expect((await payloads(stub)).at(-1)).toEqual({ notice: "run started", run: 3, sync: false })
	})

	// A record the Worker stored before restoredUnrun existed cannot tell an
	// instance restored and unused from one that has run: it is warned.
	it("warns an unsynced run on a snapshot-restored instance whose record predates the field", async () => {
		const { stub, fake } = await afterOneRun()
		fake.running = false
		expect(await stub.diff()).toMatchObject({ ok: true })
		await edit(stub, (record) => {
			delete (record as { restoredUnrun?: boolean }).restoredUnrun
		})

		await unsyncedStart(stub, 2, true)
		expect((await payloads(stub)).at(-1)).toEqual({ notice: "run started", run: 2, sync: false, warning: RESTORED_SNAPSHOT_WARNING })
	})

	it("does not warn an unsynced run on a cloned instance whose record predates the field", async () => {
		const { stub } = await afterOneRun()
		await edit(stub, (record) => {
			delete (record as { restoredUnrun?: boolean }).restoredUnrun
		})

		await unsyncedStart(stub, 2, true)
		expect((await payloads(stub)).at(-1)).toEqual({ notice: "run started", run: 2, sync: false })
	})

	it("does not warn an unsynced run once a run has started on the restored instance", async () => {
		const { stub, fake } = await afterOneRun()
		await refusedAndMarked(stub, fake)
		fake.syncResult = "current"
		expect(await stub.startRun("next", false, 5)).toEqual({ run: 2, resumed: true })
		fake.finishTask(0, [resultLine])
		expect(await stub.status()).toMatchObject({ state: "succeeded" })

		fake.calls.length = 0
		await unsyncedStart(stub, 3, true)
		expect(fake.count("destroy")).toBe(0)
		expect((await payloads(stub)).at(-1)).toEqual({ notice: "run started", run: 3, sync: false })
	})

	// OFFICE-261: an unsynced start, not only a synced one, clears the mark.
	it("does not warn a second consecutive unsynced run on the restored instance", async () => {
		const { stub, fake } = await afterOneRun()
		await refusedAndMarked(stub, fake)
		await unsyncedStart(stub, 2, true)
		expect((await payloads(stub)).at(-1)).toEqual({ notice: "run started", run: 2, sync: false, warning: RESTORED_SNAPSHOT_WARNING })
		fake.finishTask(0, [resultLine])
		expect(await stub.status()).toMatchObject({ state: "succeeded" })

		fake.calls.length = 0
		await unsyncedStart(stub, 3, true)
		expect(fake.count("destroy")).toBe(0)
		expect(fake.count("startTask")).toBe(1)
		expect((await payloads(stub)).at(-1)).toEqual({ notice: "run started", run: 3, sync: false })
	})

	// OFFICE-261: a stale snapshot is restored as any other, and its first
	// unsynced run is warned as well as told the uncommitted work was lost.
	it("warns the first unsynced run on an instance restored from a stale snapshot", async () => {
		const { stub, fake } = await afterOneRun()
		expect(await stub.startRun("second", false, 5)).toEqual({ run: 2, resumed: true })
		fake.running = false
		expect((await stub.status()).state).toBe("lost")
		expect(await stored(stub)).toMatchObject({ snapshot: "snap-1", snapshotStale: true })

		fake.calls.length = 0
		await unsyncedStart(stub, 3, false)
		expect(fake.calls).toContain("startFromSnapshot snap-1")
		expect(fake.count("sync work")).toBe(0)
		expect(await stub.status()).toMatchObject({ state: "running", run: 3, restored: "snapshot", uncommittedLost: true })
		expect((await payloads(stub)).at(-1)).toEqual({ notice: "run started", run: 3, sync: false, warning: RESTORED_SNAPSHOT_WARNING })
	})

	// The three ways the replacement cannot restore the clone. Each is the loss
	// any start would take; the run still starts, on a fresh clone of the
	// branch, and the status and the events say the clone's work is gone.
	it("clones the branch when there is no stored snapshot, and says the uncommitted work was lost", async () => {
		const fake = new FakeHost()
		fake.snapshotError = "snapshots are not available"
		const { stub } = await started(fake)
		fake.finishTask(0, [resultLine])
		expect(await stub.status()).toMatchObject({ state: "succeeded" })
		expect((await stored(stub)).snapshot).toBeUndefined()
		await refusedAndMarked(stub, fake)

		await unsyncedStart(stub, 2, false)
		expect(fake.calls.filter((c) => ["destroy", "startFromImage", "clone work", "sync work", "startTask"].includes(c))).toEqual(["destroy", "startFromImage", "clone work", "startTask"])
		expect(await stub.status()).toMatchObject({ state: "running", restored: "branch", uncommittedLost: true })
		expect((await payloads(stub)).slice(-2)).toEqual([
			{ notice: "instance started", generation: 2, from: "branch" },
			{ notice: "run started", run: 2, sync: false },
		])
	})

	it("clones the branch when the stored snapshot does not start, drops it and says why", async () => {
		const { stub, fake } = await afterOneRun()
		await refusedAndMarked(stub, fake)
		fake.snapshotStartError = "The snapshot could not be restored"

		await unsyncedStart(stub, 2, false)
		expect(fake.calls.filter((c) => ["destroy", "startFromSnapshot snap-1", "startFromImage", "clone work", "sync work", "startTask"].includes(c))).toEqual([
			"destroy",
			"startFromSnapshot snap-1",
			"startFromImage",
			"clone work",
			"startTask",
		])
		expect((await stored(stub)).snapshot).toBeUndefined()
		expect(await stub.status()).toMatchObject({ state: "running", restored: "branch", uncommittedLost: true })
		expect((await payloads(stub)).slice(-2)).toEqual([
			{ notice: "instance started", generation: 2, from: "branch", snapshotError: "The snapshot could not be restored" },
			{ notice: "run started", run: 2, sync: false },
		])
	})

	// PLZG-318: the same failed restore with one conversation key throughout.
	// The status read just before the start still names the conversation; only
	// the start's answer says the run did not resume it.
	it("answers resumed: false for a conversation the status named just before, when the stored snapshot does not start (PLZG-318)", async () => {
		const { stub, fake } = await afterOneRun(new FakeHost(), "a")
		await refusedAndMarked(stub, fake, "a")
		fake.snapshotStartError = "The snapshot could not be restored"

		expect(await stub.status()).toMatchObject({ state: "succeeded", conversation: "a" })
		await unsyncedStart(stub, 2, false, "a")
		expect(fake.calls.filter((c) => ["destroy", "startFromSnapshot snap-1", "startFromImage", "clone work", "sync work", "startTask"].includes(c))).toEqual([
			"destroy",
			"startFromSnapshot snap-1",
			"startFromImage",
			"clone work",
			"startTask",
		])
		expect(await stub.status()).toMatchObject({ state: "running", run: 2, restored: "branch" })
		expect((await stub.status()).conversation).toBeUndefined()
		expect(await stored(stub)).toMatchObject({ resumed: false, conversation: "a" })
	})

	it("drops a still-pending snapshot, clones the branch and says the uncommitted work was lost", async () => {
		const { stub, fake } = await afterOneRun()
		await stub.startRun("second", false, 5)
		fake.finishTask(0, [resultLine])
		fake.snapshotDelayMs = 100
		await stub.status()
		expect(await stored(stub)).toMatchObject({ snapshot: "snap-1", snapshotPending: true })
		await refusedAndMarked(stub, fake)

		await unsyncedStart(stub, 3, false)
		expect(fake.calls.filter((c) => ["destroy", "startFromSnapshot snap-1", "startFromImage", "clone work", "sync work", "startTask"].includes(c))).toEqual([
			"destroy",
			"startFromImage",
			"clone work",
			"startTask",
		])
		expect(await stored(stub)).toMatchObject({ snapshot: undefined, snapshotPending: false })
		expect(await stub.status()).toMatchObject({ state: "running", restored: "branch", uncommittedLost: true })
		expect((await payloads(stub)).slice(-3)).toEqual([
			{ notice: "snapshot failed", run: 2, error: "The instance was replaced before the snapshot was saved" },
			{ notice: "instance started", generation: 2, from: "branch" },
			{ notice: "run started", run: 3, sync: false },
		])
	})
})

describe("Workspace new instance readiness (Copilot C9)", () => {
	it("sets intercepts only after the new instance answers, and a start that never answers leaves nothing set up", async () => {
		const fake = new FakeHost()
		fake.imageFailures = 1
		const { stub } = await open(fake)

		await expect(direct(stub, (w) => w.create(repo, "work", []))).rejects.toThrow(/did not answer/)
		expect(fake.calls).toEqual(["startFromImage"])

		expect(await stub.create(repo, "work", [])).not.toBe("conflict")
		expect(fake.calls.slice(1, 4)).toEqual(["startFromImage", "image ready", "setPolicy "])
	})
})

describe("Workspace oversized result (Copilot round 2, E1)", () => {
	// 300 KiB: over the 256 KiB payload cap, well under a read chunk.
	const text = "x".repeat(300 * 1024)

	it("fails a run whose oversized result says is_error", async () => {
		const { stub, fake } = await started()
		fake.finishTask(1, [JSON.stringify({ type: "result", subtype: "error_max_turns", is_error: true, result: text })])
		expect(await stub.status()).toMatchObject({ state: "failed", error: "error_max_turns" })
	})

	it("fails a run whose oversized result cannot be parsed", async () => {
		const { stub, fake } = await started()
		fake.finishTask(0, [`{"type":"result","is_error":false,"result":"${text}`])
		expect(await stub.status()).toMatchObject({ state: "failed", error: TRUNCATED_RESULT_ERROR })
	})

	it("stores a small sentinel for an oversized result with a huge usage object (F1b)", async () => {
		const { stub, fake } = await started()
		const usage = { input_tokens: 1, padding: "u".repeat(1024 * 1024) }
		fake.finishTask(0, [JSON.stringify({ type: "result", subtype: "success", is_error: false, usage, result: "done" })])

		expect(await stub.status()).toMatchObject({ state: "succeeded", result: "" })
		const kept = (await stored(stub)).resultLine as string
		expect(new TextEncoder().encode(kept).length).toBeLessThan(16 * 1024)
		expect(JSON.parse(kept)).toMatchObject({ is_error: false, truncated: true })
	})

	it("succeeds a run whose oversized result is a success, with the result marked truncated", async () => {
		const { stub, fake } = await started()
		fake.finishTask(0, [JSON.stringify({ type: "result", subtype: "success", is_error: false, num_turns: 3, result: text })])
		expect(await stub.status()).toMatchObject({ state: "succeeded", result: "" })
		expect(await notices(stub)).toContain("result truncated")
	})
})

describe("Workspace push policy (Copilot C11)", () => {
	it("gives Outbound the workspace branch on create and on every later setup", async () => {
		const { stub, fake } = await open()
		expect(await stub.create(repo, "work", ["example.org"])).not.toBe("conflict")
		expect(fake.policies.at(-1)).toEqual({ repoPath: "/acme/app", branch: "work", allow: ["example.org"] })

		fake.running = false
		expect(await stub.startRun("hello", false, 5)).toEqual({ run: 1, resumed: false })
		expect(fake.policies.at(-1)).toEqual({ repoPath: "/acme/app", branch: "work", allow: ["example.org"] })
	})

	it("sets a policy with no repository and no branch before a create and after a failed clone", async () => {
		const fake = new FakeHost()
		fake.cloneError = "fatal: not found"
		const { stub } = await open(fake)
		expect(await stub.create(repo, "work", [])).toMatchObject({ cloneError: "fatal: not found" })
		expect(fake.policies).toEqual([
			{ repoPath: "", branch: "", allow: [] },
			{ repoPath: "/acme/app", branch: "work", allow: [] },
			{ repoPath: "", branch: "", allow: [] },
		])
	})
})

describe("Workspace output limits (Copilot C10)", () => {
	it("kills and fails a run whose stdout passed 64 MiB, then persists it", async () => {
		const { stub, fake } = await started()
		fake.outputSize = MAX_OUTPUT_BYTES + 1

		expect(await stub.status()).toMatchObject({ state: "failed", error: OUTPUT_ERROR, pushed: { commit: "commit-1" } })
		expect(fake.calls).toContain("signal 100 KILL")
		expect(fake.groups.get(100)?.alive).toBe(false)
	})

	it("fails a run that exited after its stdout passed 64 MiB", async () => {
		const { stub, fake } = await started()
		fake.finishTask(141, [resultLine])
		fake.outputSize = MAX_OUTPUT_BYTES + 1

		expect(await stub.status()).toMatchObject({ state: "failed", error: OUTPUT_ERROR })
	})

	it("takes the result from the events read during the run, not a second read of stdout", async () => {
		const { stub, fake } = await started()
		fake.stdout = new TextEncoder().encode(`${resultLine}\n`)
		await direct(stub, (w) => w.events(0)) // ingested while the task runs

		fake.finishTask(0, []) // the file now holds nothing past what was read
		fake.stdout = new TextEncoder().encode(`${resultLine}\n`)
		expect(await stub.status()).toMatchObject({ state: "succeeded", result: "done" })
	})
})

// F1: the agent can replace a task file with a directory, so every probe that
// reads one throws TaskFileError, on every call. The run must still end, after
// TASK_FILE_FAILURE_LIMIT checks in a row (R1).
describe("Workspace task files the agent broke (F1)", () => {
	// Checks that each end in a TaskFileError, short of the limit: still running.
	async function strikesShortOfLimit(stub: Stub) {
		for (let i = 1; i < TASK_FILE_FAILURE_LIMIT; i++) {
			expect((await stub.status()).state).toBe("running")
			await later(stub)
		}
	}

	// A run that ended untrusted: failed, not pushed or snapshotted, its instance
	// destroyed, and later requests answered normally.
	async function endedUntrusted(stub: Stub, fake: FakeHost, error = TASK_FILES_ERROR) {
		expect(await stub.status()).toMatchObject({ state: "failed", error })
		expect(fake.count("push work")).toBe(0)
		expect(fake.count("snapshot")).toBe(0)
		expect(fake.count("destroy")).toBe(1)
		expect(fake.running).toBe(false)
		expect((await stored(stub)).replaceInstance).toBe(false)
		expect(await stub.status()).toMatchObject({ state: "failed", error })
	}

	it.each(["outputBytes", "exitCode", "readTask"] as const)("ends the run when %s keeps failing on the task file, after a KILL of the stored group", async (probe) => {
		const { stub, fake } = await started()
		expect((await stub.status()).state).toBe("running") // the pid is read and stored
		fake.broken.add(probe)

		await strikesShortOfLimit(stub)
		expect(fake.count("destroy")).toBe(0)
		await endedUntrusted(stub, fake)
		expect(fake.calls).toContain("signal 100 KILL")
		expect(fake.groups.get(100)?.alive).toBe(false)
	})

	// G1: only a TaskFileError ends a run with no push, overdue or not.
	it("ends an overdue run whose task files are broken by the task-file rule", async () => {
		const { stub, fake } = await started()
		expect((await stub.status()).state).toBe("running")
		for (const probe of ["outputBytes", "exitCode", "readTask", "readOutput", "outputDone"] as const) fake.broken.add(probe)
		await edit(stub, (record) => {
			record.startedAt = Date.now() - MAX_RUN_MS - 1
		})

		await strikesShortOfLimit(stub)
		await endedUntrusted(stub, fake)
		expect(fake.calls).toContain("signal 100 KILL")
	})

	it("finishes an overdue run that has an exit code as any other finished run (R2)", async () => {
		const { stub, fake } = await started()
		fake.finishTask(0, [resultLine])
		await edit(stub, (record) => {
			record.startedAt = Date.now() - MAX_RUN_MS - 1
		})

		expect(await stub.status()).toMatchObject({ state: "succeeded", result: "done", pushed: { commit: "commit-1" } })
	})

	it("ends an overdue run by the overdue rule when its exit-code probe throws (R2)", async () => {
		const { stub, fake } = await started()
		fake.finishTask(0, [resultLine])
		fake.failOnce.exitCode = new Error("exec timed out")
		await edit(stub, (record) => {
			record.startedAt = Date.now() - MAX_RUN_MS - 1
		})

		expect(await stub.status()).toMatchObject({ state: "failed", error: MAX_RUN_ERROR })
	})

	it("marks the stored snapshot stale, so the next restore says the run's work was lost", async () => {
		const { stub, fake } = await afterOneRun()
		await stub.startRun("second", false, 5)
		fake.broken.add("outputBytes")

		await strikesShortOfLimit(stub)
		expect(await stub.status()).toMatchObject({ state: "failed", error: TASK_FILES_ERROR })
		expect(await stored(stub)).toMatchObject({ snapshot: "snap-1", snapshotStale: true })
		fake.broken.clear()
		expect(await stub.startRun("third", false, 5)).toEqual({ run: 3, resumed: false })
		expect(await stub.status()).toMatchObject({ restored: "snapshot", uncommittedLost: true })
	})

	it("stops a run whose task files are broken with 200 and an ended state", async () => {
		const { stub, fake } = await started()
		expect((await stub.status()).state).toBe("running")
		fake.broken.add("exitCode")
		fake.broken.add("readTask")

		const status = await stub.stop()
		expect(status).toMatchObject({ state: "stopped", error: TASK_FILES_ERROR })
		expect(fake.running).toBe(false)
	})

	it("stops a run whose task files break inside stop itself, answering stopped and replacing the instance", async () => {
		const { stub, fake } = await started()
		fake.broken.add("outputDone") // read only once the signals are sent

		expect(await stub.stop()).toMatchObject({ state: "stopped", error: TASK_FILES_ERROR })
		expect(fake.calls.filter((c) => c.startsWith("signal 100"))).toContain("signal 100 KILL")
		expect(fake.count("push work")).toBe(0)
		expect(fake.count("destroy")).toBe(1)
		expect(fake.running).toBe(false)
		expect(await stub.status()).toMatchObject({ state: "stopped" })
	})

	it("stops a run on one TaskFileError during the stop", async () => {
		const { stub, fake } = await started()
		expect((await stub.status()).state).toBe("running")
		fake.failNext.outputDone = [new TaskFileError("stdout.done is not a file")] // read only during the stop

		expect(await stub.stop()).toMatchObject({ state: "stopped", error: TASK_FILES_ERROR })
		expect(fake.count("destroy")).toBe(1)
	})

	it("answers a stop with the ended state when the refresh before it fails", async () => {
		const { stub, fake } = await started()
		fake.finishTask(0, [resultLine])
		fake.failOnce.push = new Error("object reset")

		expect(await stub.stop()).toMatchObject({ state: "succeeded", result: "done" })
		expect(await stored(stub)).toMatchObject({ persistPending: true })
	})

	it("ends the run on the alarm, which then needs no re-arm, instead of throwing every tick", async () => {
		const { stub, fake } = await started()
		fake.broken.add("outputBytes")

		for (let i = 1; i < TASK_FILE_FAILURE_LIMIT; i++) {
			expect(await runDurableObjectAlarm(stub)).toBe(true)
			expect((await stored(stub)).state).toBe("running")
			expect(await alarmAt(stub)).not.toBeNull()
			await later(stub)
		}

		expect(await runDurableObjectAlarm(stub)).toBe(true)
		expect((await stored(stub)).state).toBe("failed")
		expect(await alarmAt(stub)).toBeNull()
	})

	it("ends an overdue run on the alarm when only the stdout.log read keeps failing", async () => {
		const { stub, fake } = await started()
		expect((await stub.status()).state).toBe("running")
		fake.broken.add("readOutput")

		expect(await runDurableObjectAlarm(stub)).toBe(true)
		expect((await stored(stub)).state).toBe("running") // logged and re-armed
		expect(await alarmAt(stub)).not.toBeNull()

		await edit(stub, (record) => {
			record.startedAt = Date.now() - MAX_RUN_MS - 1
		})
		for (let i = 1; i < TASK_FILE_FAILURE_LIMIT; i++) {
			expect(await runDurableObjectAlarm(stub)).toBe(true)
			expect((await stored(stub)).state).toBe("running")
			await later(stub)
		}
		expect(await runDurableObjectAlarm(stub)).toBe(true)
		expect(await stored(stub)).toMatchObject({ state: "failed", error: TASK_FILES_ERROR })
		expect(fake.count("push work")).toBe(0)
		expect(await alarmAt(stub)).toBeNull()
	})
})

// R1: a probe can fail for reasons that say nothing about the task files: an
// exec timeout, a container that is stopping or restarting, a transport error.
// Such a failure is transient: the run goes on and the next check retries.
describe("Workspace transient probe failures (R1)", () => {
	// Still running, nothing destroyed, and a clean finish later ends it normally.
	async function stillHealthy(stub: Stub, fake: FakeHost) {
		expect((await stored(stub)).state).toBe("running")
		expect(fake.count("destroy")).toBe(0)
		expect((await stored(stub)).replaceInstance).toBeFalsy()

		fake.finishTask(0, [resultLine])
		expect(await stub.status()).toMatchObject({ state: "succeeded", result: "done", pushed: { commit: "commit-1" } })
		expect(fake.count("destroy")).toBe(0)
	}

	it.each(["exitCode", "outputBytes", "taskAlive", "readTask"] as const)("keeps a healthy run running after one plain throw of %s", async (probe) => {
		const { stub, fake } = await started()
		fake.failOnce[probe] = new Error("exec timed out")

		expect((await stub.status()).state).toBe("running")
		await stillHealthy(stub, fake)
	})

	it("keeps a healthy run running after one plain throw of the stdout.log read", async () => {
		const { stub, fake } = await started()
		fake.failOnce.readOutput = new Error("exec timed out")

		expect(await runDurableObjectAlarm(stub)).toBe(true)
		await stillHealthy(stub, fake)
	})

	it("ends a run that exited 0 as succeeded and pushes it, after one ingest throw during finish", async () => {
		const { stub, fake } = await started()
		fake.finishTask(0, [resultLine])
		fake.failOnce.readOutput = new Error("container is restarting")

		expect((await stub.status()).state).toBe("running")
		expect(fake.count("push work")).toBe(0)
		expect(await stub.status()).toMatchObject({ state: "succeeded", result: "done", pushed: { commit: "commit-1" } })
		expect(fake.count("push work")).toBe(1)
		expect(fake.count("destroy")).toBe(0)
	})

	it("keeps the run running after one and two TaskFileErrors, and ends it at three in a row, a check interval apart", async () => {
		const { stub, fake } = await started()
		const strike = () => new TaskFileError("stdout.log is a directory")
		fake.failNext.outputBytes = [strike(), strike(), strike()]

		expect((await stub.status()).state).toBe("running")
		await later(stub)
		expect((await stub.status()).state).toBe("running")
		await later(stub)
		expect(fake.count("destroy")).toBe(0)
		expect(await stub.status()).toMatchObject({ state: "failed", error: TASK_FILES_ERROR })
		expect(fake.count("destroy")).toBe(1)
		expect(fake.count("push work")).toBe(0)
	})

	it("starts the count again after a check whose probes all succeed", async () => {
		const { stub, fake } = await started()
		const strike = () => new TaskFileError("stdout.log is a directory")
		fake.failNext.outputBytes = [strike(), strike()]

		expect((await stub.status()).state).toBe("running")
		await later(stub)
		expect((await stub.status()).state).toBe("running")
		expect((await stored(stub)).taskFileFailures).toBe(2)
		await later(stub)
		expect((await stub.status()).state).toBe("running") // clean
		expect(await stored(stub)).toMatchObject({ taskFileFailures: undefined, lastTaskFileFailureAt: undefined })
		fake.failNext.outputBytes = [strike()]
		expect((await stub.status()).state).toBe("running")
		expect(fake.count("destroy")).toBe(0)
	})

	// G3: status polls can come many times a second; only one failure per check
	// interval counts, so three quick polls are not three checks.
	it("counts TaskFileErrors within one check interval once, and the run goes on", async () => {
		const { stub, fake } = await started()
		const strike = () => new TaskFileError("stdout.log is a directory")
		fake.failNext.outputBytes = [strike(), strike(), strike()]

		for (let i = 0; i < 3; i++) expect((await stub.status()).state).toBe("running")
		expect((await stored(stub)).taskFileFailures).toBe(1)
		expect(fake.count("destroy")).toBe(0)
		fake.finishTask(0, [resultLine])
		expect(await stub.status()).toMatchObject({ state: "succeeded", pushed: { commit: "commit-1" } })
	})

	it("answers still-running to a stop whose signalling fails transiently, and the run goes on", async () => {
		const { stub, fake } = await started()
		expect((await stub.status()).state).toBe("running")
		fake.failOnce.signal = new Error("container is restarting")

		expect(await stub.stop()).toBe("still-running")
		expect((await stored(stub)).state).toBe("running")
		expect(fake.count("destroy")).toBe(0)
		expect(fake.count("push work")).toBe(0)
	})

	// G1: a plain throw while ending an overdue run says nothing about the task
	// files, so the run's work is kept: the next check retries.
	it("finishes an overdue run with an exit code on the next check after one plain throw of the stdout.log read", async () => {
		const { stub, fake } = await started()
		expect((await stub.status()).state).toBe("running")
		fake.finishTask(0, [resultLine])
		fake.failOnce.readOutput = new Error("exec timed out")
		await edit(stub, (record) => {
			record.startedAt = Date.now() - MAX_RUN_MS - 1
		})

		expect((await stub.status()).state).toBe("running")
		expect(await stored(stub)).toMatchObject({ overdueAttempts: 1 })
		expect(fake.count("destroy")).toBe(0)
		expect(await stub.status()).toMatchObject({ state: "succeeded", result: "done", pushed: { commit: "commit-1" } })
		expect(fake.count("destroy")).toBe(0)
	})

	it("counts plain throws while overdue once per check interval", async () => {
		const { stub, fake } = await started()
		expect((await stub.status()).state).toBe("running")
		for (const probe of ["exitCode", "readTask", "outputBytes"] as const) fake.flaky.add(probe)
		await edit(stub, (record) => {
			record.startedAt = Date.now() - MAX_RUN_MS - 1
		})

		for (let i = 0; i < 2 * OVERDUE_ATTEMPT_LIMIT; i++) expect((await stub.status()).state).toBe("running")
		expect((await stored(stub)).overdueAttempts).toBe(1)
	})

	it("ends a run whose probes fail transiently forever by the 60-minute cap, and still pushes it", async () => {
		const { stub, fake } = await started()
		expect((await stub.status()).state).toBe("running")
		for (const probe of ["exitCode", "readTask", "taskAlive", "readOutput", "outputBytes", "outputDone"] as const) fake.flaky.add(probe)

		for (let i = 0; i < 2 * TASK_FILE_FAILURE_LIMIT; i++) {
			expect(await runDurableObjectAlarm(stub)).toBe(true)
			expect((await stored(stub)).state).toBe("running")
		}

		expect(fake.count("destroy")).toBe(0)
		await edit(stub, (record) => {
			record.startedAt = Date.now() - MAX_RUN_MS - 1
		})
		for (let i = 1; i < OVERDUE_ATTEMPT_LIMIT; i++) {
			expect(await runDurableObjectAlarm(stub)).toBe(true)
			expect((await stored(stub)).state).toBe("running")
			await later(stub)
		}
		expect(fake.count("push work")).toBe(0)

		expect(await runDurableObjectAlarm(stub)).toBe(true)
		expect(await stored(stub)).toMatchObject({ state: "failed", error: MAX_RUN_ERROR, persistPending: false, pushed: { commit: "commit-1" } })
		expect(fake.count("push work")).toBe(1)
		expect(fake.calls).toContain("signal 100 KILL") // best-effort, from the stored group
		expect(fake.count("destroy")).toBe(0) // not replaced as untrusted
		expect(fake.running).toBe(true)
		expect(await alarmAt(stub)).toBeNull()
	})
})

// G4: after this object restarts, a running run's container needs its
// intercepts again. A failure to set them is a plain error: it is retried, and
// only the 60-minute cap ends such a run.
describe("Workspace set-up after a restart (G4)", () => {
	async function restarted() {
		const opened = await started()
		expect((await opened.stub.status()).state).toBe("running")
		await evictDurableObject(opened.stub)
		await attach(opened.stub, opened.fake)
		return opened
	}

	it("keeps a running run's container when setting the intercepts fails once, and finishes the run", async () => {
		const { stub, fake } = await restarted()
		fake.failOnce.setPolicy = new Error("intercept registration timed out")

		await expect(direct(stub, (w) => w.status())).rejects.toThrow(/intercept registration/)
		expect(fake.count("destroy")).toBe(0)
		expect(fake.running).toBe(true)
		expect((await stored(stub)).state).toBe("running")

		expect((await stub.status()).state).toBe("running")
		fake.finishTask(0, [resultLine])
		expect(await stub.status()).toMatchObject({ state: "succeeded", result: "done", pushed: { commit: "commit-1" } })
		expect(fake.count("destroy")).toBe(0)
	})

	it("ends a running run whose intercepts can never be set at the 60-minute cap", async () => {
		const { stub, fake } = await restarted()
		fake.flaky.add("setPolicy")

		for (let i = 0; i < 2 * OVERDUE_ATTEMPT_LIMIT; i++) {
			expect(await runDurableObjectAlarm(stub)).toBe(true)
			expect((await stored(stub)).state).toBe("running")
		}
		expect(fake.count("destroy")).toBe(0)

		await edit(stub, (record) => {
			record.startedAt = Date.now() - MAX_RUN_MS - 1
		})
		for (let i = 1; i < OVERDUE_ATTEMPT_LIMIT; i++) {
			expect(await runDurableObjectAlarm(stub)).toBe(true)
			expect((await stored(stub)).state).toBe("running")
			await later(stub)
		}
		expect(fake.count("destroy")).toBe(0)

		expect(await runDurableObjectAlarm(stub)).toBe(true)
		expect(await stored(stub)).toMatchObject({ state: "lost", error: MAX_RUN_ERROR })
		expect(fake.count("destroy")).toBe(1)
		expect(fake.running).toBe(false)
		expect(await alarmAt(stub)).toBeNull()
	})

	it("still destroys the container when setting the intercepts fails with no run running", async () => {
		const { stub, fake } = await started()
		fake.finishTask(0, [resultLine])
		expect((await stub.status()).state).toBe("succeeded")
		await evictDurableObject(stub)
		await attach(stub, fake)
		fake.failOnce.setPolicy = new Error("intercept registration timed out")

		await expect(direct(stub, (w) => w.status())).rejects.toThrow(/intercept registration/)
		expect(fake.count("destroy")).toBe(1)
		expect(fake.running).toBe(false)
	})
})

// G5: replaceInstance is stored only with an end state, so a run that is still
// running never has its instance destroyed under it.
describe("Workspace instance replacement waits for an end state (G5)", () => {
	it("leaves replaceInstance unset when a stop comes before the pid file and answers still running", async () => {
		const fake = new FakeHost()
		fake.startMode = "no-pid"
		const { stub } = await started(fake)

		expect(await stub.stop()).toBe("still-running")
		expect((await stored(stub)).replaceInstance).toBeFalsy()
		expect((await stub.status()).state).toBe("running")
		expect(fake.count("destroy")).toBe(0)

		// The pid file comes late; the run then finishes as any other.
		fake.task = { pid: fake.nextPid - 1, boot: fake.boot }
		fake.finishTask(0, [resultLine])
		expect(await stub.status()).toMatchObject({ state: "succeeded", result: "done", pushed: { commit: "commit-1" } })
		expect(fake.count("destroy")).toBe(0)
	})

	it("does not destroy the instance of a running run, whatever replaceInstance says", async () => {
		const { stub, fake } = await started()
		await edit(stub, (record) => {
			record.replaceInstance = true
		})

		expect((await stub.status()).state).toBe("running")
		expect(fake.count("destroy")).toBe(0)
		expect(fake.running).toBe(true)
	})
})
