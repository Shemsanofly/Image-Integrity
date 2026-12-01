import { describe, expect, it } from "vitest";
import type { JsonSchema } from "../types/api";
import { buildParameters, fieldsFromSchema, hexToRgb, initialValues, rgbToHex } from "./schemaForm";

// Schemas copied verbatim from GET /api/attacks (backend Pydantic models).
const NOISE: JsonSchema = {
  properties: {
    noise_type: { default: "uniform", enum: ["uniform", "salt_pepper"], title: "Noise Type", type: "string" },
    amplitude: { anyOf: [{ maximum: 128, minimum: 1, type: "integer" }, { type: "null" }], default: null, title: "Amplitude" },
    density: { anyOf: [{ exclusiveMinimum: 0.0, maximum: 0.5, type: "number" }, { type: "null" }], default: null, title: "Density" },
    seed: { anyOf: [{ exclusiveMaximum: 9223372036854775808, minimum: 0, type: "integer" }, { type: "null" }], default: null, title: "Seed" },
    output_quality: { default: 95, maximum: 100, minimum: 1, title: "Output Quality", type: "integer" },
  },
  type: "object",
};

const SET_PIXELS: JsonSchema = {
  $defs: {
    PixelChange: {
      properties: {
        x: { maximum: 1000000, minimum: 0, title: "X", type: "integer" },
        y: { maximum: 1000000, minimum: 0, title: "Y", type: "integer" },
        color: { items: { maximum: 255, minimum: 0, type: "integer" }, maxItems: 3, minItems: 3, title: "Color", type: "array" },
      },
      required: ["x", "y", "color"],
      type: "object",
    },
  },
  properties: {
    pixels: { items: { $ref: "#/$defs/PixelChange" }, maxItems: 1000, minItems: 1, title: "Pixels", type: "array" },
    output_quality: { default: 95, maximum: 100, minimum: 1, title: "Output Quality", type: "integer" },
  },
  required: ["pixels"],
  type: "object",
};

const SET_FIELDS: JsonSchema = {
  properties: {
    artist: {
      anyOf: [{ maxLength: 512, minLength: 1, pattern: "^[\\x20-\\x7E]+$", type: "string" }, { type: "null" }],
      default: null,
      title: "Artist",
    },
    datetime: { anyOf: [{ format: "date-time", type: "string" }, { type: "null" }], default: null, title: "Datetime" },
  },
  type: "object",
};

const REPLACE: JsonSchema = {
  properties: { replacement_image_id: { format: "uuid", title: "Replacement Image Id", type: "string" } },
  required: ["replacement_image_id"],
  type: "object",
};

const CONVERT: JsonSchema = {
  properties: {
    target_format: { enum: ["JPEG", "PNG"], title: "Target Format", type: "string" },
    preserve_metadata: { default: true, title: "Preserve Metadata", type: "boolean" },
    background: { default: [255, 255, 255], items: { maximum: 255, minimum: 0, type: "integer" }, maxItems: 3, minItems: 3, title: "Background", type: "array" },
  },
  required: ["target_format"],
  type: "object",
};

describe("fieldsFromSchema", () => {
  it("maps schema types to field kinds", () => {
    const kinds = Object.fromEntries(fieldsFromSchema(NOISE).map((f) => [f.name, f.kind]));
    expect(kinds).toEqual({ noise_type: "select", amplitude: "integer", density: "number", seed: "integer", output_quality: "integer" });
    expect(fieldsFromSchema(REPLACE)[0]).toMatchObject({ kind: "image", required: true });
    expect(fieldsFromSchema(SET_FIELDS).map((f) => f.kind)).toEqual(["text", "datetime"]);
    expect(fieldsFromSchema(CONVERT).map((f) => f.kind)).toEqual(["select", "boolean", "color"]);
    expect(fieldsFromSchema(SET_PIXELS)[0]!.kind).toBe("json");
  });

  it("unwraps nullable fields and keeps bounds", () => {
    const amplitude = fieldsFromSchema(NOISE).find((f) => f.name === "amplitude")!;
    expect(amplitude).toMatchObject({ nullable: true, required: false, min: 1, max: 128 });
    const density = fieldsFromSchema(NOISE).find((f) => f.name === "density")!;
    expect(density).toMatchObject({ min: 0, exclusiveMin: true, max: 0.5 });
  });
});

describe("initialValues", () => {
  it("uses defaults and examples", () => {
    expect(initialValues(NOISE)).toEqual({ noise_type: "uniform", amplitude: "", density: "", seed: "", output_quality: "95" });
    expect(initialValues(CONVERT)).toEqual({ target_format: "", preserve_metadata: true, background: "#ffffff" });
    expect(JSON.parse(initialValues(SET_PIXELS).pixels as string)).toEqual([{ x: 0, y: 0, color: [255, 0, 0] }]);
  });
});

describe("buildParameters", () => {
  it("omits empty optional fields so server defaults apply", () => {
    const fields = fieldsFromSchema(NOISE);
    const { parameters, errors } = buildParameters(fields, initialValues(NOISE));
    expect(errors).toEqual({});
    expect(parameters).toEqual({ noise_type: "uniform", output_quality: 95 });
  });

  it("validates numbers and ranges", () => {
    const fields = fieldsFromSchema(NOISE);
    const values = { ...initialValues(NOISE), amplitude: "500", density: "0", seed: "1.5" };
    const { errors } = buildParameters(fields, values);
    expect(errors.amplitude).toMatch(/at most 128/);
    expect(errors.density).toMatch(/greater than 0/);
    expect(errors.seed).toMatch(/whole number/);
  });

  it("converts colours, booleans, JSON and datetimes", () => {
    const convert = buildParameters(fieldsFromSchema(CONVERT), { target_format: "JPEG", preserve_metadata: false, background: "#102030" });
    expect(convert.parameters).toEqual({ target_format: "JPEG", preserve_metadata: false, background: [16, 32, 48] });
    const pixels = buildParameters(fieldsFromSchema(SET_PIXELS), { pixels: '[{"x":1,"y":2,"color":[3,4,5]}]', output_quality: "90" });
    expect(pixels.parameters).toEqual({ pixels: [{ x: 1, y: 2, color: [3, 4, 5] }], output_quality: 90 });
    expect(buildParameters(fieldsFromSchema(SET_PIXELS), { pixels: "[oops", output_quality: "" }).errors.pixels).toBe("Invalid JSON.");
    const meta = buildParameters(fieldsFromSchema(SET_FIELDS), { artist: "Mallory", datetime: "2020-01-02T03:04" });
    expect(meta.parameters).toEqual({ artist: "Mallory", datetime: "2020-01-02T03:04:00" });
  });

  it("enforces required fields and text patterns", () => {
    expect(buildParameters(fieldsFromSchema(REPLACE), { replacement_image_id: "" }).errors.replacement_image_id).toBe("Required.");
    expect(buildParameters(fieldsFromSchema(SET_FIELDS), { artist: "Zoë", datetime: "" }).errors.artist).toMatch(/ASCII/);
  });
});

describe("colour helpers", () => {
  it("round-trips", () => {
    expect(rgbToHex([255, 0, 16])).toBe("#ff0010");
    expect(hexToRgb("#ff0010")).toEqual([255, 0, 16]);
    expect(hexToRgb("red")).toBeNull();
  });
});
