// Only forward messages from the queue tab. Leave browser cookies out of it.
chrome.runtime.onMessage.addListener((data, sender, reply) => {
  if (sender.id !== chrome.runtime.id || sender.origin !== "https://fuckingfast.co" ||
      sender.frameId !== 0 || !/^[a-f0-9]{32}$/.test(data.session)) return false;
  fetch("http://127.0.0.1:37821/mhw", {
    method: "POST", cache: "no-store", credentials: "omit", redirect: "error",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify(data),
    signal: AbortSignal.timeout(4500)
  }).then(r => r.ok ? r.json() : {status: "offline"})
    .then(reply, () => reply({status: "offline"}));
  return true;
});
