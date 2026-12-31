/** Hidden on screen. This is the page that "Download PDF" prints. */
export default function PrintBrief({ brief, groups }) {
  return (
    <article className="print-brief" aria-hidden="true">
      <h1>Project brief</h1>
      {brief.summary && <p>{brief.summary}</p>}
      {groups.map((group) => (
        <section key={group.state}>
          <h2>{group.name}</h2>
          <ul>
            {group.lines
              .filter((line) => line.text.trim())
              .map((line) => (
                <li key={line.key}>{line.text}</li>
              ))}
          </ul>
        </section>
      ))}
      <section>
        <h2>Original request</h2>
        <p className="print-request">{brief.request_text}</p>
      </section>
    </article>
  )
}
