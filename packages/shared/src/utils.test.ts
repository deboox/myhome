import assert from "node:assert/strict";
import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import test from "node:test";
import { loadEnvFilePriority } from "./utils.js";

test(".env 비어 있지 않은 값 우선, 빈 값·볼트 키는 fallback 유지", () => {
  const dir = mkdtempSync(join(tmpdir(), "myhome-env-"));
  const envPath = join(dir, ".env");
  writeFileSync(
    envPath,
    [
      "EXAMPLE_TOKEN=from-dotenv",
      "EMPTY_TOKEN=",
      "GOOGLE_CLIENT_SECRET=from-dotenv",
      "CF_API_TOKEN=legacy-cf",
      "WIKI_SYNC_API_KEY=sync-key",
    ].join("\n")
  );
  const target: Record<string, string | undefined> = {
    EXAMPLE_TOKEN: "from-process",
    EMPTY_TOKEN: "keep-me",
    GOOGLE_CLIENT_SECRET: "from-vault",
  };
  const applied = loadEnvFilePriority(envPath, target);
  assert.equal(target.EXAMPLE_TOKEN, "from-dotenv");
  assert.equal(target.EMPTY_TOKEN, "keep-me");
  assert.equal(target.GOOGLE_CLIENT_SECRET, "from-vault");
  assert.equal(target.CLOUDFLARE_API_TOKEN, "legacy-cf");
  assert.equal(target.WIKI_API_TOKEN, "sync-key");
  assert.ok(applied.includes("EXAMPLE_TOKEN"));
  assert.ok(!applied.includes("GOOGLE_CLIENT_SECRET"));
});

test("Cloudflare 용도별 키 우선, 비어 있는 용도만 공통 키 fallback", () => {
  const dir = mkdtempSync(join(tmpdir(), "myhome-env-"));
  const envPath = join(dir, ".env");
  writeFileSync(
    envPath,
    ["CLOUDFLARE_PAGES_API_TOKEN=pages-only", "CLOUDFLARE_API_TOKEN=generic-fallback"].join("\n")
  );
  const target: Record<string, string | undefined> = {};
  loadEnvFilePriority(envPath, target);
  assert.equal(target.CLOUDFLARE_PAGES_API_TOKEN, "pages-only");
  assert.equal(target.CLOUDFLARE_DNS_API_TOKEN, "generic-fallback");
});
