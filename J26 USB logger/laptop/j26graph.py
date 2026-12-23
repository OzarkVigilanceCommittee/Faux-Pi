# Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
"""Graphs for the J26 log. Standard Python only: each graph is one .html file
(data + drawing code inside, no internet needed) that opens in any browser.

  live page      J26 logs\\graphs\\LIVE - J26 GRAPH.html, rewritten every 10 minutes while the log runs
                 (the page reloads itself every 10 minutes too)
  run pages      J26 logs\\graphs\\RUN <date> <time> <chamber> <setting>.html, one per heat run
  session page   J26 logs\\graphs\\SESSION <date> <time>.html: the whole log session + a table of its runs

A "run" is one chamber from the moment its target goes above 0 until it goes back to 0, plus 2 minutes
before and 10 minutes after (the cool-down).
"""
import csv, datetime, glob, html, json, math, os, re
from array import array

# Columns kept for graphs (names as in J26 STATUS / J26 FULL .csv). Everything else stays in the CSV.
SIDE_COLS = ['chamber C', 'heater C', 'target C', 'power %', 'humidity %', 'anneal stage',
             'air C', 'heater output %', 'CC peak ahead C', 'fan', 'anneal target C']
GRAPH_COLS = ['faults'] + ['%s %s' % (s, c) for s in 'LR' for c in SIDE_COLS]

# (title, unit, lines, shown at first). Lines with no data are left out; every line has a tick box.
CHARTS = [
    ('Temperatures', 'C', ['L chamber C', 'R chamber C', 'L target C', 'R target C', 'L heater C', 'R heater C',
                           'L air C', 'R air C', 'L CC peak ahead C', 'R CC peak ahead C',
                           'L anneal target C', 'R anneal target C'],
     ['L chamber C', 'R chamber C', 'L target C', 'R target C', 'L heater C', 'R heater C']),
    ('Heater power', '%', ['L power %', 'R power %', 'L heater output %', 'R heater output %'],
     ['L power %', 'R power %']),
    ('Humidity', '%', ['L humidity %', 'R humidity %'], ['L humidity %', 'R humidity %']),
    ('Fans', 'on/off', ['L fan', 'R fan'], ['L fan', 'R fan']),
]
COLORS = {'L chamber C': '#d62728', 'R chamber C': '#1f77b4', 'L target C': '#ff9896', 'R target C': '#aec7e8',
          'L heater C': '#8c564b', 'R heater C': '#17becf', 'L air C': '#e377c2', 'R air C': '#7f7fff',
          'L CC peak ahead C': '#bcbd22', 'R CC peak ahead C': '#2ca02c',
          'L anneal target C': '#ff7f0e', 'R anneal target C': '#9467bd',
          'L power %': '#d62728', 'R power %': '#1f77b4', 'L heater output %': '#ff9896', 'R heater output %': '#aec7e8',
          'L humidity %': '#d62728', 'R humidity %': '#1f77b4', 'L fan': '#d62728', 'R fan': '#1f77b4'}
STEP_LINES = ('target C', 'fan', 'anneal target C')      # drawn as steps, not slopes
NAN = float('nan')
RUN_BEFORE, RUN_AFTER, RUN_GAP, RUN_MIN = 120, 600, 30, 60     # seconds
MAX_POINTS = 1500


def _num(v):
    try:
        v = str(v).strip()
        return float(v) if v and not v.startswith("'") else NAN
    except ValueError:
        return NAN


