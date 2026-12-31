import { useEffect, useRef, useState } from 'react'
import { analyzeRequest, isAwake, wakeServer } from './api.js'
import Background from './components/Background.jsx'
import PasteScreen from './components/PasteScreen.jsx'
import ReviewScreen from './components/ReviewScreen.jsx'
import { ErrorScreen, LoadingScreen, WakingScreen } from './components/StatusScreens.jsx'

export default function App() {
  const [screen, setScreen] = useState('paste')
  const [text, setText] = useState('')
  const [brief, setBrief] = useState(null)
  const [error, setError] = useState(null)
  const [serverAsleep, setServerAsleep] = useState(false)
  const main = useRef(null)

  // Wake the server as soon as the page opens, while the user is still pasting.
  useEffect(() => {
    const slow = setTimeout(() => setServerAsleep(true), 1500)
    wakeServer()
      .catch(() => {}) // Analyse tries again and shows the error if it still fails
      .finally(() => {
        clearTimeout(slow)
        setServerAsleep(false)
      })
    return () => clearTimeout(slow)
  }, [])

  function show(next) {
    setScreen(next)
    window.scrollTo(0, 0)
    main.current?.focus({ preventScroll: true })
  }

  async function analyse() {
    try {
      if (!isAwake()) {
        show('waking')
        await wakeServer()
      }
      show('loading')
      setBrief(await analyzeRequest(text))
      show('review')
    } catch (err) {
      setError(err)
      show('error')
    }
  }

  return (
    <main ref={main} tabIndex={-1} className={`app app-${screen}`}>
      <Background />
      <div className="page">
        {screen === 'paste' && (
          <PasteScreen text={text} onText={setText} onAnalyse={analyse} serverAsleep={serverAsleep} />
        )}
        {screen === 'waking' && <WakingScreen text={text} />}
        {screen === 'loading' && <LoadingScreen />}
        {screen === 'error' && (
          <ErrorScreen error={error} text={text} onRetry={analyse} onEdit={() => show('paste')} />
        )}
        {screen === 'review' && <ReviewScreen initialBrief={brief} onStartAgain={() => show('paste')} />}
      </div>
    </main>
  )
}
