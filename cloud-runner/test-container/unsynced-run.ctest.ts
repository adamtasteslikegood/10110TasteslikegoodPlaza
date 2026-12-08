import { afterAll, beforeAll, describe, expect, it } from "vitest"
import worker from "../src/index"
import { agentHome, asAgent, repositoryDirectory } from "../src/container"
import { ContainerHost, type Host } from "../src/host"
import type { Saved } from "../src/persist"
import type { Env, Event, Status } from "../src/types"
import { Workspace } from "../src/workspace"
import { containerOf, inBox, startBox, stopBox, until } from "./box"
import { memoryState } from "./workers-stub"

// The way out of a 412 (PLZG-317, PLZG-331), through the Worker's routes and a
// real Workspace whose host is a container. A clone with a commit on each side
// fails the sync, so a start answers 412; a start with sync: false launches the
// agent on the clone as it is, and the run ends with the same push as any
// other. The agent is a shell script standing in for Claude Code, started by
// the runner's own launcher, as the agent, with the env a run gets. The remote
// is a bare repository in the container, so no network is involved.

const origin = "/tmp/unsynced-origin.git"
const other = "/tmp/unsynced-other"
const secret = "container-test"
const resultLine = (text: string) => `echo '{"type":"result","is_error":false,"result":"${text}"}'`

// The container host, less what needs the platform: the egress intercepts and
// the idle timeout are not set, and there are no snapshots. It runs the
// stand-in in place of the argv a run asks for, and keeps that argv.
class StandInHost extends ContainerHost {
	agent = resultLine("nothing")
	launched: string[][] = []

	override setPolicy(): Promise<void> {
		return Promise.resolve()
	}

	override setInactivityTimeout(): Promise<void> {
		return Promise.resolve()
	}

	override snapshot(): Promise<Saved> {
		return Promise.resolve({ error: "No snapshots in the container test" })
	}

	override startTask(argv: string[], env: Record<string, string>): Promise<void> {
		this.launched.push(argv)
		return super.startTask(["/bin/sh", "-c", this.agent], env)
	}
}

let box: string
let host: StandInHost
let env: Env

const agentSh = (script: string) => inBox(box, asAgent(["env", `HOME=${agentHome}`, "/bin/sh", "-c", script]))
const inClone = (script: string) => agentSh(`cd ${repositoryDirectory} && ${script}`)
const head = async () => (await inClone("git rev-parse HEAD")).stdout.trim()
const remoteMain = async () => (await agentSh(`git --git-dir=${origin} rev-parse main`)).stdout.trim()

function call(method: string, path: string, body?: unknown): Promise<Response> {
	const headers = { authorization: `Bearer ${secret}`, "content-type": "application/json" }
	return worker.fetch(new Request(`https://runner.test/workspaces/unsynced${path}`, { method, headers, body: body === undefined ? undefined : JSON.stringify(body) }), env)
}

const status = async () => (await (await call("GET", "")).json()) as Status
const notices = async (run: number) =>
	((await (await call("GET", "/events")).json()) as { events: Event[] }).events.filter((e) => e.type === "runner" && e.run === run).map((e) => e.payload as { notice: string })

// The status once the run has ended; its push is done by then.
async function ended(): Promise<Status> {
	let last = await status()
	await until(async () => (last = await status()).state !== "running")
	return last
}

// A commit in the clone and another pushed to the remote's main from outside:
// the clone the 412 is about.
async function diverge(name: string): Promise<{ local: string; remote: string }> {
	expect((await inClone(`echo ${name} >local-${name} && git add local-${name} && git commit -q -m local-${name}`)).exitCode).toBe(0)
	const local = await head()
	const made = await agentSh(
		`cd ${other} && git pull -q origin main && echo ${name} >remote-${name} && git add remote-${name} && git -c user.name=other -c user.email=other@example.com commit -q -m remote-${name} && git push -q origin main && git rev-parse HEAD`,
	)
	expect(made.stderr).toBe("")
	return { local, remote: made.stdout.trim() }
}

// A start that is refused with a 412 and launches nothing, then the same start
// with sync: false, accepted.
async function refusedThenUnsynced(): Promise<number> {
	const launched = host.launched.length
	const refused = await call("POST", "/runs", { prompt: "Rebase onto the branch", maxTurns: 5 })
	expect(refused.status).toBe(412)
	expect(host.launched).toHaveLength(launched)

	const accepted = await call("POST", "/runs", { prompt: "Rebase onto the branch", maxTurns: 5, sync: false })
	expect(accepted.status).toBe(202)
	const { run } = (await accepted.json()) as { run: number }
	expect(host.launched).toHaveLength(launched + 1)
	expect(await notices(run)).toContainEqual({ notice: "run started", run, sync: false })
	return run
}

beforeAll(async () => {
	box = startBox()
	const seeded = await agentSh(
		`git init -q --bare -b main ${origin} && git init -q -b main /tmp/unsynced-seed && cd /tmp/unsynced-seed && echo one >README && git add README && git -c user.name=seed -c user.email=seed@example.com commit -q -m one && git push -q ${origin} main && git clone -q ${origin} ${other}`,
	)
	expect(seeded.stderr).toBe("")

	host = new StandInHost(containerOf(box), () => ({}) as Fetcher)
	const workspace = new Workspace(memoryState(), {} as Env)
	Object.assign(workspace as unknown as { sandbox: Host }, { sandbox: host })
	env = {
		WORKSPACE: { getByName: () => workspace },
		RUNNER_CALLER_SECRET: secret,
		MODEL: "stand-in",
		AI_GATEWAY_ACCOUNT_ID: "account",
		AI_GATEWAY_ID: "gateway",
	} as unknown as Env
	Object.assign(workspace as unknown as { env: Env }, { env })

	// PUT accepts only GitHub repositories, so the workspace is created directly.
	expect(await workspace.create(`file://${origin}`, "main", [])).toMatchObject({ status: { state: "idle" } })
})

afterAll(() => stopBox(box))

describe("a run started with sync: false on a clone that answers 412", () => {
	it("pushes once the agent rebases the clone onto the branch", async () => {
		const { local, remote } = await diverge("rebased")
		host.agent = `git fetch -q origin refs/heads/main && git rebase -q FETCH_HEAD && ${resultLine("rebased")}`

		const run = await refusedThenUnsynced()
		const after = await ended()

		expect(await head()).not.toBe(local)
		expect((await inClone(`git merge-base --is-ancestor ${remote} HEAD`)).exitCode).toBe(0)
		expect(after).toMatchObject({ state: "succeeded", result: "rebased", pushed: { commit: await head() } })
		expect(after.pushError).toBeUndefined()
		expect(await remoteMain()).toBe(await head())
		expect((await agentSh(`git --git-dir=${origin} show main:local-rebased main:remote-rebased`)).stdout).toBe("rebased\nrebased\n")
		expect(await notices(run)).toContainEqual({ notice: "pushed", run, commit: await head() })
	})

	it("ends in a push error, and leaves the branch, when the agent leaves the clone diverged", async () => {
		const before = await status()
		const { local, remote } = await diverge("left")
		host.agent = resultLine("left as is")

		const run = await refusedThenUnsynced()
		const after = await ended()

		expect(await head()).toBe(local)
		expect(await remoteMain()).toBe(remote)
		expect(after).toMatchObject({ state: "succeeded", result: "left as is", pushed: before.pushed })
		expect(after.pushError).toMatch(/rejected/)
		expect(await notices(run)).toContainEqual({ notice: "push failed", run, error: after.pushError })
	})
})