class Recorder:
    """The graphable numbers of one log session, kept compactly in memory (4 bytes a value)."""

    def __init__(self):
        self.t = array('d')
        self.cols = {c: array('f') for c in GRAPH_COLS}
        self.notes = []          # (epoch, text)

    def add(self, when, head, cells):
        idx = {h: i for i, h in enumerate(head)}
        for c, a in self.cols.items():       # values first, time last: a reader on another thread never sees
            i = idx.get(c)                    # a time without its values
            a.append(_num(cells[i]) if i is not None and i < len(cells) else NAN)
        self.t.append(when.timestamp() if isinstance(when, datetime.datetime) else float(when))

    def note(self, when, text):
        self.notes.append((when.timestamp() if isinstance(when, datetime.datetime) else float(when), text))

    def __len__(self):
        return len(self.t)

    # ----- runs -----
    def runs(self):
        """[(side, start_epoch, end_epoch)] for every stretch where a chamber's target was above 0."""
        out = []
        for side in 'LR':
            tg = self.cols['%s target C' % side]
            start = last_on = None
            for i, t in enumerate(self.t):
                v = tg[i]
                if v == v and v > 0:
                    if start is None or t - last_on > RUN_GAP:
                        if start is not None: out.append((side, start, last_on))
                        start = t
                    last_on = t
                elif v == v and start is not None:          # target back to 0
                    out.append((side, start, last_on)); start = None
            if start is not None: out.append((side, start, last_on))
        return sorted((r for r in out if r[2] - r[1] >= RUN_MIN), key=lambda r: r[1])

    def window(self, t0, t1):
        lo = next((i for i, t in enumerate(self.t) if t >= t0), len(self.t))
        hi = next((i for i in range(len(self.t) - 1, -1, -1) if self.t[i] <= t1), -1) + 1
        return lo, max(lo, hi)

    def run_summary(self, side, t0, t1):
        lo, hi = self.window(t0, t1)
        g = lambda c: [self.cols['%s %s' % (side, c)][i] for i in range(lo, hi)]
        ts = [self.t[i] for i in range(lo, hi)]
        ch, tg, ht, fl = g('chamber C'), g('target C'), g('heater C'), [self.cols['faults'][i] for i in range(lo, hi)]
        setting = max((v for v in tg if v == v), default=0)
        hold = setting - 2                                  # the factory holds setting - 2 C
        reach = next((t for t, v in zip(ts, ch) if v == v and v >= hold - 0.5), None)
        s = {'side': 'Left' if side == 'L' else 'Right', 'setting': int(setting), 'start': t0, 'end': t1,
             'minutes': round((t1 - t0) / 60), 'peak': max((v for v in ch if v == v), default=NAN),
             'heater_peak': max((v for v in ht if v == v), default=NAN),
             'faults': sum(1 for v in fl if v == v and v != 0),
             'reach_min': None if reach is None else round((reach - t0) / 60, 1), 'hold_lo': NAN, 'hold_hi': NAN}
        if reach is not None:
            steady = [v for t, v in zip(ts, ch) if v == v and t >= reach + 600]
            if steady: s['hold_lo'], s['hold_hi'] = min(steady), max(steady)
        anneal = [v for v in g('anneal stage') if v == v and v > 0]
        s['anneal'] = bool(anneal)
        return s

    # ----- data for a page -----
    def series(self, t0=None, t1=None):
        lo, hi = self.window(-1e18 if t0 is None else t0, 1e18 if t1 is None else t1)
        n = hi - lo
        if n <= 0: return [], {}
        step = max(1, math.ceil(n / MAX_POINTS))
        pick = []                                            # min and max of each bucket, so peaks survive
        for b in range(lo, hi, step):
            e = min(hi, b + step)
            pick.append(b)
            if step > 1: pick.append(e - 1)
        keep = {}
        for c, a in self.cols.items():
            if not any(a[i] == a[i] for i in range(lo, hi)): continue
            if step == 1:
                keep[c] = [None if a[i] != a[i] else round(a[i], 2) for i in pick]
                continue
            vals = []
            for b in range(lo, hi, step):
                e = min(hi, b + step)
                seg = [a[i] for i in range(b, e) if a[i] == a[i]]
                if not seg: vals += [None, None]; continue
                mn, mx = min(seg), max(seg)
                first_min = min(range(len(seg)), key=lambda k: seg[k]) <= max(range(len(seg)), key=lambda k: seg[k])
                pair = (mn, mx) if first_min else (mx, mn)
                vals += [round(pair[0], 2), round(pair[1], 2)]
            keep[c] = vals
        times = [round(self.t[i], 1) for i in pick]
        return times, keep


