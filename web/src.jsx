import React, { useEffect, useMemo, useState } from 'react';
import { createRoot } from 'react-dom/client';
import '@fontsource/barlow/latin-400.css';
import '@fontsource/barlow/latin-500.css';
import '@fontsource/barlow/latin-600.css';
import '@fontsource/barlow-semi-condensed/latin-500.css';
import '@fontsource/barlow-semi-condensed/latin-600.css';
import './style.css';

const STEPS = [
  { key: 'start', title: 'Normal operations', action: 'Start normal operations', wait: 'a few seconds', note: 'Hours 0 to 2. All six crews work the booked day.' },
  { key: 'shortage', title: 'Shortage', action: 'Trigger the shortage', wait: 'a few seconds', note: 'Hours 2 to 5. Crews drop out. Conventional dispatch carries on.' },
  { key: 'plan', title: 'Recovery plan', action: 'Plan the recovery', wait: 'about 10 seconds', note: 'Hour 5. SANGAM plans the next five hours.' },
  { key: 'execute', title: 'Hour 24', action: 'Run the plan to hour 24', wait: 'about 30 seconds', note: 'The plan is executed and remade every 30 minutes.' },
];
const SERIES = { A: { name: 'Conventional', color: '#8a94a0' }, B: { name: 'Independent', color: '#e0862b' }, C: { name: 'SANGAM joint', color: '#0a9a82' } };
const HEADLINE = [
  ['evacuated', 'Containers evacuated by hour 24', 1, ''],
  ['on_time_pickups_pct', 'Booked pickups served by the end of their window', 1, '%'],
  ['truck_wait_cohort_minutes', 'Mean truck wait, all booked trucks', 0, ' min'],
  ['longest_truck_wait_minutes', 'Longest truck wait', 0, ' min'],
  ['cohort_hours_through_cutoff', 'Yard time per container, to hour 24', 2, ' h'],
  ['empty_km', 'Empty travel', 1, ' km'],
];
const LIVE = [...HEADLINE, ['missed_pickups', 'Pickups that missed their window', 1, ''], ['missed_rail', 'Missed rail connections', 1, ''],
  ['constraint_violations', 'Constraint violations', 0, ''], ['solver_ms', 'Solver time', 0, ' ms']];

const hour = tick => `${tick / 2} h`;
const show = (value, digits = 0, unit = '') => value == null ? '–' : `${Number(value).toFixed(digits)}${unit}`;
const signed = (value, digits = 1, unit = '') => value == null ? '' : `${value > 0 ? '+' : value < 0 ? '−' : ''}${Math.abs(value).toFixed(digits)}${unit}`;
const hoursOf = minutes => minutes == null ? '–' : `${(Math.round(minutes / 6) / 10).toFixed(1)} h`;
const count = value => Number(value).toLocaleString('en-US');
// The study tables average each workload's longest wait, so the label says so.
const across = (key, label, workloads) => key === 'longest_truck_wait_minutes' ? `${label}, average of ${workloads} workloads` : label;
const worst = (runs, policy) => Math.max(...runs.filter(run => run.policy === policy).map(run => run.longest_truck_wait_minutes));
const IDLE_MODEL = { crews: 6, gates: 2, holding_slots: 5, rail_capacity: 4, rail_departures: [12, 20, 28, 36, 44], shortage_start: 4, shortage_end: 26, recovery_start: 10, window: 2 };
const idle = (size, severity) => ({ idle: true, tick: 0, horizon: 48, severity: Number(severity), model: IDLE_MODEL, history: [], executed: [], plan: [],
  containers: Array.from({ length: Number(size) || 0 }, () => ({ state: 'awaiting arrival' })),
  crews: Array.from({ length: 6 }, (_, id) => ({ id, state: 'available' })), metrics: { evacuated: 0, missed_pickups: 0 } });

async function request(path, onBusyServer) {
  for (let attempt = 1; ; attempt += 1) {
    const response = await fetch(`/api/${path}`);
    let data = null;
    try { data = await response.json(); } catch { data = null; }
    if (response.status === 503 && attempt <= 30) {
      onBusyServer?.(attempt);
      await new Promise(done => setTimeout(done, 4000));
      continue;
    }
    if (!response.ok || data === null) throw new Error(data?.error || `The server answered ${response.status}. Try again.`);
    return data;
  }
}

