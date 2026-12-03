// Shared site script: email sign-up box, ad slots, analytics. Fill CFG when accounts are approved.
(function () {
  var CFG = { adsenseClient: "", adsenseSlot: "", cfBeaconToken: "" };
  var base = location.pathname.split("/").length > 2 && /\/(uk|canada|usa)\//.test(location.pathname) ? "../" : "";

  // Cloudflare Web Analytics (visitors by country/page)
  if (CFG.cfBeaconToken) {
    var s = document.createElement("script"); s.defer = true; s.src = "https://static.cloudflareinsights.com/beacon.min.js";
    s.setAttribute("data-cf-beacon", JSON.stringify({ token: CFG.cfBeaconToken })); document.head.appendChild(s);
  }
  // Google AdSense slots (<div class="ad"></div>); hidden until approved
  if (CFG.adsenseClient) {
    var a = document.createElement("script"); a.async = true; a.crossOrigin = "anonymous";
    a.src = "https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=" + CFG.adsenseClient; document.head.appendChild(a);
    document.querySelectorAll(".ad").forEach(function (d) {
      d.innerHTML = '<ins class="adsbygoogle" style="display:block" data-ad-client="' + CFG.adsenseClient + '" data-ad-slot="' + CFG.adsenseSlot + '" data-ad-format="auto" data-full-width-responsive="true"></ins>';
      (window.adsbygoogle = window.adsbygoogle || []).push({});
    });
  }
  // Email alerts sign-up
  document.querySelectorAll(".signup").forEach(function (box) {
    box.innerHTML = '<form style="background:#eef6f1;border:1px solid #cfe6d8;border-radius:10px;padding:14px;margin:14px 0">' +
      '<b style="font-size:15px">Get new visa sponsors &amp; jobs by email – free</b><div style="font-size:13px;color:#4b5a6b;margin:3px 0 8px">One short email a week. Unsubscribe any time.</div>' +
      '<div style="display:flex;gap:8px;flex-wrap:wrap"><input type="email" required placeholder="Your email" style="flex:1;min-width:180px;padding:10px;border:1px solid #c5d3cc;border-radius:7px;font-size:15px">' +
      '<select style="padding:10px;border:1px solid #c5d3cc;border-radius:7px"><option>UK</option><option>Canada</option><option>USA</option><option>All</option></select>' +
      '<button style="padding:10px 16px;border:0;border-radius:7px;background:#1d7a46;color:#fff;font-weight:700;cursor:pointer">Subscribe</button></div><div class="msg" style="font-size:13px;margin-top:6px"></div></form>';
    var f = box.querySelector("form");
    f.onsubmit = function (e) {
      e.preventDefault();
      var m = f.querySelector(".msg");
      fetch("/api/subscribe", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ email: f.querySelector("input").value, interest: f.querySelector("select").value }) })
        .then(function (r) { return r.json(); }).then(function (d) { m.textContent = d.ok ? "Thank you – you're subscribed." : (d.error || "Please try again."); })
        .catch(function () { m.textContent = "Please try again later."; });
    };
  });
})();
