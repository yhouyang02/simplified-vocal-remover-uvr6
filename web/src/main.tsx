import React, { useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import i18n from "i18next";
import { initReactI18next, useTranslation } from "react-i18next";
import en from "./locales/en.json";
import zh from "./locales/zh-CN.json";
import "./style.css";

const preferred = navigator.languages.find((x) => /^(en|zh)\b/i.test(x));
const initial =
  localStorage.getItem("svr-language") ||
  (preferred?.startsWith("en") ? "en" : "zh-CN");
void i18n
  .use(initReactI18next)
  .init({
    resources: { en: { translation: en }, "zh-CN": { translation: zh } },
    lng: initial,
    fallbackLng: "zh-CN",
    interpolation: { escapeValue: false },
  });

type Job = {
  id: string;
  filename: string;
  state: string;
  progress: number;
  ahead: number;
  expires: number;
  error?: string;
};
type Ticket = {
  method: "PUT" | "POST";
  url: string;
  fields?: Record<string, string>;
};

async function api<T>(url: string, init?: RequestInit): Promise<T> {
  const r = await fetch(url, init);
  if (!r.ok)
    throw new Error((await r.json().catch(() => ({}))).code || "NETWORK");
  return r.status === 204 ? (undefined as T) : r.json();
}
function errorCode(e: unknown) {
  return e instanceof Error && Object.hasOwn(en, e.message)
    ? e.message
    : "NETWORK";
}
function transfer(
  file: File,
  ticket: Ticket,
  update: (n: number) => void,
): Promise<void> {
  return new Promise((resolve, reject) => {
    const x = new XMLHttpRequest();
    x.open(ticket.method, ticket.url);
    x.timeout = 12 * 60 * 1000;
    x.upload.onprogress = (e) => {
      if (e.lengthComputable)
        update(Math.min(99, Math.floor((100 * e.loaded) / e.total)));
    };
    x.onload = () =>
      x.status >= 200 && x.status < 300
        ? resolve()
        : reject(new Error("NETWORK"));
    x.onerror = x.ontimeout = () => reject(new Error("NETWORK"));
    if (ticket.method === "POST") {
      const form = new FormData();
      Object.entries(ticket.fields || {}).forEach(([k, v]) =>
        form.append(k, v),
      );
      form.append("file", file);
      x.send(form);
    } else x.send(file);
  });
}

function Results({ job }: { job: Job }) {
  const { t, i18n } = useTranslation();
  const players = useRef<(HTMLAudioElement | null)[]>([]);
  const previous = useRef<number | null>(null);
  const lang = i18n.language === "en" ? "en" : "zh";
  return (
    <section className="results">
      <h2>{t("done")}</h2>
      {(["vocals", "instrumental"] as const).map((stem, i) => {
        const base = "/api/jobs/" + job.id + "/files/" + stem;
        return (
          <article key={stem} className="track">
            <div className="track-title">
              <span className={"dot d" + i} />
              <h3>{t(stem)}</h3>
              <small>{t("format")}</small>
            </div>
            <audio
              aria-label={t(stem)}
              controls
              preload="none"
              src={base + "?use=preview"}
              ref={(el) => {
                players.current[i] = el;
              }}
              onPlay={(e) => {
                const current = e.currentTarget;
                const old =
                  previous.current === null
                    ? null
                    : players.current[previous.current];
                if (old && old !== current) {
                  const at = old.currentTime;
                  old.pause();
                  current.currentTime = at;
                }
                previous.current = i;
              }}
            />
            <a className="download" href={base + "?use=download&lang=" + lang}>
              {t(i ? "downloadInstrumental" : "downloadVocals")} ↓
            </a>
          </article>
        );
      })}
      <p className="note">
        {t("expires", {
          time: new Date(job.expires * 1000).toLocaleString(i18n.language),
        })}
      </p>
    </section>
  );
}

function App() {
  const { t, i18n } = useTranslation();
  const [id, setId] = useState(() => localStorage.getItem("svr-job") || "");
  const [job, setJob] = useState<Job | null>(null);
  const [busy, setBusy] = useState(false),
    [error, setError] = useState(""),
    [drag, setDrag] = useState(false);
  const [upload, setUpload] = useState(0),
    [name, setName] = useState(""),
    [refresh, setRefresh] = useState(0);
  const fileInput = useRef<HTMLInputElement>(null),
    guide = useRef<HTMLDialogElement>(null),
    sending = useRef(false);
  const remember = (next: string) => {
    if (next) localStorage.setItem("svr-job", next);
    else localStorage.removeItem("svr-job");
    setId(next);
  };
  useEffect(() => {
    document.title = t("title");
    document.documentElement.lang = i18n.language;
  }, [i18n.language, t]);
  useEffect(() => {
    if (!id || busy) return;
    let alive = true,
      timer: number;
    async function poll() {
      try {
        let next = await api<Job>("/api/jobs/" + id);
        if (next.state === "uploading") {
          await api("/api/jobs/" + id + "/submit", { method: "POST" });
          next = await api<Job>("/api/jobs/" + id);
        }
        if (!alive) return;
        setJob(next);
        setError(next.error || "");
        if (next.state === "done") {
          timer = window.setTimeout(poll, Math.max(1000, next.expires * 1000 - Date.now() + 500));
        } else if (next.state !== "failed") {
          timer = window.setTimeout(poll, 1500);
        }
      } catch (e) {
        if (alive) {
          const code = errorCode(e);
          setError(code);
          if (code === "NETWORK") timer = window.setTimeout(poll, 4000);
        }
      }
    }
    void poll();
    return () => {
      alive = false;
      clearTimeout(timer);
    };
  }, [id, busy, refresh]);
  async function reset() {
    if (id) await api("/api/jobs/" + id, { method: "DELETE" }).catch(() => {});
    remember("");
    setJob(null);
    setError("");
    setName("");
    setUpload(0);
  }
  async function select(file?: File) {
    if (!file || sending.current || id) return;
    if (!/\.(mp3|wav|flac|m4a)$/i.test(file.name)) {
      setError("FORMAT");
      return;
    }
    if (!file.size || file.size > 100000000) {
      setError("SIZE");
      return;
    }
    sending.current = true;
    setBusy(true);
    setError("");
    setName(file.name);
    setUpload(0);
    let jid = "";
    try {
      const created = await api<{ id: string; upload: Ticket }>("/api/jobs", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ filename: file.name, size: file.size }),
      });
      jid = created.id;
      remember(jid);
      await transfer(file, created.upload, setUpload);
      setUpload(100);
      await api("/api/jobs/" + jid + "/submit", { method: "POST" });
    } catch (e) {
      setError(errorCode(e));
    } finally {
      setBusy(false);
      sending.current = false;
    }
  }
  const state = busy ? "uploading" : job?.state;
  const percent = busy ? upload : job?.progress || 0;
  const finished = job?.state === "done",
    ready = !id && !busy;
  return (
    <>
      <header>
        <div className="wordmark">
          <b aria-hidden="true">∿</b>
          <span>{t("brand")}</span>
        </div>
        <nav aria-label={t("language")}>
          {["zh-CN", "en"].map((l, i) => (
            <button
              key={l}
              aria-pressed={i18n.language === l}
              onClick={() => {
                localStorage.setItem("svr-language", l);
                void i18n.changeLanguage(l);
              }}
            >
              {i ? "English" : "中文"}
            </button>
          ))}
        </nav>
      </header>
      <main>
        <h1>{t("headline")}</h1>
        <p className="intro">{t("intro")}</p>
        {ready && (
          <section
            className={"dropzone" + (drag ? " over" : "")}
            onDragOver={(e) => {
              e.preventDefault();
              setDrag(true);
            }}
            onDragLeave={() => setDrag(false)}
            onDrop={(e) => {
              e.preventDefault();
              setDrag(false);
              void select(e.dataTransfer.files[0]);
            }}
          >
            <div className="upload-symbol" aria-hidden="true">
              ↑
            </div>
            <button
              className="primary"
              onClick={() => fileInput.current?.click()}
            >
              {t("choose")}
            </button>
            <input
              hidden
              type="file"
              ref={fileInput}
              aria-label={t("uploadHint")}
              accept=".mp3,.wav,.flac,.m4a"
              onChange={(e) => {
                void select(e.target.files?.[0]);
                e.target.value = "";
              }}
            />
            <div>{t("drop")}</div>
            <small>{t("limits")}</small>
          </section>
        )}
        {(busy || id) && (
          <section className="status">
            <div className="file">{job?.filename || name || "…"}</div>
            {!finished && (
              <div aria-live="polite">
                <strong>{state ? t(state) : t("refreshing")}</strong>{" "}
                {state === "queued"
                  ? t("ahead", { count: job?.ahead || 0 })
                  : ""}
              </div>
            )}
            {["uploading", "separating"].includes(state || "") && (
              <div className="progress">
                <progress value={percent} max="100" />
                <span>{percent}%</span>
              </div>
            )}
          </section>
        )}
        {error && (
          <p role="alert" className="error">
            {t(error)}
          </p>
        )}
        {finished && job && !error && <Results key={job.id} job={job} />}
        {id && error === "NETWORK" && (
          <button
            className="secondary"
            onClick={() => setRefresh((v) => v + 1)}
          >
            {t("retryStatus")}
          </button>
        )}
        {id && !busy && (finished || Boolean(error)) && (
          <button className="secondary" onClick={() => void reset()}>
            {t("again")}
          </button>
        )}
      </main>
      <footer>
        <a
          href="https://github.com/Anjok07/ultimatevocalremovergui"
          target="_blank"
          rel="noreferrer"
        >
          {t("credit")}
        </a>
        <button onClick={() => guide.current?.showModal()}>{t("guide")}</button>
      </footer>
      <dialog ref={guide}>
        <h2>{t("guideTitle")}</h2>
        <p>{t("guideText")}</p>
        <button className="primary" onClick={() => guide.current?.close()}>
          {t("close")}
        </button>
      </dialog>
    </>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
