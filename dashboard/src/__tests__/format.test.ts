import { describe, expect, it } from "vitest";
import { cop, copFull, date, int, month, pct, setFormatLang } from "../lib/format";

describe("format", () => {
  it("abbreviates Colombian pesos", () => {
    expect(cop(2_500_000_000_000)).toBe("$2,5 billones");
    expect(cop(45_000_000_000)).toBe("$45 mil M");
    expect(cop(3_400_000)).toBe("$3,4 M");
    expect(cop(950_000)).toBe("$950.000");
    expect(cop(null)).toBe("—");
  });

  it("formats full amounts and integers with Colombian separators", () => {
    expect(copFull(1234567.6)).toBe("$1.234.568");
    expect(int(5087)).toBe("5.087");
    expect(pct(12.34)).toBe("12,3 %");
  });

  it("formats months and dates in Spanish", () => {
    expect(month("2025-03")).toBe("mar 25");
    expect(date("2024-01-09T00:00:00")).toBe("9 ene 2024");
    expect(date(null)).toBe("—");
  });

  it("switches to English units and month names", () => {
    setFormatLang("en");
    try {
      expect(cop(2_500_000_000_000)).toBe("$2.5 trillion");
      expect(cop(45_000_000_000)).toBe("$45 billion");
      expect(int(5087)).toBe("5,087");
      expect(month("2025-03")).toBe("Mar 25");
      expect(date("2024-01-09")).toBe("9 Jan 2024");
    } finally {
      setFormatLang("es");
    }
  });
});