function App() {
  const [seed, setSeed] = useState(1444);
  const [size, setSize] = useState(40);
  const [severity, setSeverity] = useState(4);
  const [state, setState] = useState(null);
  const [live, setLive] = useState(null);
  const [frozen, setFrozen] = useState(undefined);
  const [busy, setBusy] = useState('');
  const [error, setError] = useState('');
  const query = new URLSearchParams({ seed, size, severity });
  const done = state ? STEPS.findIndex(step => step.key === state.phase) : -1;
  const next = STEPS[done + 1];

  useEffect(() => { request('submission').then(setFrozen).catch(() => setFrozen(null)); }, []);

  async function run(label, path, save) {
    setBusy(label);
    setError('');
    try {
      save(await request(path, attempt => setBusy(`Another visitor is running a simulation. Waiting for the server (try ${attempt}).`)));
    } catch (problem) {
      setError(problem.message);
    } finally {
      setBusy('');
    }
  }
  const advance = () => run(`${next.title}: takes ${next.wait}.`, `scenario?${query}&phase=${next.key}`, setState);
  const compareLive = () => run('Running three policies on three workloads. This takes one to two minutes on the free server.', `results?${query}`, setLive);
  const reset = () => { setState(null); setLive(null); setError(''); };
  const change = setter => event => { setter(event.target.value); reset(); };

  return <main>
    <header>
      <div className="mast">
        <p className="brand">SANGAM</p>
        <p className="entry">NLDSL DigiTwin Grand Challenge, Stage 2, entry DT26-1444</p>
      </div>
      <h1>Multimodal logistics digital twin</h1>
      <p className="lede">Recovery from a trailer-driver shortage at a JNPA-inspired terminal. The workload is synthetic. Port-to-CFS travel time is calibrated to published LDB figures.</p>
      <nav aria-label="Evidence">
        <a href="#submission">Submission results</a>
        {frozen?.zip && <a href={frozen.zip}>Evidence ZIP</a>}
        {frozen?.video && <a href={frozen.video}>Walkthrough video</a>}
        <a href="#model">How the model works</a>
      </nav>
    </header>

    <section className="run" aria-label="Scenario">
      <div className="inputs">
        <label>Workload seed<input type="number" value={seed} disabled={!!busy} onChange={change(setSeed)}/></label>
        <label>Containers<input type="number" min="1" max="60" value={size} disabled={!!busy} onChange={change(setSize)}/></label>
        <label>Crews unavailable<select value={severity} disabled={!!busy} onChange={change(setSeverity)}>
          {[0, 1, 2, 3, 4, 5].map(n => <option key={n} value={n}>{n} of 6</option>)}</select></label>
      </div>
      <ol className="steps">
        {STEPS.map((step, index) => <li key={step.key} className={index <= done ? 'done' : index === done + 1 ? 'next' : ''}
          aria-current={index === done ? 'step' : undefined}><span>{index + 1}</span>{step.title}</li>)}
      </ol>
      <div className="actions">
        {next ? <button className="primary" disabled={!!busy} onClick={advance}>{next.action}</button>
          : <button className="primary" disabled={!!busy} onClick={reset}>Start again</button>}
        {state && next && <button disabled={!!busy} onClick={reset}>Start again</button>}
        <p role="status" className={error ? 'problem' : ''}>{error || busy || (next ? next.note : 'Hour 24 reached. Compare with conventional dispatch below.')}</p>
      </div>
    </section>

    <Board state={state || idle(size, severity)}/>
    {state?.phase === 'plan' && <Plan state={state}/>}
    {state?.phase === 'execute' && <Outcome state={state} frozen={frozen} seed={Number(seed)} size={Number(size)} severity={Number(severity)}/>}

    <Submission frozen={frozen}/>

    <section aria-labelledby="live-title">
      <h2 id="live-title">Live comparison on this server</h2>
      <p className="note">Runs conventional, independent and joint planning on three workloads starting at the seed above. These are exploratory. The submission figures are the ten-workload run above.</p>
      <button disabled={!!busy} onClick={compareLive}>Run the live comparison</button>
      {live && <LiveTable live={live} query={query}/>}
    </section>

    <Model frozen={frozen}/>
  </main>;
}

