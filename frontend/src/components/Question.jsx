import { NOT_SURE, STATUS_NAME, letter, pickedOption, proofFor, questionFor } from '../brief.js'

export const StatusChip = ({ item, active, onPick }) => (
  <button type="button" className={`chip ${item.status}`} aria-pressed={active} onClick={onPick}>
    <span className="dot" aria-hidden="true" />
    {item.label}: {STATUS_NAME[item.status]}
  </button>
)

export default function Question({ item, base, choice, asks, onChoose, next, onGo }) {
  const picked = pickedOption(base, choice)
  const confirmed = item.status === 'confirmed'
  const hasOptions = item.options.length > 0
  const tickLabel = hasOptions ? 'Client chose this' : 'Client said this'
  const canConfirm = confirmed || Boolean(picked) || Boolean(choice?.answer?.trim())

  return (
    <div className="question" aria-live="polite">
      <p>
        <strong>
          {item.label}, {STATUS_NAME[item.status]}.
        </strong>{' '}
        {proofFor(item)}
      </p>
      <h1>{asks ? questionFor(item) : item.value}</h1>

      {asks && hasOptions && (
        <div className="options">
          {item.options.map((option, i) => (
            <button
              key={option.id}
              type="button"
              className="option"
              aria-pressed={picked?.id === option.id}
              onClick={() => onChoose({ option: option.id, confirmed: false })}
            >
              <strong>
                {letter(i)}. {option.label}
              </strong>
              <span>{option.explanation}</span>
              {option.adds.length > 0 && (
                <small>
                  <strong>Adds:</strong> {option.adds.join(', ')}
                </small>
              )}
              {option.defers.length > 0 && (
                <small>
                  <strong>Moves to Later:</strong> {option.defers.join(', ')}
                </small>
              )}
            </button>
          ))}
        </div>
      )}

      {asks && !hasOptions && (
        <div className="answer">
          <label htmlFor="answer">What did the client say?</label>
          <input
            id="answer"
            className="field"
            value={choice?.answer ?? (confirmed ? item.value : '')}
            onChange={(event) => onChoose({ answer: event.target.value, confirmed: false })}
          />
        </div>
      )}

      {asks && (
        <div className="row">
          {hasOptions && (
            <button
              type="button"
              className="button toggle"
              aria-pressed={choice?.option === NOT_SURE}
              onClick={() => onChoose({ option: NOT_SURE, confirmed: false })}
            >
              Not sure
            </button>
          )}
          {canConfirm && (
            <label className="tick">
              <input
                type="checkbox"
                checked={confirmed}
                onChange={(event) =>
                  onChoose({
                    confirmed: event.target.checked,
                    option: picked?.id ?? null,
                    answer: choice?.answer ?? (hasOptions || !confirmed ? '' : item.value),
                  })
                }
              />
              {tickLabel}
            </label>
          )}
          {next && (
            <button type="button" className="button" onClick={() => onGo(next.id)}>
              {next.label}
            </button>
          )}
        </div>
      )}
      {asks && canConfirm && !confirmed && (
        <p className="hint">Preview only. Tick “{tickLabel}” to confirm.</p>
      )}
    </div>
  )
}
