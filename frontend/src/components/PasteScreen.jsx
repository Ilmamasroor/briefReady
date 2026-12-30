import { useRef, useState } from 'react'
import { MAX_CHARS, countChars } from '../brief.js'

const EXAMPLE =
  "Hi! We run a small bakery and we need a website before our new branch opens. It should look modern and be easy to order from. We want a menu page, an about page and maybe a blog. I'll send the photos. Can you do it quickly?"

export default function PasteScreen({ text, onText, onAnalyse, serverAsleep }) {
  const [tried, setTried] = useState(false)
  const field = useRef(null)
  const count = countChars(text)
  const tooLong = count > MAX_CHARS
  const problem = tooLong ? 'Request is too long' : tried && !count ? 'Paste a request first' : ''

  function submit(event) {
    event.preventDefault()
    if (count && !tooLong) return onAnalyse()
    setTried(true)
    field.current.focus()
  }

  function replace(value) {
    setTried(false)
    onText(value)
    field.current.focus()
  }

  return (
    <>
      <div className="logo">BriefReady</div>
      <div className="paste">
        <h1>From messy message to clear brief</h1>
        <form className="glass paste-card" onSubmit={submit} noValidate>
          <label htmlFor="request">Client’s message</label>
          <textarea
            id="request"
            ref={field}
            className="field"
            rows={6}
            value={text}
            placeholder="Paste the client’s message here"
            aria-describedby="request-count request-problem"
            aria-invalid={Boolean(problem)}
            onChange={(event) => onText(event.target.value)}
          />
          <div className="paste-notes">
            <span id="request-count">
              {count.toLocaleString('en')} of {MAX_CHARS.toLocaleString('en')} characters
            </span>
            <span>Text is sent to an AI provider. Remove personal details.</span>
          </div>
          <div className="row">
            <button type="submit" className="button primary large">
              Analyse request
            </button>
            <button type="button" className="button large" onClick={() => replace(EXAMPLE)}>
              Use the example
            </button>
            <button type="button" className="button large" onClick={() => replace('')} disabled={!text}>
              Clear
            </button>
            <strong id="request-problem" role="alert">
              {problem}
            </strong>
          </div>
          <p className="server-note" role="status">
            {serverAsleep && 'Waking up the server. You can paste while you wait.'}
          </p>
        </form>
      </div>
    </>
  )
}
