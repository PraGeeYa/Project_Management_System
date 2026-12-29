import RatingResults from './RatingResults.tsx'
import { featureName } from './api.ts'
import type { Overview } from './api.ts'

const METHOD = (name: string) => name.startsWith('Only ') ? `Only "${featureName(name.slice(5)).toLowerCase()}"` : name
const percent = (n: number) => `${Math.round(n * 100)}%`

export default function ResultsTab({ overview: { model, weights } }: { overview: Overview }) {
  const test = model.allocation_test
  const repair = model.repair_test
  const total = Object.values(weights).reduce((a, b) => a + b, 0)
  const errors = Object.entries(model.expert_ratings_error).sort((a, b) => a[1].error - b[1].error)
  return (
    <>
      <RatingResults />
      <section className="sv-card">
        <h2>1. Can the model find the real expert?</h2>
        <p>We hid {model.hidden_papers} papers by {model.researchers} real researchers and asked who wrote them. Higher is better.</p>
        <div className="sv-scroll"><table>
          <thead><tr><th>Method</th><th>Correct first choice</th><th>In the top 3</th><th>nDCG@5</th></tr></thead>
          <tbody>{Object.entries(model.find_the_author).map(([name, m]) => (
            <tr key={name} className={name === 'Our model' ? 'ours' : ''}><td>{METHOD(name)}</td>
              <td>{percent(m['Top-1'])}</td><td>{percent(m['Top-3'])}</td><td>{m['nDCG@5'].toFixed(2)}</td></tr>
          ))}</tbody>
        </table></div>
      </section>
      <section className="sv-card">
        <h2>2. Does it agree with experts' own ratings?</h2>
        <p>Share of wrongly ordered papers. Lower is better. The ranges overlap, so small differences are not proof.</p>
        <div className="sv-scroll"><table>
          <thead><tr><th>Method</th><th>Error</th><th>95% range</th></tr></thead>
          <tbody>{errors.map(([name, m]) => (
            <tr key={name} className={name === 'Our model' ? 'ours' : ''}><td>{METHOD(name)}</td>
              <td>{m.error.toFixed(3)}</td><td>{m.low.toFixed(2)} to {m.high.toFixed(2)}</td></tr>
          ))}</tbody>
        </table></div>
      </section>
      {test && <section className="sv-card">
        <h2>3. Is deciding together better than one by one?</h2>
        <p>{test.trials} tests with {test.projects} projects and {test.researchers} real researchers, {test.places_each} places each.</p>
        <div className="sv-scroll"><table>
          <thead><tr><th>Method</th><th>Total match value</th><th>Average score</th><th>Workload spread (lower is fairer)</th></tr></thead>
          <tbody>{Object.entries(test.results).map(([name, m]) => (
            <tr key={name}><td>{name}</td><td>{Math.round(m.total_value)}</td>
              <td>{m.average_supervisor_score.toFixed(1)}</td><td>{m.workload_spread.toFixed(3)}</td></tr>
          ))}</tbody>
        </table></div>
      </section>}
      {repair && <section className="sv-card">
        <h2>4. What is the best way to repair a plan?</h2>
        <p>{repair.trials} tests. A full plan was made for {repair.projects} projects and {repair.researchers} real researchers, then {repair.leaving} busy supervisors left. Examiner places are counted over 4 evaluations.</p>
        <div className="sv-scroll"><table>
          <thead><tr><th>Method</th><th>Other teams moved</th><th>Examiner places lost</th><th>New supervisors’ score</th><th>Total match value</th></tr></thead>
          <tbody>{Object.entries(repair.results).map(([name, m]) => (
            <tr key={name} className={name === 'our repair' ? 'ours' : ''}><td>{name}</td><td>{m.other_teams_moved.toFixed(1)}</td><td>{m.examiners_lost.toFixed(1)}</td>
              <td>{m.broken_teams_score.toFixed(1)}</td><td>{Math.round(m.total_value)}</td></tr>
          ))}</tbody>
        </table></div>
      </section>}
      <section className="sv-card">
        <h2>What the model learned</h2>
        <ul className="sv-bars">{Object.entries(weights).map(([name, w]) => (
          <li key={name}><span>{featureName(name)}</span>
            <span className="track"><span className="bar" style={{ width: percent(w / total) }} /></span>
            <strong>{percent(w / total)}</strong></li>
        ))}</ul>
      </section>
    </>
  )
}
