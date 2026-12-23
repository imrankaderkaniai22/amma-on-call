// The call flow, without any page code. Mirrors amma/voice.py; a test compares the two.
(function (root) {
  const esc = (s) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  const speak = (s) => `<Speak voice="WOMAN" language="en-IN">${esc(s)}</Speak>`;

  function scold(lines, failures) {
    return lines.scold[Math.min(failures, lines.scold.length) - 1];
  }
  function details(lines, workflow, branch) {
    return lines.details.replace("{workflow}", workflow).replace("{branch}", branch);
  }
  function answerXml(lines, o) {
    return `<?xml version="1.0" encoding="UTF-8"?><Response>` +
      `<Gather action="${o.publicUrl}/voice/press/${o.id}" method="POST" inputType="dtmf" numDigits="1" executionTimeout="10">` +
      speak(scold(lines, o.failures)) + speak(details(lines, o.workflow, o.branch)) + speak(lines.menu) +
      `</Gather>${speak(lines.no_input)}<Hangup /></Response>`;
  }
  function replyXml(lines, name) {
    return `<?xml version="1.0" encoding="UTF-8"?><Response>${speak(lines[name])}<Hangup /></Response>`;
  }
  const api = { scold, details, answerXml, replyXml };
  if (typeof module !== "undefined") module.exports = api;
  else root.AmmaFlow = api;
})(this);
