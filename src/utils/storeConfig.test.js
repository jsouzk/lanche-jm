import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

import { isStoreConfigValid, normalizeStore } from "../config/store.js";
import { createOfficialPixPayload } from "./quoteState.js";
import {
  getAvailablePaymentOptions,
  getPaymentFeeDetails,
  getValidPaymentSelection,
} from "./paymentOptions.js";

const loadFixture = (name) => JSON.parse(
  readFileSync(new URL(`../../backend/orders/fixtures/${name}`, import.meta.url), "utf8"),
);
const stagingFixture = loadFixture("store.staging.json");
const makeApiStore = (fixture) => ({
  ...fixture.storeConfig,
  status: { isOpen: true, label: "Aberta", detail: "Horario de teste" },
  locaisEntrega: fixture.locaisEntrega.map((area, id) => ({ ...area, id, is_active: true })),
});

test("staging store config without Pix is valid and retains the authorized WhatsApp", () => {
  const staging = normalizeStore(makeApiStore(stagingFixture));
  assert.equal(isStoreConfigValid(staging), true);
  assert.equal(staging.whatsappNumber, "5592984525890");
  assert.equal(staging.pixAvailable, false);
  assert.equal(staging.pixKey, "");
  assert.equal(staging.pixReceiver, "");
  assert.equal(staging.pixCity, "");
});

test("Pix is hidden and a previously selected Pix payment is cleared when unavailable", () => {
  const options = getAvailablePaymentOptions(false);
  assert.deepEqual(options.map(({ value }) => value), ["dinheiro", "credito", "debito"]);
  assert.equal(getValidPaymentSelection("pix", false), "");
  assert.equal(getValidPaymentSelection("dinheiro", false), "dinheiro");
});

test("payment options display only the rate and fee returned by the official quote", () => {
  const creditOption = getAvailablePaymentOptions(true).find(({ value }) => value === "credito");
  const details = getPaymentFeeDetails("credito", {
    card_fee_rate_percent: "5.25",
    card_fee: "1.23",
  }).replaceAll("\u00a0", " ");

  assert.equal(creditOption.label, "Cartão de crédito");
  assert.ok(details.includes("5,25%"));
  assert.ok(details.includes("R$ 1,23"));
  assert.ok(!details.includes("4,98%"));
});

test("Pix QR payload is not generated for staging without Pix details", () => {
  const staging = normalizeStore(makeApiStore(stagingFixture));
  assert.equal(
    createOfficialPixPayload({ valid: true, total: "42.00" }, "pix", staging),
    "",
  );
});

test("production store with Pix keeps Pix available and generates its official quote payload", () => {
  const pixEnabledConfig = normalizeStore({
    ...makeApiStore(stagingFixture),
    pixKey: "demo-pix-key",
    pixReceiver: "TEST RECIPIENT",
    pixCity: "MANAUS",
  });
  assert.equal(isStoreConfigValid(pixEnabledConfig), true);
  assert.equal(pixEnabledConfig.pixAvailable, true);
  assert.ok(getAvailablePaymentOptions(pixEnabledConfig.pixAvailable).some(({ value }) => value === "pix"));
  assert.equal(getValidPaymentSelection("pix", pixEnabledConfig.pixAvailable), "pix");
  assert.notEqual(
    createOfficialPixPayload({ valid: true, total: "42.00" }, "pix", pixEnabledConfig),
    "",
  );
});

// Keep the staging fixture free of copied payment identity fields without printing their values.
test("staging fixture has no real Pix key or receiver copied from production", () => {
  for (const field of ["pixKey", "pixReceiver", "pixCity"]) {
    assert.equal(stagingFixture.storeConfig[field], "");
  }
});
