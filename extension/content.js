// Only handle tabs opened by run.cmd.
(async () => {
  const session = /^#mhw-([a-f0-9]{32})$/.exec(location.hash)?.[1];
  if (!session || !/^\/[a-zA-Z0-9]+\/?$/.test(location.pathname)) return;
  const path = location.pathname.replace(/\/$/, "");
  const page = location.origin + path;
  const wait = ms => new Promise(resolve => setTimeout(resolve, ms));
  const version = chrome.runtime.getManifest().version;
  let phase = "page";
  const ask = data => chrome.runtime.sendMessage({session, page, version, phase, ...data});
  let state = await ask({});
  if (state.status !== "next" || state.page !== page) return;
  const id = state.id;
  const notice = document.createElement("div");
  notice.setAttribute("role", "status");
  notice.style.cssText = "position:fixed;bottom:12px;left:12px;right:12px;z-index:2147483647;padding:14px;color:white;font:16px system-ui;border-radius:8px;pointer-events:none;text-align:center";
  function show(text, warning = false) {
    notice.style.backgroundColor = warning ? "#8b3516" : "#103b35";
    notice.textContent = "aria2c  -  " + text;
    if (!notice.isConnected) document.body?.append(notice);
  }

  function extract(text) {
    const normalized = (text || "").replaceAll("\\/", "/").replaceAll("&amp;", "&");
    const direct = normalized.match(/https:\/\/(?:[a-z0-9-]+\.)?fuckingfast\.co\/dl\/[a-zA-Z0-9_~.+=%/?&-]+/i);
    if (direct) return direct[0];
    const relative = normalized.match(/(?:^|["'\s])(\/dl\/[a-zA-Z0-9_~.+=%/?&-]+)/);
    return relative ? location.origin + relative[1] : null;
  }

  // The button points to an HTMX endpoint. Read the reply as text and never run it.
  async function requestLink(endpoint) {
    show("Getting the link. No need to click Download.");
    const response = await fetch(endpoint, {
      method: "POST", mode: "same-origin", credentials: "same-origin",
      redirect: "manual", cache: "no-store", referrerPolicy: "strict-origin-when-cross-origin",
      headers: {"HX-Request": "true", "HX-Current-URL": page, "Accept": "text/html, */*"},
      body: new URLSearchParams(), signal: AbortSignal.timeout(20000)
    });
    if (response.headers.get("cf-mitigated") === "challenge") {
      phase = "challenge";
      throw Error("Chrome needs you to finish a verification check.");
    }
    if (response.type === "opaqueredirect") {
      phase = "redirect";
      throw Error("Couldn't read the redirect URL.");
    }
    if (!response.ok) {
      phase = "http-" + response.status;
      throw Error("The server said no (HTTP " + response.status + "). Check the page before trying again.");
    }
    for (const key of ["HX-Redirect", "HX-Location", "Location", "HX-Trigger"]) {
      const found = extract(response.headers.get(key));
      if (found) return found;
    }
    const link = extract(await response.text());
    if (!link) {
      phase = "no-link";
      throw Error("No link in the reply. Check the page for a message.");
    }
    return link;
  }

  let accepted = false, requested = false, link = null, failures = 0;
  const started = Date.now();
  while (true) {
    if (!accepted && !link) {
      link = extract(document.documentElement.outerHTML);
      const btn = document.querySelector('a.link-button[hx-post], button[hx-post]');
      const endpoint = "/f" + path + "/go";
      if (!link && !requested && btn?.getAttribute("hx-post") === endpoint &&
          btn.textContent.trim().toUpperCase() === "DOWNLOAD") {
        requested = true;
        phase = "request";
        // Check that the queue still wants this part before asking for its link.
        const check = await ask({id});
        if (check.status !== "next" || check.id !== id || check.page !== page) return;
        try {
          link = await requestLink(endpoint);
        } catch (err) {
          if (phase === "request") phase = err.name === "TimeoutError" ? "timeout" : "network";
          const msg = err.name === "TimeoutError" ? "No reply after 20 seconds." : err.message;
          show(msg + " Press F5 to try again.", true);
        }
      } else if (!requested && !link && Date.now() - started > 15000 && !notice.isConnected) {
        phase = "no-button";
        show("Waiting for the download button. Finish any checks in Chrome.", true);
      }
    }

    state = await ask({id, link: accepted ? undefined : link});
    if (state.status === "idle") return;
    if (state.status === "offline") {
      if (++failures >= 3) {
        show("Session ended. Check the terminal for the result.", !accepted);
        return;
      }
    } else {
      failures = 0;
      if (state.status === "accepted" || state.status === "busy") {
        if (!accepted) {
          accepted = true;
          if (state.test) {
            show("Link works. This was just a test. Open run.cmd to start downloading.");
            return;
          }
          show("Got the link. Keep this tab open for the next part and check the terminal for progress.");
        }
      } else if (state.status === "next" && state.id !== id) {
        if (!/^https:\/\/fuckingfast\.co\/[a-zA-Z0-9]+$/.test(state.page)) return;
        if (page === state.page) location.reload();
        else location.assign(state.page + "#mhw-" + session);
        return;
      }
    }
    await wait(accepted ? 2200 : 1300);
  }
})().catch(() => console.info("aria2c - check the terminal window."));