function Board({ state }) {
  const tally = name => state.containers.filter(c => c.state === name).length;
  const inYard = tally('awaiting release') + tally('ready') + tally('in holding area');
  const sent = name => state.executed.filter(m => m.destination === name).length;
  const last = state.history[state.history.length - 1];
  const train = state.model.rail_departures.find(t => t >= state.tick);
  const booked = train == null ? 0 : Math.min(state.model.rail_capacity,
    state.containers.filter(c => c.rail_eligible && c.state !== 'evacuated' && c.rail_due <= train).length);
  const crewsFree = state.crews.filter(c => c.state !== 'unavailable').length;
  const tiles = [[hour(state.tick), 'Simulated time'], [inYard, 'Containers in yard'], [state.metrics.evacuated, 'Evacuated'],
    [`${crewsFree} of ${state.model.crews}`, 'Crews in service'], [state.metrics.missed_pickups, 'Missed pickup windows']];
  return <section className="board" aria-label="Digital twin state">
    <div className="tiles">{tiles.map(([value, label]) => <div key={label}><strong>{value}</strong><span>{label}</span></div>)}</div>
    <figure>
      <figcaption>{state.idle ? 'The twin before the run starts' : `Twin state at ${hour(state.tick)}`}</figcaption>
      <div className="wide"><svg viewBox="0 0 1120 250" role="img" aria-label={`Yard ${inYard} containers, holding area ${tally('in holding area')}, ${crewsFree} crews in service`}>
        <g className="node"><rect x="1" y="30" width="238" height="190"/><text x="18" y="58" className="t">Yard</text>
          <text x="18" y="112" className="big">{inYard}</text><text x="92" y="98" className="s">containers</text><text x="92" y="114" className="s">on the ground</text>
          <text x="18" y="150" className="s">{tally('ready')} ready for pickup</text>
          <text x="18" y="172" className="s">{tally('awaiting release')} awaiting release</text>
          <text x="18" y="194" className="s">{tally('awaiting arrival')} not yet arrived</text></g>
        <path className="flow" d="M239 125H289"/><path className="tip" d="M289 125l-9 -5v10z"/>
        <g className="node"><rect x="289" y="70" width="176" height="110"/><text x="304" y="98" className="t">Holding area</text>
          {Array.from({ length: state.model.holding_slots }, (_, i) => <rect key={i} className={i < tally('in holding area') ? 'slot on' : 'slot'} x={304 + i * 26} y="112" width="20" height="20"/>)}
          <text x="304" y="160" className="s">{tally('in holding area')} of {state.model.holding_slots} slots in use</text></g>
        <path className="flow" d="M465 125H515"/><path className="tip" d="M515 125l-9 -5v10z"/>
        <g className="node"><rect x="515" y="70" width="170" height="110"/><text x="530" y="98" className="t">Gate</text>
          <text x="530" y="138" className="mid">{last ? last.departures : 0}</text><text x="566" y="124" className="s">left in the</text><text x="566" y="140" className="s">last 30 min</text>
          <text x="530" y="164" className="s">{state.model.gates} lanes</text></g>
        <path className="flow" d="M685 106H722V62H760"/><path className="tip" d="M760 62l-9 -5v10z"/>
        <path className="flow" d="M685 144H722V190H760"/><path className="tip" d="M760 190l-9 -5v10z"/>
        <g className="node"><rect x="760" y="1" width="359" height="118"/><text x="776" y="28" className="t">Road, six crews</text>
          {state.crews.map((crew, i) => <g key={crew.id} className={`crew ${crew.state.replace(' ', '-')}`}>
            <rect x={776 + i * 36} y="40" width="28" height="28"/><text x={790 + i * 36} y="59">{crew.id + 1}</text></g>)}
          <text x="776" y="94" className="s">{sent('CFS 1')} sent to CFS 1</text><text x="936" y="94" className="s">{sent('CFS 2')} sent to CFS 2</text></g>
        <g className="node"><rect x="760" y="134" width="359" height="112"/><text x="776" y="161" className="t">Rail to inland depot</text>
          {Array.from({ length: state.model.rail_capacity }, (_, i) => <rect key={i} className={i < booked ? 'slot on' : 'slot'} x={776 + i * 26} y="174" width="20" height="20"/>)}
          <text x="896" y="189" className="s">{train == null ? 'No more trains today' : state.idle ? `First train at ${hour(train)}` : `Next train ${hour(train)}, ${booked} booked`}</text>
          <text x="776" y="226" className="s">{state.executed.filter(m => m.rail).length} sent by rail</text></g>
      </svg></div>
      <ul className="legend"><li><i className="crew-key available"/>Crew available</li><li><i className="crew-key on-trip"/>On a trip</li><li><i className="crew-key unavailable"/>Unavailable</li></ul>
    </figure>
    <Trends state={state}/>
  </section>;
}

