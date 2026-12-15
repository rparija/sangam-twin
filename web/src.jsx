import React, { useState } from 'react';
import { createRoot } from 'react-dom/client';
import './style.css';

const metrics = {
  evacuated: 'Evacuated containers', completion_rate_pct: 'Completed (%)', backlog: 'Backlog',
  cohort_hours_through_cutoff: 'Time in yard through cutoff (h per workload container)',
  dwell_hours: 'Completed-container dwell (h)', empty_km_per_evacuation: 'Empty km per evacuation',
  truck_wait_minutes: 'Truck waiting (min)', truck_turnaround_minutes: 'Truck turnaround (min)',
  port_to_cfs_hours: 'Road transit to CFS (h)',
  missed_pickups: 'Missed pickups', missed_rail: 'Missed rail connections', empty_km: 'Empty travel (km)',
  constraint_violations: 'Constraint violations', solver_ms: 'Solver time (ms)',
};
const hour = tick => `${tick / 2} h`;

function App() {
  const [state, setState] = useState(null);
  const [results, setResults] = useState(null);
  const [severity, setSeverity] = useState(4);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [seed, setSeed] = useState(1444);
  const [size, setSize] = useState(40);
  const query = new URLSearchParams({ seed, size, severity });
  const exportQuery = results ? new URLSearchParams({ ...Object.fromEntries(query), run_id: results.run_id }) : query;
  const phase = state?.phase;

  async function load(endpoint, save) {
    setBusy(true);
    setError('');
    try {
      const response = await fetch(`/api/${endpoint}`);
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || `HTTP ${response.status}`);
      save(data);
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  const jump = next => load(`scenario?${query}&phase=${next}`, setState);
  const reset = () => { setState(null); setResults(null); };
  return <main>
    <header><div className="brand">SANGAM <span>Stage 2 · DT26-1444</span></div><h1>JNPA trailer-shortage recovery</h1>
      <p>Simulated operational workload calibrated against published JNPA logistics statistics.</p>
      <p>Calibration covers aggregate port-to-CFS transit. Individual moves and yard records are synthetic.</p></header>
    <section aria-label="Scenario controls">
      <div className="inputs">
        <label>Seed<input type="number" value={seed} disabled={busy} onChange={e => { setSeed(e.target.value); reset(); }}/></label>
        <label>Containers<input type="number" min="1" max="60" value={size} disabled={busy} onChange={e => { setSize(e.target.value); reset(); }}/></label>
        <label>Unavailable crews<select value={severity} disabled={busy} onChange={e => { setSeverity(e.target.value); reset(); }}>
          {[0,1,2,3,4,5].map(n => <option key={n}>{n}</option>)}</select></label>
      </div>
      <div className="actions">
        <button disabled={busy} onClick={() => jump('start')}>Start conventional plan</button>
        <button disabled={busy || phase !== 'start'} onClick={() => jump('shortage')}>Trigger shortage</button>
        <button disabled={busy || phase !== 'shortage'} onClick={() => jump('plan')}>Plan SANGAM recovery</button>
        <button disabled={busy || phase !== 'plan'} onClick={() => jump('execute')}>Execute recovery</button>
        <button disabled={busy} onClick={() => load(`results?${query}`, setResults)}>Compare three policies</button>
      </div>
      <div role="status">{busy && 'Running simulation…'}{error && `Request failed. ${error}`}</div>
    </section>
    {state && <section aria-label="Simulation state">
      <h2>Operations at {hour(state.tick)}</h2>
      <div className="stats">
        {[[state.metrics.evacuated,'Evacuated'],[state.metrics.backlog,'Yard backlog'],[state.available_crews,'Available crew capacity'],
          [state.metrics.missed_pickups,'Missed pickups'],[state.metrics.missed_rail,'Missed rail connections']].map(([value,label]) =>
          <div key={label}><strong>{value}</strong><span>{label}</span></div>)}
      </div>
      <details open={phase === 'plan'}><summary>Dispatch, appointment and rail plan · {state.solver_status}</summary>
        <div className="table"><table><thead><tr><th>Container</th><th>Release from holding</th><th>Gate window / rail departure</th><th>Assignment</th></tr></thead>
        <tbody>{state.plan.map(m => <tr key={m.container}><td>JN-{m.container + 1}</td><td>{m.rail ? '—' : hour(m.tick)}</td>
          <td>{m.rail ? hour(m.tick) : `${hour(m.tick)}–${hour(m.tick + 1)}`}</td><td>{m.rail ? 'Rail to inland ICD' : `Trailer ${m.trailer + 1} / driver ${m.driver + 1}`}</td></tr>)}</tbody></table>
        {!state.plan.length && <p>No pending moves in this planning window.</p>}</div>
      </details>
      <details><summary>Containers and booked appointments</summary><div className="table"><table><thead><tr><th>Container</th><th>State</th><th>Booked pickup</th><th>Original rail connection</th></tr></thead>
        <tbody>{state.containers.map(c => <tr key={c.id}><td>JN-{c.id + 1}</td><td>{c.state}</td><td>{hour(c.appointment)}</td><td>{c.rail_eligible ? hour(c.rail_due) : 'Road only'}</td></tr>)}</tbody></table></div></details>
      <details><summary>Operational timeline</summary><div className="table"><table><thead><tr><th>Elapsed</th><th>Backlog</th><th>Holding area</th><th>Departures</th></tr></thead>
        <tbody>{state.history.map(r => <tr key={r.tick}><td>{hour(r.tick)}</td><td>{r.backlog}</td><td>{r.holding}</td><td>{r.departures}</td></tr>)}</tbody></table></div></details>
      <details><summary>Executed movements</summary><div className="table"><table><thead><tr><th>Container</th><th>Movement time</th><th>Handling</th><th>Destination</th><th>Road crew</th></tr></thead><tbody>
        {state.executed.map(m => <tr key={m.container}><td>JN-{m.container + 1}</td><td>{hour(m.tick)}</td><td>{m.handling}</td><td>{m.destination}</td><td>{m.rail ? '—' : `${m.trailer + 1} / ${m.driver + 1}`}</td></tr>)}
      </tbody></table></div></details>
    </section>}
    {results && <section><h2>Paired experiment</h2><p>Demo run {results.run_id}. Means across seeds {results.scenario.seeds.join(', ')}. Cells show mean ± sample SD and percentage change from conventional where defined.</p>
      <p>Fixed-cohort time includes unfinished containers through hour 24. Truck waiting runs from dispatch readiness to gate service start for executed road moves, including remote waiting.</p>
      <p>Single August port-to-CFS aggregate check {results.calibration.report_holdout_hours} h. Absolute simulation gap {results.calibration.simulated_conventional_absolute_error_hours ?? '—'} h.</p>
      <div className="table"><table><thead><tr><th>Metric</th>{Object.entries(results.policies).map(([policy,name]) => <th key={policy}>{name}</th>)}</tr></thead>
      <tbody>{Object.entries(metrics).map(([key,label]) => <tr key={key}><th scope="row">{label}</th>{Object.keys(results.policies).map(policy => {
        const row = results.summary[policy][key];
        return <td key={policy}>{row.mean ?? '—'}{row.sd != null && ` ± ${row.sd}`}{policy !== 'A' && row.pct_vs_a != null && <small>{row.pct_vs_a > 0 ? '+' : ''}{row.pct_vs_a}%</small>}</td>;
      })}</tr>)}</tbody></table></div>
      <p className="downloads"><a href={`/api/results.csv?${exportQuery}`} download={`${results.run_id}.csv`}>CSV</a><a href={`/api/results?${exportQuery}`} download={`${results.run_id}.json`}>JSON</a><a href={`/api/comparison.html?${exportQuery}`}>Comparison chart</a></p>
    </section>}
  </main>;
}

createRoot(document.getElementById('root')).render(<App />);
