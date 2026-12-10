import React, { useCallback, useEffect, useState } from "react";
import { NavLink, Route, Routes } from "react-router-dom";

async function api(path, opts) {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...opts,
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.summary || data.detail || res.statusText);
  return data;
}

// 顶栏步骤条：命名刻意避开邻仓「一览/合取/对照/体检/说明」句式
const STEPS = [
  ["/", "场次装载"],
  ["/slice", "截面读数"],
  ["/cap", "帽内校核"],
  ["/walls", "边壁设定"],
  ["/spots", "热斑清单"],
  ["/sanitize", "访存巡检"],
  ["/batch", "多场批跑"],
  ["/pass", "通关并表"],
  ["/howto", "使用须知"],
];

function Sheet({ title, data, err, busy, onRun, runLabel, onReload }) {
  const verdict =
    data?.ok === true ? "本项过关" : data?.ok === false ? "本项未过" : "";
  return (
    <article className="sheet">
      <div className="sheet-head">
        <h1>{data?.title || title}</h1>
        {verdict && (
          <span className={`verdict ${data.ok ? "pass" : "fail"}`}>{verdict}</span>
        )}
      </div>
      {err && <p className="fault">{err}</p>}
      <p className="lead">{data?.summary || (busy ? "正在取数…" : "尚未取数")}</p>
      {!!data?.lines?.length && (
        <ol className="facts">
          {data.lines.map((line, i) => (
            <li key={i}>
              <span className="idx">{String(i + 1).padStart(2, "0")}</span>
              <span>{line}</span>
            </li>
          ))}
        </ol>
      )}
      {data?.report && <div className="memo">{data.report}</div>}
      {data?.table?.headers && (
        <table className="grid-table">
          <thead>
            <tr>
              {data.table.headers.map((h) => (
                <th key={h}>{h}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {(data.table.rows || []).map((row, i) => (
              <tr key={i}>
                {row.map((cell, j) => (
                  <td key={j}>{cell}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <div className="actions">
        {onRun && (
          <button type="button" disabled={busy} onClick={onRun}>
            {busy ? "执行中…" : runLabel || "执行"}
          </button>
        )}
        {onReload && (
          <button type="button" className="ghost" disabled={busy} onClick={onReload}>
            {busy ? "读取中…" : "重新读取"}
          </button>
        )}
      </div>
    </article>
  );
}

function usePage(path, method = "GET") {
  const [data, setData] = useState(null);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const load = useCallback(async () => {
    setBusy(true);
    setErr("");
    try {
      const d = await api(path, method === "POST" ? { method: "POST", body: "{}" } : undefined);
      setData(d);
    } catch (e) {
      setErr(String(e.message || e));
    } finally {
      setBusy(false);
    }
  }, [path, method]);
  useEffect(() => {
    if (method === "GET") load();
  }, [load, method]);
  return { data, err, busy, load };
}

function LoadPage() {
  const { data, err, busy, load } = usePage("/api/grid");
  return (
    <Sheet title="场次装载" data={data} err={err} busy={busy} onReload={load} />
  );
}

function SlicePage() {
  const { data, err, busy, load } = usePage("/api/profile", "POST");
  return (
    <Sheet
      title="截面读数"
      data={data}
      err={err}
      busy={busy}
      onRun={load}
      runLabel="推进并取样"
    />
  );
}

function CapPage() {
  const { data, err, busy, load } = usePage("/api/error");
  return <Sheet title="帽内校核" data={data} err={err} busy={busy} onReload={load} />;
}

function WallsPage() {
  const { data, err, busy, load } = usePage("/api/boundary");
  return <Sheet title="边壁设定" data={data} err={err} busy={busy} onReload={load} />;
}

function SpotsPage() {
  const { data, err, busy, load } = usePage("/api/sources");
  return <Sheet title="热斑清单" data={data} err={err} busy={busy} onReload={load} />;
}

function SanitizePage() {
  const { data, err, busy, load } = usePage("/api/memory", "POST");
  return (
    <Sheet
      title="访存巡检"
      data={data}
      err={err}
      busy={busy}
      onRun={load}
      runLabel="开检"
    />
  );
}

function PassPage() {
  const { data, err, busy, load } = usePage("/api/suite", "POST");
  const batchTable = data?.batch_table;
  return (
    <>
      <Sheet
        title="通关并表"
        data={data}
        err={err}
        busy={busy}
        onRun={load}
        runLabel="并表裁定"
      />
      {batchTable && (
        <article className="sheet">
          <div className="sheet-head">
            <h1>{batchTable.title}</h1>
          </div>
          <p className="lead">
            听边档位：{data?.mode_axis}（{data?.mode}）；有效过关集合：
            {data?.effective_passed?.length
              ? data.effective_passed.join("、")
              : "空集"}
          </p>
          <table className="grid-table">
            <thead>
              <tr>
                {batchTable.headers.map((h) => (
                  <th key={h}>{h}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {batchTable.rows.map((row, i) => (
                <tr key={i}>
                  {row.map((cell, j) => (
                    <td key={j}>{cell}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
          <div className="memo">
            集合外场次不得宣称本批过关；各场帽内灯只代表该场自身过灭，听边换面只动有效集合。
          </div>
        </article>
      )}
    </>
  );
}

const BATCH_FIXTURES = [
  "batch_two_good_one_bad",
  "batch_bad_first_two_good",
  "batch_one_good_two_bad",
  "batch_two_bad_good_first",
];

function BatchPage() {
  const [data, setData] = useState(null);
  const [policy, setPolicy] = useState(null);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const [fixture, setFixture] = useState(BATCH_FIXTURES[0]);

  const refreshPolicy = useCallback(async () => {
    const d = await api("/api/batch/policy");
    setPolicy(d);
  }, []);

  useEffect(() => {
    refreshPolicy().catch((e) => setErr(String(e.message || e)));
  }, [refreshPolicy]);
  const runBatch = async (mode) => {
    setBusy(true);
    setErr("");
    try {
      const d = await api("/api/batch", {
        method: "POST",
        body: JSON.stringify({ fixture, mode: mode || undefined }),
      });
      setData(d);
      await refreshPolicy();
    } catch (e) {
      setErr(String(e.message || e));
    } finally {
      setBusy(false);
    }
  };

  const switchMode = async (mode) => {
    setBusy(true);
    setErr("");
    try {
      const d = await api("/api/batch/policy", {
        method: "POST",
        body: JSON.stringify({ mode }),
      });
      setPolicy(d);
    } catch (e) {
      setErr(String(e.message || e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <article className="sheet">
      <div className="sheet-head">
        <h1>多场次批跑</h1>
        {data?.ok === true && <span className="verdict pass">本批全过</span>}
        {data?.ok === false && <span className="verdict fail">本批有坏场</span>}
      </div>
      {err && <p className="fault">{err}</p>}
      <p className="lead">
        当前听边：{policy?.mode_axis || "读取中…"}（{policy?.mode || "-"}）
      </p>
      <div className="actions">
        <select
          value={fixture}
          disabled={busy}
          onChange={(e) => setFixture(e.target.value)}
        >
          {BATCH_FIXTURES.map((f) => (
            <option key={f} value={f}>
              {f}
            </option>
          ))}
        </select>
        <button type="button" disabled={busy} onClick={() => runBatch("allred")}>
          {busy ? "执行中…" : "按全灭档批跑"}
        </button>
        <button type="button" disabled={busy} onClick={() => runBatch("cutbad")}>
          {busy ? "执行中…" : "按剔坏留好档批跑"}
        </button>
        <button
          type="button"
          className="ghost"
          disabled={busy}
          onClick={() => switchMode("allred")}
        >
          切到全灭档
        </button>
        <button
          type="button"
          className="ghost"
          disabled={busy}
          onClick={() => switchMode("cutbad")}
        >
          切到剔坏留好档
        </button>
      </div>
      {policy?.lines?.length > 0 && (
        <ol className="facts">
          {policy.lines.map((line, i) => (
            <li key={i}>
              <span className="idx">{String(i + 1).padStart(2, "0")}</span>
              <span>{line}</span>
            </li>
          ))}
        </ol>
      )}
      {data && (
        <>
          <p className="lead">{data.summary}</p>
          {data.report && <div className="memo">{data.report}</div>}
          {data?.table?.headers && (
            <table className="grid-table">
              <thead>
                <tr>
                  {data.table.headers.map((h) => (
                    <th key={h}>{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {data.table.rows.map((row, i) => (
                  <tr key={i}>
                    {row.map((cell, j) => (
                      <td key={j}>{cell}</td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </>
      )}
    </article>
  );
}

function HowtoPage() {
  const { data, err, busy, load } = usePage("/api/guide");
  return <Sheet title="使用须知" data={data} err={err} busy={busy} onReload={load} />;
}

export default function App() {
  return (
    <div className="bench">
      <header className="mast">
        <div>
          <p className="mast-brand">热格</p>
          <p className="mast-note">二维热场有限差分工作台：装载场次、读截面、校误差帽，并做访存巡检。</p>
        </div>
        <div className="mast-meta">
          heat field desk
          <br />
          port 9900
        </div>
      </header>
      <nav className="steps">
        {STEPS.map(([to, label]) => (
          <NavLink key={to} to={to} end={to === "/"}>
            {label}
          </NavLink>
        ))}
      </nav>
      <main className="workspace">
        <Routes>
          <Route path="/" element={<LoadPage />} />
          <Route path="/slice" element={<SlicePage />} />
          <Route path="/cap" element={<CapPage />} />
          <Route path="/walls" element={<WallsPage />} />
          <Route path="/spots" element={<SpotsPage />} />
          <Route path="/sanitize" element={<SanitizePage />} />
          <Route path="/batch" element={<BatchPage />} />
          <Route path="/pass" element={<PassPage />} />
          <Route path="/howto" element={<HowtoPage />} />
        </Routes>
      </main>
    </div>
  );
}
