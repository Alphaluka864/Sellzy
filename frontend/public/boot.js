// React removes #boot when it starts. If it is still here after 6 seconds, the app failed to start.
// (External file, not inline, so the strict Content-Security-Policy "script-src 'self'" can stay in force.)
setTimeout(function () {
  var b = document.getElementById("boot");
  if (b) b.textContent = "Sellzy could not start. Open the browser console (F12) to see the error, then reload the page.";
}, 6000);