function Trends({ state }) {
  const m = state.model;
  return <div className="trends">
    <Trend state={state} metric="on_time" title="Booked pickups served by the end of their window, running total" unit="" label="served by window end"/>
    <Trend state={state} metric="longest_waiting_minutes" title="Longest wait among trucks still waiting" unit=" h" scale={1 / 60} label="longest wait"/>
    <p className="readout">{state.severity > 0 ? `Shaded hours: ${state.severity} of ${m.crews} crews unavailable, ${hour(m.shortage_start)} to ${hour(m.shortage_end)}. Dotted line: recovery planning starts at ${hour(m.recovery_start)}. Move over a chart to read values.` : 'No shortage in this scenario. Move over a chart to read values.'}</p>
  </div>;
}

function Trend({ state, metric, title, unit, label, scale = 1 }) {
  const [at, setAt] = useState(null);
  const W = 560, H = 250, L = 34, R = 104, T = 16, B = 30;
  const horizon = state.horizon;
  const lines = [];
  if (state.conventional) lines.push({ code: 'A', rows: state.conventional.history, name: 'Conventional' });
  lines.push({ code: state.conventional ? 'C' : 'A', rows: state.history, name: state.conventional ? 'SANGAM joint' : 'Conventional' });
  const value = row => row[metric] * scale;
  const peak = Math.max(0, ...lines.flatMap(line => line.rows.map(value)));
  const top = peak <= 4 ? 4 : Math.ceil(peak / 4) * 4;
  const x = tick => L + (W - L - R) * tick / horizon;
  const y = v => H - B - (H - T - B) * v / top;
  const path = rows => rows.map((row, i) => `${i ? 'L' : 'M'}${x(row.tick).toFixed(1)} ${y(value(row)).toFixed(1)}`).join('');
  const m = state.model;
  const move = event => {
    const box = event.currentTarget.getBoundingClientRect();
    const tick = Math.round(((event.clientX - box.left) / box.width * W - L) / (W - L - R) * horizon);
    setAt(tick >= 1 && tick <= horizon ? tick : null);
  };
  const ends = lines.map(line => ({ ...line, end: line.rows[line.rows.length - 1] })).filter(line => line.end);
  if (ends.length === 2 && Math.abs(y(value(ends[0].end)) - y(value(ends[1].end))) < 16) {
    const [low, high] = value(ends[0].end) <= value(ends[1].end) ? [ends[0], ends[1]] : [ends[1], ends[0]];
    low.shift = 9; high.shift = -9;
  }
  const digits = scale === 1 ? 0 : 1;
  const read = tick => lines.map(line => { const row = line.rows.find(r => r.tick === tick); return row ? `${line.name} ${value(row).toFixed(digits)}${unit}` : null; }).filter(Boolean).join(', ');
  return <figure>
    <figcaption>{title}</figcaption>
    <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={title} onMouseMove={move} onMouseLeave={() => setAt(null)}>
      {state.severity > 0 && <rect className="band" x={x(m.shortage_start)} y={T} width={x(m.shortage_end) - x(m.shortage_start)} height={H - T - B}/>}
      {[0, top / 2, top].map(v => <g key={v}><line className="grid" x1={L} x2={W - R} y1={y(v)} y2={y(v)}/>
        <text className="axis" x={L - 8} y={y(v) + 4} textAnchor="end">{v}{unit}</text></g>)}
      {[0, 6, 12, 18, 24].map(h => <text key={h} className="axis" x={x(h * 2)} y={H - B + 18} textAnchor="middle">{h} h</text>)}
      {state.severity > 0 && <line className="mark" x1={x(m.recovery_start)} x2={x(m.recovery_start)} y1={T} y2={H - B}/>}
      {lines.map(line => <path key={line.name + line.code} className="line" d={path(line.rows)} stroke={SERIES[line.code].color}/>)}
      {ends.map(line => <text key={line.name + line.code} className="end" x={x(line.end.tick) + 8} y={y(value(line.end)) + 4 + (line.shift || 0)}>{line.name}</text>)}
      {at != null && read(at) && <g><line className="cross" x1={x(at)} x2={x(at)} y1={T} y2={H - B}/>
        {lines.map(line => { const row = line.rows.find(r => r.tick === at); return row ? <circle key={line.name + line.code} cx={x(at)} cy={y(value(row))} r="4" fill={SERIES[line.code].color} stroke="#fff" strokeWidth="2"/> : null; })}</g>}
    </svg>
    <p className="readout" aria-live="polite">{at != null && read(at) ? `At ${hour(at)}, ${label}: ${read(at)}.` : '\u00a0'}</p>
  </figure>;
}

