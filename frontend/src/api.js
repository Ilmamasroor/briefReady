const BASE = (import.meta.env.VITE_API_URL || 'http://localhost:8000').replace(/\/+$/, '')

const WAKE_LIMIT = 90_000 // a sleeping Render service takes about a minute
const AWAKE_FOR = 10 * 60_000 // it sleeps after 15 idle minutes

export class ApiError extends Error {
  constructor(message, status = 0) {
    super(message)
    this.status = status
  }
}

async function request(path, body, timeout) {
  let response
  try {
    response = await fetch(BASE + path, {
      ...(body && {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      }),
      signal: AbortSignal.timeout(timeout),
    })
  } catch (error) {
    throw new ApiError(
      error.name === 'TimeoutError' ? 'The server took too long to answer.' : 'We could not reach the server.',
    )
  }
  const data = await response.json().catch(() => null)
  if (!response.ok || !data) {
    const message = typeof data?.error === 'string' ? data.error : 'Something went wrong on our side.'
    throw new ApiError(message, response.status)
  }
  lastSeen = Date.now()
  return data
}

let lastSeen = 0
let waking = null

export const isAwake = () => Date.now() - lastSeen < AWAKE_FOR

/** Calls /health until the server answers. Calls made at the same time share one attempt. */
export function wakeServer() {
  if (isAwake()) return Promise.resolve()
  waking ??= (async () => {
    const stopAt = Date.now() + WAKE_LIMIT
    for (;;) {
      try {
        await request('/health', null, 30_000)
        return
      } catch (error) {
        if (Date.now() + 2000 > stopAt) throw error
        await new Promise((resolve) => setTimeout(resolve, 2000))
      }
    }
  })().finally(() => {
    waking = null
  })
  return waking
}

export const analyzeRequest = (text) => request('/api/analyze', { text }, 90_000)

export const sendReply = (brief, reply) => request('/api/reply', { brief, reply }, 90_000)
