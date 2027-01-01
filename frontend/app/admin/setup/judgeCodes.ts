function quoteCell(value: string) {
  const safeValue = /^[\t\r\n]|^\s*[=+@-]/u.test(value) ? "'" + value : value;
  return '"' + safeValue.replaceAll('"', '""') + '"';
}

export function judgeCodesCsv(entries: string[][]) {
  const rows = [["Judge name", "Personal code"], ...entries];

  return "\uFEFF" + rows.map((row) => row.map(quoteCell).join(",")).join("\r\n");
}
