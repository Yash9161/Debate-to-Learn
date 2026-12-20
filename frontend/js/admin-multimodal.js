// Admin: multimodal AI. Model status, plain-language explainer, and per-course intro-video evidence
// (find on NPTEL, upload, YouTube details, analyse, delete).
DLE.initShell("admin").then(() => {
  const { el, setAlert } = DLE;
  const page = document.getElementById("page");
  const msg = el("div");
  const statusBox = el("div", {}, DLE.skeleton(3));
  const countsBox = el("div");
  const recentBody = el("tbody");
  const mediaBox = el("div", { "aria-live": "polite" });
  const STATUS = { pending: "text-bg-light border", processing: "text-bg-info", analysed: "text-bg-success", failed: "text-bg-danger" };
  const STATUS_LABEL = { pending: "Not analysed yet", processing: "Analysing", analysed: "Analysed", failed: "Failed" };
  const KIND_ICON = { video: "video", audio: "mic", image: "image", transcript: "file-text", youtube: "video" };
  let current = null;       // chosen course {id, title}
  let youtubeReady = false;

  const picker = DLE.coursePicker({ label: "Course", hint: "Search an NPTEL or free course to see and add its introduction video.",
    onPick: (c) => { current = c; loadMedia(); } });

  page.append(msg,
    el("section", { class: "card mb-4", "aria-labelledby": "mm-how" }, el("div", { class: "card-body" },
      el("h2", { class: "h5", id: "mm-how" }, "How the multimodal AI works"),
      el("p", { class: "small text-secondary" }, "Six kinds of input are read separately, each by the right tool, and then combined. "
        + "Only the first few minutes of a course's introduction video are analysed; the whole course is never downloaded."),
      DLE.multimodalExplainer())),
    el("section", { class: "card mb-4", "aria-labelledby": "mm-models" }, el("div", { class: "card-body" },
      el("h2", { class: "h5", id: "mm-models" }, "Models and settings"), statusBox, countsBox)),
    el("section", { class: "card mb-4", "aria-labelledby": "mm-course" }, el("div", { class: "card-body" },
      el("h2", { class: "h5", id: "mm-course" }, "A course's introduction video"),
      el("div", { class: "row g-2" }, el("div", { class: "col-md-8" }, picker.node)), mediaBox)),
    el("section", { class: "card", "aria-labelledby": "mm-recent" }, el("div", { class: "card-body" },
      el("h2", { class: "h5", id: "mm-recent" }, "Recently added media"),
      DLE.scrollRegion(el("table", { class: "table table-sm align-middle table-stack mb-0" },
        el("thead", {}, el("tr", {}, ["Course", "What", "From", "Status", "Analysed"].map((h) => el("th", {}, h)))),
        recentBody), "Recently added media"))));

  function modelCard(title, iconName, st, purpose) {
    const ready = st.state === "ready" || (st.files_present && st.state !== "unavailable");
    const label = st.state === "ready" ? "Loaded" : ready ? "Installed (loads on first use)"
      : st.state === "unavailable" ? "Not available" : st.download_allowed ? "Downloads on first analysis" : "Not installed";
    const cls = ready ? "text-bg-success" : st.state === "unavailable" ? "text-bg-danger" : "text-bg-warning";
    return el("div", { class: "mm-status" }, el("span", { class: "mm-step-icon" }, DLE.icon(iconName)),
      el("div", { class: "min-w-0" }, el("div", { class: "fw-semibold small" }, title),
        el("div", { class: "small text-secondary" }, `${st.model_name} · ${purpose}`),
        el("span", { class: `badge badge-status ${cls} mt-1` }, label),
        st.reason ? el("p", { class: "small text-danger mb-0 mt-1" }, st.reason) : null,
        st.how_to_fix ? el("p", { class: "small text-secondary mb-0" }, st.how_to_fix) : null));
  }

  function renderStatus(d) {
    youtubeReady = d.youtube_api_configured;
    statusBox.replaceChildren(el("div", { class: "mm-status-grid mb-3" },
      modelCard("Speech → text", "mic", d.models.speech, "intro-video speech"),
      modelCard("Pictures", "image", d.models.vision, "frames and thumbnails"),
      modelCard("Text meaning", "file-text", d.models.text, "topics and transcripts"),
      el("div", { class: "mm-status" }, el("span", { class: "mm-step-icon" }, DLE.icon("video")),
        el("div", {}, el("div", { class: "fw-semibold small" }, "Video reader"),
          el("div", { class: "small text-secondary" }, d.video_reader.package),
          el("span", { class: `badge badge-status ${d.video_reader.installed ? "text-bg-success" : "text-bg-warning"} mt-1` },
            d.video_reader.installed ? "Installed" : "Not installed"),
          el("p", { class: "small text-secondary mb-0 mt-1" }, d.youtube_api_configured
            ? "YouTube details: API key set." : "YouTube details: no API key (optional, see INSTALL.md).")))));
    const s = d.settings;
    countsBox.replaceChildren(
      el("p", { class: "small mb-1" }, el("strong", {}, `${d.courses_with_video_evidence} of ${d.courses_total}`),
        " courses have analysed intro-video evidence. ",
        `Media: ${d.media_by_status.analysed} analysed, ${d.media_by_status.pending} not analysed yet, ${d.media_by_status.failed} failed.`),
      el("p", { class: "small text-secondary mb-0" },
        `Weight of the video evidence in the score: ${s.weight}. Within it, speech counts ${Math.round(s.speech_share * 100)}% and pictures ${Math.round((1 - s.speech_share) * 100)}%. `
        + `Analysed: first ${s.analyse_seconds} s, one frame every ${s.frame_every_seconds} s. `
        + `Score history is used once a topic has ${s.trend_min_points} dated assessments; a falling topic counts up to ${Math.round(s.trend_max_boost * 100)}% more. `
        + "Picture-match scores are rough and not yet checked against faculty labels."));
    recentBody.replaceChildren();
    if (!d.recent.length) { DLE.tableMessage(recentBody, 5, "No media yet. Choose a course above to add its introduction video."); return; }
    d.recent.forEach((r) => recentBody.append(el("tr", {},
      el("td", {}, r.course_title), el("td", {}, r.kind_label), el("td", {}, r.source_label),
      el("td", {}, el("span", { class: `badge badge-status ${STATUS[r.status]}` }, STATUS_LABEL[r.status])),
      el("td", {}, r.analysed_at ? DLE.when(r.analysed_at) : "—"))));
    DLE.labelCells(recentBody.closest("table"));
  }

  async function loadStatus() {
    const r = await DLE.api("/api/media/status");
    if (!r.ok) { statusBox.replaceChildren(DLE.errorState(r.data.error, loadStatus)); return; }
    renderStatus(r.data);
  }

  // Messages appear next to the control that caused them and are scrolled into view.
  function say(box, kind, text) {
    setAlert(box, kind, text);
    if (text) box.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }

  function chips(items) { return el("div", {}, items.map((t) => el("span", { class: "mm-chip" }, t))); }

  function mediaCard(m) {
    const note = el("div", { "aria-live": "polite" });
    const analyse = el("button", { class: "btn btn-sm btn-primary", type: "button" }, m.status === "analysed" ? "Analyse again" : "Analyse");
    analyse.addEventListener("click", async () => {
      say(note, null, "");
      const r = await DLE.busy(analyse, () => DLE.api(`/api/media/${m.id}/analyse`, { method: "POST" }), "Analysing… (can take a minute)");
      if (!r.ok) { say(note, "danger", r.data.error); return; }
      DLE.toast(r.data.item.status === "analysed" ? "Analysed. Refresh a student's recommendations to use it." : "Analysis failed; see the reason on the card.",
        r.data.item.status === "analysed" ? "success" : "danger");
      loadMedia(); loadStatus();
    });
    const del = el("button", { class: "btn btn-sm btn-outline-danger", type: "button" }, DLE.icon("trash-2"), DLE.visuallyHidden("Delete "), "Delete");
    del.addEventListener("click", async () => {
      const ok = await DLE.confirmDialog({ title: "Delete this media?", danger: true, confirmLabel: "Delete",
        message: "The file, its transcript and its frames are removed. Recommendations made earlier keep their stored explanation." });
      if (!ok) return;
      const r = await DLE.busy(del, () => DLE.api(`/api/media/${m.id}`, { method: "DELETE" }));
      if (!r.ok) { say(note, "danger", r.data.error); return; }
      DLE.toast("Deleted."); loadMedia(); loadStatus();
    });
    const title = m.title || m.original_filename || m.kind_label;
    return el("article", { class: "mm-media mb-3", "aria-label": title },
      el("div", { class: "d-flex flex-wrap align-items-start gap-2 mb-2" },
        el("span", { class: "mm-step-icon" }, DLE.icon(KIND_ICON[m.kind])),
        el("div", { class: "flex-grow-1 min-w-0" }, el("div", { class: "fw-semibold" }, title),
          el("div", { class: "small text-secondary" }, [m.kind_label, m.source_label,
            m.duration_seconds ? (m.duration_seconds < 90 ? `${Math.round(m.duration_seconds)} s long` : `${Math.round(m.duration_seconds / 60)} min long`) : null,
            m.analysed_seconds ? `first ${Math.round(m.analysed_seconds)} s analysed` : null].filter(Boolean).join(" · "),
            m.source_url ? [" · ", el("a", { href: m.source_url, target: "_blank", rel: "noopener noreferrer" }, "source",
              DLE.visuallyHidden(" (opens in a new tab)"))] : null)),
        el("span", { class: `badge badge-status ${STATUS[m.status]}` }, STATUS_LABEL[m.status])),
      m.description ? el("p", { class: "small text-secondary mb-2" }, m.description) : null,
      m.notes ? el("div", { class: `alert ${m.status === "failed" ? "alert-danger" : "alert-warning"} small py-2 mb-2` }, m.notes) : null,
      m.transcript_preview ? el("details", { class: "mb-2" },
        el("summary", { class: "small" }, `What the AI heard or read (${m.transcript_words} words, ${m.transcript_source === "speech_model" ? "speech model" + (m.transcript_language ? ", language " + m.transcript_language : "") : m.transcript_source === "youtube_description" ? "YouTube title and description" : "published or uploaded transcript"})`),
        el("p", { class: "small mt-2 mb-0" }, m.transcript_preview)) : null,
      m.key_terms.length ? el("div", { class: "mb-2" }, el("div", { class: "small fw-semibold mb-1" }, "Key terms"), chips(m.key_terms)) : null,
      m.visual_labels.length ? el("div", { class: "mb-2" }, el("div", { class: "small fw-semibold mb-1" }, "What the frames mostly show (image model's guess)"),
        chips(m.visual_labels.map((v) => `${v.label} ${Math.round(v.share * 100)}%`))) : null,
      m.frames.some((f) => f.has_image) ? el("div", { class: "mm-frames mb-2" }, m.frames.filter((f) => f.has_image).slice(0, 12).map((f) =>
        el("figure", {}, el("img", { src: `/api/media/frames/${f.id}`, alt: `Frame ${f.seq + 1}${f.at_sec !== null ? ` at ${Math.round(f.at_sec)} s` : ""}`, loading: "lazy" }),
          el("figcaption", {}, f.at_sec !== null ? `${Math.round(f.at_sec)} s` : "picture")))) : null,
      note, el("div", { class: "d-flex flex-wrap gap-2" }, analyse, del));
  }

  function addForms() {
    const out = el("div", { class: "row g-3 mt-1" });
    const findMsg = el("div", { "aria-live": "polite" }), upMsg = el("div", { "aria-live": "polite" }), ytMsg = el("div", { "aria-live": "polite" });
    // 1. find on NPTEL
    const find = el("button", { class: "btn btn-sm btn-outline-primary", type: "button" }, DLE.icon("search"), "Find intro video on NPTEL");
    find.addEventListener("click", async () => {
      say(findMsg, null, "");
      const r = await DLE.busy(find, () => DLE.api(`/api/media/courses/${current.id}/find-on-nptel`, { method: "POST" }), "Reading NPTEL…");
      if (!r.ok) { say(findMsg, "warning", r.data.error); return; }
      DLE.toast("Found the intro video link on NPTEL. Press Analyse to read its first minutes."); loadMedia(); loadStatus();
    });
    // 2. upload
    const kind = el("select", { class: "form-select form-select-sm", id: "mm-kind", name: "kind", required: true },
      el("option", { value: "" }, "Choose…"), ...[["video", "Video (.mp4, .webm, .mov, .mkv)"], ["audio", "Audio (.mp3, .wav, .m4a, .ogg)"],
        ["image", "Picture (.png, .jpg, .webp)"], ["transcript", "Transcript (.txt, .srt, .vtt, .pdf)"]].map(([v, l]) => el("option", { value: v }, l)));
    const file = el("input", { class: "form-control form-control-sm", type: "file", id: "mm-file", name: "file", required: true,
      accept: ".mp4,.m4v,.mov,.webm,.mkv,.mp3,.wav,.m4a,.ogg,.png,.jpg,.jpeg,.webp,.txt,.srt,.vtt,.pdf" });
    const up = el("button", { class: "btn btn-sm btn-outline-primary", type: "submit" }, DLE.icon("upload"), "Upload");
    const upForm = el("form", { novalidate: true });
    upForm.append(DLE.field({ label: "What is it?", input: kind, cls: "mb-2" }), DLE.field({ label: "File", input: file, cls: "mb-2" }), upMsg, up);
    upForm.addEventListener("submit", async (e) => {
      e.preventDefault(); say(upMsg, null, "");
      if (!DLE.validateForm(upForm)) return;
      const fd = new FormData();
      fd.append("kind", kind.value); fd.append("file", file.files[0]);
      await DLE.busy(up, async () => {
        const tok = (await DLE.me()).csrf_token;
        let res, data;
        try {
          res = await fetch(`/api/media/courses/${current.id}/upload`, { method: "POST", body: fd, credentials: "same-origin",
            headers: { "X-CSRF-Token": tok, Accept: "application/json" } });
          data = await res.json();
        } catch (err) { say(upMsg, "danger", "Upload failed: the server did not respond."); return; }
        if (!res.ok) { DLE.showApiError(upForm, { data }, upMsg); upMsg.scrollIntoView({ block: "nearest" }); return; }
        upForm.reset(); DLE.toast("Uploaded. Press Analyse to read it."); loadMedia(); loadStatus();
      }, "Uploading…");
    });
    // 3. YouTube details
    const yt = el("input", { class: "form-control form-control-sm", id: "mm-yt", name: "url", type: "url", required: true, maxlength: 300,
      placeholder: "https://www.youtube.com/watch?v=…" });
    const ytBtn = el("button", { class: "btn btn-sm btn-outline-primary", type: "submit", disabled: youtubeReady ? null : true }, "Add YouTube details");
    const ytForm = el("form", { novalidate: true });
    ytForm.append(DLE.field({ label: "YouTube link", input: yt, cls: "mb-2",
      hint: youtubeReady ? "Only the title, description and thumbnail are read, through the official API." : "Needs YOUTUBE_API_KEY in .env (free). See docs/INSTALL.md." }), ytMsg, ytBtn);
    ytForm.addEventListener("submit", async (e) => {
      e.preventDefault(); say(ytMsg, null, "");
      if (!DLE.validateForm(ytForm)) return;
      const r = await DLE.busy(ytBtn, () => DLE.api(`/api/media/courses/${current.id}/youtube`, { method: "POST", body: { url: yt.value } }));
      if (!r.ok) { DLE.showApiError(ytForm, r, ytMsg); ytMsg.scrollIntoView({ block: "nearest" }); return; }
      ytForm.reset(); DLE.toast("YouTube details added. Press Analyse to use them."); loadMedia(); loadStatus();
    });
    out.append(
      el("div", { class: "col-lg-4" }, el("div", { class: "mm-media h-100" }, el("div", { class: "fw-semibold small mb-1" }, "1. From NPTEL's website"),
        el("p", { class: "small text-secondary" }, "Reads the course page and stores the intro video NPTEL publishes (robots.txt is checked). If NPTEL publishes it only on YouTube, its YouTube details are added instead."), findMsg, find)),
      el("div", { class: "col-lg-4" }, el("div", { class: "mm-media h-100" }, el("div", { class: "fw-semibold small mb-1" }, "2. Upload a file"), upForm)),
      el("div", { class: "col-lg-4" }, el("div", { class: "mm-media h-100" }, el("div", { class: "fw-semibold small mb-1" }, "3. YouTube details"), ytForm)));
    return out;
  }

  async function loadMedia() {
    if (!current) { mediaBox.replaceChildren(); return; }
    mediaBox.replaceChildren(DLE.skeleton(3));
    const r = await DLE.api(`/api/media/courses/${current.id}`);
    if (!r.ok) { mediaBox.replaceChildren(DLE.errorState(r.data.error, loadMedia)); return; }
    const items = r.data.items;
    mediaBox.replaceChildren(
      el("h3", { class: "h6 mt-3" }, current.title),
      items.length ? el("div", {}, items.map(mediaCard))
        : DLE.emptyState("No intro video yet", "Add one below: find it on NPTEL, upload a file, or add YouTube details.", null, "video"),
      addForms());
  }

  loadStatus();
});
