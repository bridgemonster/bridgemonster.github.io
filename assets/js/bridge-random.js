/* Shows a random bridge from #bridge-random-data on every visit, refresh or click. */
(function () {
  var bridges = JSON.parse(document.getElementById("bridge-random-data").textContent);
  var box = document.getElementById("bridge-random");
  var last = null;
  try { last = sessionStorage.getItem("last-random-bridge"); } catch (error) { /* storage is off */ }

  function link(bridge, child) {
    var element = document.createElement("a");
    element.href = bridge.url;
    element.appendChild(child);
    return element;
  }

  function add(tag, child, className) {
    var element = document.createElement(tag);
    element.appendChild(child);
    if (className) { element.className = className; }
    box.appendChild(element);
  }

  function show() {
    var others = bridges.filter(function (bridge) { return bridge.url !== last; });  // never the same one twice in a row
    var bridge = others[Math.floor(Math.random() * others.length)] || bridges[0];
    if (!bridge) { return; }
    last = bridge.url;
    try { sessionStorage.setItem("last-random-bridge", last); } catch (error) { /* storage is off */ }
    box.textContent = "";
    if (bridge.photo) {
      var photo = document.createElement("img");
      photo.src = bridge.photo;
      photo.alt = bridge.title;
      box.appendChild(link(bridge, photo));
    }
    add("h2", link(bridge, document.createTextNode(bridge.title)));
    add("p", document.createTextNode(bridge.place || ""), "bridge-credit");
    add("p", document.createTextNode(bridge.text || ""));
    add("p", link(bridge, document.createTextNode("Read more")));
  }

  document.getElementById("bridge-random-next").addEventListener("click", show);
  show();
})();
