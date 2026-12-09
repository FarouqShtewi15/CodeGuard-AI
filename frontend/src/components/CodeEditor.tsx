import { useMemo } from "react";
import CodeMirror from "@uiw/react-codemirror";
import { python } from "@codemirror/lang-python";
import { classHighlighter } from "@lezer/highlight";
import { syntaxHighlighting, indentUnit } from "@codemirror/language";
import { EditorView, keymap } from "@codemirror/view";
import { Prec } from "@codemirror/state";

interface Props {
  value: string;
  onChange: (v: string) => void;
  placeholder?: string;
  readOnly?: boolean;
  onSubmit?: () => void;
  ariaLabel?: string;
}

/** Python editor. Colours come from the shared `.tok-*` classes, so it follows the app theme. */
export default function CodeEditor({ value, onChange, placeholder, readOnly, onSubmit, ariaLabel }: Props) {
  const extensions = useMemo(
    () => [
      python(),
      syntaxHighlighting(classHighlighter),
      indentUnit.of("    "),
      EditorView.contentAttributes.of({ "aria-label": ariaLabel ?? "code", spellcheck: "false", autocapitalize: "off", autocorrect: "off" }),
      Prec.highest(
        keymap.of([
          {
            key: "Mod-Enter",
            run: () => {
              onSubmit?.();
              return true;
            },
          },
        ]),
      ),
    ],
    [onSubmit, ariaLabel],
  );

  return (
    <CodeMirror
      value={value}
      height="100%"
      theme="none"
      readOnly={readOnly}
      placeholder={placeholder}
      extensions={extensions}
      onChange={onChange}
      basicSetup={{
        lineNumbers: true, foldGutter: false, highlightActiveLine: true, highlightActiveLineGutter: true, autocompletion: false,
        bracketMatching: true, closeBrackets: true, indentOnInput: true, searchKeymap: true, history: true, drawSelection: true,
      }}
      style={{ height: "100%" }}
    />
  );
}
