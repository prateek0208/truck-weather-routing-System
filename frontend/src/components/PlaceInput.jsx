import { useEffect, useRef, useState } from "react";
import { geocode } from "../api.js";

/** Autocomplete input. value = { text, place }. place is set only when a suggestion is picked. */
export default function PlaceInput({ label, value, onChange }) {
  const [options, setOptions] = useState([]);
  const [open, setOpen] = useState(false);
  const timer = useRef();

  useEffect(() => {
    clearTimeout(timer.current);
    if (value.place || value.text.trim().length < 3) {
      setOptions([]);
      return;
    }
    timer.current = setTimeout(async () => {
      try {
        setOptions(await geocode(value.text));
        setOpen(true);
      } catch {
        setOptions([]);
      }
    }, 400);
    return () => clearTimeout(timer.current);
  }, [value.text, value.place]);

  return (
    <label className="field place">
      <span>{label}</span>
      <input
        value={value.text}
        placeholder="City, address or place"
        onChange={(e) => onChange({ text: e.target.value, place: null })}
        onFocus={() => options.length && setOpen(true)}
        onBlur={() => setTimeout(() => setOpen(false), 150)}
        required
      />
      {open && options.length > 0 && (
        <ul className="suggestions">
          {options.map((o, i) => (
            <li key={i} onMouseDown={() => { onChange({ text: o.label, place: o }); setOpen(false); }}>
              {o.label}
            </li>
          ))}
        </ul>
      )}
    </label>
  );
}
