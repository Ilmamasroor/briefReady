import { describe, expect, it } from 'vitest'
import {
  NOT_SURE, applyChoices, briefText, buildChecklist, countChars, mergeReply, nextStep, questionsText, requestQuotes, splitRequest,
} from './brief.js'

const item = (id, label, status, more = {}) => ({
  id, label, status, category: 'feature', value: 'To be confirmed', quote: null, question: null, options: [],
  selected_option: null, priority: 2, source: more.quote ? 'request' : null, ...more,
})
const brief = {
  request_text: 'A modern website with a blog, quickly. Did I say quickly?',
  summary: 'A website.',
  mode: 'ai',
  items: [
    item('i1', 'Website', 'confirmed', { value: 'A website', quote: 'website' }),
    item('i2', 'Deadline', 'unclear', {
      category: 'date', quote: 'quickly', question: 'When?', priority: 1,
      options: [
        { id: 'a', label: '1 week', explanation: 'Core only', adds: [], defers: ['Blog'] },
        { id: 'b', label: '4 weeks', explanation: 'Full list', adds: ['Training'], defers: [] },
      ],
    }),
    item('i3', 'Blog', 'confirmed', { value: 'A blog', quote: 'a blog' }),
    item('i4', 'Meaning of "modern"', 'unclear', { quote: 'modern' }),
  ],
  checklist: [
    { id: 'c1', text: 'A website', state: 'included', item_id: 'i1' },
    { id: 'c2', text: 'A blog', state: 'included', item_id: 'i3' },
  ],
}
const lines = (groups) => Object.fromEntries(groups.map((g) => [g.state, g.lines.map((l) => l.text + (l.isPreview ? ' *' : ''))]))
const pick = (option, confirmed = false) => ({ i2: { option, answer: '', confirmed } })

describe('confirming', () => {
  it('only previews a picked option until the client chose it', () => {
    expect(applyChoices(brief.items, pick('a'))[1].status).toBe('unclear')
    expect(applyChoices(brief.items, pick('a', true))[1]).toMatchObject({
      status: 'confirmed', value: '1 week', source: 'client_choice', selected_option: 'a',
    })
  })
  it('never confirms "Not sure" or an empty answer', () => {
    expect(applyChoices(brief.items, pick(NOT_SURE, true))[1].status).toBe('unclear')
    const blank = { i4: { option: null, answer: '  ', confirmed: true } }
    expect(applyChoices(brief.items, blank)[3].status).toBe('unclear')
  })
  it('records a typed answer when there are no options', () => {
    const typed = { i4: { option: null, answer: 'Dark colours', confirmed: true } }
    expect(applyChoices(brief.items, typed)[3]).toMatchObject({ status: 'confirmed', value: 'Dark colours' })
  })
})

describe('checklist', () => {
  it('keeps open points under To be confirmed', () => {
    expect(lines(buildChecklist(brief, {}))).toEqual({
      included: ['A website', 'A blog'], to_be_confirmed: ['Deadline', 'Meaning of "modern"'],
    })
  })
  it('moves a line to Later as a preview, and leaves previews out of the final brief', () => {
    expect(lines(buildChecklist(brief, pick('a')))).toMatchObject({ included: ['A website'], later: ['A blog *'] })
    const final = lines(buildChecklist(brief, pick('a'), { preview: false }))
    expect(final.included).toContain('A blog')
    expect(final.later).toBeUndefined()
  })
  it('shows what a confirmed option adds', () => {
    expect(lines(buildChecklist(brief, pick('b', true))).included).toEqual([
      'A website', 'Deadline: 4 weeks', 'A blog', 'Training',
    ])
  })
  it('keeps edits', () => {
    const groups = buildChecklist(brief, {}, { edits: { 'line:c1': 'A shop website' } })
    expect(briefText(brief, groups)).toContain('- A shop website')
  })
})

describe('request text', () => {
  const quotes = requestQuotes(brief)
  it('never changes the client’s words', () => {
    for (const id of ['i1', 'i2', 'i3', 'i4']) {
      expect(splitRequest(brief.request_text, brief.items, quotes, id).map((p) => p.text).join('')).toBe(brief.request_text)
    }
  })
  it('always highlights the active quote when quotes overlap', () => {
    const items = [...brief.items, item('i5', 'Look', 'unclear', { quote: 'modern website' })]
    const parts = splitRequest(brief.request_text, items, requestQuotes({ items }), 'i5')
    expect(parts.find((p) => p.item?.id === 'i5').text).toBe('modern website')
    expect(parts.some((p) => p.item?.id === 'i1')).toBe(false)
  })
  it('counts characters like the backend', () => expect(countChars('  hi 👋 ')).toBe(4))
})

describe('copied questions', () => {
  it('lists open points, most important first', () => {
    const text = questionsText(brief.items)
    expect(text.startsWith('1. When?\n   A) 1 week: Core only')).toBe(true)
    expect(text).toContain('Or: Not sure')
    expect(text).not.toContain('Website')
  })
})

describe('client reply', () => {
  const answered = { ...brief.items[1], status: 'confirmed', value: '4 weeks', quote: '4 weeks', source: 'client_reply' }
  it('uses the reply over an earlier pick', () => {
    const returned = { ...brief, items: [brief.items[0], answered, ...brief.items.slice(2)] }
    const merged = mergeReply(brief, pick('a'), returned)
    expect(merged.choices).toEqual({})
    expect(lines(buildChecklist(merged.brief, merged.choices)).included).toContain('Training')
  })
  it('lets the user untick a choice made before the reply', () => {
    const choices = pick('a', true)
    const merged = mergeReply(brief, choices, { ...brief, items: applyChoices(brief.items, choices) })
    expect(applyChoices(merged.brief.items, merged.choices)[1].status).toBe('confirmed')
    expect(applyChoices(merged.brief.items, {})[1].status).toBe('unclear')
  })
})

describe('next question button', () => {
  const list = (...statuses) => statuses.map((status, i) => ({ id: `q${i + 1}`, label: `Q${i + 1}`, status }))
  it('goes to the next tab in order, even if that one is confirmed', () => {
    expect(nextStep(list('unclear', 'confirmed', 'missing'), 'q1')).toEqual({ id: 'q2', label: 'Next question' })
  })
  it('names the open question it goes back to from the last tab', () => {
    expect(nextStep(list('confirmed', 'missing', 'unclear'), 'q3')).toEqual({ id: 'q2', label: 'Go back to: Q2' })
  })
  it('disappears on the last tab when no other question is open', () => {
    expect(nextStep(list('confirmed', 'confirmed', 'unclear'), 'q3')).toBeNull()
    expect(nextStep(list('unclear'), 'q1')).toBeNull()
  })
})
