// Tauri's hook for prebuilt assets. The frontend builder and every native
// consumer hash the same POSIX names and bytes, independent of OS and mtimes.
import { createHash } from 'node:crypto'
import { readdirSync, readFileSync, statSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { join } from 'node:path'

const root = fileURLToPath(new URL('../dist/', import.meta.url))
const digest = createHash('sha256')
function visit(directory, prefix) {
  const files = readdirSync(directory, { withFileTypes: true })
  files.sort((a, b) => a.name < b.name ? -1 : a.name > b.name ? 1 : 0)
  for (const file of files) {
    const path = join(directory, file.name)
    const name = prefix + file.name
    if (file.isDirectory()) visit(path, name + '/')
    else if (file.isFile()) {
      digest.update(name + '\0')
      digest.update(createHash('sha256').update(readFileSync(path)).digest())
    } else throw new Error('Unexpected file type in dist: ' + name)
  }
}

if (!statSync(join(root, 'index.html')).size) throw new Error('Empty frontend entry point')
visit(root, '')
const actual = digest.digest('hex')
if (process.argv[2] === '--digest') {
  console.log(actual)
} else if (actual !== process.env.PLOTPILOT_DIST_SHA256) {
  throw new Error('Frontend artifact differs from the verified build')
} else {
  console.log('Verified prebuilt frontend ' + actual)
}
