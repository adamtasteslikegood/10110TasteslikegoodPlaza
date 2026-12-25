import { describe, expect, it } from "vitest"
import { imageLayout, layoutPath } from "../src/container"
import { abandonedPushError, abandonSnapshot, afterAbandon, afterPush, afterSnapshot, gitErrorText, MAX_SNAPSHOT_ATTEMPTS, push, pushErrorText, startFromImage, startFromSnapshot, within } from "../src/persist"

// Fixtures with userinfo are assembled from parts, so no line of this file looks like a
// credential in a URL to a secret scanner. Nothing here is a real credential.
const FAKE_TOKEN = ["not", "a", "real", "token"].join("-")
const withUserinfo = (user: string, secret: string) => "https://" + [user, secret].join(":") + "@" + "github.com/o/r"

describe("pushErrorText", () => {
	it("keeps the last 2000 characters", () => {
		const text = pushErrorText(`${"a".repeat(3000)}end`, 128)
		expect(text).toHaveLength(2000)
		expect(text.endsWith("end")).toBe(true)
	})
	it("strips a credential from a URL", () => {
		expect(pushErrorText(`fatal: unable to access '${withUserinfo("user", "tok")}/': 403`, 128)).toBe(
			"fatal: unable to access 'https://github.com/o/r/': 403",
		)
		expect(pushErrorText(withUserinfo("x-access-token", FAKE_TOKEN), 128)).not.toContain(FAKE_TOKEN)
	})
	it("strips before cutting, so no tail of a credential is left", () => {
		const text = pushErrorText(withUserinfo("user", "t".repeat(2500)), 128)
		expect(text).toBe("https://github.com/o/r")
	})
	it("leaves a plain URL and a later address alone", () => {
		const stderr = "remote: Permission to o/r denied. https://github.com/o/r contact a@b.c"
		expect(pushErrorText(stderr, 128)).toBe(stderr)
	})
	it("names the exit code when git wrote nothing", () => {
		expect(pushErrorText("", 128)).toBe("git push exited with 128")
	})
})

describe("gitErrorText", () => {
	it("names the command that exited when git wrote nothing", () => {
		expect(gitErrorText("", 128, "fetch")).toBe("git fetch exited with 128")
		expect(gitErrorText("", 1, "merge")).toBe("git merge exited with 1")
	})
	it("strips a credential as a push error does", () => {
		expect(gitErrorText(withUserinfo("x-access-token", FAKE_TOKEN), 128, "fetch")).not.toContain(FAKE_TOKEN)
	})
})

describe("afterPush", () => {
	it("stores the pushed commit, clears the push error and leaves the snapshot pending (Copilot C8)", () => {
		expect(afterPush(4, { commit: "abc" })).toEqual({
			fields: { pushed: { commit: "abc" }, pushError: undefined, persistPending: false, snapshotPending: true, snapshotAttempts: 0 },
			notice: { notice: "pushed", run: 4, commit: "abc" },
		})
	})
	it("a push the branch already held stores HEAD as pushed and says so in the notice (PLZG-312)", () => {
		expect(afterPush(6, { commit: "abc", alreadyOnBranch: true })).toEqual({
			fields: { pushed: { commit: "abc" }, pushError: undefined, persistPending: false, snapshotPending: true, snapshotAttempts: 0 },
			notice: { notice: "pushed", run: 6, commit: "abc", alreadyOnBranch: true },
		})
	})
	it("a refused push keeps the last pushed commit and still leaves the snapshot pending", () => {
		const after = afterPush(2, { error: "denied" })
		expect(after.fields).not.toHaveProperty("pushed")
		expect(after.fields).toMatchObject({ pushError: "denied", persistPending: false, snapshotPending: true })
		expect(after.notice).toEqual({ notice: "push failed", run: 2, error: "denied" })
	})
})

