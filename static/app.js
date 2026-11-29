(function () {
  "use strict";
  var $ = function (id) { return document.getElementById(id); };
  var state = { crop: null, file: null, kb: null, lang: "en", last: null, lastAsk: null, lastSrc: null };

  try { var saved = localStorage.getItem("cropguard_lang"); if (saved === "sw" || saved === "en") state.lang = saved; } catch (e) {}

  function T(k) { var d = window.CG_TEXT[state.lang] || {}; return d[k] != null ? d[k] : (window.CG_TEXT.en[k] || k); }
  function el(tag, props, children) {
    var n = document.createElement(tag);
    Object.keys(props || {}).forEach(function (k) {
      if (k === "text") n.textContent = props[k]; else n.setAttribute(k, props[k]);
    });
    (children || []).forEach(function (c) { n.appendChild(c); });
    return n;
  }
  function api(url, opts) {
    opts = opts || {}; opts.headers = opts.headers || {};
    opts.headers["X-Lang"] = state.lang;
    return fetch(url, opts);
  }
  function parse(r) {
    return r.json().catch(function () { return {}; }).then(function (j) {
      if (!r.ok) throw new Error(typeof j.detail === "string" ? j.detail : T("err_generic"));
      return j;
    });
  }

  /* ---------- static text ---------- */
  function applyStatic() {
    document.documentElement.lang = state.lang;
    document.querySelectorAll("[data-i18n]").forEach(function (n) { n.textContent = T(n.getAttribute("data-i18n")); });
    document.querySelectorAll("[data-i18n-html]").forEach(function (n) { n.innerHTML = T(n.getAttribute("data-i18n-html")); });
    document.querySelectorAll("[data-i18n-placeholder]").forEach(function (n) { n.setAttribute("placeholder", T(n.getAttribute("data-i18n-placeholder"))); });
    $("lang").value = state.lang;
    var ex = $("examples"); ex.textContent = "";
    ["ex1", "ex2", "ex3", "ex4"].forEach(function (k) {
      var b = el("button", { type: "button", "class": "chip", text: T(k) });
      b.addEventListener("click", function () { $("q").value = T(k); askRefresh(); $("q").focus(); });
      ex.appendChild(b);
    });
  }

  /* ---------- tabs ---------- */
  var tabs = ["diagnose", "ask", "library", "about"];
  tabs.forEach(function (name) { $("tab-" + name).addEventListener("click", function () { showTab(name); }); });
  function showTab(name) {
    tabs.forEach(function (t) {
      var on = t === name;
      $("tab-" + t).setAttribute("aria-selected", on ? "true" : "false");
      $("panel-" + t).hidden = !on;
    });
    if (name === "library") loadKb();
    if (name === "about") loadSources();
  }

  /* ---------- knowledge base (cached per language for offline use) ---------- */
  function loadKb() {
    var key = "cropguard_kb_" + state.lang;
    return api("/api/kb?lang=" + state.lang).then(function (r) { return r.json(); }).then(function (kb) {
      state.kb = kb;
      try { localStorage.setItem(key, JSON.stringify(kb)); } catch (e) {}
      return kb;
    }).catch(function () {
      state.kb = null;
      try { state.kb = JSON.parse(localStorage.getItem(key)) || JSON.parse(localStorage.getItem("cropguard_kb_en")); } catch (e) {}
      return state.kb;
    }).then(function (kb) {
      if (kb) { renderCrops(kb); renderLibrary(kb); $("about-disclaimer").textContent = kb.disclaimer; }
      else { $("library").textContent = T("lib_offline"); }
      return kb;
    });
  }

  function cropName(id, kb) {
    var c = kb && kb.crops[id];
    if (state.lang === "sw" && c && c.name_sw) return c.name_sw;
    return (c && c.name) || id;
  }
  function condName(c) { return (state.lang === "sw" && c.name_sw) ? c.name_sw : c.name; }
  function typeLabel(t) { return t === "healthy" ? T("type_healthy") : t === "pest" ? T("type_pest") : T("type_disease"); }

  var ICONS = {
    maize: '<svg class="crop-icon" viewBox="0 0 40 40" aria-hidden="true"><path d="M20 4c5 0 7.5 6 7.5 13.5S24.5 33 20 33s-7.5-8-7.5-15.5S15 4 20 4z" fill="#f3b61f" stroke="#b07c00" stroke-width="1.2"/><path d="M15 12h10M14 17h12M14.5 22h11M16 27h8M20 5v27" stroke="#b07c00" stroke-width="1" opacity=".55"/><path d="M20 36c-6-2-10-8-10-17 4 4 7 9 10 17zM20 36c6-2 10-8 10-17-4 4-7 9-10 17z" fill="#3f8f4f"/></svg>',
    tomato: '<svg class="crop-icon" viewBox="0 0 40 40" aria-hidden="true"><circle cx="20" cy="22" r="13" fill="#d8402f"/><path d="M13 16c2-2 4-3 7-3" stroke="#fff" stroke-width="2" stroke-linecap="round" opacity=".45" fill="none"/><path d="M20 10l2.5 3.5 4-1.5-2 3.5 4 1-5 1-3.5 2-3.5-2-5-1 4-1-2-3.5 4 1.5z" fill="#3f8f4f"/><path d="M20 11V5.5" stroke="#3f8f4f" stroke-width="2.2" stroke-linecap="round"/></svg>'
  };
  var G = "#3f8f4f", G2 = "#7cb86a";
  function svg(body) { return '<svg class="crop-icon" viewBox="0 0 40 40" aria-hidden="true">' + body + '</svg>'; }
  ICONS.beans = svg('<path d="M9 23c0-7 6-12 12-11 6 1 9 6 9 11s-5 9-11 9-10-3-10-9z" fill="#a0442f"/><path d="M14 19c2-2 5-3 8-2" stroke="#fff" stroke-width="2" stroke-linecap="round" opacity=".45" fill="none"/><path d="M20 12c-1-3 1-6 5-7" stroke="' + G + '" stroke-width="2.4" stroke-linecap="round" fill="none"/><path d="M25 5c3-1 6 1 7 4-3 1-6 0-7-4z" fill="' + G + '"/>');
  ICONS.potato = svg('<path d="M8 22c0-7 6-12 13-12s12 5 12 11-5 11-12 11S8 29 8 22z" fill="#c99a5b" stroke="#9b7238" stroke-width="1.2"/><circle cx="15" cy="20" r="1.3" fill="#8a6230"/><circle cx="24" cy="17" r="1.2" fill="#8a6230"/><circle cx="27" cy="25" r="1.3" fill="#8a6230"/><circle cx="18" cy="27" r="1.1" fill="#8a6230"/>');
  ICONS.kale = svg('<path d="M20 36V18" stroke="' + G + '" stroke-width="2.4" stroke-linecap="round"/><path d="M20 22c-8 0-13-6-12-15 3 1 4 3 6 2s3 2 5 2 1 5 1 11z" fill="#2f7a41"/><path d="M20 22c8 0 13-6 12-15-3 1-4 3-6 2s-3 2-5 2-1 5-1 11z" fill="' + G2 + '"/><path d="M20 30c-6 0-10-3-10-8 4 1 7 3 10 8zM20 30c6 0 10-3 10-8-4 1-7 3-10 8z" fill="' + G + '"/>');
  ICONS.cabbage = svg('<circle cx="20" cy="21" r="14" fill="' + G2 + '"/><path d="M20 7c-6 4-8 9-8 14s3 10 8 14c5-4 8-9 8-14s-2-10-8-14z" fill="#a8d38f"/><path d="M20 10v24M14 15c3 3 4 6 4 10M26 15c-3 3-4 6-4 10" stroke="#5c9e4d" stroke-width="1.3" fill="none"/>');
  ICONS.cassava = svg('<path d="M10 30c4-6 12-12 22-14-2 6-10 15-18 17-3 1-5-1-4-3z" fill="#9b6a3c"/><path d="M13 30c4-4 10-9 17-12" stroke="#f1e1c4" stroke-width="1.6" fill="none"/><path d="M26 15l3-9M26 15l-5-8M26 15l8-4" stroke="' + G + '" stroke-width="2.6" stroke-linecap="round"/>');
  ICONS.sorghum = svg('<path d="M20 37V17" stroke="' + G + '" stroke-width="2.4" stroke-linecap="round"/><ellipse cx="20" cy="11" rx="6" ry="8" fill="#b5523a"/><circle cx="17" cy="8" r="1.6" fill="#d77b5f"/><circle cx="22" cy="10" r="1.6" fill="#d77b5f"/><circle cx="18" cy="14" r="1.6" fill="#d77b5f"/><path d="M20 28c-5-1-9-4-11-9 5 1 8 4 11 9zM20 24c5-1 9-4 11-9-5 1-8 4-11 9z" fill="' + G2 + '"/>');
  ICONS.banana = svg('<path d="M8 13c2 12 12 19 24 15-1 3-4 6-9 6C13 34 6 24 8 13z" fill="#f3c623" stroke="#b78f00" stroke-width="1.2"/><path d="M11 15c3 9 10 14 19 13" stroke="#b78f00" stroke-width="1" opacity=".6" fill="none"/><path d="M8 13l-1-4 3 1z" fill="#6b4f1d"/>');
  ICONS.other = svg('<path d="M20 35C20 21 26 10 35 5c2 14-3 26-15 30z" fill="' + G + '"/><path d="M20 35C18 26 12 19 5 16c-1 10 5 17 15 19z" fill="' + G2 + '"/>');
  function iconFor(id) { return ICONS[id] || ICONS.other; }

  // Crop picker: a button that opens a list just below it, with a picture beside every crop.
  function renderCrops(kb) {
    var box = $("crops"); box.textContent = "";
    var ids = Object.keys(kb.crops).sort(function (a, b) { return cropName(a, kb).localeCompare(cropName(b, kb)); });
    var btn = el("button", { type: "button", id: "crop-btn", "class": "crop-btn", "aria-haspopup": "listbox", "aria-expanded": "false", "aria-controls": "crop-list" });
    var list = el("ul", { id: "crop-list", "class": "crop-list", role: "listbox", "aria-label": T("h_crop"), tabindex: "-1" });
    list.hidden = true;
    ids.forEach(function (id) {
      var li = el("li", { role: "option", id: "crop-opt-" + id, "data-id": id, tabindex: "-1", "aria-selected": String(state.crop === id) });
      li.innerHTML = iconFor(id);
      li.appendChild(el("span", { text: cropName(id, kb) }));
      li.addEventListener("click", function () { choose(id); });
      list.appendChild(li);
    });
    function paintBtn() {
      btn.innerHTML = state.crop ? iconFor(state.crop) : "";
      btn.appendChild(el("span", { "class": "crop-btn-text", text: state.crop ? cropName(state.crop, kb) : T("crop_placeholder") }));
      box.classList.toggle("chosen", !!state.crop);
    }
    function opts() { return Array.prototype.slice.call(list.children); }
    function open() {
      list.hidden = false; btn.setAttribute("aria-expanded", "true");
      var cur = state.crop ? $("crop-opt-" + state.crop) : opts()[0];
      cur.focus(); cur.scrollIntoView({ block: "nearest" });
      var r = list.getBoundingClientRect();
      if (r.bottom > window.innerHeight) window.scrollBy({ top: r.bottom - window.innerHeight + 16, behavior: "smooth" });
    }
    function close(focusBtn) { list.hidden = true; btn.setAttribute("aria-expanded", "false"); if (focusBtn) btn.focus(); }
    function choose(id) {
      state.crop = id;
      opts().forEach(function (o) { o.setAttribute("aria-selected", String(o.getAttribute("data-id") === id)); });
      paintBtn(); close(true); refresh();
    }
    btn.addEventListener("click", function () { list.hidden ? open() : close(); });
    btn.addEventListener("keydown", function (e) { if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); open(); } });
    list.addEventListener("keydown", function (e) {
      var o = opts(), i = o.indexOf(document.activeElement);
      if (e.key === "ArrowDown") { e.preventDefault(); o[Math.min(i + 1, o.length - 1)].focus(); }
      else if (e.key === "ArrowUp") { e.preventDefault(); o[Math.max(i - 1, 0)].focus(); }
      else if (e.key === "Home") { e.preventDefault(); o[0].focus(); }
      else if (e.key === "End") { e.preventDefault(); o[o.length - 1].focus(); }
      else if (e.key === "Enter" || e.key === " ") { e.preventDefault(); if (i >= 0) choose(o[i].getAttribute("data-id")); }
      else if (e.key === "Escape") { e.preventDefault(); close(true); }
      else if (e.key === "Tab") { close(false); }
    });
    state.closeCrops = close;
    box.appendChild(btn); box.appendChild(list); paintBtn();
  }

  var CATS = [["cultural", "cat_cultural"], ["botanical", "cat_botanical"], ["biological", "cat_biological"], ["chemical", "cat_chemical"]];

  function adviceBlocks(treat, texts) {
    var out = [], n = 0;
    CATS.forEach(function (c) {
      var items = (treat && treat[c[0]]) || [];
      if (!items.length) return;
      var b = el("div", { "class": "advice-block " + c[0] }, [el("h4", { text: T(c[1]) })]);
      var ul = el("ul");
      items.forEach(function (t, i) { ul.appendChild(el("li", { text: texts ? texts[n] : t })); n++; });
      b.appendChild(ul); out.push(b);
    });
    return out;
  }
  function flat(treat) {
    var a = []; CATS.forEach(function (c) { ((treat && treat[c[0]]) || []).forEach(function (t) { a.push(t); }); }); return a;
  }

  function sourceList(sources) {
    if (!sources || !sources.length) return [];
    var ul = el("ul");
    sources.forEach(function (s) {
      var li = el("li");
      li.appendChild(el("a", { href: s.url, target: "_blank", rel: "noopener noreferrer", text: s.title }));
      ul.appendChild(li);
    });
    return [el("h4", { text: T("sources") }), ul];
  }

  function renderLibrary(kb) {
    var lib = $("library"); lib.textContent = "";
    lib.appendChild(el("p", { "class": "caution-box", text: kb.caution || T("caution") }));
    Object.keys(kb.crops).forEach(function (cid) {
      var hh = el("h2"); hh.innerHTML = iconFor(cid); hh.appendChild(document.createTextNode(cropName(cid, kb))); lib.appendChild(hh);
      kb.conditions.filter(function (c) { return c.crop === cid && c.type !== "healthy"; }).forEach(function (c) {
        var sum = el("summary", { text: condName(c) }, [el("span", { "class": "pill " + c.type, text: typeLabel(c.type) })]);
        var d = el("details", { id: "lib-" + c.id }, [sum]);
        d.appendChild(el("p", { "class": "meta", text: T("look_prefix") + c.look_hint }));
        var blocks = adviceBlocks(c.treatments);
        if (blocks.length) { blocks.forEach(function (b) { d.appendChild(b); }); }
        else { d.appendChild(el("p", { "class": "notice", text: T("awaiting") })); }
        sourceList(c.sources).forEach(function (n) { d.appendChild(n); });
        lib.appendChild(d);
      });
    });
  }

  /* ---------- AI translation of English advice (Swahili mode only) ---------- */
  // Adds a toggle that swaps `holder` content between English and an AI translation.
  function translatable(texts, holder, build) {
    if (state.lang !== "sw" || !texts.length) { build(texts); return; }
    var bar = el("div", { "class": "tr-bar" });
    var note = el("p", { "class": "notice", text: T("tr_note") });
    var btn = el("button", { type: "button", text: T("tr_btn") });
    var showing = "en", cache = null;
    bar.appendChild(btn);
    holder.appendChild(bar);
    build(texts);
    btn.addEventListener("click", function () {
      if (showing === "sw") { showing = "en"; build(texts); btn.textContent = T("tr_btn"); note.remove(); return; }
      function show(tx) { showing = "sw"; build(tx); btn.textContent = T("tr_show_en"); bar.appendChild(note); }
      if (cache) { show(cache); return; }
      btn.disabled = true;
      api("/api/translate", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ texts: texts }) })
        .then(parse).then(function (j) {
          if (j.translated) { cache = j.texts; show(cache); }
          else { bar.appendChild(el("p", { "class": "notice", text: T("tr_failed") })); }
        }).catch(function () { bar.appendChild(el("p", { "class": "notice", text: T("err_generic") })); })
        .then(function () { btn.disabled = false; });
    });
  }

  /* ---------- photo handling ---------- */
  function onFile(e) {
    var f = e.target.files && e.target.files[0];
    if (!f) return;
    state.file = f;
    $("preview").src = URL.createObjectURL(f);
    $("file-name").textContent = f.name + " (" + Math.round(f.size / 1024) + " KB)";
    $("preview-wrap").hidden = false;
    $("viewfinder").classList.add("has-photo");
    refresh();
  }
  $("cam").addEventListener("change", onFile);
  $("gal").addEventListener("change", onFile);
  function refresh() { $("go").disabled = !(state.crop && state.file); }

  /* ---------- identify ---------- */
  function showError(msg) { var e = $("error"); e.textContent = msg; e.hidden = !msg; }

  $("form").addEventListener("submit", function (ev) {
    ev.preventDefault();
    if (!state.crop || !state.file) return;
    showError(""); $("result").hidden = true; $("loading").hidden = false; $("go").disabled = true;
    var fd = new FormData();
    fd.append("crop", state.crop); fd.append("image", state.file);
    api("/api/identify", { method: "POST", body: fd }).then(parse).then(function (r) { state.last = r; renderResult(r, true); })
      .catch(function (err) { showError(err.message === "Failed to fetch" ? T("err_net_photo") : err.message); })
      .then(function () { $("loading").hidden = true; refresh(); });
  });

  function headFor(o) { return { identified: T("head_identified"), possible_verify: T("head_possible"), not_identified: T("head_none") }[o]; }

  function renderResult(r, scroll) {
    var box = $("result"); box.textContent = "";
    box.appendChild(el("span", { "class": "badge " + r.outcome, text: headFor(r.outcome) }));
    if (r.demo) box.appendChild(el("p", { "class": "notice", text: T("demo_result") }));
    box.appendChild(el("p", { "class": "caution-box", text: r.caution || T("caution") }));

    if (r.condition) {
      box.appendChild(el("h3", { text: condName(r.condition) }));
      box.appendChild(el("p", { "class": "meta", text: typeLabel(r.condition.type) }));
      var lvl = { low: 1, medium: 2, high: 3 }[r.confidence] || 0;
      box.appendChild(el("div", { "class": "conf", "data-level": String(lvl) }, [
        el("span", { "class": "bars", "aria-hidden": "true" }, [el("i"), el("i"), el("i")]),
        el("span", { text: T("ai_conf") + ": " + T("conf_" + r.confidence) })]));
    } else {
      box.appendChild(el("h3", { text: T("no_match") }));
    }
    if (r.reason) box.appendChild(el("p", { text: r.reason }));

    if (r.symptoms && r.symptoms.length) {
      box.appendChild(el("h4", { text: T("saw") }));
      var ul = el("ul"); r.symptoms.forEach(function (s) { ul.appendChild(el("li", { text: s })); }); box.appendChild(ul);
    }

    if (r.outcome === "possible_verify") {
      box.appendChild(el("p", { "class": "notice", text: T("not_certain") }));
      [r.condition].concat(r.alternatives || []).filter(Boolean).forEach(function (c) {
        if (c.type === "healthy") return;
        var a = el("a", { href: "#", text: T("see_lib").replace("{x}", condName(c)) });
        a.addEventListener("click", function (e) { e.preventDefault(); openLib(c.id); });
        box.appendChild(el("p", {}, [a]));
      });
    }
    if (r.outcome === "not_identified") box.appendChild(el("p", { text: T("try_again") }));
    if (r.outcome === "identified" && r.condition && r.condition.type === "healthy") box.appendChild(el("p", { text: T("healthy_note") }));
    if (r.outcome === "identified" && r.condition && r.condition.type !== "healthy") {
      if (r.advice) {
        box.appendChild(el("h4", { text: T("options") }));
        box.appendChild(el("p", { "class": "meta", text: T("stop_line") }));
        var holder = el("div"); box.appendChild(holder);
        var area = el("div");
        translatable(flat(r.advice), holder, function (tx) {
          area.textContent = "";
          adviceBlocks(r.advice, tx).forEach(function (b) { area.appendChild(b); });
          if (!area.parentNode) holder.appendChild(area);
        });
      } else {
        box.appendChild(el("p", { "class": "notice", text: T("no_guidance") }));
      }
      sourceList(r.sources).forEach(function (n) { box.appendChild(n); });
    }
    box.appendChild(el("p", { "class": "disclaimer", text: r.disclaimer }));
    box.hidden = false;
    if (scroll) box.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  function openLib(id) {
    showTab("library");
    loadKb().then(function () {
      var d = $("lib-" + id);
      if (d) { d.open = true; d.scrollIntoView({ behavior: "smooth", block: "start" }); }
    });
  }

  /* ---------- ask a farming question ---------- */
  function askRefresh() { $("ask-go").disabled = $("q").value.trim().length < 3; }
  $("q").addEventListener("input", askRefresh);
  function askError(msg) { var e = $("ask-error"); e.textContent = msg; e.hidden = !msg; }

  $("ask-form").addEventListener("submit", function (ev) {
    ev.preventDefault();
    var q = $("q").value.trim(); if (q.length < 3) return;
    askQuestion(q);
  });
  // After a good answer the box is emptied, ready for the next question; the question
  // asked is shown above its answer. If something fails, the text stays so it can be resent.
  function askQuestion(q) {
    askError(""); $("ask-result").hidden = true; $("ask-loading").hidden = false; $("ask-go").disabled = true;
    api("/api/ask", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ question: q }) })
      .then(parse).then(function (r) {
        state.lastAsk = r; state.lastQ = q;
        if ($("q").value.trim() === q) $("q").value = "";
        renderAnswer(r, true);
      })
      .catch(function (err) { askError(err.message === "Failed to fetch" ? T("err_net_ask") : err.message); })
      .then(function () { $("ask-loading").hidden = true; askRefresh(); });
  }

  function askHead(o) {
    return { answered: ["identified", T("badge_answered")], passages_only: ["possible_verify", T("badge_passages")],
             no_verified_info: ["not_identified", T("badge_noinfo")], ai_knowledge: ["ai_knowledge", T("badge_ai")],
             not_farming: ["not_farming", T("badge_notfarming")] }[o] || ["not_identified", T("badge_noinfo")];
  }

  function renderAnswer(r, scroll) {
    var box = $("ask-result"); box.textContent = "";
    var h = askHead(r.outcome);
    box.appendChild(el("span", { "class": "badge " + h[0], text: h[1] }));
    if (state.lastQ) box.appendChild(el("p", { "class": "asked" }, [el("span", { "class": "asked-label", text: T("you_asked") }), el("span", { text: state.lastQ })]));
    if (r.demo) box.appendChild(el("p", { "class": "notice", text: T("demo_ask") }));
    if (r.outcome === "ai_knowledge") box.appendChild(el("p", { "class": "notice", text: T("ai_notice") }));
    box.appendChild(el("p", { "class": "caution-box", text: r.caution || T("caution") }));
    if (r.answer) r.answer.split(/\n+/).forEach(function (para) { if (para.trim()) box.appendChild(el("p", { text: para.trim() })); });
    if (r.outcome === "ai_knowledge" && r.certainty) box.appendChild(el("p", { "class": "meta", text: T("ai_cert") + ": " + T("conf_" + r.certainty) }));
    if (r.message) box.appendChild(el("p", { text: r.message }));
    if (r.gaps) {
      box.appendChild(el("h4", { text: r.outcome === "ai_knowledge" ? T("h_confirm") : T("h_gaps") }));
      box.appendChild(el("p", { "class": "notice", text: r.gaps }));
    }
    if (r.sources && r.sources.length) {
      box.appendChild(el("h4", { text: T("sources") }));
      r.sources.forEach(function (s) {
        var card = el("div", { "class": "source-card" });
        card.appendChild(el("a", { href: s.url, target: "_blank", rel: "noopener noreferrer", text: s.title }));
        card.appendChild(el("div", { "class": "kind", text: s.kind + " · " + s.publisher + " · " + s.year + " · " + s.region }));
        box.appendChild(card);
      });
    }
    if (r.passages && r.passages.length) {
      var d = el("details", {}, [el("summary", { text: T("show_src") })]);
      r.passages.forEach(function (p) { d.appendChild(el("blockquote", { text: "[" + p.sid + "] " + p.text })); });
      box.appendChild(d);
    }
    box.appendChild(el("p", { "class": "disclaimer", text: r.disclaimer }));
    var again = el("button", { type: "button", "class": "btn secondary ask-again", text: T("ask_another") });
    again.addEventListener("click", function () {
      $("q").value = ""; askRefresh();
      $("ask-form").scrollIntoView({ behavior: "smooth", block: "center" });
      $("q").focus({ preventScroll: true });
    });
    box.appendChild(again);
    box.hidden = false;
    if (scroll) box.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  function loadSources() {
    var ul = $("source-list"); if (ul.children.length) return;
    api("/api/sources").then(function (r) { return r.json(); }).then(function (j) {
      j.documents.forEach(function (d) {
        var li = el("li");
        li.appendChild(el("a", { href: d.url, target: "_blank", rel: "noopener noreferrer", text: d.title }));
        li.appendChild(document.createTextNode(" – " + d.kind + ", " + d.publisher + ", " + d.year + " (" + d.region + ")"));
        ul.appendChild(li);
      });
    }).catch(function () { ul.appendChild(el("li", { text: T("src_offline") })); });
  }

  /* ---------- language switch ---------- */
  $("lang").addEventListener("change", function () {
    state.lang = $("lang").value === "sw" ? "sw" : "en";
    try { localStorage.setItem("cropguard_lang", state.lang); } catch (e) {}
    applyStatic();
    // Server-written text (reasons, caution, answers) was produced in the old language: ask again for it.
    $("result").hidden = true; $("ask-result").hidden = true;
    if (state.last) { reidentify(); }
    if (state.lastAsk) { reask(); }
    loadKb();
    if (!$("panel-about").hidden) { $("source-list").textContent = ""; loadSources(); }
  });
  // Results are re-fetched in the new language so every sentence is in the chosen language.
  function reidentify() {
    if (!state.crop || !state.file) { $("result").hidden = true; return; }
    $("form").dispatchEvent(new Event("submit", { cancelable: true }));
  }
  function reask() {
    if (state.lastQ) askQuestion(state.lastQ);
  }

  document.addEventListener("click", function (e) { if (state.closeCrops && !$("crops").contains(e.target)) state.closeCrops(false); });

  /* ---------- start-up ---------- */
  applyStatic();
  api("/api/health").then(function (r) { return r.json(); }).then(function (h) { $("demo-banner").hidden = h.mode !== "demo"; }).catch(function () {});
  loadKb();
  if ("serviceWorker" in navigator) { navigator.serviceWorker.register("sw.js").catch(function () {}); }
})();
