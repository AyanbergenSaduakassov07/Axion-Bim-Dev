/**
 * Note: When using the Node.JS APIs, the config file
 * doesn't apply. Instead, pass options directly to the APIs.
 *
 * All configuration options: https://remotion.dev/docs/config
 */

import path from "node:path";
import { Config } from "@remotion/cli/config";

Config.setRspack(true);
Config.setVideoImageFormat("jpeg");
Config.setOverwriteOutput(true);
Config.setDefaultPremountInSeconds(2);
Config.setConcurrency(1);
// The landing's three.js scenes need a real GPU path in headless Chrome.
Config.setChromiumOpenGlRenderer("angle");
// The film renders the landing's own geometry (apps/landing/src). Those files import "three",
// which lives in this app's node_modules, so resolve bare imports from here too.
Config.overrideBundlerConfig((c) => ({
  ...c,
  resolve: {
    ...c.resolve,
    alias: { ...(c.resolve?.alias as object), "@landing": path.resolve("../landing/src") },
    modules: [path.resolve("node_modules"), "node_modules"],
  },
}));
