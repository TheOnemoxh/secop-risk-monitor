// Number and date formatting follows the dashboard language. The language
// provider calls setFormatLang before its children render.
export type FormatLang = "es" | "en";

let current: FormatLang = "es";
export function setFormatLang(lang: FormatLang): void {
  current = lang;
}

const LOCALES = { es: "es-CO", en: "en-US" } as const;
const intFmt = { es: new Intl.NumberFormat(LOCALES.es), en: new Intl.NumberFormat(LOCALES.en) };
const decFmt = {
  es: new Intl.NumberFormat(LOCALES.es, { maximumFractionDigits: 1 }),
  en: new Intl.NumberFormat(LOCALES.en, { maximumFractionDigits: 1 }),
};

export const int = (n: number | null | undefined) => (n == null ? "—" : intFmt[current].format(Math.round(n)));
export const dec = (n: number | null | undefined) => (n == null ? "—" : decFmt[current].format(n));
export const pct = (n: number | null | undefined) => (n == null ? "—" : `${decFmt[current].format(n)} %`);

// Spanish "billón" is 10^12 (an English trillion); "mil M" is 10^9.
const UNITS = {
  es: [
    [1e12, " billones"],
    [1e9, " mil M"],
    [1e6, " M"],
  ],
  en: [
    [1e12, " trillion"],
    [1e9, " billion"],
    [1e6, " M"],
  ],
} as const;

/** Colombian pesos in short form: $1,2 billones / $45 mil M / $3,4 M (or $1.2 trillion in English) */
export function cop(n: number | null | undefined): string {
  if (n == null) return "—";
  const a = Math.abs(n);
  for (const [size, unit] of UNITS[current]) {
    if (a >= size) return `$${decFmt[current].format(n / size)}${unit}`;
  }
  return `$${intFmt[current].format(Math.round(n))}`;
}

export const copFull = (n: number | null | undefined) => (n == null ? "—" : `$${intFmt[current].format(Math.round(n))}`);

const MONTHS = {
  es: ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"],
  en: ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
};

export function month(iso: string): string {
  const [y, m] = iso.split("-");
  return `${MONTHS[current][Number(m) - 1] ?? m} ${y?.slice(2)}`;
}

export function date(iso: string | null | undefined): string {
  if (!iso) return "—";
  const [y, m, d] = iso.slice(0, 10).split("-");
  return `${Number(d)} ${MONTHS[current][Number(m) - 1] ?? m} ${y}`;
}
