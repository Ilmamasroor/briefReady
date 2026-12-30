export default function Checklist({ groups, done, total, onEdit }) {
  return (
    <section className="glass card checklist">
      <div>
        <h2>Brief and checklist</h2>
        <p>
          {done} of {total} points confirmed. Every line is editable.
        </p>
      </div>
      {groups.map((group) => (
        <div key={group.state} className={`group ${group.state}`}>
          <h3>
            <span className="dot" aria-hidden="true" />
            {group.name} ({group.lines.length})
          </h3>
          <ul>
            {group.lines.map((line) => (
              <li key={line.key}>
                {/* The hidden copy in data-text makes the box grow with its text. */}
                <span className="grow" data-text={line.text}>
                  <textarea
                    rows={1}
                    value={line.text}
                    aria-label={`Edit line, ${group.name}`}
                    onChange={(event) => onEdit(line.key, event.target.value.replace(/\n/g, ' '))}
                  />
                </span>
                {line.isPreview && <span className="tag">Preview</span>}
              </li>
            ))}
          </ul>
        </div>
      ))}
    </section>
  )
}
