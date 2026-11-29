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
  ICONS.other = '<svg class="crop-icon" viewBox="0 0 40 40" aria-hidden="true"><path d="M20 35C20 21 26 10 35 5c2 14-3 26-15 30z" fill="#3f8f4f"/><path d="M20 35C18 26 12 19 5 16c-1 10 5 17 15 19z" fill="#7cb86a"/></svg>';
  function iconFor(id) { return ICONS[id] || ICONS.other; }

  // Crop picker: a dropdown, so the list can grow without crowding the screen.
  function renderCrops(kb) {
    var box = $("crops"); box.textContent = "";
    var icon = el("span", { "class": "crop-pick-icon", "aria-hidden": "true" });
    var sel = el("select", { id: "crop-select", "aria-label": T("h_crop") });
    sel.appendChild(el("option", { value: "", text: T("crop_placeholder") }));
    Object.keys(kb.crops)
      .sort(function (a, b) { return cropName(a, kb).localeCompare(cropName(b, kb)); })
      .forEach(function (id) {
        var o = el("option", { value: id, text: cropName(id, kb) });
        if (state.crop === id) o.selected = true;
        sel.appendChild(o);
      });
    function paint() {
      icon.innerHTML = state.crop ? iconFor(state.crop) : "";
      box.classList.toggle("chosen", !!state.crop);
    }
    sel.addEventListener("change", function () { state.crop = sel.value || null; paint(); refresh(); });
    box.appendChild(icon); box.appendChild(sel); paint();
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
    askError(""); $("ask-result").hidden = true; $("ask-loading").hidden = false; $("ask-go").disabled = true;
    api("/api/ask", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ question: q }) })
      .then(parse).then(function (r) { state.lastAsk = r; renderAnswer(r, true); })
      .catch(function (err) { askError(err.message === "Failed to fetch" ? T("err_net_ask") : err.message); })
      .then(function () { $("ask-loading").hidden = true; askRefresh(); });
  });

  function askHead(o) {
    return { answered: ["identified", T("badge_answered")], passages_only: ["possible_verify", T("badge_passages")],
             no_verified_info: ["not_identified", T("badge_noinfo")], ai_knowledge: ["ai_knowledge", T("badge_ai")],
             not_farming: ["not_farming", T("badge_notfarming")] }[o] || ["not_identified", T("badge_noinfo")];
  }

  function renderAnswer(r, scroll) {
    var box = $("ask-result"); box.textContent = "";
    var h = askHead(r.outcome);
    box.appendChild(el("span", { "class": "badge " + h[0], text: h[1] }));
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
    if ($("q").value.trim().length >= 3) $("ask-form").dispatchEvent(new Event("submit", { cancelable: true }));
  }

  /* ---------- start-up ---------- */
  applyStatic();
  api("/api/health").then(function (r) { return r.json(); }).then(function (h) { $("demo-banner").hidden = h.mode !== "demo"; }).catch(function () {});
  loadKb();
  if ("serviceWorker" in navigator) { navigator.serviceWorker.register("sw.js").catch(function () {}); }
})();