def _fmt_t(t, fmt='%Y-%m-%d %H:%M'):
    return datetime.datetime.fromtimestamp(t).strftime(fmt)


def _fmt_f(v, unit=' C'):
    return '-' if v is None or v != v else '%.1f%s' % (v, unit)


PAGE = r"""<!DOCTYPE html>
<html><head><meta charset="utf-8">%(refresh)s<title>%(title)s</title>
<style>
body{font-family:Segoe UI,Arial,sans-serif;margin:16px;color:#222;background:#fafafa}
h1{font-size:20px;margin:0 0 4px} .sub{color:#666;margin-bottom:12px}
.chart{background:#fff;border:1px solid #ddd;border-radius:6px;padding:8px 10px;margin:0 0 14px}
.chart h2{font-size:15px;margin:2px 0 6px} .boxes label{margin-right:14px;font-size:13px;white-space:nowrap}
.sw{display:inline-block;width:14px;height:3px;vertical-align:middle;margin-right:4px}
svg{width:100%%;height:auto;display:block} .tip{font-size:12px} table{border-collapse:collapse;font-size:13px;background:#fff}
td,th{border:1px solid #ddd;padding:4px 8px;text-align:left} th{background:#f0f0f0}
.notes td:first-child{white-space:nowrap}
</style></head><body>
<h1>%(title)s</h1><div class="sub">%(sub)s</div>
%(top)s
<div id="charts"></div>
%(bottom)s
<script>
const D=%(data)s;
const W=1100,H=280,ML=52,MR=14,MT=10,MB=34;
function fmtT(t){const d=new Date(t*1000);return d.toLocaleString([], {month:'short',day:'numeric',hour:'2-digit',minute:'2-digit'});}
function niceStep(r){const p=Math.pow(10,Math.floor(Math.log10((r||1)/6)));for(const m of [1,2,2.5,5,10]){if(r/(m*p)<=8)return m*p;}return 10*p;}
function draw(ci){
  const c=D.charts[ci],box=document.getElementById('c'+ci),svg=box.querySelector('svg');
  const on=c.lines.filter(l=>box.querySelector('input[data-l="'+l+'"]').checked);
  const t=D.t;if(!t.length){svg.innerHTML='';return;}
  const t0=t[0],t1=Math.max(t[t.length-1],t0+1);
  let lo=Infinity,hi=-Infinity;
  for(const l of on){for(const v of D.s[l]){if(v!==null){if(v<lo)lo=v;if(v>hi)hi=v;}}}
  if(c.unit==='on/off'){lo=0;hi=1;}
  if(!isFinite(lo)){lo=0;hi=1;} if(hi-lo<1){hi+=0.5;lo-=0.5;}
  const pad=(hi-lo)*0.05;lo-=pad;hi+=pad;
  const X=v=>ML+(v-t0)/(t1-t0)*(W-ML-MR),Y=v=>MT+(hi-v)/(hi-lo)*(H-MT-MB);
  let g='';const ys=c.unit==='on/off'?1:niceStep(hi-lo);
  for(let v=Math.ceil(lo/ys)*ys;v<=hi;v+=ys){g+=`<line x1="${ML}" x2="${W-MR}" y1="${Y(v)}" y2="${Y(v)}" stroke="#eee"/><text x="${ML-6}" y="${Y(v)+4}" font-size="11" text-anchor="end" fill="#666">${+v.toFixed(1)}</text>`;}
  const span=t1-t0,steps=[60,300,600,900,1800,3600,7200,10800,21600,43200,86400];let xs=steps.find(s=>span/s<=10)||86400;
  for(let v=Math.ceil(t0/xs)*xs;v<=t1;v+=xs){const d=new Date(v*1000);const lab=(xs>=21600||(xs>=3600&&d.getHours()===0&&d.getMinutes()===0))?d.toLocaleString([], {month:'short',day:'numeric',hour:'2-digit',minute:'2-digit'}):d.toLocaleTimeString([], {hour:'2-digit',minute:'2-digit'});
    g+=`<line y1="${MT}" y2="${H-MB}" x1="${X(v)}" x2="${X(v)}" stroke="#eee"/><text x="${X(v)}" y="${H-MB+14}" font-size="11" text-anchor="middle" fill="#666">${lab}</text>`;}
  for(const n of D.notes){if(n[0]<t0||n[0]>t1)continue;g+=`<line y1="${MT}" y2="${H-MB}" x1="${X(n[0])}" x2="${X(n[0])}" stroke="#999" stroke-dasharray="3,3"><title>${fmtT(n[0])}  ${n[1]}</title></line>`;}
  for(const l of on){const v=D.s[l];let p='',pen=false,last=null;const step=D.step.includes(l);
    for(let i=0;i<t.length;i++){if(v[i]===null){pen=false;continue;}const x=X(t[i]).toFixed(1),y=Y(v[i]).toFixed(1);
      if(!pen){p+='M'+x+' '+y;pen=true;}else{if(step&&last!==null)p+='L'+x+' '+last;p+='L'+x+' '+y;}last=y;}
    g+=`<path d="${p}" fill="none" stroke="${D.col[l]||'#333'}" stroke-width="1.6"/>`;}
  g+=`<rect x="${ML}" y="${MT}" width="${W-ML-MR}" height="${H-MT-MB}" fill="none" stroke="#ccc"/>`;
  g+=`<g class="cur" style="display:none"><line y1="${MT}" y2="${H-MB}" stroke="#444"/><rect fill="#fff" stroke="#999" rx="3"/><text class="tip"></text></g>`;
  svg.innerHTML=g;
  svg.onmousemove=e=>{const r=svg.getBoundingClientRect(),mx=(e.clientX-r.left)*W/r.width;if(mx<ML||mx>W-MR){svg.onmouseleave();return;}
    const tt=t0+(mx-ML)/(W-ML-MR)*(t1-t0);let i=0,b=1e18;for(let k=0;k<t.length;k++){const d=Math.abs(t[k]-tt);if(d<b){b=d;i=k;}}
    const cur=svg.querySelector('.cur');cur.style.display='';cur.querySelector('line').setAttribute('x1',X(t[i]));cur.querySelector('line').setAttribute('x2',X(t[i]));
    const rows=[fmtT(t[i])].concat(on.map(l=>l+': '+(D.s[l][i]===null?'-':D.s[l][i])));
    const tx=cur.querySelector('text');const left=X(t[i])>W*0.6;const x0=left?X(t[i])-8:X(t[i])+8;
    tx.innerHTML=rows.map((s,k)=>`<tspan x="${x0}" dy="${k?14:0}">${s}</tspan>`).join('');tx.setAttribute('y',MT+16);tx.setAttribute('text-anchor',left?'end':'start');
    const bb=tx.getBBox();const rc=cur.querySelector('rect');rc.setAttribute('x',bb.x-4);rc.setAttribute('y',bb.y-3);rc.setAttribute('width',bb.width+8);rc.setAttribute('height',bb.height+6);};
  svg.onmouseleave=()=>{const cur=svg.querySelector('.cur');if(cur)cur.style.display='none';};
}
const host=document.getElementById('charts');
D.charts.forEach((c,ci)=>{const d=document.createElement('div');d.className='chart';d.id='c'+ci;
  d.innerHTML=`<h2>${c.title} (${c.unit})</h2><div class="boxes">`+c.lines.map(l=>`<label><input type="checkbox" data-l="${l}" ${c.on.includes(l)?'checked':''}><span class="sw" style="background:${D.col[l]||'#333'}"></span>${l}</label>`).join('')+`</div><svg viewBox="0 0 ${W} ${H}"></svg>`;
  host.appendChild(d);d.querySelectorAll('input').forEach(b=>b.onchange=()=>draw(ci));draw(ci);});
</script></body></html>
"""


