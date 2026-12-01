import { afterEach, describe, expect, it, vi } from "vitest";
import { api, ApiError, parseError } from "./api";

afterEach(() => {
  vi.unstubAllGlobals();
  window.localStorage.clear();
});

describe("parseError", () => {
  it("reads the backend error envelope", async () => {
    const res = new Response(
      JSON.stringify({ error: { code: "duplicate_image", message: "dup", details: { existing_image_id: "x" } } }),
      { status: 409 },
    );
    const err = await parseError(res);
    expect(err).toBeInstanceOf(ApiError);
    expect(err.status).toBe(409);
    expect(err.code).toBe("duplicate_image");
    expect(err.details.existing_image_id).toBe("x");
  });

  it("falls back for non-JSON bodies", async () => {
    const err = await parseError(new Response("<html>", { status: 502 }));
    expect(err.code).toBe("http_error");
    expect(err.status).toBe(502);
  });
});

describe("api client", () => {
  it("sends the bearer token when one is stored", async () => {
    window.localStorage.setItem("iis.apiToken", "tok");
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({ items: [] }), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    await api.listImages();
    const headers = fetchMock.mock.calls[0]![1].headers as Headers;
    expect(headers.get("Authorization")).toBe("Bearer tok");
  });

  it("converts network failures into ApiError", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));
    await expect(api.health()).rejects.toMatchObject({ code: "network_error", status: 0 });
  });

  it("encodes image ids in URLs", () => {
    expect(api.imageContentUrl("../x")).toBe("/api/images/..%2Fx/content");
  });
});
