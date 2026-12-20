import { useId, useMemo, useState, type KeyboardEvent } from "react";
import { ru } from "@/shared/i18n/ru";
import { KZ_CITIES, searchCities, type KzCity } from "@/shared/lib/kz-cities";

const t = ru.city;
const ALL = [...KZ_CITIES].sort((a, b) => a.name.localeCompare(b.name, "ru"));

/**
 * City choice: the big cities are buttons, every other city of Kazakhstan comes from a search box
 * (combobox: type, ↑ ↓ to move, Enter to pick, Esc to close; an empty box shows the whole list).
 * `name` adds a hidden input, so the picker works inside a plain <form>.
 */
export function CityPicker({
  value,
  onChange,
  name,
}: {
  value: string;
  onChange: (city: string) => void;
  name?: string;
}) {
  const uid = useId();
  // null: the field shows the chosen city; a string: the person is typing a search
  const [typed, setTyped] = useState<string | null>(null);
  const query = typed ?? "";
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const results = useMemo<readonly KzCity[]>(
    () => (query.trim() ? searchCities(query) : ALL),
    [query],
  );
  const listId = `${uid}-list`;
  const optId = (i: number) => `${uid}-opt-${i}`;
  const showList = open && results.length > 0;
  const showEmpty = open && query.trim() !== "" && results.length === 0;

  const pick = (city: string) => {
    onChange(city);
    setTyped(null);
    setOpen(false);
    setActive(0);
  };

  const onKey = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      if (!open) {
        setOpen(true);
        return;
      }
      const n = results.length;
      if (n) setActive((a) => (e.key === "ArrowDown" ? (a + 1) % n : (a - 1 + n) % n));
    } else if (e.key === "Home" && showList && e.ctrlKey) {
      e.preventDefault();
      setActive(0);
    } else if (e.key === "End" && showList && e.ctrlKey) {
      e.preventDefault();
      setActive(results.length - 1);
    } else if (e.key === "Enter") {
      if (showList && results[active]) {
        e.preventDefault();
        pick(results[active].name);
      } else if (open) {
        e.preventDefault();
      }
    } else if (e.key === "Escape") {
      if (open || typed !== null) {
        e.preventDefault();
        e.stopPropagation();
        setOpen(false);
        setTyped(null);
      }
    }
  };

  return (
    <div className="nav-city">
      {name && <input type="hidden" name={name} value={value} />}
      <label className="nav-field" htmlFor={`${uid}-input`}>
        {t.searchLabel}
        <input
          id={`${uid}-input`}
          type="text"
          role="combobox"
          autoComplete="off"
          maxLength={80}
          placeholder={t.placeholder}
          aria-expanded={showList}
          aria-controls={listId}
          aria-autocomplete="list"
          aria-activedescendant={showList ? optId(active) : undefined}
          value={typed ?? value}
          onChange={(e) => {
            setTyped(e.target.value);
            setActive(0);
            setOpen(true);
          }}
          onFocus={(e) => {
            e.currentTarget.select(); // typing replaces the chosen city
            setOpen(true);
          }}
          onClick={() => setOpen(true)}
          onBlur={() => {
            setOpen(false);
            setTyped(null); // leaving the field keeps the chosen city
          }}
          onKeyDown={onKey}
        />
      </label>
      <ul
        id={listId}
        role="listbox"
        aria-label={t.listLabel}
        className="nav-city-list"
        hidden={!showList}
      >
        {showList &&
          results.map((c, i) => (
            <li
              key={c.name}
              id={optId(i)}
              role="option"
              aria-selected={i === active}
              className={i === active ? "active" : ""}
              onMouseDown={(e) => e.preventDefault()}
              onClick={() => pick(c.name)}
              onMouseMove={() => i !== active && setActive(i)}
            >
              <span>{c.name}</span>
              <small className="nav-small">
                {c.kz && c.kz !== c.name ? `${c.kz} · ` : ""}
                {c.status === 1 ? t.status[1] : c.region}
              </small>
            </li>
          ))}
      </ul>
      {showEmpty && (
        <p className="nav-small" role="status">
          {t.empty}
        </p>
      )}
      {showList && query.trim() !== "" && (
        <p className="nav-small" role="status">
          {t.count(results.length)}
        </p>
      )}
    </div>
  );
}
