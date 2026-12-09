import { afterAll, expect, mock, test } from "bun:test";
import { mkdtempSync, rmSync, truncateSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";

const uploads = [];
const signatures = [];
mock.module("@google-cloud/storage", () => ({
  Storage: class {
    bucket() {
      return {
        upload: async (_local, options) => { uploads.push(options); },
        file: (file) => ({
          getSignedUrl: async (options) => {
            signatures.push({ file, options });
            return ["https://storage.googleapis.com/test-bucket/clip?temporary-signature"];
          },
        }),
      };
    }
  },
}));

const { config } = await import("./config");
config.bucket = "test-bucket";
const { stageAvatarAudio, uploadDraft } = await import("./publish");
const dir = mkdtempSync(path.join(tmpdir(), "podclick-private-storage-"));
afterAll(() => rmSync(dir, { recursive: true, force: true }));

test("avatar clip is uploaded privately and gets a two-hour read-only V4 URL", async () => {
  const started = Date.now();
  const url = await stageAvatarAudio("2026-12-14", path.join(dir, "intro.mp3"));
  expect(uploads.at(-1)?.destination).toBe("drafts/2026-12-14/avatar/intro.mp3");
  expect(url).toContain("temporary-signature");
  expect(signatures).toHaveLength(1);
  const signed = signatures[0];
  expect(signed.file).toBe("drafts/2026-12-14/avatar/intro.mp3");
  expect(signed.options.version).toBe("v4");
  expect(signed.options.action).toBe("read");
  expect(signed.options.expires).toBeGreaterThanOrEqual(started + 2 * 60 * 60 * 1000);
  expect(signed.options.expires).toBeLessThanOrEqual(Date.now() + 2 * 60 * 60 * 1000);
});

test("draft upload returns storage paths without minting or exposing access URLs", async () => {
  writeFileSync(path.join(dir, "episode.mp3"), "private media");
  const before = signatures.length;
  const paths = await uploadDraft("2026-12-14", dir);
  expect(paths).toEqual(["gs://test-bucket/drafts/2026-12-14/episode.mp3"]);
  expect(signatures.length).toBe(before);
});

test("oversized drafts are rejected before any object upload", async () => {
  const video = path.join(dir, "episode.mp4");
  writeFileSync(video, "");
  truncateSync(video, 1024 * 1024 * 1024 + 1);
  const before = uploads.length;
  try {
    await expect(uploadDraft("2026-12-14", dir)).rejects.toThrow("1 GiB per-episode storage limit");
    expect(uploads.length).toBe(before);
  } finally {
    rmSync(video);
  }
});