function Plan({ state }) {
  const window = state.model.window;
  const planned = new Set(state.plan.map(m => m.container));
  const deferred = state.containers.filter(c => !c.rail_eligible && c.state !== 'evacuated' && !planned.has(c.id) && c.appointment < state.tick + 10).length;
  const change = m => {
    if (m.rail) return m.tick === m.booked_tick ? 'Booked train' : `Next train, ${hour(m.tick - m.booked_tick)} later`;
    const shift = m.tick - m.booked_tick;
    return shift < 0 ? `${hour(-shift)} earlier` : shift <= window ? 'Inside booked window' : `${hour(shift)} after booked time`;
  };
  return <section aria-labelledby="plan-title">
    <h2 id="plan-title">Recovery plan for the next five hours</h2>
    <p className="note">{state.solver_status === 'OPTIMAL' ? 'This plan is proven optimal for the model.' : `Planner status: ${state.solver_status}.`} {deferred > 0 && `${deferred} booked pickups wait beyond this plan because crews are short.`} Only the next 30 minutes are committed. The plan is remade every 30 minutes.</p>
    <div className="table"><table><thead><tr><th>Container</th><th>Move</th><th>New gate time</th><th>Booked time</th><th>Change</th></tr></thead>
      <tbody>{state.plan.map(m => <tr key={m.container}><td>JN-{m.container + 1}</td><td>{m.rail ? 'Rail to ICD' : `Road to ${m.destination}, crew ${m.trailer + 1}`}</td>
        <td>{hour(m.tick)}</td><td>{hour(m.booked_tick)}</td><td>{change(m)}</td></tr>)}</tbody></table>
      {!state.plan.length && <p>No moves can be planned in this window.</p>}</div>
  </section>;
}

function Outcome({ state, frozen, seed, size, severity }) {
  const a = state.conventional.metrics, c = state.metrics;
  const rows = [['evacuated', 'Containers evacuated', v => show(v, 0), d => signed(d, 0)],
    ['on_time_pickups_pct', 'Booked pickups served by the end of their window', v => show(v, 0, '%'), d => signed(d, 0, ' points')],
    ['truck_wait_cohort_minutes', 'Mean truck wait, all booked trucks', v => show(v, 0, ' min'), d => signed(d, 0, ' min')],
    ['longest_truck_wait_minutes', 'Longest truck wait', hoursOf, d => signed(Math.round(d / 6) / 10, 1, ' h')],
    ['empty_km', 'Empty travel', v => show(v, 0, ' km'), d => signed(d, 0, ' km')]];
  const group = frozen?.results?.comparisons?.find(g => g.scenario.severity === severity && g.scenario.size === size);
  const row = group?.runs.find(r => r.seed === seed && r.policy === 'C');
  const same = row && rows.every(([key]) => Math.abs((row[key] ?? 0) - (c[key] ?? 0)) < 0.01);
  return <section aria-labelledby="outcome-title">
    <h2 id="outcome-title">This workload at hour 24</h2>
    <p className="note">Same containers, same bookings, same shortage. Only the recovery policy from hour 5 differs.</p>
    <div className="table"><table className="compare"><thead><tr><th>Measure</th><th>Conventional dispatch</th><th>SANGAM joint plan</th><th>Difference</th></tr></thead>
      <tbody>{rows.map(([key, label, format, delta]) => <tr key={key}><th scope="row">{label}</th><td>{format(a[key])}</td><td>{format(c[key])}</td>
        <td>{a[key] == null || c[key] == null ? '' : delta(c[key] - a[key])}</td></tr>)}</tbody></table></div>
    {row && <p className="note">{same ? 'These SANGAM figures match the submission run for this workload.' : 'These SANGAM figures differ from the submission run for this workload. The solver build on this server returned a different plan.'}</p>}
  </section>;
}

