import { useApi } from './api.ts'
import type { RatingSummary } from './api.ts'
import { Loading, Message } from './parts.tsx'

/** Results from real lecturers. Updates by itself as ratings arrive. */
export default function RatingResults() {
  const { data, error } = useApi<RatingSummary>('/ratings')
  if (error) return <Message kind="error">{error}</Message>
  if (!data) return <Loading />

  function download() {
    const lines = ['lecturer,topic,rating,system_score,closest_paper',
      ...data!.rows.map((r) => [r.lecturer, r.topic, r.rating, r.system_score, r.closest_paper].join(','))]
    const link = document.createElement('a')
    link.href = URL.createObjectURL(new Blob([lines.join('\n')], { type: 'text/csv' }))
    link.download = 'lecturer-ratings.csv'
    link.click()
    setTimeout(() => URL.revokeObjectURL(link.href), 1000)
  }
  return (
    <section className="sv-card">
      <h2>Lecturer ratings</h2>
      {!data.ratings
        ? <p>No ratings yet. Open the Lecturers tab, get a code for each lecturer, and send it with the <a href="/lecturer.html">lecturer page</a> address.</p>
        : <>
            <p>{data.ratings} ratings from {data.lecturers} {data.lecturers === 1 ? 'lecturer' : 'lecturers'}. Lecturers did not see the system’s scores.</p>
            {data.lecturers < 5 && <Message kind="warning">Ratings from at least 5 lecturers are needed before you draw conclusions.</Message>}
            <div className="sv-scroll"><table>
              <thead><tr><th>Method</th><th>Topics in the wrong order (lower is better, 0.5 is guessing)</th><th>95% range</th></tr></thead>
              <tbody>{data.methods.map((m) => <tr key={m.name}><td>{m.name}</td><td>{m.error.toFixed(3)}</td>
                <td>{m.low === null || m.high === null ? 'Needs 5 lecturers' : `${m.low.toFixed(2)} to ${m.high.toFixed(2)}`}</td></tr>)}</tbody>
            </table></div>
            <h4>System score for each rating. It should rise from 1 to 5.</h4>
            <div className="sv-scroll"><table>
              <thead><tr><th>Lecturer’s rating</th><th>Number of ratings</th><th>Average system score</th></tr></thead>
              <tbody>{data.by_rating.map((r) => <tr key={r.rating}><td>{r.rating}</td><td>{r.count}</td><td>{r.average_score ?? 'None'}</td></tr>)}</tbody>
            </table></div>
            <div className="sv-actions"><button onClick={download}>Download ratings without names (CSV)</button></div>
          </>}
    </section>
  )
}
