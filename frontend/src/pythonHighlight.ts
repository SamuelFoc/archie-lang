import { createElement } from "react";
import type { ReactNode } from "react";

// Minimal Python highlighting for read-only generated code: comments,
// strings, keywords, numbers, decorators and def/class names.
const KEYWORDS = new Set(
  ("False None True and as assert async await break class continue def del elif else " +
    "except finally for from global if import in is lambda nonlocal not or pass raise " +
    "return try while with yield").split(" "),
);
const BUILTINS = new Set("int float str bool list dict self cls".split(" "));

const TOKEN =
  /(#.*$)|([rRbBuUfF]{0,2}"(?:\\.|[^"\\])*"|[rRbBuUfF]{0,2}'(?:\\.|[^'\\])*')|(@[A-Za-z_][\w.]*)|(\b\d+(?:\.\d+)?\b)|(\b[A-Za-z_]\w*\b)|([()[\]{}])/g;

export function highlightPythonLine(line: string): ReactNode[] {
  const out: ReactNode[] = [];
  let last = 0;
  let previousWord = "";
  for (const match of line.matchAll(TOKEN)) {
    const index = match.index ?? 0;
    if (index > last) out.push(line.slice(last, index));
    const [text, comment, string, decorator, number, word, bracket] = match;
    let className = "";
    if (comment) className = "py-comment";
    else if (string) className = "py-string";
    else if (decorator) className = "py-decorator";
    else if (number) className = "py-number";
    else if (bracket) className = "bracket";
    else if (word) {
      if (KEYWORDS.has(word)) className = "py-keyword";
      else if (previousWord === "def") className = "py-function";
      else if (previousWord === "class") className = "py-class";
      else if (BUILTINS.has(word)) className = "py-builtin";
      previousWord = word;
    }
    out.push(className ? createElement("span", { key: index, className }, text) : text);
    last = index + text.length;
  }
  if (last < line.length) out.push(line.slice(last));
  return out;
}
