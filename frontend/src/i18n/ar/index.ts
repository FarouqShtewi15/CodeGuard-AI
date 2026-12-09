// The Arabic dictionary, loaded on demand (only when the UI is switched to Arabic) to keep the first load small.
import { common } from "./common";
import { app } from "./app";
import { review } from "./review";
import { changes } from "./changes";

export const ar = { ...common, ...app, ...review, ...changes };
