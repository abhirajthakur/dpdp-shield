import { useEffect, useState, type ReactNode } from "react";
import {
  api,
  ApiError,
  type ChatResponse,
  type EvalsResponse,
  type ErasureReceipt,
  type MaskedSpan,
} from "./api";
import "./index.css";

function useLoad<T>(fn: () => Promise<T>, key = "") {
  const [s, set] = useState<{ data?: T; error?: string }>({});

  useEffect(() => {
    let live = true;
    set({});

    fn()
      .then((data) => live && set({ data }))
      .catch((e) => live && set({ error: e.message }));

    return () => {
      live = false;
    };
  }, [key]);

  return s;
}

const Wait = ({ error }: { error?: string }) => (
  <p role="status" className={error ? "text-(--red)" : ""}>
    {error ?? "Loading…"}
  </p>
);

const Panel = ({ title, children }: { title: string; children: ReactNode }) => (
  <section>
    <h2 className="font-bold mb-1">{title}</h2>
    <div className="sheet">{children}</div>
  </section>
);

const SAMPLES = [
  "bhai mera aadhar no 1234 5678 9012 hai, pan ABCDE1234F hai. Please update kar do.",
  "UPI fail ho gaya, id demo.user@okaxis, call karo 9000000000",
  "account ka balance kab update hoga?",
];

function MaskedMessage({ text, spans }: { text: string; spans: MaskedSpan[] }) {
  const parts: ReactNode[] = [];
  let cursor = 0;

  spans.forEach((span, index) => {
    if (span.start < cursor || span.end < span.start || span.end > text.length) {
      return;
    }
    if (span.start > cursor) {
      parts.push(text.slice(cursor, span.start));
    }
    parts.push(
      <mark
        key={`${span.start}-${index}`}
        className="pii"
        title={`${span.kind} → ${span.token}`}
      >
        {text.slice(span.start, span.end)}
      </mark>,
    );
    cursor = span.end;
  });

  if (cursor < text.length) {
    parts.push(text.slice(cursor));
  }

  return <p className="said">{parts.length ? parts : text}</p>;
}

