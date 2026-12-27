// TEMP probe 2026-12-27: find Fanqie reader "listen" floating button config field.
// Privacy: records ONLY endpoint path, key names, and bool/number/short-enum values
// for keys matching tts/audio/listen/float/entrance/reader/voice/speech.
// Never records tokens, cookies, user info, or chapter content. Parse failure = pass through.
(function () {
  try {
    var url = ($request && $request.url) || "";
    var path = url.split("?")[0].replace(/^https?:\/\/[^\/]+/, "");
    // Skip obvious chapter-content endpoints entirely.
    if (/chapter|content|full.?text|paragraph/i.test(path)) { $done({}); return; }
    var body = ($response && $response.body) || "";
    if (!body || body.length > 2000000) { $done({}); return; }
    var obj;
    try { obj = JSON.parse(body); } catch (e) { $done({}); return; }
    var KW = /(tts|audio|listen|float|entrance|reader|voice|speech|read.?aloud|hang|pendant|suspend)/i;
    var hits = [];
    var seen = 0;
    function walk(o, p, depth) {
      if (!o || typeof o !== "object" || depth > 8 || seen > 20000) return;
      for (var k in o) {
        if (!Object.prototype.hasOwnProperty.call(o, k)) continue;
        seen++;
        var v = o[k];
        var np = p ? p + "." + k : k;
        if (KW.test(k)) {
          if (typeof v === "boolean" || typeof v === "number") hits.push(np + "=" + v);
          else if (typeof v === "string" && v.length <= 24 && !/^[A-Za-z0-9_\-\.]{16,}$/.test(v)) hits.push(np + "=" + v);
          else if (v && typeof v === "object") hits.push(np + "={" + Object.keys(v).slice(0, 20).join(",") + "}");
        }
        if (v && typeof v === "object") walk(v, np, depth + 1);
      }
    }
    walk(obj, "", 0);
    var topKeys = (obj && typeof obj === "object") ? Object.keys(obj).slice(0, 30).join(",") : "";
    var rec = { t: Date.now(), path: path, top: topKeys, hits: hits.slice(0, 60) };
    var store = [];
    try { store = JSON.parse($persistentStore.read("fq_probe_tmp_v1") || "[]"); } catch (e) { store = []; }
    // Dedupe by path+hits signature, cap 80 records.
    var sig = rec.path + "|" + rec.hits.join(";");
    store = store.filter(function (r) { return (r.path + "|" + (r.hits || []).join(";")) !== sig; });
    store.push(rec);
    if (store.length > 80) store = store.slice(store.length - 80);
    $persistentStore.write(JSON.stringify(store), "fq_probe_tmp_v1");
    if (hits.length) {
      $notification.post("番茄探针(临时)", path, hits.slice(0, 8).join("\n"));
    }
  } catch (e) {}
  $done({});
})();
