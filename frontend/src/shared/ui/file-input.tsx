import { useRef, useState, type InputHTMLAttributes } from "react";
import { Paperclip } from "lucide-react";
import { ru } from "@/shared/i18n/ru";

type Props = Omit<InputHTMLAttributes<HTMLInputElement>, "type"> & { buttonLabel?: string };

/**
 * A file field instead of `<input type="file">`, whose button and «No file chosen» text come from the browser and
 * its language: the app's own button and the chosen file's name. The real field stays in the form (hidden), so
 * `onChange` and `FormData` work as before.
 */
export function FileInput({ buttonLabel, onChange, className, disabled, ...rest }: Props) {
  const input = useRef<HTMLInputElement>(null);
  const [names, setNames] = useState("");
  const t = ru.fileInput;
  return (
    <span className={"ui-file" + (className ? " " + className : "")}>
      <button
        type="button"
        className="nav-secondary"
        disabled={disabled}
        aria-label={
          rest["aria-label"] ? `${buttonLabel ?? t.choose}: ${rest["aria-label"]}` : undefined
        }
        onClick={() => input.current?.click()}
      >
        <Paperclip size={16} aria-hidden /> {buttonLabel ?? t.choose}
      </button>
      <span className="ui-file-name" aria-live="polite">
        {names || t.none}
      </span>
      <input
        {...rest}
        ref={input}
        type="file"
        hidden
        disabled={disabled}
        onChange={(e) => {
          setNames(Array.from(e.target.files ?? [], (f) => f.name).join(", "));
          onChange?.(e);
        }}
      />
    </span>
  );
}