function Bars({ group, metric, digits, unit }) {
  const values = Object.keys(SERIES).map(code => group.summary[code][metric].mean ?? 0);
  const top = Math.max(...values) || 1;
  const text = value => metric === 'longest_truck_wait_minutes' ? hoursOf(value) : show(value, digits, unit);
  return <div className="bars">{Object.entries(SERIES).map(([code, series], i) => <div key={code} title={`${series.name}: ${text(values[i])}`}>
    <span>{series.name}</span><i style={{ width: `${Math.max(1, 100 * values[i] / top)}%`, background: series.color }}/><b>{text(values[i])}</b></div>)}</div>;
}

function Submission({ frozen }) {
  if (frozen === undefined) return <section id="submission"><h2>Submission results</h2><p className="note">Loading the submission run.</p></section>;
  if (!frozen) return <section id="submission"><h2>Submission results</h2><p className="note">This build does not serve the evidence files. Open the hosted demo or the evidence ZIP in the repository.</p></section>;
  const study = frozen.results;
  const quiet = study.no_shortage_baseline?.summary;
  return <section id="submission" aria-labelledby="submission-title">
    <h2 id="submission-title">Submission results</h2>
    <p className="note">Evidence run {study.run_id}. Ten paired workloads of {study.comparisons[0].scenario.size} containers at each shortage level. Every policy gets the same workload, the same shortage and the same first five hours.</p>
    <div className="pair">{study.comparisons.map(group => {
      const joint = group.summary.C;
      return <article key={group.scenario.severity}>
        <h3>{group.scenario.severity} of 6 crews unavailable</h3>
        {HEADLINE.slice(0, 4).map(([key, label, digits, unit]) => <div className="metric" key={key}><h4>{across(key, label, group.scenario.seeds.length)}</h4><Bars group={group} metric={key} digits={digits} unit={unit}/></div>)}
        <p className="take">Against conventional dispatch, the joint plan evacuates {Math.abs(joint.evacuated.pct_vs_a).toFixed(1)}% {joint.evacuated.pct_vs_a >= 0 ? 'more' : 'fewer'} containers and serves {Math.abs(joint.on_time_pickups_pct.delta_vs_a).toFixed(0)} {joint.on_time_pickups_pct.delta_vs_a >= 0 ? 'more' : 'fewer'} pickups in every 100 by the end of their window. Mean truck wait is {Math.abs(joint.truck_wait_cohort_minutes.pct_vs_a).toFixed(1)}% {joint.truck_wait_cohort_minutes.pct_vs_a <= 0 ? 'lower' : 'higher'}. The longest truck wait per workload averages {hoursOf(joint.longest_truck_wait_minutes.mean)} against {hoursOf(group.summary.A.longest_truck_wait_minutes.mean)}, because late trucks are re-booked behind on-time ones. The worst workload is {hoursOf(worst(group.runs, 'C'))} against {hoursOf(worst(group.runs, 'A'))}.</p>
        <div className="table"><table><thead><tr><th>Joint planning priority</th><th>Evacuated</th><th>By window<br/>end</th><th>Longest wait,<br/>average</th></tr></thead><tbody>
          <tr><td>Protect bookings, ageing 6 h (reported)</td><td>{show(joint.evacuated.mean, 1)}</td><td>{show(joint.on_time_pickups_pct.mean, 0, '%')}</td><td>{hoursOf(joint.longest_truck_wait_minutes.mean)}</td></tr>
          {group.sensitivity.map(item => <tr key={item.label}><td>{item.label}</td><td>{show(item.summary.evacuated.mean, 1)}</td><td>{show(item.summary.on_time_pickups_pct.mean, 0, '%')}</td><td>{hoursOf(item.summary.longest_truck_wait_minutes.mean)}</td></tr>)}
        </tbody></table></div>
      </article>;
    })}</div>
    <ul className="checks">
      {quiet && <li>With no shortage, conventional dispatch evacuates {show(quiet.evacuated.mean, 0)} of {study.comparisons[0].scenario.size} containers and serves {show(quiet.on_time_pickups_pct.mean, 1, '%')} of pickups by the end of their window.</li>}
      <li>{count(study.comparisons.reduce((sum, g) => sum + Object.values(g.solver_status_totals).reduce((n, counts) => n + (counts.OPTIMAL || 0), 0), 0))} plans solved, all to proven optimum.</li>
      <li>{count(study.comparisons.reduce((sum, g) => sum + g.independent_check.moves, 0))} executed moves re-checked by a separate checker: {study.comparisons.reduce((sum, g) => sum + Object.values(g.independent_check.breaches).reduce((n, v) => n + v, 0), 0)} constraint breaches.</li>
      <li>Port-to-CFS travel is set from two months of LDB data and checked against {study.comparisons[0].calibration.holdout_months.length} later months. Largest gap {show(study.comparisons[0].calibration.max_holdout_error_hours, 1, ' h')}.</li>
    </ul>
    <p className="downloads"><a href={frozen.zip}>Download the evidence ZIP</a>{frozen.video && <a href={frozen.video}>Watch the walkthrough</a>}</p>
  </section>;
}

