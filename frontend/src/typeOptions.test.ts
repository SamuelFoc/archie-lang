import { describe, expect, it } from "vitest";

import { displayType, typeOptions } from "./typeOptions";

const money = { id: "money", name: "Money" };
const VALUES = ["String", "Integer", "Float", "Boolean", "Decimal", "Date", "DateTime", "Duration", "Money"];
const lineItem = { id: "line-item", name: "LineItem" };

describe("typeOptions", () => {
  it("offers built-ins, dataclasses and lists, storing IDs", () => {
    const options = typeOptions([money], { allowVoid: true });
    expect(options.map((o) => o.label)).toEqual([
      "String", "Integer", "Float", "Boolean", "Decimal", "Date", "DateTime", "Duration",
      "Void", "Money",
      ...VALUES.map((t) => `List[${t}]`),
      ...VALUES.map((t) => `Map[String, ${t}]`),
      ...VALUES.map((t) => `Optional[${t}]`),
    ]);
    expect(options.find((o) => o.label === "Optional[Money]")?.value).toBe("Optional[money]");
    expect(options.find((o) => o.label === "Map[String, Money]")?.value).toBe("Map[String, money]");
    expect(options.find((o) => o.label === "List[Money]")?.value).toBe("List[money]");
  });

  it("omits Void for parameters and fields", () => {
    expect(typeOptions([], { allowVoid: false }).map((o) => o.value)).not.toContain("Void");
  });

  it("displays type references with names", () => {
    expect(displayType("List[line-item]", [money, lineItem])).toBe("List[LineItem]");
    expect(displayType("String", [money])).toBe("String");
  });
});
