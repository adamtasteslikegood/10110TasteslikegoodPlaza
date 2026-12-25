import type { Env } from "./types"

// The GitHub token for a repository ("https://github.com/OWNER/REPO" or a
// bare path "/OWNER/REPO"). GITHUB_TOKENS, a JSON object from "owner/repo" to a
// token, wins when set; its keys and the repository are compared in lower case,
// so "Owner/Repo" and "owner/repo" name the same entry. GITHUB_TOKENS absent or
// the zero-length string means stage 1: GITHUB_TOKEN, which may be "" (no
// credential, a public repository). Any other value is the map and there is no
// fallback: a repository it does not list (every repository for "{}", which
// logs nothing), a map that is not valid JSON or not a JSON object, two keys
// differing only in case with different tokens, and a value that is not a
// non-empty string all find no token (undefined). A map that cannot be read is
// logged by name and problem, never by value. The token is returned to the
// caller and goes nowhere else.
export function tokenFor(env: Pick<Env, "GITHUB_TOKEN" | "GITHUB_TOKENS">, repo: string): string | undefined {
	const raw = env.GITHUB_TOKENS

	if (raw === undefined || raw === "") {
		return env.GITHUB_TOKEN
	}

	let map: unknown

	try {
		map = JSON.parse(raw)
	} catch {
		// The parse error is not logged: its message can quote the secret.
		console.error("GITHUB_TOKENS is not valid JSON, so no repository has a token")
		return undefined
	}

	if (typeof map !== "object" || map === null || Array.isArray(map)) {
		console.error("GITHUB_TOKENS is not a JSON object, so no repository has a token")
		return undefined
	}

	let path = ""

	try {
		path = new URL(repo, "https://github.com").pathname
	} catch {
		return undefined
	}

	const key = path.replace(/^\/+/, "").toLowerCase()
	const tokens = Object.entries(map).filter(([name]) => name.toLowerCase() === key).map(([, token]) => token)

	if (new Set(tokens).size > 1) {
		console.error(`GITHUB_TOKENS lists ${key} more than once with different tokens, so it has none`)
		return undefined
	}

	const token = tokens[0]

	return typeof token === "string" && token !== "" ? token : undefined
}
