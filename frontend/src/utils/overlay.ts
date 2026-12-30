const overlayStack: symbol[] = []

export function pushOverlay(id: symbol): void {
  const existing = overlayStack.indexOf(id)
  if (existing >= 0) overlayStack.splice(existing, 1)
  overlayStack.push(id)
}

export function removeOverlay(id: symbol): void {
  const index = overlayStack.indexOf(id)
  if (index >= 0) overlayStack.splice(index, 1)
}

export function isTopOverlay(id: symbol): boolean {
  return overlayStack[overlayStack.length - 1] === id
}

export function hasNativeDialog(): boolean {
  return Boolean(document.querySelector('.el-message-box'))
}