function LiveTable({ live, query }) {
  const exportQuery = new URLSearchParams({ ...Object.fromEntries(query), run_id: live.run_id });
  return <>
    <p className="note">Exploratory run {live.run_id}, workloads {live.scenario.seeds.join(', ')}. Cells show the mean, the sample standard deviation and the change from conventional.</p>
    <div className="table"><table><thead><tr><th>Measure</th>{Object.entries(live.policies).map(([code, name]) => <th key={code}>{name}</th>)}</tr></thead>
      <tbody>{LIVE.map(([key, label, digits, unit]) => <tr key={key}><th scope="row">{across(key, label, live.scenario.seeds.length)}</th>{Object.keys(live.policies).map(code => {
        const cell = live.summary[code][key];
        return <td key={code}>{show(cell.mean, digits, unit)}{cell.sd != null && <small> ± {cell.sd.toFixed(digits)}</small>}{code !== 'A' && (unit === '%' ? cell.delta_vs_a != null && <small> {signed(cell.delta_vs_a, 1, ' points')}</small> : cell.pct_vs_a != null && <small> {signed(cell.pct_vs_a, 1, '%')}</small>)}</td>;
      })}</tr>)}</tbody></table></div>
    <p className="downloads"><a href={`/api/results.csv?${exportQuery}`} download={`${live.run_id}.csv`}>Download CSV</a><a href={`/api/results?${exportQuery}`} download={`${live.run_id}.json`}>Download JSON</a><a href={`/api/comparison.html?${exportQuery}`}>Open comparison chart</a></p>
  </>;
}

function Model() {
  return <section id="model" aria-labelledby="model-title">
    <h2 id="model-title">How the model works</h2>
    <dl>
      <dt>What is simulated</dt><dd>One terminal yard, two gate services per 30 minutes, a five-slot holding area, six trailer and driver crews, two CFS lanes and scheduled trains to an inland depot. Time moves in 30-minute steps for 24 hours.</dd>
      <dt>The shortage</dt><dd>The chosen number of crews stop taking new jobs at hour 2 and return at hour 13. Trips already under way finish. Every policy knows the return time.</dd>
      <dt>Conventional dispatch</dt><dd>First come, first served from the booked time. The first free crew takes the job. Containers stay on their booked mode.</dd>
      <dt>Independent optimization</dt><dd>The fleet module fixes the crew with the lowest empty distance for each job. The appointment module then optimizes timing around that choice.</dd>
      <dt>SANGAM joint plan</dt><dd>Time and crew are chosen together with the CP-SAT solver, every 30 minutes, over the next five hours. Booked pickups are protected, and a truck six hours late outranks one protected booking.</dd>
      <dt>Served by the end of the window</dt><dd>Gate service starts no later than one hour after the booked time. A truck is ready one hour before its booked time. The optimizing policies may serve it then, and that counts. Conventional dispatch serves from the booked time.</dd>
      <dt>Truck wait</dt><dd>From one hour before the booked time to the start of gate service, for every booked road pickup. A pickup still unserved counts up to hour 24.</dd>
      <dt>Limits</dt><dd>Containers, bookings, crews and trains are synthetic. One parameter is calibrated to published data. Rail carries its booked containers only. Yard stacking, readiness forecasting and live feeds are Stage 3 work.</dd>
    </dl>
  </section>;
}

createRoot(document.getElementById('root')).render(<App />);
