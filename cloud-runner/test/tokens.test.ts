import { afterEach, describe, expect, it, vi } from "vitest"
import { tokenFor } from "../src/tokens"

describe("tokenFor", () => {
	const one = { GITHUB_TOKEN: "old", GITHUB_TOKENS: '{"owner/repo":"new"}' }

	afterEach(() => {
		vi.restoreAllMocks()
	})

	it("picks the token of the repository, whatever the case", () => {
		expect(tokenFor(one, "https://github.com/Owner/Repo")).toBe("new")
	})

	it("reads the map's keys whatever their case", () => {
		const mixed = { GITHUB_TOKEN: "old", GITHUB_TOKENS: '{"Owner/Repo":"new"}' }
		expect(tokenFor(mixed, "https://github.com/owner/repo")).toBe("new")
		expect(tokenFor(mixed, "https://github.com/OWNER/REPO")).toBe("new")
		expect(tokenFor(mixed, "/Owner/Repo")).toBe("new")
	})

	it("accepts keys differing only in case when they hold the same token", () => {
		expect(tokenFor({ GITHUB_TOKEN: "old", GITHUB_TOKENS: '{"Owner/Repo":"new","owner/repo":"new"}' }, "https://github.com/owner/repo")).toBe("new")
	})

	it("finds no token, and logs the repository but no token, when keys differing only in case disagree", () => {
		const log = vi.spyOn(console, "error").mockImplementation(() => {})
		const clash = { GITHUB_TOKEN: "old", GITHUB_TOKENS: '{"Owner/Repo":"first-secret","owner/repo":"second-secret","a/b":"other"}' }
		expect(tokenFor(clash, "https://github.com/owner/repo")).toBeUndefined()
		expect(log).toHaveBeenCalledTimes(1)
		const line = String(log.mock.calls[0]?.[0])
		expect(line).toContain("owner/repo")
		expect(line).not.toContain("first-secret")
		expect(line).not.toContain("second-secret")
		expect(tokenFor(clash, "https://github.com/a/b")).toBe("other")
	})

	it("has no fallback to GITHUB_TOKEN once the map is set", () => {
		expect(tokenFor(one, "https://github.com/owner/other")).toBeUndefined()
	})

	it("uses GITHUB_TOKEN when the map is unset or empty (stage 1)", () => {
		expect(tokenFor({ GITHUB_TOKEN: "old" }, "https://github.com/a/b")).toBe("old")
		expect(tokenFor({ GITHUB_TOKEN: "old", GITHUB_TOKENS: "" }, "https://github.com/a/b")).toBe("old")
	})

	it("returns the empty GITHUB_TOKEN as is: no credential, not a refusal", () => {
		expect(tokenFor({ GITHUB_TOKEN: "" }, "https://github.com/a/b")).toBe("")
	})

	it("finds no token when the map is not a JSON object", () => {
		vi.spyOn(console, "error").mockImplementation(() => {})
		expect(tokenFor({ GITHUB_TOKEN: "old", GITHUB_TOKENS: "not json" }, "https://github.com/a/b")).toBeUndefined()
		expect(tokenFor({ GITHUB_TOKEN: "old", GITHUB_TOKENS: '["a/b"]' }, "https://github.com/a/b")).toBeUndefined()
		expect(tokenFor({ GITHUB_TOKEN: "old", GITHUB_TOKENS: "null" }, "https://github.com/a/b")).toBeUndefined()
	})

	it("logs why a malformed map finds no token, never its value", () => {
		const log = vi.spyOn(console, "error").mockImplementation(() => {})
		expect(tokenFor({ GITHUB_TOKEN: "old", GITHUB_TOKENS: '{"a/b":"ghp_secretvalue",' }, "https://github.com/a/b")).toBeUndefined()
		expect(tokenFor({ GITHUB_TOKEN: "old", GITHUB_TOKENS: '["ghp_secretvalue"]' }, "https://github.com/a/b")).toBeUndefined()
		expect(log.mock.calls.map((call) => String(call[0]))).toEqual([
			"GITHUB_TOKENS is not valid JSON, so no repository has a token",
			"GITHUB_TOKENS is not a JSON object, so no repository has a token",
		])
		expect(log.mock.calls.flat().join(" ")).not.toContain("ghp_secretvalue")
	})

	it("logs nothing when it finds a token or the map does not list the repository", () => {
		const log = vi.spyOn(console, "error").mockImplementation(() => {})
		expect(tokenFor(one, "https://github.com/owner/repo")).toBe("new")
		expect(tokenFor(one, "https://github.com/owner/other")).toBeUndefined()
		expect(log).not.toHaveBeenCalled()
	})

	it("finds no token when the value is not a non-empty string", () => {
		expect(tokenFor({ GITHUB_TOKEN: "old", GITHUB_TOKENS: '{"a/b":7}' }, "https://github.com/a/b")).toBeUndefined()
		expect(tokenFor({ GITHUB_TOKEN: "old", GITHUB_TOKENS: '{"a/b":""}' }, "https://github.com/a/b")).toBeUndefined()
	})

	it("does not read inherited properties of the map", () => {
		expect(tokenFor({ GITHUB_TOKEN: "old", GITHUB_TOKENS: "{}" }, "https://github.com/constructor/x")).toBeUndefined()
		expect(tokenFor(one, "https://github.com/__proto__")).toBeUndefined()
	})
})
