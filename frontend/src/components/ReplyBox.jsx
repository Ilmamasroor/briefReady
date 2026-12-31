import { useState } from 'react'
import { sendReply } from '../api.js'

export default function ReplyBox({ brief, onResult }) {
  const [reply, setReply] = useState('')
  const [changes, setChanges] = useState([])
  const [message, setMessage] = useState('')
  const [busy, setBusy] = useState(false)

  async function submit(event) {
    event.preventDefault()
    if (busy) return
    if (!reply.trim()) return setMessage('Paste the reply first')
    setBusy(true)
    setMessage('Reading the reply')
    try {
      const result = await sendReply(brief, reply)
      onResult(result.brief)
      setChanges(result.changes)
      setMessage(result.changes.length ? '' : 'No answers found in that reply')
    } catch (error) {
      setMessage(
        error.status === 404 || error.status === 405
          ? 'Reading replies is not available yet. Pick each answer below and tick “Client chose this”.'
          : error.message,
      )
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="glass reply">
      <form onSubmit={submit}>
        <label htmlFor="reply">What did the client reply?</label>
        <textarea id="reply" className="field" rows={3} value={reply} onChange={(event) => setReply(event.target.value)} />
        <button type="submit" className="button primary" aria-disabled={busy}>
          Update the brief
        </button>
      </form>
      <div>
        <h2>What changed</h2>
        <div role="status">
          {message && <p>{message}</p>}
          {changes.map((change, i) => (
            <p key={i}>
              <strong>{brief.items.find((item) => item.id === change.item_id)?.label ?? 'Point'}</strong>: {change.before}{' '}
              → <strong>{change.after}</strong>
              <br />
              Client wrote “{change.quote}”
            </p>
          ))}
        </div>
        <p className="small">Only answers found in the reply change the brief.</p>
      </div>
    </section>
  )
}
