function Status({ title, message, arches, moving, children }) {
  return (
    <>
      <div className="logo">BriefReady</div>
      <section className="glass status" role={moving ? 'status' : 'alert'}>
        <div className={moving ? 'arches moving' : 'arches'} aria-hidden="true">
          {arches.map((height, i) => (
            <span key={i} style={{ height }} />
          ))}
        </div>
        <h1>{title}</h1>
        <p>{message}</p>
        {children}
      </section>
    </>
  )
}

const Quoted = ({ text }) => <div className="field quoted">{text}</div>

export const LoadingScreen = () => (
  <Status title="Reading the message" message="This usually takes a few seconds." arches={[44, 68, 92]} moving>
    <ol className="steps">
      <li>Find what the client asked for</li>
      <li>Check every quote against their words</li>
      <li>Write the questions</li>
    </ol>
  </Status>
)

export const WakingScreen = ({ text }) => (
  <Status
    title="Waking up the server"
    message="The first visit can take about a minute. Your message is safe on this page."
    arches={[92, 58, 34]}
    moving
  >
    <Quoted text={text} />
  </Status>
)

export const ErrorScreen = ({ error, text, onRetry, onEdit }) => (
  <Status
    title="We could not analyse this"
    message={`${error.message.replace(/\.$/, '')}. Your message is still here, so you can try again.`}
    arches={[92, 34, 62]}
  >
    <Quoted text={text} />
    <div className="row">
      <button type="button" className="button primary large" onClick={onRetry}>
        Try again
      </button>
      <button type="button" className="button large" onClick={onEdit}>
        Edit the message
      </button>
    </div>
  </Status>
)
