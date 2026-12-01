import { defineConfig } from "@playwright/test";
import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const dataDir = mkdtempSync(join(tmpdir(), "road-test-alert-e2e-"));
const feedFile = join(dataDir, "available-dates.json");
writeFileSync(feedFile, JSON.stringify({ rows: [
  { testCentre: "Barrie", testType: "G", availableDate: "2030-09-22" },
  { testCentre: "Barrie", testType: "G", availableDate: "2030-10-15" },
  { testCentre: "Orillia", testType: "G", availableDate: "2030-09-20" },
] }));

export default defineConfig({
  testDir: "./tests/e2e",
  fullyParallel: false,
  reporter: "list",
  use: { baseURL: "http://127.0.0.1:5187", browserName: "chromium", trace: "retain-on-failure" },
  webServer: {
    command: "node scripts/dev.js",
    url: "http://127.0.0.1:5187",
    reuseExistingServer: false,
    timeout: 45_000,
    env: {
      ROAD_TEST_API_HOST: "127.0.0.1",
      ROAD_TEST_API_PORT: "18766",
      ROAD_TEST_VITE_PORT: "5187",
      ROAD_TEST_DATA_DIR: dataDir,
      ROAD_TEST_FEED_FILE: feedFile,
      ROAD_TEST_SCAN_INTERVAL: "86400",
      EMAILJS_SERVICE_ID: "",
      EMAILJS_TEMPLATE_ID: "",
      EMAILJS_PUBLIC_KEY: "",
      EMAILJS_PRIVATE_KEY: "",
    },
  },
});
