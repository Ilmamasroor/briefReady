// All rules about what a brief shows. No React here, so it is easy to test.
//
// `brief` is what the API returned. `choices` is what the user did since:
//   { [itemId]: { option: 'a' | NOT_SURE | null, answer: string, confirmed: boolean } }
// A choice only previews. It counts as confirmed after "Client chose this" is ticked.

export const TBC = 'To be confirmed'
export const NOT_SURE = 'not_sure'
export const MAX_CHARS = 4000

export const STATUS_NAME = { confirmed: 'Confirmed', unclear: 'Unclear', missing: 'Missing' }

const norm = (text) => text.trim().toLowerCase().replace(/\s+/g, ' ')

/** Same count as the backend: trimmed, and an emoji is one character. */
export const countChars = (text) => [...text.trim()].length

/** The option picked for an item: by the user first, else the one the API recorded. */
export function pickedOption(item, choice) {
  const id = choice ? choice.option : item.selected_option
  const byId = item.options.find((o) => o.id === id)
  if (byId || choice || item.source !== 'client_reply') return byId ?? null
  return item.options.find((o) => norm(o.label) === norm(item.value)) ?? null
}

/** Was this point open when the client first wrote? Those stay in the question list. */
export const isQuestion = (item) => item.status !== 'confirmed' || item.source === 'client_reply'

/** Items with the user's recorded choices applied. */
export function applyChoices(items, choices) {
  return items.map((item) => {
    const choice = choices[item.id]
    if (!choice) return item
    const answer = pickedOption(item, choice)?.label ?? choice.answer?.trim()
    if (choice.confirmed && answer) {
      return { ...item, status: 'confirmed', value: answer, source: 'client_choice', selected_option: choice.option ?? null }
    }
    if (item.source !== 'client_reply') return item
    // The user took back an answer that came from the client's reply.
    return { ...item, status: 'missing', value: TBC, quote: null, source: null, selected_option: null }
  })
}

const GROUPS = [
  ['included', 'Included'],
  ['to_be_confirmed', TBC],
  ['later', 'Later'],
]

/**
 * Checklist groups. With `preview`, options that are picked but not confirmed show
 * their effect too, marked as a preview. Without it, only confirmed facts count.
 */
export function buildChecklist(brief, choices, { preview = true, edits = {} } = {}) {
  const items = applyChoices(brief.items, choices)
  const added = new Map()
  const deferred = new Map()
  const settledByOption = new Set() // items whose own label is added or deferred by their option

  for (const item of items) {
    const option = pickedOption(brief.items.find((i) => i.id === item.id), choices[item.id])
    const confirmed = item.status === 'confirmed'
    if (!option || (!confirmed && !preview)) continue
    const effect = { isPreview: !confirmed, itemId: item.id }
    for (const [list, map] of [[option.adds, added], [option.defers, deferred]]) {
      for (const text of list) {
        const key = norm(text)
        if (!key) continue
        // A confirmed effect must not be hidden by a preview of the same line.
        if (!map.has(key) || map.get(key).isPreview) map.set(key, { text, ...effect })
        if (key === norm(item.label)) settledByOption.add(item.id)
      }
    }
  }

  const lines = []
  const push = (key, text, state, itemId, isPreview = false) =>
    lines.push({ key, text: edits[key] ?? text, state, itemId, isPreview })

  const claimed = new Set() // deferred or added texts that already have a line
  const place = (key, text, state, item) => {
    const names = [norm(text), norm(item.label)]
    const hit = names.find((n) => deferred.has(n))
    if (hit) {
      claimed.add(hit)
      const { isPreview } = deferred.get(hit)
      push(`${key}:later`, state === 'included' ? text : item.label, 'later', item.id, isPreview)
      return
    }
    names.forEach((n) => added.has(n) && claimed.add(n))
    push(key, text, state, item.id)
  }

  for (const item of items) {
    if (settledByOption.has(item.id)) continue
    const own = brief.checklist.filter((line) => line.item_id === item.id)
    if (item.status !== 'confirmed') {
      place(`open:${item.id}`, item.label, 'to_be_confirmed', item)
    } else if (item.source === 'request' && own.length) {
      own.forEach((line) => place(`line:${line.id}`, line.text, line.state === 'later' ? 'later' : 'included', item))
    } else {
      place(`value:${item.id}:${item.value}`, `${item.label}: ${item.value}`, 'included', item)
    }
  }
  for (const [key, { text, itemId, isPreview }] of added) {
    if (!deferred.has(key) && !claimed.has(key)) push(`add:${key}`, text, 'included', itemId, isPreview)
  }
  for (const [key, { text, itemId, isPreview }] of deferred) {
    if (!claimed.has(key)) push(`defer:${key}`, text, 'later', itemId, isPreview)
  }

  return GROUPS.map(([state, name]) => ({ state, name, lines: lines.filter((l) => l.state === state) })).filter(
    (group) => group.lines.length,
  )
}

