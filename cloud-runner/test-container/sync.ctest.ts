import { afterAll, beforeAll, describe, expect, it } from "vitest"
import { agentHome, asAgent, repositoryDirectory } from "../src/container"
import { ContainerHost } from "../src/host"
import { push, syncBranch } from "../src/persist"
import { containerOf, inBox, startBox, stopBox } from "./box"

// What a run starts from: the clone moved to the branch as it is on the remote,
// and how it ends: the clone's HEAD pushed back to it. The remote is a bare
// repository in the container, so no network is involved.

const origin = "/tmp/sync-origin.git"
const other = "/tmp/sync-other"

let box: string
let container: Container

const agentSh = (script: string) => inBox(box, asAgent(["env", `HOME=${agentHome}`, "/bin/sh", "-c", script]))
const inClone = (script: string) => agentSh(`cd ${repositoryDirectory} && ${script}`)
const head = async () => (await inClone("git rev-parse HEAD")).stdout.trim()

// A commit made in the other clone and pushed to the remote's main.
async function pushedFromOutside(file: string): Promise<string> {
	const made = await agentSh(
		`cd ${other} && git pull -q origin main && echo ${file} >${file} && git add ${file} && git -c user.name=other -c user.email=other@example.com commit -q -m ${file} && git push -q origin main && git rev-parse HEAD`,
	)
	expect(made.stderr).toBe("")
	return made.stdout.trim()
}

beforeAll(async () => {
	box = startBox()
	container = containerOf(box)
	const seeded = await agentSh(
		`git init -q --bare -b main ${origin} && git init -q -b main /tmp/sync-seed && cd /tmp/sync-seed && echo one >README && git add README && git -c user.name=seed -c user.email=seed@example.com commit -q -m one && git push -q ${origin} main && git clone -q ${origin} ${other}`,
	)
	expect(seeded.stderr).toBe("")
	expect(await new ContainerHost(container, () => ({}) as Fetcher).clone(origin, "main")).toBeUndefined()
})

afterAll(() => stopBox(box))

describe("syncBranch", () => {
	it("answers current when the remote has nothing new", async () => {
		const before = await head()
		expect(await syncBranch(container, "main")).toBe("current")
		expect(await head()).toBe(before)
	})

	it("fast-forwards to a commit pushed from outside, and keeps an uncommitted file", async () => {
		await inClone("echo mine >uncommitted.txt")
		const pushed = await pushedFromOutside("two")
		expect(await syncBranch(container, "main")).toBe("fast-forwarded")
		expect(await head()).toBe(pushed)
		expect((await inClone("cat uncommitted.txt two")).stdout).toBe("mine\ntwo\n")
		await inClone("rm uncommitted.txt")
	})

	it("answers current, and keeps the commit, when the clone is ahead of the remote", async () => {
		await inClone("echo ahead >ahead && git add ahead && git commit -q -m ahead")
		const local = await head()
		expect(await syncBranch(container, "main")).toBe("current")
		expect(await head()).toBe(local)
		await inClone("git push -q origin HEAD:refs/heads/main")
	})

	it("answers diverged, and leaves HEAD, with a commit on each side", async () => {
		await inClone("echo local >local && git add local && git commit -q -m local")
		const local = await head()
		await pushedFromOutside("remote")
		expect(await syncBranch(container, "main")).toEqual({ diverged: true, reason: "The clone and the branch on GitHub each have a commit the other lacks" })
		expect(await head()).toBe(local)
		await inClone("git reset -q --hard HEAD~1 && git merge -q --ff-only FETCH_HEAD")
	})

	it("answers diverged with git's reason, and the file still there, when an uncommitted file is in the way", async () => {
		const before = await head()
		await pushedFromOutside("clash")
		await inClone("echo mine >clash")
		const answer = await syncBranch(container, "main")
		expect(answer).toMatchObject({ diverged: true })
		const reason = (answer as { reason: string }).reason
		expect(reason).toMatch(/^The clone could not be fast-forwarded to the branch on GitHub: /)
		expect(reason).toMatch(/would be overwritten by merge/)
		expect(reason).toContain("clash")
		expect(await head()).toBe(before)
		expect((await inClone("cat clash")).stdout).toBe("mine\n")
		await inClone("rm clash")
	})

	it("answers an error when the branch cannot be fetched", async () => {
		const answer = await syncBranch(container, "no-such-branch")
		expect(answer).toHaveProperty("error")
		expect((answer as { error: string }).error).not.toBe("")
	})

	it("answers an error with no credential in it when the remote's URL carries one", async () => {
		const url = (await inClone("git remote get-url origin")).stdout.trim()
		await inClone("git remote set-url origin http://x-access-token:secret-token-value@127.0.0.1:9/none.git")

		try {
			const answer = await syncBranch(container, "main")
			expect(answer).toHaveProperty("error")
			const error = (answer as { error: string }).error
			expect(error).not.toBe("")
			expect(error).not.toContain("secret-token-value")
			expect(error).not.toMatch(/:\/\/[^\s@]*@/)
		} finally {
			await inClone(`git remote set-url origin ${url}`)
		}
	})

	// Last: the tag named like the branch would make the other clone's pull and push ambiguous.
	it("fetches the branch, not a tag of the same name", async () => {
		const before = await head()
		const pushed = await pushedFromOutside("tagged")
		const tagged = await agentSh(`git --git-dir=${origin} tag main ${before}`)
		expect(tagged.exitCode).toBe(0)

		try {
			expect(await syncBranch(container, "main")).toBe("fast-forwarded")
			expect(await head()).toBe(pushed)
		} finally {
			await agentSh(`git --git-dir=${origin} tag -d main; cd ${repositoryDirectory} && git tag -d main; cd ${other} && git tag -d main; true`)
		}
	})
})