describe("afterSnapshot", () => {
	it("keeps a new snapshot and clears the retry and stale marks", () => {
		expect(afterSnapshot(4, { id: "s1", size: 10 }, 1)).toEqual({
			fields: { snapshot: "s1", snapshotPending: false, snapshotAttempts: undefined, snapshotStale: undefined },
			notice: { notice: "snapshot saved", run: 4, bytes: 10 },
		})
	})
	it("a failed snapshot drops the stored one, which is behind the pushed branch, and says why", () => {
		expect(afterSnapshot(3, { error: "not supported" }, 1)).toEqual({
			fields: { snapshot: undefined, snapshotPending: false, snapshotAttempts: undefined, snapshotStale: undefined },
			notice: { notice: "snapshot failed", run: 3, error: "not supported" },
		})
	})
	it("a timed-out snapshot stays pending until its third attempt (Copilot C8)", () => {
		expect(MAX_SNAPSHOT_ATTEMPTS).toBe(3)
		for (const attempt of [1, 2]) {
			expect(afterSnapshot(5, "timeout", attempt)).toEqual({
				fields: { snapshotPending: true },
				notice: { notice: "snapshot timed out", run: 5, attempt },
			})
		}
		expect(afterSnapshot(5, "timeout", 3)).toEqual({
			fields: { snapshot: undefined, snapshotPending: false, snapshotAttempts: undefined, snapshotStale: undefined },
			notice: { notice: "snapshot failed", run: 5, error: "The snapshot timed out 3 times" },
		})
	})
})

describe("abandonSnapshot", () => {
	it("drops a pending snapshot's stored predecessor, which is behind the pushed branch", () => {
		expect(abandonSnapshot(6, "why")).toEqual({
			fields: { snapshot: undefined, snapshotPending: false, snapshotAttempts: undefined, snapshotStale: undefined },
			notice: { notice: "snapshot failed", run: 6, error: "why" },
		})
	})
})

describe("afterAbandon", () => {
	it("clears the pending flag, records why nothing was pushed, and keeps the snapshot marked stale (Copilot C5)", () => {
		expect(afterAbandon(3)).toEqual({
			persistPending: false,
			pushError: abandonedPushError,
			snapshotStale: true,
			notice: { notice: "push failed", run: 3, error: abandonedPushError },
		})
	})
})

describe("within", () => {
	it("answers the work's value when it ends in time", async () => {
		expect(await within(Promise.resolve("done"), 50)).toBe("done")
	})
	it("answers timeout when the work is slower, without waiting for it", async () => {
		const slow = new Promise((resolve) => setTimeout(() => resolve("late"), 200))
		const started = Date.now()
		expect(await within(slow, 10)).toBe("timeout")
		expect(Date.now() - started).toBeLessThan(150)
	})
})

describe("startFromImage (Copilot C9)", () => {
	const bytes = (text: string) => new TextEncoder().encode(text)
	// A container whose first `failures` execs fail as on an instance still booting.
	const booting = (failures: number) => {
		const seen = { starts: 0, execs: 0, destroyed: false }
		const container = {
			images: { agent: "agent-image" },
			get running() {
				return seen.starts > 0 && !seen.destroyed
			},
			start: () => {
				seen.starts += 1
			},
			destroy: async () => {
				seen.destroyed = true
			},
			exec: async () => {
				seen.execs += 1
				if (seen.execs <= failures) throw new Error("container is not running")
				return { output: async () => ({ exitCode: 0, stdout: bytes(""), stderr: bytes("") }) }
			},
		} as unknown as Container
		return { container, seen }
	}

	it("returns once an exec on the new instance answers", async () => {
		const { container, seen } = booting(3)
		await startFromImage(container, { attempts: 10, delayMs: 1 })
		expect(seen).toEqual({ starts: 1, execs: 4, destroyed: false })
	})

	it("gives up after its attempts, destroys the instance and says why", async () => {
		const { container, seen } = booting(100)
		await expect(startFromImage(container, { attempts: 5, delayMs: 1 })).rejects.toThrow("The new instance did not answer after 5 attempts: container is not running")
		expect(seen).toEqual({ starts: 1, execs: 5, destroyed: true })
	})
})

