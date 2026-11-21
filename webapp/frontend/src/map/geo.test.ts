import { describe, expect, it } from "vitest";
import { anchorOf, extentOf, positionsOf } from "./geo";

describe("geometry helpers", () => {
  const square = {
    type: "Polygon" as const,
    coordinates: [
      [
        [20, 50],
        [21, 50],
        [21, 51],
        [20, 51],
        [20, 50],
      ],
    ],
  };

  it("flattens positions and computes the extent", () => {
    expect(positionsOf(square)).toHaveLength(5);
    expect(extentOf([square])).toEqual({
      west: 20,
      south: 50,
      east: 21,
      north: 51,
    });
    expect(extentOf([])).toBeNull();
  });

  it("anchors markers on points, line middles and polygon centres", () => {
    expect(anchorOf({ type: "Point", coordinates: [20.5, 50.5] })).toEqual([
      20.5, 50.5,
    ]);
    expect(
      anchorOf({
        type: "LineString",
        coordinates: [
          [20, 50],
          [22, 52],
        ],
      }),
    ).toEqual([21, 51]);
    expect(anchorOf(square)).toEqual([20.5, 50.5]);
  });
});
