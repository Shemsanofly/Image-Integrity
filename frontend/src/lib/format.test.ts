import { describe, expect, it } from "vitest";
import { formatBytes, prettyJson, shortHash } from "./format";

describe("formatBytes", () => {
  it("formats small and large sizes", () => {
    expect(formatBytes(512)).toBe("512 B");
    expect(formatBytes(2048)).toBe("2.00 KiB (2,048 bytes)");
    expect(formatBytes(5 * 1024 * 1024)).toBe("5.00 MiB (5,242,880 bytes)");
  });
  it("handles invalid input", () => {
    expect(formatBytes(-1)).toBe("—");
    expect(formatBytes(Number.NaN)).toBe("—");
  });
});

describe("shortHash / prettyJson", () => {
  it("truncates long hashes only", () => {
    expect(shortHash("abcdef", 12)).toBe("abcdef");
    expect(shortHash("a".repeat(64), 8)).toBe("aaaaaaaa…");
  });
  it("pretty-prints JSON and passes through invalid JSON", () => {
    expect(prettyJson('{"a":1}')).toBe('{\n  "a": 1\n}');
    expect(prettyJson("not json")).toBe("not json");
  });
});