/** Cuts the request into plain and quoted parts. The active quote wins if two overlap. */
export function splitRequest(text, items, quotes, activeId) {
  const marks = []
  const ordered = [...items].sort((a, b) => (b.id === activeId) - (a.id === activeId))
  for (const item of ordered) {
    const quote = quotes[item.id]
    if (!quote) continue
    let start = text.indexOf(quote)
    while (start >= 0 && marks.some((m) => start < m.end && start + quote.length > m.start)) {
      start = text.indexOf(quote, start + 1) // the same words may appear again later
    }
    if (start >= 0) marks.push({ start, end: start + quote.length, item })
  }
  marks.sort((a, b) => a.start - b.start)

  const parts = []
  let at = 0
  for (const { start, end, item } of marks) {
    if (start > at) parts.push({ text: text.slice(at, start) })
    parts.push({ text: text.slice(start, end), item })
    at = end
  }
  if (at < text.length) parts.push({ text: text.slice(at) })
  return parts
}

export const requestQuotes = (brief) =>
  Object.fromEntries(brief.items.filter((i) => i.source === 'request' && i.quote).map((i) => [i.id, i.quote]))

/**
 * Where the button under a question leads. Always the next tab in order; on the last
 * tab, back to the first other question that is still open, or null if there is none.
 */
export function nextStep(questions, activeId) {
  const at = questions.findIndex((item) => item.id === activeId)
  if (at < 0) return null
  if (at + 1 < questions.length) return { id: questions[at + 1].id, label: 'Next question' }
  const open = questions.find((item) => item.status !== 'confirmed' && item.id !== activeId)
  return open ? { id: open.id, label: `Go back to: ${open.label}` } : null
}

export const questionFor = (item) => item.question || `What should we know about “${item.label}”?`

export function proofFor(item) {
  if (item.status === 'confirmed' && item.source === 'client_choice') return 'Recorded as the client’s choice'
  if (item.quote && item.source === 'client_reply') return `Client replied: “${item.quote}”`
  if (item.quote) return `Client wrote: “${item.quote}”`
  return 'The client did not mention this'
}

export function questionsText(items) {
  return items
    .filter((item) => item.status !== 'confirmed')
    .sort((a, b) => a.priority - b.priority)
    .map((item, n) => {
      const options = item.options.map((o, i) => `   ${letter(i)}) ${o.label}: ${o.explanation}`)
      if (options.length) options.push('   Or: Not sure')
      return [`${n + 1}. ${questionFor(item)}`, ...options].join('\n')
    })
    .join('\n\n')
}

export function briefText(brief, groups) {
  const lists = groups
    .map((g) => [g.name.toUpperCase(), ...g.lines.filter((l) => l.text.trim()).map((l) => `- ${l.text.trim()}`)])
    .filter((g) => g.length > 1)
    .map((g) => g.join('\n'))
  return ['PROJECT BRIEF', brief.summary, ...lists].filter(Boolean).join('\n\n')
}

export const letter = (index) => String.fromCharCode(65 + index)

/**
 * Takes in the brief that /api/reply returned. Items the user had confirmed keep their
 * original form plus the choice, so the tick can still be undone. Items answered by the
 * reply drop the old choice.
 */
export function mergeReply(brief, choices, returned) {
  const before = new Map(brief.items.map((item) => [item.id, item]))
  const nextChoices = { ...choices }
  const items = returned.items.map((item) => {
    if (item.source === 'client_choice' && choices[item.id]) return before.get(item.id)
    const old = before.get(item.id)
    const answered = item.source === 'client_reply' && (old?.source !== 'client_reply' || old.value !== item.value)
    if (answered) delete nextChoices[item.id]
    return item
  })
  return { brief: { ...returned, items }, choices: nextChoices }
}
