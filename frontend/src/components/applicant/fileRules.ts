// The same limits the backend enforces (src/lintel/app/storage.py and config.py). Checking here
// too gives a quicker, clearer message; the server still has the final say.
export const MAX_BYTES = 15 * 1024 * 1024
// HEIC is the iPhone camera's default; the server converts it to JPEG (decision 63).
const ALLOWED_TYPES = ['application/pdf', 'image/jpeg', 'image/png', 'image/heic', 'image/heif']
const ALLOWED_EXTENSIONS = ['.pdf', '.jpg', '.jpeg', '.png', '.heic', '.heif']
export const ACCEPT = [...ALLOWED_EXTENSIONS, ...ALLOWED_TYPES].join(',')
export const TYPES_TEXT = 'PDF, JPG, PNG or iPhone photos (HEIC)'

export function isAllowed(file: File): boolean {
  const name = file.name.toLowerCase()
  return ALLOWED_TYPES.includes(file.type) || ALLOWED_EXTENSIONS.some((ext) => name.endsWith(ext))
}

export function sizeText(bytes: number): string {
  return bytes < 1024 * 1024 ? `${Math.ceil(bytes / 1024)} KB` : `${(bytes / 1024 / 1024).toFixed(1)} MB`
}

/**
 * Add newly chosen files to a list: refuse the wrong types and sizes, skip duplicates, cap the
 * count. Returns the new list and a message for anything left out ('' if nothing).
 */
export function addFiles(current: File[], chosen: File[], maxFiles: number): [File[], string] {
  const rejected = chosen.filter((file) => !isAllowed(file))
  const tooBig = chosen.filter((file) => isAllowed(file) && file.size > MAX_BYTES)
  const good = chosen.filter((file) => isAllowed(file) && file.size <= MAX_BYTES)

  const problems: string[] = []
  if (rejected.length) {
    problems.push(`${rejected.map((f) => f.name).join(', ')}: only PDF, JPG, PNG and HEIC files can be uploaded.`)
  }
  if (tooBig.length) {
    problems.push(`${tooBig.map((f) => f.name).join(', ')}: each file must be under 15 MB.`)
  }

  // Skip files already in the list (same name, size and date).
  const same = (a: File, b: File) => a.name === b.name && a.size === b.size && a.lastModified === b.lastModified
  let merged = [...current, ...good.filter((file) => !current.some((c) => same(c, file)))]
  if (merged.length > maxFiles) {
    problems.push(`You can upload at most ${maxFiles} files at once.`)
    merged = merged.slice(0, maxFiles)
  }
  return [merged, problems.join(' ')]
}
