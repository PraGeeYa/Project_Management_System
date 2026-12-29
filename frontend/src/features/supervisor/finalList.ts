import { call } from './api.ts'

// Text from students must not run as a formula when the file is opened in Excel
function cell(value: string) {
  const safe = /^[=+\-@\t\r]/.test(value) ? `'${value}` : value
  return `"${safe.replaceAll('"', '""')}"`
}

export async function downloadFinalList() {
  const rows = await call<Record<string, string>[]>('/final-list')
  if (!rows.length) return
  const names = Object.keys(rows[0])
  const lines = [names.map(cell), ...rows.map((r) => names.map((n) => cell(r[n])))].map((r) => r.join(','))
  const link = document.createElement('a')
  // the first character tells Excel that the text is UTF-8
  link.href = URL.createObjectURL(new Blob(['\uFEFF' + lines.join('\r\n')], { type: 'text/csv' }))
  link.download = 'final-allocation.csv'
  link.click()
  setTimeout(() => URL.revokeObjectURL(link.href), 1000)
}