// After syncBranch: the tests above leave the clone at the remote's tip.
describe("push", () => {
	const remoteTip = async () => (await agentSh(`git --git-dir=${origin} rev-parse refs/heads/main`)).stdout.trim()

	it("pushes a new commit and answers it", async () => {
		expect(await syncBranch(container, "main")).not.toHaveProperty("error")
		await inClone("echo new >new && git add new && git commit -q -m new")
		const local = await head()
		expect(await push(container, "main")).toEqual({ commit: local })
		expect(await remoteTip()).toBe(local)
	})

	it("answers HEAD, not an error, when the branch moved during a run that committed nothing (PLZG-312)", async () => {
		const local = await head()
		const moved = await pushedFromOutside("moved")
		expect(await push(container, "main")).toEqual({ commit: local, alreadyOnBranch: true })
		expect(await head()).toBe(local)
		expect(await remoteTip()).toBe(moved)
	})

	it("answers the commit it checked when HEAD moves after the check, never one the branch lacks (PLZG-312)", async () => {
		const local = await head()
		// The container, with a commit made in the clone once the check has answered.
		const movingHead = {
			running: true,
			exec: async (command: string[], options: ContainerExecOptions = {}) => {
				const sent = await container.exec(command, options)
				const output = async () => {
					const answered = await sent.output()
					if (command.includes("merge-base")) await inClone("echo late >late && git add late && git commit -q -m late")
					return answered
				}
				return { output }
			},
		} as unknown as Container

		try {
			const answer = await push(movingHead, "main")
			const later = await head()
			expect(later).not.toBe(local)
			expect((await inClone(`git merge-base --is-ancestor ${later} FETCH_HEAD`)).exitCode).toBe(1)
			expect(answer).toEqual({ commit: local, alreadyOnBranch: true })
			expect((await inClone(`git merge-base --is-ancestor ${local} FETCH_HEAD`)).exitCode).toBe(0)
		} finally {
			await inClone(`git reset -q --hard ${local}`)
		}
	})

	it("still answers git's refusal when the clone has a commit the moved branch lacks", async () => {
		expect(await syncBranch(container, "main")).toBe("fast-forwarded")
		await inClone("echo mine >mine && git add mine && git commit -q -m mine")
		const moved = await pushedFromOutside("theirs")
		const answer = await push(container, "main")
		expect(answer).toHaveProperty("error")
		expect((answer as { error: string }).error).toMatch(/rejected|fetch first/)
		expect(await remoteTip()).toBe(moved)
		await inClone("git reset -q --hard HEAD~1 && git merge -q --ff-only FETCH_HEAD")
	})

	it("answers the push's own error when the branch cannot be fetched either", async () => {
		const url = (await inClone("git remote get-url origin")).stdout.trim()
		await inClone("echo gone >gone && git add gone && git commit -q -m gone")
		await inClone("git remote set-url origin http://x-access-token:secret-token-value@127.0.0.1:9/none.git")

		try {
			const answer = await push(container, "main")
			expect(answer).toHaveProperty("error")
			const error = (answer as { error: string }).error
			expect(error).not.toContain("secret-token-value")
			expect(answer).not.toHaveProperty("alreadyOnBranch")
		} finally {
			await inClone(`git remote set-url origin ${url} && git reset -q --hard HEAD~1`)
		}
	})
})
