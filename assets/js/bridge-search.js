/* Filters the bridge cards by words, type and country. The address keeps the search, so it can be shared. */
(function () {
  var form = document.getElementById("bridge-search");
  var input = form.elements.q;
  var count = document.getElementById("bridge-count");
  var links = Array.prototype.slice.call(form.querySelectorAll("[data-filter]"));
  var chosen = { type: "", country: "" };

  function plain(text) {
    return text.normalize("NFD").replace(/[\u0300-\u036f‘’'#]/g, "").toLowerCase();
  }

  var cards = Array.prototype.map.call(document.querySelectorAll(".bridge-card"), function (card) {
    return { element: card, text: plain(card.dataset.search + " " + card.textContent), type: card.dataset.type, country: card.dataset.country };
  });

  function read() {
    var params = new URLSearchParams(location.search);
    input.value = params.get("q") || "";
    chosen.type = params.get("type") || "";
    chosen.country = params.get("country") || "";
  }

  function show() {
    var words = plain(input.value).split(/\s+/).filter(Boolean);
    var shown = 0;
    cards.forEach(function (card) {
      var match = (!chosen.type || card.type === chosen.type) && (!chosen.country || card.country === chosen.country) &&
        words.every(function (word) { return card.text.indexOf(word) !== -1; });
      card.element.hidden = !match;
      if (match) { shown += 1; }
    });
    links.forEach(function (link) {
      if (chosen[link.dataset.filter] === link.dataset.value) {
        link.setAttribute("aria-current", "true");
      } else {
        link.removeAttribute("aria-current");
      }
    });
    count.textContent = shown === cards.length ? shown + " bridge posts" :
      shown ? shown + " of " + cards.length + " bridge posts" : "No bridges match. Try fewer words or tags.";
  }

  function save() {
    var params = new URLSearchParams();
    if (input.value.trim()) { params.set("q", input.value.trim()); }
    if (chosen.type) { params.set("type", chosen.type); }
    if (chosen.country) { params.set("country", chosen.country); }
    var query = params.toString();
    history.replaceState(null, "", location.pathname + (query ? "?" + query : ""));
    show();
  }

  form.addEventListener("submit", function (event) { event.preventDefault(); save(); });
  input.addEventListener("input", save);
  links.forEach(function (link) {
    link.addEventListener("click", function (event) {
      if (event.ctrlKey || event.metaKey || event.shiftKey) { return; }
      event.preventDefault();
      var kind = link.dataset.filter;
      chosen[kind] = chosen[kind] === link.dataset.value ? "" : link.dataset.value;  // a second click clears it
      save();
    });
  });
  window.addEventListener("pageshow", function () { read(); show(); });
})();
