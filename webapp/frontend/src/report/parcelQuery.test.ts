import { expect, it } from "vitest";
import { parcelQueryFromMessage } from "./parcelQuery";
it.each([
  ["Dopłaty w 2026", null],
  ["Czy będzie nabór w 2027", null],
  ["Kamień 2026", "Kamień 2026"],
  ["Zakrzów 271/2", "Zakrzów 271/2"],
  ["Moja działka 260305_5.0022.AR_1.271/2.", "260305_5.0022.AR_1.271/2"],
])("routes %s", (input, expected) => {
  expect(parcelQueryFromMessage(input as string, true)).toBe(expected);
});
