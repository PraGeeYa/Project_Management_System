/** Shows a short confirmation at the bottom of the page. */
export function toast(text: string) {
  dispatchEvent(new CustomEvent('sv-toast', { detail: text }))
}