def write_page(path, title, sub, rec, t0=None, t1=None, refresh=None, top='', shown=None):
    """One self-contained graph page. shown: names ticked at first (default per chart)."""
    times, s = rec.series(t0, t1)
    charts = []
    for ttl, unit, lines, on in CHARTS:
        have = [l for l in lines if l in s]
        if not have: continue
        first = [l for l in have if (l in shown if shown else l in on)] or have[:2]
        charts.append({'title': ttl, 'unit': unit, 'lines': have, 'on': first})
    lo, hi = (times[0], times[-1]) if times else (0, 0)
    notes = [(round(t, 1), x) for t, x in rec.notes if lo - 1 <= t <= hi + 1]
    data = {'t': times, 's': s, 'charts': charts, 'col': COLORS, 'notes': notes,
            'step': [l for l in s if any(l.endswith(x) for x in STEP_LINES)]}
    bottom = ''
    if notes:
        bottom = ('<div class="chart notes"><h2>Notes and commands (dashed lines on the graphs)</h2><table>'
                  + ''.join('<tr><td>%s</td><td>%s</td></tr>' % (_fmt_t(t, '%m-%d %H:%M:%S'), html.escape(x)) for t, x in notes)
                  + '</table></div>')
    if not times:
        top += '<p>No status lines in this stretch yet (the dryer needs Faux Pi V8.14(b) or later for numbers).</p>'
    page = PAGE % {'title': html.escape(title), 'sub': html.escape(sub), 'top': top, 'bottom': bottom,
                   'refresh': '<meta http-equiv="refresh" content="%d">' % refresh if refresh else '',
                   'data': json.dumps(data, separators=(',', ':')).replace('</', '<\\/')}
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f: f.write(page)
    os.replace(tmp, path)
    return path


