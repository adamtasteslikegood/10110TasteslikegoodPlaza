import { cloudflareTest } from "@cloudflare/vitest-plugin"
import { defineConfig } from "vitest/config"

// The container image is built only on deploy and the test runtime has no
// containers, so tests load wrangler.test.jsonc: the same Durable Object
// binding and vars as wrangler.jsonc, without the `containers` block.
export default defineConfig({
  plugins: [
    cloudflareTest({
      wrangler: { configPath: "./wrangler.test.jsonc" },
    }),
  ],
  // The 5 s default failed two tests on a stalled CI runner (PLZG-382), one
  // after 18.5 s, while the whole suite usually takes under 10 s. 30 s rides
  // out a slow runner and still fails a test that hangs.
  test: {
    testTimeout: 30_000,
  },
})
