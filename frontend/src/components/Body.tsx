/** Shows plain text with "- " lists. React escapes it, so HTML is never run. */
export function Body({ text }: { text: string }) {
  const blocks: { list: boolean; lines: string[] }[] = []
  let open = false
  for (const raw of text.split('\n')) {
    const line = raw.trim()
    if (!line) {
      open = false
      continue
    }
    const list = line.startsWith('- ')
    const last = blocks.at(-1)
    const value = list ? line.slice(2) : line
    if (open && last?.list === list) last.lines.push(value)
    else blocks.push({ list, lines: [value] })
    open = true
  }
  return (
    <div className="body">
      {blocks.map((block, index) =>
        block.list ? (
          <ul key={index}>
            {block.lines.map((line, item) => (
              <li key={item}>{line}</li>
            ))}
          </ul>
        ) : (
          <p key={index}>{block.lines.join('\n')}</p>
        ),
      )}
    </div>
  )
}