def _safe(s):
    return re.sub(r'[\\/:*?"<>|]', '-', s)


def run_name(r):
    return 'RUN %s %s %dC %dh%02dm.html' % (_fmt_t(r['start'], '%Y-%m-%d %H-%M'), r['side'], r['setting'],
                                           r['minutes'] // 60, r['minutes'] % 60)


def session_pages(rec, gdir, label, shown=None):
    """Run pages + the session page. Returns the session page path (None if no data)."""
    if not len(rec): return None
    os.makedirs(gdir, exist_ok=True)
    t0, t1 = rec.t[0], rec.t[-1]
    rows = []
    for side, a, b in rec.runs():
        s = rec.run_summary(side, a, b)
        name = _safe(run_name(s))
        sub = ('%s chamber, setting %d C%s. Started %s, ran %dh%02dm. Reached the hold point (setting - 2 C) after %s. '
               'Highest chamber reading %s; after that, held %s to %s. Highest heater %s. Fault lines: %d.'
               % (s['side'], s['setting'], ', annealing' if s['anneal'] else '', _fmt_t(a), s['minutes'] // 60,
                  s['minutes'] % 60, '%s min' % s['reach_min'] if s['reach_min'] is not None else 'never',
                  _fmt_f(s['peak']), _fmt_f(s['hold_lo']), _fmt_f(s['hold_hi']), _fmt_f(s['heater_peak']), s['faults']))
        side_shown = shown or [l for l in ('%s chamber C' % side, '%s target C' % side, '%s heater C' % side,
                                           '%s power %%' % side, '%s humidity %%' % side, '%s fan' % side)]
        write_page(os.path.join(gdir, name), name[:-5], sub, rec, a - RUN_BEFORE, b + RUN_AFTER, shown=side_shown)
        rows.append((s, name))
    table = ''
    if rows:
        table = ('<div class="chart"><h2>Heat runs in this session (click to open its graphs)</h2><table><tr><th>Start</th>'
                 '<th>Chamber</th><th>Setting</th><th>Length</th><th>To hold point</th><th>Peak</th><th>Held</th>'
                 '<th>Heater peak</th><th>Faults</th></tr>'
                 + ''.join('<tr><td><a href="%s">%s</a></td><td>%s</td><td>%d C%s</td><td>%dh%02dm</td><td>%s</td><td>%s</td>'
                           '<td>%s - %s</td><td>%s</td><td>%d</td></tr>'
                           % (html.escape(n).replace(' ', '%20'), _fmt_t(s['start']), s['side'], s['setting'],
                              ' anneal' if s['anneal'] else '', s['minutes'] // 60, s['minutes'] % 60,
                              '%s min' % s['reach_min'] if s['reach_min'] is not None else 'never',
                              _fmt_f(s['peak']), _fmt_f(s['hold_lo']), _fmt_f(s['hold_hi']), _fmt_f(s['heater_peak']),
                              s['faults']) for s, n in rows)
                 + '</table></div>')
    else:
        table = '<p>No heat run in this session (no chamber was switched on).</p>'
    path = os.path.join(gdir, _safe('SESSION %s.html' % label))
    same = _fmt_t(t0, '%Y%m%d') == _fmt_t(t1, '%Y%m%d')
    sub = '%s to %s, %d status lines, %d heat run(s).' % (_fmt_t(t0), _fmt_t(t1, '%H:%M' if same else '%Y-%m-%d %H:%M'), len(rec), len(rows))
    write_page(path, 'J26 log session ' + label, sub, rec, top=table, shown=shown)
    return path


# ----- rebuilding from the CSV files (for "Make graphs from a day's log" and after a crash) -----
def _parse_stamp(s):
    try: return datetime.datetime.strptime(s[:23], '%Y-%m-%d %H:%M:%S.%f')
    except ValueError:
        try: return datetime.datetime.strptime(s[:19], '%Y-%m-%d %H:%M:%S')
        except ValueError: return None


def from_logs(out, day_from, day_to=None, t0=None, t1=None):
    """Recorder filled from J26 FULL / J26 STATUS .csv and J26 LOG notes for the days given (dates)."""
    rec = Recorder()
    day_to = day_to or day_from
    d = day_from
    rows = {}
    while d <= day_to:
        tag = d.strftime('%Y-%m-%d')
        for kind in ('STATUS', 'FULL'):            # FULL rows (same time) replace STATUS rows
            p = os.path.join(out, 'J26 %s %s.csv' % (kind, tag))
            if not os.path.exists(p): continue
            with open(p, encoding='utf-8', errors='replace', newline='') as f:
                r = csv.reader(f); head = next(r, None)
                if not head: continue
                for cells in r:
                    if not cells: continue
                    w = _parse_stamp(cells[0])
                    if w and (t0 is None or w >= t0) and (t1 is None or w <= t1): rows[cells[0]] = (w, head, cells)
        p = os.path.join(out, 'J26 LOG %s.txt' % tag)
        if os.path.exists(p):
            with open(p, encoding='utf-8', errors='replace') as f:
                for line in f:
                    m = re.match(r'(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d\.\d{3})  (?:#\d+ )?(.*)', line.rstrip('\n'))
                    if not m: continue
                    text = m.group(2)
                    if text.startswith(('[NOTE] ', '[TYPED] ')) or 'the dryer restarted' in text:
                        w = _parse_stamp(m.group(1))
                        if w and (t0 is None or w >= t0) and (t1 is None or w <= t1): rec.note(w, notes_text(text))
        d += datetime.timedelta(days=1)
    for k in sorted(rows):
        w, head, cells = rows[k]
        rec.add(w, head, cells)
    rec.notes.sort()
    return rec


def notes_text(text):
    return text.replace('[LOGGER] ', '')
