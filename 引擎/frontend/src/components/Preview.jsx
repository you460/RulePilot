import React, { useEffect, useState } from 'react';
export default function Preview({ file }) {
  const [url, set] = useState('');
  useEffect(() => {
    const url = URL.createObjectURL(file);
    set(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);
  return (
    <a
      href={url}
      target="_blank"
      rel="noreferrer"
      aria-label={'查看原图 ' + file.name}
    >
      <img src={url || undefined} alt={file.name} />
    </a>
  );
}