// PLZG-311: a snapshot holds a whole root filesystem. One from an image with
// another layout (before the agent user: no mark at all) must not be restored.
describe("startFromSnapshot", () => {
	const bytes = (text: string) => new TextEncoder().encode(text)
	// A container restored from a snapshot whose layout mark reads `mark`.
	const restored = (mark: string | undefined) => {
		const seen = { started: [] as unknown[], destroyed: false, commands: [] as string[][] }
		const container = {
			get running() {
				return seen.started.length > 0 && !seen.destroyed
			},
			start: (options: unknown) => {
				seen.started.push(options)
			},
			destroy: async () => {
				seen.destroyed = true
			},
			exec: async (command: string[]) => {
				seen.commands.push(command)
				const readsMark = command.includes(layoutPath)
				const exitCode = readsMark && mark === undefined ? 1 : 0
				return { output: async () => ({ exitCode, stdout: bytes(readsMark ? `${mark}\n` : ".git\n"), stderr: bytes(readsMark ? "No such file" : "") }) }
			},
		} as unknown as Container
		return { container, seen }
	}

	it("keeps an instance whose layout mark is this image's and that holds the clone", async () => {
		const { container, seen } = restored(imageLayout)
		expect(await startFromSnapshot(container, "snap-1")).toBeUndefined()
		expect(seen.destroyed).toBe(false)
		expect(seen.started).toEqual([{ containerSnapshot: { id: "snap-1" }, instance: "standard-1", enableInternet: false }])
	})

	it.each([undefined, "1", ""])("destroys an instance whose layout mark is %j and says why", async (mark) => {
		const { container, seen } = restored(mark)
		expect(await startFromSnapshot(container, "snap-1")).toMatch(/layout/)
		expect(seen.destroyed).toBe(true)
		expect(seen.commands.some((command) => command.includes("git"))).toBe(false)
	})
})

