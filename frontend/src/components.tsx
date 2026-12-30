import {
  useEffect,
  useRef,
  type ButtonHTMLAttributes,
  type ReactNode,
} from "react";
import { ApiError } from "./api";
import { translate, type Key } from "./i18n";
import type { Locale } from "./types";
export function Button({
  primary = false,
  className = "",
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { primary?: boolean }) {
  return (
    <button
      type="button"
      className={(primary ? "button primary" : "button") + " " + className}
      {...props}
    />
  );
}
export function Dialog({
  title,
  children,
  onClose,
  wide = false,
}: {
  title: string;
  children: ReactNode;
  onClose: () => void;
  wide?: boolean;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const close = useRef(onClose);
  close.current = onClose;
  useEffect(() => {
    const before = document.activeElement as HTMLElement | null;
    const node = ref.current!;
    node.showModal();
    return () => {
      node.close();
      if (before?.isConnected) before.focus();
    };
  }, []);
  return (
    <dialog
      ref={ref}
      className={wide ? "dialog wide" : "dialog"}
      aria-label={title}
      onCancel={(e) => {
        e.preventDefault();
        close.current();
      }}
    >
      <header className="dialog-header">
        <h2>{title}</h2>
        <Button
          className="dismiss"
          aria-label="Close / 关闭"
          onClick={() => close.current()}
        >
          ×
        </Button>
      </header>
      {children}
    </dialog>
  );
}
export function Alert({ error, locale }: { error: unknown; locale: Locale }) {
  if (!error) return null;
  const code = error instanceof ApiError ? error.code : "unavailable";
  return (
    <p role="alert" className="alert">
      {translate(
        locale,
        code.startsWith("source_") ? "sourceUnavailable" : "failed",
      )}{" "}
      <small>{code}</small>
    </p>
  );
}
export function Highlight({
  text,
  ranges = [],
}: {
  text: string;
  ranges?: [number, number][];
}) {
  const chars = Array.from(text),
    parts: ReactNode[] = [];
  let cursor = 0;
  for (const [start, end] of [...ranges].sort((a, b) => a[0] - b[0])) {
    if (
      !Number.isInteger(start) ||
      !Number.isInteger(end) ||
      start < cursor ||
      end <= start ||
      end > chars.length
    )
      continue;
    parts.push(
      chars.slice(cursor, start).join(""),
      <mark key={start}>{chars.slice(start, end).join("")}</mark>,
    );
    cursor = end;
  }
  parts.push(chars.slice(cursor).join(""));
  return <>{parts}</>;
}
export function Label({ locale, k }: { locale: Locale; k: Key }) {
  return <>{translate(locale, k)}</>;
}
