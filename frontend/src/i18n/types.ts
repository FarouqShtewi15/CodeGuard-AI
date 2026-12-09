export type PluralForm = "zero" | "one" | "two" | "few" | "many" | "other";
export type Plural = Partial<Record<PluralForm, string>> & { other: string };
export type Value = string | Plural;

/** Widen literal types so every language dictionary can hold different strings under the same keys. */
export type Widen<T> = { [K in keyof T]: T[K] extends Plural ? Plural : string };
