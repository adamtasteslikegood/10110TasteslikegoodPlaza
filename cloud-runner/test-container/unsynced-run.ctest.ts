import { afterAll, beforeAll, describe, expect, it } from "vitest"
import { agentHome, asAgent, repositoryDirectory } from "../src/container"
import { ContainerHost } from "../src/host"
import { afterPush, gitEnv, push, syncBranch } from "../src/persist"
import { containerOf, inBox, startBox, stopBox, until } from "./box"

// The way out of a 412 (PLZG-317, PLZG-331): a clone with a commit on each side
// fails the sync, so a start answers 412. A start with sync: false skips the
// sync and launches the agent on the clone as it is; the run then ends with the
// same push as any other. Here the agent is a task started by the runner's own
// launcher, as the agent, with the env a run gets. The Workspace's choice to
// skip the sync and its 412 are unit-tested (test/workspace.test.ts); this
// drives what that run does to a real clone. The remote is a bare repository in
// the container, so no network is involved.

const origin = "/tmp/unsynced-origin.git"
const other = "/tmp/unsynced-other"

let box: string
let container: Container
let host: ContainerHost

const agentSh = (script: string) => inBox(box, asAgent(["env", `HOME=${agentHome}`, "/bin/sh", "-c", script]))
const inClone = (script: string) => agentSh(`cd ${repositoryDirectory} && ${script}`)
const head = async () => (await inClone("git rev-parse HEAD")).stdout.trim()
const remoteMain = async () => (await agentSh(`git --git-dir=${origin} rev-parse main`)).stdout.trim()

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

// Runs script in the clone as a run's task would, and answers its exit code.
async function runAgent(script: string): Promise<number> {
	await host.resetTask()
	await host.startTask(["/bin/sh", "-c", script], gitEnv)
	let code: number | undefined
	await until(async () => (code = await host.exitCode()) !== undefined)
	return code as number
}

beforeAll(async () => {
	box = startBox()
	container = containerOf(box)
	host = new ContainerHost(container, () => ({}) as Fetcher)
	const seeded = await agentSh(
		`git init -q --bare -b main ${origin} && git init -q -b main /tmp/unsynced-seed && cd /tmp/unsynced-seed && echo one >README && git add README && git -c user.name=seed -c user.email=seed@example.com commit -q -m one && git push -q ${origin} main && git clone -q ${origin} ${other}`,
	)
	expect(seeded.stderr).toBe("")
	expect(await host.clone(origin, "main")).toBeUndefined()
})

afterAll(() => stopBox(box))

describe("a run started with sync: false on a diverged clone", () => {
	it("pushes once the agent rebases the clone onto the branch", async () => {
		const { local, remote } = await diverge("rebased")
		expect(await syncBranch(container, "main")).toMatchObject({ diverged: true })
		expect(await head()).toBe(local)

		const code = await runAgent("git fetch -q origin refs/heads/main && git rebase -q FETCH_HEAD")
		expect(code, await host.stderrTail()).toBe(0)
		expect((await inClone(`git merge-base --is-ancestor ${remote} HEAD`)).exitCode).toBe(0)

		const pushed = await push(container, "main")
		expect(pushed).toEqual({ commit: await head() })
		expect(await remoteMain()).toBe(await head())
		expect((await agentSh(`git --git-dir=${origin} show main:local-rebased main:remote-rebased`)).stdout).toBe("rebased\nrebased\n")
		expect(afterPush(1, pushed)).toMatchObject({ fields: { pushError: undefined }, notice: { notice: "pushed" } })
		expect(await syncBranch(container, "main")).toBe("current")
	})

	it("ends in a push error, and leaves the branch, when the agent leaves the clone diverged", async () => {
		const { local, remote } = await diverge("left")
		expect(await syncBranch(container, "main")).toMatchObject({ diverged: true })

		expect(await runAgent("git status --short")).toBe(0)
		expect(await head()).toBe(local)

		const pushed = await push(container, "main")
		expect(pushed).toHaveProperty("error")
		const error = (pushed as { error: string }).error
		expect(error).toMatch(/rejected/)
		expect(await remoteMain()).toBe(remote)
		expect(afterPush(2, pushed)).toMatchObject({ fields: { pushError: error }, notice: { notice: "push failed", error } })
	})
})
