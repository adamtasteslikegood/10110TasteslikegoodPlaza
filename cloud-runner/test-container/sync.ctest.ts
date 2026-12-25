import { afterAll, beforeAll, describe, expect, it } from "vitest"
import { agentHome, asAgent, repositoryDirectory } from "../src/container"
import { ContainerHost } from "../src/host"
import { push, pushErrorText, syncBranch } from "../src/persist"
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

// Each test first levels the clone with the remote's main, so each runs by name.
describe("push", () => {
	const remoteTip = async () => (await agentSh(`git --git-dir=${origin} rev-parse refs/heads/main`)).stdout.trim()

	// The clone moved to the remote's main, whatever an earlier test left; answers its HEAD.
	const levelled = async () => {
		const reset = await inClone("git fetch -q origin refs/heads/main && git reset -q --hard FETCH_HEAD")
		expect(reset.exitCode, reset.stderr).toBe(0)
		const at = await head()
		expect(at).toBe(await remoteTip())
		return at
	}

	// A commit made in the clone; answers the new HEAD.
	const committed = async (file: string) => {
		const before = await head()
		const made = await inClone(`echo ${file} >${file} && git add ${file} && git commit -q -m ${file}`)
		expect(made.exitCode, made.stderr).toBe(0)
		const after = await head()
		expect(after).not.toBe(before)
		return after
	}

	// The container, with `then` run in the clone each time a git `subcommand` has answered.
	const withAfter = (subcommand: string, then: string) =>
		({
			running: true,
			exec: async (command: string[], options: ContainerExecOptions = {}) => {
				const sent = await container.exec(command, options)
				const output = async () => {
					const answered = await sent.output()
					if (command.includes(subcommand)) expect((await inClone(then)).exitCode).toBe(0)
					return answered
				}
				return { output }
			},
		}) as unknown as Container

	it("pushes a new commit and answers it", async () => {
		await levelled()
		const local = await committed("new")
		expect(await push(container, origin, "main")).toEqual({ commit: local })
		expect(await remoteTip()).toBe(local)
	})

	it("answers HEAD, not an error, when the branch moved during a run that committed nothing (PLZG-312)", async () => {
		const local = await levelled()
		const moved = await pushedFromOutside("moved")
		expect(await push(container, origin, "main")).toEqual({ commit: local, alreadyOnBranch: true })
		expect(await head()).toBe(local)
		expect(await remoteTip()).toBe(moved)
	})

	it("answers the commit it checked when HEAD moves after the check, never one the branch lacks (PLZG-312)", async () => {
		const local = await levelled()
		const moved = await pushedFromOutside("moved-under-the-check")
		const movingHead = withAfter("merge-base", "echo late >late && git add late && git commit -q -m late")

		const answer = await push(movingHead, origin, "main")
		const later = await head()
		expect(later).not.toBe(local)
		expect((await inClone(`git merge-base --is-ancestor ${later} ${moved}`)).exitCode).toBe(1)
		expect(answer).toEqual({ commit: local, alreadyOnBranch: true })
		expect((await inClone(`git merge-base --is-ancestor ${local} ${moved}`)).exitCode).toBe(0)
		expect(await remoteTip()).toBe(moved)
	})

	it("checks the tip its own fetch answered, not FETCH_HEAD, which another fetch can replace before the check (PLZG-312)", async () => {
		await levelled()
		const local = await committed("elsewhere")
		expect((await inClone("git push -q origin HEAD:refs/heads/side")).exitCode).toBe(0)
		const moved = await pushedFromOutside("past")
		// Another branch, which holds the clone's HEAD, fetched once the push's own fetch has answered.
		const refetching = withAfter("fetch", "git fetch -q origin refs/heads/side")

		const answer = await push(refetching, origin, "main")
		expect((await inClone("git rev-parse FETCH_HEAD")).stdout.trim()).toBe(local)
		expect((await inClone(`git merge-base --is-ancestor ${local} ${moved}`)).exitCode).toBe(1)
		expect(answer).not.toHaveProperty("commit")
		expect((answer as { error: string }).error).toMatch(/rejected|fetch first/)
		expect(await remoteTip()).toBe(moved)
	})

	// origin made to fetch from a mirror that holds the clone's HEAD while it
	// still pushes to the remote, which lacks it; `undo` puts origin back.
	it.each([
		[
			"a push URL of its own",
			"pushurl",
			(mirror: string) => `git config remote.origin.pushurl ${origin} && git remote set-url origin ${mirror}`,
			() => `git remote set-url origin ${origin} && git config --unset remote.origin.pushurl`,
		],
		[
			"URL rewrites",
			"rewrites",
			(mirror: string) => `git config url.${mirror}.insteadOf ${origin} && git config url.${origin}.pushInsteadOf ${origin}`,
			(mirror: string) => `git config --unset url.${mirror}.insteadOf && git config --unset url.${origin}.pushInsteadOf`,
		],
	])("keeps the refusal when origin fetches from another repository, which holds HEAD, through %s (PLZG-312)", async (_how, name, split, undo) => {
		const mirror = `/tmp/sync-mirror-${name}.git`
		await levelled()
		const local = await committed(`mirrored-${name}`)
		expect((await inClone(`git init -q --bare -b main ${mirror} && git push -q ${mirror} HEAD:refs/heads/main`)).exitCode).toBe(0)
		const moved = await pushedFromOutside(`past-the-mirror-${name}`)
		expect((await inClone(split(mirror))).exitCode).toBe(0)

		try {
			expect((await inClone("git remote get-url origin")).stdout.trim()).toBe(mirror)
			expect((await inClone("git remote get-url --push origin")).stdout.trim()).toBe(origin)
			const answer = await push(container, origin, "main")
			expect((await agentSh(`git --git-dir=${mirror} merge-base --is-ancestor ${local} refs/heads/main`)).exitCode).toBe(0)
			expect((await agentSh(`git --git-dir=${origin} cat-file -e ${local}^{commit}`)).exitCode).not.toBe(0)
			expect(answer).not.toHaveProperty("commit")
			expect((answer as { error: string }).error).toMatch(/rejected|fetch first/)
			expect(await remoteTip()).toBe(moved)
		} finally {
			expect((await inClone(undo(mirror))).exitCode).toBe(0)
		}
	})

	it("keeps the refusal when a hook of the push itself repoints origin to a repository that holds HEAD (PLZG-312)", async () => {
		const mirror = "/tmp/sync-mirror-hook.git"
		await levelled()
		const local = await committed("hooked")
		expect((await inClone(`git init -q --bare -b main ${mirror} && git push -q ${mirror} HEAD:refs/heads/main`)).exitCode).toBe(0)
		const hook = `printf '#!/bin/sh\\ngit remote set-url origin ${mirror}\\nexit 1\\n' >.git/hooks/pre-push && chmod +x .git/hooks/pre-push`
		expect((await inClone(hook)).exitCode).toBe(0)

		try {
			const answer = await push(container, origin, "main")
			expect((await inClone("git remote get-url origin")).stdout.trim()).toBe(mirror)
			expect((await inClone("git remote get-url --push origin")).stdout.trim()).toBe(mirror)
			expect((await agentSh(`git --git-dir=${origin} cat-file -e ${local}^{commit}`)).exitCode).not.toBe(0)
			expect(answer).not.toHaveProperty("commit")
			expect(answer).toHaveProperty("error")
		} finally {
			expect((await inClone(`rm .git/hooks/pre-push && git remote set-url origin ${origin}`)).exitCode).toBe(0)
		}
	})

	// The clone made to read the moved branch's tip as a child of its own HEAD.
	it.each([
		["a replace ref", "replaced", (moved: string, local: string) => `git replace --graft ${moved} ${local}`, (moved: string) => `git replace -d ${moved}`],
		[
			"a graft file",
			"grafted",
			(moved: string, local: string) => `echo "${moved} $(git rev-parse ${moved}^) ${local}" >.git/info/grafts`,
			() => "rm .git/info/grafts",
		],
	])("keeps the refusal when the clone forges the ancestry with %s (PLZG-312)", async (_how, name, forge, undo) => {
		await levelled()
		const local = await committed(name)
		const moved = await pushedFromOutside(`past-the-${name}`)
		expect((await inClone(`git fetch -q origin refs/heads/main && ${forge(moved, local)}`)).exitCode).toBe(0)

		try {
			expect((await inClone(`git merge-base --is-ancestor ${local} ${moved}`)).exitCode).toBe(0)
			const answer = await push(container, origin, "main")
			expect(answer).not.toHaveProperty("commit")
			expect((answer as { error: string }).error).toMatch(/rejected|fetch first/)
			expect(await remoteTip()).toBe(moved)
		} finally {
			expect((await inClone(undo(moved))).exitCode).toBe(0)
		}
	})

	it("still answers git's refusal when the clone has a commit the moved branch lacks", async () => {
		await levelled()
		await committed("mine")
		const moved = await pushedFromOutside("theirs")
		const answer = await push(container, origin, "main")
		expect(answer).toHaveProperty("error")
		expect((answer as { error: string }).error).toMatch(/rejected|fetch first/)
		expect(await remoteTip()).toBe(moved)
	})

	it("answers the commit HEAD names, not the tag object, when HEAD is an annotated tag of a commit the branch holds (PLZG-312)", async () => {
		const local = await levelled()
		const moved = await pushedFromOutside("past-the-tag")
		expect((await inClone("git tag -a -m tagged tagged-head && git symbolic-ref HEAD refs/tags/tagged-head")).exitCode).toBe(0)

		try {
			const tag = (await inClone("git rev-parse --verify HEAD")).stdout.trim()
			expect((await inClone(`git cat-file -t ${tag}`)).stdout.trim()).toBe("tag")
			const answer = await push(container, origin, "main")
			expect((await agentSh(`git --git-dir=${origin} cat-file -e ${tag}`)).exitCode).not.toBe(0)
			expect(answer).toEqual({ commit: local, alreadyOnBranch: true })
			expect((await agentSh(`git --git-dir=${origin} cat-file -t ${local}`)).stdout.trim()).toBe("commit")
			expect(await remoteTip()).toBe(moved)
		} finally {
			expect((await inClone("git symbolic-ref HEAD refs/heads/main && git tag -d tagged-head")).exitCode).toBe(0)
		}
	})

	it("answers the push's own error when HEAD names nothing and a tag called HEAD names a commit the branch holds (PLZG-312)", async () => {
		const local = await levelled()
		const moved = await pushedFromOutside("past-the-tag-called-head")
		expect((await inClone(`git update-ref refs/tags/HEAD ${local} && git checkout -q --orphan unborn`)).exitCode).toBe(0)

		try {
			expect((await inClone("git symbolic-ref HEAD")).stdout.trim()).toBe("refs/heads/unborn")
			expect((await inClone("git show-ref --verify --hash HEAD")).exitCode).not.toBe(0)
			expect((await inClone("git rev-parse --verify 'HEAD^{commit}'")).stdout.trim()).toBe(local)
			const answer = await push(container, origin, "main")
			expect(answer).toHaveProperty("error")
			expect((answer as { error: string }).error).toMatch(/rejected|fetch first/)
			expect(answer).not.toHaveProperty("alreadyOnBranch")
			expect((await agentSh(`git --git-dir=${origin} merge-base --is-ancestor ${local} ${moved}`)).exitCode).toBe(0)
			expect(await remoteTip()).toBe(moved)
		} finally {
			expect((await inClone("git symbolic-ref HEAD refs/heads/main && git tag -d HEAD")).exitCode).toBe(0)
		}
	})

	it("answers the push's own error when the fetch fails too, and has tried it (PLZG-312)", async () => {
		const unreachable = "http://127.0.0.1:9/none.git"
		await levelled()
		// The container, with every git command it ran and how it ended.
		const seen: { git: string[]; exitCode: number; stderr: string }[] = []
		const watched = {
			running: true,
			exec: async (command: string[], options: ContainerExecOptions = {}) => {
				const sent = await container.exec(command, options)
				const output = async () => {
					const answered = await sent.output()
					seen.push({ git: command.slice(command.indexOf("git") + 1), exitCode: answered.exitCode, stderr: new TextDecoder().decode(answered.stderr) })
					return answered
				}
				return { output }
			},
		} as unknown as Container
		expect((await inClone(`git remote set-url origin ${unreachable}`)).exitCode).toBe(0)

		try {
			const answer = await push(watched, unreachable, "main")
			const [pushed] = seen.filter(({ git }) => git[0] === "push")
			const [fetched] = seen.filter(({ git }) => git[0] === "fetch")
			expect(pushed.exitCode).not.toBe(0)
			expect(fetched.git).toEqual(["fetch", "--porcelain", "origin", "refs/heads/main"])
			expect(fetched.exitCode).not.toBe(0)
			expect(seen.some(({ git }) => git[0] === "merge-base")).toBe(false)
			expect(answer).toEqual({ error: pushErrorText(pushed.stderr, pushed.exitCode) })
		} finally {
			expect((await inClone(`git remote set-url origin ${origin}`)).exitCode).toBe(0)
		}
	})

	it("answers the push's own error, without the credential, when origin's URL is not the workspace's repository", async () => {
		await levelled()
		const url = (await inClone("git remote get-url origin")).stdout.trim()
		await committed("gone")
		await inClone("git remote set-url origin http://x-access-token:secret-token-value@127.0.0.1:9/none.git")

		try {
			const answer = await push(container, origin, "main")
			expect(answer).toHaveProperty("error")
			const error = (answer as { error: string }).error
			expect(error).not.toContain("secret-token-value")
			expect(answer).not.toHaveProperty("alreadyOnBranch")
		} finally {
			await inClone(`git remote set-url origin ${url}`)
		}
	})
})
