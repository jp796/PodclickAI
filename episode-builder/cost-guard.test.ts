import { test } from "node:test";
import assert from "node:assert/strict";
import { assertAudioBudget, enforceCloudBudget, MAX_AUDIO_CHARACTERS, MAX_BUCKET_BYTES, mountainDay, type BudgetStore } from "./cost-guard";

function fakeStore(sizes: unknown[] = ["1024"]): BudgetStore & { claims: Set<string> } {
  const claims = new Set<string>();
  return {
    claims,
    async objectSizes() { return sizes; },
    async claim(name) { if (claims.has(name)) return false; claims.add(name); return true; },
  };
}

const now = new Date("2026-12-10T02:00:00Z");
test("third generation attempt is denied across separate stage/episode invocations", async () => {
  const store = fakeStore();
  assert.equal((await enforceCloudBudget(store, "all", now)).attempt, 1);
  assert.equal((await enforceCloudBudget(store, "audio", now)).attempt, 2);
  await assert.rejects(enforceCloudBudget(store, "research", now), /2 attempts already claimed/);
  assert.equal(store.claims.size, 2);
  assert.equal((await enforceCloudBudget(store, "all", new Date("2026-12-11T02:00:00Z"))).attempt, 1);
});

test("atomic competing claims permit only two callers", async () => {
  const store = fakeStore();
  const results = await Promise.allSettled(Array.from({ length: 8 }, () => enforceCloudBudget(store, "all", now)));
  assert.equal(results.filter((r) => r.status === "fulfilled").length, 2);
});

test("storage at or over cap is denied before claiming generation", async () => {
  for (const sizes of [[MAX_BUCKET_BYTES], [MAX_BUCKET_BYTES - 1, "2"]]) {
    const store = fakeStore(sizes);
    await assert.rejects(enforceCloudBudget(store, "all", now), /Storage budget reached/);
    assert.equal(store.claims.size, 0);
  }
});

test("provider listing failures do not count as an empty safe bucket", async () => {
  const store = fakeStore();
  store.objectSizes = async () => { throw new Error("permission denied"); };
  await assert.rejects(enforceCloudBudget(store, "all", now), /permission denied/);
  assert.equal(store.claims.size, 0);
});

test("unknown size metadata and claim errors deny generation", async () => {
  for (const value of [undefined, null, "NaN", "", -1, NaN, Infinity]) {
    await assert.rejects(enforceCloudBudget(fakeStore([value]), "all", now), /invalid object size/);
  }
  const store = fakeStore();
  store.claim = async () => { throw new Error("storage unavailable"); };
  await assert.rejects(enforceCloudBudget(store, "all", now), /storage unavailable/);
});

test("publishing does not claim generation but still checks storage", async () => {
  const store = fakeStore();
  assert.equal((await enforceCloudBudget(store, "publish", now)).attempt, null);
  assert.equal(store.claims.size, 0);
  await assert.rejects(enforceCloudBudget(fakeStore([MAX_BUCKET_BYTES]), "publish", now), /Storage budget reached/);
});

test("daily budget resets on Mountain midnight, including daylight time", () => {
  assert.equal(mountainDay(now), "2026-12-09");
  assert.equal(mountainDay(new Date("2026-12-10T06:59:59Z")), "2026-12-09");
  assert.equal(mountainDay(new Date("2026-12-10T07:00:00Z")), "2026-12-10");
  assert.equal(mountainDay(new Date("2027-06-10T05:59:59Z")), "2027-06-09");
  assert.equal(mountainDay(new Date("2027-06-10T06:00:00Z")), "2027-06-10");
});

function script(text = "One line.") {
  return {
    title: "Test", description: "Test", show_notes_markdown: "Test", sources: [],
    segments: ["cold_open", "headlines", "main_event", "do_this_today", "sign_off"].map((id) => ({
      id, lines: [{ speaker: "HOST", text, source_ref: -1, lower_third: "" }],
    })),
  };
}

test("oversize audio is rejected before voice rendering", () => {
  const s = script();
  s.segments[0].lines[0].text = "x".repeat(MAX_AUDIO_CHARACTERS);
  assert.throws(() => assertAudioBudget(s), /Audio budget exceeded/);
  const valid = script("x".repeat(MAX_AUDIO_CHARACTERS / 5));
  assert.doesNotThrow(() => assertAudioBudget(valid));
});

test("malformed script shapes are rejected instead of reaching a provider", () => {
  for (const bad of [null, {}, { ...script(), segments: [] }, { ...script(), sources: null }]) {
    assert.throws(() => assertAudioBudget(bad), /Malformed audio script/);
  }
  const bad = script();
  bad.segments[1].lines[0].speaker = "UNKNOWN";
  assert.throws(() => assertAudioBudget(bad), /Malformed audio script/);
  const duplicate = script();
  duplicate.segments[1].id = "cold_open";
  assert.throws(() => assertAudioBudget(duplicate), /Malformed audio script/);
  assert.doesNotThrow(() => assertAudioBudget(script()));
});