function Playground() {
  const [message, setMessage] = useState(SAMPLES[0]);
  const [purpose, setPurpose] = useState("kyc_update");
  const [userId, setUser] = useState("user_001");

  const [result, setResult] = useState<ChatResponse>();
  const [sentMessage, setSentMessage] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function send() {
    setBusy(true);
    setError("");
    setResult(undefined);
    setSentMessage(message);

    try {
      const response = await api.chat({
        endUserId: userId,
        purpose,
        consentRef: "consent_demo_001",
        message,
      });

      setResult(response);
    } catch (e) {
      const x = e as ApiError;
      setError(`${x.message}${x.code ? ` (${x.code})` : ""}`);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="grid gap-5">
      <div>
        <label htmlFor="m" className="font-bold">
          Customer message
        </label>

        <textarea
          id="m"
          rows={3}
          className="sheet w-full block"
          value={message}
          onChange={(e) => setMessage(e.target.value)}
        />

        <div className="flex flex-wrap gap-3 mt-2 items-center">
          {["KYC update", "UPI failure", "No personal data"].map((label, i) => (
            <button key={label} className="chip" onClick={() => setMessage(SAMPLES[i])}>
              {label}
            </button>
          ))}

          <span className="grow" />

          <select aria-label="User" value={userId} onChange={(e) => setUser(e.target.value)}>
            <option>user_001</option>
            <option>user_002</option>
          </select>

          <select aria-label="Purpose" value={purpose} onChange={(e) => setPurpose(e.target.value)}>
            {["kyc_update", "upi_issue", "account_complaint"].map((p) => (
              <option key={p}>{p}</option>
            ))}
          </select>

          <button className="btn" disabled={busy || !message.trim()} onClick={send}>
            {busy ? "Sending…" : "Send through shield"}
          </button>
        </div>
      </div>

      {error && (
        <p role="alert" className="text-(--red)">
          {error}
        </p>
      )}

      {result && (
        <>
          <Panel title={`Masked before model — ${result.maskingMs.toFixed(2)} ms`}>
            <MaskedMessage text={sentMessage} spans={result.spans} />
          </Panel>

          <div className="grid md:grid-cols-2 rounded-lg overflow-hidden shadow-xl">
            <section className="zone inside">
              <h2 className="font-bold text-(--blue)">API response</h2>
              <p className="said">{result.reply}</p>
            </section>

            <section className="zone outside">
              <h2 className="font-bold text-(--lilac)">Decision</h2>
              <p className="said">{result.decision}</p>
            </section>
          </div>

          <div className="grid md:grid-cols-4 gap-4">
            <Panel title="Decision">{result.decision}</Panel>

            <Panel title="Tokens consumed">{result.tokensCount}</Panel>

            <Panel title="Masking time">{result.maskingMs.toFixed(2)} ms</Panel>

            <Panel title="Model reply">{result.reply}</Panel>
          </div>
        </>
      )}
    </div>
  );
}

function Audit() {
  const [userId, setUserId] = useState("user_001");
  const { data, error } = useLoad(() => api.audit(userId || undefined), userId);

  return (
    <div className="grid gap-4">
      <label className="font-bold">
        Select end user
        <select className="ml-3" value={userId} onChange={(e) => setUserId(e.target.value)}>
          <option value="">All end users</option>
          <option>user_001</option>
          <option>user_002</option>
        </select>
      </label>

      {!data && <Wait error={error} />}

      {data && !data.length && <p>No audit records found.</p>}

      {data && data.length > 0 && (
        <div className="overflow-x-auto">
          <table>
            <thead>
              <tr>
                {[
                  "Time",
                  "Status",
                  "End user",
                  "Purpose",
                  "Consent",
                  "Owner",
                  "Key",
                  "Provider / model",
                  "PII counts",
                  "Reason",
                ].map((h) => (
                  <th key={h}>{h}</th>
                ))}
              </tr>
            </thead>

            <tbody>
              {data.map((e, i) => (
                <tr key={`${e.timestamp}-${i}`}>
                  <td>{new Date(e.timestamp).toLocaleString()}</td>
                  <td>{e.status}</td>
                  <td title={e.endUserId ?? undefined}>{e.endUserId ?? "—"}</td>
                  <td>{e.purpose ?? "—"}</td>
                  <td>{e.consentRef ?? "—"}</td>
                  <td title={e.ownerUserId}>{e.ownerUserId.slice(0, 8)}</td>
                  <td title={e.apiKeyId}>{e.apiKeyId.slice(0, 8)}</td>
                  <td>
                    {e.provider} / {e.model}
                  </td>
                  <td>
                    {Object.entries(e.piiCounts)
                      .map(([kind, count]) => `${kind}: ${count}`)
                      .join(", ") || "—"}
                  </td>
                  <td>{e.reasonCode ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

function Erase() {
  const [id, setId] = useState("user_001");
  const [sure, setSure] = useState(false);
  const [receipt, setReceipt] = useState<ErasureReceipt>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function go() {
    setBusy(true);
    setError("");

    try {
      const response = await api.erase(id);
      setReceipt(response);
    } catch (e) {
      setError(`${(e as Error).message} Erasure is not confirmed.`);
    } finally {
      setSure(false);
      setBusy(false);
    }
  }

  return (
    <div className="max-w-lg grid gap-4">
      <label className="font-bold">
        End user ID
        <input
          className="sheet ml-3"
          value={id}
          disabled={busy}
          onChange={(e) => {
            setId(e.target.value);
            setReceipt(undefined);
            setSure(false);
            setError("");
          }}
        />
      </label>

      {sure ? (
        <div className="flex gap-3">
          <button className="btn danger" disabled={busy} onClick={go}>
            {busy ? "Erasing…" : `Yes, erase ${id}`}
          </button>

          <button onClick={() => setSure(false)}>Cancel</button>
        </div>
      ) : (
        <button
          className="btn danger justify-self-start"
          disabled={busy || !id.trim()}
          onClick={() => setSure(true)}
        >
          Erase this user's data
        </button>
      )}

      {error && (
        <p role="alert" className="text-(--red)">
          {error}
        </p>
      )}

      {receipt && (
        <div className="sheet slip" role="status">
          <h2 className="font-bold">Erasure receipt: {id}</h2>

          {receipt.deleted.map((d, i) => (
            <p key={i}>Removed from view: {d}</p>
          ))}

          {receipt.retained.map((r, i) => (
            <p key={i}>
              Retained: {r.what}. Why: {r.why}. Until: {r.untilWhen}.
            </p>
          ))}

          {receipt.failed.map((f, i) => (
            <p key={i} role="alert" className="text-(--red)">
              Failed: {f}
            </p>
          ))}
        </div>
      )}
    </div>
  );
}

function Evals() {
  const { data, error } = useLoad<EvalsResponse>(api.evals);

  if (!data) {
    return <Wait error={error} />;
  }

  const pct = (n: number) => (
    <>
      <meter value={n} min={0} max={1} className="w-20 mr-2" />
      {(n * 100).toFixed(1)}%
    </>
  );

  const results = Object.entries(data.results);

  return (
    <div className="grid gap-5">
      <p className="font-bold">Dataset: {data.set}</p>

      {results.length ? (
        <div className="overflow-x-auto">
          <table>
            <thead>
              <tr>
                <th>System</th>
                <th>TP</th>
                <th>FP</th>
                <th>FN</th>
                <th>Precision</th>
                <th>Recall</th>
                <th>F1</th>
              </tr>
            </thead>

            <tbody>
              {results.map(([name, score]) => (
                <tr key={name}>
                  <td>{name}</td>
                  <td>{score.tp}</td>
                  <td>{score.fp}</td>
                  <td>{score.fn}</td>
                  <td>{pct(score.precision)}</td>
                  <td>{pct(score.recall)}</td>
                  <td>{pct(score.f1)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <p>No evaluation results available.</p>
      )}
    </div>
  );
}

const PAGES = {
  Playground,
  "Audit log": Audit,
  Erasure: Erase,
  Evals,
};

function App() {
  const [page, setPage] = useState<keyof typeof PAGES>("Playground");

  const Page = PAGES[page];

  return (
    <>
      <header className="cover">
        <div className="max-w-5xl mx-auto px-4 pt-6">
          <h1 className="text-5xl font-bold tracking-tight">DPDP Shield</h1>

          <p className="opacity-85">
            Personal data is masked before the model sees it. DPDP-aligned.
          </p>

          <nav className="flex flex-wrap gap-1 mt-5">
            {(Object.keys(PAGES) as (keyof typeof PAGES)[]).map((p) => (
              <button
                key={p}
                aria-current={p === page ? "page" : undefined}
                onClick={() => setPage(p)}
                className="tab"
              >
                {p}
              </button>
            ))}
          </nav>
        </div>
      </header>

      <main className="max-w-5xl mx-auto px-4 py-6">
        <Page />
      </main>
    </>
  );
}

export default App;
