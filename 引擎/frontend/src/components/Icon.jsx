import React from 'react';
const paths = {
  review: 'M4 7h16v13H4z M8 7V4h8v3 M8 13l3 3 5-6',
  history: 'M3 11a9 9 0 1 1 2 7 M3 5v6h6 M12 7v6l4 2',
  rules: 'M3 5q5-2 9 1 4-3 9-1v14q-5-2-9 1-4-3-9-1z M12 6v14',
  evaluation: 'M4 3v17h17 M8 16v-5 M13 16V6 M18 16v-7',
  upload: 'M12 16V3 M7 8l5-5 5 5 M4 16v5h16v-5',
  report: 'M5 3h10l4 4v14H5z M14 3v5h5 M8 12h8 M8 16h6',
  image: 'M3 4h18v16H3z M3 17l6-7 5 5 3-3 4 4 M15 8h1',
  check: 'M4 12l5 5L20 6',
  settings: 'M3 7h10m4 0h4 M3 17h4m4 0h10 M13 4v6 M8 14v6',
  play: 'M7 4l13 8-13 8z',
  search: 'M16 16l5 5 M18 10a8 8 0 1 1-16 0 8 8 0 1 1 16 0',
};
export default function Icon({ name, size = 18 }) {
  return (
    <svg
      aria-hidden="true"
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.7"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d={paths[name]} />
    </svg>
  );
}
