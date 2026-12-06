import { useId, useMemo, useState, type KeyboardEvent } from "react";
import { ru } from "@/i18n/ru";
import { KZ_CITIES, QUICK_CITIES, findCity, searchCities, type KzCity } from "@/lib/kz-cities";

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
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const results = useMemo<readonly KzCity[]>(
    () => (query.trim() ? searchCities(query) : ALL),
    [query],
  );
  const known = findCity(value);
  const listId = `${uid}-list`;
  const optId = (i: number) => `${uid}-opt-${i}`;
  const showList = open && results.length > 0;
  const showEmpty = open && query.trim() !== "" && results.length === 0;

  const pick = (city: string) => {
    onChange(city);
    setQuery("");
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
      if (open || query) {
        e.preventDefault();
        e.stopPropagation();
        setOpen(false);
        setQuery("");
      }
    }
  };

  return (
    <div className="nav-city">
      {name && <input type="hidden" name={name} value={value} />}
      <div className="nav-choice-grid" role="group" aria-label={t.quick}>
        {QUICK_CITIES.map((c) => (
          <button
            key={c}
            type="button"
            className={value === c ? "active" : ""}
            aria-pressed={value === c}
            onClick={() => pick(c)}
          >
            {c}
          </button>
        ))}
      </div>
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
          value={query}
          onChange={(e) => {
            setQuery(e.target.value);
            setActive(0);
            setOpen(true);
          }}
          onFocus={() => setOpen(true)}
          onClick={() => setOpen(true)}
          onBlur={() => setOpen(false)}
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
      {value && (
        <p className="nav-small" aria-live="polite">
          {t.chosen}
          <strong>{value}</strong>
          {known && known.status !== 1 ? `, ${known.region}` : ""}
        </p>
      )}
    </div>
  );
}