// PLZG-312: what a refused push answers. The container tests
// (test-container/sync.ctest.ts) show the same with real git; here git's
// answers are scripted, so HEAD and FETCH_HEAD can move and a command can fail
// at a chosen step.
describe("push, when git refuses it (PLZG-312)", () => {
	const bytes = (text: string) => new TextEncoder().encode(text)
	const [first, later, tip, side, none] = ["a", "b", "c", "d", "0"].map((digit) => digit.repeat(40))
	// Ids of another width than the clone's: SHA-256's, and one that is neither.
	const [first50, tip50, tip64] = ["a".repeat(50), "c".repeat(50), "c".repeat(64)]
	const rejected = " ! [rejected]        HEAD -> main (fetch first)\nerror: failed to push some refs to "
	const refusal = `${rejected}'${withUserinfo("x-access-token", FAKE_TOKEN)}'`
	const refusalStored = `${rejected}'https://github.com/o/r'`

	type Answer = { exitCode: number; stdout?: string; stderr?: string }
	// tag: the annotated tag object HEAD names, when it names clone.head through one.
	type Clone = { head: string; fetchHead: string; tag?: string }

	// What each tip on the remote holds: main is at `tip`, which lacks `later`;
	// another branch is at `side`, which holds it. merge-base takes main's name too.
	const mainRef = "refs/remotes/origin/main"
	const holds: Record<string, string[]> = {
		[tip]: [first, first50, tip],
		[mainRef]: [first, tip],
		[side]: [first, later, side],
		[tip50]: [first],
		[tip64]: [first],
	}

	// The workspace's recorded repository, which is origin's one URL for fetch
	// and push alike; the same with a credential in it; and another repository's.
	const originUrl = "https://github.com/o/r"
	const credentialedUrl = withUserinfo("x-access-token", FAKE_TOKEN)
	const mirrorUrl = "/tmp/mirror.git"
	// What the two reads of origin's URLs write: fetch's and push's, as given.
	const rawUrls = (fetch: string, push: string) => ({
		remote: (args: string[]): Answer => ({ exitCode: 0, stdout: args.includes("--push") ? push : fetch }),
	})
	const urls = (fetch: string[], push: string[]) => rawUrls(fetch.map((url) => `${url}\n`).join(""), push.map((url) => `${url}\n`).join(""))

	// A clone whose push git refuses. HEAD is clone.head; origin has one URL; a
	// fetch of the branch answers `tip` as git's --porcelain does and leaves it
	// in FETCH_HEAD. show-ref answers the id HEAD names; rev-parse and merge-base
	// answer as git does, for the names or the commits they are given. `instead`
	// answers a subcommand itself, and `after` runs once one has answered.
	const refused = (head: string, instead: Record<string, (args: string[]) => Answer> = {}, after: Record<string, (clone: Clone) => void> = {}) => {
		const clone: Clone = { head, fetchHead: none }
		const sent: string[][] = []
		const env: Record<string, Record<string, string> | undefined> = {}
		const objectOf = (name: string) => (name === "HEAD" ? (clone.tag ?? clone.head) : name === "FETCH_HEAD" ? clone.fetchHead : name)
		const commitOf = (name: string) => (name === "HEAD^{commit}" || objectOf(name) === clone.tag ? clone.head : objectOf(name))
		const peeled = "^{commit}"
		const answers: Record<string, (args: string[]) => Answer> = {
			push: () => ({ exitCode: 1, stderr: refusal }),
			fetch: () => {
				clone.fetchHead = tip
				return { exitCode: 0, stdout: `* ${none} ${tip} FETCH_HEAD\n  ${first} ${tip} refs/remotes/origin/main\n` }
			},
			"show-ref": () => ({ exitCode: 0, stdout: `${objectOf("HEAD")}\n` }),
			"rev-parse": (args) => {
				const name = args.at(-1) ?? ""
				return { exitCode: 0, stdout: `${name.endsWith(peeled) ? commitOf(name.slice(0, -peeled.length)) : objectOf(name)}\n` }
			},
			...urls([originUrl], [originUrl]),
			"merge-base": (args) => ({ exitCode: (holds[commitOf(args[2])] ?? []).includes(commitOf(args[1])) ? 0 : 1 }),
		}
		const container = {
			running: true,
			exec: async (command: string[], options: { env?: Record<string, string> } = {}) => {
				const [subcommand, ...args] = command.slice(command.indexOf("git") + 1)
				sent.push([subcommand, ...args])
				env[subcommand] = options.env
				const { exitCode, stdout = "", stderr = "" } = (instead[subcommand] ?? answers[subcommand])(args)
				after[subcommand]?.(clone)
				return { output: async () => ({ exitCode, stdout: bytes(stdout), stderr: bytes(stderr) }) }
			},
		} as unknown as Container
		return { container, sent, clone, env }
	}

	const checked = (sent: string[][]) => sent.find(([subcommand]) => subcommand === "merge-base")

	it("answers the commit the branch holds, and says so", async () => {
		const { container } = refused(first)
		expect(await push(container, originUrl, "main")).toEqual({ commit: first, alreadyOnBranch: true })
	})

	it("answers the commit it checked, not the one HEAD names once it has moved after the check", async () => {
		const { container, clone } = refused(first, {}, { "merge-base": (c) => void (c.head = later) })
		expect(await push(container, originUrl, "main")).toEqual({ commit: first, alreadyOnBranch: true })
		expect(clone.head).toBe(later)
		expect(holds[tip]).not.toContain(later)
	})

	it("checks the commit HEAD named when it was read, not the name HEAD, which can move before the check", async () => {
		const { container, sent } = refused(later, {}, { fetch: (c) => void (c.head = first) })
		expect(await push(container, originUrl, "main")).toEqual({ error: refusalStored })
		expect(checked(sent)).toEqual(["merge-base", "--is-ancestor", later, tip])
	})

	it("checks the tip its own fetch answered, not FETCH_HEAD, which another fetch can replace before the check", async () => {
		const { container, sent, clone } = refused(later, {}, { fetch: (c) => void (c.fetchHead = side) })
		expect(await push(container, originUrl, "main")).toEqual({ error: refusalStored })
		expect(clone.fetchHead).toBe(side)
		expect(holds[side]).toContain(later)
		expect(checked(sent)).toEqual(["merge-base", "--is-ancestor", later, tip])
	})

	it("answers the commit HEAD names, not a tag object HEAD names it through", async () => {
		const { container, sent, clone, env } = refused(first)
		clone.tag = "e".repeat(40)
		expect(await push(container, originUrl, "main")).toEqual({ commit: first, alreadyOnBranch: true })
		expect(sent.find(([subcommand]) => subcommand === "show-ref")).toEqual(["show-ref", "--verify", "--hash", "HEAD"])
		expect(sent.find(([subcommand]) => subcommand === "rev-parse")).toEqual(["rev-parse", "--verify", `${clone.tag}^{commit}`])
		expect(env["rev-parse"]).toMatchObject({ GIT_NO_REPLACE_OBJECTS: "1", GIT_GRAFT_FILE: "/dev/null", HOME: "/home/agent" })
	})

	it("keeps the push's own error when HEAD names nothing and another ref called HEAD names a commit the branch holds", async () => {
		const unborn = {
			"show-ref": () => ({ exitCode: 128, stderr: "fatal: 'HEAD' - not a valid ref" }),
			"rev-parse": () => ({ exitCode: 0, stdout: `${first}\n` }),
		}
		const { container, sent } = refused(first, unborn)
		expect(holds[tip]).toContain(first)
		expect(await push(container, originUrl, "main")).toEqual({ error: refusalStored })
		expect(sent.map(([subcommand]) => subcommand)).not.toContain("rev-parse")
		expect(checked(sent)).toBeUndefined()
	})

	it("peels the id HEAD named when it was read, not the name HEAD, which a lookup can answer otherwise by then", async () => {
		const { container, sent } = refused(later, {}, { "show-ref": (c) => void (c.head = first) })
		expect(await push(container, originUrl, "main")).toEqual({ error: refusalStored })
		expect(sent.filter(([subcommand]) => subcommand === "rev-parse")).toEqual([["rev-parse", "--verify", `${later}^{commit}`]])
		expect(checked(sent)).toEqual(["merge-base", "--is-ancestor", later, tip])
	})

	it("keeps the push's own error when reading HEAD exactly throws", async () => {
		const timedOut = {
			"show-ref": (): Answer => {
				throw new Error("git show-ref timed out after 30 s")
			},
		}
		const { container } = refused(first, timedOut)
		expect(await push(container, originUrl, "main")).toEqual({ error: refusalStored })
	})

	it("keeps the push's own error, scrubbed, when HEAD cannot be resolved", async () => {
		const unresolved = { "rev-parse": () => ({ exitCode: 128, stdout: "HEAD\n", stderr: "fatal: ambiguous argument 'HEAD': unknown revision" }) }
		const { container } = refused(first, unresolved)
		const answer = await push(container, originUrl, "main")
		expect(answer).toEqual({ error: refusalStored })
		expect(JSON.stringify(answer)).not.toContain(FAKE_TOKEN)
	})

	it("keeps the push's own error when resolving HEAD throws", async () => {
		const timedOut = {
			"rev-parse": (): Answer => {
				throw new Error("git rev-parse timed out after 30 s")
			},
		}
		const { container } = refused(first, timedOut)
		expect(await push(container, originUrl, "main")).toEqual({ error: refusalStored })
	})

	it.each([
		["the fetch fails", { fetch: () => ({ exitCode: 128, stderr: "fatal: unable to access the remote" }) }],
		["the fetch names no tip of its own", { fetch: () => ({ exitCode: 0, stdout: `  ${first} ${tip} refs/remotes/origin/main\n` }) }],
		["the fetch names two tips", { fetch: () => ({ exitCode: 0, stdout: `* ${none} ${tip} FETCH_HEAD\n* ${none} ${side} FETCH_HEAD\n` }) }],
		["the fetch's tip is a name, not a commit id", { fetch: () => ({ exitCode: 0, stdout: `* ${none} ${mainRef} FETCH_HEAD\n` }) }],
		["the fetch's record has another flag and no old id", { fetch: () => ({ exitCode: 0, stdout: `? junk ${tip} FETCH_HEAD\n` }) }],
		["the fetch's record is not a new ref's", { fetch: () => ({ exitCode: 0, stdout: `= ${none} ${tip} FETCH_HEAD\n` }) }],
		["the fetch's record has an old id", { fetch: () => ({ exitCode: 0, stdout: `* ${first} ${tip} FETCH_HEAD\n` }) }],
		["the fetch's output has a line that is no record", { fetch: () => ({ exitCode: 0, stdout: `* ${none} ${tip} FETCH_HEAD\nFrom somewhere\n` }) }],
		["the fetch's output has a second, malformed FETCH_HEAD record", { fetch: () => ({ exitCode: 0, stdout: `* ${none} ${tip} FETCH_HEAD\n* ${none} FETCH_HEAD\n` }) }],
		["the fetch's ids are SHA-256's and HEAD's is not", { fetch: () => ({ exitCode: 0, stdout: `* ${"0".repeat(64)} ${tip64} FETCH_HEAD\n` }) }],
		["the fetch's ids are of no id's width", { fetch: () => ({ exitCode: 0, stdout: `* ${"0".repeat(50)} ${tip50} FETCH_HEAD\n` }) }],
		["HEAD's id is of no id's width", { "rev-parse": () => ({ exitCode: 0, stdout: `${first50}\n` }) }],
		["the exact read of HEAD fails", { "show-ref": () => ({ exitCode: 128, stderr: "fatal: 'HEAD' - not a valid ref" }) }],
		["the exact read of HEAD fails and still writes an id", { "show-ref": () => ({ exitCode: 1, stdout: `${first}\n` }) }],
		["the exact read of HEAD answers a name, not an id", { "show-ref": () => ({ exitCode: 0, stdout: "HEAD\n" }) }],
		["the exact read of HEAD answers an id and the ref's name", { "show-ref": () => ({ exitCode: 0, stdout: `${first} HEAD\n` }) }],
		["the exact read of HEAD answers two ids", { "show-ref": () => ({ exitCode: 0, stdout: `${first}\n${first}\n` }) }],
		["the exact read of HEAD answers an id of no id's width", { "show-ref": () => ({ exitCode: 0, stdout: `${first50}\n` }) }],
		["the exact read of HEAD answers nothing", { "show-ref": () => ({ exitCode: 0, stdout: "" }) }],
		["the branch lacks the commit", { "merge-base": () => ({ exitCode: 1 }) }],
		["the check itself fails", { "merge-base": () => ({ exitCode: 128, stderr: "fatal: Not a valid object name" }) }],
		["origin pushes to another repository than it fetches from", urls([mirrorUrl], [originUrl])],
		["origin fetches from another repository than it pushes to", urls([originUrl], [mirrorUrl])],
		["origin has a second push URL", urls([originUrl], [originUrl, mirrorUrl])],
		["origin has a second fetch URL", urls([originUrl, mirrorUrl], [originUrl, mirrorUrl])],
		["origin's fetch URL has a blank entry after it", rawUrls(`${originUrl}\n\n`, `${originUrl}\n`)],
		["origin's fetch URL has a blank entry before it", rawUrls(`\n${originUrl}\n`, `${originUrl}\n`)],
		["origin's push URL has a blank entry after it", rawUrls(`${originUrl}\n`, `${originUrl}\n\n`)],
		["origin's push URL has a blank entry before it", rawUrls(`${originUrl}\n`, `\n${originUrl}\n`)],
		["origin's one URL, for fetch and push alike, is another repository's than the workspace's", urls([mirrorUrl], [mirrorUrl])],
		["origin's one URL is the workspace's with a credential in it", urls([credentialedUrl], [credentialedUrl])],
		["origin has no URL", urls([], [])],
		["origin's URLs cannot be read", { remote: () => ({ exitCode: 2, stderr: "error: No such remote 'origin'" }) }],
	])("keeps the push's own error when %s", async (_why, instead) => {
		const { container } = refused(first, instead)
		expect(await push(container, originUrl, "main")).toEqual({ error: refusalStored })
	})

	it("keeps the push's own error when reading origin's URLs throws", async () => {
		const timedOut = {
			remote: (): Answer => {
				throw new Error("git remote timed out after 30 s")
			},
		}
		const { container } = refused(first, timedOut)
		expect(await push(container, originUrl, "main")).toEqual({ error: refusalStored })
	})

	it("fetches only once origin's one URL, for fetch and for push, is read as the workspace's repository", async () => {
		const { container, sent } = refused(first)
		const answer = await push(container, originUrl, "main")
		expect(answer).toEqual({ commit: first, alreadyOnBranch: true })
		expect(JSON.stringify(answer)).not.toContain(FAKE_TOKEN)
		const order = sent.map(([subcommand]) => subcommand)
		expect(order.indexOf("fetch")).toBeGreaterThan(order.lastIndexOf("remote"))
		expect(sent.filter(([subcommand]) => subcommand === "remote")).toEqual([
			["remote", "get-url", "--all", "origin"],
			["remote", "get-url", "--push", "--all", "origin"],
		])
	})

	it("reads the history as stored for the ancestry check: no replace ref, no graft file", async () => {
		const { container, env } = refused(first)
		expect(await push(container, originUrl, "main")).toEqual({ commit: first, alreadyOnBranch: true })
		expect(env["merge-base"]).toMatchObject({ GIT_NO_REPLACE_OBJECTS: "1", GIT_GRAFT_FILE: "/dev/null", HOME: "/home/agent" })
	})
})
