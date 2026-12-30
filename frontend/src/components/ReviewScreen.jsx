import { useRef, useState } from 'react'
import {
  applyChoices, briefText, buildChecklist, isQuestion, mergeReply, nextStep, questionsText, requestQuotes, splitRequest,
} from '../brief.js'
import Checklist from './Checklist.jsx'
import PrintBrief from './PrintBrief.jsx'
import Question, { StatusChip } from './Question.jsx'
import ReplyBox from './ReplyBox.jsx'

export default function ReviewScreen({ initialBrief, onStartAgain }) {
  const [brief, setBrief] = useState(initialBrief)
  const [choices, setChoices] = useState({})
  const [edits, setEdits] = useState({})
  const [activeId, setActiveId] = useState(() => (initialBrief.items.find(isQuestion) ?? initialBrief.items[0])?.id)
  const [replyOpen, setReplyOpen] = useState(false)
  const [note, setNote] = useState('')
  const [quotes] = useState(() => requestQuotes(initialBrief))
  const requestCard = useRef(null)
  const noteTimer = useRef(null)

  const items = applyChoices(brief.items, choices)
  const questions = items.filter((item) => isQuestion(brief.items.find((i) => i.id === item.id)))
  const known = items.filter((item) => !questions.includes(item))
  const openCount = items.filter((item) => item.status !== 'confirmed').length
  const active = items.find((item) => item.id === activeId)
  const parts = splitRequest(brief.request_text, items, quotes, activeId)
  const finalGroups = buildChecklist(brief, choices, { preview: false, edits })

  function say(message) {
    clearTimeout(noteTimer.current)
    setNote(message)
    noteTimer.current = setTimeout(() => setNote(''), 4000)
  }

  async function copy(text, done) {
    try {
      await navigator.clipboard.writeText(text)
      say(done)
    } catch {
      say('Your browser blocked copying')
    }
  }

  function choose(id, change) {
    setChoices((all) => ({ ...all, [id]: { option: null, answer: '', confirmed: false, ...all[id], ...change } }))
  }

  function startAgain() {
    const hasWork = Object.keys(choices).length || Object.keys(edits).length || brief !== initialBrief
    if (!hasWork || window.confirm('Go back to the message? Your choices and edits will be lost.')) onStartAgain()
  }

  function takeReply(returned) {
    const merged = mergeReply(brief, choices, returned)
    setBrief(merged.brief)
    setChoices(merged.choices)
  }

  return (
    <>
      <header className="review-head">
        <button type="button" className="logo" onClick={startAgain} title="Back to the message">
          BriefReady
        </button>
        <div className="row">
          <span className="note" role="status">{note}</span>
          {openCount > 0 && (
            <button type="button" className="button primary" onClick={() => copy(questionsText(items), 'Questions copied')}>
              Copy {openCount} {openCount === 1 ? 'question' : 'questions'}
            </button>
          )}
          <button type="button" className="button" onClick={() => copy(briefText(brief, finalGroups), 'Brief copied')}>
            Copy brief
          </button>
          <button type="button" className="button" onClick={() => window.print()}>
            Download PDF
          </button>
          <button type="button" className="button" aria-expanded={replyOpen} onClick={() => setReplyOpen(!replyOpen)}>
            Paste client reply
          </button>
        </div>
      </header>

      {replyOpen && (
        <ReplyBox brief={{ ...brief, items }} onResult={takeReply} />
      )}

      {brief.mode === 'fallback' && (
        <p className="banner" role="status">
          <strong>The AI is not available right now.</strong> These are our standard questions. Check each one with your
          client.
        </p>
      )}
      {openCount === 0 && (
        <p className="banner" role="status">
          <strong>Every point is confirmed.</strong> Your brief is ready to copy or download.
        </p>
      )}

      <div className="columns">
        <div className="column-main">
          <section className="glass card" ref={requestCard}>
            <h2>Original request</h2>
            <p className="request">
              {parts.map((part, i) =>
                part.item ? (
                  <button
                    key={i}
                    type="button"
                    className={`quote ${part.item.status}`}
                    aria-pressed={part.item.id === activeId}
                    title={`${part.item.label}`}
                    onClick={() => setActiveId(part.item.id)}
                  >
                    {part.text}
                  </button>
                ) : (
                  <span key={i}>{part.text}</span>
                ),
              )}
            </p>
          </section>

          <section className="glass card question-card">
            {questions.length > 0 && (
              <div className="chips">
                {questions.map((item) => (
                  <StatusChip key={item.id} item={item} active={item.id === activeId} onPick={() => setActiveId(item.id)} />
                ))}
              </div>
            )}
            {active && (
              <Question
                key={active.id}
                item={active}
                base={brief.items.find((i) => i.id === active.id)}
                choice={choices[active.id]}
                asks={questions.includes(active)}
                onChoose={(change) => choose(active.id, change)}
                next={nextStep(questions, activeId)}
                onGo={setActiveId}
              />
            )}
          </section>

          {known.length > 0 && (
            <section className="glass card">
              <h2>Already clear</h2>
              <div className="known">
                {known.map((item) => (
                  <button
                    key={item.id}
                    type="button"
                    aria-pressed={item.id === activeId}
                    onClick={() => {
                      setActiveId(item.id)
                      requestCard.current.scrollIntoView({ block: 'nearest' })
                    }}
                  >
                    <strong>{item.label}</strong>
                    <span>{item.value}</span>
                  </button>
                ))}
              </div>
            </section>
          )}
        </div>

        <Checklist
          groups={buildChecklist(brief, choices, { edits })}
          done={items.length - openCount}
          total={items.length}
          onEdit={(key, text) => setEdits((all) => ({ ...all, [key]: text }))}
        />
      </div>

      <PrintBrief brief={brief} groups={finalGroups} />
    </>
  )
}
