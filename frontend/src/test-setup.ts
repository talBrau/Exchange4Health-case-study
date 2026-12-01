import { beforeEach } from "vitest";
import { setValidated } from "./lib/demo";

// The demo starts unvalidated. Tests written before Validate expect the results shown,
// so every test starts validated; demo.test.tsx resets it where it needs to.
beforeEach(() => setValidated(true));
