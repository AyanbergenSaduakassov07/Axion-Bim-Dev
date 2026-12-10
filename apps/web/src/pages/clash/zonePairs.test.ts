import assert from "node:assert/strict";
import { test } from "node:test";
import { buildZoneRun, zoneSettingsKey } from "./zonePairs.ts";

test("builds directed pairs and only sends globs for checked rows with overrides", () => {
  assert.deepEqual(buildZoneRun(8, [2, 3, 4, 5, 8], { 2: " Plant*, Service? ", 3: " , ", 7: "Stale*", 8: "Self*" }, "Base*, Hall?"), {
    mode: "zones",
    model_pairs: [[8, 2], [8, 3], [8, 8]], // the zone model may also hold the elements
    zone_names: ["Base*", "Hall?"],
    pair_settings: [
      { a_model_id: 8, b_model_id: 2, tolerance_m: 0.01, zone_names: ["Plant*", "Service?"] },
      { a_model_id: 8, b_model_id: 8, tolerance_m: 0.01, zone_names: ["Self*"] },
    ],
  });
  assert.deepEqual(buildZoneRun(8, [2], { 2: "" }, ""), {
    mode: "zones", model_pairs: [[8, 2]], zone_names: null,
  });
  assert.equal(buildZoneRun(8, [2], {}, "Plant*"), undefined);
});

test("zone comparison settings recognize different globs and pair directions", () => {
  const run = buildZoneRun(8, [2, 3], { 2: "Plant* Hall?", 3: "" }, "Base*")!;
  const reordered = buildZoneRun(8, [3, 2], { 2: "Hall? Plant*", 3: "" }, "Base*")!;
  assert.equal(zoneSettingsKey(run), zoneSettingsKey(reordered));
  assert.notEqual(zoneSettingsKey(run), zoneSettingsKey({ ...run, zone_names: ["Different*"] }));
  assert.notEqual(zoneSettingsKey(run), zoneSettingsKey({ ...run, model_pairs: [[2, 8], [8, 3]] }));
  assert.notEqual(zoneSettingsKey(run), zoneSettingsKey(buildZoneRun(8, [2, 3], { 2: "Other*", 3: "" }, "Base*")!));
});
